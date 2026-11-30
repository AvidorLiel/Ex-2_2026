"""Foundation for features 2-5 (branch feature/courses): each feature is a module in
features/ with register(app, ctx); pages load static/plugins/<feature>.<page>.js; the Excel
report takes extra sheets from features; ctx.is_checked_in() tells who checked in."""
import io
import re

import pytest
from openpyxl import load_workbook

import app as app_module
from app import create_app


@pytest.fixture
def client(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\nדנה כהן\nיוסי לוי\n", encoding="utf-8")
    a = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10)
    return a


def _lecture_with_checkin(a):
    c = a.test_client()
    d = c.post("/api/sessions", json={"course": "x"}).get_json()
    h = {"X-Admin-Key": d["admin_key"]}
    qr = c.get(f"/api/sessions/{d['session_id']}/qr", headers=h).get_json()["payload"]
    assert c.post("/api/attend", json={"qr": qr, "student_name": "דנה כהן", "device_id": "dev1"}).get_json()["ok"]
    return c, d["session_id"], d["admin_key"]


def test_features_are_discovered_and_get_a_context(client):
    ctx = client.extensions["att_ctx"]
    assert "courses" in ctx.features
    for name in ("registry", "roster", "db_path", "admin_session", "err", "report_sheets", "is_checked_in"):
        assert hasattr(ctx, name), name


def test_is_checked_in_needs_same_name_and_device(client):
    _, sid, _ = _lecture_with_checkin(client)
    ctx = client.extensions["att_ctx"]
    assert ctx.is_checked_in(sid, "דנה כהן", "dev1")
    assert not ctx.is_checked_in(sid, "דנה כהן", "other-device")
    assert not ctx.is_checked_in(sid, "יוסי לוי", "dev1")
    assert not ctx.is_checked_in("nosuch", "דנה כהן", "dev1")


def test_report_includes_extra_sheets_from_features(client):
    c, sid, key = _lecture_with_checkin(client)
    client.extensions["att_ctx"].report_sheets.append(
        lambda s: [("בדיקה", ["עמודה", "ערך"], [["א", 1], ["=evil()", 2]])])
    r = c.get(f"/api/sessions/{sid}/report.xlsx?key={key}")
    wb = load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames[:3] == ["סיכום", "נוכחות", "התראות"] and "בדיקה" in wb.sheetnames
    ws = wb["בדיקה"]
    assert ws.sheet_view.rightToLeft
    assert [c.value for c in ws[1]] == ["עמודה", "ערך"]
    assert ws["A3"].value == "'=evil()"           # user text never becomes a formula


@pytest.mark.parametrize("page", ["lecturer", "scan", "projector", "course"])
def test_pages_load_the_plugin_loader(client, page):
    html = client.test_client().get(f"/{page}").get_data(as_text=True)
    assert '<script src="/static/plugins.js"></script>' in html
    assert 'id="pluginArea"' in html
    assert f'ATT_LOAD_PLUGINS("{page}")' in html


def test_plugins_endpoint_lists_page_scripts(client, tmp_path, monkeypatch):
    plug = tmp_path / "static" / "plugins"
    plug.mkdir(parents=True)
    for f in ("comments.scan.js", "polls.scan.js", "polls.lecturer.js", "notes.txt"):
        (plug / f).write_text("//", encoding="utf-8")
    monkeypatch.setattr(app_module, "BASE", tmp_path)
    a = create_app(db_path=str(tmp_path / "b.db"), roster_path=str(tmp_path / "n.csv"), secret="t")
    c = a.test_client()
    assert c.get("/api/plugins?page=scan").get_json() == {
        "scripts": ["/static/plugins/comments.scan.js", "/static/plugins/polls.scan.js"]}
    assert c.get("/api/plugins?page=../x").status_code == 400


def test_scan_page_announces_checkin_to_plugins(client):
    html = client.test_client().get("/scan").get_data(as_text=True)
    assert "att_checkin" in html and 'ATT_EMIT("checkin"' in html


def test_lecturer_and_projector_announce_the_lecture(client):
    c = client.test_client()
    assert 'ATT_EMIT("lecture"' in c.get("/lecturer").get_data(as_text=True)
    assert 'ATT_EMIT("lecture"' in c.get("/projector").get_data(as_text=True)


def test_plugin_loader_helpers():
    js = (app_module.BASE / "static" / "plugins.js").read_text(encoding="utf-8")
    for name in ("ATT_LOAD_PLUGINS", "ATT_EMIT", "ATT_ON", "escapeHtml"):
        assert re.search(rf"\b{name}\b", js), name
