"""Projector: network errors are not "no permission" (branch fix/projector-network-error).

Found in the university Wi-Fi rehearsal: the cloudflared tunnel dropped for ~36 s, Cloudflare
answered with an HTML error page, and the projector showed "אין הרשאה / ההרצאה לא נמצאה"
(for ANY failed answer) and never cleared it. A hidden tab also refreshed only once a minute.

The page logic is JavaScript (no JS runtime in the tests), so the page source is checked;
the server side (real 403 answers are JSON) is tested through the Flask test client.
"""
import re

import pytest

from app import create_app

NET_MSG = "בעיית רשת – מנסה שוב..."
AUTH_MSG = "אין הרשאה / ההרצאה לא נמצאה"


@pytest.fixture
def client(tmp_path):
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "none.csv"),
                      secret="t").test_client()


def _page(client):
    return client.get("/projector").get_data(as_text=True)


def _func(html, name):
    """Source of `function name(...) { ... }` up to the matching closing brace."""
    start = html.index(f"function {name}(")
    i, depth = html.index("{", start), 0
    for j in range(i, len(html)):
        depth += {"{": 1, "}": -1}.get(html[j], 0)
        if depth == 0:
            return html[start:j + 1]
    raise AssertionError(name)


@pytest.mark.parametrize("sid_ok, key_ok", [(True, False), (False, True)])
def test_real_permission_errors_are_json_403(client, sid_ok, key_ok):
    d = client.post("/api/sessions", json={"course": "x"}).get_json()
    sid = d["session_id"] if sid_ok else "nosuch"
    key = d["admin_key"] if key_ok else "wrong"
    r = client.get(f"/api/sessions/{sid}/qr", headers={"X-Admin-Key": key})
    assert r.status_code == 403 and r.is_json and r.get_json()["code"] == "forbidden"


def test_status_message_rules(client):
    """statusMessage(httpStatus, isJson): AUTH only for a JSON 403/404 from our server."""
    f = _func(_page(client), "statusMessage")
    assert re.search(r"isJson\s*&&\s*\(\s*status\s*===\s*403\s*\|\|\s*status\s*===\s*404\s*\)", f)
    assert "AUTH_MSG" in f and "NET_MSG" in f


def test_messages_are_defined_once(client):
    html = _page(client)
    assert f'const NET_MSG = "{NET_MSG}";' in html
    assert f'const AUTH_MSG = "{AUTH_MSG}";' in html
    assert html.count(AUTH_MSG) == 1          # never hard-coded in another branch


def test_tick_handles_network_and_non_json_answers(client):
    tick = _func(_page(client), "tick")
    assert "catch" in tick and "setStatus(NET_MSG)" in tick              # fetch threw
    assert "application/json" in tick                                   # HTML error page = network
    assert "statusMessage(r.status" in tick
    assert 'setStatus("")' in tick                                     # cleared after success


def test_refresh_when_tab_becomes_visible(client):
    html = _page(client)
    m = re.search(r'addEventListener\("visibilitychange",([^;]*);', html)
    assert m and "document.hidden" in m.group(1) and "tick()" in m.group(1)
