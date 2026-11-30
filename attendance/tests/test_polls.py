"""Feature 3 - quick polls (SRS FR-23..FR-25): core rules (PollRepository) + HTTP API +
Excel sheet + lecture_signals + front-end plugin files."""
import io
import re

import pytest
from openpyxl import load_workbook

import app as app_module
from app import create_app
from core.polls import PollError, PollRepository


# ---------------- core ----------------
@pytest.fixture
def repo(tmp_path):
    return PollRepository(str(tmp_path / "p.db"))


def test_create_and_get_active(repo):
    p = repo.create("s1", " מה ההבדל? ", ["א", " ב "])
    assert p.question == "מה ההבדל?" and p.options == ["א", "ב"] and p.active
    assert repo.active("s1").id == p.id
    assert repo.active("s2") is None


@pytest.mark.parametrize("question,options", [
    ("", ["א", "ב"]),
    ("q" * 201, ["א", "ב"]),
    ("שאלה", ["א"]),
    ("שאלה", ["1", "2", "3", "4", "5", "6"]),
    ("שאלה", ["א", "  "]),
    ("שאלה", ["א", "א"]),
    ("שאלה", ["א", "ב" * 81]),
    ("שאלה", "not a list"),
    (None, ["א", "ב"]),
])
def test_create_validation(repo, question, options):
    with pytest.raises(PollError) as e:
        repo.create("s1", question, options)
    assert e.value.code == "invalid"


def test_five_options_allowed(repo):
    assert len(repo.create("s1", "q", ["1", "2", "3", "4", "5"]).options) == 5


def test_only_one_active_poll_per_lecture(repo):
    p = repo.create("s1", "q", ["a", "b"])
    with pytest.raises(PollError) as e:
        repo.create("s1", "q2", ["a", "b"])
    assert e.value.code == "poll_active"
    repo.create("s2", "other lecture", ["a", "b"])  # other lecture is fine
    repo.close("s1", p.id)
    assert repo.active("s1") is None
    repo.create("s1", "q2", ["a", "b"])


def test_close_unknown_poll(repo):
    with pytest.raises(PollError) as e:
        repo.close("s1", 999)
    assert e.value.code == "not_found"


def test_vote_rules(repo):
    p = repo.create("s1", "q", ["a", "b", "c"])
    repo.vote("s1", p.id, "דנה", "d1", 0)
    for name, dev in (("דנה", "d1"), ("אחר", "d1"), ("דנה", "d2")):
        with pytest.raises(PollError) as e:
            repo.vote("s1", p.id, name, dev, 1)
        assert e.value.code == "already_voted"
    for bad in (-1, 3, "x", None, True, 1.5):
        with pytest.raises(PollError) as e:
            repo.vote("s1", p.id, "יוסי", "d3", bad)
        assert e.value.code == "bad_option"
    repo.vote("s1", p.id, "יוסי", "d3", 2)
    repo.close("s1", p.id)
    with pytest.raises(PollError) as e:
        repo.vote("s1", p.id, "רון", "d4", 0)
    assert e.value.code == "closed"
    with pytest.raises(PollError) as e:
        repo.vote("s2", p.id, "רון", "d4", 0)  # poll of another lecture
    assert e.value.code == "not_found"


def test_results_counts_and_percent(repo):
    p = repo.create("s1", "q", ["a", "b", "c"])
    repo.vote("s1", p.id, "1", "d1", 0)
    repo.vote("s1", p.id, "2", "d2", 0)
    repo.vote("s1", p.id, "3", "d3", 1)
    [r] = repo.results("s1")
    assert r["total"] == 3 and r["active"] and r["question"] == "q"
    assert [o["votes"] for o in r["options"]] == [2, 1, 0]
    assert [o["percent"] for o in r["options"]] == [67, 33, 0]
    assert [o["text"] for o in r["options"]] == ["a", "b", "c"]


def test_results_empty_poll_has_zero_percent(repo):
    repo.create("s1", "q", ["a", "b"])
    assert [o["percent"] for o in repo.results("s1")[0]["options"]] == [0, 0]


def test_signal_text(repo):
    assert repo.signal_text("s1") == ""
    p = repo.create("s1", "מה היה קשה?", ["רקורסיה", "מחסנית"])
    repo.vote("s1", p.id, "1", "d1", 0)
    t = repo.signal_text("s1")
    assert "מה היה קשה?" in t and "רקורסיה" in t and "1" in t and "100%" in t


