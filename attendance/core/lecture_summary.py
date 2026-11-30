"""Feature 4 - lecture summary (SRS FR-26..FR-28).

The lecturer uploads either a recording (.mp3 .m4a .wav .mp4) or a transcript exported
by hand from Zoom/Meet (.txt .vtt). Gemini returns a structured Hebrew summary (JSON).

Privacy: the media is kept in memory only. A recording is uploaded to the Gemini Files API
and ALWAYS deleted there afterwards (finally). Only the summary JSON is stored (SummaryStore).
HTTP functions (post/get/delete) are injectable, so tests never call Gemini.
"""
import json
import re
from contextlib import closing
import sqlite3
import threading
import time
from datetime import datetime

import requests

from . import llm
from .llm import LLMError

NOT_IN_SOURCE = "לא מופיע במקור"
MAX_RECORDING_BYTES = 100 * 1024 * 1024   # 100 MB
MAX_TRANSCRIPT_BYTES = 2 * 1024 * 1024    # 2 MB

# (json key, Hebrew heading) - the order of the summary everywhere (UI, .md, Excel).
SECTIONS = [
    ("topics", "נושאים מרכזיים"),
    ("key_concepts", "מושגי מפתח"),
    ("student_questions", "שאלות סטודנטים"),
    ("unclear_points", "נקודות לא ברורות"),
    ("pacing", "קצב ההרצאה"),
    ("action_items", "משימות להמשך"),
    ("teaching_feedback", "משוב להוראה"),
]

# extension -> (kind, mime sent to Gemini, mimetypes a browser may send)
GENERIC_MIMES = {"", "application/octet-stream"}   # Windows browsers often send these for .vtt/.m4a
FORMATS = {
    "mp3": ("recording", "audio/mp3", {"audio/mpeg", "audio/mp3", "audio/mpeg3", "audio/x-mpeg-3"}),
    "m4a": ("recording", "audio/mp4", {"audio/mp4", "audio/x-m4a", "audio/m4a", "audio/aac"}),
    "wav": ("recording", "audio/wav", {"audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave"}),
    "mp4": ("recording", "video/mp4", {"video/mp4", "audio/mp4"}),
    "txt": ("transcript", "text/plain", {"text/plain"}),
    "vtt": ("transcript", "text/vtt", {"text/vtt", "text/plain"}),
}
ACCEPT = ",".join("." + e for e in FORMATS)

FILES_UPLOAD = "https://generativelanguage.googleapis.com/upload/v1beta/files"
FILES_API = "https://generativelanguage.googleapis.com/v1beta/"


class InputError(ValueError):
    """Bad upload (type, size, encoding). Message is Hebrew and safe to show."""

    def __init__(self, message, code="bad_type", status=400):
        super().__init__(message)
        self.code, self.status = code, status


def classify_upload(filename, mimetype):
    """-> (kind, gemini_mime). Checks the extension AND the browser mimetype."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    if ext not in FORMATS:
        raise InputError("סוג קובץ לא נתמך. אפשר להעלות הקלטה (mp3, m4a, wav, mp4) או תמליל (txt, vtt).")
    kind, gemini_mime, allowed = FORMATS[ext]
    mime = (mimetype or "").split(";")[0].strip().lower()
    if mime not in allowed and mime not in GENERIC_MIMES:
        raise InputError("סוג הקובץ לא תואם לסיומת שלו.")
    return kind, gemini_mime


def size_limit_message(kind):
    mb = (MAX_RECORDING_BYTES if kind == "recording" else MAX_TRANSCRIPT_BYTES) // (1024 * 1024)
    what = "ההקלטה" if kind == "recording" else "קובץ התמליל"
    return f"{what} גדול/ה מדי (עד {mb}MB)."


def decode_transcript(data: bytes) -> str:
    """UTF-8 text; a .vtt (or text starting with WEBVTT) is cleaned of timestamps."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InputError("קובץ התמליל צריך להיות בקידוד UTF-8.", "bad_encoding") from None
    if text.lstrip().startswith("WEBVTT"):
        text = clean_vtt(text)
    if not text.strip():
        raise InputError("קובץ התמליל ריק.", "empty")
    return text


