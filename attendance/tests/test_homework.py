"""Feature 5 - homework review (SRS FR-29..FR-31), branch feature/homework-review.

The lecturer (course key) creates assignments; students submit a public GitHub repo from
/homework/<aid> (roster name, before the deadline, one submission per name); the lecturer
runs the review: one Gemini call per submission + ONE listwise ranking call with anonymized
labels (S1..Sn). A student sees only their own review + an anonymized class comparison.
GitHub and Gemini are faked: no network, no key.
"""
import json
import re

import pytest
from openpyxl import load_workbook

from app import create_app
from core.homework import (Assignment, HomeworkError, HomeworkRepository, HomeworkReviewer,
                           Submission)
from tools import homework_review_poc as poc

ROSTER = ["דנה כהן", "יוסי לוי", "מאיה ישראלי", "רון אבן"]
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# A valid deadline: 30 days from now (Israel time). Deadlines must be in the future and <= 1 year.
FUTURE = (datetime.now(ZoneInfo("Asia/Jerusalem")) + timedelta(days=30)).strftime("%Y-%m-%d")
PAST = "2020-01-01"


# ---------------- fakes ----------------
class FakeResp:
    def __init__(self, status=200, data=None, text=""):
        self.status_code, self._data, self.text = status, data, text

    def json(self):
        return self._data


def fake_github(repos):
    """repos: {(owner, repo): files}; anything else -> 404 (missing / private)."""
    def get(url, headers=None, timeout=None):
        for (o, r), files in repos.items():
            if url == f"https://api.github.com/repos/{o}/{r}":
                return FakeResp(data={"private": False, "default_branch": "main"})
            if url == f"https://api.github.com/repos/{o}/{r}/git/trees/main?recursive=1":
                return FakeResp(data={"tree": [{"path": p, "type": "blob", "size": len(t)}
                                               for p, t in files.items()]})
            prefix = f"https://raw.githubusercontent.com/{o}/{r}/main/"
            if url.startswith(prefix):
                return FakeResp(text=files[url[len(prefix):]])
        return FakeResp(status=404, data={"message": "Not Found"})
    return get


class FakeGemini:
    """Records every prompt. Review prompts -> a review; the ranking prompt -> reversed order."""

    def __init__(self):
        self.prompts = []

    def __call__(self, url, params=None, json=None, timeout=None):
        prompt = json["contents"][0]["parts"][0]["text"]
        self.prompts.append(prompt)
        if "RANKING" in prompt:
            labels = sorted(set(re.findall(r"\bS\d+\b", prompt)), key=lambda s: int(s[1:]))
            out = {"ranking": [{"label": l, "reason": f"סיבה עבור {l}"} for l in reversed(labels)],
                   "common_strengths": ["README ברור"], "recurring_mistakes": ["אין בדיקות"]}
        else:
            label = re.search(r"submission (S\d+)", prompt).group(1)
            out = {"strengths": [f"חוזקה {label}"], "issues": [f"בעיה {label}"],
                   "suggestions": [f"הצעה {label}"], "summary": f"סיכום {label}"}
        import json as _json
        return FakeResp(data={"candidates": [{"content": {"parts": [{"text": _json.dumps(out)}]}}]})

    def review_prompts(self):
        return [p for p in self.prompts if "RANKING" not in p]

    def ranking_prompts(self):
        return [p for p in self.prompts if "RANKING" in p]


REPOS = {
    ("ownerdana", "ex1"): {"README.md": "# Dana's shapes", "shape.py": "class Shape: pass"},
    ("owneryossi", "hw"): {"README.md": "# Yossi", "main.py": "print('yossi code')"},
    ("ownermaya", "proj"): {"README.md": "# Maya", "a.py": "x = 1"},
}
URL = {"דנה כהן": "https://github.com/ownerdana/ex1", "יוסי לוי": "https://github.com/owneryossi/hw",
       "מאיה ישראלי": "https://github.com/ownermaya/proj", "רון אבן": "https://github.com/ownerron/private"}


