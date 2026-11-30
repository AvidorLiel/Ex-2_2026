"""Courses (branch feature/courses): a course has a name and a secret course key; lectures
belong to a course; a course dashboard lists its lectures and an attendance summary across
lectures (Excel sheet "סיכום קורס"). Without the course key nothing of the course is visible."""
import io

import pytest
from openpyxl import load_workbook

from app import create_app
from core.courses import CourseRegistry, CourseSummary


# ---------------- core ----------------
def test_course_registry_create_check_key_and_link(tmp_path):
    reg = CourseRegistry(str(tmp_path / "c.db"))
    c = reg.create_course("  מבוא להנדסת תוכנה ")
    assert c.name == "מבוא להנדסת תוכנה" and len(c.key) >= 16 and c.id
    assert reg.check_key(c.id, c.key) and not reg.check_key(c.id, "wrong") and not reg.check_key("x", c.key)
    reg.add_session(c.id, "s1")
    reg.add_session(c.id, "s2")
    assert reg.session_ids(c.id) == ["s1", "s2"] and reg.course_of("s2") == c.id and reg.course_of("zz") is None


@pytest.mark.parametrize("name", ["", "   ", "x" * 121])
def test_course_name_is_validated(tmp_path, name):
    with pytest.raises(ValueError):
        CourseRegistry(str(tmp_path / "c.db")).create_course(name)


def test_course_summary_counts_each_student_across_lectures():
    rows = CourseSummary().rows(["דנה", "יוסי", "מאיה"], [["דנה", "יוסי"], ["דנה"], [], ["דנה", "מאיה"]])
    assert rows == [["דנה", "✔", "✔", "", "✔", 3, "75%"],
                    ["יוסי", "✔", "", "", "", 1, "25%"],
                    ["מאיה", "", "", "", "✔", 1, "25%"]]
    assert CourseSummary().rows(["א"], []) == [["א", 0, "0%"]]


# ---------------- API ----------------
@pytest.fixture
def client(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\nדנה כהן\nיוסי לוי\n", encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t",
                      period=10).test_client()


def _course(c, name="מבוא"):
    d = c.post("/api/courses", json={"name": name}).get_json()
    return d["course_id"], d["course_key"]


def test_create_course_and_open_lectures_in_it(client):
    cid, ckey = _course(client)
    h = {"X-Course-Key": ckey}
    d = client.post(f"/api/courses/{cid}/sessions", headers=h, json={"title": "הרצאה 1"}).get_json()
    assert d["ok"] and d["admin_key"] and d["course_id"] == cid
    qr = client.get(f"/api/sessions/{d['session_id']}/qr",
                    headers={"X-Admin-Key": d["admin_key"]}).get_json()["payload"]
    assert client.post("/api/attend", json={"qr": qr, "student_name": "דנה כהן", "device_id": "x"}).get_json()["ok"]
    dash = client.get(f"/api/courses/{cid}", headers=h).get_json()
    assert dash["name"] == "מבוא" and len(dash["lectures"]) == 1
    lec = dash["lectures"][0]
    assert lec["session_id"] == d["session_id"] and lec["scans"] == 1 and lec["admin_key"] == d["admin_key"]
    assert dash["summary"]["headers"][0] == "שם הסטודנט"
    assert dash["summary"]["rows"][0][:2] == ["דנה כהן", "✔"]


def test_course_isolation_between_lecturers(client):
    cid, ckey = _course(client, "קורס של מרצה א")
    other_cid, other_key = _course(client, "קורס של מרצה ב")
    for bad in ({}, {"X-Course-Key": "wrong"}, {"X-Course-Key": other_key}):
        assert client.get(f"/api/courses/{cid}", headers=bad).status_code == 403
        assert client.post(f"/api/courses/{cid}/sessions", headers=bad, json={}).status_code == 403
    assert client.get(f"/api/courses/{cid}/report.xlsx?key={other_key}").status_code == 403
    assert client.get("/api/courses/nosuch", headers={"X-Course-Key": ckey}).status_code == 403


def test_course_report_has_course_summary_sheet(client):
    cid, ckey = _course(client)
    _import_roster(client, cid, ckey, ["דנה כהן", "יוסי לוי"])
    client.post(f"/api/courses/{cid}/sessions", headers={"X-Course-Key": ckey}, json={"title": "ה1"})
    r = client.get(f"/api/courses/{cid}/report.xlsx?key={ckey}")
    assert r.status_code == 200 and f"course_{cid}.xlsx" in r.headers["Content-Disposition"]
    ws = load_workbook(io.BytesIO(r.data))["סיכום קורס"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "שם הסטודנט"
    assert [ws.cell(row=i, column=1).value for i in (2, 3)] == ["דנה כהן", "יוסי לוי"]


def test_course_name_required(client):
    assert client.post("/api/courses", json={"name": " "}).status_code == 400


def test_old_flow_without_course_still_works(client):
    d = client.post("/api/sessions", json={"course": "ישן"}).get_json()
    assert d["ok"] and client.get(f"/api/sessions/{d['session_id']}/status",
                                  headers={"X-Admin-Key": d["admin_key"]}).status_code == 200


def test_pages(client):
    lec = client.get("/lecturer").get_data(as_text=True)
    for s in ('id="courseSelect"', 'id="newCourseBtn"', 'id="courseDashLink"', "att_courses", "X-Course-Key"):
        assert s in lec, s
    course_page = client.get("/course").get_data(as_text=True)
    assert "סיכום קורס" in course_page and '"X-Course-Key"' in course_page and "textContent" in course_page


def _import_roster(client, cid, key, names):
    """Items 7-8: a course uses ITS OWN roster (CSV import), no longer the global file."""
    import io as _io
    csv = ("name\n" + "\n".join(names) + "\n").encode("utf-8")
    r = client.post(f"/api/courses/{cid}/roster", headers={"X-Course-Key": key},
                    data={"file": (_io.BytesIO(csv), "r.csv")}, content_type="multipart/form-data")
    assert r.get_json()["ok"]
