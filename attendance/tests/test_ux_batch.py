"""UX fixes from Liel's manual testing (branch fix/ux-batch).
a) course switch clears the open lecture from the view; lecture card shows lecture + course name;
b) comments: per lecture only; answered hidden by default (toggle), nothing deleted (Excel keeps all);
c) empty course dashboard message; d) course access link; e) shared copy-button feedback;
f) projector layout: no overlap of panels and QR (split / closed modes, no scrollbars)."""
import io
import re

import pytest
from openpyxl import load_workbook

from app import BASE, create_app

ROSTER = ["דנה כהן", "יוסי לוי"]


def _read(rel):
    return (BASE / "static" / rel).read_text(encoding="utf-8")


def _func(src, name):
    start = src.index(f"function {name}(")
    i, depth = src.index("{", start), 0
    for j in range(i, len(src)):
        depth += {"{": 1, "}": -1}.get(src[j], 0)
        if depth == 0:
            return src[start:j + 1]


@pytest.fixture
def client(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\n" + "\n".join(ROSTER), encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10).test_client()


def _lecture(c, title):
    d = c.post("/api/sessions", json={"course": title}).get_json()
    return d["session_id"], {"X-Admin-Key": d["admin_key"]}, d["admin_key"]


def _checkin(c, sid, h, name, dev):
    qr = c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]
    assert c.post("/api/attend", json={"qr": qr, "student_name": name, "device_id": dev}).get_json()["ok"]


# ---------------- a) course switch + lecture card ----------------
def test_course_change_clears_open_lecture_from_view():
    html = _read("lecturer.html")
    f = _func(html, "showCourse")
    assert 'store.del("att_lecture")' in f and "courseId" in f
    assert "פתחו הרצאה חדשה בקורס" in html


def test_lecture_card_shows_lecture_and_course_name_and_top_new_button():
    html = _read("lecturer.html")
    assert 'id="lectureCourse"' in html and 'id="newBtnTop"' in html and 'id="newBtn"' in html
    assert "courseName" in _func(html, "showLive")


# ---------------- b) comments ----------------
def test_comments_of_one_lecture_never_appear_in_another(client):
    s1, h1, _ = _lecture(client, "הרצאה 1")
    s2, h2, _ = _lecture(client, "הרצאה 2")
    _checkin(client, s1, h1, "דנה כהן", "d1")
    _checkin(client, s2, h2, "יוסי לוי", "d2")
    assert client.post(f"/api/comments/{s1}", json={"name": "דנה כהן", "device_id": "d1", "text": "רק בהרצאה 1"}).status_code == 200
    assert client.post(f"/api/comments/{s2}", json={"name": "יוסי לוי", "device_id": "d2", "text": "רק בהרצאה 2"}).status_code == 200
    t1 = [c["text"] for c in client.get(f"/api/comments/{s1}", headers=h1).get_json()["items"]]
    t2 = [c["text"] for c in client.get(f"/api/comments/{s2}", headers=h2).get_json()["items"]]
    assert t1 == ["רק בהרצאה 1"] and t2 == ["רק בהרצאה 2"]
    for s, h in ((s1, h1), (s2, h2)):
        client.post(f"/api/comments/{s}/projector", headers=h, json={"on": True})
    p1 = [c["text"] for c in client.get(f"/api/comments/{s1}/projector", headers=h1).get_json()["items"]]
    assert p1 == ["רק בהרצאה 1"]
    assert client.get(f"/api/comments/{s1}", headers=h2).status_code == 403      # other lecture's key


def test_answered_comments_hidden_by_default_but_kept_in_excel(client):
    sid, h, key = _lecture(client, "הרצאה")
    _checkin(client, sid, h, "דנה כהן", "d1")
    client.post(f"/api/comments/{sid}", json={"name": "דנה כהן", "device_id": "d1", "text": "נענתה"})
    cid = client.get(f"/api/comments/{sid}", headers=h).get_json()["items"][0]["id"]
    client.post(f"/api/comments/{sid}/{cid}/answered", headers=h, json={"answered": True})
    assert client.get(f"/api/comments/{sid}", headers=h).get_json()["items"][0]["answered"] is True  # still there
    wb = load_workbook(io.BytesIO(client.get(f"/api/sessions/{sid}/report.xlsx?key={key}").data))
    rows = [[x.value for x in r] for r in wb["הערות"].iter_rows()]
    assert "נענה" in rows[0] and any("נענתה" in r and "כן" in r for r in rows[1:])
    js = _read("plugins/comments.lecturer.js")
    assert "לא נענו" in js and "בטל סימון" in js and 'let filter = "open"' in js   # ui-theme: filter tabs, answered hidden by default


# ---------------- c) d) e) course page, access link, copy ----------------
def test_empty_course_dashboard_message():
    assert "עדיין אין הרצאות בקורס" in _read("lecturer.html")


def test_course_access_link():
    html = _read("lecturer.html")
    assert "🔗 קישור כניסה לקורס" in html
    assert "שמרו את הקישור – זה המפתח שלכם לקורס. אל תשתפו אותו עם סטודנטים" in html
    assert re.search(r"#course=\$\{[^}]+\}&ckey=", html)                       # key in the URL fragment
    assert "function openCourseFromLink" in html and "history.replaceState" in html


def test_copy_buttons_share_one_feedback_helper():
    js = _read("plugins.js")
    f = _func(js.replace("global.ATT_COPY = function (", "function ATT_COPY("), "ATT_COPY")
    assert "✓ הועתק!" in f and "לא הועתק – סמנו והעתיקו ידנית" in f and "2000" in f and ".select()" in f
    assert "ATT_COPY(" in _read("plugins/homework.course.js") and "ATT_COPY(" in _read("lecturer.html")
    assert "navigator.clipboard" not in _read("plugins/homework.course.js")      # only via the helper


# ---------------- f) projector layout ----------------
def test_projector_layout_modes_without_overlap():
    css = (BASE / "static" / "style.css").read_text(encoding="utf-8")
    html = _read("projector.html")
    assert "function layout" in html and "has-panels" in html and "reg-closed" in html
    assert "MutationObserver" in html
    assert re.search(r"body\.has-panels[^{]*\.proj[^{]*\{", css)
    assert re.search(r"body\.reg-closed[^{]*\.proj[^{]*\{[^}]*display:\s*none", css)
    plug = re.search(r"\.proj-plugins \.card \{[^}]*\}", css).group(0)
    assert "overflow: hidden" in plug and "overflow: auto" not in plug and "max-height" not in plug
    assert "overflow: auto" not in _read("plugins/polls.projector.js")
    assert "position: fixed; bottom: 0" not in css                              # the old overlapping strip


def test_projector_shows_at_most_5_questions(client):
    sid, h, _ = _lecture(client, "הרצאה")
    _checkin(client, sid, h, "דנה כהן", "d1")
    board = client.application.extensions["att_ctx"].comments
    for i in range(7):
        board.add(sid, "דנה כהן", f"dev-{i}", f"שאלה {i}", False)        # different devices: no rate limit
    client.post(f"/api/comments/{sid}/projector", headers=h, json={"on": True})
    assert len(client.get(f"/api/comments/{sid}/projector", headers=h).get_json()["items"]) <= 5
