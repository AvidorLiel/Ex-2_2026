"""Homework review feature (SRS FR-29..FR-31): assignments per course, student submissions of a
public GitHub repo, LLM review + anonymized listwise ranking, Excel sheet "מטלות"."""
import threading
from types import SimpleNamespace

from flask import Blueprint, jsonify, request, send_from_directory

from core.homework import (LATE_TEXT, MAX_PDF, HomeworkError, HomeworkRepository, HomeworkReviewer,
                           deadline_error, is_late)


def register(app, ctx):
    repo = HomeworkRepository(ctx.db_path)
    ctx.homework = SimpleNamespace(repo=repo, reviewer=HomeworkReviewer())
    running, running_lock = set(), threading.Lock()
    bp = Blueprint("homework", __name__)

    def course_or_none(cid):
        # Same rule as every course endpoint (owner / old key; never a student): features/courses.py
        return ctx.course_access(cid) if hasattr(ctx, "course_access") else None

    def student_identity(a):
        """(name or None, error or None): a logged-in student submits as the account (no name
        picker) and must be enrolled in an owned course; without an account the old flow."""
        u = ctx.current_user() if hasattr(ctx, "current_user") else None
        c = ctx.courses.get(a.course_id) if hasattr(ctx, "courses") else None
        if u and u.role == "student":
            if c and c.owner_id and not ctx.courses.is_member(c.id, u.id):
                return None, ctx.err("אינך רשום/ה לקורס הזה. הזינו קוד הצטרפות", 403, "not_enrolled")
            if c and c.owner_id:                    # the name the account is linked to in this course
                linked = ctx.courses.linked_name(c.id, u.id)
                if not linked:
                    return None, ctx.err("עוד לא בחרת את שמך ברשימת הקורס. היכנסו ל'הקורסים שלי' ובחרו את שמכם.",
                                         403, "no_roster_name")
                return linked, None
            return u.full_name, None
        if c and c.owner_id and not c.allow_guests:
            return None, ctx.err("יש להתחבר לחשבון הסטודנט כדי להגיש.", 401, "login_required")
        return None, None

    def lecturer_assignment(cid, aid):
        """(course, assignment) if the key is right and the assignment belongs to this course."""
        c = course_or_none(cid)
        a = repo.get_assignment(aid) if c else None
        return (c, a) if a and a.course_id == c.id else (c, None)

    def forbidden():
        return ctx.err("unauthorized", 403, "forbidden")

    def hw_error(e: HomeworkError):
        out = {"ok": False, "code": e.code, "error": e.message}
        if e.field:                       # the page shows the message under this field
            out["field"] = e.field
        return jsonify(out), e.status

    def lecturer_row(s, a):
        late = is_late(a, s)
        return {"name": s.name, "repo_url": s.repo_url, "text": s.text, "submitted_at": s.submitted_at,
                "status": s.status, "status_text": s.status_text, "review": s.review, "rank": s.rank,
                "reason": s.reason, "late": late, "late_text": LATE_TEXT if late else ""}

    def full(a):
        subs = repo.submissions(a.id)
        subs.sort(key=lambda s: (s.rank is None, s.rank or 0, s.submitted_at))
        return {"ok": True, "id": a.id, "title": a.title, "criteria": a.criteria, "deadline": a.deadline,
                "comparison": a.comparison, "submissions": [lecturer_row(s, a) for s in subs]}

    # ---------------- pages ----------------
    @bp.get("/homework/<aid>")
    def homework_page(aid):
        return send_from_directory(ctx.base / "static", "homework.html")

    # ---------------- lecturer API (course key) ----------------
    @bp.post("/api/courses/<cid>/assignments")
    def create_assignment(cid):
        c = course_or_none(cid)
        if not c:
            return forbidden()
        d = request.get_json(silent=True) or {}
        # The form sends date + time separately (detailed messages for each); "deadline" (ISO) still works.
        deadline = d.get("deadline")
        if "deadline_date" in d or "deadline_time" in d:
            msg = deadline_error(d.get("deadline_date"), d.get("deadline_time"))
            if msg:
                return jsonify({"ok": False, "code": "bad_deadline", "error": msg, "field": "deadline"}), 400
            deadline = f"{d['deadline_date']}T{d['deadline_time']}"
        try:
            a = repo.create_assignment(c.id, d.get("title"), d.get("criteria"), deadline,
                                       kind=d.get("kind") or "github")
        except HomeworkError as e:
            return hw_error(e)
        return jsonify({"ok": True, "assignment_id": a.id, "deadline": a.deadline, "kind": a.kind})

    @bp.post("/api/courses/<cid>/assignments/<aid>/close")
    def close_assignment(cid, aid):
        _, a = lecturer_assignment(cid, aid)
        if not a:
            return forbidden()
        repo.set_closed(a.id, bool((request.get_json(silent=True) or {}).get("closed", True)))
        return jsonify({"ok": True})

    @bp.delete("/api/courses/<cid>/assignments/<aid>")
    def delete_assignment(cid, aid):
        _, a = lecturer_assignment(cid, aid)
        if not a:
            return forbidden()
        repo.delete_assignment(a.id)
        return jsonify({"ok": True})

    @bp.get("/api/courses/<cid>/assignments")
    def list_assignments(cid):
        c = course_or_none(cid)
        if not c:
            return forbidden()
        out = []
        for a in repo.assignments(c.id):
            subs = repo.submissions(a.id)
            out.append({"id": a.id, "title": a.title, "deadline": a.deadline, "kind": a.kind, "closed": a.closed,
                        "submissions": len(subs),
                        "reviewed": sum(s.status == "reviewed" for s in subs),
                        "pending": sum(s.status == "pending" for s in subs)})
        return jsonify({"ok": True, "assignments": out})

    @bp.get("/api/courses/<cid>/assignments/<aid>")
    def assignment_detail(cid, aid):
        _, a = lecturer_assignment(cid, aid)
        return jsonify(full(a)) if a else forbidden()

    @bp.post("/api/courses/<cid>/assignments/<aid>/review")
    def run_review(cid, aid):
        """Synchronous review (KISS): may take a few minutes for a big class."""
        _, a = lecturer_assignment(cid, aid)
        if not a:
            return forbidden()
        with running_lock:
            if a.id in running:
                return ctx.err("הבדיקה כבר רצה", 409, "running")
            running.add(a.id)
        try:
            ctx.homework.reviewer.review(repo, a)
        finally:
            with running_lock:
                running.discard(a.id)
        return jsonify(full(repo.get_assignment(a.id)))

    # ---------------- student API (public) ----------------
    @bp.get("/api/homework/<aid>/info")
    def info(aid):
        a = repo.get_assignment(aid)
        if not a:
            return ctx.err("המטלה לא נמצאה", 404, "no_assignment")
        c = ctx.courses.get(a.course_id) if hasattr(ctx, "courses") else None
        u = ctx.current_user() if hasattr(ctx, "current_user") else None
        return jsonify({"title": a.title, "criteria": a.criteria, "deadline": a.deadline, "kind": a.kind,
                        "closed": a.closed,
                        # an owned course without guests: the page asks to log in (or sign up) first
                        "requires_login": bool(c and c.owner_id and not c.allow_guests and not u)})

    @bp.post("/api/homework/<aid>/submit")
    def submit(aid):
        pdf, pdf_name = None, ""
        if request.mimetype == "multipart/form-data":
            # PDF up to 10 MB; a bit more is read so the message can say the real size.
            request.max_content_length = 3 * MAX_PDF
            d = request.form
            f = request.files.get("file")
            pdf = f.read() if f else b""
            pdf_name = (f.filename or "") if f else ""
        else:
            d = request.get_json(silent=True) or {}
        name = (d.get("name") or "").strip()
        a0 = repo.get_assignment(aid)
        if not a0:
            return ctx.err("המטלה לא נמצאה", 404, "no_assignment")
        account, problem = student_identity(a0)
        if problem:
            return problem
        roster = ctx.roster_of_course(ctx.courses.get(a0.course_id)) if hasattr(ctx, "roster_of_course") else ctx.roster
        if account:
            name = account
        elif name and roster.names and not roster.contains(name):
            return ctx.err("השם לא נמצא ברשימת הקורס.", 400, "unknown_student")
        try:
            s = repo.submit(aid, name, d.get("device_id"), d.get("repo_url"), d.get("text"), pdf_bytes=pdf,
                            pdf_name=pdf_name)
        except HomeworkError as e:
            return hw_error(e)
        late = is_late(repo.get_assignment(aid), s)
        # After the deadline: accepted, but marked late for the lecturer (and told to the student).
        msg = f"ההגשה נקלטה, {s.name} ✔" + (f" ({LATE_TEXT})" if late else "")
        return jsonify({"ok": True, "message": msg, "repo_url": s.repo_url, "late": late})

    @bp.get("/api/sessions/<sid>/homework")
    def open_for_lecture(sid):
        """Open assignments of this lecture's course, for a student checked in to THIS lecture
        (name + device). Lecture without a course -> empty list."""
        u = ctx.current_user() if hasattr(ctx, "current_user") else None
        name = request.args.get("name", "")
        if u and u.role == "student":                       # account = identity (its linked roster name)
            cid0 = ctx.courses.course_of(sid) if hasattr(ctx, "courses") else None
            name = (ctx.courses.linked_name(cid0, u.id) if cid0 else None) or u.full_name
        if not ctx.is_checked_in(sid, name, request.args.get("device_id", "")):
            return ctx.err("רק מי שנרשם להרצאה הזו", 403, "not_checked_in")
        courses = getattr(ctx, "courses", None)
        cid = courses.course_of(sid) if courses else None
        course = courses.get(cid) if cid else None
        if course and course.owner_id and u and u.role == "student" and not courses.is_member(course.id, u.id):
            course = None                                   # never a course the student is not enrolled in
        items = repo.open_assignments(cid) if course else []
        # session_id + course name: the phone shows "...בקורס '<name>'" and ignores an answer that
        # belongs to an older check-in. no-store: Safari must not reuse a cached list.
        resp = jsonify({"session_id": sid, "course": course.name if course else "",
                        "assignments": [{"id": a.id, "title": a.title, "deadline": a.deadline} for a in items]})
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @bp.get("/api/homework/<aid>/mine")
    def mine(aid):
        """Only the device that submitted sees the review: own review + anonymized comparison."""
        a = repo.get_assignment(aid)
        account, _ = student_identity(a) if a else (None, None)
        s = repo.get_submission(aid, account or (request.args.get("name") or "").strip()) if a else None
        if not s:
            return ctx.err("לא נמצאה הגשה", 404, "not_found")
        if not account and s.device_id != (request.args.get("device_id") or "").strip():   # account = any device
            return forbidden()
        return jsonify({"ok": True, **repo.student_view(a, s, repo.submissions(aid))})

    # ---------------- Excel sheet "מטלות" ----------------
    def sheet(sid):
        courses = getattr(ctx, "courses", None)
        cid = courses.course_of(sid) if courses else None
        assignments = repo.assignments(cid) if cid else []
        if not assignments:
            return []
        rows = []
        for a in assignments:
            subs = {s.name: s for s in repo.submissions(a.id)}
            roster = ctx.roster_of_course(ctx.courses.get(cid)) if hasattr(ctx, "roster_of_course") else ctx.roster
            names = list(roster.names) + [n for n in subs if n not in roster.names]
            for n in names:
                s = subs.get(n)
                rows.append([a.title, n, "כן" if s else "לא", (s.rank if s and s.rank else ""),
                             (s.status_text if s else ""), (LATE_TEXT if s and is_late(a, s) else ""),
                             ((s.review or {}).get("summary") or "") if s and s.status == "reviewed" else ""])
        return [("מטלות", ["מטלה", "סטודנט", "הוגש מאגר", "דירוג", "מצב", "איחור", "סיכום הבדיקה"], rows)]

    ctx.report_sheets.append(sheet)
    app.register_blueprint(bp)
