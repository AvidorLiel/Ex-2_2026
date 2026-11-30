"""Items 7-8: one roster per course (no more global roster for courses) and a one-to-one link between
a student account and a roster name. Synthetic names only."""
import io
import sqlite3

import pytest

from app import create_app
from core.courses import CourseRegistry

PW = "kafe4shachor"
GLOBAL = ["שם גלובלי אחד", "שם גלובלי שניים"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LECTURER_CODE", "TEST-CODE-1")
    r = tmp_path / "global.csv"
    r.write_text("name\n" + "\n".join(GLOBAL), encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(r), secret="t", period=10)


def account(app, email, name, role="student"):
    c = app.test_client()
    body = {"full_name": name, "email": email, "password": PW, "role": role}
    if role == "lecturer":
        body["lecturer_code"] = "TEST-CODE-1"
    assert c.post("/api/auth/register", json=body).get_json()["ok"]
    return c


def course_with_csv(lec, name, csv_text):
    d = lec.post("/api/courses", json={"name": name}).get_json()
    r = lec.post(f"/api/courses/{d['course_id']}/roster",
                 data={"file": (io.BytesIO(csv_text.encode("utf-8")), "r.csv")}, content_type="multipart/form-data")
    assert r.get_json()["ok"], r.get_json()
    return d


def roster(lec, cid):
    return lec.get(f"/api/courses/{cid}/roster").get_json()


# ---------------- 7. one roster per course ----------------
def test_roster_of_one_course_is_not_in_another(app):
    lec = account(app, "l@demo.local", "מרצה דמו", "lecturer")
    a = course_with_csv(lec, "קורס א", "name\nאלפא דמו\nבטא דמו\n")
    b = lec.post("/api/courses", json={"name": "קורס ב"}).get_json()
    assert [x["name"] for x in roster(lec, a["course_id"])["names"]] == ["אלפא דמו", "בטא דמו"]
    assert roster(lec, b["course_id"])["names"] == []
    sb = lec.post(f"/api/courses/{b['course_id']}/sessions", json={"title": "ה"}).get_json()
    sheet = lec.get(f"/api/sessions/{sb['session_id']}/sheet", headers={"X-Admin-Key": sb["admin_key"]}).get_json()
    assert sheet["rows"] == []                                     # neither A's names nor the global file
    names = app.test_client().get("/api/roster", query_string={"sid": sb["session_id"]}).get_json()["names"]
    assert names == []
    sa = lec.post(f"/api/courses/{a['course_id']}/sessions", json={"title": "ה"}).get_json()
    assert app.test_client().get("/api/roster", query_string={"sid": sa["session_id"]}).get_json()["names"] == \
        ["אלפא דמו", "בטא דמו"]


def test_lecture_without_course_keeps_the_global_file(app):
    assert app.test_client().get("/api/roster").get_json()["names"] == GLOBAL


def test_one_time_migration_copies_the_global_roster_to_existing_courses(tmp_path):
    db = str(tmp_path / "old.db")
    old = CourseRegistry(db)                                       # an "old" database: a course, no roster rows
    c = old.create_course("קורס ישן")
    con = sqlite3.connect(db)
    con.execute("DELETE FROM app_migrations")                      # as if created before the migration existed
    con.commit()
    reg = CourseRegistry(db)
    reg.migrate_global_roster(GLOBAL)
    assert reg.roster_names(c.id) == GLOBAL
    new = reg.create_course("קורס חדש")
    reg.migrate_global_roster(GLOBAL)                               # once only: new courses stay empty
    assert reg.roster_names(new.id) == [] and reg.roster_names(c.id) == GLOBAL


# ---------------- 8. account <-> roster name ----------------
@pytest.fixture
def setup(app):
    lec = account(app, "l@demo.local", "מרצה דמו", "lecturer")
    d = course_with_csv(lec, "קורס עם רשימה", "name,email\nאלפא דמו,\nבטא דמו,\nגמא דמו,Gamma@Demo.local\n")
    return lec, d


def test_claim_name_and_scan_with_the_linked_name(app, setup):
    lec, d = setup
    s = account(app, "s1@demo.local", "חשבון אחר לגמרי")
    r = s.post("/api/enroll", json={"code": d["join_code"]}).get_json()
    assert r["ok"] and r["needs_name"] is True and r["names"] == ["אלפא דמו", "בטא דמו"]   # gamma is taken by email? no - unclaimed only
    assert s.post(f"/api/courses/{d['course_id']}/claim", json={"name": "בטא  דמו"}).get_json()["ok"]  # normalised
    rows = {x["name"]: x["linked"] for x in roster(lec, d["course_id"])["names"]}
    assert rows["בטא דמו"] is True and rows["אלפא דמו"] is False
    sid = lec.post(f"/api/courses/{d['course_id']}/sessions", json={"title": "ה"}).get_json()
    qr = lec.get(f"/api/sessions/{sid['session_id']}/qr", headers={"X-Admin-Key": sid["admin_key"]}).get_json()["payload"]
    r = s.post("/api/attend", json={"qr": qr, "device_id": "p1", "student_name": "אלפא דמו"}).get_json()
    assert r["ok"] and "בטא דמו" in r["message"]                    # the LINKED name, whatever was sent


def test_double_claim_is_prevented_and_flagged(app, setup):
    lec, d = setup
    s1, s2 = account(app, "s1@demo.local", "חשבון 1"), account(app, "s2@demo.local", "חשבון 2")
    for s in (s1, s2):
        s.post("/api/enroll", json={"code": d["join_code"]})
    assert s1.post(f"/api/courses/{d['course_id']}/claim", json={"name": "אלפא דמו"}).get_json()["ok"]
    r = s1.post(f"/api/courses/{d['course_id']}/claim", json={"name": "בטא דמו"}).get_json()
    assert r["code"] == "already_linked"                            # one name per account per course
    r = s2.post(f"/api/courses/{d['course_id']}/claim", json={"name": "אלפא דמו"})
    assert r.status_code == 409 and "כבר מקושר" in r.get_json()["error"]
    flags = roster(lec, d["course_id"])["flags"]
    assert len(flags) == 1 and "אלפא דמו" in flags[0]["detail"]


def test_not_in_list_waits_and_approval_links(app, setup):
    lec, d = setup
    s = account(app, "s3@demo.local", "דלתא דמו")
    s.post("/api/enroll", json={"code": d["join_code"]})
    assert s.post(f"/api/courses/{d['course_id']}/pending").get_json()["ok"]
    pend = roster(lec, d["course_id"])["pending"]
    assert [p["full_name"] for p in pend] == ["דלתא דמו"]
    assert lec.post(f"/api/courses/{d['course_id']}/pending/{pend[0]['user_id']}/approve").get_json()["ok"]
    rows = {x["name"]: x["linked"] for x in roster(lec, d["course_id"])["names"]}
    assert rows["דלתא דמו"] is True and roster(lec, d["course_id"])["pending"] == []


def test_reject_pending(app, setup):
    lec, d = setup
    s = account(app, "s4@demo.local", "אפסילון דמו")
    s.post("/api/enroll", json={"code": d["join_code"]})
    s.post(f"/api/courses/{d['course_id']}/pending")
    uid = roster(lec, d["course_id"])["pending"][0]["user_id"]
    assert lec.post(f"/api/courses/{d['course_id']}/pending/{uid}/reject").get_json()["ok"]
    assert roster(lec, d["course_id"])["pending"] == [] and "אפסילון דמו" not in str(roster(lec, d["course_id"]))


def test_auto_link_by_email(app, setup):
    lec, d = setup
    s = account(app, "gamma@demo.local", "שם אחר בחשבון")
    r = s.post("/api/enroll", json={"code": d["join_code"]}).get_json()
    assert r["ok"] and r["needs_name"] is False and r["linked_name"] == "גמא דמו"
    r = roster(lec, d["course_id"])
    assert r["joined"] == 1 and r["total"] == 3 and "gamma" not in str(r["names"])   # no emails in the main view


def test_course_without_list_builds_it_from_joins(app):
    lec = account(app, "l@demo.local", "מרצה דמו", "lecturer")
    d = lec.post("/api/courses", json={"name": "בלי רשימה"}).get_json()
    s = account(app, "s5@demo.local", "זטא דמו")
    r = s.post("/api/enroll", json={"code": d["join_code"]}).get_json()
    assert r["needs_name"] is False and r["linked_name"] == "זטא דמו"
    assert [(x["name"], x["linked"]) for x in roster(lec, d["course_id"])["names"]] == [("זטא דמו", True)]


def test_unlink_and_other_lecturer_cannot(app, setup):
    lec, d = setup
    s = account(app, "s6@demo.local", "חשבון 6")
    s.post("/api/enroll", json={"code": d["join_code"]})
    s.post(f"/api/courses/{d['course_id']}/claim", json={"name": "אלפא דמו"})
    s.post(f"/api/courses/{d['course_id']}/pending")
    other = account(app, "l2@demo.local", "מרצה אחר", "lecturer")
    cid = d["course_id"]
    assert other.post(f"/api/courses/{cid}/roster/unlink", json={"name": "אלפא דמו"}).status_code == 403
    uid = roster(lec, cid)["names"][0]["user_id"] if "user_id" in roster(lec, cid)["names"][0] else "x"
    assert other.post(f"/api/courses/{cid}/pending/{uid}/approve").status_code == 403
    assert other.get(f"/api/courses/{cid}/roster").status_code == 403
    assert lec.post(f"/api/courses/{cid}/roster/unlink", json={"name": "אלפא דמו"}).get_json()["ok"]
    assert {x["name"]: x["linked"] for x in roster(lec, cid)["names"]}["אלפא דמו"] is False


def test_unlinked_student_cannot_check_in_yet(app, setup):
    lec, d = setup
    s = account(app, "s7@demo.local", "חשבון 7")
    s.post("/api/enroll", json={"code": d["join_code"]})
    sid = lec.post(f"/api/courses/{d['course_id']}/sessions", json={"title": "ה"}).get_json()
    qr = lec.get(f"/api/sessions/{sid['session_id']}/qr", headers={"X-Admin-Key": sid["admin_key"]}).get_json()["payload"]
    r = s.post("/api/attend", json={"qr": qr, "device_id": "p7"}).get_json()
    assert r["code"] == "no_roster_name" and "שמך" in r["error"]


def test_screens_for_roster_and_links():
    from app import BASE
    lec = (BASE / "static" / "lecturer.html").read_text(encoding="utf-8")
    for s in ("🔗 מקושר", "טרם הצטרף", "ביטול קישור", "הצטרפו", "ממתינים לאישור", "confirm(", "email"):
        assert s in lec, s
    stu = (BASE / "static" / "student.html").read_text(encoding="utf-8")
    assert "השם שלי לא ברשימה" in stu and "/claim" in stu and "NameMatch.matchNames" in stu
    assert "/scan?s=" in (BASE / "static" / "projector.html").read_text(encoding="utf-8")
    assert "?sid=" in (BASE / "static" / "scan.html").read_text(encoding="utf-8")
    assert "name,email" in (BASE / "roster" / "students.example.csv").read_text(encoding="utf-8-sig")
