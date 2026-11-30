"""Feature 2 - live comments (SRS FR-20..FR-22).

Core rules (CommentBoard) are tested without Flask, with a fake clock for the rate limit;
then every endpoint through the Flask test client; then the plugin JS files."""
import io
import re

import pytest
from openpyxl import load_workbook

import app as app_module
from app import create_app
from core.comments import CommentBoard, CommentError


class FakeClock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


# ---------------------------------------------------------------- core
@pytest.fixture
def board(tmp_path):
    clock = FakeClock()
    b = CommentBoard(str(tmp_path / "c.db"), clock=clock)
    b.clock_ref = clock
    return b


def test_add_strips_and_stores_raw_text(board):
    c = board.add("s1", "דנה", "d1", "  <b>מה?</b>  ", anonymous=True)
    assert c.text == "<b>מה?</b>" and c.anonymous and not c.answered
    assert [x.id for x in board.list("s1")] == [c.id]


@pytest.mark.parametrize("text", ["", "   ", "x" * 301])
def test_length_rules(board, text):
    with pytest.raises(CommentError) as e:
        board.add("s1", "דנה", "d1", text, False)
    assert e.value.code in ("empty", "too_long")


def test_300_chars_is_ok(board):
    assert len(board.add("s1", "דנה", "d1", "x" * 300, False).text) == 300


def test_rate_limit_per_device_with_fake_clock(board):
    board.add("s1", "דנה", "d1", "a", False)
    board.clock_ref.t += 9
    with pytest.raises(CommentError) as e:
        board.add("s1", "דנה", "d1", "b", False)
    assert e.value.code == "too_fast"
    board.add("s1", "יוסי", "d2", "other device is fine", False)
    board.clock_ref.t += 1
    board.add("s1", "דנה", "d1", "after 10 s", False)
    assert len(board.list("s1")) == 3


def test_failed_validation_does_not_start_rate_limit(board):
    with pytest.raises(CommentError):
        board.add("s1", "דנה", "d1", "", False)
    board.add("s1", "דנה", "d1", "ok", False)


def test_list_newest_first_and_per_session(board):
    a = board.add("s1", "דנה", "d1", "first", False)
    board.clock_ref.t += 20
    b = board.add("s1", "דנה", "d1", "second", False)
    board.add("s2", "יוסי", "d2", "other lecture", False)
    assert [c.id for c in board.list("s1")] == [b.id, a.id]


def test_answered_toggle_and_set(board):
    c = board.add("s1", "דנה", "d1", "q", False)
    assert board.set_answered("s1", c.id).answered is True
    assert board.set_answered("s1", c.id).answered is False
    assert board.set_answered("s1", c.id, True).answered is True
    assert board.set_answered("s2", c.id) is None          # other lecture
    assert board.set_answered("s1", 9999) is None


def test_projector_items_hide_anonymous_names_and_answered(board):
    assert board.projector_on("s1") is False
    board.set_projector("s1", True)
    assert board.projector_on("s1") is True
    ids = []
    for i in range(7):
        ids.append(board.add("s1", f"n{i}", f"d{i}", f"t{i}", anonymous=(i == 6)).id)
        board.clock_ref.t += 1
    board.set_answered("s1", ids[5], True)
    items = board.projector_items("s1")
    assert len(items) == 5
    assert items[0] == {"id": ids[6], "text": "t6", "name": "אנונימי"}
    assert "t5" not in [i["text"] for i in items]
    assert items[1]["name"] == "n4"


def test_report_rows_and_signal_text(board):
    assert board.signal_text("s1") == ""
    board.add("s1", "דנה", "d1", "שאלה גלויה", False)
    board.clock_ref.t += 11
    c = board.add("s1", "יוסי", "d2", "שאלה אנונימית", True)
    board.set_answered("s1", c.id, True)
    rows = board.report_rows("s1")
    assert [r[1:] for r in rows] == [["דנה", "לא", "שאלה גלויה", "לא"], ["יוסי", "כן", "שאלה אנונימית", "כן"]]
    sig = board.signal_text("s1")
    assert "2" in sig and "שאלה גלויה" in sig and "שאלה אנונימית" in sig
    assert "יוסי" not in sig      # anonymous name never leaves the lecturer's view