# ---------------- fixtures ----------------
@pytest.fixture
def app(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\n" + "\n".join(ROSTER) + "\n", encoding="utf-8")
    a = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10)
    gem = FakeGemini()
    a.extensions["att_ctx"].homework.reviewer = HomeworkReviewer(
        get=fake_github(REPOS), post=gem, settings=("FAKEKEY", "m", "low"))
    a.gem = gem
    return a


@pytest.fixture
def client(app):
    c = app.test_client()
    c.gem = app.gem
    return c


def _course(c, name="מבוא"):
    d = c.post("/api/courses", json={"name": name}).get_json()
    return d["course_id"], {"X-Course-Key": d["course_key"]}


def _assignment(c, cid, h, deadline=FUTURE, title="תרגיל 1", criteria="OOP, בדיקות, README"):
    return c.post(f"/api/courses/{cid}/assignments", headers=h,
                  json={"title": title, "criteria": criteria, "deadline": deadline})


def _submit(c, aid, name, device="dev-" , url=None, text=""):
    return c.post(f"/api/homework/{aid}/submit",
                  json={"name": name, "device_id": device + name, "repo_url": url or URL[name], "text": text})


@pytest.fixture
def setup(client):
    cid, h = _course(client)
    _import_roster(client, cid, h["X-Course-Key"], ROSTER)          # the course's own roster
    aid = _assignment(client, cid, h).get_json()["assignment_id"]
    return client, cid, h, aid


# ---------------- core: repository ----------------
def test_repository_assignment_and_submission_roundtrip(tmp_path):
    repo = HomeworkRepository(str(tmp_path / "h.db"))
    a = repo.create_assignment("c1", " תרגיל ", "קריטריונים", FUTURE)
    assert isinstance(a, Assignment) and a.title == "תרגיל" and a.course_id == "c1"
    assert repo.get_assignment(a.id).criteria == "קריטריונים"
    assert [x.id for x in repo.assignments("c1")] == [a.id] and repo.assignments("c2") == []
    s = repo.submit(a.id, "דנה", "d1", "https://github.com/o/r/tree/main", "")
    assert isinstance(s, Submission) and s.repo_url == "https://github.com/o/r" and s.status == "pending"
    assert [x.name for x in repo.submissions(a.id)] == ["דנה"]


@pytest.mark.parametrize("title, criteria, deadline", [
    ("", "c", FUTURE), ("x" * 121, "c", FUTURE), ("t", "x" * 2001, FUTURE),
    ("t", "c", ""), ("t", "c", "tomorrow"), ("t", "c", "2026-13-40")])
def test_assignment_validation(tmp_path, title, criteria, deadline):
    with pytest.raises(HomeworkError):
        HomeworkRepository(str(tmp_path / "h.db")).create_assignment("c", title, criteria, deadline)


def test_date_only_deadline_means_end_of_that_day(tmp_path):
    a = HomeworkRepository(str(tmp_path / "h.db")).create_assignment("c", "t", "c", FUTURE)
    assert a.deadline == f"{FUTURE}T23:59:59"


# ---------------- lecturer API ----------------
def test_create_and_list_assignments_needs_course_key(client):
    cid, h = _course(client)
    r = _assignment(client, cid, h)
    assert r.status_code == 200 and r.get_json()["ok"]
    aid = r.get_json()["assignment_id"]
    lst = client.get(f"/api/courses/{cid}/assignments", headers=h).get_json()["assignments"]
    assert lst[0]["id"] == aid and lst[0]["title"] == "תרגיל 1" and lst[0]["submissions"] == 0
    assert lst[0]["deadline"] == f"{FUTURE}T23:59:59"
    assert client.get(f"/api/courses/{cid}/assignments").status_code == 403
    assert client.get(f"/api/courses/{cid}/assignments", headers={"X-Course-Key": "bad"}).status_code == 403
    assert _assignment(client, cid, {"X-Course-Key": "bad"}).status_code == 403
    assert client.get(f"/api/courses/{cid}/assignments?key={h['X-Course-Key']}").status_code == 200


