"""Integration tests: the full lecture flow through the HTTP API."""
import io

import pytest
from openpyxl import load_workbook

from app import create_app
from core.headcount import HeadcountService


class FakeCounter(HeadcountService):
    """Test double for the headcount Strategy: always returns a fixed number (no ML model)."""
    name = "fake"

    def __init__(self, n):
        self.n = n

    def count(self, image_bytes):
        return self.n


@pytest.fixture
def make_client(tmp_path):
    def _make(heads=3, names=("נועה כהן", "דניאל לוי", "מאיה מזרחי")):
        roster = tmp_path / "students.csv"
        roster.write_text("name\n" + "\n".join(names), encoding="utf-8")
        app = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster),
                         secret="test", counter=FakeCounter(heads))
        return app.test_client()
    return _make


def open_lecture(c):
    d = c.post("/api/sessions", json={"course": "OOP"}).get_json()
    return d["session_id"], {"X-Admin-Key": d["admin_key"]}


def scan(c, sid, h, name, device):
    qr = c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]
    return c.post("/api/attend", json={"qr": qr, "student_name": name, "device_id": device})


def test_full_lecture_flow(make_client):
    """Req: end-to-end flow - open lecture, scan, photo headcount, status GREEN, Excel download."""
    c = make_client(heads=2)
    sid, h = open_lecture(c)
    assert scan(c, sid, h, "נועה כהן", "d1").get_json()["ok"]
    assert scan(c, sid, h, "דניאל לוי", "d2").get_json()["ok"]

    r = c.post(f"/api/sessions/{sid}/headcount", headers=h,
               data={"photo": (io.BytesIO(b"img"), "class.jpg")}, content_type="multipart/form-data")
    assert r.get_json() == {"ok": True, "headcount": 2, "method": "fake"}

    st = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert st["scans"] == 2 and st["trust"]["level"] == "GREEN"

    rep = c.get(f"/api/sessions/{sid}/report.xlsx?key={h['X-Admin-Key']}")
    assert rep.status_code == 200
    wb = load_workbook(io.BytesIO(rep.data))
    assert wb["נוכחות"].max_row == 4  # header + 3 students


def test_fake_attendance_turns_red(make_client):
    """Req: more check-ins than people in the photo turns the trust status RED."""
    c = make_client(heads=1, names=())   # 1 person in the photo, free-text names
    sid, h = open_lecture(c)
    for i in range(5):
        scan(c, sid, h, f"student {i}", f"dev{i}")
    c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"photo": (io.BytesIO(b"x"), "a.jpg")},
           content_type="multipart/form-data")
    assert c.get(f"/api/sessions/{sid}/status", headers=h).get_json()["trust"]["level"] == "RED"


def test_lecturer_endpoints_need_admin_key(make_client):
    """Req: lecturer endpoints (QR, status, report, headcount) require the admin key."""
    c = make_client()
    sid, _ = open_lecture(c)
    bad = {"X-Admin-Key": "wrong"}
    assert c.get(f"/api/sessions/{sid}/qr", headers=bad).status_code == 403   # token can't be fetched from home
    assert c.get(f"/api/sessions/{sid}/status").status_code == 403
    assert c.get(f"/api/sessions/{sid}/report.xlsx").status_code == 403
    assert c.post(f"/api/sessions/{sid}/headcount", data={"count": "3"}).status_code == 403


def test_rejections(make_client):
    """Req: expired codes, non-system QRs, unknown names and a reused phone are rejected."""
    c = make_client()
    sid, h = open_lecture(c)
    r = c.post("/api/attend", json={"qr": f"ATT:{sid}:deadbeef0000", "student_name": "נועה כהן", "device_id": "d"})
    assert r.get_json()["code"] == "expired"
    assert c.post("/api/attend", json={"qr": "hello", "student_name": "x", "device_id": "d"}).get_json()["code"] == "bad_qr"
    assert scan(c, sid, h, "לא קיים", "d9").get_json()["code"] == "unknown_student"
    scan(c, sid, h, "נועה כהן", "d1")
    assert scan(c, sid, h, "דניאל לוי", "d1").status_code == 409   # same phone, second student


def test_closed_session_and_manual_headcount(make_client):
    """Req: manual headcount works, negatives are rejected, a closed lecture rejects scans."""
    c = make_client()
    sid, h = open_lecture(c)
    assert c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": "7"}).get_json()["method"] == "manual"
    assert c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": "-1"}).status_code == 400
    c.post(f"/api/sessions/{sid}/close", headers=h)
    assert scan(c, sid, h, "נועה כהן", "d1").get_json()["code"] == "closed"


def test_pages_served(make_client):
    """Req: the lecturer, projector and student pages are served."""
    c = make_client()
    for page in ("/lecturer", "/projector", "/scan", "/static/style.css"):
        assert c.get(page).status_code == 200
