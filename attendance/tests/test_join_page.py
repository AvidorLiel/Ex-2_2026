"""The course join QR / link opens a dedicated join page (/join?code=...), never the attendance scan
page: not logged in -> login / sign-up and back (internal next); logged in -> joins (+ name pick);
already in the course -> "כבר רשום/ה לקורס". The lecturer page labels the two QR codes clearly."""
from app import BASE, create_app


def _app(tmp_path, monkeypatch):
    monkeypatch.setenv("LECTURER_CODE", "TEST-CODE-1")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t")


def _read(p):
    return (BASE / "static" / p).read_text(encoding="utf-8")


def test_join_link_goes_to_the_join_page_not_scan(tmp_path, monkeypatch):
    c = _app(tmp_path, monkeypatch).test_client()
    loc = c.get("/join/AB12CD").headers["Location"]
    assert loc.endswith("/join?code=AB12CD") and "/scan" not in loc
    page = c.get("/join?code=AB12CD")
    assert page.status_code == 200 and 'id="joinPage"' in page.get_data(as_text=True)
    lec = _read("lecturer.html")
    assert "new QRCode($(\"joinQr\")" not in lec and 'id="joinQr"' not in lec       # no course-join QR any more
    assert "📋 העתק קוד" in lec and 'id="joinCode" class="join-code"' in lec


def test_not_logged_in_goes_to_login_and_back(tmp_path, monkeypatch):
    html = _read("join.html")
    assert "/login?next=" in html and "/register?next=" in html and "encodeURIComponent(location.pathname + location.search)" in html


def test_logged_in_joins_and_already_member_is_told(tmp_path, monkeypatch):
    app = _app(tmp_path, monkeypatch)
    lec = app.test_client()
    lec.post("/api/auth/register", json={"full_name": "מרצה דמו", "email": "l@demo.local", "password": "kafe4shachor",
                                         "role": "lecturer", "lecturer_code": "TEST-CODE-1"})
    code = lec.post("/api/courses", json={"name": "קורס דמו"}).get_json()["join_code"]
    s = app.test_client()
    s.post("/api/auth/register", json={"full_name": "סטודנט דמו", "email": "s@demo.local", "password": "kafe4shachor",
                                       "role": "student"})
    r = s.post("/api/enroll", json={"code": code}).get_json()
    assert r["ok"] and r["already"] is False and r["course"]["name"] == "קורס דמו"
    r = s.post("/api/enroll", json={"code": code}).get_json()
    assert r["ok"] and r["already"] is True
    html = _read("join.html")
    for t in ("כבר רשום/ה לקורס", "השם שלי לא ברשימה", "/claim", "/api/enroll"):
        assert t in html, t


def test_two_qr_codes_are_labelled():
    lec = _read("lecturer.html")
    assert "קוד הצטרפות לקורס (פעם אחת)" in lec and "QR נוכחות (בכל שיעור)" in lec and "QR להצטרפות" not in lec
    assert "QR נוכחות (בכל שיעור)" in _read("projector.html")



def test_scanning_a_non_attendance_code_explains_how_to_join(tmp_path, monkeypatch):
    c = _app(tmp_path, monkeypatch).test_client()
    r = c.post("/api/attend", json={"qr": "https://example.org/join?code=AB12CD", "device_id": "d"}).get_json()
    assert r["code"] == "bad_qr"
    assert r["error"] == "זה לא קוד נוכחות. כדי להצטרף לקורס, הזינו את קוד הקורס בדף הבית."
