"""feature/accounts: user accounts (student / lecturer), login with lockout, lecturer code, course
ownership + join code + enrollment, check-in / homework with the logged-in identity, role checks,
and old key links that keep working. Ideas (role dashboards, RBAC, honest states) credited to
Sagi Azuz's platform prototype - no code taken from it."""
import io

import pytest

from app import BASE, create_app
from core.accounts import LoginThrottle, UserRepository, AccountError

ROSTER = ["דנה כהן", "יוסי לוי"]
PW = "secret-123"


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("LECTURER_CODE", "LECT-42")

    def _make(roster=ROSTER):
        r = tmp_path / "s.csv"
        r.write_text("name\n" + "\n".join(roster), encoding="utf-8")
        return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(r), secret="t", period=10)
    return _make


@pytest.fixture
def app(make):
    return make()


def register(c, name, email, role="student", code=None, pw=PW):
    body = {"full_name": name, "email": email, "password": pw, "role": role}
    if code is not None:
        body["lecturer_code"] = code
    return c.post("/api/auth/register", json=body)


def login(c, email, pw=PW):
    return c.post("/api/auth/login", json={"email": email, "password": pw})


def lecturer(app, email="lec@x.il", name="ד\"ר מרצה"):
    c = app.test_client()
    assert register(c, name, email, "lecturer", "LECT-42").get_json()["ok"]
    return c


def student(app, email, name):
    c = app.test_client()
    assert register(c, name, email).get_json()["ok"]
    return c


def course(c, name="קורס א"):
    d = c.post("/api/courses", json={"name": name}).get_json()
    return d["course_id"], d


# ---------------- 3.1 users ----------------
def test_password_is_hashed_and_rules(tmp_path):
    repo = UserRepository(str(tmp_path / "u.db"))
    u = repo.create("נועה כהן", "Noa@X.il", "abcdefg1", "student")
    row = repo._conn.execute("SELECT password_hash FROM users").fetchone()[0]
    assert "abcdefg1" not in row and row.startswith(("scrypt:", "pbkdf2:"))
    assert u.email == "noa@x.il" and repo.check("noa@x.il", "abcdefg1").id == u.id
    with pytest.raises(AccountError) as e:
        repo.create("x y", "a@b.il", "short", "student")
    assert e.value.field == "password"
    with pytest.raises(AccountError) as e:
        repo.create("נועה", "noa@x.il", "abcdefg1", "student")
    assert e.value.code == "email_taken" and e.value.field == "email"


def test_register_login_logout_and_cookie_flags(app):
    c = app.test_client()
    r = register(c, "נועה כהן", "noa@x.il")
    assert r.status_code == 200
    cookie = r.headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert c.get("/api/me").get_json()["user"]["role"] == "student"
    c.post("/api/auth/logout")
    assert c.get("/api/me").get_json()["user"] is None
    assert login(c, "NOA@x.il").get_json()["ok"]


def test_login_messages(app):
    c = app.test_client()
    register(c, "נועה כהן", "noa@x.il")
    c.post("/api/auth/logout")
    r = login(c, "nobody@x.il").get_json()
    assert r["code"] == "no_account" and r["error"] == "אין חשבון עם המייל הזה. להירשם?" and r["field"] == "email"
    r = login(c, "noa@x.il", "wrong-pass").get_json()
    assert r["error"] == "סיסמה שגויה" and r["field"] == "password"


def test_lockout_after_5_failures_for_one_minute():
    t = [1000.0]
    th = LoginThrottle(clock=lambda: t[0])
    for _ in range(5):
        th.fail("a@b.il", "1.1.1.1")
    assert th.blocked_for("a@b.il", "1.1.1.1") == 60
    assert th.blocked_for("a@b.il", "2.2.2.2") == 0          # same email from another IP: not blocked
    t[0] += 61
    assert th.blocked_for("a@b.il", "1.1.1.1") == 0


