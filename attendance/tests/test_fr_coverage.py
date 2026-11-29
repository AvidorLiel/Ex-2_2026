"""Extra tests that close the gaps found while mapping SRS requirements to tests.

Each test names the requirement it checks (FR-x / NFR-x in docs/SRS.md).
Everything runs offline: the headcount model is a fake Strategy, Gemini's HTTP call
is replaced with a fake `requests.post`, YOLO is replaced with a fake `ultralytics`
module, and only the OpenCV Haar cascade (shipped inside opencv-python) runs for real.
No real roster (students.csv), no .env secrets, no network.
"""
import io
import re
import sys
import threading
import types

import cv2
import pytest
from openpyxl import load_workbook
from PIL import Image

import core.headcount as hc
from app import create_app
from core.headcount import (GeminiCounter, HeadcountError, HeadcountService,
                            OpenCVFaceCounter, YoloCounter, build_counter)
from core.registry import AttendanceRegistry, RegistrationError
from core.report import ReportGenerator
from core.roster import Roster
from core.token_manager import TokenManager
from core.trust import GREEN, RED, YELLOW, TrustEvaluator

NAMES = ("נועה כהן", "דניאל לוי", "מאיה מזרחי")


class FakeCounter(HeadcountService):
    """Headcount Strategy test double: fixed number, or raises like a failing model."""
    name = "fake"

    def __init__(self, n=3, fail=False):
        self.n, self.fail = n, fail

    def count(self, image_bytes):
        if self.fail:
            raise HeadcountError("model is down")
        return self.n


@pytest.fixture
def make_client(tmp_path):
    def _make(names=NAMES, counter=None):
        roster = tmp_path / "students.csv"
        roster.write_text("name\n" + "\n".join(names), encoding="utf-8")
        app = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster),
                         secret="test", counter=counter or FakeCounter(), period=10)
        return app.test_client()
    return _make


def open_lecture(c, course="OOP"):
    d = c.post("/api/sessions", json={"course": course}).get_json()
    return d["session_id"], {"X-Admin-Key": d["admin_key"]}


def scan(c, sid, h, name, device):
    qr = c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]
    return c.post("/api/attend", json={"qr": qr, "student_name": name, "device_id": device})


def png_bytes(size=(64, 64), color="white"):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


# ---------------- FR-1 Open session ----------------
def test_fr1_open_session_returns_id_key_and_default_course(make_client):
    """FR-1: new 6-hex session id + random admin key; empty course -> 'Lecture'."""
    c = make_client()
    a = c.post("/api/sessions", json={"course": "OOP"}).get_json()
    b = c.post("/api/sessions", json={"course": "   "}).get_json()
    d = c.post("/api/sessions", json={}).get_json()
    assert a["ok"] and a["course"] == "OOP"
    assert re.fullmatch(r"[0-9a-f]{6}", a["session_id"])
    assert b["course"] == "Lecture" and d["course"] == "Lecture"
    assert len({a["session_id"], b["session_id"], d["session_id"]}) == 3
    assert len({a["admin_key"], b["admin_key"], d["admin_key"]}) == 3
    assert len(a["admin_key"]) >= 16


# ---------------- FR-2 Rotating projector QR ----------------
def test_fr2_qr_endpoint_payload_countdown_and_live_count(make_client):
    """FR-2: /qr returns 'ATT:<sid>:<token>', seconds left, period (10 s) and live count."""
    c = make_client()
    sid, h = open_lecture(c)
    q = c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()
    assert re.fullmatch(rf"ATT:{sid}:[0-9a-f]{{12}}", q["payload"])
    assert q["period"] == 10 and 0 < q["seconds_left"] <= 10
    assert q["closed"] is False and q["scans"] == 0
    scan(c, sid, h, "נועה כהן", "d1")
    assert c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["scans"] == 1


def test_fr2_seconds_left_follows_clock():
    """FR-2: the countdown is driven by the (injected) clock."""
    t = {"now": 1003.0}
    tm = TokenManager("s", period_seconds=10, clock=lambda: t["now"])
    assert tm.seconds_left() == pytest.approx(7.0)
    t["now"] = 1009.5
    assert tm.seconds_left() == pytest.approx(0.5)