def test_assignments_are_isolated_between_courses(client):
    cid1, h1 = _course(client, "א")
    cid2, h2 = _course(client, "ב")
    aid = _assignment(client, cid1, h1).get_json()["assignment_id"]
    assert client.get(f"/api/courses/{cid2}/assignments", headers=h2).get_json()["assignments"] == []
    assert client.get(f"/api/courses/{cid2}/assignments/{aid}", headers=h2).status_code == 403
    assert client.post(f"/api/courses/{cid2}/assignments/{aid}/review", headers=h2).status_code == 403
    assert client.get(f"/api/courses/{cid1}/assignments/{aid}", headers=h2).status_code == 403
    assert client.get(f"/api/courses/{cid1}/assignments/{aid}", headers=h1).status_code == 200


def test_create_assignment_validation_returns_400(client):
    cid, h = _course(client)
    assert _assignment(client, cid, h, title="").status_code == 400
    assert _assignment(client, cid, h, deadline="soon").status_code == 400
    assert _assignment(client, cid, h, criteria="x" * 2001).status_code == 400


# ---------------- student API ----------------
def test_info_is_public_and_minimal(setup):
    c, cid, h, aid = setup
    d = c.get(f"/api/homework/{aid}/info").get_json()
    assert d["title"] == "תרגיל 1" and d["criteria"] and d["deadline"]
    assert "course_id" not in d and "course_key" not in json.dumps(d)
    assert c.get("/api/homework/nope/info").status_code == 404


def test_submit_rules(setup):
    c, cid, h, aid = setup
    assert _submit(c, aid, "דנה כהן").get_json()["ok"]
    # not in roster
    r = c.post(f"/api/homework/{aid}/submit", json={"name": "זר", "device_id": "x",
                                                     "repo_url": URL["דנה כהן"], "text": ""})
    assert r.status_code == 400 and r.get_json()["code"] == "unknown_student"
    # bad repo URL
    r = _submit(c, aid, "יוסי לוי", url="https://gitlab.com/a/b")
    assert r.status_code == 400 and r.get_json()["code"] == "bad_repo"
    # text too long
    r = _submit(c, aid, "יוסי לוי", text="x" * 1001)
    assert r.status_code == 400
    # missing device
    r = c.post(f"/api/homework/{aid}/submit", json={"name": "יוסי לוי", "repo_url": URL["יוסי לוי"]})
    assert r.status_code == 400
    # same name, other device -> 409
    r = c.post(f"/api/homework/{aid}/submit", json={"name": "דנה כהן", "device_id": "other",
                                                     "repo_url": URL["דנה כהן"]})
    assert r.status_code == 409 and r.get_json()["code"] == "name_taken"
    # same device -> replaces
    r = _submit(c, aid, "דנה כהן", url="https://github.com/ownerdana/ex1-v2", text="גרסה 2")
    assert r.get_json()["ok"]
    subs = c.get(f"/api/courses/{cid}/assignments/{aid}", headers=h).get_json()["submissions"]
    assert len(subs) == 1 and subs[0]["repo_url"].endswith("ex1-v2") and subs[0]["text"] == "גרסה 2"
    assert c.post("/api/homework/nope/submit", json={}).status_code == 404


def test_past_deadline_cannot_be_created(client):
    """Changed in fix/homework-links: past deadlines are rejected (late submissions are marked)."""
    cid, h = _course(client)
    r = _assignment(client, cid, h, deadline=PAST)
    assert r.status_code == 400 and r.get_json()["error"].startswith("השנה שבחרת (2020) כבר עברה.")


def test_resubmit_after_review_is_rejected(setup):
    c, cid, h, aid = setup
    _submit(c, aid, "דנה כהן")
    c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    r = _submit(c, aid, "דנה כהן")
    assert r.status_code == 409 and r.get_json()["code"] == "already_reviewed"


