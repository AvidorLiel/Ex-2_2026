"""Regression tests for the robustness fixes (branch fix/robustness).

Each test was written first (red) for a bug found in wave 1, then the code was fixed (green):
1. opencv-python 5.x has no CascadeClassifier -> requirements pin opencv-python<5.
2. build_counter("auto") must fall back to OpenCV when YOLO is installed but fails to load.
3. A photo over MAX_CONTENT_LENGTH -> JSON 413 with a Hebrew message (not an HTML page).
4. Manual count with an empty field -> "יש להזין מספר" (not "no photo received").
5. Admin key compared in constant time (hmac.compare_digest); odd keys never crash.
"""
import io
import re
from pathlib import Path

import pytest

import app as app_module
import core.headcount as hc
from app import create_app
from core.headcount import HeadcountError, HeadcountService, build_counter

ROOT = Path(__file__).resolve().parents[1]


class FakeCounter(HeadcountService):
    name = "fake"

    def count(self, image_bytes):
        return 3


class _FakeOpenCV(HeadcountService):
    name = "opencv"

    def count(self, b):
        return 0


@pytest.fixture
def client(tmp_path):
    roster = tmp_path / "students.csv"
    roster.write_text("name\nנועה כהן\n", encoding="utf-8")
    app = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster),
                     secret="test", counter=FakeCounter(), period=10)
    return app.test_client()


def open_lecture(c):
    d = c.post("/api/sessions", json={"course": "OOP"}).get_json()
    return d["session_id"], {"X-Admin-Key": d["admin_key"]}


# 1 ------------------------------------------------------------------
def test_requirements_pin_opencv_below_5():
    """opencv-python 5.x dropped CascadeClassifier -> the requirement must exclude 5.x."""
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.strip().startswith("opencv-python"))
    assert re.search(r"<\s*5\b", line), f"opencv-python not pinned below 5: {line!r}"


# 2 ------------------------------------------------------------------
@pytest.mark.parametrize("error", [RuntimeError("weights download failed"),
                                   OSError("no internet"),
                                   ConnectionError("offline")])
def test_auto_falls_back_to_opencv_when_yolo_fails_to_load(monkeypatch, error):
    """YOLO installed but its model cannot load (e.g. offline) -> 'auto' uses OpenCV, no crash."""
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setattr(hc, "OpenCVFaceCounter", _FakeOpenCV)

    def broken_yolo():
        raise error
    monkeypatch.setattr(hc, "YoloCounter", broken_yolo)
    assert build_counter("auto").name == "opencv"


def test_explicit_yolo_still_reports_its_error(monkeypatch):
    """Only 'auto' falls back; an explicit provider choice keeps raising (the app answers 502)."""
    def broken_yolo():
        raise RuntimeError("weights download failed")
    monkeypatch.setattr(hc, "YoloCounter", broken_yolo)
    with pytest.raises(RuntimeError):
        build_counter("yolo")


# 3 ------------------------------------------------------------------
def test_too_large_photo_returns_json_413_in_hebrew(client):
    sid, h = open_lecture(client)
    big = io.BytesIO(b"0" * (15 * 1024 * 1024 + 1))
    r = client.post(f"/api/sessions/{sid}/headcount", headers=h,
                    data={"photo": (big, "big.jpg")}, content_type="multipart/form-data")
    assert r.status_code == 413
    assert r.is_json, "413 must be JSON so lecturer.html can show the message"
    d = r.get_json()
    assert d["ok"] is False and d["code"] == "too_large"
    assert "התמונה גדולה מדי" in d["error"]


# 4 ------------------------------------------------------------------
def test_empty_manual_count_asks_for_a_number(client):
    sid, h = open_lecture(client)
    r = client.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": ""})
    assert r.status_code == 400
    assert r.get_json()["error"] == "יש להזין מספר"
    assert client.get(f"/api/sessions/{sid}/status", headers=h).get_json()["headcount"] is None


def test_no_photo_and_no_count_field_still_says_no_photo(client):
    """Unchanged behaviour: a request with neither field still gets 'no photo received'."""
    sid, h = open_lecture(client)
    r = client.post(f"/api/sessions/{sid}/headcount", headers=h, data={})
    assert r.status_code == 400 and r.get_json()["error"] == "לא התקבלה תמונה"


# 5 ------------------------------------------------------------------
def test_admin_key_uses_constant_time_compare(client, monkeypatch):
    calls = []
    real = app_module.hmac.compare_digest

    def spy(a, b):
        calls.append((a, b))
        return real(a, b)
    monkeypatch.setattr(app_module.hmac, "compare_digest", spy)
    sid, h = open_lecture(client)
    assert client.get(f"/api/sessions/{sid}/status", headers=h).status_code == 200
    assert client.get(f"/api/sessions/{sid}/status", headers={"X-Admin-Key": "wrong"}).status_code == 403
    assert len(calls) >= 2


@pytest.mark.parametrize("key", ["", "מפתח", "x" * 500])
def test_odd_admin_keys_are_rejected_not_crashing(client, key):
    sid, _ = open_lecture(client)
    r = client.get(f"/api/sessions/{sid}/status", query_string={"key": key})
    assert r.status_code == 403


# 6 ------------------------------------------------------------------
# Found in the real-photo evaluation (docs/headcount-results.md): Google retired
# gemini-2.5-flash for this key (HTTP 404 "no longer available"). Latency measurements
# then chose gemini-3.5-flash-lite with thinking level "high" (~12 s, error ~2 people).
def test_default_gemini_model_is_the_working_one(monkeypatch):
    assert hc.DEFAULT_GEMINI_MODEL == "gemini-3.5-flash-lite"
    assert hc.DEFAULT_GEMINI_THINKING == "high"
    assert hc.GeminiCounter("fake-key")._model == hc.DEFAULT_GEMINI_MODEL
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert build_counter("gemini")._model == hc.DEFAULT_GEMINI_MODEL


def test_env_example_uses_the_default_model():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "GEMINI_MODEL=gemini-3.5-flash-lite" in text
    assert "GEMINI_THINKING=high" in text
    assert "gemini-2.5-flash" not in text
