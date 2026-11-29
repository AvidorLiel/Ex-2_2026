"""Unit tests for the core classes (TokenManager, TrustEvaluator, Registry, Roster, Report)."""
import io

import pytest
from openpyxl import load_workbook

from core.headcount import HeadcountError, parse_count
from core.registry import AttendanceRegistry, RegistrationError
from core.report import ReportGenerator
from core.roster import Roster
from core.token_manager import TokenManager
from core.trust import GREEN, RED, UNKNOWN, YELLOW, TrustEvaluator


class FakeClock:
    """Controllable clock injected into TokenManager, so tests move time without sleeping."""
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


# ---------------- TokenManager ----------------
def test_token_valid_now_and_in_grace_window():
    """Req: a QR code is valid in its window and the next one (grace), then expires."""
    clock = FakeClock()
    tm = TokenManager("secret", period_seconds=10, clock=clock)
    tok = tm.current_token("s1")
    assert tm.is_valid("s1", tok)
    clock.t += 10            # next window: previous token still accepted
    assert tm.is_valid("s1", tok)
    clock.t += 10            # two windows later: expired
    assert not tm.is_valid("s1", tok)


def test_token_changes_every_period_and_is_session_bound():
    """Req: the QR changes every period and a code of one lecture is rejected for another."""
    clock = FakeClock()
    tm = TokenManager("secret", period_seconds=10, clock=clock)
    a = tm.current_token("s1")
    assert not tm.is_valid("s2", a)  # cannot reuse a token for another lecture
    clock.t += 10
    assert tm.current_token("s1") != a


def test_forged_token_and_other_secret_rejected():
    """Req: guessed tokens and tokens made with another secret are rejected."""
    tm = TokenManager("secret")
    assert not tm.is_valid("s1", "000000000000")
    other = TokenManager("another-secret")
    assert not tm.is_valid("s1", other.current_token("s1"))


def test_qr_payload_roundtrip_and_malformed():
    """Req: the QR text is 'ATT:<session>:<token>'; URLs and empty text are not accepted."""
    tm = TokenManager("secret")
    sid, tok = TokenManager.parse_payload(tm.qr_payload("abc"))
    assert sid == "abc" and tm.is_valid(sid, tok)
    assert TokenManager.parse_payload("https://example.com") is None
    assert TokenManager.parse_payload("") is None


# ---------------- TrustEvaluator ----------------
@pytest.mark.parametrize("scans,heads,level", [
    (30, 30, GREEN), (30, 29, GREEN), (30, 32, GREEN),   # within tolerance
    (35, 30, RED),                                        # more scans than people
    (25, 30, YELLOW),                                     # people did not scan
    (0, 0, GREEN),
])
def test_trust_levels(scans, heads, level):
    """Req: trust is GREEN within tolerance, RED for extra scans, YELLOW for missing scans."""
    assert TrustEvaluator().evaluate(scans, heads).level == level


def test_trust_unknown_without_photo_and_tolerance_scales():
    """Req: no photo -> UNKNOWN; tolerance = max(2, 10% of headcount)."""
    ev = TrustEvaluator()
    assert ev.evaluate(10, None).level == UNKNOWN
    assert ev.tolerance_for(10) == 2      # minimum
    assert ev.tolerance_for(80) == 8      # 10% for big classes
    assert ev.evaluate(88, 80).level == GREEN
    assert ev.evaluate(89, 80).level == RED


def test_trust_score():
    """Req: trust score = smaller/bigger * 100."""
    assert TrustEvaluator().evaluate(45, 50).score == 90


# ---------------- AttendanceRegistry ----------------
@pytest.fixture
def reg(tmp_path):
    return AttendanceRegistry(str(tmp_path / "t.db"))


def test_register_and_count(reg):
    """Req: valid check-ins are stored and counted per lecture."""
    s = reg.create_session("OOP")
    reg.register(s.id, "נועה כהן", "dev1")
    reg.register(s.id, "דניאל לוי", "dev2")
    assert reg.count(s.id) == 2