def test_lockout_message_through_the_api(app):
    c = app.test_client()
    register(c, "נועה כהן", "noa@x.il")
    c.post("/api/auth/logout")
    for _ in range(5):
        login(c, "noa@x.il", "bad-pass-x")
    r = login(c, "noa@x.il")                                 # even the right password waits
    assert r.status_code == 429 and "נסו שוב בעוד" in r.get_json()["error"]


def test_lecturer_code(app, monkeypatch):
    c = app.test_client()
    r = register(c, "מרצה", "l@x.il", "lecturer", "nope").get_json()
    assert r["error"] == "קוד מרצה שגוי" and r["field"] == "lecturer_code"
    monkeypatch.setenv("LECTURER_CODE", "")
    r = register(c, "מרצה", "l@x.il", "lecturer", "").get_json()
    assert r["code"] == "lecturer_signup_disabled" and "קוד מרצה" in r["error"]


def test_env_example_has_lecturer_code():
    assert "LECTURER_CODE=" in (BASE / ".env.example").read_text(encoding="utf-8")


# ---------------- 3.3 ownership + role checks ----------------
def test_lecturer_sees_only_own_courses(app):
    a, b = lecturer(app, "a@x.il"), lecturer(app, "b@x.il")
    cid, d = course(a)
    assert d["join_code"] and len(d["join_code"]) == 6
    assert a.get(f"/api/courses/{cid}").status_code == 200
    assert b.get(f"/api/courses/{cid}").status_code == 403
    assert b.get(f"/api/courses/{cid}", headers={"X-Course-Key": d["course_key"]}).status_code == 403   # owned
    assert [x["id"] for x in a.get("/api/my/courses").get_json()["courses"]] == [cid]
    assert b.get("/api/my/courses").get_json()["courses"] == []
    assert b.post(f"/api/courses/{cid}/sessions", json={"title": "x"}).status_code == 403
    assert b.get(f"/api/courses/{cid}/assignments").status_code == 403


def test_student_cannot_use_lecturer_endpoints(app):
    a = lecturer(app)
    cid, d = course(a)
    s = student(app, "s@x.il", ROSTER[0])
    assert s.post("/api/courses", json={"name": "x"}).status_code == 403
    assert s.get(f"/api/courses/{cid}").status_code == 403
    assert s.get(f"/api/courses/{cid}", headers={"X-Course-Key": d["course_key"]}).status_code == 403
    assert s.get(f"/api/courses/{cid}/assignments").status_code == 403


def test_old_key_links_still_work_and_first_lecturer_claims(app):
    anon = app.test_client()
    cid, d = course(anon)                                   # old flow: no login, course key
    h = {"X-Course-Key": d["course_key"]}
    assert anon.get(f"/api/courses/{cid}", headers=h).status_code == 200
    a, b = lecturer(app, "a@x.il"), lecturer(app, "b@x.il")
    assert a.get(f"/api/courses/{cid}", headers=h).status_code == 200    # first logged-in lecturer -> owner
    assert b.get(f"/api/courses/{cid}", headers=h).status_code == 403
    assert cid in [x["id"] for x in a.get("/api/my/courses").get_json()["courses"]]


# ---------------- 3.4 / 3.5 enrollment + check-in ----------------
def _lecture(lec, cid):
    d = lec.post(f"/api/courses/{cid}/sessions", json={"title": "הרצאה 1"}).get_json()
    return d["session_id"], {"X-Admin-Key": d["admin_key"]}


def _qr(c, sid, h):
    return c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]


def test_enroll_and_check_in_with_account(app):
    lec = lecturer(app)
    cid, d = course(lec)
    sid, h = _lecture(lec, cid)
    s = student(app, "s@x.il", "תלמיד חדש")
    r = s.post("/api/attend", json={"qr": _qr(lec, sid, h), "device_id": "d1"}).get_json()
    assert r["code"] == "not_enrolled" and r["error"] == "אינך רשום/ה לקורס הזה. הזינו קוד הצטרפות"
    assert s.post("/api/enroll", json={"code": "zzzzzz"}).status_code == 404
    assert s.post("/api/enroll", json={"code": d["join_code"].lower()}).get_json()["ok"]
    r = s.post("/api/attend", json={"qr": _qr(lec, sid, h), "device_id": "d1"}).get_json()
    assert r["ok"] and "תלמיד חדש" in r["message"]                  # no name picker: the account is the identity
    s2 = student(app, "t@x.il", "מישהו אחר")
    s2.post("/api/enroll", json={"code": d["join_code"]})
    r = s2.post("/api/attend", json={"qr": _qr(lec, sid, h), "device_id": "d1"}).get_json()
    assert r["code"] == "device_used"                                # one account per device per lecture
    rows = lec.get(f"/api/sessions/{sid}/sheet", headers=h).get_json()["rows"]
    assert {x["name"] for x in rows} == {"תלמיד חדש", "מישהו אחר"}     # course roster = enrolled students


