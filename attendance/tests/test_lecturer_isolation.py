"""feature/accounts - FR-42 isolation between lecturers: a lecturer sees and manages only the courses
they own - course, lecture (attendance, comments, polls, Excel) and assignment endpoints answer 403 to
another lecturer, even if that lecturer somehow has a lecture's admin key. An old course without an
owner goes to the first logged-in lecturer who opens it with its key; a student sees only the courses
they enrolled in."""
import re

import pytest

from app import BASE, create_app

PW = "secret-123"
REPO = BASE.parent


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LECTURER_CODE", "TEST-CODE-1")
    r = tmp_path / "s.csv"
    r.write_text("name\nסטודנט דמו\n", encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(r), secret="t", period=10)


def account(app, email, role="lecturer", name="משתמש דמו"):
    c = app.test_client()
    body = {"full_name": name, "email": email, "password": PW, "role": role}
    if role == "lecturer":
        body["lecturer_code"] = "TEST-CODE-1"
    assert c.post("/api/auth/register", json=body).get_json()["ok"]
    return c


@pytest.fixture
def two(app):
    a, b = account(app, "a@demo.local"), account(app, "b@demo.local")
    d = b.post("/api/courses", json={"name": "הקורס של B"}).get_json()
    cid = d["course_id"]
    lec = b.post(f"/api/courses/{cid}/sessions", json={"title": "הרצאה של B"}).get_json()
    b.post(f"/api/polls/{lec['session_id']}", headers={"X-Admin-Key": lec["admin_key"]},
           json={"question": "שאלה?", "options": ["כן", "לא"]})
    b.post(f"/api/courses/{cid}/assignments", json={"title": "מטלה של B", "criteria": "", "kind": "text",
           "deadline_date": "2027-01-05", "deadline_time": "10:00"})
    return a, b, cid, d, lec


def test_lecturer_a_does_not_see_b_in_the_list(two):
    a, b, cid, d, lec = two
    assert all(c["id"] != cid for c in a.get("/api/my/courses").get_json()["courses"])
    assert [c["id"] for c in b.get("/api/my/courses").get_json()["courses"]] == [cid]


def test_lecturer_a_gets_403_everywhere_in_b_course(two):
    a, b, cid, d, lec = two
    sid = lec["session_id"]
    ck = {"X-Course-Key": d["course_key"]}
    for url in (f"/api/courses/{cid}", f"/api/courses/{cid}/assignments", f"/api/courses/{cid}/report.xlsx"):
        assert a.get(url, headers=ck).status_code == 403, url
    assert a.post(f"/api/courses/{cid}/settings", json={"allow_guests": True}).status_code == 403
    # lecture endpoints: even WITH the lecture's admin key a logged-in lecturer who is not the owner is refused
    ak = {"X-Admin-Key": lec["admin_key"]}
    for url in (f"/api/sessions/{sid}/status", f"/api/sessions/{sid}/sheet", f"/api/sessions/{sid}/report.xlsx",
                f"/api/sessions/{sid}/qr", f"/api/comments/{sid}", f"/api/polls/{sid}/results"):
        assert a.get(url, headers=ak).status_code == 403, url
        assert b.get(url, headers=ak).status_code == 200, url               # the owner still works
    assert a.post(f"/api/sessions/{sid}/close", headers=ak).status_code == 403
    # the projector computer (not logged in) keeps working with the admin key
    assert b.application.test_client().get(f"/api/sessions/{sid}/qr", headers=ak).status_code == 200


def test_old_course_first_lecturer_becomes_owner_second_is_blocked(app):
    anon = app.test_client()
    d = anon.post("/api/courses", json={"name": "קורס ישן"}).get_json()
    h = {"X-Course-Key": d["course_key"]}
    a, b = account(app, "a@demo.local"), account(app, "b@demo.local")
    assert a.get(f"/api/courses/{d['course_id']}", headers=h).get_json()["owned"] is True
    assert b.get(f"/api/courses/{d['course_id']}", headers=h).status_code == 403
    assert anon.get(f"/api/courses/{d['course_id']}", headers=h).status_code == 403   # owned now: key alone is not enough


def test_student_sees_only_enrolled_courses(two, app):
    a, b, cid, d, lec = two
    other = a.post("/api/courses", json={"name": "הקורס של A"}).get_json()
    s = account(app, "s@demo.local", "student", "סטודנט דמו")
    s.post("/api/enroll", json={"code": other["join_code"]})
    names = [c["name"] for c in s.get("/api/my/courses").get_json()["courses"]]
    assert names == ["הקורס של A"]
    assert [c["name"] for c in s.get("/api/me/dashboard").get_json()["courses"]] == ["הקורס של A"]
    assert "key" not in s.get("/api/my/courses").get_json()["courses"][0]            # a student never gets the key


def test_lecturer_page_explains_ownership():
    html = (BASE / "static" / "lecturer.html").read_text(encoding="utf-8")
    assert ("מוצגים כאן רק הקורסים שבבעלותך. מרצים אחרים לא רואים אותם. קורס שנוצר לפני מערכת החשבונות "
            "עובר לבעלות המרצה הראשון שפותח אותו בקישור הכניסה שלו.") in html
    assert re.search(r'id="ownInfo" class="hint', html)                                # info text, not a button
    assert 'id="noOwnCourses"' in html and "➕ קורס חדש" in html and "קישור הכניסה" in html
    assert "accountMode" in html                                                     # logged in: only the server list


def test_seed_has_second_lecturer_and_stays_idempotent():
    src = (BASE / "tools" / "seed_demo.py").read_text(encoding="utf-8")
    assert "lecturer2@demo.local" in src and "מבני נתונים – דמו" in src


def test_seed_runs_twice_without_duplicates(tmp_path, monkeypatch):
    import importlib.util
    monkeypatch.setenv("DB_PATH", str(tmp_path / "seed.db"))
    monkeypatch.setenv("ROSTER_PATH", str(tmp_path / "none.csv"))
    spec = importlib.util.spec_from_file_location("seed_demo", BASE / "tools" / "seed_demo.py")
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    seed.main()
    seed.main()
    import sqlite3
    con = sqlite3.connect(tmp_path / "seed.db")
    assert con.execute("SELECT COUNT(*) FROM users WHERE role='lecturer'").fetchone()[0] == 2
    assert con.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0] == 15
    assert con.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 2
    owners = con.execute("SELECT COUNT(DISTINCT owner_id) FROM courses").fetchone()[0]
    assert owners == 2
    second = con.execute("SELECT c.id FROM courses c JOIN users u ON u.id=c.owner_id "
                         "WHERE u.email='lecturer2@demo.local'").fetchone()[0]
    assert 2 <= con.execute("SELECT COUNT(*) FROM course_members WHERE course_id=?", (second,)).fetchone()[0] <= 3


def test_readme_roles_section_without_secrets():
    text = (REPO / "README.md").read_text(encoding="utf-8")
    assert "## 👥 משתמשים, תפקידים והרשאות" in text
    for s in ("אורח", "סטודנט", "מרצה בעל הקורס", "צפייה בקורס", "סריקת נוכחות", "הערות", "סקרים", "הגשת מטלה",
              "יצירת מטלה", "דוח Excel", "הגדרות קורס", "lecturer2@demo.local", "student01", "student15",
              "seed_demo.py", "LECTURER_CODE"):
        assert s in text, s
    assert not re.search(r"LECTURER_CODE=\S", text)                                   # never a real value
    assert not re.search(r"(GEMINI_API_KEY|SECRET_KEY)=\S", text)
