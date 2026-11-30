"""RED may be a photo that missed people (branch fix/red-retake-hint).

Real finding (docs/headcount-results.md §7): Gemini once undercounted an honest class by 7,
which would show RED. So with RED the lecturer page and the Excel summary suggest a retake.
"""
import io

import pytest
from openpyxl import load_workbook

from app import create_app
from core.trust import GREEN, RED, RETAKE_HINT, UNKNOWN, YELLOW, TrustEvaluator

HINT = "ייתכן שהספירה מהתמונה חסרה – מומלץ לצלם שוב מזווית שרואים את כל השורות"


def test_hint_text_is_exact():
    assert RETAKE_HINT == HINT


@pytest.mark.parametrize("scans, heads, level, hint", [
    (45, 31, RED, HINT),      # honest class of 45, photo missed people -> RED + hint
    (38, 38, GREEN, ""),
    (20, 38, YELLOW, ""),
    (5, None, UNKNOWN, ""),
])
def test_only_red_gets_the_hint(scans, heads, level, hint):
    t = TrustEvaluator().evaluate(scans, heads)
    assert t.level == level and t.hint == hint


class _Count(object):
    name = "fake"

    def __init__(self, n):
        self.n = n

    def count(self, b):
        return self.n


def _session_with(tmp_path, scans, heads):
    roster = tmp_path / "s.csv"
    roster.write_text("name\n" + "\n".join(f"s{i}" for i in range(scans)), encoding="utf-8")
    c = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t",
                   counter=_Count(heads), period=10).test_client()
    d = c.post("/api/sessions", json={"course": "x"}).get_json()
    sid, h = d["session_id"], {"X-Admin-Key": d["admin_key"]}
    for i in range(scans):
        qr = c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]
        assert c.post("/api/attend", json={"qr": qr, "student_name": f"s{i}",
                                           "device_id": f"d{i}"}).get_json()["ok"]
    c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": str(heads)})
    return c, sid, h, d["admin_key"]


def _summary_values(c, sid, key):
    r = c.get(f"/api/sessions/{sid}/report.xlsx?key={key}")
    ws = load_workbook(io.BytesIO(r.data))["סיכום"]
    return [str(v) for row in ws.iter_rows(values_only=True) for v in row if v is not None]


def test_red_status_and_excel_include_the_hint(tmp_path):
    c, sid, h, key = _session_with(tmp_path, scans=10, heads=5)
    st = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert st["trust"]["level"] == "RED" and st["trust"]["hint"] == HINT
    assert HINT in _summary_values(c, sid, key)


def test_green_status_and_excel_have_no_hint(tmp_path):
    c, sid, h, key = _session_with(tmp_path, scans=5, heads=5)
    st = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert st["trust"]["level"] == "GREEN" and st["trust"]["hint"] == ""
    assert HINT not in _summary_values(c, sid, key)


def test_lecturer_page_shows_the_hint(tmp_path):
    c = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"),
                   secret="t").test_client()
    html = c.get("/lecturer").get_data(as_text=True)
    assert "t.hint" in html