def test_same_device_cannot_register_two_students(reg):
    """Req: one device checks in only one student per lecture; the attempt is flagged."""
    s = reg.create_session("OOP")
    reg.register(s.id, "נועה כהן", "dev1")
    with pytest.raises(RegistrationError) as e:
        reg.register(s.id, "דניאל לוי", "dev1")
    assert e.value.code == "device_used"
    assert reg.count(s.id) == 1
    assert reg.flags(s.id)[0].kind == "device_reuse"


def test_name_cannot_be_registered_from_second_device(reg):
    """Req: a name checked in once cannot be checked in from another device; flagged."""
    s = reg.create_session("OOP")
    reg.register(s.id, "נועה כהן", "dev1")
    with pytest.raises(RegistrationError) as e:
        reg.register(s.id, "נועה כהן", "dev2")
    assert e.value.code == "name_taken"
    assert len(reg.flags(s.id)) == 1


def test_rescan_same_device_is_harmless(reg):
    """Req: re-scanning from the same phone is accepted quietly and not flagged."""
    s = reg.create_session("OOP")
    reg.register(s.id, "נועה כהן", "dev1")
    with pytest.raises(RegistrationError) as e:
        reg.register(s.id, "נועה כהן", "dev1")
    assert e.value.code == "already_registered"
    assert reg.flags(s.id) == []      # not suspicious


def test_device_can_attend_different_lectures(reg):
    """Req: the one-device rule applies per lecture, not across lectures."""
    a, b = reg.create_session("A"), reg.create_session("B")
    reg.register(a.id, "נועה כהן", "dev1")
    reg.register(b.id, "נועה כהן", "dev1")
    assert reg.count(a.id) == reg.count(b.id) == 1


# ---------------- Roster ----------------
def test_roster_from_csv(tmp_path):
    """Req: the roster loads names from CSV, normalising spaces and dropping blanks/duplicates."""
    p = tmp_path / "s.csv"
    p.write_text("name\nנועה כהן\n\nנועה כהן\n דניאל  לוי \n", encoding="utf-8")
    r = Roster.from_csv(p)
    assert r.names == ["נועה כהן", "דניאל לוי"]
    assert r.contains("דניאל לוי") and not r.contains("מישהו אחר")


def test_empty_roster_allows_any_name(tmp_path):
    """Req: with no roster file, any name may check in."""
    r = Roster.from_csv(tmp_path / "missing.csv")
    assert r.is_empty() and r.contains("כל שם")


# ---------------- headcount parsing ----------------
def test_parse_count():
    """Req: the headcount number is extracted from a model's text answer, or an error is raised."""
    assert parse_count("27") == 27
    assert parse_count("There are 31 people.") == 31
    with pytest.raises(HeadcountError):
        parse_count("I can't tell")


# ---------------- ReportGenerator ----------------
def test_report_has_all_students_and_status(reg):
    """Req: the Excel report has Summary/Attendance/Flags with present, absent and flags."""
    roster = Roster(["נועה כהן", "דניאל לוי", "מאיה מזרחי"])
    s = reg.create_session("OOP")
    reg.register(s.id, "נועה כהן", "d1")
    reg.register(s.id, "דניאל לוי", "d2")
    with pytest.raises(RegistrationError):
        reg.register(s.id, "מאיה מזרחי", "d1")
    reg.set_headcount(s.id, 2, "manual")
    s = reg.get_session(s.id)
    trust = TrustEvaluator().evaluate(2, 2)
    data = ReportGenerator().build(s, reg.registrations(s.id), reg.flags(s.id), roster, trust)

    wb = load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["סיכום", "נוכחות", "התראות"]
    att = wb["נוכחות"]
    statuses = {att.cell(r, 2).value: att.cell(r, 3).value for r in range(2, att.max_row + 1)}
    assert statuses == {"נועה כהן": "נוכח/ת", "דניאל לוי": "נוכח/ת", "מאיה מזרחי": "נעדר/ת"}
    assert wb["התראות"].cell(2, 2).value == "device_reuse"
    summary = {wb["סיכום"].cell(r, 1).value: wb["סיכום"].cell(r, 2).value for r in range(3, 15)}
    assert summary["סטטוס"] == "תקין" and summary["סריקות QR"] == 2
