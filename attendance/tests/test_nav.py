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


def test_home_link_first_on_every_page_and_projector_text():
    js = _read("auth.js")
    assert '["🏠 דף הבית", home]' in js and "links(u).unshift" not in js
    i = js.index("function links(u)")
    assert js.index('["🏠 דף הבית", home]', i) < js.index('"הקורסים שלי"', i)      # first item, every role
    assert 'u.role === "lecturer" ? "/lecturer#tab=course" : "/"' in js
    for p in PAGES_WITH_BAR:
        assert "/static/auth.js" in _read(p), p                                  # the bar (with the link) is on every page
    proj = _read("projector.html")
    assert "🏠 חזרה למסך המרצה" in proj and "⌂ מסך המרצה" not in proj


def test_scan_subtitle_for_logged_in_student():
    html = _read("scan.html")
    assert 'id="scanSub">בחר/י את שמך פעם אחת, ואז סרוק/י את הקוד שעל הלוח.' in html      # guest text stays
    assert '$("scanSub").textContent = `נרשמים כ-${u.full_name}. סרוק/י את הקוד שעל הלוח.`' in html