def test_fr3_empty_secret_is_refused():
    """FR-3 / NFR-5: a TokenManager without a secret cannot be created."""
    with pytest.raises(ValueError):
        TokenManager("")


# ---------------- FR-4 Student name selection ----------------
def test_fr4_roster_endpoint_lists_names(make_client):
    """FR-4: GET /api/roster returns the roster names in file order."""
    assert make_client().get("/api/roster").get_json() == {"names": list(NAMES)}


def test_fr4_empty_roster_endpoint_and_any_name_accepted(make_client):
    """FR-4: empty roster -> empty list, and any name may check in."""
    c = make_client(names=())
    assert c.get("/api/roster").get_json() == {"names": []}
    sid, h = open_lecture(c)
    assert scan(c, sid, h, "שם חופשי", "d1").get_json()["ok"]


def test_fr4_roster_csv_without_header_and_with_bom(tmp_path):
    """FR-4: CSV without a 'name' header uses the first column; Excel's BOM is stripped."""
    p = tmp_path / "s.csv"
    p.write_text("נועה כהן,x\nדניאל לוי,y\n", encoding="utf-8")
    assert Roster.from_csv(p).names == ["נועה כהן", "דניאל לוי"]
    p.write_text("name\nנועה כהן\n", encoding="utf-8-sig")
    assert Roster.from_csv(p).names == ["נועה כהן"]
    p.write_text("", encoding="utf-8")
    assert Roster.from_csv(p).is_empty()


# ---------------- FR-5 Check-in ----------------
def test_fr5_missing_fields_and_unknown_session(make_client):
    """FR-5: missing name/device -> missing_fields; unknown session id -> 404 no_session."""
    c = make_client()
    sid, h = open_lecture(c)
    qr = c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]
    r = c.post("/api/attend", json={"qr": qr, "student_name": "", "device_id": "d1"})
    assert r.status_code == 400 and r.get_json()["code"] == "missing_fields"
    r = c.post("/api/attend", json={"qr": qr, "student_name": "נועה כהן", "device_id": " "})
    assert r.get_json()["code"] == "missing_fields"
    r = c.post("/api/attend", json={"qr": "ATT:ffffff:000000000000",
                                    "student_name": "נועה כהן", "device_id": "d1"})
    assert r.status_code == 404 and r.get_json()["code"] == "no_session"


def test_fr5_check_order(make_client):
    """FR-5: format -> session -> open -> token -> roster (earlier checks win)."""
    c = make_client()
    sid, h = open_lecture(c)
    bad_tok = f"ATT:{sid}:000000000000"
    # token is checked before the roster
    r = c.post("/api/attend", json={"qr": bad_tok, "student_name": "לא קיים", "device_id": "d"})
    assert r.get_json()["code"] == "expired"
    # bad format is checked before missing fields
    assert c.post("/api/attend", json={"qr": "x"}).get_json()["code"] == "bad_qr"
    # "closed" is checked before the token
    c.post(f"/api/sessions/{sid}/close", headers=h)
    r = c.post("/api/attend", json={"qr": bad_tok, "student_name": "נועה כהן", "device_id": "d"})
    assert r.get_json()["code"] == "closed"


def test_fr5_success_message_and_name_normalised(make_client):
    """FR-5: success returns a message + course; extra spaces in the name are normalised."""
    c = make_client()
    sid, h = open_lecture(c, course="מבוא")
    d = scan(c, sid, h, "  נועה   כהן ", "d1").get_json()
    assert d["ok"] and d["course"] == "מבוא" and d["message"]
    st = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert st["recent"] == ["נועה כהן"]


# ---------------- FR-6 / FR-7 duplicates through the API ----------------
def test_fr6_rescan_same_device_returns_200_not_flagged(make_client):
    """FR-6: same student + same phone again -> 200 ok 'already_registered', no flag."""
    c = make_client()
    sid, h = open_lecture(c)
    scan(c, sid, h, "נועה כהן", "d1")
    r = scan(c, sid, h, "נועה כהן", "d1")
    assert r.status_code == 200
    assert r.get_json()["ok"] is True and r.get_json()["code"] == "already_registered"
    st = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert st["scans"] == 1 and st["flags"] == 0


