"""Courses: a course groups lectures and has its own secret course key (lecturer isolation)."""
import hmac
import io
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, course_key TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS course_sessions (
    session_id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id));
CREATE TABLE IF NOT EXISTS course_members (          -- enrollment: a student account in a course
    course_id TEXT NOT NULL, user_id TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (course_id, user_id));
CREATE TABLE IF NOT EXISTS course_roster (           -- names imported by the lecturer (CSV)
    course_id TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY (course_id, name));
"""
JOIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I: easy to read from a projector
MAX_NAME = 120


@dataclass
class Course:
    id: str
    name: str
    key: str
    created_at: str
    owner_id: str = ""          # lecturer account; "" = old course (key only)
    join_code: str = ""         # 6 characters, students enroll with it
    allow_guests: bool = False  # owned course: name-picker check-in without an account


class CourseRegistry:
    """Repository for courses and the link lecture -> course (own tables in the same SQLite file).

    Single responsibility: persist courses and check the course key. A lecture without a row
    in course_sessions is an "old" lecture (no course) and keeps working as before.
    """

    def __init__(self, db_path: str):
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            cols = {r[1] for r in self._conn.execute("PRAGMA table_info(courses)")}
            for col, ddl in (("owner_id", "TEXT NOT NULL DEFAULT ''"), ("join_code", "TEXT NOT NULL DEFAULT ''"),
                             ("allow_guests", "INTEGER NOT NULL DEFAULT 0")):
                if col not in cols:                     # older database files
                    self._conn.execute(f"ALTER TABLE courses ADD COLUMN {col} {ddl}")
            for r in self._conn.execute("SELECT id FROM courses WHERE join_code=''").fetchall():
                self._conn.execute("UPDATE courses SET join_code=? WHERE id=?", (self._new_code(), r["id"]))
            self._conn.commit()

    def _new_code(self) -> str:
        while True:
            code = "".join(secrets.choice(JOIN_ALPHABET) for _ in range(6))
            if not self._conn.execute("SELECT 1 FROM courses WHERE join_code=?", (code,)).fetchone():
                return code

    def create_course(self, name: str, owner_id: str = "") -> Course:
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME:
            raise ValueError("שם קורס חסר או ארוך מדי")
        with self._lock, self._conn:
            c = Course(secrets.token_hex(3), name, secrets.token_urlsafe(16),
                       datetime.now().strftime("%Y-%m-%d %H:%M:%S"), owner_id or "", self._new_code())
            self._conn.execute("INSERT INTO courses (id, name, course_key, created_at, owner_id, join_code) "
                               "VALUES (?,?,?,?,?,?)", (c.id, c.name, c.key, c.created_at, c.owner_id, c.join_code))
        return c

    @staticmethod
    def _course(r) -> Optional[Course]:
        return Course(r["id"], r["name"], r["course_key"], r["created_at"], r["owner_id"], r["join_code"],
                      bool(r["allow_guests"])) if r else None

    # ---------- ownership, join code, guests (feature/accounts) ----------
    def set_owner(self, cid, user_id) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE courses SET owner_id=? WHERE id=? AND owner_id=''", (user_id, cid))

    def of_owner(self, user_id) -> list:
        return [self._course(r) for r in self._conn.execute(
            "SELECT * FROM courses WHERE owner_id=? ORDER BY created_at", (user_id,)).fetchall()]

    def by_join_code(self, code) -> Optional[Course]:
        code = (code or "").strip().upper()
        return self._course(self._conn.execute("SELECT * FROM courses WHERE join_code=?", (code,)).fetchone()) if len(code) == 6 else None

    def set_allow_guests(self, cid, allow: bool) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE courses SET allow_guests=? WHERE id=?", (1 if allow else 0, cid))

    def enroll(self, cid, user_id) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO course_members VALUES (?,?,?)",
                               (cid, user_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    def is_member(self, cid, user_id) -> bool:
        return self._conn.execute("SELECT 1 FROM course_members WHERE course_id=? AND user_id=?",
                                  (cid, user_id or "")).fetchone() is not None

    def member_ids(self, cid) -> list:
        return [r["user_id"] for r in self._conn.execute(
            "SELECT user_id FROM course_members WHERE course_id=? ORDER BY rowid", (cid,)).fetchall()]

    def courses_of_member(self, user_id) -> list:
        return [self._course(r) for r in self._conn.execute(
            "SELECT c.* FROM courses c JOIN course_members m ON m.course_id=c.id WHERE m.user_id=? "
            "ORDER BY m.rowid", (user_id,)).fetchall()]

    def set_roster(self, cid, names) -> None:
        """Replace the lecturer's imported names (CSV) of this course."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM course_roster WHERE course_id=?", (cid,))
            self._conn.executemany("INSERT OR IGNORE INTO course_roster VALUES (?,?)", [(cid, n) for n in names])

    def imported_names(self, cid) -> list:
        return [r["name"] for r in self._conn.execute(
            "SELECT name FROM course_roster WHERE course_id=? ORDER BY rowid", (cid,)).fetchall()]

    def get(self, cid: str) -> Optional[Course]:
        return self._course(self._conn.execute("SELECT * FROM courses WHERE id=?", (cid,)).fetchone())

    def check_key(self, cid: str, key: str) -> Optional[Course]:
        """The course if the key is right (constant-time compare), else None."""
        c = self.get(cid)
        if c and hmac.compare_digest((key or "").encode("utf-8"), c.key.encode("utf-8")):
            return c
        return None

    def add_session(self, cid: str, sid: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT INTO course_sessions VALUES (?,?)", (sid, cid))

    def session_ids(self, cid: str) -> list:
        rows = self._conn.execute("SELECT session_id FROM course_sessions WHERE course_id=? ORDER BY rowid",
                                  (cid,)).fetchall()
        return [r["session_id"] for r in rows]

    def course_of(self, sid: str) -> Optional[str]:
        r = self._conn.execute("SELECT course_id FROM course_sessions WHERE session_id=?", (sid,)).fetchone()
        return r["course_id"] if r else None


class CourseSummary:
    """Attendance across the lectures of a course: one row per roster student,
    one column per lecture (✔ / empty), then the total and the percentage."""

    @staticmethod
    def headers(lecture_titles) -> list:
        return ["שם הסטודנט", *lecture_titles, "סה\"כ נוכחות", "אחוז"]

    @staticmethod
    def rows(roster_names, lectures_present) -> list:
        """lectures_present: one list of present names per lecture (in lecture order)."""
        sets = [set(p) for p in lectures_present]
        out = []
        for name in roster_names:
            marks = ["✔" if name in s else "" for s in sets]
            total = sum(1 for m in marks if m)
            pct = f"{round(100 * total / len(sets))}%" if sets else "0%"
            out.append([name, *marks, total, pct])
        return out

    @staticmethod
    def students(roster_names, lectures, lectures_present) -> list:
        """Compact rows for the course tab (the full matrix stays in the Excel): per student the
        number of lectures attended, the percentage and the last 5 lectures (oldest first).
        lectures: (date, title) per lecture, in lecture order."""
        sets = [set(p) for p in lectures_present]
        out = []
        for name in roster_names:
            marks = [name in s for s in sets]
            present = sum(marks)
            last = [{"date": d, "title": t, "present": m} for (d, t), m in zip(lectures, marks)][-5:]
            out.append({"name": name, "present": present, "total": len(sets),
                        "percent": round(100 * present / len(sets)) if sets else 0, "last5": last})
        return out

    @staticmethod
    def workbook(headers, rows) -> bytes:
        """Excel with one sheet "סיכום קורס" (Hebrew, right-to-left)."""
        wb = Workbook()
        ws = wb.active
        ws.title = "סיכום קורס"
        ws.sheet_view.rightToLeft = True
        for c, h in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=c, value=h)
            cell.fill, cell.font = PatternFill("solid", fgColor="1F4E78"), Font(bold=True, color="FFFFFF")
        for r, row in enumerate(rows, start=2):
            for c, v in enumerate(row, start=1):
                ws.cell(row=r, column=c, value=v)
        ws.column_dimensions["A"].width = 28
        ws.freeze_panes = "B2"
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
