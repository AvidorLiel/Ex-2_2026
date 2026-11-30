"""Quick polls (SRS FR-23..FR-25): the lecturer opens a poll, checked-in students vote
once, the lecturer / projector see live results, the report gets a "סקרים" sheet.

PollRepository is the only class here that knows SQL (tables polls_*). Business rules
live here, not in Flask:
  - question 1..200 chars, 2..5 unique non-empty options of up to 80 chars;
  - only one active poll per lecture;
  - one vote per device AND one vote per name per poll (UNIQUE constraints + lock).
Whether the voter checked in to the lecture is checked by the HTTP layer (ctx.is_checked_in).
"""
import json
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

MAX_QUESTION = 200
MAX_OPTION = 80
MIN_OPTIONS, MAX_OPTIONS = 2, 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS polls_polls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    question TEXT NOT NULL,
    options TEXT NOT NULL,          -- JSON list of option texts
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS polls_votes (
    poll_id INTEGER NOT NULL,
    student_name TEXT NOT NULL,
    device_id TEXT NOT NULL,
    option_index INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (poll_id, device_id),
    UNIQUE (poll_id, student_name)
);
"""


class PollError(Exception):
    """A rule was broken. `code` is used by the API (invalid, poll_active, not_found,
    closed, already_voted, bad_option)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Poll:
    id: int
    session_id: str
    question: str
    options: List[str] = field(default_factory=list)
    active: bool = True
    created_at: str = ""


class PollRepository:
    """Stores polls and votes in SQLite and enforces the poll rules."""

    def __init__(self, db_path: str):
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    # ---------- validation ----------
    @staticmethod
    def _validate(question, options):
        if not isinstance(question, str) or not question.strip():
            raise PollError("invalid", "יש לכתוב שאלה.")
        question = question.strip()
        if len(question) > MAX_QUESTION:
            raise PollError("invalid", f"השאלה ארוכה מדי (עד {MAX_QUESTION} תווים).")
        if not isinstance(options, list) or not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
            raise PollError("invalid", f"יש לתת {MIN_OPTIONS} עד {MAX_OPTIONS} אפשרויות.")
        clean = []
        for o in options:
            if not isinstance(o, str) or not o.strip():
                raise PollError("invalid", "אפשרות ריקה.")
            o = o.strip()
            if len(o) > MAX_OPTION:
                raise PollError("invalid", f"אפשרות ארוכה מדי (עד {MAX_OPTION} תווים).")
            if o in clean:
                raise PollError("invalid", "יש אפשרויות כפולות.")
            clean.append(o)
        return question, clean

    @staticmethod
    def _row_to_poll(r) -> Poll:
        return Poll(r["id"], r["session_id"], r["question"], json.loads(r["options"]),
                    bool(r["active"]), r["created_at"])

    # ---------- lecturer ----------
    def create(self, sid: str, question, options) -> Poll:
        """Open a new poll. Only one active poll per lecture (PollError poll_active)."""
        question, options = self._validate(question, options)
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._conn:
            if self._conn.execute("SELECT 1 FROM polls_polls WHERE session_id=? AND active=1",
                                  (sid,)).fetchone():
                raise PollError("poll_active", "כבר יש סקר פתוח. סגרו אותו לפני סקר חדש.")
            cur = self._conn.execute(
                "INSERT INTO polls_polls (session_id, question, options, active, created_at) "
                "VALUES (?,?,?,1,?)", (sid, question, json.dumps(options, ensure_ascii=False), now))
        return Poll(cur.lastrowid, sid, question, options, True, now)

    def get(self, sid: str, poll_id) -> Optional[Poll]:
        r = self._conn.execute("SELECT * FROM polls_polls WHERE id=? AND session_id=?",
                               (poll_id, sid)).fetchone()
        return self._row_to_poll(r) if r else None

    def close(self, sid: str, poll_id) -> None:
        with self._lock, self._conn:
            cur = self._conn.execute("UPDATE polls_polls SET active=0 WHERE id=? AND session_id=?",
                                     (poll_id, sid))
        if cur.rowcount == 0:
            raise PollError("not_found", "הסקר לא נמצא.")

    def active(self, sid: str) -> Optional[Poll]:
        r = self._conn.execute("SELECT * FROM polls_polls WHERE session_id=? AND active=1 "
                               "ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
        return self._row_to_poll(r) if r else None

    def polls(self, sid: str) -> List[Poll]:
        rows = self._conn.execute("SELECT * FROM polls_polls WHERE session_id=? ORDER BY id",
                                  (sid,)).fetchall()
        return [self._row_to_poll(r) for r in rows]

    # ---------- students ----------
    def vote(self, sid: str, poll_id, name: str, device_id: str, option) -> None:
        """One vote per device and per name. The caller already checked the check-in."""
        poll = self.get(sid, poll_id)
        if not poll:
            raise PollError("not_found", "הסקר לא נמצא.")
        if not poll.active:
            raise PollError("closed", "הסקר נסגר.")
        if isinstance(option, bool) or not isinstance(option, int) or not 0 <= option < len(poll.options):
            raise PollError("bad_option", "אפשרות לא תקינה.")
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO polls_votes (poll_id, student_name, device_id, option_index, created_at) "
                    "VALUES (?,?,?,?,?)", (poll.id, (name or "").strip(), (device_id or "").strip(), option, now))
        except sqlite3.IntegrityError:
            raise PollError("already_voted", "כבר הצבעת בסקר הזה.") from None

    # ---------- results ----------
    def results(self, sid: str) -> List[dict]:
        """All polls of the lecture with votes and percent per option (rounded)."""
        out = []
        for p in self.polls(sid):
            counts = [0] * len(p.options)
            for r in self._conn.execute("SELECT option_index, COUNT(*) AS n FROM polls_votes "
                                        "WHERE poll_id=? GROUP BY option_index", (p.id,)):
                if 0 <= r["option_index"] < len(counts):
                    counts[r["option_index"]] = r["n"]
            total = sum(counts)
            out.append({
                "id": p.id, "question": p.question, "active": p.active, "created_at": p.created_at,
                "total": total,
                "options": [{"text": t, "votes": n, "percent": round(100 * n / total) if total else 0}
                            for t, n in zip(p.options, counts)],
            })
        return out

    def report_rows(self, sid: str):
        """Rows for the Excel sheet: question, option, votes, percent, status."""
        rows = []
        for r in self.results(sid):
            status = "פתוח" if r["active"] else "סגור"
            for o in r["options"]:
                rows.append([r["question"], o["text"], o["votes"], o["percent"], status])
        return rows

    def signal_text(self, sid: str) -> str:
        """Short Hebrew plain text with the polls and results (input for the lecture summary)."""
        res = self.results(sid)
        if not res:
            return ""
        lines = ["סקרים בהרצאה:"]
        for r in res:
            lines.append(f"- שאלה: {r['question']} (סה\"כ {r['total']} קולות)")
            for o in r["options"]:
                lines.append(f"  * {o['text']}: {o['votes']} ({o['percent']}%)")
        return "\n".join(lines)
