"""Threat T12 "live relay": a student in class streams the rotating QR (video call) to friends at
home. The token is valid, so the scans succeed - only the photo headcount reveals it:
N people in the photo, N+3 scans -> RED."""
from app import create_app
from core.trust import TrustEvaluator

ROSTER = [f"סטודנט {i:02d}" for i in range(1, 31)]      # synthetic demo names


def test_trust_is_red_when_three_friends_scan_from_home():
    r = TrustEvaluator().evaluate(scans=23, headcount=20)
    assert r.level == "RED"
    assert TrustEvaluator().evaluate(scans=20, headcount=20).level == "GREEN"


def test_live_relay_end_to_end(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\n" + "\n".join(ROSTER), encoding="utf-8")
    c = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10).test_client()
    d = c.post("/api/sessions", json={"course": "relay"}).get_json()
    sid, h = d["session_id"], {"X-Admin-Key": d["admin_key"]}
    for i in range(23):                     # 20 in class + 3 friends scanning the relayed QR at home
        qr = c.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]   # always a fresh, valid token
        assert c.post("/api/attend", json={"qr": qr, "student_name": ROSTER[i], "device_id": f"d{i}"}).get_json()["ok"]
    assert c.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": "20"}).get_json()["ok"]
    status = c.get(f"/api/sessions/{sid}/status", headers=h).get_json()
    assert status["scans"] == 23 and status["trust"]["level"] == "RED"
