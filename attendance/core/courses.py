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
"""
MAX_NAME = 120


@dataclass
class Course:
    id: str
    name: str
    key: str
    created_at: str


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

    def create_course(self, name: str) -> Course:
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME:
            raise ValueError("שם קורס חסר או ארוך מדי")
        c = Course(secrets.token_hex(3), name, secrets.token_urlsafe(16),
                   datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        with self._lock, self._conn:
            self._conn.execute("INSERT INTO courses VALUES (?,?,?,?)", (c.id, c.name, c.key, c.created_at))
        return c

    def get(self, cid: str) -> Optional[Course]:
        r = self._conn.execute("SELECT * FROM courses WHERE id=?", (cid,)).fetchone()
        return Course(r["id"], r["name"], r["course_key"], r["created_at"]) if r else None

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
