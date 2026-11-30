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
CREATE TABLE IF NOT EXISTS course_roster (           -- the course's own roster (CSV import / joins)
    course_id TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY (course_id, name));
CREATE TABLE IF NOT EXISTS course_pending (          -- "השם שלי לא ברשימה": waits for the lecturer
    course_id TEXT NOT NULL, user_id TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (course_id, user_id));
CREATE TABLE IF NOT EXISTS course_flags (            -- e.g. a try to claim a name that is already linked
    course_id TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS app_migrations (name TEXT PRIMARY KEY);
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
                             ("allow_guests", "INTEGER NOT NULL DEFAULT 0"),
                             ("roster_imported", "INTEGER NOT NULL DEFAULT 0")):   # 1 = a list (CSV / copy)
                if col not in cols:                     # older database files
                    self._conn.execute(f"ALTER TABLE courses ADD COLUMN {col} {ddl}")
            rcols = {r[1] for r in self._conn.execute("PRAGMA table_info(course_roster)")}
            for col in ("email", "user_id"):          # roster <-> account link (one-to-one per course)
                if col not in rcols:
                    self._conn.execute(f"ALTER TABLE course_roster ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
            if not self._conn.execute("SELECT 1 FROM courses LIMIT 1").fetchone():
                # a new database has nothing to migrate: new courses start with an empty roster
                self._conn.execute("INSERT OR IGNORE INTO app_migrations VALUES ('global_roster_copy')")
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

    def of_all(self) -> list:
        return [self._course(r) for r in self._conn.execute("SELECT * FROM courses ORDER BY created_at").fetchall()]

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

    # ---------- the course's own roster + account links (items 7-8) ----------
    @staticmethod
    def _norm(name) -> str:
        return " ".join(str(name or "").split())

    def migrate_global_roster(self, names) -> None:
        """One-time: courses that used the global roster file get a copy of it as their own roster,
        so nothing breaks. Courses created later start empty (their roster = CSV import / joins)."""
        with self._lock, self._conn:
            if self._conn.execute("SELECT 1 FROM app_migrations WHERE name='global_roster_copy'").fetchone():
                return
            # only courses without an owner used the global file (owned ones used imports + joins)
            for (cid,) in self._conn.execute("SELECT id FROM courses WHERE owner_id=''").fetchall():
                if not self._conn.execute("SELECT 1 FROM course_roster WHERE course_id=?", (cid,)).fetchone():
                    self._conn.executemany("INSERT OR IGNORE INTO course_roster (course_id, name) VALUES (?,?)",
                                           [(cid, n) for n in names])
                    if names:
                        self._conn.execute("UPDATE courses SET roster_imported=1 WHERE id=?", (cid,))
            self._conn.execute("INSERT INTO app_migrations VALUES ('global_roster_copy')")

    def set_roster(self, cid, rows) -> None:
        """Replace the roster by a CSV import: rows = [(name, email)] (or plain names). Links of names
        that stay in the list are kept; names that are no longer in the list are removed."""
        rows = [(r, "") if isinstance(r, str) else r for r in rows]
        with self._lock, self._conn:
            links = {r[0]: r[1] for r in self._conn.execute(
                "SELECT name, user_id FROM course_roster WHERE course_id=?", (cid,)).fetchall()}
            self._conn.execute("DELETE FROM course_roster WHERE course_id=?", (cid,))
            self._conn.execute("UPDATE courses SET roster_imported=1 WHERE id=?", (cid,))
            seen = set()
            for name, email in rows:
                name = self._norm(name)
                if name and name not in seen:
                    seen.add(name)
                    self._conn.execute("INSERT INTO course_roster VALUES (?,?,?,?)",
                                       (cid, name, (email or "").strip().lower(), links.get(name, "")))

    def has_imported_roster(self, cid) -> bool:
        r = self._conn.execute("SELECT roster_imported FROM courses WHERE id=?", (cid,)).fetchone()
        return bool(r and r[0])

    def roster_rows(self, cid) -> list:
        return [dict(name=r[0], email=r[1], user_id=r[2]) for r in self._conn.execute(
            "SELECT name, email, user_id FROM course_roster WHERE course_id=? ORDER BY rowid", (cid,)).fetchall()]

    def roster_names(self, cid) -> list:
        return [r["name"] for r in self.roster_rows(cid)]

    imported_names = roster_names            # old name, kept for callers

    def unclaimed_names(self, cid) -> list:
        """Names a student may pick: not linked and not reserved for another email."""
        return [r["name"] for r in self.roster_rows(cid) if not r["user_id"] and not r["email"]]

    def linked_name(self, cid, user_id) -> Optional[str]:
        r = self._conn.execute("SELECT name FROM course_roster WHERE course_id=? AND user_id=?",
                               (cid, user_id or "-")).fetchone()
        return r[0] if r else None

    def link(self, cid, user_id, name) -> str:
        """Link (adds the name if it is not in the roster). Caller checks the rules."""
        name = self._norm(name)
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO course_roster (course_id, name) VALUES (?,?)", (cid, name))
            self._conn.execute("UPDATE course_roster SET user_id=? WHERE course_id=? AND name=?", (user_id, cid, name))
            self._conn.execute("DELETE FROM course_pending WHERE course_id=? AND user_id=?", (cid, user_id))
        return name

    def claim(self, cid, user_id, name, who="") -> str:
        """A student picks their name. Raises ValueError(code, message) on: already linked / not in
        the roster / linked to another account (that one also leaves a flag for the lecturer)."""
        name = self._norm(name)
        if self.linked_name(cid, user_id):
            raise ValueError("already_linked", "כבר בחרת שם בקורס הזה. לשינוי פנו למרצה.")
        row = next((r for r in self.roster_rows(cid) if r["name"] == name), None)
        if not row:
            raise ValueError("not_in_roster", "השם לא נמצא ברשימת הקורס.")
        if row["user_id"] or row["email"]:
            self.add_flag(cid, "name_taken", f"ניסיון לתבוע את השם '{name}' שכבר מקושר (חשבון: {who})")
            raise ValueError("name_taken", "השם הזה כבר מקושר לחשבון אחר. אם זה השם שלך – פנו למרצה.")
        return self.link(cid, user_id, name)

    def auto_link_by_email(self, cid, user_id, email) -> Optional[str]:
        e = (email or "").strip().lower()
        r = self._conn.execute("SELECT name FROM course_roster WHERE course_id=? AND email=? AND user_id=''",
                               (cid, e)).fetchone() if e else None
        return self.link(cid, user_id, r[0]) if r else None

    def unlink(self, cid, name) -> bool:
        with self._lock, self._conn:
            return self._conn.execute("UPDATE course_roster SET user_id='' WHERE course_id=? AND name=?",
                                      (cid, self._norm(name))).rowcount > 0

    def add_pending(self, cid, user_id) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO course_pending VALUES (?,?,?)",
                               (cid, user_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    def pending_ids(self, cid) -> list:
        return [r[0] for r in self._conn.execute(
            "SELECT user_id FROM course_pending WHERE course_id=? ORDER BY rowid", (cid,)).fetchall()]

    def is_pending(self, cid, user_id) -> bool:
        return user_id in self.pending_ids(cid)

    def remove_pending(self, cid, user_id) -> bool:
        with self._lock, self._conn:
            return self._conn.execute("DELETE FROM course_pending WHERE course_id=? AND user_id=?",
                                      (cid, user_id)).rowcount > 0

    def add_flag(self, cid, kind, detail) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT INTO course_flags VALUES (?,?,?,?)",
                               (cid, kind, detail, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    def flags(self, cid) -> list:
        return [dict(kind=r[0], detail=r[1], created_at=r[2]) for r in self._conn.execute(
            "SELECT kind, detail, created_at FROM course_flags WHERE course_id=? ORDER BY rowid", (cid,)).fetchall()]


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
