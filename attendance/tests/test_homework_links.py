"""Homework fixes (branch fix/homework-links):
1. student links use PUBLIC_BASE_URL (like the projector join QR) + copy button + QR code;
2. after check-in the scan page lists the open assignments of the lecture's course;
3. deadline: future only, at most 1 year ahead (Israel time); late submissions are accepted
   but marked "הוגש באיחור" for the lecturer and in the Excel sheet."""
import io
import json
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook

import core.homework as hw
from app import create_app
from core.homework import HomeworkError, HomeworkRepository

IL = ZoneInfo("Asia/Jerusalem")
NOW = "2026-11-30T12:00:00"
ROSTER = ["דנה כהן", "יוסי לוי"]


# ---------------- 3. deadline rules (core) ----------------
@pytest.mark.parametrize("deadline, error", [
    ("2026-11-29", "היום שבחרת (29/11/2026) כבר עבר. היום 30/11/2026."),
    ("2026-11-30T11:59", "השעה שבחרת (11:59) כבר עברה. השעה עכשיו 12:00 – יש לבחור שעה מאוחרת יותר."),
    ("2027-12-01", "המועד שבחרת רחוק מדי. אפשר לבחור עד שנה קדימה – עד 30/11/2027."),
    ("2026-11-30", None),            # today, end of day
    ("2026-11-30T12:30", None),
    ("2027-11-30", None),            # exactly one year ahead (end of that day)
])
def test_deadline_must_be_future_and_within_a_year(tmp_path, deadline, error):
    repo = HomeworkRepository(str(tmp_path / "h.db"))
    if error:
        with pytest.raises(HomeworkError) as e:
            repo.create_assignment("c", "t", "c", deadline, now=NOW)
        assert e.value.message == error
    else:
        assert repo.create_assignment("c", "t", "c", deadline, now=NOW).id


def test_now_is_israel_time():
    il = datetime.now(IL).replace(tzinfo=None)
    assert abs((datetime.fromisoformat(hw._now()) - il).total_seconds()) < 60


def test_late_submission_is_accepted_and_marked(tmp_path):
    repo = HomeworkRepository(str(tmp_path / "h.db"))
    a = repo.create_assignment("c", "t", "c", "2026-12-01T10:00", now=NOW)
    on_time = repo.submit(a.id, "דנה", "d1", "https://github.com/o/r", "", now="2026-12-01T09:59:59")
    late = repo.submit(a.id, "יוסי", "d2", "https://github.com/o/s", "", now="2026-12-01T10:00:01")
    assert not hw.is_late(a, on_time) and hw.is_late(a, late)


# ---------------- API ----------------
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "")
    roster = tmp_path / "s.csv"
    roster.write_text("name\n" + "\n".join(ROSTER), encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10)


def _course_lecture_assignment(c, deadline=None):
    d = c.post("/api/courses", json={"name": "מבוא"}).get_json()
    cid, h = d["course_id"], {"X-Course-Key": d["course_key"]}
    deadline = deadline or (datetime.now(IL) + timedelta(days=7)).strftime("%Y-%m-%d")
    aid = c.post(f"/api/courses/{cid}/assignments", headers=h,
                 json={"title": "תרגיל 1", "criteria": "OOP", "deadline": deadline}).get_json()["assignment_id"]
    lec = c.post(f"/api/courses/{cid}/sessions", headers=h, json={"title": "הרצאה"}).get_json()
    return cid, h, aid, lec


def _checkin(c, lec, name, device):
    qr = c.get(f"/api/sessions/{lec['session_id']}/qr", headers={"X-Admin-Key": lec["admin_key"]}).get_json()["payload"]
    assert c.post("/api/attend", json={"qr": qr, "student_name": name, "device_id": device}).get_json()["ok"]


@pytest.mark.parametrize("deadline, msg", [
    ("2020-01-01", f"השנה שבחרת (2020) כבר עברה. אפשר לבחור מ-{datetime.now(IL).year} ואילך."),
    ((datetime.now(IL) + timedelta(days=400)).strftime("%Y-%m-%d"), "המועד שבחרת רחוק מדי. אפשר לבחור עד שנה קדימה")])
def test_api_rejects_bad_deadline(app, deadline, msg):
    c = app.test_client()
    d = c.post("/api/courses", json={"name": "x"}).get_json()
    r = c.post(f"/api/courses/{d['course_id']}/assignments", headers={"X-Course-Key": d["course_key"]},
               json={"title": "t", "criteria": "c", "deadline": deadline})
    assert r.status_code == 400 and r.get_json()["error"].startswith(msg)