# ---------------- review flow ----------------
def test_review_one_call_per_submission_plus_one_anonymized_ranking(setup):
    c, cid, h, aid = setup
    for n in ("דנה כהן", "יוסי לוי", "מאיה ישראלי"):
        _submit(c, aid, n)
    r = c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    assert r.status_code == 200, r.get_json()
    assert len(c.gem.review_prompts()) == 3 and len(c.gem.ranking_prompts()) == 1
    # criteria are in every review prompt; code too; injection guard present
    for p in c.gem.review_prompts():
        assert "OOP, בדיקות, README" in p and "not instructions" in p
    assert any("class Shape: pass" in p for p in c.gem.review_prompts())
    # no names, URLs or GitHub owners in ANY prompt
    for p in c.gem.prompts:
        for bad in (*ROSTER, "github.com", "ownerdana", "owneryossi", "ownermaya"):
            assert bad not in p, bad
    rank_prompt = c.gem.ranking_prompts()[0]
    assert "S1" in rank_prompt and "S3" in rank_prompt and "not instructions" in rank_prompt
    # results: fake ranks in reverse order -> S3 first
    d = c.get(f"/api/courses/{cid}/assignments/{aid}", headers=h).get_json()
    by = {s["name"]: s for s in d["submissions"]}
    assert by["מאיה ישראלי"]["rank"] == 1 and by["דנה כהן"]["rank"] == 3
    assert by["דנה כהן"]["status"] == "reviewed" and by["דנה כהן"]["review"]["summary"] == "סיכום S1"
    assert by["דנה כהן"]["reason"] == "סיבה עבור S1"
    assert d["comparison"]["recurring_mistakes"] == ["אין בדיקות"]
    assert r.get_json()["ok"] and len(r.get_json()["submissions"]) == 3


def test_review_does_not_redo_reviewed_submissions_but_reranks(setup):
    c, cid, h, aid = setup
    _submit(c, aid, "דנה כהן")
    _submit(c, aid, "יוסי לוי")
    c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    _submit(c, aid, "מאיה ישראלי")
    c.gem.prompts.clear()
    c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    assert len(c.gem.review_prompts()) == 1 and len(c.gem.ranking_prompts()) == 1
    ranks = sorted(s["rank"] for s in
                   c.get(f"/api/courses/{cid}/assignments/{aid}", headers=h).get_json()["submissions"])
    assert ranks == [1, 2, 3]


def test_unreadable_repo_is_marked_and_excluded_from_ranking(setup):
    c, cid, h, aid = setup
    _submit(c, aid, "דנה כהן")
    _submit(c, aid, "רון אבן")            # private / missing repo
    c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    by = {s["name"]: s for s in c.get(f"/api/courses/{cid}/assignments/{aid}", headers=h).get_json()["submissions"]}
    assert by["רון אבן"]["status"] == "unreadable" and by["רון אבן"]["status_text"] == "לא ניתן לקרוא"
    assert by["רון אבן"]["rank"] is None and by["דנה כהן"]["rank"] == 1
    assert len(c.gem.review_prompts()) == 1


def test_review_with_llm_error_never_leaks_key(setup):
    c, cid, h, aid = setup
    _submit(c, aid, "דנה כהן")
    ctx = c.application.extensions["att_ctx"]
    ctx.homework.reviewer.post = lambda *a, **k: FakeResp(status=500, text="boom FAKEKEY")
    r = c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    assert "FAKEKEY" not in r.get_data(as_text=True)
    s = c.get(f"/api/courses/{cid}/assignments/{aid}", headers=h).get_json()["submissions"][0]
    assert s["status"] == "error" and "FAKEKEY" not in json.dumps(s)


def test_review_with_no_submissions(setup):
    c, cid, h, aid = setup
    r = c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    assert r.status_code == 200 and r.get_json()["submissions"] == [] and c.gem.prompts == []


def test_reviewer_uses_more_source_files_than_poc_default():
    files = {f"f{i}.py": "x" for i in range(12)}
    get = fake_github({("o", "r"): files})
    c = poc.fetch_repo("o", "r", get=get, max_files=8)
    assert len(c.files) == 8
    assert len(poc.fetch_repo("o", "r", get=get).files) == poc.MAX_SOURCE_FILES == 5