def test_fr7_both_duplicate_rules_return_409_and_flag(make_client):
    """FR-7a/b: device reuse and name from another device -> 409, each recorded as a flag."""
    c = make_client()
    sid, h = open_lecture(c)
    scan(c, sid, h, "נועה כהן", "d1")
    a = scan(c, sid, h, "דניאל לוי", "d1")          # (a) same phone, second student
    b = scan(c, sid, h, "נועה כהן", "d2")          # (b) same name, another phone
    assert (a.status_code, a.get_json()["code"]) == (409, "device_used")
    assert (b.status_code, b.get_json()["code"]) == (409, "name_taken")
    st = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert st["scans"] == 1 and st["flags"] == 2


def test_fr7_flag_kinds_kept_after_rejection(tmp_path):
    """FR-7: the flag survives even though the check-in raised (no rollback)."""
    reg = AttendanceRegistry(str(tmp_path / "t.db"))
    s = reg.create_session("OOP")
    reg.register(s.id, "נועה כהן", "d1")
    for name, dev in (("דניאל לוי", "d1"), ("נועה כהן", "d2")):
        with pytest.raises(RegistrationError):
            reg.register(s.id, name, dev)
    assert [f.kind for f in reg.flags(s.id)] == ["device_reuse", "name_from_other_device"]
    assert [r.student_name for r in reg.registrations(s.id)] == ["נועה כהן"]


# ---------------- FR-8 Lecturer authorization ----------------
def test_fr8_close_needs_key_and_key_works_as_query_param(make_client):
    """FR-8: /close without key -> 403; ?key= works like the header; other session's key fails."""
    c = make_client()
    sid, h = open_lecture(c)
    sid2, h2 = open_lecture(c)
    assert c.post(f"/api/sessions/{sid}/close").status_code == 403
    assert c.post(f"/api/sessions/{sid}/close", headers=h2).status_code == 403
    assert c.get(f"/api/sessions/{sid}/status?key={h['X-Admin-Key']}").status_code == 200
    assert c.get(f"/api/sessions/{sid}/qr?key={h['X-Admin-Key']}").status_code == 200
    assert c.get("/api/sessions/nosuch/status", headers=h).status_code == 403
    assert c.get(f"/api/sessions/{sid}/status", headers=h).get_json()["closed"] is False


# ---------------- FR-9 Live status ----------------
def test_fr9_status_fields_and_last_8_recent(make_client):
    """FR-9: status has scans, roster size, headcount+method, trust, flags, last 8 names newest first."""
    c = make_client(names=())
    sid, h = open_lecture(c)
    for i in range(10):
        scan(c, sid, h, f"s{i}", f"d{i}")
    c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": "10"})
    st = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert st["scans"] == 10 and st["roster_size"] == 0
    assert st["headcount"] == 10 and st["headcount_method"] == "manual"
    assert st["trust"]["level"] == GREEN and st["trust"]["score"] == 100
    assert st["trust"]["tolerance"] == 2 and st["trust"]["message"]
    assert st["flags"] == 0
    assert st["recent"] == [f"s{i}" for i in range(9, 1, -1)]
    assert make_client().get(f"/api/sessions/{sid}/status", headers=h).get_json()["roster_size"] == 3


# ---------------- FR-10 Photo headcount ----------------
def test_fr10_failing_model_returns_502_and_saves_nothing(make_client):
    """FR-10: if counting fails -> 502 'headcount_failed' with a manual-entry hint; nothing saved."""
    c = make_client(counter=FakeCounter(fail=True))
    sid, h = open_lecture(c)
    r = c.post(f"/api/sessions/{sid}/headcount", headers=h,
               data={"photo": (io.BytesIO(b"img"), "a.jpg")}, content_type="multipart/form-data")
    assert r.status_code == 502 and r.get_json()["code"] == "headcount_failed"
    assert "ידנית" in r.get_json()["error"]
    assert c.get(f"/api/sessions/{sid}/status", headers=h).get_json()["headcount"] is None


def test_fr10_no_photo_and_too_large_photo(make_client):
    """FR-10: no photo and no count -> 400; a photo over 15 MB is refused (413)."""
    c = make_client()
    sid, h = open_lecture(c)
    assert c.post(f"/api/sessions/{sid}/headcount", headers=h, data={}).status_code == 400
    big = io.BytesIO(b"0" * (15 * 1024 * 1024 + 1))
    r = c.post(f"/api/sessions/{sid}/headcount", headers=h,
               data={"photo": (big, "big.jpg")}, content_type="multipart/form-data")
    assert r.status_code == 413


