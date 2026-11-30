"""Accounts feature (feature/accounts): register / login / logout, the logged-in user, role pages.

- POST /api/auth/register  {full_name, email, password, role, lecturer_code?}
- POST /api/auth/login     {email, password}   (5 failures per email+IP -> 60 s block)
- POST /api/auth/logout
- GET  /api/me             {user: {...} | null}
- GET  /api/me/dashboard   student: my courses, attendance %, open assignments, my own reviews
- pages: /login, /register, /join (join a course), /join/<code>, and "/" (student dashboard / lecturer page / login)
A lecturer account needs LECTURER_CODE from .env (empty -> lecturer sign-up is closed).
Concepts (role dashboards, RBAC, honest states) credited to Sagi Azuz's platform prototype.
"""
import hmac
import os

from flask import Blueprint, jsonify, redirect, request, send_from_directory, session

from core.accounts import AccountError, LoginThrottle, UserRepository


def register(app, ctx):
    users = UserRepository(ctx.db_path)
    throttle = LoginThrottle(ctx.db_path)
    ctx.users = users
    bp = Blueprint("accounts", __name__)

    def current_user():
        return users.get(session.get("uid")) if session.get("uid") else None
    ctx.current_user = current_user

    def fail(e: AccountError):
        out = {"ok": False, "code": e.code, "error": e.message}
        if e.field:
            out["field"] = e.field
        return jsonify(out), e.status

    def sign_in(u):
        session.clear()                     # new session id on login (no session fixation)
        session["uid"] = u.id
        session.permanent = True

    # ---------------- API ----------------
    @bp.post("/api/auth/register")
    def api_register():
        d = request.get_json(silent=True) or {}
        role = d.get("role") or "student"
        try:
            if role == "lecturer":
                code = os.getenv("LECTURER_CODE", "").strip()
                if not code:
                    raise AccountError("lecturer_signup_disabled",
                                       "הרשמה כמרצה סגורה: לא הוגדר קוד מרצה (LECTURER_CODE) בשרת. פנו למנהל המערכת.",
                                       "role", 403)
                if not hmac.compare_digest((d.get("lecturer_code") or "").strip().encode(), code.encode()):
                    raise AccountError("bad_lecturer_code", "קוד מרצה שגוי", "lecturer_code", 403)
            if "password_confirm" in d and d.get("password_confirm") != d.get("password"):
                raise AccountError("password_mismatch", "הסיסמאות לא תואמות", "password_confirm")
            u = users.create(d.get("full_name"), d.get("email"), d.get("password"), role)
        except AccountError as e:
            return fail(e)
        sign_in(u)
        return jsonify({"ok": True, "user": u.public()})

    @bp.post("/api/auth/login")
    def api_login():
        d = request.get_json(silent=True) or {}
        email = d.get("email") or ""
        wait = throttle.blocked_for(email)
        if wait:
            return jsonify({"ok": False, "code": "locked", "field": "password",
                            "error": f"החשבון ננעל אחרי 5 ניסיונות שגויים. נסו שוב בעוד {wait} שניות."}), 429
        try:
            u = users.check(email, d.get("password"))
        except AccountError as e:
            if e.code == "wrong_password":
                throttle.fail(email)
            return fail(e)
        throttle.reset(email)
        sign_in(u)
        return jsonify({"ok": True, "user": u.public()})

    @bp.post("/api/auth/logout")
    def api_logout():
        session.clear()
        return jsonify({"ok": True})

    @bp.get("/api/me")
    def api_me():
        u = current_user()
        return jsonify({"user": u.public() if u else None})

    @bp.get("/api/me/dashboard")
    def api_dashboard():
        """Student home: only the student's own data (never other students')."""
        u = current_user()
        if not u or u.role != "student":
            return ctx.err("unauthorized", 403, "forbidden")
        courses, hw = ctx.courses, getattr(ctx, "homework", None)
        out = []
        for c in courses.courses_of_member(u.id):
            sids = courses.session_ids(c.id)
            me = courses.linked_name(c.id, u.id) or u.full_name       # my name in this course's roster
            present = sum(1 for sid in sids if any(r.student_name == me for r in ctx.registry.registrations(sid)))
            item = {"id": c.id, "name": c.name, "link": ctx.link_state(c, u), "attendance": {
                "present": present, "total": len(sids), "percent": round(100 * present / len(sids)) if sids else 0},
                "assignments": [], "reviews": []}
            if hw:
                open_ids = {a.id for a in hw.repo.open_assignments(c.id)}   # only open ones (same rule as the phone)
                for a in hw.repo.assignments(c.id):
                    mine = next((s for s in hw.repo.submissions(a.id) if s.name == me), None)
                    if a.id in open_ids:
                        item["assignments"].append({"id": a.id, "title": a.title, "deadline": a.deadline,
                                                    "closed": a.closed, "submitted": mine is not None,
                                                    "status_text": mine.status_text if mine else ""})
                    if mine and mine.review:                 # own reviews stay visible after the deadline
                        item["reviews"].append({"assignment": a.title, "status_text": mine.status_text,
                                                "summary": (mine.review or {}).get("summary", "")})
            out.append(item)
        return jsonify({"user": u.public(), "courses": out})

    # ---------------- pages ----------------
    page = lambda name: send_from_directory(ctx.base / "static", name)   # noqa: E731

    @bp.get("/login")
    def login_page():
        return page("login.html")

    @bp.get("/register")
    def register_page():
        return page("register.html")

    @bp.get("/join/<code>")
    def join(code):
        # Old join links -> the dedicated join page (never the attendance scan page).
        return redirect(f"/join?code={code[:12]}")

    @bp.get("/join")
    def join_page():
        # The course join link (/join?code=...): log in or sign up if needed, then join (+ pick the name).
        return page("join.html")

    def home():
        u = current_user()
        if not u:
            nxt = request.full_path.rstrip("?")
            return redirect("/login" + (f"?next={nxt}" if nxt not in ("/", "") else ""))
        if u.role == "lecturer":
            return redirect("/lecturer")
        return page("student.html")
    ctx.home = home

    app.register_blueprint(bp)