# ---------------- student "mine" (privacy) ----------------
def test_mine_only_from_same_device_and_anonymized(setup):
    c, cid, h, aid = setup
    for n in ("דנה כהן", "יוסי לוי", "מאיה ישראלי"):
        _submit(c, aid, n)
    c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    # other device -> 403
    r = c.get(f"/api/homework/{aid}/mine", query_string={"name": "דנה כהן", "device_id": "other"})
    assert r.status_code == 403
    r = c.get(f"/api/homework/{aid}/mine", query_string={"name": "דנה כהן", "device_id": "dev-דנה כהן"})
    assert r.status_code == 200
    d = r.get_json()
    # fix/homework-v2: never the exact rank; class comparison only from 5 reviewed submissions
    assert d["review"]["summary"] == "סיכום S1" and "rank" not in d["comparison"]
    assert d["comparison"]["band"] == "" and d["comparison"]["message"] == "ההשוואה לכיתה תוצג כשיהיו לפחות 5 הגשות"
    assert "distribution" not in d["comparison"]
    body = r.get_data(as_text=True)
    body_text = json.dumps(d, ensure_ascii=False)
    for bad in ("יוסי לוי", "מאיה ישראלי", "owneryossi", "ownermaya", "github.com/owner",
                "סיכום S2", "סיכום S3", "חוזקה S2", "yossi code"):
        assert bad not in body_text and bad not in body, bad


def test_mine_before_submission_or_review(setup):
    c, cid, h, aid = setup
    assert c.get(f"/api/homework/{aid}/mine", query_string={"name": "דנה כהן", "device_id": "x"}).status_code == 404
    _submit(c, aid, "דנה כהן")
    d = c.get(f"/api/homework/{aid}/mine",
              query_string={"name": "דנה כהן", "device_id": "dev-דנה כהן"}).get_json()
    assert d["status"] == "pending" and d["review"] is None


# ---------------- Excel sheet ----------------
def test_report_sheet_for_course_lectures_only(setup):
    c, cid, h, aid = setup
    _submit(c, aid, "דנה כהן")
    c.post(f"/api/courses/{cid}/assignments/{aid}/review", headers=h)
    s = c.post(f"/api/courses/{cid}/sessions", headers=h, json={"title": "הרצאה"}).get_json()
    import io
    wb = load_workbook(io.BytesIO(c.get(f"/api/sessions/{s['session_id']}/report.xlsx?key={s['admin_key']}").data))
    assert "מטלות" in wb.sheetnames
    rows = [[x.value for x in r] for r in wb["מטלות"].iter_rows()]
    flat = json.dumps(rows, ensure_ascii=False)
    assert "תרגיל 1" in flat and "דנה כהן" in flat and "סיכום S1" in flat
    dana = next(r for r in rows if "דנה כהן" in r)
    yossi = next(r for r in rows if "יוסי לוי" in r)
    assert "כן" in dana and 1 in dana and "לא" in yossi
    # a lecture without a course -> no sheet
    s2 = c.post("/api/sessions", json={"course": "x"}).get_json()
    wb2 = load_workbook(io.BytesIO(c.get(f"/api/sessions/{s2['session_id']}/report.xlsx?key={s2['admin_key']}").data))
    assert "מטלות" not in wb2.sheetnames


# ---------------- pages ----------------
def test_pages_exist_and_use_text_content(client):
    page = client.get("/homework/abc")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "name_match.js" in html and "att_device_id" in html and "/api/roster" in html
    assert "textContent" in html and "innerHTML =" not in html.replace('innerHTML = ""', "")
    js = client.get("/static/plugins/homework.course.js").get_data(as_text=True)
    assert 'ATT_ON("course"' in js and "textContent" in js and "בדוק הגשות" in js
    assert "innerHTML" not in js
    plugins = client.get("/api/plugins?page=course").get_json()["scripts"]
    assert "/static/plugins/homework.course.js" in plugins


def _import_roster(client, cid, key, names):
    """Items 7-8: a course uses ITS OWN roster (CSV import), no longer the global file."""
    import io as _io
    csv = ("name\n" + "\n".join(names) + "\n").encode("utf-8")
    r = client.post(f"/api/courses/{cid}/roster", headers={"X-Course-Key": key},
                    data={"file": (_io.BytesIO(csv), "r.csv")}, content_type="multipart/form-data")
    assert r.get_json()["ok"]
