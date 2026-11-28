"""Attendance storage (SQLite, a single local file - no DB server needed)."""
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    admin_key TEXT NOT NULL,
    course TEXT NOT NULL,
    created_at TEXT NOT NULL,
    closed INTEGER NOT NULL DEFAULT 0,
    headcount INTEGER,
    headcount_method TEXT
);
CREATE TABLE IF NOT EXISTS registrations (
    session_id TEXT NOT NULL,
    student_name TEXT NOT NULL,
    device_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (session_id, student_name)
);
CREATE TABLE IF NOT EXISTS flags (
    session_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class AttendanceSession:
    id: str
    admin_key: str
    course: str
    created_at: str
    closed: bool
    headcount: Optional[int]
    headcount_method: Optional[str]


@dataclass
class Registration:
    student_name: str
    device_id: str
    created_at: str


@dataclass
class Flag:
    kind: str
    detail: str
    created_at: str


class RegistrationError(Exception):
    """Raised when a check-in is rejected. `code` is machine readable."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class AttendanceRegistry:
    def __init__(self, db_path: str = "attendance.db"):
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    # ---------- sessions ----------
    def create_session(self, course: str) -> AttendanceSession:
        sid = secrets.token_hex(3)  # short, readable id e.g. 'a3f91c'
        key = secrets.token_urlsafe(16)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions (id, admin_key, course, created_at) VALUES (?,?,?,?)",
                (sid, key, course.strip() or "Lecture", _now()),
            )
        return self.get_session(sid)

    def get_session(self, sid: str) -> Optional[AttendanceSession]:
        row = self._conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if not row:
            return None
        return AttendanceSession(
            id=row["id"], admin_key=row["admin_key"], course=row["course"],
            created_at=row["created_at"], closed=bool(row["closed"]),
            headcount=row["headcount"], headcount_method=row["headcount_method"],
        )

    def close_session(self, sid: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE sessions SET closed=1 WHERE id=?", (sid,))

    def set_headcount(self, sid: str, count: int, method: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE sessions SET headcount=?, headcount_method=? WHERE id=?",
                (int(count), method, sid),
            )

    # ---------- registrations ----------
    def register(self, sid: str, student_name: str, device_id: str) -> Registration:
        """One registration per student and one per device, per session."""
        name = " ".join(student_name.split())
        error = None
        with self._lock, self._conn:  # one transaction; the flag is committed with it
            by_name = self._conn.execute(
                "SELECT device_id FROM registrations WHERE session_id=? AND student_name=?",
                (sid, name),
            ).fetchone()
            by_device = self._conn.execute(
                "SELECT student_name FROM registrations WHERE session_id=? AND device_id=?",
                (sid, device_id),
            ).fetchone()
            if by_name and by_name["device_id"] == device_id:
                error = RegistrationError("already_registered", "כבר נרשמת להרצאה הזו ✔")
            elif by_name:
                self._flag(sid, "name_from_other_device",
                           f"ניסיון לרשום את '{name}' ממכשיר נוסף (השם כבר נרשם)")
                error = RegistrationError("name_taken", "השם הזה כבר נרשם ממכשיר אחר. פנה/י למרצה.")
            elif by_device:
                self._flag(sid, "device_reuse",
                           f"המכשיר של '{by_device['student_name']}' ניסה לרשום גם את '{name}'")
                error = RegistrationError("device_used", "המכשיר הזה כבר שימש לרישום סטודנט אחר.")
            else:
                created = _now()
                self._conn.execute(
                    "INSERT INTO registrations VALUES (?,?,?,?)", (sid, name, device_id, created)
                )
        if error:  # raised outside the transaction so the flag is not rolled back
            raise error
        return Registration(name, device_id, created)

    def registrations(self, sid: str):
        rows = self._conn.execute(
            "SELECT student_name, device_id, created_at FROM registrations "
            "WHERE session_id=? ORDER BY rowid", (sid,),
        ).fetchall()
        return [Registration(r["student_name"], r["device_id"], r["created_at"]) for r in rows]

    def count(self, sid: str) -> int:
        return self._conn.execute(
            "SELECT COUNT(*) FROM registrations WHERE session_id=?", (sid,)
        ).fetchone()[0]

    # ---------- flags ----------
    def add_flag(self, sid: str, kind: str, detail: str) -> None:
        with self._lock, self._conn:
            self._flag(sid, kind, detail)

    def _flag(self, sid, kind, detail):  # caller holds the lock
        self._conn.execute("INSERT INTO flags VALUES (?,?,?,?)", (sid, kind, detail, _now()))

    def flags(self, sid: str):
        rows = self._conn.execute(
            "SELECT kind, detail, created_at FROM flags WHERE session_id=? ORDER BY rowid",
            (sid,),
        ).fetchall()
        return [Flag(r["kind"], r["detail"], r["created_at"]) for r in rows]