# ---------------- HTTP ----------------
@pytest.fixture
def app(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\nדנה כהן\nיוסי לוי\n", encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10)


def _checkin(c, sid, key, name, dev):
    qr = c.get(f"/api/sessions/{sid}/qr", headers={"X-Admin-Key": key}).get_json()["payload"]
    assert c.post("/api/attend", json={"qr": qr, "student_name": name, "device_id": dev}).get_json()["ok"]


@pytest.fixture
def lec(app):
    c = app.test_client()
    d = c.post("/api/sessions", json={"course": "x"}).get_json()
    sid, key = d["session_id"], d["admin_key"]
    _checkin(c, sid, key, "דנה כהן", "dev1")
    _checkin(c, sid, key, "יוסי לוי", "dev2")
    return c, sid, {"X-Admin-Key": key}


def _open(c, sid, h, q="שאלה?", opts=("כן", "לא")):
    return c.post(f"/api/polls/{sid}", json={"question": q, "options": list(opts)}, headers=h)


def test_api_create_poll_and_active(lec):
    c, sid, h = lec
    assert c.get(f"/api/polls/{sid}/active").get_json() == {"poll": None}
    r = _open(c, sid, h)
    assert r.status_code == 200 and r.get_json()["ok"]
    pid = r.get_json()["poll"]["id"]
    a = c.get(f"/api/polls/{sid}/active").get_json()["poll"]
    assert a == {"id": pid, "question": "שאלה?", "options": ["כן", "לא"]}


@pytest.mark.parametrize("q,opts", [("", ["a", "b"]), ("q", ["a"]), ("q", list("abcdef")),
                                    ("q", ["a", ""]), ("q", ["a", "a"]), ("q" * 201, ["a", "b"]),
                                    ("q", ["a", "b" * 81])])
def test_api_create_validation(lec, q, opts):
    c, sid, h = lec
    r = _open(c, sid, h, q, opts)
    assert r.status_code == 400 and r.get_json()["code"] == "invalid" and r.get_json()["ok"] is False


def test_api_second_active_poll_409(lec):
    c, sid, h = lec
    _open(c, sid, h)
    r = _open(c, sid, h)
    assert r.status_code == 409 and r.get_json()["code"] == "poll_active"


def test_api_admin_key_required(lec):
    c, sid, h = lec
    bad = {"X-Admin-Key": "wrong"}
    assert _open(c, sid, bad).status_code == 403
    assert _open(c, sid, {}).status_code == 403
    pid = _open(c, sid, h).get_json()["poll"]["id"]
    assert c.post(f"/api/polls/{sid}/{pid}/close", headers=bad).status_code == 403
    assert c.get(f"/api/polls/{sid}/results").status_code == 403
    assert c.get(f"/api/polls/nosuch/results", headers=h).status_code == 403
    assert c.get(f"/api/polls/{sid}/results?key={h['X-Admin-Key']}").status_code == 200


def test_api_vote_flow_and_results(lec):
    c, sid, h = lec
    pid = _open(c, sid, h, opts=("א", "ב", "ג")).get_json()["poll"]["id"]
    url = f"/api/polls/{sid}/{pid}/vote"
    r = c.post(url, json={"name": "דנה כהן", "device_id": "dev1", "option": 0})
    assert r.status_code == 200 and r.get_json()["ok"]
    # twice same device / same name from another device
    r = c.post(url, json={"name": "דנה כהן", "device_id": "dev1", "option": 1})
    assert r.status_code == 409 and r.get_json()["code"] == "already_voted"
    # not checked in: unknown device, name with someone else's device
    for body in ({"name": "דנה כהן", "device_id": "other", "option": 1},
                 {"name": "יוסי לוי", "device_id": "dev1", "option": 1},
                 {"name": "", "device_id": "", "option": 1}):
        r = c.post(url, json=body)
        assert r.status_code == 403 and r.get_json()["code"] == "not_checked_in"
    # bad index
    for bad in (5, -1, "x", None):
        r = c.post(url, json={"name": "יוסי לוי", "device_id": "dev2", "option": bad})
        assert r.status_code == 400 and r.get_json()["code"] == "bad_option"
    assert c.post(url, json={"name": "יוסי לוי", "device_id": "dev2", "option": 0}).status_code == 200
    res = c.get(f"/api/polls/{sid}/results", headers=h).get_json()["polls"]
    assert len(res) == 1 and res[0]["total"] == 2 and res[0]["active"]
    assert [o["votes"] for o in res[0]["options"]] == [2, 0, 0]
    assert [o["percent"] for o in res[0]["options"]] == [100, 0, 0]


def test_api_same_name_other_device_already_voted(app):
    """A student checked in from dev1 votes; even if the name could appear with another
    device, the per-name rule still blocks the second vote (enforced in core too)."""
    ctx = app.extensions["att_ctx"]
    repo = ctx.polls
    p = repo.create("sX", "q", ["a", "b"])
    repo.vote("sX", p.id, "דנה כהן", "dev1", 0)
    with pytest.raises(PollError):
        repo.vote("sX", p.id, "דנה כהן", "dev9", 0)


def test_api_close_then_vote_409(lec):
    c, sid, h = lec
    pid = _open(c, sid, h).get_json()["poll"]["id"]
    assert c.post(f"/api/polls/{sid}/{pid}/close", headers=h).get_json()["ok"]
    assert c.get(f"/api/polls/{sid}/active").get_json() == {"poll": None}
    r = c.post(f"/api/polls/{sid}/{pid}/vote", json={"name": "דנה כהן", "device_id": "dev1", "option": 0})
    assert r.status_code == 409 and r.get_json()["code"] == "closed"
    assert c.post(f"/api/polls/{sid}/999/close", headers=h).status_code == 404
    assert c.get(f"/api/polls/{sid}/results", headers=h).get_json()["polls"][0]["active"] is False
    assert _open(c, sid, h).status_code == 200   # a new poll may be opened now


def test_api_vote_unknown_poll_404(lec):
    c, sid, _ = lec
    r = c.post(f"/api/polls/{sid}/12345/vote", json={"name": "דנה כהן", "device_id": "dev1", "option": 0})
    assert r.status_code == 404


def test_report_has_polls_sheet(lec):
    c, sid, h = lec
    pid = _open(c, sid, h, q="=evil()", opts=("כן", "לא")).get_json()["poll"]["id"]
    c.post(f"/api/polls/{sid}/{pid}/vote", json={"name": "דנה כהן", "device_id": "dev1", "option": 1})
    r = c.get(f"/api/sessions/{sid}/report.xlsx", headers=h)
    wb = load_workbook(io.BytesIO(r.data))
    assert "סקרים" in wb.sheetnames
    rows = [[x.value for x in row] for row in wb["סקרים"].iter_rows()]
    assert rows[0][:4] == ["שאלה", "אפשרות", "קולות", "אחוז"]
    assert ["'=evil()", "לא", 1, 100] == rows[2][:4]
    assert rows[1][4] == "פתוח"


def test_report_without_polls_has_no_polls_sheet(lec):
    c, sid, h = lec
    wb = load_workbook(io.BytesIO(c.get(f"/api/sessions/{sid}/report.xlsx", headers=h).data))
    assert "סקרים" not in wb.sheetnames


def test_lecture_signals(lec, app):
    c, sid, h = lec
    ctx = app.extensions["att_ctx"]
    assert "polls" in ctx.features
    fns = ctx.lecture_signals
    assert any(f(sid) == "" for f in fns)
    _open(c, sid, h, q="מה הכי קשה?")
    texts = [f(sid) for f in fns]
    assert any("מה הכי קשה?" in t for t in texts)


# ---------------- front end ----------------
PLUG = app_module.BASE / "static" / "plugins"


@pytest.mark.parametrize("page", ["lecturer", "scan", "projector"])
def test_plugin_files_exist_and_safe(page):
    js = (PLUG / f"polls.{page}.js").read_text(encoding="utf-8")
    assert "/api/polls/" in js and "textContent" in js
    assert "setInterval" in js
    # innerHTML only for static markup, never with variables (+ or ${ in the same statement)
    for m in re.finditer(r"innerHTML\s*=\s*([^;]*);", js):
        assert "+" not in m.group(1) and "${" not in m.group(1), m.group(0)


def test_plugin_pages_reference_their_endpoints():
    lec = (PLUG / "polls.lecturer.js").read_text(encoding="utf-8")
    assert "סקר מהיר" in lec and "/results" in lec and "/close" in lec and "X-Admin-Key" in lec
    scan = (PLUG / "polls.scan.js").read_text(encoding="utf-8")
    assert "/active" in scan and "/vote" in scan and "localStorage" in scan and "ההצבעה נקלטה" in scan
    proj = (PLUG / "polls.projector.js").read_text(encoding="utf-8")
    assert "/results" in proj


def test_plugins_listed_for_pages(app):
    c = app.test_client()
    for page in ("lecturer", "scan", "projector"):
        assert f"/static/plugins/polls.{page}.js" in c.get(f"/api/plugins?page={page}").get_json()["scripts"]
