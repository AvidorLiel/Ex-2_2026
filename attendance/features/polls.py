"""Quick polls feature (SRS FR-23..FR-25) - thin HTTP layer over core.polls.PollRepository.

Lecturer (admin key): POST /api/polls/<sid>, POST /api/polls/<sid>/<poll_id>/close,
                      GET /api/polls/<sid>/results
Students:             GET /api/polls/<sid>/active, POST /api/polls/<sid>/<poll_id>/vote
"""
from flask import Blueprint, jsonify, request

from core.polls import PollError, PollRepository

STATUS = {"invalid": 400, "bad_option": 400, "not_found": 404, "poll_active": 409,
          "closed": 409, "already_voted": 409}

SHEET_HEADERS = ["שאלה", "אפשרות", "קולות", "אחוז", "סטטוס"]


def register(app, ctx):
    polls = PollRepository(ctx.db_path)
    ctx.polls = polls
    bp = Blueprint("polls", __name__)

    def forbidden():
        return ctx.err("unauthorized", 403, "forbidden")

    def poll_error(e: PollError):
        return ctx.err(e.message, STATUS.get(e.code, 400), e.code)

    @bp.post("/api/polls/<sid>")
    def create_poll(sid):
        if not ctx.admin_session(sid):
            return forbidden()
        data = request.get_json(silent=True) or {}
        try:
            p = polls.create(sid, data.get("question"), data.get("options"))
        except PollError as e:
            return poll_error(e)
        return jsonify({"ok": True, "poll": {"id": p.id, "question": p.question, "options": p.options}})

    @bp.post("/api/polls/<sid>/<int:poll_id>/close")
    def close_poll(sid, poll_id):
        if not ctx.admin_session(sid):
            return forbidden()
        try:
            polls.close(sid, poll_id)
        except PollError as e:
            return poll_error(e)
        return jsonify({"ok": True})

    @bp.get("/api/polls/<sid>/results")
    def results(sid):
        if not ctx.admin_session(sid):
            return forbidden()
        return jsonify({"polls": polls.results(sid)})

    @bp.get("/api/polls/<sid>/active")
    def active(sid):
        p = polls.active(sid)
        return jsonify({"poll": {"id": p.id, "question": p.question, "options": p.options} if p else None})

    @bp.post("/api/polls/<sid>/<int:poll_id>/vote")
    def vote(sid, poll_id):
        data = request.get_json(silent=True) or {}
        name = data.get("name") if isinstance(data.get("name"), str) else ""
        device = data.get("device_id") if isinstance(data.get("device_id"), str) else ""
        if not polls.get(sid, poll_id):
            return ctx.err("הסקר לא נמצא.", 404, "not_found")
        if not name.strip() or not device.strip() or not ctx.is_checked_in(sid, name, device):
            return ctx.err("רק מי שנרשם/ה להרצאה מהמכשיר הזה יכול/ה להצביע.", 403, "not_checked_in")
        try:
            polls.vote(sid, poll_id, name, device, data.get("option"))
        except PollError as e:
            return poll_error(e)
        return jsonify({"ok": True, "message": "ההצבעה נקלטה"})

    def sheet(sid):
        rows = polls.report_rows(sid)
        return [("סקרים", SHEET_HEADERS, rows)] if rows else []

    ctx.report_sheets.append(sheet)
    ctx.__dict__.setdefault("lecture_signals", []).append(polls.signal_text)
    app.register_blueprint(bp)
