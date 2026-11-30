"""Smart Attendance - Flask web server (thin HTTP layer over the core classes).

Run:  python app.py          -> http://localhost:5000

Layering: the routes below only read the request, call the core/ classes and turn the
result into JSON. All rules (token validity, duplicates, trust, report layout) live in
core/, so they are unit-tested without a web server and the HTTP layer stays small.
"""
import hmac
import importlib
import io
import os
import pkgutil
import re
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, jsonify, redirect, request, send_file, send_from_directory
from flask.sessions import SecureCookieSessionInterface
from werkzeug.middleware.proxy_fix import ProxyFix

from core.headcount import build_counter
from core.registry import AttendanceRegistry, RegistrationError
from core.report import ReportGenerator
from core.roster import Roster
from core.token_manager import TokenManager
from core.sheet import AttendanceSheet
from core.trust import TrustEvaluator

BASE = Path(__file__).resolve().parent


def load_dotenv(path: Path):
    """Tiny .env reader so we don't need an extra package."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            # setdefault: a real environment variable wins over the .env file.
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def create_app(db_path=None, roster_path=None, secret=None, counter=None, period=None):
    """Application factory: build and wire all objects, return a configured Flask app.

    Every argument is optional and overrides the .env setting. Tests use this to inject
    a temporary database, a test roster, a fixed secret and a FakeCounter
    (dependency injection), so they never touch the real data or a real ML model.
    """
    load_dotenv(BASE / ".env")
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024  # 15 MB photos
    # Login session (feature/accounts): a signed cookie (SECRET_KEY), not readable by page scripts
    # (HttpOnly), not sent by other sites' forms (SameSite=Lax), and Secure when the page is https
    # (cloudflared sends X-Forwarded-Proto: https -> ProxyFix makes request.scheme "https").
    app.secret_key = secret or os.getenv("SECRET_KEY") or os.urandom(16).hex()
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)

    class _Sessions(SecureCookieSessionInterface):
        def get_cookie_secure(self, app_):
            return request.scheme == "https"
    app.session_interface = _Sessions()

    # Composition root: the core objects are created once here and shared by the routes.
    registry = AttendanceRegistry(db_path or os.getenv("DB_PATH", str(BASE / "attendance.db")))
    roster = Roster.from_csv(roster_path or os.getenv("ROSTER_PATH", str(BASE / "roster" / "students.csv")))
    # No SECRET_KEY -> a random one per run: still safe, but codes change on restart.
    tokens = TokenManager(secret or os.getenv("SECRET_KEY") or os.urandom(16).hex(),
                          period_seconds=int(period or os.getenv("QR_PERIOD_SECONDS", 10)))
    trust = TrustEvaluator()
    reports = ReportGenerator()
    sheets = AttendanceSheet()
    state = {"counter": counter}

    # Context for the feature modules in features/ (comments, polls, summary, homework,
    # courses). Each module gets this object in register(app, ctx) and adds its own
    # Blueprint, its own SQLite tables and (optionally) extra Excel sheets.
    ctx = SimpleNamespace(
        base=BASE, registry=registry, roster=roster,
        db_path=db_path or os.getenv("DB_PATH", str(BASE / "attendance.db")),
        report_sheets=[],   # callables sid -> [(title, headers, rows)]
        features=[],
    )
    app.extensions["att_ctx"] = ctx

    def get_counter():
        # Lazy: the ML model is loaded only on the first photo, so the server starts fast
        # and still works (manual count) even if no model is installed.
        if state["counter"] is None:
            state["counter"] = build_counter(os.getenv("HEADCOUNT_PROVIDER", "auto"))
        return state["counter"]

    def err(msg, status=400, code="error"):
        # One error format for the whole API: the page shows `error`, tests check `code`.
        return jsonify({"ok": False, "code": code, "error": msg}), status

    def admin_session(sid):
        """Lecturer-only endpoints need the session's admin key."""
        # Why: the current QR token is served by /qr. If anyone could call it, a student
        # at home could fetch the live code and check in without being in class. The key
        # is created with the lecture and known only to the lecturer's and projector's pages.
        s = registry.get_session(sid)
        key = request.headers.get("X-Admin-Key") or request.args.get("key") or ""
        # Constant-time compare (no timing hints about the key); bytes so any text is safe.
        if not s or not hmac.compare_digest(key.encode("utf-8"), s.admin_key.encode("utf-8")):
            return None
        # FR-42: a lecture of an owned course refuses a logged-in user who is not the owner, even
        # with the key (the projector computer, not logged in, keeps working with the key).
        if not ctx.lecture_access_ok(s):
            return None
        return s

    ctx.admin_session, ctx.err = admin_session, err
    ctx.is_checked_in = registry.is_checked_in
    # Hooks the feature modules may replace (feature/accounts + courses): the roster of one
    # lecture, who is checking in, and the home page. Defaults = the original behaviour.
    ctx.roster_for = lambda sid: roster
    ctx.lecture_access_ok = lambda session: True

    def default_checkin_name(session, data):
        """(name, None) or (None, error response) for /api/attend."""
        name = (data.get("student_name") or "").strip()
        if not name:
            return None, err("חסר שם סטודנט.", code="missing_fields")
        if not ctx.roster_for(session.id).contains(name):
            return None, err("השם לא נמצא ברשימת הקורס.", code="unknown_student")
        return name, None
    ctx.checkin_name = default_checkin_name
    ctx.home = lambda: redirect("/lecturer")

    @app.errorhandler(413)
    def too_large(_e):
        # Same JSON error format as the API, so lecturer.html can show the message.
        return err("התמונה גדולה מדי (עד 15MB). אפשר לצלם שוב או להזין מספר ידנית.", 413, "too_large")

    # ---------------- pages ----------------
    @app.get("/")
    def home():
        return ctx.home()

    @app.get("/lecturer")
    def lecturer_page():
        return send_from_directory(BASE / "static", "lecturer.html")

    @app.get("/projector")
    def projector_page():
        return send_from_directory(BASE / "static", "projector.html")

    @app.get("/sheet")
    def sheet_page():
        return send_from_directory(BASE / "static", "sheet.html")

    @app.get("/scan")
    def scan_page():
        return send_from_directory(BASE / "static", "scan.html")

    @app.get("/static/<path:name>")
    def static_files(name):
        return send_from_directory(BASE / "static", name)

    # ---------------- public API ----------------
    @app.get("/api/roster")
    def api_roster():
        """Names for the student's name picker (public: names only, no IDs). ?sid=<lecture> or
        ?aid=<assignment> -> that course's OWN roster; nothing -> the global file (lectures without a course)."""
        sid, aid = request.args.get("sid"), request.args.get("aid")
        if sid and registry.get_session(sid):
            return jsonify({"names": ctx.roster_for(sid).names})
        hw = getattr(ctx, "homework", None)
        a = hw.repo.get_assignment(aid) if aid and hw else None
        if a and hasattr(ctx, "roster_of_course"):
            return jsonify({"names": ctx.roster_of_course(ctx.courses.get(a.course_id)).names})
        return jsonify({"names": roster.names})

    @app.get("/api/plugins")
    def api_plugins():
        """Feature scripts for a page: static/plugins/<feature>.<page>.js (see static/plugins.js)."""
        page = request.args.get("page", "")
        if not re.fullmatch(r"[a-z]{2,20}", page):
            return err("bad page")
        files = sorted((BASE / "static" / "plugins").glob(f"*.{page}.js"))
        return jsonify({"scripts": [f"/static/plugins/{f.name}" for f in files]})

    @app.get("/api/config")
    def api_config():
        """Public settings for the pages. public_base_url = the https address students use
        (PUBLIC_BASE_URL in .env, e.g. the cloudflared URL). Empty = the page's own origin."""
        return jsonify({"public_base_url": os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")})

    @app.post("/api/attend")
    def api_attend():
        """Student check-in. Body: {qr, student_name, device_id}.

        Checks in order: QR format -> lecture exists -> lecture open -> token fresh ->
        name in roster -> duplicate rules (AttendanceRegistry.register).
        """
        data = request.get_json(silent=True) or {}
        parsed = TokenManager.parse_payload(data.get("qr", ""))
        device = (data.get("device_id") or "").strip()
        if not parsed:
            return err("זה לא קוד נוכחות. כדי להצטרף לקורס, הזינו את קוד הקורס בדף הבית.", code="bad_qr")
        if not device:
            return err("חסר שם סטודנט.", code="missing_fields")
        sid, token = parsed
        session = registry.get_session(sid)
        if not session:
            return err("ההרצאה לא נמצאה.", 404, "no_session")
        if session.closed:
            return err("הרישום להרצאה הזו נסגר.", code="closed")
        if not tokens.is_valid(sid, token):
            return err("הקוד התחלף - סרקו שוב את הקוד שעל הלוח.", code="expired")
        name, problem = ctx.checkin_name(session, data)    # the account, or the name picker
        if problem:
            return problem
        try:
            registry.register(sid, name, device)
        except RegistrationError as e:
            # Scanning twice from your own phone is not an error for the student (200, ok);
            # the other rejections are conflicts (409).
            ok = e.code == "already_registered"
            return jsonify({"ok": ok, "code": e.code, "error": None if ok else e.message,
                            "message": e.message if ok else None}), (200 if ok else 409)
        return jsonify({"ok": True, "message": f"נרשמת בהצלחה, {name} ✔", "course": session.course})

    # ---------------- lecturer API ----------------
    @app.post("/api/sessions")
    def api_create_session():
        """Open a lecture. Returns its id and the admin key (only the lecturer gets it)."""
        data = request.get_json(silent=True) or {}
        s = registry.create_session(data.get("course", "Lecture"))
        return jsonify({"ok": True, "session_id": s.id, "admin_key": s.admin_key, "course": s.course})

    @app.get("/api/sessions/<sid>/qr")
    def api_qr(sid):
        """Current QR payload for the projector (polled every second). Admin key required."""
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        return jsonify({"payload": tokens.qr_payload(sid), "seconds_left": tokens.seconds_left(),
                        "period": tokens.period, "closed": s.closed, "scans": registry.count(sid)})

    @app.get("/api/sessions/<sid>/status")
    def api_status(sid):
        """Live dashboard data for the lecturer page: counts, trust verdict, recent names."""
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        regs = registry.registrations(sid)
        t = trust.evaluate(len(regs), s.headcount)
        return jsonify({
            "course": s.course, "closed": s.closed, "scans": len(regs),
            "roster_size": len(ctx.roster_for(sid).names), "headcount": s.headcount,
            "headcount_method": s.headcount_method,
            "trust": {"level": t.level, "score": t.score, "tolerance": t.tolerance, "message": t.message,
                      "hint": t.hint},
            "flags": len(registry.flags(sid)),
            "recent": [r.student_name for r in regs[-8:]][::-1],
        })

    @app.post("/api/sessions/<sid>/headcount")
    def api_headcount(sid):
        """Set the headcount: either a manual `count`, or a `photo` counted by the model."""
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        manual = request.form.get("count") or (request.get_json(silent=True) or {}).get("count")
        if manual not in (None, ""):
            try:
                n = int(manual)
                if n < 0:
                    raise ValueError
            except (TypeError, ValueError):
                return err("מספר לא תקין")
            registry.set_headcount(sid, n, "manual")
            return jsonify({"ok": True, "headcount": n, "method": "manual"})
        photo = request.files.get("photo")
        if not photo and "count" in request.form:
            # "שמור מספר" pressed with an empty field.
            return err("יש להזין מספר")
        if not photo:
            return err("לא התקבלה תמונה")
        try:
            counter = get_counter()
            # Privacy: the photo is read into memory, passed to the counter and dropped;
            # only the resulting number is stored.
            n = counter.count(photo.read())  # processed in memory, never saved
        except Exception as e:  # noqa: BLE001 - any model failure falls back to manual entry
            return err(f"הספירה נכשלה: {e}. אפשר להזין מספר ידנית.", 502, "headcount_failed")
        registry.set_headcount(sid, n, counter.name)
        return jsonify({"ok": True, "headcount": n, "method": counter.name})

    @app.post("/api/sessions/<sid>/close")
    def api_close(sid):
        """Close check-in for the lecture (later scans get code 'closed')."""
        if not admin_session(sid):
            return err("unauthorized", 403, "forbidden")
        registry.close_session(sid)
        return jsonify({"ok": True})

    @app.post("/api/sessions/<sid>/reopen")
    def api_reopen(sid):
        """FR-17: accept check-ins again after a close (existing check-ins stay)."""
        if not admin_session(sid):
            return err("unauthorized", 403, "forbidden")
        registry.reopen_session(sid)
        return jsonify({"ok": True})

    @app.get("/api/sessions/<sid>/sheet")
    def api_sheet(sid):
        """FR-15 online spreadsheet: every roster student (present/absent, time), counts, trust."""
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        regs = registry.registrations(sid)
        rows = sheets.rows(ctx.roster_for(sid), regs)
        t = trust.evaluate(len(regs), s.headcount)
        return jsonify({
            "course": s.course, "closed": s.closed,
            "summary": {**sheets.summary(rows), "scans": len(regs), "headcount": s.headcount},
            "trust": {"level": t.level, "score": t.score, "message": t.message, "hint": t.hint},
            "rows": [{"number": r.number, "name": r.name, "present": r.present,
                      "status": r.status, "time": r.time, "note": r.note} for r in rows],
        })

    @app.get("/api/sessions/<sid>/sheet.csv")
    def api_sheet_csv(sid):
        """The same table as CSV (opens in Google Sheets / Excel). Key may be in the URL."""
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        data = sheets.to_csv(sheets.rows(ctx.roster_for(sid), registry.registrations(sid)))
        return send_file(io.BytesIO(data), as_attachment=True, download_name=f"attendance_{s.id}.csv",
                         mimetype="text/csv")

    @app.get("/api/sessions/<sid>/report.xlsx")
    def api_report(sid):
        """Download the Excel report. The key may come in the URL (?key=) so a plain link works."""
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        regs = registry.registrations(sid)
        extra = [sheet for hook in ctx.report_sheets for sheet in hook(sid)]
        data = reports.build(s, regs, registry.flags(sid), ctx.roster_for(sid), trust.evaluate(len(regs), s.headcount),
                             extra_sheets=extra, events=registry.events(sid))
        return send_file(io.BytesIO(data), as_attachment=True,
                         download_name=f"attendance_{s.id}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # Feature modules: every features/<name>.py with register(app, ctx) is loaded.
    import features
    for m in sorted(pkgutil.iter_modules(features.__path__), key=lambda m: m.name):
        importlib.import_module(f"features.{m.name}").register(app, ctx)
        ctx.features.append(m.name)
    return app


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    # host 0.0.0.0 so phones on the same network / the cloudflared tunnel can reach it;
    # threaded=True so many students can check in at the same time.
    create_app().run(host="0.0.0.0", port=port, debug=False, threaded=True)
