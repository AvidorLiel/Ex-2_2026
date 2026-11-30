"""FR-15 Online spreadsheet (branch feature/online-sheet).

The assignment asks for an "online/offline spreadsheet". Offline = the Excel download (FR-14).
Online = a live page for the lecturer with ALL roster students (present/absent, check-in time),
summary counts and the trust status, refreshed every 3 s, plus a CSV download.
"""
import csv
import io
import re

import pytest

from app import create_app
from core.roster import Roster
from core.sheet import ABSENT, HEADERS, NOT_IN_ROSTER, PRESENT, AttendanceSheet


class _Reg:
    def __init__(self, name, t):
        self.student_name, self.created_at = name, t


# ---------------- core: AttendanceSheet ----------------
def test_rows_list_whole_roster_in_order_then_extra_names():
    roster = Roster(["דנה כהן", "יוסי לוי", "מאיה בן-דוד"])
    regs = [_Reg("מאיה בן-דוד", "2026-11-30 10:01:00"), _Reg("זר", "2026-11-30 10:02:00")]
    rows = AttendanceSheet().rows(roster, regs)
    assert [(r.number, r.name, r.present, r.time, r.note) for r in rows] == [
        (1, "דנה כהן", False, "", ""),
        (2, "יוסי לוי", False, "", ""),
        (3, "מאיה בן-דוד", True, "2026-11-30 10:01:00", ""),
        (4, "זר", True, "2026-11-30 10:02:00", NOT_IN_ROSTER),
    ]
    assert rows[2].status == PRESENT and rows[0].status == ABSENT


def test_empty_roster_lists_only_checked_in_names_without_note():
    rows = AttendanceSheet().rows(Roster([]), [_Reg("א ב", "t1")])
    assert [(r.name, r.present, r.note) for r in rows] == [("א ב", True, "")]


def test_summary_counts():
    roster = Roster(["a", "b", "c"])
    rows = AttendanceSheet().rows(roster, [_Reg("a", "t")])
    assert AttendanceSheet().summary(rows) == {"total": 3, "present": 1, "absent": 2}


def test_csv_has_bom_hebrew_headers_and_all_rows():
    rows = AttendanceSheet().rows(Roster(["דנה כהן", "יוסי לוי"]), [_Reg("יוסי לוי", "10:00")])
    data = AttendanceSheet().to_csv(rows)
    assert data.startswith(b"\xef\xbb\xbf")            # BOM: Excel shows Hebrew correctly
    table = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    assert table[0] == HEADERS == ["#", "שם הסטודנט", "סטטוס", "שעת סריקה", "הערה"]
    assert table[1:] == [["1", "דנה כהן", ABSENT, "", ""], ["2", "יוסי לוי", PRESENT, "10:00", ""]]


@pytest.mark.parametrize("name", ["=HYPERLINK(\"x\")", "+1", "-2", "@cmd"])
def test_csv_neutralizes_formula_names(name):
    """A typed name must never run as a spreadsheet formula (CSV injection)."""
    data = AttendanceSheet().to_csv(AttendanceSheet().rows(Roster([]), [_Reg(name, "t")]))
    cell = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))[1][1]
    assert cell == "'" + name


# ---------------- API ----------------
@pytest.fixture
def lecture(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\nדנה כהן\nיוסי לוי\nמאיה בן-דוד\n", encoding="utf-8")
    c = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t",
                   period=10).test_client()
    d = c.post("/api/sessions", json={"course": "מבוא"}).get_json()
    h = {"X-Admin-Key": d["admin_key"]}
    qr = c.get(f"/api/sessions/{d['session_id']}/qr", headers=h).get_json()["payload"]
    assert c.post("/api/attend", json={"qr": qr, "student_name": "יוסי לוי",
                                       "device_id": "d1"}).get_json()["ok"]
    return c, d["session_id"], d["admin_key"]


def test_sheet_api_requires_admin_key(lecture):
    c, sid, _ = lecture
    assert c.get(f"/api/sessions/{sid}/sheet").status_code == 403
    assert c.get(f"/api/sessions/{sid}/sheet", headers={"X-Admin-Key": "x"}).status_code == 403
    assert c.get(f"/api/sessions/{sid}/sheet.csv?key=x").status_code == 403


def test_sheet_api_returns_all_students_summary_and_trust(lecture):
    c, sid, key = lecture
    d = c.get(f"/api/sessions/{sid}/sheet", headers={"X-Admin-Key": key}).get_json()
    assert d["course"] == "מבוא" and d["closed"] is False
    assert [(r["name"], r["present"]) for r in d["rows"]] == [
        ("דנה כהן", False), ("יוסי לוי", True), ("מאיה בן-דוד", False)]
    assert d["rows"][1]["time"] and d["rows"][1]["status"] == PRESENT
    assert d["summary"] == {"total": 3, "present": 1, "absent": 2, "scans": 1, "headcount": None}
    assert d["trust"]["level"] == "UNKNOWN"
    c.post(f"/api/sessions/{sid}/headcount", headers={"X-Admin-Key": key}, data={"count": "1"})
    d = c.get(f"/api/sessions/{sid}/sheet", headers={"X-Admin-Key": key}).get_json()
    assert d["summary"]["headcount"] == 1 and d["trust"]["level"] == "GREEN"


def test_sheet_csv_download(lecture):
    c, sid, key = lecture
    r = c.get(f"/api/sessions/{sid}/sheet.csv?key={key}")
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert f"attendance_{sid}.csv" in r.headers["Content-Disposition"]
    table = list(csv.reader(io.StringIO(r.data.decode("utf-8-sig"))))
    assert len(table) == 4 and table[2][1:3] == ["יוסי לוי", PRESENT]


# ---------------- pages ----------------
def test_sheet_page_refreshes_every_3_seconds_and_offers_csv(lecture):
    c, _, _ = lecture
    html = c.get("/sheet").get_data(as_text=True)
    assert re.search(r"setInterval\(\s*refresh\s*,\s*3000\s*\)", html)
    assert '"X-Admin-Key"' in html and "/sheet.csv?key=" in html
    assert "הורדת CSV" in html
    assert "textContent" in html and "innerHTML = `${" not in html   # names never parsed as HTML


def test_lecturer_page_links_to_the_online_sheet(lecture):
    c, _, _ = lecture
    html = c.get("/lecturer").get_data(as_text=True)
    assert 'id="sheetLink"' in html
    assert re.search(r'\$\("sheetLink"\)\.href\s*=\s*`/sheet#sid=\$\{S\.sid\}&key=', html)
