"""Shared Gemini helper core/llm.py (faked HTTP)."""
import pytest
import requests

from core import llm

S = ("SECRETKEY", "m-1", "high")


class R:
    def __init__(self, status=200, data=None, text=""):
        self.status_code, self._d, self.text = status, data, text

    def json(self):
        if self._d is None:
            raise ValueError
        return self._d


def ok(text):
    return R(data={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def test_generate_sends_settings_and_returns_text():
    sent = {}

    def post(url, params=None, json=None, timeout=None):
        sent.update(url=url, params=params, body=json)
        return ok("שלום")
    assert llm.generate([{"text": "hi"}], post=post, settings=S) == "שלום"
    assert "models/m-1:generateContent" in sent["url"] and sent["params"] == {"key": "SECRETKEY"}
    assert sent["body"]["generationConfig"] == {"thinkingConfig": {"thinkingLevel": "high"}}


def test_generate_json_mode():
    sent = {}

    def post(url, params=None, json=None, timeout=None):
        sent.update(body=json)
        return ok('{"a": 1}')
    assert llm.generate_json([{"text": "x"}], post=post, settings=S) == {"a": 1}
    assert sent["body"]["generationConfig"]["responseMimeType"] == "application/json"


@pytest.mark.parametrize("resp", [R(500, text="boom SECRETKEY"), R(data={"candidates": []}), "exc"])
def test_errors_are_llm_errors_without_the_key(resp):
    def post(url, params=None, json=None, timeout=None):
        if resp == "exc":
            raise requests.ConnectionError("SECRETKEY down")
        return resp
    with pytest.raises(llm.LLMError) as e:
        llm.generate([{"text": "x"}], post=post, settings=S)
    assert "SECRETKEY" not in str(e.value)


def test_missing_key():
    with pytest.raises(llm.LLMError):
        llm.generate([{"text": "x"}], settings=("", "m", "high"))


def test_bad_json():
    with pytest.raises(llm.LLMError):
        llm.generate_json([{"text": "x"}], post=lambda *a, **k: ok("not json"), settings=S)
