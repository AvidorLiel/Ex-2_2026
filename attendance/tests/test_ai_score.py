"""The numeric score the AI suggests is for the LECTURER only: the student API never returns it
(the student sees the verbal feedback with "✨ נוצר על ידי AI – יש לבדוק")."""
from app import BASE, create_app
from core.homework import HomeworkReviewer


class _Resp:
    status_code = 200

    def __init__(self, data):
        import json
        self._t = json.dumps(data, ensure_ascii=False)

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self._t}]}}]}

    def raise_for_status(self):
        pass


def post(url, params=None, json=None, timeout=None):
    if "RANKING" in json["contents"][0]["parts"][0]["text"]:
        return _Resp({"ranking": [{"label": "S1", "reason": "r"}], "common_strengths": [], "recurring_mistakes": []})
    return _Resp({"score": 87, "strengths": ["ברור"], "issues": [], "suggestions": ["עוד דוגמה"], "summary": "טוב"})


def test_prompts_ask_for_a_score():
    src = (BASE / "core" / "homework.py").read_text(encoding="utf-8")
    assert src.count('"score": <0-100>') == 2                                   # code review + document review


def test_score_for_lecturer_only(tmp_path):
    app = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t")
    c = app.test_client()
    d = c.post("/api/courses", json={"name": "דמו"}).get_json()
    h = {"X-Course-Key": d["course_key"], "Content-Type": "application/json"}
    a = c.post(f"/api/courses/{d['course_id']}/assignments", headers=h, json={"title": "ת1", "criteria": "",
               "kind": "text", "deadline_date": "2027-01-05", "deadline_time": "10:00"}).get_json()["assignment_id"]
    assert c.post(f"/api/homework/{a}/submit", json={"name": "סטודנט דמו", "device_id": "d1", "text": "תשובה"}).get_json()["ok"]
    app.extensions["att_ctx"].homework.reviewer = HomeworkReviewer(post=post, settings=("k", "m", "high"))
    lec = c.post(f"/api/courses/{d['course_id']}/assignments/{a}/review", headers=h).get_json()
    assert lec["submissions"][0]["review"]["score"] == 87                       # lecturer: with the score
    mine = c.get(f"/api/homework/{a}/mine", query_string={"name": "סטודנט דמו", "device_id": "d1"}).get_json()
    assert mine["ok"] and mine["review"]["summary"] == "טוב"
    assert "score" not in mine["review"] and "score" not in str(mine)            # student: never
    assert "rank" not in mine


def test_ui_shows_score_only_on_the_lecturer_side():
    lec = (BASE / "static" / "plugins" / "homework.course.js").read_text(encoding="utf-8")
    assert "ציון מוצע (AI)" in lec
    for page in ("homework.html", "student.html"):
        assert "score" not in (BASE / "static" / page).read_text(encoding="utf-8"), page
