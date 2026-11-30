"""Feature 4 - lecture summary (FR-26..FR-28). All Gemini HTTP is faked.

Recording -> Gemini Files API (upload, wait ACTIVE, generate, ALWAYS delete);
transcript (.txt/.vtt) -> text prompt. Only the summary JSON is stored, never the media.
"""
import io
import json
import os
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app import create_app
from core import lecture_summary as ls
from core.llm import LLMError

S = ("SECRETKEY", "m-1", "default")
NOT_IN_SOURCE = "לא מופיע במקור"
FULL = {"topics": ["רקורסיה"], "key_concepts": ["מקרה בסיס"], "student_questions": ["מה זה stack?"],
        "unclear_points": ["זנב רקורסיה"], "pacing": "מהיר מדי בסוף", "action_items": ["תרגיל 3"],
        "teaching_feedback": "לתת עוד דוגמאות"}


class R:
    def __init__(self, status=200, data=None, text="", headers=None):
        self.status_code, self._d, self.text, self.headers = status, data, text, headers or {}

    def json(self):
        if self._d is None:
            raise ValueError
        return self._d


def gen_ok(obj):
    return R(data={"candidates": [{"content": {"parts": [{"text": json.dumps(obj, ensure_ascii=False)}]}}]})


class FakeGemini:
    """Records every call in order. states: the states returned by successive GETs."""

    def __init__(self, answer=None, states=("PROCESSING", "ACTIVE"), gen_status=200):
        self.calls, self.answer, self.states, self.gen_status = [], answer or FULL, list(states), gen_status
        self.prompts = []

    def post(self, url, params=None, json=None, data=None, headers=None, timeout=None):
        if "upload/v1beta/files" in url:
            self.calls.append(("start", headers))
            return R(headers={"X-Goog-Upload-URL": "https://up.example/session1"})
        if url.startswith("https://up.example"):
            self.calls.append(("upload", headers, len(data)))
            return R(data={"file": {"name": "files/abc", "uri": "https://g/files/abc", "state": "PROCESSING",
                                    "mimeType": headers.get("Content-Type", "")}})
        if ":generateContent" in url:
            self.calls.append(("generate",))
            self.prompts.append(json)
            if self.gen_status != 200:
                return R(status=self.gen_status, text="boom SECRETKEY")
            return gen_ok(self.answer)
        raise AssertionError(url)

    def get(self, url, params=None, timeout=None):
        self.calls.append(("get", url))
        state = self.states.pop(0) if self.states else "ACTIVE"
        return R(data={"name": "files/abc", "uri": "https://g/files/abc", "state": state})

    def delete(self, url, params=None, timeout=None):
        self.calls.append(("delete", url))
        return R(data={})


def summarizer(fake):
    return ls.LectureSummarizer(post=fake.post, get=fake.get, delete=fake.delete, settings=S,
                                sleep=lambda s: None)


# ---------------- core ----------------
def test_clean_vtt_removes_header_numbers_timestamps_and_tags():
    vtt = ("WEBVTT\n\n1\n00:00:01.000 --> 00:00:04.000\n<v Speaker A>שלום לכולם</v>\n\n"
           "NOTE זו הערה\n\n2\n00:00:05.000 --> 00:00:07.500\nהיום רקורסיה\n")
    out = ls.clean_vtt(vtt)
    assert "-->" not in out and "WEBVTT" not in out and "NOTE" not in out and "<v" not in out
    assert out.split("\n") == ["שלום לכולם", "היום רקורסיה"]


def test_normalize_fills_missing_keys_and_lists():
    out = ls.normalize({"topics": "רקורסיה", "pacing": "", "key_concepts": [1, " ", "x"], "extra": 5})
    assert list(out) == [k for k, _ in ls.SECTIONS]
    assert out["topics"] == ["רקורסיה"]
    assert out["key_concepts"] == ["1", "x"]
    for k in ("pacing", "student_questions", "unclear_points", "action_items", "teaching_feedback"):
        assert out[k] == [NOT_IN_SOURCE]
    assert ls.normalize("not a dict")["topics"] == [NOT_IN_SOURCE]


def test_prompt_rules_and_signals():
    p = ls.build_prompt(["120 הערות סטודנטים", ""])
    assert NOT_IN_SOURCE in p and "סטודנט/ית" in p and "המרצה" in p
    for k, _ in ls.SECTIONS:
        assert k in p
    assert "אותות נוספים מההרצאה" in p and "120 הערות סטודנטים" in p
    assert "אותות נוספים מההרצאה" not in ls.build_prompt([])