def test_fr10_nfr3_photo_not_written_to_disk(make_client, tmp_path):
    """FR-10 / NFR-3: after a photo upload only the number is kept; no new file appears."""
    c = make_client(counter=FakeCounter(4))
    sid, h = open_lecture(c)
    before = sorted(p.name for p in tmp_path.rglob("*"))
    c.post(f"/api/sessions/{sid}/headcount", headers=h,
           data={"photo": (io.BytesIO(png_bytes()), "class.png")}, content_type="multipart/form-data")
    assert sorted(p.name for p in tmp_path.rglob("*")) == before
    assert c.get(f"/api/sessions/{sid}/status", headers=h).get_json()["headcount"] == 4


class _FakeOpenCV(HeadcountService):
    name = "opencv"

    def count(self, b):
        return 0


def test_fr10_build_counter_factory_choice(monkeypatch):
    """FR-10: provider choice; 'auto' = Gemini if key, else YOLO if installed, else OpenCV.
    (OpenCV is replaced by a fake here, so the factory logic is tested independently of cv2.)"""
    monkeypatch.setattr(hc, "OpenCVFaceCounter", _FakeOpenCV)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    assert isinstance(build_counter("gemini"), GeminiCounter)
    assert isinstance(build_counter("AUTO"), GeminiCounter)
    assert isinstance(build_counter(None), GeminiCounter)
    assert isinstance(build_counter("opencv"), _FakeOpenCV)

    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(HeadcountError):
        build_counter("gemini")                       # explicit gemini without a key

    def no_yolo():
        raise ImportError("ultralytics not installed")
    monkeypatch.setattr(hc, "YoloCounter", no_yolo)
    assert isinstance(build_counter("auto"), _FakeOpenCV)

    class FakeYolo(HeadcountService):
        name = "yolo"

        def count(self, b):
            return 0
    monkeypatch.setattr(hc, "YoloCounter", FakeYolo)
    assert build_counter("auto").name == "yolo"


def test_headcount_service_is_abstract():
    """FR-10 / NFR-10: the Strategy interface cannot be used without count()."""
    with pytest.raises(TypeError):
        HeadcountService()


class _FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self._payload, self.text = status, payload, str(payload)

    def json(self):
        return self._payload


def test_gemini_counter_with_mocked_http(monkeypatch):
    """FR-10 / NFR-3 / NFR-7: Gemini gets a JPEG + count-only prompt, 60 s timeout; errors -> HeadcountError."""
    import requests
    calls = []

    def fake_post(url, params=None, json=None, timeout=None):
        calls.append((url, params, json, timeout))
        return responses.pop(0)

    responses = [
        _FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": "There are 12 people"}]}}]}),
        _FakeResponse(500, {"error": "boom"}),
        _FakeResponse(200, {"candidates": []}),
        _FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": "no idea"}]}}]}),
    ]
    monkeypatch.setattr(requests, "post", fake_post)
    g = GeminiCounter("fake-key", model="m1")
    assert g.count(png_bytes((3000, 2000))) == 12
    url, params, body, timeout = calls[0]
    assert "models/m1:generateContent" in url and params == {"key": "fake-key"}
    assert timeout == 60
    parts = body["contents"][0]["parts"]
    assert "Count the number of people" in parts[0]["text"]
    assert parts[1]["inline_data"]["mime_type"] == "image/jpeg"
    for _ in range(3):
        with pytest.raises(HeadcountError):
            g.count(png_bytes())


def test_gemini_counter_requires_key():
    """FR-10: GeminiCounter without an API key raises HeadcountError."""
    with pytest.raises(HeadcountError):
        GeminiCounter("")


def test_yolo_counter_with_fake_ultralytics(monkeypatch):
    """FR-10: YoloCounter counts 'person' boxes (class 0) - fake ultralytics module, no download."""
    seen = {}

    class FakeYOLO:
        def __init__(self, weights):
            seen["weights"] = weights

        def __call__(self, img, classes=None, conf=None, verbose=None):
            seen.update(classes=classes, conf=conf, size=img.size)
            return [types.SimpleNamespace(boxes=[1, 2, 3, 4, 5])]

    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=FakeYOLO))
    y = YoloCounter()
    assert y.count(png_bytes((40, 30))) == 5
    assert seen == {"weights": "yolov8n.pt", "classes": [0], "conf": 0.25, "size": (40, 30)}


