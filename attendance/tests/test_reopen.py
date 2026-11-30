"""FR-17: the lecturer can reopen registration after "סגור רישום" (branch fix/reopen-registration).
Existing check-ins stay; close / reopen times go to the Excel summary; check-ins made after a
reopen are marked "נרשם אחרי סגירה" in the attendance sheet (and in the online sheet)."""
import io
import re

import pytest
from openpyxl import load_workbook

from app import BASE, create_app
from core.registry import AttendanceRegistry
from core.sheet import AFTER_CLOSE

ROSTER = ["דנה כהן", "יוסי לוי", "רונית בר"]


@pytest.fixture
def client(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\n" + "\n".join(ROSTER), encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10).test_client()


def _lecture(c):
    d = c.post("/api/sessions", json={"course": "מבוא"}).get_json()
    return d["session_id"], {"X-Admin-Key": d["admin_key"]}, d["admin_key"]


def _attend(c, sid, h, name, dev):
    qr = c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]
    return c.post("/api/attend", json={"qr": qr, "student_name": name, "device_id": dev}).get_json()


def test_registry_reopen_and_events(tmp_path):
    reg = AttendanceRegistry(str(tmp_path / "r.db"))
    s = reg.create_session("x")
    reg.register(s.id, "א", "d1")
    reg.close_session(s.id)
    assert reg.get_session(s.id).closed
    reg.reopen_session(s.id)
    assert not reg.get_session(s.id).closed
    reg.register(s.id, "ב", "d2")
    assert [e.kind for e in reg.events(s.id)] == ["close", "reopen"]
    regs = {r.student_name: r for r in reg.registrations(s.id)}
    assert not regs["א"].after_close and regs["ב"].after_close


def test_reopen_route_needs_admin_key(client):
    sid, h, _ = _lecture(client)
    client.post(f"/api/sessions/{sid}/close", headers=h)
    assert client.post(f"/api/sessions/{sid}/reopen").status_code == 403
    assert client.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["closed"]


def test_reopen_lets_students_check_in_again_and_keeps_old(client):
    sid, h, _ = _lecture(client)
    assert _attend(client, sid, h, ROSTER[0], "d1")["ok"]
    client.post(f"/api/sessions/{sid}/close", headers=h)
    assert _attend(client, sid, h, ROSTER[1], "d2")["code"] == "closed"
    r = client.post(f"/api/sessions/{sid}/reopen", headers=h)
    assert r.status_code == 200 and r.get_json()["ok"]
    q = client.get(f"/api/sessions/{sid}/qr", headers=h).get_json()
    assert q["closed"] is False and q["scans"] == 1          # projector shows the QR again
    assert _attend(client, sid, h, ROSTER[1], "d2")["ok"]
    assert client.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["scans"] == 2


def test_excel_has_close_reopen_times_and_after_close_mark(client):
    sid, h, key = _lecture(client)
    _attend(client, sid, h, ROSTER[0], "d1")
    client.post(f"/api/sessions/{sid}/close", headers=h)
    client.post(f"/api/sessions/{sid}/reopen", headers=h)
    _attend(client, sid, h, ROSTER[1], "d2")
    client.post(f"/api/sessions/{sid}/close", headers=h)
    wb = load_workbook(io.BytesIO(client.get(f"/api/sessions/{sid}/report.xlsx?key={key}").data))
    summary = {ws_row[0]: ws_row[1] for ws_row in wb["סיכום"].iter_rows(values_only=True) if ws_row[0]}
    assert re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", summary["רישום נסגר ב-"])
    assert re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", summary["רישום נפתח מחדש ב-"])
    assert summary["רישום נסגר ב-"].count(",") == 1          # closed twice -> both times listed
    notes = {r[1]: r[4] for r in wb["נוכחות"].iter_rows(min_row=2, values_only=True)}
    assert notes[ROSTER[1]] == AFTER_CLOSE == "נרשם אחרי סגירה"
    assert not notes[ROSTER[0]] and not notes[ROSTER[2]]


def test_excel_without_close_has_no_reopen_rows(client):
    sid, h, key = _lecture(client)
    wb = load_workbook(io.BytesIO(client.get(f"/api/sessions/{sid}/report.xlsx?key={key}").data))
    keys = [r[0] for r in wb["סיכום"].iter_rows(values_only=True)]
    assert "רישום נפתח מחדש ב-" not in keys


def test_online_sheet_shows_after_close_note(client):
    sid, h, _ = _lecture(client)
    client.post(f"/api/sessions/{sid}/close", headers=h)
    client.post(f"/api/sessions/{sid}/reopen", headers=h)
    _attend(client, sid, h, ROSTER[2], "d3")
    rows = client.get(f"/api/sessions/{sid}/sheet", headers=h).get_json()["rows"]
    assert [r["note"] for r in rows if r["name"] == ROSTER[2]] == [AFTER_CLOSE]


def test_lecturer_page_reopen_button_and_confirm():
    src = (BASE / "static" / "lecturer.html").read_text(encoding="utf-8")
    assert "▶ פתח רישום מחדש" in src
    assert 'confirm("לפתוח שוב את הרישום? סטודנטים יוכלו להירשם")' in src
    assert '"/reopen"' in src


def test_projector_redraws_qr_after_reopen():
    src = (BASE / "static" / "projector.html").read_text(encoding="utf-8")
    assert "last = null" in src   # closing forgets the old QR so a reopen always draws a fresh one
