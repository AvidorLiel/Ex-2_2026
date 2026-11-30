"""Shared Gemini helper for the LLM features (lecture summary, homework review).

Uses the same settings as the headcount: GEMINI_API_KEY, GEMINI_MODEL, GEMINI_THINKING
(.env). Errors never contain the API key. Tests fake `post`.
"""
import json
import os

import requests

from .headcount import DEFAULT_GEMINI_MODEL, DEFAULT_GEMINI_THINKING

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMError(Exception):
    """Gemini failed (no key, HTTP error, empty answer). The message is safe to show."""


def gemini_settings():
    """(key, model, thinking) from the environment, with our defaults."""
    return (os.getenv("GEMINI_API_KEY", ""), os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL,
            os.getenv("GEMINI_THINKING", DEFAULT_GEMINI_THINKING))


def generate(parts, json_mode=False, timeout=120, post=requests.post, settings=None) -> str:
    """One generateContent call. parts: Gemini parts, e.g. [{"text": ...}] or
    {"file_data": {"mime_type": ..., "file_uri": ...}}. Returns the answer text."""
    key, model, thinking = settings or gemini_settings()
    if not key:
        raise LLMError("GEMINI_API_KEY חסר ב-.env")
    cfg = {}
    if json_mode:
        cfg["responseMimeType"] = "application/json"
    if thinking and thinking.lower() != "default":
        cfg["thinkingConfig"] = {"thinkingLevel": thinking.lower()}
    body = {"contents": [{"parts": parts}]}
    if cfg:
        body["generationConfig"] = cfg
    try:
        r = post(API.format(model=model), params={"key": key}, json=body, timeout=timeout)
    except requests.RequestException as e:
        raise LLMError(f"Gemini לא זמין: {type(e).__name__}") from None
    if r.status_code != 200:
        raise LLMError(f"Gemini error {r.status_code}: {(r.text or '')[:200].replace(key, '***')}")
    try:
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, ValueError):
        raise LLMError("Gemini החזיר תשובה ריקה") from None


def generate_json(parts, **kw) -> dict:
    """generate() in JSON mode, parsed."""
    text = generate(parts, json_mode=True, **kw)
    try:
        return json.loads(text)
    except ValueError:
        raise LLMError("Gemini החזיר JSON לא תקין") from None
