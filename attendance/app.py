"""Smart Attendance - Flask web server (thin HTTP layer over the core classes).

Run:  python app.py          -> http://localhost:5000
"""
import io
import os
from pathlib import Path

from flask import Flask, jsonify, redirect, request, send_file, send_from_directory

from core.headcount import build_counter
from core.registry import AttendanceRegistry, RegistrationError
from core.report import ReportGenerator
from core.roster import Roster
from core.token_manager import TokenManager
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
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def create_app(db_path=None, roster_path=None, secret=None, counter=None, period=None):
    load_dotenv(BASE / ".env")
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024  # 15 MB photos

    registry = AttendanceRegistry(db_path or os.getenv("DB_PATH", str(BASE / "attendance.db")))
    roster = Roster.from_csv(roster_path or os.getenv("ROSTER_PATH", str(BASE / "roster" / "students.csv")))
    tokens = TokenManager(secret or os.getenv("SECRET_KEY") or os.urandom(16).hex(),
                          period_seconds=int(period or os.getenv("QR_PERIOD_SECONDS", 10)))
    trust = TrustEvaluator()
    reports = ReportGenerator()
    state = {"counter": counter}

    def get_counter():
        if state["counter"] is None:
            state["counter"] = build_counter(os.getenv("HEADCOUNT_PROVIDER", "auto"))
        return state["counter"]

    def err(msg, status=400, code="error"):
        return jsonify({"ok": False, "code": code, "error": msg}), status

    def admin_session(sid):
        """Lecturer-only endpoints need the session's admin key."""
        s = registry.get_session(sid)
        key = request.headers.get("X-Admin-Key") or request.args.get("key")
        if not s or key != s.admin_key:
            return None
        return s

    # ---------------- pages ----------------
    @app.get("/")
    def home():
        return redirect("/lecturer")

    @app.get("/lecturer")
    def lecturer_page():
        return send_from_directory(BASE / "static", "lecturer.html")

    @app.get("/projector")
    def projector_page():
        return send_from_directory(BASE / "static", "projector.html")

    @app.get("/scan")
    def scan_page():
        return send_from_directory(BASE / "static", "scan.html")

    @app.get("/static/<path:name>")
    def static_files(name):
        return send_from_directory(BASE / "static", name)

    # ---------------- public API ----------------
    @app.get("/api/roster")
    def api_roster():
        return jsonify({"names": roster.names})

    @app.post("/api/attend")
    def api_attend():
        data = request.get_json(silent=True) or {}
        parsed = TokenManager.parse_payload(data.get("qr", ""))
        name = (data.get("student_name") or "").strip()
        device = (data.get("device_id") or "").strip()
        if not parsed:
            return err("זה לא קוד נוכחות של המערכת.", code="bad_qr")
        if not name or not device:
            return err("חסר שם סטודנט.", code="missing_fields")
        sid, token = parsed
        session = registry.get_session(sid)
        if not session:
            return err("ההרצאה לא נמצאה.", 404, "no_session")
        if session.closed:
            return err("הרישום להרצאה הזו נסגר.", code="closed")
        if not tokens.is_valid(sid, token):
            return err("הקוד התחלף - סרקו שוב את הקוד שעל הלוח.", code="expired")
        if not roster.contains(name):
            return err("השם לא נמצא ברשימת הקורס.", code="unknown_student")
        try:
            registry.register(sid, name, device)
        except RegistrationError as e:
            ok = e.code == "already_registered"
            return jsonify({"ok": ok, "code": e.code, "error": None if ok else e.message,
                            "message": e.message if ok else None}), (200 if ok else 409)
        return jsonify({"ok": True, "message": f"נרשמת בהצלחה, {name} ✔", "course": session.course})

    # ---------------- lecturer API ----------------
    @app.post("/api/sessions")
    def api_create_session():
        data = request.get_json(silent=True) or {}
        s = registry.create_session(data.get("course", "Lecture"))
        return jsonify({"ok": True, "session_id": s.id, "admin_key": s.admin_key, "course": s.course})

    @app.get("/api/sessions/<sid>/qr")
    def api_qr(sid):
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        return jsonify({"payload": tokens.qr_payload(sid), "seconds_left": tokens.seconds_left(),
                        "period": tokens.period, "closed": s.closed, "scans": registry.count(sid)})

    @app.get("/api/sessions/<sid>/status")
    def api_status(sid):
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        regs = registry.registrations(sid)
        t = trust.evaluate(len(regs), s.headcount)
        return jsonify({
            "course": s.course, "closed": s.closed, "scans": len(regs),
            "roster_size": len(roster.names), "headcount": s.headcount,
            "headcount_method": s.headcount_method,
            "trust": {"level": t.level, "score": t.score, "tolerance": t.tolerance, "message": t.message},
            "flags": len(registry.flags(sid)),
            "recent": [r.student_name for r in regs[-8:]][::-1],
        })

    @app.post("/api/sessions/<sid>/headcount")
    def api_headcount(sid):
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
        if not photo:
            return err("לא התקבלה תמונה")
        try:
            counter = get_counter()
            n = counter.count(photo.read())  # processed in memory, never saved
        except Exception as e:  # noqa: BLE001 - any model failure falls back to manual entry
            return err(f"הספירה נכשלה: {e}. אפשר להזין מספר ידנית.", 502, "headcount_failed")
        registry.set_headcount(sid, n, counter.name)
        return jsonify({"ok": True, "headcount": n, "method": counter.name})

    @app.post("/api/sessions/<sid>/close")
    def api_close(sid):
        if not admin_session(sid):
            return err("unauthorized", 403, "forbidden")
        registry.close_session(sid)
        return jsonify({"ok": True})

    @app.get("/api/sessions/<sid>/report.xlsx")
    def api_report(sid):
        s = admin_session(sid)
        if not s:
            return err("unauthorized", 403, "forbidden")
        regs = registry.registrations(sid)
        data = reports.build(s, regs, registry.flags(sid), roster, trust.evaluate(len(regs), s.headcount))
        return send_file(io.BytesIO(data), as_attachment=True,
                         download_name=f"attendance_{s.id}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    return app


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    create_app().run(host="0.0.0.0", port=port, debug=False, threaded=True)
