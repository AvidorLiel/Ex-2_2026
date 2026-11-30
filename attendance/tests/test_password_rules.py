"""feature/accounts - password rules (threat T16 "weak passwords"): 8..128 chars, a letter and a
digit, not a very common password, not containing the email's local part, "אימות סיסמה" must match.
Same rules on the server and live in the /register form."""
import pytest

from app import BASE, create_app
from core.accounts import COMMON_PASSWORDS, password_error


@pytest.mark.parametrize("pw,email,msg", [
    ("a1b2c3", "x@y.il", "הסיסמה קצרה מדי – לפחות 8 תווים"),
    ("a1" * 65, "x@y.il", "הסיסמה ארוכה מדי – עד 128 תווים"),
    ("12345678901", "x@y.il", "הסיסמה צריכה לכלול לפחות אות אחת"),
    ("abcdefghij", "x@y.il", "הסיסמה צריכה לכלול לפחות ספרה אחת"),
    ("abcd1234", "x@y.il", "הסיסמה הזו נפוצה מדי. בחרו סיסמה אחרת."),
    ("Password1", "x@y.il", "הסיסמה הזו נפוצה מדי. בחרו סיסמה אחרת."),
    ("noa.levi2026", "Noa.Levi@uni.ac.il", "הסיסמה לא יכולה להכיל את כתובת המייל"),
])
def test_password_rules(pw, email, msg):
    assert password_error(pw, email) == msg


def test_good_passwords_and_demo_accounts_pass():
    for pw in ("demo1234", "secret-123", "קפה4שחור", "a" * 120 + "1"):
        assert password_error(pw, "student01@demo.local") is None, pw
    assert password_error("demo1234", "lecturer@demo.local") is None
    for p in ("12345678", "password", "qwerty123", "11111111", "abcd1234", "password1", "123456789", "iloveyou"):
        assert p in COMMON_PASSWORDS


@pytest.fixture
def client(tmp_path):
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t").test_client()


def _reg(c, pw, confirm=None, email="noa@x.il"):
    body = {"full_name": "נועה כהן", "email": email, "password": pw, "role": "student"}
    if confirm is not None:
        body["password_confirm"] = confirm
    return c.post("/api/auth/register", json=body).get_json()


def test_server_checks_rules_and_confirmation(client):
    r = _reg(client, "qwerty123")
    assert r["field"] == "password" and r["error"] == "הסיסמה הזו נפוצה מדי. בחרו סיסמה אחרת."
    r = _reg(client, "noa12345x")
    assert r["error"] == "הסיסמה לא יכולה להכיל את כתובת המייל"
    r = _reg(client, "kafe4shachor", "kafe4shachoR")
    assert r["field"] == "password_confirm" and r["error"] == "הסיסמאות לא תואמות"
    assert _reg(client, "kafe4shachor", "kafe4shachor")["ok"]


def test_register_form_live_checklist_confirm_and_eye_buttons():
    reg = (BASE / "static" / "register.html").read_text(encoding="utf-8")
    for s in ('id="password_confirm"', "אימות סיסמה", "לפחות 8 תווים", "אות", "ספרה", "הסיסמאות תואמות",
              "הסיסמאות לא תואמות", "הסיסמה הזו נפוצה מדי. בחרו סיסמה אחרת.", "הסיסמה לא יכולה להכיל את כתובת המייל",
              "הסיסמה ארוכה מדי – עד 128 תווים", '"input"', "ATT_PASSWORD_TOGGLE", "qwerty123", "iloveyou"):
        assert s in reg, s
    assert "ATT_PASSWORD_TOGGLE" in (BASE / "static" / "login.html").read_text(encoding="utf-8")
    js = (BASE / "static" / "plugins.js").read_text(encoding="utf-8")
    assert "ATT_PASSWORD_TOGGLE" in js and "👁️" in js and "aria-pressed" in js
