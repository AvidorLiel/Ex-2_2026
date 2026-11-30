"""Courses feature: create a course (name + secret course key), open lectures in it,
course dashboard (its lectures + attendance summary across lectures), course Excel."""
import io

from flask import Blueprint, jsonify, request, send_file, send_from_directory

from core.courses import CourseRegistry, CourseSummary


def register(app, ctx):
    courses = CourseRegistry(ctx.db_path)
    ctx.courses = courses
    bp = Blueprint("courses", __name__)

    def course_or_none(cid):
        key = request.headers.get("X-Course-Key") or request.args.get("key") or ""
        return courses.check_key(cid, key)

    def forbidden():
        return ctx.err("unauthorized", 403, "forbidden")

    @bp.get("/course")
    def course_page():
        # The course dashboard is now the "📊 הקורס" tab of the lecturer page (same old URL).
        return send_from_directory(ctx.base / "static", "lecturer.html")

    @bp.post("/api/courses")
    def create_course():
        try:
            c = courses.create_course((request.get_json(silent=True) or {}).get("name", ""))
        except ValueError as e:
            return ctx.err(str(e))
        return jsonify({"ok": True, "course_id": c.id, "course_key": c.key, "name": c.name})

    @bp.post("/api/courses/<cid>/sessions")
    def open_lecture(cid):
        c = course_or_none(cid)
        if not c:
            return forbidden()
        title = ((request.get_json(silent=True) or {}).get("title") or "").strip() or c.name
        s = ctx.registry.create_session(title[:120])
        courses.add_session(c.id, s.id)
        return jsonify({"ok": True, "session_id": s.id, "admin_key": s.admin_key, "course": s.course,
                        "course_id": c.id})

    def lectures_of(c):
        out = []
        for sid in courses.session_ids(c.id):
            s = ctx.registry.get_session(sid)
            if s:
                out.append((s, [r.student_name for r in ctx.registry.registrations(sid)]))
        return out

    def summary(c):
        lec = lectures_of(c)
        titles = [f"{s.created_at[:10]} {s.course}" for s, _ in lec]
        names = list(ctx.roster.names) or sorted({n for _, p in lec for n in p})
        return lec, CourseSummary.headers(titles), CourseSummary.rows(names, [p for _, p in lec]), names

    @bp.get("/api/courses/<cid>")
    def dashboard(cid):
        c = course_or_none(cid)
        if not c:
            return forbidden()
        lec, headers, rows, names = summary(c)
        students = CourseSummary.students(names, [(s.created_at[:10], s.course) for s, _ in lec], [p for _, p in lec])
        return jsonify({"name": c.name, "course_id": c.id,
                        "lectures": [{"session_id": s.id, "title": s.course, "created_at": s.created_at,
                                      "closed": s.closed, "scans": len(p), "admin_key": s.admin_key}
                                     for s, p in lec],
                        "summary": {"headers": headers, "rows": rows, "students": students}})

    @bp.get("/api/courses/<cid>/report.xlsx")
    def course_report(cid):
        c = course_or_none(cid)
        if not c:
            return forbidden()
        _, headers, rows, _ = summary(c)
        return send_file(io.BytesIO(CourseSummary.workbook(headers, rows)), as_attachment=True,
                         download_name=f"course_{c.id}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    app.register_blueprint(bp)
