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
STUDENTS = ["נועה כרמלי", "איתי שחר", "מאיה גולן", "עומר דגן", "יעל ברק", "תום אלון", "שירה נבון", "אורי צור",
            "דניאל רום", "הילה מור", "רון פז", "ליאור טל", "גיא שמש", "עדי ים", "נדב אור"]


def email(i):
    return f"student{i + 1:02d}@demo.local"


def print_logins(code):
    print("\n=== Demo logins (password for all: %s) ===" % PASSWORD)
    print(f"lecturer: {LECTURER[1]}")
    print(f"students: {email(0)} ... {email(len(STUDENTS) - 1)}  (e.g. {email(0)} = {STUDENTS[0]})")
    print(f"course join code: {code}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")     # Hebrew names in the Windows console
    app = create_app()
    ctx = app.extensions["att_ctx"]
    users, courses = ctx.users, ctx.courses
    lec_user = users.by_email(LECTURER[1])
    if lec_user:                                    # already seeded
        c = (courses.of_owner(lec_user.id) or [None])[0]
        print_logins(c.join_code if c else "-")
        return
    lec_user = users.create(LECTURER[0], LECTURER[1], PASSWORD, "lecturer")   # created here, no LECTURER_CODE needed
    lec = app.test_client()
    lec.post("/api/auth/login", json={"email": LECTURER[1], "password": PASSWORD})
    d = lec.post("/api/courses", json={"name": "מבוא להנדסת תוכנה – דמו"}).get_json()
    cid, code = d["course_id"], d["join_code"]
    students = []
    for i, name in enumerate(STUDENTS):
        users.create(name, email(i), PASSWORD, "student")
        c = app.test_client()
        c.post("/api/auth/login", json={"email": email(i), "password": PASSWORD})
        c.post("/api/enroll", json={"code": code})
        students.append(c)
    for k, (title, present, heads) in enumerate([("הרצאה 1 – דרישות", 14, 14), ("הרצאה 2 – Use cases", 12, 12),
                                                 ("הרצאה 3 – בדיקות", 11, 13)]):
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
    print(f"seeded: 1 lecturer, {len(STUDENTS)} students, course {cid}, 3 lectures, poll {bool(p.get('ok'))}, 1 assignment")
    print_logins(code)


if __name__ == "__main__":
    main()