def clean_vtt(text: str) -> str:
    """Keep only the spoken lines of a WebVTT file (no header, cue numbers, times, notes, tags)."""
    out, skip_block = [], False
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            skip_block = False
            continue
        if skip_block or line.startswith("WEBVTT") or line.isdigit() or "-->" in line:
            continue
        if line.startswith(("NOTE", "STYLE", "REGION")):
            skip_block = True
            continue
        line = re.sub(r"<[^>]*>", "", line).strip()
        if line:
            out.append(line)
    return "\n".join(out)


def build_prompt(signals=()) -> str:
    keys = ", ".join(k for k, _ in SECTIONS)
    p = (
        "אתה עוזר הוראה. סכם את ההרצאה שבמקור (הקלטה או תמליל) בעברית.\n"
        f"החזר JSON בלבד עם המפתחות: {keys}. כל ערך הוא רשימה של מחרוזות קצרות.\n"
        "topics = נושאים מרכזיים; key_concepts = מושגי מפתח; student_questions = שאלות שסטודנטים שאלו; "
        "unclear_points = נקודות שנראו לא ברורות; pacing = הערה קצרה על קצב ההרצאה; "
        "action_items = משימות/מטלות להמשך; teaching_feedback = משוב קצר למרצה על ההוראה.\n"
        f"כללים: אם המידע לא נמצא במקור כתוב בדיוק \"{NOT_IN_SOURCE}\" - לעולם אל תמציא. "
        "אל תכתוב שמות של אנשים: כתוב \"סטודנט/ית\" או \"המרצה\".\n"
    )
    extra = [s.strip() for s in signals if s and s.strip()]
    if extra:
        p += "אותות נוספים מההרצאה (מהמערכת, לא מהמקור):\n" + "\n".join("- " + s for s in extra) + "\n"
    return p


def normalize(data) -> dict:
    """Every section -> non-empty list of strings; missing/empty -> [NOT_IN_SOURCE]."""
    data = data if isinstance(data, dict) else {}
    out = {}
    for key, _ in SECTIONS:
        v = data.get(key)
        items = v if isinstance(v, list) else [v]
        items = [str(x).strip() for x in items if x is not None and str(x).strip()]
        out[key] = items or [NOT_IN_SOURCE]
    return out


def to_markdown(summary: dict, title="") -> str:
    lines = [f"# סיכום הרצאה{' - ' + title if title else ''}", ""]
    for key, heading in SECTIONS:
        lines.append(f"## {heading}")
        lines += [f"- {x}" for x in summary.get(key) or [NOT_IN_SOURCE]]
        lines.append("")
    return "\n".join(lines)