def test_transcript_summary_sends_text_and_normalizes():
    fake = FakeGemini(answer={"topics": ["רקורסיה"]})
    out = summarizer(fake).summarize_transcript("המרצה: היום רקורסיה", signals=["סקר: 80% הבינו"])
    assert out["topics"] == ["רקורסיה"] and out["pacing"] == [NOT_IN_SOURCE]
    assert [c[0] for c in fake.calls] == ["generate"]
    text = json.dumps(fake.prompts[0], ensure_ascii=False)
    assert "היום רקורסיה" in text and "סקר: 80% הבינו" in text
    assert fake.prompts[0]["generationConfig"]["responseMimeType"] == "application/json"


def test_recording_upload_active_generate_delete_order():
    fake = FakeGemini()
    out = summarizer(fake).summarize_recording(b"x" * 1000, "video/mp4", "lec.mp4")
    assert out["topics"] == ["רקורסיה"] and out["pacing"] == ["מהיר מדי בסוף"]
    kinds = [c[0] for c in fake.calls]
    assert kinds == ["start", "upload", "get", "get", "generate", "delete"]
    start_h = fake.calls[0][1]
    assert start_h["X-Goog-Upload-Protocol"] == "resumable" and start_h["X-Goog-Upload-Command"] == "start"
    assert start_h["X-Goog-Upload-Header-Content-Length"] == "1000"
    assert start_h["X-Goog-Upload-Header-Content-Type"] == "video/mp4"
    up_h = fake.calls[1][1]
    assert up_h["X-Goog-Upload-Command"] == "upload, finalize" and up_h["X-Goog-Upload-Offset"] == "0"
    assert fake.calls[-1][1].endswith("/v1beta/files/abc")
    part = fake.prompts[0]["contents"][0]["parts"][0]
    assert part == {"file_data": {"mime_type": "video/mp4", "file_uri": "https://g/files/abc"}}


def test_recording_file_deleted_even_when_generate_fails_and_key_masked():
    fake = FakeGemini(gen_status=500)
    with pytest.raises(LLMError) as e:
        summarizer(fake).summarize_recording(b"abc", "audio/mpeg", "a.mp3")
    assert "SECRETKEY" not in str(e.value)
    assert [c[0] for c in fake.calls][-2:] == ["generate", "delete"]


def test_recording_failed_processing_still_deletes():
    fake = FakeGemini(states=("FAILED",))
    with pytest.raises(LLMError):
        summarizer(fake).summarize_recording(b"abc", "audio/wav", "a.wav")
    assert fake.calls[-1][0] == "delete" and "generate" not in [c[0] for c in fake.calls]


def test_recording_poll_timeout_deletes():
    fake = FakeGemini(states=["PROCESSING"] * 1000)
    s = summarizer(fake)
    s.poll_timeout = 0
    with pytest.raises(LLMError):
        s.summarize_recording(b"abc", "audio/wav", "a.wav")
    assert fake.calls[-1][0] == "delete"


def test_no_key_gives_llm_error():
    fake = FakeGemini()
    s = ls.LectureSummarizer(post=fake.post, get=fake.get, delete=fake.delete, settings=("", "m", "default"))
    with pytest.raises(LLMError):
        s.summarize_recording(b"abc", "audio/wav", "a.wav")
    assert fake.calls == []


@pytest.mark.parametrize("name,mime,kind", [
    ("a.mp3", "audio/mpeg", "recording"), ("a.M4A", "audio/x-m4a", "recording"),
    ("a.wav", "audio/wav", "recording"), ("a.mp4", "video/mp4", "recording"),
    ("a.txt", "text/plain", "transcript"), ("a.vtt", "text/vtt", "transcript"),
    ("a.vtt", "application/octet-stream", "transcript"),
])
def test_classify_accepts(name, mime, kind):
    assert ls.classify_upload(name, mime)[0] == kind


@pytest.mark.parametrize("name,mime", [
    ("a.exe", "application/octet-stream"), ("a.pdf", "application/pdf"),
    ("a.mp3", "text/html"), ("a.txt", "video/mp4"), ("noext", "audio/mpeg"),
])
def test_classify_rejects(name, mime):
    with pytest.raises(ls.InputError):
        ls.classify_upload(name, mime)


def test_markdown_has_hebrew_headings():
    md = ls.to_markdown(ls.normalize(FULL), title="מבוא להנדסת תוכנה")
    assert md.startswith("# סיכום הרצאה")
    for _, heading in ls.SECTIONS:
        assert f"## {heading}" in md
    assert "- רקורסיה" in md


