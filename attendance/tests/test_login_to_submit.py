"""A student who is not logged in opens an assignment of a course that needs accounts: a clear message
with login / register buttons, and back to the same page after login / sign-up (next = internal
paths only - no open redirect)."""
import re

from app import BASE, create_app

MSG = "כדי להגיש מטלה צריך להתחבר. אין לך חשבון? ההרשמה לוקחת דקה."


def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("LECTURER_CODE", "TEST-CODE-1")
    app = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t")
    lec = app.test_client()
    lec.post("/api/auth/register", json={"full_name": "מרצה דמו", "email": "l@demo.local", "password": "kafe4shachor",
                                         "role": "lecturer", "lecturer_code": "TEST-CODE-1"})
    cid = lec.post("/api/courses", json={"name": "דמו"}).get_json()["course_id"]
    aid = lec.post(f"/api/courses/{cid}/assignments", json={"title": "ת1", "criteria": "", "kind": "text",
                   "deadline_date": "2027-01-05", "deadline_time": "10:00"}).get_json()["assignment_id"]
    return app, lec, cid, aid


def test_info_says_login_is_needed_and_submit_is_refused(tmp_path, monkeypatch):
    app, lec, cid, aid = _setup(tmp_path, monkeypatch)
    anon = app.test_client()
    assert anon.get(f"/api/homework/{aid}/info").get_json()["requires_login"] is True
    r = anon.post(f"/api/homework/{aid}/submit", json={"name": "x", "device_id": "d", "text": "t"})
    assert r.status_code == 401 and r.get_json()["code"] == "login_required"
    lec.post(f"/api/courses/{cid}/settings", json={"allow_guests": True})
    assert anon.get(f"/api/homework/{aid}/info").get_json()["requires_login"] is False


def test_page_shows_message_with_both_buttons_and_next():
    html = (BASE / "static" / "homework.html").read_text(encoding="utf-8")
    assert MSG in html and 'id="loginBox"' in html
    assert "/login?next=" in html and "/register?next=" in html and "requires_login" in html


def _safe(next_value):
    """Python twin of ATT_SAFE_NEXT in plugins.js (same regex)."""
    return next_value if re.match(r"^/(?![/\\])[^\s]*$", next_value or "") else "/"


def test_next_allows_only_internal_paths():
    js = (BASE / "static" / "plugins.js").read_text(encoding="utf-8")
    assert "ATT_SAFE_NEXT" in js and r"/^\/(?![\/\\])[^\s]*$/" in js
    for page in ("login.html", "register.html"):
        assert "ATT_SAFE_NEXT(" in (BASE / "static" / page).read_text(encoding="utf-8"), page
    assert _safe("/homework/ab12") == "/homework/ab12"
    for bad in ("//evil.example", "/\\evil.example", "https://evil.example", "javascript:alert(1)", ""):
        assert _safe(bad) == "/", bad
