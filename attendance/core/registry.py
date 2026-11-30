"""Attendance storage (SQLite, a single local file - no DB server needed).

Why SQLite (KISS): one file next to the code, part of Python's standard library, no
installation, no Docker, no server process. A lecture has ~100 check-ins in a few
minutes - far below what SQLite handles. Swapping it for Postgres later would only
touch this class, because the rest of the system talks to AttendanceRegistry, not SQL.
"""
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

# Three tables: a lecture (session), the accepted check-ins, and suspicious attempts (flags).
# PRIMARY KEY (session_id, student_name) makes "one check-in per student per lecture" a
# database rule as well, not only a Python rule.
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
CREATE TABLE IF NOT EXISTS session_events (
    session_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    created_at TEXT NOT NULL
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
    """One lecture. admin_key is the lecturer's secret for this lecture only."""
    id: str
    admin_key: str
    course: str
    created_at: str
    closed: bool
    headcount: Optional[int]
    headcount_method: Optional[str]


@dataclass
class Registration:
    """One accepted check-in (student + the device that did it)."""
    student_name: str
    device_id: str
    created_at: str
    after_close: bool = False   # made after the lecturer closed and reopened registration


@dataclass
class SessionEvent:
    """Registration closed ('close') or reopened ('reopen') by the lecturer, with its time."""
    kind: str
    created_at: str


@dataclass
class Flag:
    """One suspicious attempt, listed in the 'Flags' sheet of the report."""
    kind: str
    detail: str
    created_at: str


class RegistrationError(Exception):
    """Raised when a check-in is rejected. `code` is machine readable."""

    def __init__(self, code: str, message: str):
        """code: e.g. 'already_registered' / 'name_taken' / 'device_used';
        message: Hebrew text shown to the student."""
        super().__init__(message)
        self.code = code
        self.message = message


class AttendanceRegistry:
    """Repository for lectures, check-ins and flags (the only class that knows SQL).

    Single responsibility: persist attendance data and enforce the duplication rules.
    Used by app.py (all routes) and indirectly by the report.
    Thread safety: Flask serves requests in parallel threads (threaded=True), so all
    writes go through one lock - two phones scanning at the same moment cannot both
    pass the duplicate check.
    """

    def __init__(self, db_path: str = "attendance.db"):
        """Open (or create) the SQLite file and create the tables if missing."""
        # check_same_thread=False: one connection shared by Flask's threads; safety
        # comes from self._lock instead.
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            cols = {r[1] for r in self._conn.execute("PRAGMA table_info(registrations)")}
            if "after_close" not in cols:   # older database files: add the column
                self._conn.execute("ALTER TABLE registrations ADD COLUMN after_close INTEGER NOT NULL DEFAULT 0")

    # ---------- sessions ----------
    def create_session(self, course: str) -> AttendanceSession:
        """Open a new lecture and return it, including a new random admin key."""
        sid = secrets.token_hex(3)  # short, readable id e.g. 'a3f91c'
        # `secrets` (not `random`) = cryptographically strong, so the key cannot be guessed.
        key = secrets.token_urlsafe(16)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions (id, admin_key, course, created_at) VALUES (?,?,?,?)",
                (sid, key, course.strip() or "Lecture", _now()),
            )
        return self.get_session(sid)

    def get_session(self, sid: str) -> Optional[AttendanceSession]:
        """Return the lecture with this id, or None if it does not exist."""
        row = self._conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if not row:
            return None
        return AttendanceSession(
            id=row["id"], admin_key=row["admin_key"], course=row["course"],
            created_at=row["created_at"], closed=bool(row["closed"]),
            headcount=row["headcount"], headcount_method=row["headcount_method"],
        )

    def close_session(self, sid: str) -> None:
        """Stop accepting check-ins for this lecture."""
        with self._lock, self._conn:
            self._conn.execute("UPDATE sessions SET closed=1 WHERE id=?", (sid,))
            self._conn.execute("INSERT INTO session_events VALUES (?,?,?)", (sid, "close", _now()))

    def reopen_session(self, sid: str) -> None:
        """Accept check-ins again after a close (existing check-ins stay)."""
        with self._lock, self._conn:
            self._conn.execute("UPDATE sessions SET closed=0 WHERE id=?", (sid,))
            self._conn.execute("INSERT INTO session_events VALUES (?,?,?)", (sid, "reopen", _now()))

    def events(self, sid: str):
        """Close / reopen events of the lecture, oldest first (Excel summary)."""
        rows = self._conn.execute(
            "SELECT kind, created_at FROM session_events WHERE session_id=? ORDER BY rowid", (sid,)
        ).fetchall()
        return [SessionEvent(r["kind"], r["created_at"]) for r in rows]

    def set_headcount(self, sid: str, count: int, method: str) -> None:
        """Save the number of people in the class photo and how it was counted
        ('gemini' / 'yolo' / 'opencv' / 'manual')."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE sessions SET headcount=?, headcount_method=? WHERE id=?",
                (int(count), method, sid),
            )

    # ---------- registrations ----------
    def register(self, sid: str, student_name: str, device_id: str) -> Registration:
        """One registration per student and one per device, per session.

        Returns the new Registration. Raises RegistrationError with code:
        - 'already_registered': same student, same phone scanned again (harmless, no flag)
        - 'name_taken': this name was already checked in from another phone (flagged)
        - 'device_used': this phone already checked in another student (flagged) -
          this blocks the classic "one friend scans for the whole group" trick.
        """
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
                # Registration is open now; if it was ever closed, this check-in came after a reopen.
                after = self._conn.execute(
                    "SELECT 1 FROM session_events WHERE session_id=? AND kind='close'", (sid,)
                ).fetchone() is not None
                self._conn.execute(
                    "INSERT INTO registrations (session_id, student_name, device_id, created_at, after_close) "
                    "VALUES (?,?,?,?,?)", (sid, name, device_id, created, int(after))
                )
        # The error is remembered and raised only AFTER the `with` block. If we raised
        # inside it, sqlite3 would roll back the transaction - and the flag we just wrote
        # (the evidence for the lecturer) would be lost.
        if error:  # raised outside the transaction so the flag is not rolled back
            raise error
        return Registration(name, device_id, created, after)

    def registrations(self, sid: str):
        """Return all accepted check-ins of the lecture, in scan order."""
        rows = self._conn.execute(
            "SELECT student_name, device_id, created_at, after_close FROM registrations "
            "WHERE session_id=? ORDER BY rowid", (sid,),
        ).fetchall()
        return [Registration(r["student_name"], r["device_id"], r["created_at"], bool(r["after_close"]))
                for r in rows]

    def is_checked_in(self, sid: str, name: str, device_id: str) -> bool:
        """True if THIS name checked in to THIS lecture from THIS device (used by the
        features that only checked-in students may use: comments, polls)."""
        return self._conn.execute(
            "SELECT 1 FROM registrations WHERE session_id=? AND student_name=? AND device_id=?",
            (sid, (name or "").strip(), (device_id or "").strip()),
        ).fetchone() is not None

    def count(self, sid: str) -> int:
        """Return the number of accepted check-ins (live counter on the projector)."""
        return self._conn.execute(
            "SELECT COUNT(*) FROM registrations WHERE session_id=?", (sid,)
        ).fetchone()[0]

    # ---------- flags ----------
    def add_flag(self, sid: str, kind: str, detail: str) -> None:
        """Record a suspicious event for the lecturer (own transaction)."""
        with self._lock, self._conn:
            self._flag(sid, kind, detail)

    def _flag(self, sid, kind, detail):  # caller holds the lock
        self._conn.execute("INSERT INTO flags VALUES (?,?,?,?)", (sid, kind, detail, _now()))

    def flags(self, sid: str):
        """Return all flags of the lecture, oldest first."""
        rows = self._conn.execute(
            "SELECT kind, detail, created_at FROM flags WHERE session_id=? ORDER BY rowid",
            (sid,),
        ).fetchall()
        return [Flag(r["kind"], r["detail"], r["created_at"]) for r in rows]