def test_guests_only_when_the_course_allows(app):
    lec = lecturer(app)
    cid, d = course(lec)
    sid, h = _lecture(lec, cid)
    anon = app.test_client()
    body = {"qr": _qr(lec, sid, h), "student_name": ROSTER[0], "device_id": "g1"}
    assert anon.post("/api/attend", json=body).get_json()["code"] == "login_required"
    assert lec.post(f"/api/courses/{cid}/settings", json={"allow_guests": True}).get_json()["ok"]
    lec.post(f"/api/courses/{cid}/roster", data={"file": (io.BytesIO("name\nדנה כהן\n".encode()), "r.csv")},
             content_type="multipart/form-data")
    body["qr"] = _qr(lec, sid, h)
    assert anon.post("/api/attend", json=body).get_json()["ok"]


def test_imported_roster_links_enrolled_student_with_same_name(app):
    lec = lecturer(app)
    cid, d = course(lec)
    r = lec.post(f"/api/courses/{cid}/roster", data={"file": (io.BytesIO("name\nדנה כהן\nיוסי לוי\n".encode()), "r.csv")},
                 content_type="multipart/form-data").get_json()
    assert r["ok"] and r["count"] == 2
    s = student(app, "dana@x.il", "דנה  כהן")
    s.post("/api/enroll", json={"code": d["join_code"]})
    sid, h = _lecture(lec, cid)
    names = [x["name"] for x in lec.get(f"/api/sessions/{sid}/sheet", headers=h).get_json()["rows"]]
    assert names == ["דנה כהן", "יוסי לוי"]                            # linked, not listed twice


def test_old_lecture_flow_without_login_unchanged(app):
    anon = app.test_client()
    d = anon.post("/api/sessions", json={"course": "x"}).get_json()
    qr = anon.get(f"/api/sessions/{d['session_id']}/qr", headers={"X-Admin-Key": d["admin_key"]}).get_json()["payload"]
    assert anon.post("/api/attend", json={"qr": qr, "student_name": ROSTER[0], "device_id": "x"}).get_json()["ok"]


# ---------------- 3.6 / 3.7 dashboards + homework identity ----------------
def test_pages_and_redirects(app):
    c = app.test_client()
    assert c.get("/").headers["Location"].endswith("/login")
    for p in ("/login", "/register"):
        assert c.get(p).status_code == 200
    lec = lecturer(app)
    assert lec.get("/").headers["Location"].endswith("/lecturer")
    s = student(app, "s@x.il", "סטודנט")
    assert s.get("/").status_code == 200 and "הקורסים שלי" in s.get("/").get_data(as_text=True)
    assert c.get("/join/ABC123").headers["Location"].endswith("/?join=ABC123")