# ---------------------------------------------------------------- HTTP
@pytest.fixture
def app(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\nדנה כהן\nיוסי לוי\n", encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10)


def _lecture(c, checkin=("דנה כהן", "dev1")):
    d = c.post("/api/sessions", json={"course": "x"}).get_json()
    sid, key = d["session_id"], d["admin_key"]
    if checkin:
        qr = c.get(f"/api/sessions/{sid}/qr", headers={"X-Admin-Key": key}).get_json()["payload"]
        assert c.post("/api/attend", json={"qr": qr, "student_name": checkin[0],
                                           "device_id": checkin[1]}).get_json()["ok"]
    return sid, key


def _post(c, sid, text="שאלה", name="דנה כהן", dev="dev1", anon=False):
    return c.post(f"/api/comments/{sid}", json={"name": name, "device_id": dev, "text": text,
                                                "anonymous": anon})


def test_feature_is_registered_with_a_signal(app):
    ctx = app.extensions["att_ctx"]
    assert "comments" in ctx.features
    assert ctx.lecture_signals


def test_post_comment_ok(app):
    c = app.test_client()
    sid, _ = _lecture(c)
    r = _post(c, sid, "  מה ההבדל?  ")
    assert r.status_code == 200 and r.get_json()["ok"]
    assert r.get_json()["comment"]["text"] == "מה ההבדל?"


def test_post_unknown_lecture(app):
    r = _post(app.test_client(), "nosuch")
    assert r.status_code == 404 and r.get_json()["code"] == "no_session"


@pytest.mark.parametrize("name,dev", [("דנה כהן", "other-device"), ("יוסי לוי", "dev1"), ("", "")])
def test_post_requires_checkin_of_same_name_and_device(app, name, dev):
    c = app.test_client()
    sid, _ = _lecture(c)
    r = _post(c, sid, name=name, dev=dev)
    assert r.status_code == 403 and r.get_json()["code"] == "not_checked_in"


def test_post_checked_in_to_other_lecture_only(app):
    c = app.test_client()
    _lecture(c)                                   # dana checked in here
    sid2, _ = _lecture(c, checkin=None)           # ...but not here
    r = _post(c, sid2)
    assert r.status_code == 403 and r.get_json()["code"] == "not_checked_in"


@pytest.mark.parametrize("text", ["", "   ", "x" * 301])
def test_post_bad_length(app, text):
    c = app.test_client()
    sid, _ = _lecture(c)
    r = _post(c, sid, text)
    assert r.status_code == 400 and r.get_json()["code"] in ("empty", "too_long")


def test_post_rate_limit_http(app):
    c = app.test_client()
    sid, _ = _lecture(c)
    assert _post(c, sid, "1").status_code == 200
    r = _post(c, sid, "2")
    assert r.status_code == 429 and r.get_json()["code"] == "too_fast"
    assert re.search(r"[֐-׿]", r.get_json()["error"])     # Hebrew message


def test_post_rate_limit_resets_with_injected_clock(app):
    c = app.test_client()
    sid, _ = _lecture(c)
    clock = FakeClock()
    app.extensions["att_ctx"].comments.clock = clock
    assert _post(c, sid, "1").status_code == 200
    clock.t += 10
    assert _post(c, sid, "2").status_code == 200


def test_lecturer_list_needs_admin_key(app):
    c = app.test_client()
    sid, key = _lecture(c)
    _post(c, sid, "סודי", anon=True)
    assert c.get(f"/api/comments/{sid}").status_code == 403
    assert c.get(f"/api/comments/{sid}", headers={"X-Admin-Key": "wrong"}).status_code == 403
    r = c.get(f"/api/comments/{sid}", headers={"X-Admin-Key": key})
    items = r.get_json()["items"]
    assert items[0]["name"] == "דנה כהן" and items[0]["anonymous"] is True   # lecturer sees the name
    assert items[0]["text"] == "סודי" and items[0]["answered"] is False and items[0]["time"]


def test_answered_endpoint(app):
    c = app.test_client()
    sid, key = _lecture(c)
    cid = _post(c, sid).get_json()["comment"]["id"]
    url = f"/api/comments/{sid}/{cid}/answered"
    assert c.post(url).status_code == 403
    h = {"X-Admin-Key": key}
    assert c.post(url, headers=h).get_json()["comment"]["answered"] is True
    assert c.post(url, headers=h, json={"answered": False}).get_json()["comment"]["answered"] is False
    assert c.post(f"/api/comments/{sid}/99999/answered", headers=h).status_code == 404


def test_projector_toggle_and_anonymous_hidden(app):
    c = app.test_client()
    sid, key = _lecture(c)
    h = {"X-Admin-Key": key}
    _post(c, sid, "שאלה אנונימית", anon=True)
    url = f"/api/comments/{sid}/projector"
    assert c.get(url).status_code == 403
    assert c.post(url, json={"on": True}).status_code == 403
    assert c.get(url, headers=h).get_json() == {"on": False, "items": []}
    assert c.post(url, headers=h, json={"on": True}).get_json()["on"] is True
    d = c.get(url + f"?key={key}").get_json()
    assert d["on"] is True and d["items"][0]["name"] == "אנונימי"
    assert "דנה" not in str(d)


def test_report_has_comments_sheet(app):
    c = app.test_client()
    sid, key = _lecture(c)
    _post(c, sid, "=evil()", anon=True)
    wb = load_workbook(io.BytesIO(c.get(f"/api/sessions/{sid}/report.xlsx?key={key}").data))
    ws = wb["הערות"]
    assert [x.value for x in ws[1]] == ["שעה", "שם", "אנונימי", "טקסט", "נענה"]
    assert [x.value for x in ws[2]][1:] == ["דנה כהן", "כן", "'=evil()", "לא"]


def test_lecture_signal_via_ctx(app):
    c = app.test_client()
    sid, _ = _lecture(c)
    ctx = app.extensions["att_ctx"]
    assert all(fn(sid) == "" for fn in ctx.lecture_signals if fn.__module__.endswith("comments"))
    _post(c, sid, "מה זה פולימורפיזם?")
    assert any("פולימורפיזם" in fn(sid) for fn in ctx.lecture_signals)


# ---------------------------------------------------------------- plugin JS
PLUG = app_module.BASE / "static" / "plugins"


@pytest.mark.parametrize("page,needles", [
    ("scan", ["ATT_ON(\"checkin\"", "/api/comments/", "maxLength", "300"]),
    ("lecturer", ["ATT_ON(\"lecture\"", "/api/comments/", "/answered", "/projector", "setInterval"]),
    ("projector", ["ATT_ON(\"lecture\"", "/projector", "setInterval"]),
])
def test_plugin_files(page, needles):
    js = (PLUG / f"comments.{page}.js").read_text(encoding="utf-8")
    for n in needles:
        assert n in js, (page, n)
    assert "textContent" in js or "escapeHtml" in js
    # innerHTML only with constant markup or escapeHtml(...)
    for line in js.splitlines():
        if "innerHTML" in line and "+" in line:
            assert "escapeHtml" in line, line


def test_plugins_listed_for_pages(app):
    c = app.test_client()
    for page in ("scan", "lecturer", "projector"):
        assert f"/static/plugins/comments.{page}.js" in c.get(f"/api/plugins?page={page}").get_json()["scripts"]