_OPENCV_BUG = ("BUG: requirements.txt allows opencv-python>=4.8, and pip installs 5.x, which has no "
               "cv2.CascadeClassifier and no Haar cascade files -> OpenCVFaceCounter() raises "
               "AttributeError, so the OpenCV fallback of FR-10/NFR-12 is unavailable "
               "(the app still answers 502 and manual entry works). Fix: pin opencv-python<5.")
_opencv_broken = pytest.mark.xfail(not hasattr(cv2, "CascadeClassifier"), strict=True,
                                   reason=_OPENCV_BUG)


@_opencv_broken
def test_fr10_build_counter_real_opencv():
    """FR-10 / NFR-12: the real offline fallback can be built by the factory."""
    assert build_counter("opencv").name == "opencv"


@_opencv_broken
def test_opencv_counter_offline():
    """FR-10: OpenCV baseline finds 0 faces in a blank image; unreadable bytes -> HeadcountError."""
    cv = OpenCVFaceCounter()
    assert cv.name == "opencv"
    assert cv.count(png_bytes((120, 120))) == 0
    with pytest.raises(HeadcountError):
        cv.count(b"not an image")


# ---------------- FR-11 Manual headcount ----------------
def test_fr11_manual_rejects_non_integer_and_replaces_value(make_client):
    """FR-11: non-integer rejected; JSON body works; a new value replaces the old (also a photo value)."""
    c = make_client(counter=FakeCounter(5))
    sid, h = open_lecture(c)
    for bad in ("abc", "2.5", "-3"):
        assert c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": bad}).status_code == 400
    c.post(f"/api/sessions/{sid}/headcount", headers=h,
           data={"photo": (io.BytesIO(b"x"), "a.jpg")}, content_type="multipart/form-data")
    assert c.post(f"/api/sessions/{sid}/headcount", headers=h, json={"count": 0}).get_json() == \
        {"ok": True, "headcount": 0, "method": "manual"}
    c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": "9"})
    st = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert (st["headcount"], st["headcount_method"]) == (9, "manual")


# ---------------- FR-12 Trust evaluation ----------------
def test_fr12_tolerance_rounds_up_and_boundaries():
    """FR-12: tolerance = max(2, ceil(10%)); boundaries on both sides; Hebrew message."""
    ev = TrustEvaluator()
    assert ev.tolerance_for(0) == 2 and ev.tolerance_for(25) == 3 and ev.tolerance_for(21) == 3
    assert ev.evaluate(27, 30).level == GREEN    # diff -3 == tol 3
    assert ev.evaluate(26, 30).level == YELLOW
    assert ev.evaluate(33, 30).level == GREEN
    assert ev.evaluate(34, 30).level == RED
    r = ev.evaluate(0, 0)
    assert r.score == 100 and r.tolerance == 2
    assert re.search(r"[֐-׿]", ev.evaluate(34, 30).message)   # Hebrew text
    u = ev.evaluate(5, None)
    assert u.score is None and u.headcount is None and u.scans == 5


def test_fr12_yellow_through_api(make_client):
    """FR-12: fewer scans than people (beyond tolerance) -> YELLOW on the status endpoint."""
    c = make_client()
    sid, h = open_lecture(c)
    scan(c, sid, h, "נועה כהן", "d1")
    c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": "10"})
    t = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()["trust"]
    assert t["level"] == YELLOW and t["score"] == 10


# ---------------- FR-13 Close registration ----------------
def test_fr13_closed_flag_visible_to_projector_and_status(make_client):
    """FR-13: after close, /qr and /status report closed=True (projector dims the QR)."""
    c = make_client()
    sid, h = open_lecture(c)
    assert c.post(f"/api/sessions/{sid}/close", headers=h).get_json() == {"ok": True}
    assert c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["closed"] is True
    assert c.get(f"/api/sessions/{sid}/status", headers=h).get_json()["closed"] is True


