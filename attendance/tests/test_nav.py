"""One navigation bar on every page (auth.js): clickable app name -> home by role, role links,
user name + "התנתקות" (also for students), ☰ menu on a phone, current page marked; the projector
keeps a way back. After logout the student pages send to /login."""
from app import BASE, create_app

PAGES_WITH_BAR = ["lecturer.html", "student.html", "scan.html", "homework.html", "sheet.html",
                  "login.html", "register.html"]


def _read(p):
    return (BASE / "static" / p).read_text(encoding="utf-8")


def test_every_page_has_the_bar():
    for p in PAGES_WITH_BAR:
        html = _read(p)
        assert 'class="app-header"' in html and "/static/auth.js" in html, p
    proj = _read("projector.html")
    assert 'id="projHome"' in proj and 'href="/lecturer"' in proj          # a way back from the projector


def test_bar_links_by_role_logout_menu_and_current_page():
    js = _read("auth.js")
    for s in ("הקורסים שלי", "ההרצאה הנוכחית", "גיליון נוכחות", "מטלות", "דוחות", "סריקת נוכחות",
              "התנתקות", "☰", "aria-expanded", "aria-current", 'brand.href = "/"', "/api/auth/logout"):
        assert s in js, s
    assert 'u.role === "lecturer"' in js and "student" in js
    css = _read("theme.css")
    assert ".app-nav" in css and ".nav-toggle" in css and "@media (max-width: 700px)" in css
    assert "hashchange" in _read("lecturer.html")                          # nav links switch the tabs


def test_student_logout_then_pages_send_to_login(tmp_path):
    c = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t").test_client()
    c.post("/api/auth/register", json={"full_name": "סטודנט דמו", "email": "s@demo.local",
                                       "password": "kafe4shachor", "role": "student"})
    assert c.get("/").status_code == 200
    assert c.post("/api/auth/logout").get_json()["ok"]
    assert c.get("/").headers["Location"].endswith("/login")
    assert c.get("/api/me/dashboard").status_code == 403
