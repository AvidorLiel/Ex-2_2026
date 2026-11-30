"""Join QR must use the public https address (branch fix/public-url).

Bug found in the real phone test: the projector was opened via http://localhost:5000,
so the "join" QR (built from location.origin) pointed phones to localhost.
Fix: PUBLIC_BASE_URL in .env -> GET /api/config -> projector uses it when set.
"""
import re

import pytest

from app import create_app

WARNING = "סטודנטים לא יוכלו להיכנס דרך localhost – פתחו דרך כתובת ה-https"


def _client(tmp_path, monkeypatch, value):
    monkeypatch.setenv("PUBLIC_BASE_URL", value)   # beats any value in the real .env
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "none.csv"),
                      secret="t").test_client()


@pytest.mark.parametrize("value, expected", [
    ("https://abc.trycloudflare.com", "https://abc.trycloudflare.com"),
    ("  https://abc.trycloudflare.com/  ", "https://abc.trycloudflare.com"),  # trimmed, no trailing /
    ("", ""),
])
def test_config_endpoint_returns_public_base_url(tmp_path, monkeypatch, value, expected):
    r = _client(tmp_path, monkeypatch, value).get("/api/config")
    assert r.status_code == 200
    assert r.get_json() == {"public_base_url": expected}


def test_env_example_documents_public_base_url():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^PUBLIC_BASE_URL=\s*$", text, re.M)


def test_projector_builds_join_url_from_config(tmp_path, monkeypatch):
    html = _client(tmp_path, monkeypatch, "").get("/projector").get_data(as_text=True)
    assert 'fetch("/api/config")' in html
    assert re.search(r"public_base_url\s*\|\|\s*location\.origin", html)
    assert 'const joinUrl = location.origin + "/scan"' not in html   # the old bug


def test_lecturer_page_warns_when_opened_via_localhost(tmp_path, monkeypatch):
    html = _client(tmp_path, monkeypatch, "").get("/lecturer").get_data(as_text=True)
    assert WARNING in html
    assert 'fetch("/api/config")' in html
    assert "localhost" in html and "127.0.0.1" in html
