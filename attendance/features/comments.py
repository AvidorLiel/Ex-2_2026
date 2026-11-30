"""Live comments feature (FR-20..FR-22): HTTP layer over core.comments.CommentBoard.

Student: POST /api/comments/<sid> (only a name+device checked in to THIS lecture).
Lecturer (admin key): GET list, POST <id>/answered, GET/POST projector toggle.
Also adds the Excel sheet "הערות" and a text block for the lecture summary."""
from flask import Blueprint, jsonify, request

from core.comments import CommentBoard, CommentError


def register(app, ctx):
    board = CommentBoard(ctx.db_path)
    ctx.comments = board
    bp = Blueprint("comments", __name__)

    def forbidden():
        return ctx.err("unauthorized", 403, "forbidden")

    def as_json(c):
        return {"id": c.id, "name": c.name, "text": c.text, "anonymous": c.anonymous,
                "time": c.time, "answered": c.answered}

    @bp.post("/api/comments/<sid>")
    def post_comment(sid):
        data = request.get_json(silent=True) or {}
        name = str(data.get("name") or "").strip()
        device = str(data.get("device_id") or "").strip()
        if not ctx.registry.get_session(sid):
            return ctx.err("ההרצאה לא נמצאה.", 404, "no_session")
        if not name or not device or not ctx.is_checked_in(sid, name, device):
            return ctx.err("רק מי שנרשם/ה להרצאה הזו מהטלפון הזה יכול/ה לשלוח הודעות.", 403, "not_checked_in")
        try:
            c = board.add(sid, name, device, str(data.get("text") or ""), bool(data.get("anonymous")))
        except CommentError as e:
            return ctx.err(e.message, e.status, e.code)
        return jsonify({"ok": True, "message": "ההודעה נשלחה ✔", "comment": as_json(c)})

    @bp.get("/api/comments/<sid>")
    def list_comments(sid):
        if not ctx.admin_session(sid):
            return forbidden()
        return jsonify({"items": [as_json(c) for c in board.list(sid)], "projector": board.projector_on(sid)})

    @bp.post("/api/comments/<sid>/<int:cid>/answered")
    def mark_answered(sid, cid):
        if not ctx.admin_session(sid):
            return forbidden()
        data = request.get_json(silent=True) or {}
        c = board.set_answered(sid, cid, data.get("answered") if "answered" in data else None)
        if not c:
            return ctx.err("ההודעה לא נמצאה.", 404, "not_found")
        return jsonify({"ok": True, "comment": as_json(c)})

    @bp.post("/api/comments/<sid>/projector")
    def set_projector(sid):
        if not ctx.admin_session(sid):
            return forbidden()
        board.set_projector(sid, bool((request.get_json(silent=True) or {}).get("on")))
        return jsonify({"ok": True, "on": board.projector_on(sid)})

    @bp.get("/api/comments/<sid>/projector")
    def get_projector(sid):
        if not ctx.admin_session(sid):
            return forbidden()
        on = board.projector_on(sid)
        return jsonify({"on": on, "items": board.projector_items(sid) if on else []})

    def report_sheet(sid):
        rows = board.report_rows(sid)
        return [("הערות", ["שעה", "שם", "אנונימי", "טקסט", "נענה"], rows)] if rows else []

    def comments_signal(sid):
        return board.signal_text(sid)

    ctx.report_sheets.append(report_sheet)
    ctx.__dict__.setdefault("lecture_signals", []).append(comments_signal)
    app.register_blueprint(bp)
