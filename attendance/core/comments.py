"""Live comments (feature 2, SRS FR-20..FR-22): students send short questions during the
lecture, the lecturer sees them live, marks them answered and may show them on the projector.

Business rules live here (no Flask): text length 1..300, rate limit one message per device per
10 s (injected clock, so tests never sleep), anonymous = name hidden from the class only.
"""
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS comments_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, student_name TEXT NOT NULL,
    device_id TEXT NOT NULL, text TEXT NOT NULL, anonymous INTEGER NOT NULL, ts REAL NOT NULL,
    answered INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS comments_items_session ON comments_items(session_id);
CREATE TABLE IF NOT EXISTS comments_projector (session_id TEXT PRIMARY KEY, shown INTEGER NOT NULL);
"""
MAX_LEN = 300
MIN_INTERVAL = 10          # seconds between two messages from the same device
PROJECTOR_LIMIT = 5
ANON = "אנונימי"


@dataclass
class Comment:
    id: int
    session_id: str
    name: str
    device_id: str
    text: str
    anonymous: bool
    ts: float
    answered: bool

    @property
    def time(self) -> str:
        return datetime.fromtimestamp(self.ts).strftime("%H:%M:%S")

    def public_name(self) -> str:
        """The name the class sees (projector): hidden when the student chose anonymous."""
        return ANON if self.anonymous else self.name


class CommentError(Exception):
    """A rejected comment: `code` for tests/pages, `message` in Hebrew for the student."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


class CommentBoard:
    """Repository + rules for the comments of each lecture (own tables in the same SQLite file)."""

    def __init__(self, db_path: str, clock: Callable[[], float] = time.time):
        self.clock = clock
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    @staticmethod
    def _row(r) -> Comment:
        return Comment(r["id"], r["session_id"], r["student_name"], r["device_id"], r["text"],
                       bool(r["anonymous"]), r["ts"], bool(r["answered"]))

    def add(self, sid: str, name: str, device_id: str, text: str, anonymous: bool) -> Comment:
        text = (text or "").strip()
        if not text:
            raise CommentError("empty", "אי אפשר לשלוח הודעה ריקה.")
        if len(text) > MAX_LEN:
            raise CommentError("too_long", f"ההודעה ארוכה מדי (עד {MAX_LEN} תווים).")
        now = self.clock()
        with self._lock, self._conn:
            last = self._conn.execute("SELECT MAX(ts) FROM comments_items WHERE device_id=?",
                                      (device_id,)).fetchone()[0]
            if last is not None and now - last < MIN_INTERVAL:
                raise CommentError("too_fast", f"לאט לאט 🙂 אפשר לשלוח הודעה אחת כל {MIN_INTERVAL} שניות.", 429)
            cur = self._conn.execute(
                "INSERT INTO comments_items (session_id, student_name, device_id, text, anonymous, ts)"
                " VALUES (?,?,?,?,?,?)", (sid, name, device_id, text, int(bool(anonymous)), now))
        return self.get(sid, cur.lastrowid)

    def get(self, sid: str, cid) -> Optional[Comment]:
        r = self._conn.execute("SELECT * FROM comments_items WHERE session_id=? AND id=?",
                               (sid, cid)).fetchone()
        return self._row(r) if r else None

    def list(self, sid: str) -> List[Comment]:
        """All comments of the lecture, newest first."""
        rows = self._conn.execute("SELECT * FROM comments_items WHERE session_id=? ORDER BY ts DESC, id DESC",
                                  (sid,)).fetchall()
        return [self._row(r) for r in rows]

    def set_answered(self, sid: str, cid, answered: Optional[bool] = None) -> Optional[Comment]:
        """Set (or toggle when `answered` is None). None if no such comment in this lecture."""
        c = self.get(sid, cid)
        if not c:
            return None
        value = (not c.answered) if answered is None else bool(answered)
        with self._lock, self._conn:
            self._conn.execute("UPDATE comments_items SET answered=? WHERE id=?", (int(value), c.id))
        return self.get(sid, cid)

    def set_projector(self, sid: str, on: bool) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO comments_projector VALUES (?,?)", (sid, int(bool(on))))

    def projector_on(self, sid: str) -> bool:
        r = self._conn.execute("SELECT shown FROM comments_projector WHERE session_id=?", (sid,)).fetchone()
        return bool(r and r[0])

    def projector_items(self, sid: str, limit: int = PROJECTOR_LIMIT) -> List[dict]:
        """Latest unanswered comments for the class screen; anonymous names are hidden."""
        return [{"id": c.id, "text": c.text, "name": c.public_name()}
                for c in self.list(sid) if not c.answered][:limit]

    def report_rows(self, sid: str) -> List[list]:
        """Rows for the Excel sheet "הערות" (oldest first): time, name, anonymous, text, answered."""
        yes = lambda b: "כן" if b else "לא"  # noqa: E731
        return [[c.time, c.name, yes(c.anonymous), c.text, yes(c.answered)] for c in reversed(self.list(sid))]

    def signal_text(self, sid: str) -> str:
        """Short plain-text Hebrew block for the lecture summary ("" when there are no comments).
        Names are left out (anonymous students stay anonymous)."""
        items = list(reversed(self.list(sid)))
        if not items:
            return ""
        open_n = sum(not c.answered for c in items)
        lines = [f"שאלות והערות מהכיתה: {len(items)} (לא נענו: {open_n})"]
        lines += [f"- {c.text}" + (" (נענה)" if c.answered else "") for c in items[:30]]
        return "\n".join(lines)