class LectureSummarizer:
    """Gemini summarizer: transcript -> text prompt; recording -> Files API upload."""

    def __init__(self, post=requests.post, get=requests.get, delete=requests.delete, settings=None,
                 sleep=time.sleep, poll_timeout=300, timeout=300):
        self.post, self.get, self.delete, self.settings = post, get, delete, settings
        self.sleep, self.poll_timeout, self.timeout = sleep, poll_timeout, timeout

    def _settings(self):
        return self.settings or llm.gemini_settings()

    def _generate(self, parts):
        return normalize(llm.generate_json(parts, timeout=self.timeout, post=self.post,
                                           settings=self._settings()))

    def summarize_transcript(self, text, signals=()):
        return self._generate([{"text": build_prompt(signals) + "\nהתמליל:\n" + text}])

    def summarize_recording(self, data: bytes, mime, display_name="lecture", signals=()):
        key = self._settings()[0]
        if not key:
            raise LLMError("GEMINI_API_KEY חסר ב-.env")
        f = None
        try:
            f = self._upload(data, mime, display_name, key)
            f = self._wait_active(f, key)
            parts = [{"file_data": {"mime_type": mime, "file_uri": f["uri"]}}, {"text": build_prompt(signals)}]
            return self._generate(parts)
        finally:
            if f and f.get("name"):
                self._delete(f["name"], key)

    # ---- Gemini Files API ----
    def _call(self, fn, key, *args, **kw):
        try:
            r = fn(*args, **kw)
        except requests.RequestException as e:
            raise LLMError(f"Gemini לא זמין: {type(e).__name__}") from None
        if r.status_code != 200:
            raise LLMError(f"Gemini Files error {r.status_code}: {(r.text or '')[:200].replace(key, '***')}")
        return r

    def _upload(self, data, mime, display_name, key):
        r = self._call(self.post, key, FILES_UPLOAD, params={"key": key}, timeout=60, headers={
            "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(len(data)),
            "X-Goog-Upload-Header-Content-Type": mime, "Content-Type": "application/json"},
            json={"file": {"display_name": display_name[:100]}})
        url = r.headers.get("X-Goog-Upload-URL") or r.headers.get("x-goog-upload-url")
        if not url:
            raise LLMError("Gemini לא החזיר כתובת העלאה")
        r = self._call(self.post, key, url, data=data, timeout=self.timeout, headers={
            "Content-Length": str(len(data)), "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize", "Content-Type": mime})
        try:
            return r.json()["file"]
        except (KeyError, ValueError):
            raise LLMError("Gemini לא החזיר פרטי קובץ") from None

    def _wait_active(self, f, key):
        deadline = time.monotonic() + self.poll_timeout
        while True:
            r = self._call(self.get, key, FILES_API + f["name"], params={"key": key}, timeout=30)
            try:
                f = {**f, **r.json()}
            except ValueError:
                raise LLMError("Gemini החזיר תשובה לא תקינה") from None
            state = f.get("state")
            if state == "ACTIVE":
                return f
            if state == "FAILED":
                raise LLMError("Gemini לא הצליח לעבד את ההקלטה")
            if time.monotonic() >= deadline:
                raise LLMError("עיבוד ההקלטה ב-Gemini לקח יותר מדי זמן")
            self.sleep(2)

    def _delete(self, name, key):
        try:
            self.delete(FILES_API + name, params={"key": key}, timeout=30)
        except requests.RequestException:
            pass  # Gemini also auto-deletes uploaded files after 48 hours


class SummaryStore:
    """Table summary_results: only the summary JSON + source type + time + duration."""

    def __init__(self, db_path):
        self.db_path, self.lock = db_path, threading.Lock()
        with self.lock, closing(self._con()) as con, con:
            con.execute("""CREATE TABLE IF NOT EXISTS summary_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, source_type TEXT NOT NULL,
                created_at TEXT NOT NULL, duration_seconds REAL NOT NULL, summary_json TEXT NOT NULL)""")

    def _con(self):
        return sqlite3.connect(self.db_path, timeout=10)

    def save(self, sid, source_type, summary, duration):
        created = datetime.now().isoformat(timespec="seconds")
        with self.lock, closing(self._con()) as con, con:
            con.execute("INSERT INTO summary_results (session_id, source_type, created_at, duration_seconds,"
                        " summary_json) VALUES (?,?,?,?,?)",
                        (sid, source_type, created, round(duration, 1), json.dumps(summary, ensure_ascii=False)))
        return created

    def latest(self, sid):
        with self.lock, closing(self._con()) as con, con:
            row = con.execute("SELECT source_type, created_at, duration_seconds, summary_json FROM summary_results"
                              " WHERE session_id=? ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
        if not row:
            return None
        return {"source_type": row[0], "created_at": row[1], "duration_seconds": row[2],
                "summary": normalize(json.loads(row[3]))}