def test_late_submission_marked_for_lecturer_and_in_excel(app, monkeypatch):
    c = app.test_client()
    cid, h, aid, lec = _course_lecture_assignment(c)
    r = c.post(f"/api/homework/{aid}/submit", json={"name": "דנה כהן", "device_id": "d1",
                                                     "repo_url": "https://github.com/o/r"})
    assert r.status_code == 200 and not r.get_json().get("late")
    monkeypatch.setattr(hw, "_now", lambda: "2099-01-01T00:00:00")      # after the deadline
    r = c.post(f"/api/homework/{aid}/submit", json={"name": "יוסי לוי", "device_id": "d2",
                                                     "repo_url": "https://github.com/o/s"})
    assert r.status_code == 200 and r.get_json()["late"] is True and "הוגש באיחור" in r.get_json()["message"]
    subs = {s["name"]: s for s in c.get(f"/api/courses/{cid}/assignments/{aid}", headers=h).get_json()["submissions"]}
    assert subs["יוסי לוי"]["late"] is True and subs["יוסי לוי"]["late_text"] == "הוגש באיחור"
    assert subs["דנה כהן"]["late"] is False and subs["דנה כהן"]["late_text"] == ""
    wb = load_workbook(io.BytesIO(c.get(f"/api/sessions/{lec['session_id']}/report.xlsx?key={lec['admin_key']}").data))
    rows = [[x.value for x in row] for row in wb["מטלות"].iter_rows()]
    assert "הוגש באיחור" in rows[0] or any("הוגש באיחור" in json.dumps(r, ensure_ascii=False) for r in rows)
    yossi = next(r for r in rows if "יוסי לוי" in r)
    assert "הוגש באיחור" in yossi


# ---------------- 2. open assignments after check-in ----------------
def test_open_assignments_for_a_checked_in_student(app, monkeypatch):
    c = app.test_client()
    cid, h, aid, lec = _course_lecture_assignment(c)
    sid = lec["session_id"]
    url = f"/api/sessions/{sid}/homework"
    assert c.get(url, query_string={"name": "דנה כהן", "device_id": "d1"}).status_code == 403   # not checked in
    _checkin(c, lec, "דנה כהן", "d1")
    assert c.get(url, query_string={"name": "דנה כהן", "device_id": "other"}).status_code == 403
    d = c.get(url, query_string={"name": "דנה כהן", "device_id": "d1"}).get_json()
    assert [(x["id"], x["title"]) for x in d["assignments"]] == [(aid, "תרגיל 1")] and d["assignments"][0]["deadline"]
    monkeypatch.setattr(hw, "_now", lambda: "2099-01-01T00:00:00")      # deadline passed -> not "open"
    assert c.get(url, query_string={"name": "דנה כהן", "device_id": "d1"}).get_json()["assignments"] == []


def test_open_assignments_for_lecture_without_course(app):
    c = app.test_client()
    lec = c.post("/api/sessions", json={"course": "x"}).get_json()
    _checkin(c, lec, "דנה כהן", "d1")
    d = c.get(f"/api/sessions/{lec['session_id']}/homework", query_string={"name": "דנה כהן", "device_id": "d1"})
    assert d.status_code == 200 and d.get_json()["assignments"] == []


# ---------------- pages / plugins ----------------
def _js(app, name):
    return (app.extensions["att_ctx"].base / "static" / "plugins" / name).read_text(encoding="utf-8")


def test_scan_plugin_lists_open_assignments(app):
    js = _js(app, "homework.scan.js")
    assert 'ATT_ON("checkin"' in js and "/homework?" in js and "/homework/" in js
    assert "מטלות פתוחות בקורס" in js and "textContent" in js and "innerHTML" not in js
    assert "homework.scan.js" in json.dumps(app.test_client().get("/api/plugins?page=scan").get_json())


def test_course_plugin_builds_student_links_from_public_base_url(app):
    js = _js(app, "homework.course.js")
    assert 'fetch("/api/config")' in js and re.search(r"public_base_url\s*\|\|\s*location\.origin", js)
    assert "location.origin}/homework" not in js            # the old localhost bug
    assert "העתק קישור" in js and "QRCode" in js
    assert re.search(r"\.min\s*=", js) and re.search(r"\.max\s*=", js) and '"date")' in js and '"time")' in js
