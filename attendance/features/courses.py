"""Courses feature: create a course (name + secret course key), open lectures in it,
course dashboard (its lectures + attendance summary across lectures), course Excel."""
import io

from flask import Blueprint, jsonify, request, send_file, send_from_directory

from core.courses import CourseRegistry, CourseSummary
from core.roster import Roster


def register(app, ctx):
    courses = CourseRegistry(ctx.db_path)
    ctx.courses = courses
    bp = Blueprint("courses", __name__)

    def user():
        return ctx.current_user() if hasattr(ctx, "current_user") else None

    def course_or_none(cid):
        """The course if the caller may manage it (checked on EVERY course / lecture / assignment
        endpoint): an owned course -> only its owner (logged in); an old course without an owner ->
        its secret key, and the first logged-in lecturer who opens it with the key becomes the owner.
        A logged-in student never manages a course."""
        u, c = user(), courses.get(cid)
        if not c or (u and u.role != "lecturer"):
            return None
        if c.owner_id:
            return c if u and u.id == c.owner_id else None
        key = request.headers.get("X-Course-Key") or request.args.get("key") or ""
        if not courses.check_key(cid, key):
            return None
        if u:
            courses.set_owner(c.id, u.id)
            c = courses.get(cid)
        return c
    ctx.course_access = course_or_none

    def lecture_access_ok(session):
        """FR-42: the admin key of a lecture in an owned course is not enough for a logged-in user
        who is not the owner (another lecturer, or a student)."""
        c = courses.get(courses.course_of(session.id) or "")
        u = user()
        return not (c and c.owner_id and u and u.id != c.owner_id)
    ctx.lecture_access_ok = lecture_access_ok

    def roster_of_course(c):
        """Owned course: imported names (CSV) + enrolled students (same name = same row).
        Old course / no course: the global roster file, as before."""
        if not c or not c.owner_id:
            return ctx.roster
        names = courses.imported_names(c.id)
        for uid in courses.member_ids(c.id):
            m = ctx.users.get(uid) if hasattr(ctx, "users") else None
            if m:
                names.append(m.full_name)
        return Roster(names)
    ctx.roster_of_course = roster_of_course
    ctx.roster_for = lambda sid: roster_of_course(courses.get(courses.course_of(sid) or ""))

    default_checkin = ctx.checkin_name

    def checkin_name(session, data):
        """Logged-in enrolled student -> the account name (no name picker). Owned course without
        an account -> only when the course allows guests. Old lectures -> the old name picker."""
        c = courses.get(courses.course_of(session.id) or "")
        u = user()
        if u and u.role == "student":
            if c and c.owner_id and not courses.is_member(c.id, u.id):
                return None, ctx.err("אינך רשום/ה לקורס הזה. הזינו קוד הצטרפות", 403, "not_enrolled")
            if c and c.owner_id or not (data.get("student_name") or "").strip():
                return u.full_name, None
        elif c and c.owner_id and not c.allow_guests:
            return None, ctx.err("יש להתחבר לחשבון הסטודנט כדי להירשם להרצאה הזו.", 401, "login_required")
        return default_checkin(session, data)
    ctx.checkin_name = checkin_name

    def course_json(c, with_key=True):
        out = {"id": c.id, "name": c.name, "join_code": c.join_code, "allow_guests": c.allow_guests,
               "owned": bool(c.owner_id)}
        if with_key:
            out["key"] = c.key
        return out

    def forbidden():
        return ctx.err("unauthorized", 403, "forbidden")

    @bp.get("/course")
    def course_page():
        # The course dashboard is now the "📊 הקורס" tab of the lecturer page (same old URL).
        return send_from_directory(ctx.base / "static", "lecturer.html")

    @bp.post("/api/courses")
    def create_course():
        u = user()
        if u and u.role != "lecturer":
            return forbidden()
        try:
            c = courses.create_course((request.get_json(silent=True) or {}).get("name", ""), u.id if u else "")
        except ValueError as e:
            return ctx.err(str(e))
        return jsonify({"ok": True, "course_id": c.id, "course_key": c.key, "name": c.name,
                        "join_code": c.join_code})

    @bp.get("/api/my/courses")
    def my_courses():
        u = user()
        if not u:
            return ctx.err("יש להתחבר", 401, "login_required")
        if u.role == "lecturer":
            return jsonify({"courses": [course_json(c) for c in courses.of_owner(u.id)]})
        return jsonify({"courses": [course_json(c, False) for c in courses.courses_of_member(u.id)]})

    @bp.post("/api/enroll")
    def enroll():
        u = user()
        if not u or u.role != "student":
            return ctx.err("יש להתחבר כסטודנט/ית כדי להצטרף לקורס", 401, "login_required")
        c = courses.by_join_code((request.get_json(silent=True) or {}).get("code"))
        if not c:
            return jsonify({"ok": False, "code": "bad_code", "field": "code",
                            "error": "קוד ההצטרפות לא נמצא. בדקו את 6 התווים ונסו שוב."}), 404
        courses.enroll(c.id, u.id)
        return jsonify({"ok": True, "course": course_json(c, False)})

    @bp.post("/api/courses/<cid>/settings")
    def settings(cid):
        c = course_or_none(cid)
        if not c:
            return forbidden()
        courses.set_allow_guests(c.id, bool((request.get_json(silent=True) or {}).get("allow_guests")))
        return jsonify({"ok": True})

    @bp.post("/api/courses/<cid>/roster")
    def import_roster(cid):
        """The lecturer imports a CSV roster (column "name") for this course."""
        c = course_or_none(cid)
        if not c:
            return forbidden()
        f = request.files.get("file")
        text = f.read().decode("utf-8-sig", errors="replace") if f else ""
        rows = [r.split(",") for r in text.splitlines() if r.strip()]
        if not rows:
            return jsonify({"ok": False, "code": "empty", "field": "file", "error": "הקובץ ריק או לא נקרא"}), 400
        header = [h.strip().lower() for h in rows[0]]
        col = header.index("name") if "name" in header else 0
        names = Roster(r[col] for r in rows[1 if "name" in header else 0:] if len(r) > col).names
        courses.set_roster(c.id, names)
        return jsonify({"ok": True, "count": len(names)})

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
        names = list(roster_of_course(c).names) or sorted({n for _, p in lec for n in p})
        return lec, CourseSummary.headers(titles), CourseSummary.rows(names, [p for _, p in lec]), names

    @bp.get("/api/courses/<cid>")
    def dashboard(cid):
        c = course_or_none(cid)
        if not c:
            return forbidden()
        lec, headers, rows, names = summary(c)
        students = CourseSummary.students(names, [(s.created_at[:10], s.course) for s, _ in lec], [p for _, p in lec])
        return jsonify({"name": c.name, "course_id": c.id, "join_code": c.join_code, "allow_guests": c.allow_guests,
                        "owned": bool(c.owner_id),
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