# ---------------- FR-14 Excel report ----------------
def test_fr14_report_filename_rtl_and_summary_fields(make_client):
    """FR-14: file attendance_<sid>.xlsx, all sheets RTL, summary rows filled."""
    c = make_client()
    sid, h = open_lecture(c, course="מבוא")
    scan(c, sid, h, "נועה כהן", "d1")
    scan(c, sid, h, "דניאל לוי", "d1")              # flagged
    c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": "1"})
    rep = c.get(f"/api/sessions/{sid}/report.xlsx", headers=h)
    assert rep.status_code == 200
    assert f"attendance_{sid}.xlsx" in rep.headers["Content-Disposition"]
    assert rep.mimetype.endswith("spreadsheetml.sheet")
    wb = load_workbook(io.BytesIO(rep.data))
    assert all(ws.sheet_view.rightToLeft for ws in wb.worksheets)
    ws = wb["סיכום"]
    summary = {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(3, 15)}
    assert summary["קורס / הרצאה"] == "מבוא" and summary["מזהה הרצאה"] == sid
    assert summary["סטודנטים ברשימת הקורס"] == 3 and summary["סריקות QR"] == 1
    assert summary["ספירת ראשים מהתמונה"] == 1 and summary["שיטת הספירה"] == "manual"
    assert summary["טולרנס"] == "±2" and summary["ציון אמון (0-100)"] == 100
    assert summary["סטטוס"] == "תקין" and summary["התראות חשודות"] == 1
    assert summary["נפתחה ב-"] and summary["הסבר"]


def test_fr14_report_marks_names_not_in_roster_and_empty_flags(tmp_path):
    """FR-14: a checked-in name not in the roster is listed and marked; no flags -> 'no alerts' row;
    no headcount -> UNKNOWN status."""
    reg = AttendanceRegistry(str(tmp_path / "t.db"))
    s = reg.create_session("OOP")
    reg.register(s.id, "אורח", "d1")
    roster = Roster(["נועה כהן"])
    data = ReportGenerator().build(s, reg.registrations(s.id), [], roster,
                                   TrustEvaluator().evaluate(1, None))
    wb = load_workbook(io.BytesIO(data))
    att = wb["נוכחות"]
    rows = [[att.cell(r, c).value for c in range(1, 6)] for r in range(2, att.max_row + 1)]
    assert rows[0][1:3] == ["נועה כהן", "נעדר/ת"]
    assert rows[1][1:3] == ["אורח", "נוכח/ת"] and rows[1][4] == "לא ברשימת הקורס"
    assert wb["התראות"].cell(2, 1).value == "אין התראות ✔"
    summary = {wb["סיכום"].cell(r, 1).value: wb["סיכום"].cell(r, 2).value for r in range(3, 15)}
    assert summary["סטטוס"] == "לא נבדק (אין תמונה)" and summary["טולרנס"] == "—"


# ---------------- NFRs that can be checked offline ----------------
def test_nfr8_parallel_checkins_keep_duplicate_rule(tmp_path):
    """NFR-8: 20 threads try to check in different students from ONE device -> exactly 1 accepted."""
    reg = AttendanceRegistry(str(tmp_path / "t.db"))
    s = reg.create_session("OOP")
    ok, errors = [], []

    def worker(i):
        try:
            reg.register(s.id, f"student {i}", "same-phone")
            ok.append(i)
        except RegistrationError as e:
            errors.append(e.code)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(ok) == 1 and reg.count(s.id) == 1
    assert errors == ["device_used"] * 19 and len(reg.flags(s.id)) == 19


def test_nfr12_sessions_survive_restart(tmp_path):
    """NFR-12: a session, its check-ins and headcount are still there after reopening the DB."""
    db = str(tmp_path / "t.db")
    reg = AttendanceRegistry(db)
    s = reg.create_session("OOP")
    reg.register(s.id, "נועה כהן", "d1")
    reg.set_headcount(s.id, 1, "manual")
    reg.close_session(s.id)
    again = AttendanceRegistry(db)
    s2 = again.get_session(s.id)
    assert (s2.course, s2.admin_key, s2.closed, s2.headcount, s2.headcount_method) == \
        ("OOP", s.admin_key, True, 1, "manual")
    assert again.count(s.id) == 1
    assert again.get_session("nosuch") is None
