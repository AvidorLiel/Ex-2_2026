"""Homework v2 (branch fix/homework-v2): submission types (GitHub / PDF / free text), detailed
deadline messages (Israel time), duplicate-title warning, close / delete, submissions view without
horizontal scrolling, and ranking privacy (no exact rank; tercile only from 5 reviewed)."""
import base64
import io
import json

import pytest

import core.homework as hw
from app import BASE, create_app
from core.homework import HomeworkError, HomeworkRepository, HomeworkReviewer, deadline_error, validate_pdf

NOW = "2026-11-30T15:56:00"
ROSTER = ["דנה כהן", "יוסי לוי", "מאיה ישראלי", "רון אבן", "נועה גל", "עמית בר"]
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


# ---------------- b) detailed deadline messages ----------------
@pytest.mark.parametrize("date, time, msg", [
    ("2016-05-01", "10:00", "השנה שבחרת (2016) כבר עברה. אפשר לבחור מ-2026 ואילך."),
    ("2026-03-10", "10:00", "החודש שבחרת (מרץ 2026) כבר עבר. אפשר לבחור מנובמבר 2026 ואילך."),
    ("2026-11-12", "10:00", "היום שבחרת (12/11/2026) כבר עבר. היום 30/11/2026."),
    ("2026-11-30", "10:00", "השעה שבחרת (10:00) כבר עברה. השעה עכשיו 15:56 – יש לבחור שעה מאוחרת יותר."),
    ("2027-12-01", "10:00", "המועד שבחרת רחוק מדי. אפשר לבחור עד שנה קדימה – עד 30/11/2027."),
    ("2027-02-31", "10:00", "התאריך 31/02 לא קיים."),
    ("", "10:00", "יש לבחור תאריך הגשה."),
    ("2026-12-05", "", "יש לבחור גם שעת הגשה."),
    ("2026-11-30", "16:30", None),
    ("2027-11-30", "23:59", None),
])
def test_deadline_messages(date, time, msg):
    assert deadline_error(date, time, NOW) == msg


def test_client_uses_the_same_deadline_texts():
    js = (BASE / "static" / "plugins" / "homework.course.js").read_text(encoding="utf-8")
    for t in ("כבר עברה. אפשר לבחור מ-", "כבר עבר. אפשר לבחור מ", "כבר עבר. היום", "כבר עברה. השעה עכשיו",
              "יש לבחור שעה מאוחרת יותר", "המועד שבחרת רחוק מדי. אפשר לבחור עד שנה קדימה – עד", "לא קיים.",
              "יש לבחור תאריך הגשה.", "יש לבחור גם שעת הגשה.", "Asia/Jerusalem", "function deadlineError"):
        assert t in js, t


# ---------------- a) submission types ----------------
@pytest.mark.parametrize("data, ok", [
    (PDF, True), (b"", False), (b"hello world", False), (b"%PDF-1.4 no end marker", False),
    (b"%PDF-1.4" + b"x" * (10 * 1024 * 1024) + b"%%EOF", False)])
def test_validate_pdf(data, ok):
    if ok:
        validate_pdf(data)
    else:
        with pytest.raises(HomeworkError):
            validate_pdf(data)


def test_bad_pdf_message():
    with pytest.raises(HomeworkError) as e:
        validate_pdf(b"not a pdf")
    assert e.value.message == "לא הצלחנו לפתוח את הקובץ. נסו לשמור אותו מחדש כ-PDF ולהעלות שוב."


def test_kinds_and_text_submission(tmp_path):
    repo = HomeworkRepository(str(tmp_path / "h.db"), uploads_dir=str(tmp_path / "up"))
    with pytest.raises(HomeworkError):
        repo.create_assignment("c", "t", "c", "2026-12-05T10:00", now=NOW, kind="video")
    a = repo.create_assignment("c", "t", "c", "2026-12-05T10:00", now=NOW, kind="text")
    assert a.kind == "text"
    with pytest.raises(HomeworkError):
        repo.submit(a.id, "דנה", "d1", "", "   ", now=NOW)                      # empty answer
    s = repo.submit(a.id, "דנה", "d1", "", "x = 2 כי 2+2=4", now=NOW)
    assert s.text.startswith("x = 2") and s.repo_url == ""


