"""Feature 4 - lecture summary (FR-26..FR-28): upload a recording or a transcript,
get a structured Hebrew summary from Gemini, download it as Markdown / in the Excel report."""
import io
import time

from flask import Blueprint, jsonify, request, send_file
from werkzeug.exceptions import RequestEntityTooLarge

from core import lecture_summary as ls
from core.llm import LLMError


def register(app, ctx):
    store = ls.SummaryStore(ctx.db_path)
    ctx.summarizer = ls.LectureSummarizer()   # tests replace it with a fake
    signals = ctx.__dict__.setdefault("lecture_signals", [])   # fn(sid) -> str, from comments/polls
    bp = Blueprint("summary", __name__)

    def forbidden():
        return ctx.err("unauthorized", 403, "forbidden")

    def collect_signals(sid):
        out = []
        for fn in list(signals):
            try:
                out.append(fn(sid) or "")
            except Exception:  # noqa: BLE001 - another feature's bug must not break the summary
                pass
        return out

    @bp.post("/api/summary/<sid>")
    def summarize(sid):
        if not ctx.admin_session(sid):
            return forbidden()
        # Own limit (the app-wide 15 MB is for photos). Set BEFORE request.files is parsed.
        request.max_content_length = ls.MAX_RECORDING_BYTES + 1024 * 1024
        # Keep the upload in memory: Werkzeug would spool files > 500 KB to a temp file on disk.
        request._get_current_object()._get_file_stream = lambda *a, **k: io.BytesIO()
        try:
            f = request.files.get("file")
        except RequestEntityTooLarge:
            return ctx.err(ls.size_limit_message("recording"), 413, "too_large")
        if not f or not f.filename:
            return ctx.err("לא התקבל קובץ.", 400, "no_file")
        try:
            kind, mime = ls.classify_upload(f.filename, f.mimetype)
            data = f.read()   # in memory only, never saved
            limit = ls.MAX_RECORDING_BYTES if kind == "recording" else ls.MAX_TRANSCRIPT_BYTES
            if len(data) > limit:
                raise ls.InputError(ls.size_limit_message(kind), "too_large", 413)
            text = ls.decode_transcript(data) if kind == "transcript" else None
        except ls.InputError as e:
            return ctx.err(str(e), e.status, e.code)
        started = time.monotonic()
        try:
            if kind == "transcript":
                summary = ctx.summarizer.summarize_transcript(text, signals=collect_signals(sid))
            else:
                summary = ctx.summarizer.summarize_recording(data, mime, f"lecture-{sid}",
                                                             signals=collect_signals(sid))
        except LLMError as e:
            return ctx.err(f"הסיכום נכשל: {e}", 502, "summary_failed")
        finally:
            data = text = None   # drop the media / transcript
        duration = time.monotonic() - started
        created = store.save(sid, kind, summary, duration)
        return jsonify({"ok": True, "summary": summary, "source_type": kind, "created_at": created,
                        "duration_seconds": round(duration, 1)})

    @bp.get("/api/summary/<sid>.md")
    def markdown(sid):
        s = ctx.admin_session(sid)
        if not s:
            return forbidden()
        latest = store.latest(sid)
        if not latest:
            return ctx.err("אין עדיין סיכום להרצאה הזו.", 404, "no_summary")
        md = ls.to_markdown(latest["summary"], title=s.course).encode("utf-8")
        return send_file(io.BytesIO(md), as_attachment=True, download_name=f"summary_{sid}.md",
                         mimetype="text/markdown; charset=utf-8")

    @bp.get("/api/summary/<sid>")
    def latest(sid):
        if not ctx.admin_session(sid):
            return forbidden()
        return jsonify({"ok": True, **(store.latest(sid) or {"summary": None})})

    def report_sheet(sid):
        latest = store.latest(sid)
        if not latest:
            return []
        rows = [[heading, "\n".join(latest["summary"][key])] for key, heading in ls.SECTIONS]
        return [("סיכום הרצאה", ["סעיף", "תוכן"], rows)]

    ctx.report_sheets.append(report_sheet)
    app.register_blueprint(bp)