# ---------------- HTTP ----------------
@pytest.fixture
def env(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\nדנה כהן\n", encoding="utf-8")
    a = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10)
    c = a.test_client()
    d = c.post("/api/sessions", json={"course": "מבוא"}).get_json()
    fake = FakeGemini()
    ctx = a.extensions["att_ctx"]
    ctx.summarizer = summarizer(fake)
    return c, d["session_id"], {"X-Admin-Key": d["admin_key"]}, fake, ctx, tmp_path


def upload(c, sid, h, data, name, mime):
    return c.post(f"/api/summary/{sid}", headers=h,
                  data={"file": (io.BytesIO(data), name, mime)}, content_type="multipart/form-data")


def test_feature_registered(env):
    assert "summary" in env[4].features


def test_admin_required(env):
    c, sid, _, fake, _, _ = env
    bad = {"X-Admin-Key": "wrong"}
    assert upload(c, sid, bad, b"hi", "a.txt", "text/plain").status_code == 403
    assert c.get(f"/api/summary/{sid}", headers=bad).status_code == 403
    assert c.get(f"/api/summary/{sid}.md?key=wrong").status_code == 403
    assert fake.calls == []


def test_get_before_any_summary_is_null(env):
    c, sid, h, *_ = env
    assert c.get(f"/api/summary/{sid}", headers=h).get_json() == {"ok": True, "summary": None}


def test_transcript_upload_flow_vtt_cleaned_and_stored(env):
    c, sid, h, fake, _, _ = env
    vtt = "WEBVTT\n\n1\n00:00:01.000 --> 00:00:02.000\nהיום נלמד רקורסיה\n".encode("utf-8")
    r = upload(c, sid, h, vtt, "zoom.vtt", "text/vtt")
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["ok"] and body["summary"]["topics"] == ["רקורסיה"] and body["source_type"] == "transcript"
    sent = json.dumps(fake.prompts[0], ensure_ascii=False)
    assert "היום נלמד רקורסיה" in sent and "-->" not in sent
    got = c.get(f"/api/summary/{sid}", headers=h).get_json()
    assert got["summary"]["topics"] == ["רקורסיה"] and got["source_type"] == "transcript"
    assert "duration_seconds" in got and "created_at" in got


def test_transcript_not_utf8_rejected(env):
    c, sid, h, fake, _, _ = env
    r = upload(c, sid, h, "שלום".encode("cp1255"), "a.txt", "text/plain")
    assert r.status_code == 400 and r.get_json()["code"] == "bad_encoding" and fake.calls == []


def test_transcript_too_big_rejected(env, monkeypatch):
    c, sid, h, fake, _, _ = env
    monkeypatch.setattr(ls, "MAX_TRANSCRIPT_BYTES", 10)
    r = upload(c, sid, h, b"a" * 50, "a.txt", "text/plain")
    assert r.status_code == 413 and r.get_json()["code"] == "too_large" and fake.calls == []


def test_recording_over_limit_413_json_hebrew(env, monkeypatch):
    c, sid, h, fake, _, _ = env
    monkeypatch.setattr(ls, "MAX_RECORDING_BYTES", 1000)
    r = upload(c, sid, h, b"a" * 5000, "a.mp3", "audio/mpeg")
    assert r.status_code == 413
    j = r.get_json()
    assert j["code"] == "too_large" and "גדול" in j["error"] and "15MB" not in j["error"]
    assert fake.calls == []


def test_recording_above_global_15mb_allowed(env, monkeypatch):
    """The app-wide limit is 15 MB (photos); this route has its own bigger limit."""
    c, sid, h, fake, _, _ = env
    r = upload(c, sid, h, b"a" * (16 * 1024 * 1024), "a.mp4", "video/mp4")
    assert r.status_code == 200, r.get_json()
    assert ("upload", fake.calls[1][1], 16 * 1024 * 1024) == fake.calls[1]


def test_bad_type_and_missing_file(env):
    c, sid, h, fake, _, _ = env
    assert upload(c, sid, h, b"MZ", "a.exe", "application/octet-stream").get_json()["code"] == "bad_type"
    assert upload(c, sid, h, b"x", "a.mp3", "text/html").status_code == 400
    r = c.post(f"/api/summary/{sid}", headers=h, data={}, content_type="multipart/form-data")
    assert r.status_code == 400 and r.get_json()["code"] == "no_file"
    assert fake.calls == []


