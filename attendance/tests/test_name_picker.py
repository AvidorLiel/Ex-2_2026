"""Mobile-safe name picker on the scan page (replaces the <datalist>, which did not let
students select a name on phones).

- core/name_search.py: the normalize / match rules (unit tests below).
- static/name_match.js: the same rules in the browser; a parity test checks the constants.
- /scan: serves the picker (buttons, disabled Scan) and no <datalist>.
"""
import re
from pathlib import Path

import pytest

from app import create_app
from core.name_search import (HYPHEN, MAX_RESULTS, REMOVE_CHARS, match_names,
                              normalize_name)

STATIC = Path(__file__).resolve().parents[1] / "static"
ROSTER = ["נועה כהן", "דניאל לוי", "מאיה בן-דוד", "ג'ורג' אבו חצירא", "Dana Levi", "יוסי כהן"]


# ---------------- normalize ----------------
@pytest.mark.parametrize("raw, expected", [
    ("  נועה   כהן ", "נועה כהן"),
    ("מאיה בן-דוד", "מאיה בן דוד"),
    ("ג'ורג' אבו חצירא", "גורג אבו חצירא"),
    ("ג׳ורג׳", "גורג"),
    ('צה"ל ש.', "צהל ש"),
    ("רו״ח, כהן", "רוח כהן"),
    ("DANA Levi", "dana levi"),
    ("", ""),
    (None, ""),
])
def test_normalize_name(raw, expected):
    assert normalize_name(raw) == expected


# ---------------- match ----------------
@pytest.mark.parametrize("query, expected", [
    ("כהן", ["נועה כהן", "יוסי כהן"]),          # last name
    ("נועה", ["נועה כהן"]),                     # first name
    ("כהן נועה", ["נועה כהן"]),                 # reversed order
    ("  נועה   כה ", ["נועה כהן"]),             # extra spaces, partial word
    ("בן דוד", ["מאיה בן-דוד"]),                # hyphen vs space
    ("בןדוד", ["מאיה בן-דוד"]),                 # no space at all
    ("גורג", ["ג'ורג' אבו חצירא"]),             # apostrophes ignored
    ("ג׳ורג", ["ג'ורג' אבו חצירא"]),            # Hebrew geresh vs apostrophe
    ("dana", ["Dana Levi"]),                    # case-insensitive
    ("LEVI", ["Dana Levi"]),
    ("שמעון", []),                              # no match
    ("", []),                                   # empty query -> nothing shown
    ("  ", []),
])
def test_match_names(query, expected):
    names, more = match_names(ROSTER, query)
    assert names == expected and more is False


def test_match_shows_at_most_8_and_says_more():
    roster = [f"סטודנט כהן {i}" for i in range(12)]
    names, more = match_names(roster, "כהן")
    assert len(names) == MAX_RESULTS == 8 and more is True
    names, more = match_names(roster[:8], "כהן")
    assert len(names) == 8 and more is False


def test_match_returns_exact_roster_spelling():
    """The page fills the input with the roster name itself, never the normalized form."""
    assert match_names(ROSTER, "בן דוד")[0] == ["מאיה בן-דוד"]


# ---------------- JS parity ----------------
def _js():
    return (STATIC / "name_match.js").read_text(encoding="utf-8")


def _js_string_const(name):
    m = re.search(rf'const {name} = "((?:[^"\\]|\\.)*)";', _js())
    assert m, f"{name} not found in name_match.js"
    return m.group(1).encode("utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8")


def test_js_uses_the_same_rules_as_python():
    assert _js_string_const("REMOVE_CHARS") == REMOVE_CHARS
    assert _js_string_const("HYPHEN") == HYPHEN
    m = re.search(r"const MAX_RESULTS = (\d+);", _js())
    assert m and int(m.group(1)) == MAX_RESULTS
    for fn in ("function normalizeName", "function matchNames", "toLowerCase()",
               r"replace(/\s+/g, \" \")", "words.every"):
        assert fn.replace('\\"', '"') in _js(), fn


# ---------------- served page ----------------
@pytest.fixture
def client(tmp_path):
    roster = tmp_path / "students.csv"
    roster.write_text("name\n" + "\n".join(ROSTER), encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster),
                      secret="test", period=10).test_client()


def test_scan_page_serves_the_picker_without_datalist(client):
    html = client.get("/scan").get_data(as_text=True)
    assert "<datalist" not in html and 'list="' not in html
    assert '<script src="/static/name_match.js"></script>' in html
    assert 'id="picks"' in html                          # tappable name buttons go here
    assert re.search(r'<button id="scanBtn"[^>]*\bdisabled\b', html), "Scan must start disabled"
    for text in ("המשיכו להקליד כדי לצמצם", "לא נמצא שם כזה. בדקו את האיות או פנו למרצה",
                 "החלף", "unknown_student"):
        assert text in html, text
    assert client.get("/static/name_match.js").status_code == 200


def test_pick_buttons_are_large_enough_for_fingers(client):
    css = client.get("/static/style.css").get_data(as_text=True)
    m = re.search(r"\.pick\s*\{[^}]*min-height:\s*(\d+)px", css)
    assert m and int(m.group(1)) >= 44


def test_server_still_checks_the_exact_roster_name(client):
    """Unchanged source of truth: a normalized / partial name is rejected by the server."""
    d = client.post("/api/sessions", json={"course": "x"}).get_json()
    qr = client.get(f"/api/sessions/{d['session_id']}/qr",
                    headers={"X-Admin-Key": d["admin_key"]}).get_json()["payload"]
    r = client.post("/api/attend", json={"qr": qr, "student_name": "כהן", "device_id": "d1"})
    assert r.get_json()["code"] == "unknown_student"