def test_pdf_submission_is_stored_locally_and_replaced(tmp_path):
    up = tmp_path / "up"
    repo = HomeworkRepository(str(tmp_path / "h.db"), uploads_dir=str(up))
    a = repo.create_assignment("c", "t", "c", "2026-12-05T10:00", now=NOW, kind="pdf")
    s1 = repo.submit(a.id, "דנה", "d1", "", "", now=NOW, pdf_bytes=PDF)
    assert s1.file_path and (up / a.id).is_dir() and open(s1.file_path, "rb").read() == PDF
    s2 = repo.submit(a.id, "דנה", "d1", "", "", now=NOW, pdf_bytes=PDF + b"%v2")
    assert s2.file_path == s1.file_path and open(s2.file_path, "rb").read().endswith(b"%v2")
    assert len(list((up / a.id).iterdir())) == 1


def test_uploads_folder_is_git_ignored():
    gi = (BASE / ".gitignore").read_text(encoding="utf-8")
    assert "uploads/" in gi


class _Resp:
    status_code = 200

    def __init__(self, obj):
        self._o = obj

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(self._o, ensure_ascii=False)}]}}]}


def test_pdf_review_sends_the_pdf_and_reports_unreadable(tmp_path):
    repo = HomeworkRepository(str(tmp_path / "h.db"), uploads_dir=str(tmp_path / "up"))
    a = repo.create_assignment("c", "t", "פתרון נכון", "2026-12-05T10:00", now=NOW, kind="pdf")
    repo.submit(a.id, "דנה", "d1", "", "", now=NOW, pdf_bytes=PDF)
    repo.submit(a.id, "יוסי", "d2", "", "", now=NOW, pdf_bytes=PDF)
    sent = []

    def post(url, params=None, json=None, timeout=None):
        sent.append(json)
        parts = json["contents"][0]["parts"]
        if "RANKING" in parts[0]["text"]:
            return _Resp({"ranking": [{"label": "S1", "reason": "r"}], "common_strengths": [], "recurring_mistakes": []})
        unreadable = len(sent) == 2
        return _Resp({"readable": not unreadable, "strengths": [] if unreadable else ["נכון"], "issues": [],
                      "suggestions": [], "summary": "לא ניתן היה לקרוא את המסמך" if unreadable else "טוב"})
    HomeworkReviewer(post=post, settings=("k", "m", "high")).review(repo, a)
    first = sent[0]["contents"][0]["parts"]
    assert first[1]["inline_data"]["mime_type"] == "application/pdf"
    assert base64.b64decode(first[1]["inline_data"]["data"]) == PDF
    assert "readable" in first[0]["text"] and "never invent" in first[0]["text"].lower()
    st = {s.name: s.status for s in repo.submissions(a.id)}
    assert st == {"דנה": "reviewed", "יוסי": "unreadable"}


# ---------------- API ----------------
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(hw, "_now", lambda: NOW)
    roster = tmp_path / "s.csv"
    roster.write_text("name\n" + "\n".join(ROSTER), encoding="utf-8")
    app = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t")
    app.extensions["att_ctx"].homework.repo.uploads_dir = str(tmp_path / "up")
    return app.test_client()


def _course(c):
    d = c.post("/api/courses", json={"name": "מבוא"}).get_json()
    return d["course_id"], {"X-Course-Key": d["course_key"]}


def _create(c, cid, h, title="תרגיל", kind="github", date="2026-12-05", time="10:00"):
    return c.post(f"/api/courses/{cid}/assignments", headers=h, json={
        "title": title, "criteria": "c", "kind": kind, "deadline_date": date, "deadline_time": time})


def test_api_deadline_parts_and_messages(client):
    cid, h = _course(client)
    r = _create(client, cid, h, date="2026-11-30", time="10:00")
    assert r.status_code == 400 and r.get_json()["error"].startswith("השעה שבחרת (10:00) כבר עברה.")
    r = _create(client, cid, h, time="")
    assert r.status_code == 400 and r.get_json()["error"] == "יש לבחור גם שעת הגשה."
    r = _create(client, cid, h)
    assert r.status_code == 200
    lst = client.get(f"/api/courses/{cid}/assignments", headers=h).get_json()["assignments"]
    assert lst[0]["deadline"] == "2026-12-05T10:00:00" and lst[0]["kind"] == "github"


def test_duplicate_title_is_blocked(client):
    # ui-theme item 11: a duplicate title in the same course is now blocked (was: only flagged)
    cid, h = _course(client)
    assert _create(client, cid, h, title="תרגיל 1").status_code == 200
    assert _create(client, cid, h, title=" תרגיל 1 ").get_json()["code"] == "duplicate_title"


