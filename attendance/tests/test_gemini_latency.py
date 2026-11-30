"""Gemini latency settings (branch fix/gemini-latency, see docs/headcount-results.md §7).

- thinking level is configurable (GEMINI_THINKING), default "high", sent as
  generationConfig.thinkingConfig.thinkingLevel; empty / "default" = send nothing.
- request timeout 90 s.
- lecturer page: count button disabled while counting + "up to a minute" message.
- decision: NO runtime fallback to OpenCV/YOLO when Gemini fails (they find ~1/3 of
  the students -> false RED); the lecturer types the number instead.
"""
import io
import re

import pytest
import requests

import core.headcount as hc
from app import create_app
from core.headcount import GeminiCounter, HeadcountError, HeadcountService, build_counter
from PIL import Image


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(buf, format="PNG")
    return buf.getvalue()


class _Resp:
    status_code = 200
    text = ""

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": "41"}]}}]}


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def fake_post(url, params=None, json=None, timeout=None):
        calls.append({"url": url, "json": json, "timeout": timeout})
        return _Resp()
    monkeypatch.setattr(requests, "post", fake_post)
    return calls


def test_default_thinking_level_is_sent(sent):
    assert GeminiCounter("k").count(_png()) == 41
    body = sent[0]["json"]
    assert body["generationConfig"] == {"thinkingConfig": {"thinkingLevel": "high"}}
    assert "models/gemini-3.5-flash-lite:generateContent" in sent[0]["url"]
    assert sent[0]["timeout"] == 90


@pytest.mark.parametrize("level", ["minimal", "low", "HIGH"])
def test_thinking_level_is_configurable(sent, level):
    GeminiCounter("k", thinking=level).count(_png())
    assert sent[0]["json"]["generationConfig"]["thinkingConfig"]["thinkingLevel"] == level.lower()


@pytest.mark.parametrize("level", ["", "default", None])
def test_empty_thinking_sends_no_generation_config(sent, level):
    GeminiCounter("k", thinking=level).count(_png())
    assert "generationConfig" not in sent[0]["json"]


def test_build_counter_reads_model_and_thinking_from_env(monkeypatch, sent):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-x")
    monkeypatch.setenv("GEMINI_THINKING", "low")
    build_counter("auto").count(_png())
    assert "models/gemini-x:generateContent" in sent[0]["url"]
    assert sent[0]["json"]["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "low"
    monkeypatch.delenv("GEMINI_THINKING")
    monkeypatch.delenv("GEMINI_MODEL")
    build_counter("gemini").count(_png())
    assert sent[1]["json"]["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "high"


class _FailingGemini(HeadcountService):
    name = "gemini"

    def count(self, b):
        raise HeadcountError("Gemini error 503: high demand")


def test_runtime_gemini_failure_does_not_fall_back_to_a_model(tmp_path):
    """Decision: when Gemini fails during the lecture -> 502 + manual entry, never OpenCV/YOLO."""
    roster = tmp_path / "s.csv"
    roster.write_text("name\nא ב\n", encoding="utf-8")
    c = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t",
                   counter=_FailingGemini()).test_client()
    d = c.post("/api/sessions", json={"course": "x"}).get_json()
    h = {"X-Admin-Key": d["admin_key"]}
    r = c.post(f"/api/sessions/{d['session_id']}/headcount", headers=h,
               data={"photo": (io.BytesIO(_png()), "a.png")}, content_type="multipart/form-data")
    assert r.status_code == 502 and "ידנית" in r.get_json()["error"]
    st = c.get(f"/api/sessions/{d['session_id']}/status", headers=h).get_json()
    assert st["headcount"] is None and st["headcount_method"] is None


def test_lecturer_page_disables_count_button_while_counting(tmp_path):
    c = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "none.csv"),
                   secret="t").test_client()
    html = c.get("/lecturer").get_data(as_text=True)
    assert "סופר... זה יכול לקחת עד דקה" in html
    handler = html[html.index('$("countBtn").onclick'):]
    handler = handler[:handler.index("};") + 2]
    assert re.search(r'\$\("countBtn"\)\.disabled\s*=\s*true', handler)
    assert re.search(r'finally\s*\{[^}]*\$\("countBtn"\)\.disabled\s*=\s*false', handler)
