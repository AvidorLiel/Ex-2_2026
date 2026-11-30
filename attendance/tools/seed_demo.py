"""Demo environment: a synthetic lecturer + 15 synthetic students (invented names, never real
students), one course with 3 lectures, check-ins, a poll and an assignment. Prints the demo logins.

Run from attendance/:   python tools/seed_demo.py
Writes into the app's database (DB_PATH in .env, default attendance.db). Running it again does not
create duplicates: it only prints the logins. Idea of a ready demo environment: Sagi Azuz's design brief.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app  # noqa: E402

PASSWORD = "demo1234"
LECTURER = ("ד\"ר דמו מרצה", "lecturer@demo.local")
LECTURER2 = ("ד\"ר דמו שנייה", "lecturer2@demo.local")     # a second lecturer: shows that lecturers are isolated
COURSE1 = "מבוא להנדסת תוכנה – דמו"
COURSE2 = "מבני נתונים – דמו"
COURSE2_STUDENTS = (12, 13, 14)
LINKED = 10                                                  # student01-10 linked to the demo roster                              # student13..student15 also join course 2
STUDENTS = ["נועה כרמלי", "איתי שחר", "מאיה גולן", "עומר דגן", "יעל ברק", "תום אלון", "שירה נבון", "אורי צור",
            "דניאל רום", "הילה מור", "רון פז", "ליאור טל", "גיא שמש", "עדי ים", "נדב אור"]


def email(i):
    return f"student{i + 1:02d}@demo.local"


def print_logins(code, code2="-"):
    print("\n=== Demo logins (password for all: %s) ===" % PASSWORD)
    print(f"lecturer:  {LECTURER[1]}  -> course 'מבוא להנדסת תוכנה – דמו', join code {code}")
    print(f"lecturer2: {LECTURER2[1]} -> course '{COURSE2}', join code {code2}")
    print(f"students:  {email(0)} ... {email(len(STUDENTS) - 1)}  (e.g. {email(0)} = {STUDENTS[0]})")


def login(app, mail):
    c = app.test_client()
    c.post("/api/auth/login", json={"email": mail, "password": PASSWORD})
    return c


def seed_second_lecturer(app, users, courses):
    """Idempotent: lecturer2 + own course + 3 enrolled demo students, only if missing."""
    u = users.by_email(LECTURER2[1]) or users.create(LECTURER2[0], LECTURER2[1], PASSWORD, "lecturer")
    own = [x for x in courses.of_owner(u.id) if x.name == COURSE2]
    if own:
        return own[0].join_code
    lec = login(app, LECTURER2[1])
    d = lec.post("/api/courses", json={"name": COURSE2}).get_json()
    for i in COURSE2_STUDENTS:
        if not users.by_email(email(i)):
            users.create(STUDENTS[i], email(i), PASSWORD, "student")
        login(app, email(i)).post("/api/enroll", json={"code": d["join_code"]})
    s = lec.post(f"/api/courses/{d['course_id']}/sessions", json={"title": "הרצאה 1 – רשימות מקושרות"}).get_json()
    print(f"seeded: lecturer2, course {d['course_id']}, {len(COURSE2_STUDENTS)} students, lecture {s.get('session_id')}")
    return d["join_code"]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")     # Hebrew names in the Windows console
    app = create_app()
    ctx = app.extensions["att_ctx"]
    users, courses = ctx.users, ctx.courses
    lec_user = users.by_email(LECTURER[1])
    if lec_user:                                    # already seeded: only add what is missing
        # the demo course by its name (the account may own other courses too)
        c = next((x for x in courses.of_owner(lec_user.id) if x.name == COURSE1), None)
        print_logins(c.join_code if c else "-", seed_second_lecturer(app, users, courses))
        return
    lec_user = users.create(LECTURER[0], LECTURER[1], PASSWORD, "lecturer")   # created here, no LECTURER_CODE needed
    lec = app.test_client()
    lec.post("/api/auth/login", json={"email": LECTURER[1], "password": PASSWORD})
    d = lec.post("/api/courses", json={"name": COURSE1}).get_json()
    cid, code = d["course_id"], d["join_code"]
    # the demo roster of the course (invented names) - imported like a lecturer's CSV
    import io
    csv = ("name\n" + "\n".join(STUDENTS) + "\n").encode("utf-8")
    lec.post(f"/api/courses/{cid}/roster", data={"file": (io.BytesIO(csv), "demo.csv")},
             content_type="multipart/form-data")
    students = []
    for i, name in enumerate(STUDENTS):
        users.create(name, email(i), PASSWORD, "student")
        if i < LINKED:                                   # student01-10: joined + picked their name
            c = login(app, email(i))
            c.post("/api/enroll", json={"code": code})
            c.post(f"/api/courses/{cid}/claim", json={"name": name})
            students.append(c)
        # student11-15: accounts only - in the roster but not linked (join live in the demo)
    for k, (title, present, heads) in enumerate([("הרצאה 1 – דרישות", 10, 10), ("הרצאה 2 – Use cases", 9, 9),
                                                 ("הרצאה 3 – בדיקות", 8, 10)]):
        s = lec.post(f"/api/courses/{cid}/sessions", json={"title": title}).get_json()
        sid, h = s["session_id"], {"X-Admin-Key": s["admin_key"]}
        for i in range(present):
            st = students[(i + k) % len(students)]
            qr = lec.get(f"/api/sessions/{sid}/qr", headers=h).get_json()["payload"]
            st.post("/api/attend", json={"qr": qr, "device_id": f"demo-device-{(i + k) % len(students)}"})
        lec.post(f"/api/sessions/{sid}/headcount", headers=h, data={"count": str(heads)})
        if k < 2:
            lec.post(f"/api/sessions/{sid}/close", headers=h)
    p = lec.post(f"/api/polls/{sid}", headers=h, json={"question": "מה הכי ברור היום?",
                                                       "options": ["בדיקות יחידה", "TDD", "מוקים"]}).get_json()
    a = lec.post(f"/api/courses/{cid}/assignments", json={"title": "תרגיל 1 – דיאגרמת מחלקות", "criteria": "",
                 "kind": "text", "deadline_date": "2027-01-15", "deadline_time": "23:59"}).get_json()
    for i in range(3):
        students[i].post(f"/api/homework/{a['assignment_id']}/submit",
                         json={"device_id": f"demo-device-{i}", "text": "תשובה לדוגמה (דמו)"})
    print(f"seeded: 1 lecturer, {len(STUDENTS)} students (01-{LINKED:02d} linked), course {cid}, 3 lectures, "
          f"poll {bool(p.get('ok'))}, 1 assignment")
    print_logins(code, seed_second_lecturer(app, users, courses))


if __name__ == "__main__":
    main()