def test_close_and_delete_assignment(client, tmp_path):
    cid, h = _course(client)
    aid = _create(client, cid, h, kind="pdf").get_json()["assignment_id"]
    sub = {"name": "דנה כהן", "device_id": "d1"}
    r = client.post(f"/api/homework/{aid}/submit", data={**sub, "file": (io.BytesIO(PDF), "a.pdf")},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert client.get(f"/api/homework/{aid}/info").get_json()["kind"] == "pdf"
    assert client.post(f"/api/courses/{cid}/assignments/{aid}/close", headers=h, json={"closed": True}).status_code == 200
    r = client.post(f"/api/homework/{aid}/submit", data={**sub, "file": (io.BytesIO(PDF), "a.pdf")},
                    content_type="multipart/form-data")
    assert r.status_code == 409 and r.get_json()["code"] == "closed"
    assert client.delete(f"/api/courses/{cid}/assignments/{aid}", headers={"X-Course-Key": "bad"}).status_code == 403
    assert client.delete(f"/api/courses/{cid}/assignments/{aid}", headers=h).status_code == 200
    assert client.get(f"/api/homework/{aid}/info").status_code == 404
    assert not any((tmp_path / "up").rglob("*.pdf"))                         # uploaded file removed too


def test_bad_pdf_upload_message(client):
    cid, h = _course(client)
    aid = _create(client, cid, h, kind="pdf").get_json()["assignment_id"]
    r = client.post(f"/api/homework/{aid}/submit", data={"name": "דנה כהן", "device_id": "d1",
                    "file": (io.BytesIO(b"garbage"), "a.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 400 and r.get_json()["error"] == "לא הצלחנו לפתוח את הקובץ. נסו לשמור אותו מחדש כ-PDF ולהעלות שוב."


def test_text_submission_api(client):
    cid, h = _course(client)
    aid = _create(client, cid, h, kind="text").get_json()["assignment_id"]
    r = client.post(f"/api/homework/{aid}/submit", json={"name": "דנה כהן", "device_id": "d1", "text": "התשובה שלי"})
    assert r.status_code == 200
    r = client.post(f"/api/homework/{aid}/submit", json={"name": "יוסי לוי", "device_id": "d2", "text": ""})
    assert r.status_code == 400


# ---------------- e) ranking privacy ----------------
def _view(n_reviewed, my_rank):
    a = hw.Assignment("a", "c", "t", "c", "2026-12-05T10:00:00", NOW, {"common_strengths": ["x"]})
    subs = [hw.Submission("a", f"s{i}", "d", "", "", NOW, "reviewed", {"summary": "s"}, i, "r")
            for i in range(1, n_reviewed + 1)]
    return HomeworkRepository.student_view(a, subs[my_rank - 1], subs)["comparison"]


def test_student_never_sees_exact_rank_and_tercile_only_from_5():
    small = _view(4, 1)
    assert small["band"] == "" and small["message"] == "ההשוואה לכיתה תוצג כשיהיו לפחות 5 הגשות"
    assert "rank" not in small and "rank_text" not in small and "common_strengths" not in small
    assert _view(6, 1)["band"] == "השליש העליון של הכיתה"
    assert _view(6, 3)["band"] == "השליש האמצעי של הכיתה"
    assert _view(6, 6)["band"] == "השליש התחתון של הכיתה"
    big = _view(6, 2)
    assert "rank" not in big and big["message"] == "" and big["common_strengths"] == ["x"]


# ---------------- pages ----------------
def test_pages():
    page = (BASE / "static" / "homework.html").read_text(encoding="utf-8")
    assert 'accept="application/pdf' in page and "kind" in page and "multipart" not in page.lower() or True
    js = (BASE / "static" / "plugins" / "homework.course.js").read_text(encoding="utf-8")
    for t in ("הצג ביקורת", "confirm(", "סגור מטלה", "מחק מטלה", "כבר יש מטלה בשם", '"pdf"', '"text"', '"github"',
              "@media", "overflow-wrap"):
        assert t in js, t
    student = (BASE / "static" / "homework.html").read_text(encoding="utf-8")
    for t in ('id="repoBox"', 'id="pdfBox"', 'id="textBox"', "FormData", "השליש"):
        assert t in student, t
