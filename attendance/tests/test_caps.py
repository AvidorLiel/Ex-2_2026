"""Capital letters: email is lower-cased on the server (register + login); email / password fields
switch off auto-capitalize / auto-correct / spell-check; "Caps Lock פועל" warning on password fields."""
import re

from app import BASE, create_app


def test_register_mixed_case_login_lower_case(tmp_path):
    c = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t").test_client()
    r = c.post("/api/auth/register", json={"full_name": "משתמש דמו", "email": "  Test@Demo.local ",
                                           "password": "kafe4shachor", "role": "student"}).get_json()
    assert r["ok"] and r["user"]["email"] == "test@demo.local"
    c.post("/api/auth/logout")
    assert c.post("/api/auth/login", json={"email": "test@demo.local", "password": "kafe4shachor"}).get_json()["ok"]
    c.post("/api/auth/logout")
    assert c.post("/api/auth/login", json={"email": "TEST@DEMO.LOCAL", "password": "kafe4shachor"}).get_json()["ok"]


def test_fields_do_not_autocapitalize_and_caps_lock_warning():
    for page in ("login.html", "register.html"):
        html = (BASE / "static" / page).read_text(encoding="utf-8")
        for fid in ("email", "password"):
            tag = re.search(rf'<input id="{fid}"[^>]*>', html).group(0)
            for attr in ('autocapitalize="off"', 'autocorrect="off"', 'spellcheck="false"'):
                assert attr in tag, (page, fid, attr)
    js = (BASE / "static" / "plugins.js").read_text(encoding="utf-8")
    assert "Caps Lock פועל" in js and "getModifierState" in js