def test_recording_flow_via_http_and_nothing_written_to_disk(env, monkeypatch):
    c, sid, h, fake, _, tmp = env
    import werkzeug.formparser as fp

    def no_disk(*a, **k):
        raise AssertionError("upload spooled to a temp file on disk")
    monkeypatch.setattr(fp, "SpooledTemporaryFile", no_disk)
    monkeypatch.setattr(fp, "TemporaryFile", no_disk, raising=False)
    before = set(os.listdir(tmp))
    r = upload(c, sid, h, b"\x00" * (2 * 1024 * 1024), "lecture.mp4", "video/mp4")
    assert r.status_code == 200, r.get_json()
    assert [k[0] for k in fake.calls] == ["start", "upload", "get", "get", "generate", "delete"]
    after = set(os.listdir(tmp))
    assert after - before <= {"a.db-journal", "a.db-wal", "a.db-shm"}
    stored = c.get(f"/api/summary/{sid}", headers=h).get_json()
    assert stored["source_type"] == "recording"


def test_db_stores_only_summary_not_source(env):
    c, sid, h, _, ctx, tmp = env
    upload(c, sid, h, "סוד-התמליל-המלא שורה".encode("utf-8"), "a.txt", "text/plain")
    import sqlite3
    con = sqlite3.connect(str(tmp / "a.db"))
    rows = con.execute("select * from summary_results").fetchall()
    con.close()
    assert len(rows) == 1 and "סוד-התמליל-המלא" not in repr(rows)


def test_llm_error_returns_502_hebrew(env):
    c, sid, h, fake, _, _ = env
    fake.gen_status = 500
    r = upload(c, sid, h, b"\x00" * 10, "a.wav", "audio/wav")
    assert r.status_code == 502
    j = r.get_json()
    assert j["code"] == "summary_failed" and "SECRETKEY" not in j["error"] and "הסיכום נכשל" in j["error"]
    assert fake.calls[-1][0] == "delete"


def test_signals_from_other_features_in_prompt(env):
    c, sid, h, fake, ctx, _ = env
    sigs = ctx.__dict__.setdefault("lecture_signals", [])
    sigs.append(lambda s: f"סקר בהרצאה {s}: 70% הבינו")
    sigs.append(lambda s: "")

    def broken(s):
        raise RuntimeError("x")
    sigs.append(broken)
    assert upload(c, sid, h, "תמליל".encode(), "a.txt", "text/plain").status_code == 200
    sent = json.dumps(fake.prompts[0], ensure_ascii=False)
    assert "אותות נוספים מההרצאה" in sent and f"סקר בהרצאה {sid}: 70% הבינו" in sent


def test_markdown_download(env):
    c, sid, h, *_ = env
    key = h["X-Admin-Key"]
    assert c.get(f"/api/summary/{sid}.md?key={key}").status_code == 404
    upload(c, sid, h, "תמליל".encode(), "a.txt", "text/plain")
    r = c.get(f"/api/summary/{sid}.md?key={key}")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    md = r.data.decode("utf-8")
    assert md.startswith("# סיכום הרצאה") and "## נושאים מרכזיים" in md and "- רקורסיה" in md


def test_report_sheet(env):
    c, sid, h, *_ = env
    key = h["X-Admin-Key"]
    wb = load_workbook(io.BytesIO(c.get(f"/api/sessions/{sid}/report.xlsx?key={key}").data))
    assert "סיכום הרצאה" not in wb.sheetnames          # no summary yet -> no sheet
    upload(c, sid, h, "תמליל".encode(), "a.txt", "text/plain")
    wb = load_workbook(io.BytesIO(c.get(f"/api/sessions/{sid}/report.xlsx?key={key}").data))
    ws = wb["סיכום הרצאה"]
    assert [x.value for x in ws[1]] == ["סעיף", "תוכן"]
    assert ws["A2"].value == "נושאים מרכזיים" and "רקורסיה" in ws["B2"].value


def test_plugin_file_uses_text_content_only():
    js = (Path(__file__).resolve().parents[1] / "static" / "plugins" / "summary.lecturer.js").read_text(encoding="utf-8")
    assert "textContent" in js and "innerHTML" not in js
    assert "/api/summary/" in js and "מסכם... זה יכול לקחת כמה דקות" in js and "הורד .md" in js
    assert ".mp3" in js and ".vtt" in js and "סיכום הרצאה" in js


def test_plugin_listed_for_lecturer_page(env):
    c = env[0]
    assert "/static/plugins/summary.lecturer.js" in c.get("/api/plugins?page=lecturer").get_json()["scripts"]


def test_request_bigger_than_route_limit_gives_own_413(env, monkeypatch):
    """Body over the per-request max_content_length -> our Hebrew JSON, not the photo message."""
    c, sid, h, fake, _, _ = env
    monkeypatch.setattr(ls, "MAX_RECORDING_BYTES", 0)
    r = upload(c, sid, h, b"a" * (2 * 1024 * 1024), "a.mp3", "audio/mpeg")
    assert r.status_code == 413
    j = r.get_json()
    assert j["code"] == "too_large" and "ההקלטה" in j["error"] and fake.calls == []
