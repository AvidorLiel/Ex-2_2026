"""Account lockout (manual test found it did not lock): 5 wrong passwords for the same email ->
locked for 60 s, also for the right password; counted per email (lower-case) - not per IP, which
behind cloudflared is the same / unreliable; stored in SQLite (survives a server restart); slow
attempts still count; a successful login resets the count. Fake clock."""
from app import create_app
from core.accounts import LoginThrottle

PW = "kafe4shachor"


def test_counts_per_email_slowly_and_persists(tmp_path):
    t = [1000.0]
    db = str(tmp_path / "t.db")
    th = LoginThrottle(db, clock=lambda: t[0])
    for _ in range(4):
        th.fail("Student02@Demo.local")
        t[0] += 30                                   # slow attempts (2 minutes for 4) still count
    assert th.blocked_for("student02@demo.local") == 0
    th = LoginThrottle(db, clock=lambda: t[0])       # "server restart": count kept in SQLite
    th.fail("student02@demo.local")
    assert th.blocked_for("STUDENT02@demo.local") == 60
    t[0] += 45
    assert th.blocked_for("student02@demo.local") == 15
    t[0] += 16
    assert th.blocked_for("student02@demo.local") == 0
    th.fail("student02@demo.local")                  # after the block: counting starts again
    assert th.blocked_for("student02@demo.local") == 0


def test_success_resets(tmp_path):
    th = LoginThrottle(str(tmp_path / "t.db"), clock=lambda: 5.0)
    for _ in range(4):
        th.fail("a@b.il")
    th.reset("a@b.il")
    th.fail("a@b.il")
    assert th.blocked_for("a@b.il") == 0


def test_api_locks_right_password_too_and_other_ips_do_not_help(tmp_path, monkeypatch):
    app = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t")
    c = app.test_client()
    c.post("/api/auth/register", json={"full_name": "סטודנט דמו", "email": "s2@demo.local", "password": PW,
                                       "role": "student"})
    c.post("/api/auth/logout")
    for i in range(5):                               # each attempt from another "IP" (tunnel header)
        r = c.post("/api/auth/login", json={"email": "S2@demo.local", "password": "wrong-pass1"},
                   headers={"CF-Connecting-IP": f"10.0.0.{i}"})
    r = c.post("/api/auth/login", json={"email": "s2@demo.local", "password": PW})
    assert r.status_code == 429
    msg = r.get_json()["error"]
    assert "החשבון ננעל" in msg and "שניות" in msg and r.get_json()["field"] == "password"
    app2 = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t")
    assert app2.test_client().post("/api/auth/login", json={"email": "s2@demo.local", "password": PW}).status_code == 429