def test_student_dashboard_and_homework_with_identity(app):
    lec = lecturer(app)
    cid, d = course(lec)
    sid, h = _lecture(lec, cid)
    s = student(app, "s@x.il", "תלמיד חדש")
    s.post("/api/enroll", json={"code": d["join_code"]})
    s.post("/api/attend", json={"qr": _qr(lec, sid, h), "device_id": "d1"})
    a = lec.post(f"/api/courses/{cid}/assignments", json={"title": "ת1", "criteria": "", "kind": "text",
                 "deadline_date": "2027-01-05", "deadline_time": "10:00"}).get_json()
    r = s.post(f"/api/homework/{a['assignment_id']}/submit", json={"device_id": "d1", "text": "תשובה"}).get_json()
    assert r["ok"]
    other = student(app, "o@x.il", "זר")
    r = other.post(f"/api/homework/{a['assignment_id']}/submit", json={"device_id": "d9", "text": "x"})
    assert r.status_code == 403                                      # not enrolled in this course
    dash = s.get("/api/me/dashboard").get_json()
    c0 = dash["courses"][0]
    assert c0["name"] == "קורס א" and c0["attendance"] == {"present": 1, "total": 1, "percent": 100}
    assert c0["assignments"][0]["title"] == "ת1" and c0["assignments"][0]["submitted"] is True
    assert "זר" not in str(dash)
    assert other.get("/api/me/dashboard").get_json()["courses"] == []


def test_ai_content_is_labelled():
    label = "✨ נוצר על ידי AI – יש לבדוק"
    for f in ("plugins/summary.lecturer.js", "plugins/homework.course.js", "homework.html", "student.html"):
        assert label in (BASE / "static" / f).read_text(encoding="utf-8"), f


def test_logout_button_on_pages():
    js = (BASE / "static" / "auth.js").read_text(encoding="utf-8")
    assert "התנתקות" in js and "/api/auth/logout" in js
    for f in ("lecturer.html", "student.html", "scan.html", "homework.html"):
        assert '/static/auth.js' in (BASE / "static" / f).read_text(encoding="utf-8"), f


def test_seed_script_uses_only_invented_people():
    src = (BASE / "tools" / "seed_demo.py").read_text(encoding="utf-8")
    assert "students.csv" not in src and "demo" in src.lower() and "print(" in src


# ---------------- fix/homework-course-scope, also with accounts ----------------
def test_logged_in_student_sees_only_open_assignments_of_own_courses_and_current_lecture(app):
    lec = lecturer(app)
    a, da = course(lec, "אינפי")
    b, db = course(lec, "מבוא")
    other_lec = lecturer(app, "other@x.il")
    x, dx = course(other_lec, "קורס של מישהו אחר")
    for cid, owner, titles in ((b, lec, ("מטלה 10", "מטלה שבודקת", "מטלה סגורה")), (x, other_lec, ("זרה",))):
        for t in titles:
            owner.post(f"/api/courses/{cid}/assignments", json={"title": t, "criteria": "", "kind": "text",
                       "deadline_date": "2027-01-05", "deadline_time": "10:00"})
    closed = [i for i in lec.get(f"/api/courses/{b}/assignments").get_json()["assignments"] if i["title"] == "מטלה סגורה"][0]
    lec.post(f"/api/courses/{b}/assignments/{closed['id']}/close", json={"closed": True})
    s = student(app, "s@x.il", "תלמיד")
    for d in (da, db):
        s.post("/api/enroll", json={"code": d["join_code"]})
    sb, hb = _lecture(lec, b)
    sa, ha = _lecture(lec, a)
    s.post("/api/attend", json={"qr": _qr(lec, sb, hb), "device_id": "p"})
    assert s.post("/api/attend", json={"qr": _qr(lec, sa, ha), "device_id": "p"}).get_json()["ok"]
    # check-in page: only the CURRENT lecture's course (the account is the identity, any name ignored)
    d = s.get(f"/api/sessions/{sa}/homework", query_string={"name": "whatever", "device_id": "p"}).get_json()
    assert d["assignments"] == [] and d["course"] == "אינפי"
    d = s.get(f"/api/sessions/{sb}/homework", query_string={"device_id": "p"}).get_json()
    assert [i["title"] for i in d["assignments"]] == ["מטלה 10", "מטלה שבודקת"]
    # dashboard: only open assignments, only courses the student is enrolled in
    dash = {c["name"]: c for c in s.get("/api/me/dashboard").get_json()["courses"]}
    assert set(dash) == {"אינפי", "מבוא"}
    assert dash["אינפי"]["assignments"] == []
    assert [i["title"] for i in dash["מבוא"]["assignments"]] == ["מטלה 10", "מטלה שבודקת"]
