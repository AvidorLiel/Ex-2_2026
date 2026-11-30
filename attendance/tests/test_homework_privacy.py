"""A student who views an assignment sees ONLY their own submission and feedback (+ the tercile when
it exists) - never other students' names, submissions, feedback or scores, also not through the API."""
from app import create_app
from core.homework import HomeworkReviewer
from tests.test_ai_score import post as fake_post

PW = "kafe4shachor"


def _client(app, email, name, role="student"):
    c = app.test_client()
    body = {"full_name": name, "email": email, "password": PW, "role": role}
    if role == "lecturer":
        body["lecturer_code"] = "TEST-CODE-1"
    assert c.post("/api/auth/register", json=body).get_json()["ok"]
    return c


def test_student_sees_only_own_homework_data(tmp_path, monkeypatch):
    monkeypatch.setenv("LECTURER_CODE", "TEST-CODE-1")
    app = create_app(db_path=str(tmp_path / "a.db"), roster_path=str(tmp_path / "n.csv"), secret="t")
    lec = _client(app, "l@demo.local", "מרצה דמו", "lecturer")
    d = lec.post("/api/courses", json={"name": "קורס דמו"}).get_json()
    cid = d["course_id"]
    aid = lec.post(f"/api/courses/{cid}/assignments", json={"title": "ת1", "criteria": "", "kind": "text",
                   "deadline_date": "2027-01-05", "deadline_time": "10:00"}).get_json()["assignment_id"]
    a = _client(app, "a@demo.local", "סטודנטית אלפא")
    b = _client(app, "b@demo.local", "סטודנט בטא")
    for s, text in ((a, "התשובה של אלפא"), (b, "התשובה הסודית של בטא")):
        s.post("/api/enroll", json={"code": d["join_code"]})
        assert s.post(f"/api/homework/{aid}/submit", json={"device_id": "dev", "text": text}).get_json()["ok"]
    app.extensions["att_ctx"].homework.reviewer = HomeworkReviewer(post=fake_post, settings=("k", "m", "high"))
    assert lec.post(f"/api/courses/{cid}/assignments/{aid}/review").get_json()["ok"]

    secrets_of_b = ("סטודנט בטא", "התשובה הסודית של בטא", "b@demo.local")
    mine = a.get(f"/api/homework/{aid}/mine", query_string={"name": "סטודנט בטא", "device_id": "dev"}).get_json()
    assert mine["ok"] and mine["name"] == "סטודנטית אלפא"            # asking for B's name still returns MY data
    for leak in (*secrets_of_b, "score", "rank", "reason"):
        assert leak not in str(mine), leak
    info = a.get(f"/api/homework/{aid}/info").get_json()
    assert "submissions" not in info and not any(x in str(info) for x in secrets_of_b)
    dash = a.get("/api/me/dashboard").get_json()
    assert not any(x in str(dash) for x in secrets_of_b) and "score" not in str(dash)
    assert a.get(f"/api/courses/{cid}/assignments/{aid}").status_code == 403          # the lecturer's full list
    assert a.get(f"/api/courses/{cid}/assignments").status_code == 403
    # a guest (no account) cannot read B's review by guessing the name: the device must match
    guest = app.test_client()
    assert guest.get(f"/api/homework/{aid}/mine", query_string={"name": "סטודנט בטא", "device_id": "x"}).status_code in (401, 403)
