"""fix/homework-course-scope: after check-in the phone lists ONLY the open assignments of the
CURRENT lecture's course (never another course's, never closed ones); a lecture without a course
lists none. Bug seen on an iPhone: course "אינפי" (no assignments) showed another course's ones."""
import re

import pytest

from app import BASE, create_app

ROSTER = ["דנה כהן", "יוסי לוי"]


@pytest.fixture
def c(tmp_path):
    r = tmp_path / "s.csv"
    r.write_text("name\n" + "\n".join(ROSTER), encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(r), secret="t", period=10).test_client()


def _course(c, name):
    d = c.post("/api/courses", json={"name": name}).get_json()
    return d["course_id"], {"X-Course-Key": d["course_key"], "Content-Type": "application/json"}


def _lecture(c, cid, h):
    d = c.post(f"/api/courses/{cid}/sessions", headers=h, json={"title": "הרצאה"}).get_json()
    return d["session_id"], {"X-Admin-Key": d["admin_key"]}


def _checkin(c, sid, ah, name, dev):
    qr = c.get(f"/api/sessions/{sid}/qr", headers=ah).get_json()["payload"]
    assert c.post("/api/attend", json={"qr": qr, "student_name": name, "device_id": dev}).get_json()["ok"]


def _open(c, sid, name, dev):
    return c.get(f"/api/sessions/{sid}/homework", query_string={"name": name, "device_id": dev}).get_json()


def test_only_the_current_lectures_course_and_only_open(c):
    a, ha = _course(c, "אינפי")
    b, hb = _course(c, "מבוא")
    for title in ("מטלה 10", "מטלה שבודקת", "מטלה סגורה"):
        c.post(f"/api/courses/{b}/assignments", headers=hb, json={"title": title, "criteria": "", "kind": "text",
               "deadline_date": "2027-01-05", "deadline_time": "10:00"})
    closed = [x for x in c.get(f"/api/courses/{b}/assignments", headers=hb).get_json()["assignments"]
              if x["title"] == "מטלה סגורה"][0]["id"]
    c.post(f"/api/courses/{b}/assignments/{closed}/close", headers=hb, json={"closed": True})
    sa, aha = _lecture(c, a, ha)
    sb, ahb = _lecture(c, b, hb)
    _checkin(c, sb, ahb, ROSTER[0], "phone")        # earlier lecture of course B on the same phone
    _checkin(c, sa, aha, ROSTER[0], "phone")        # now course A ("אינפי"), no assignments
    d = _open(c, sa, ROSTER[0], "phone")
    assert d["assignments"] == [] and d["course"] == "אינפי" and d["session_id"] == sa
    d = _open(c, sb, ROSTER[0], "phone")
    assert [x["title"] for x in d["assignments"]] == ["מטלה 10", "מטלה שבודקת"]     # never the closed one
    assert d["course"] == "מבוא"


def test_lecture_without_course_lists_nothing(c):
    b, hb = _course(c, "מבוא")
    c.post(f"/api/courses/{b}/assignments", headers=hb, json={"title": "x", "criteria": "", "kind": "text",
           "deadline_date": "2027-01-05", "deadline_time": "10:00"})
    d = c.post("/api/sessions", json={"course": "בלי קורס"}).get_json()
    _checkin(c, d["session_id"], {"X-Admin-Key": d["admin_key"]}, ROSTER[1], "p2")
    out = _open(c, d["session_id"], ROSTER[1], "p2")
    assert out["assignments"] == [] and out["course"] == ""


def test_phone_card_never_keeps_another_lectures_list():
    js = (BASE / "static" / "plugins" / "homework.scan.js").read_text(encoding="utf-8")
    assert "📝 מטלות פתוחות בקורס '${" in js and "אין מטלות פתוחות בקורס הזה" in js
    assert "if (!d.assignments || !d.assignments.length) return;" not in js      # the old early return
    assert re.search(r"d\.session_id\s*!==\s*", js)                              # stale answers are ignored
    assert 'cache: "no-store"' in js
