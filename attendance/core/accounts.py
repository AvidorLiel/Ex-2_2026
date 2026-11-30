"""User accounts (feature/accounts): students and lecturers with an email + password.

UserRepository - persists users (own table in the same SQLite file); passwords are stored only as
                 a salted hash (werkzeug.security, no new dependency).
LoginThrottle  - 5 failed logins for the same email from the same IP -> blocked for 60 s
                 (password guessing). In memory: a restart clears it, which is fine for a lockout.
Ideas (roles, role dashboards, RBAC) credited to Sagi Azuz's platform prototype - no code reused.
"""
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from werkzeug.security import check_password_hash, generate_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student', 'lecturer')),
    created_at TEXT NOT NULL
);
"""
ROLES = ("student", "lecturer")
MIN_PASSWORD, MAX_PASSWORD = 8, 128
# Very common passwords (threat T16 "weak passwords"); compared case-insensitively.
COMMON_PASSWORDS = frozenset("""12345678 123456789 1234567890 11111111 00000000 87654321 password password1
password123 passw0rd qwerty123 qwertyui qwerty12 1q2w3e4r abcd1234 abc12345 a1b2c3d4 iloveyou iloveyou1
admin123 welcome1 letmein1 sunshine1 princess1 football1 monkey123 dragon123 baseball1 trustno1 zaq12wsx
qazwsx123 asdf1234 1qaz2wsx superman1 master123 shalom123 israel123 12341234 11223344""".split())


def password_error(password, email="") -> "str | None":
    """The first broken password rule as a Hebrew message, or None. Same rules live in register.html."""
    pw = password or ""
    if len(pw) < MIN_PASSWORD:
        return f"הסיסמה קצרה מדי – לפחות {MIN_PASSWORD} תווים"
    if len(pw) > MAX_PASSWORD:
        return f"הסיסמה ארוכה מדי – עד {MAX_PASSWORD} תווים"
    if not any(ch.isalpha() for ch in pw):
        return "הסיסמה צריכה לכלול לפחות אות אחת"
    if not any(ch.isdigit() for ch in pw):
        return "הסיסמה צריכה לכלול לפחות ספרה אחת"
    if pw.lower() in COMMON_PASSWORDS:
        return "הסיסמה הזו נפוצה מדי. בחרו סיסמה אחרת."
    local = normalize_email(email).split("@")[0]
    if len(local) >= 3 and local in pw.lower():
        return "הסיסמה לא יכולה להכיל את כתובת המייל"
    return None
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_ATTEMPTS, BLOCK_SECONDS = 5, 60


class AccountError(Exception):
    """A rule was broken; `field` is the form field the message is shown under."""

    def __init__(self, code, message, field=None, status=400):
        super().__init__(message)
        self.code, self.message, self.field, self.status = code, message, field, status


@dataclass
class User:
    id: str
    full_name: str
    email: str
    role: str
    created_at: str

    def public(self) -> dict:          # never the password hash
        return {"id": self.id, "full_name": self.full_name, "email": self.email, "role": self.role}


def normalize_email(email) -> str:
    return (email or "").strip().lower()


class UserRepository:
    def __init__(self, db_path: str):
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    @staticmethod
    def _user(r) -> Optional[User]:
        return User(r["id"], r["full_name"], r["email"], r["role"], r["created_at"]) if r else None

    def create(self, full_name, email, password, role) -> User:
        name = " ".join((full_name or "").split())
        email = normalize_email(email)
        if len(name) < 2 or len(name) > 80:
            raise AccountError("bad_name", "יש להזין שם מלא (2–80 תווים)", "full_name")
        if not EMAIL_RE.match(email) or len(email) > 120:
            raise AccountError("bad_email", "כתובת המייל לא תקינה", "email")
        problem = password_error(password, email)
        if problem:
            raise AccountError("weak_password", problem, "password")
        if role not in ROLES:
            raise AccountError("bad_role", "יש לבחור סטודנט/ית או מרצה", "role")
        if self.by_email(email):
            raise AccountError("email_taken", "כבר יש חשבון עם המייל הזה. אפשר להתחבר.", "email", 409)
        u = User(secrets.token_hex(6), name, email, role, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        with self._lock, self._conn:
            self._conn.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",
                               (u.id, u.full_name, u.email, generate_password_hash(password), u.role, u.created_at))
        return u

    def get(self, uid) -> Optional[User]:
        return self._user(self._conn.execute("SELECT * FROM users WHERE id=?", (uid or "",)).fetchone())

    def by_email(self, email) -> Optional[User]:
        return self._user(self._conn.execute("SELECT * FROM users WHERE email=?",
                                             (normalize_email(email),)).fetchone())

    def check(self, email, password) -> User:
        """The user if the password is right. Unknown email and wrong password are different
        messages on purpose (the client asked for "להירשם?"); lockout limits guessing."""
        r = self._conn.execute("SELECT * FROM users WHERE email=?", (normalize_email(email),)).fetchone()
        if not r:
            raise AccountError("no_account", "אין חשבון עם המייל הזה. להירשם?", "email", 404)
        if not check_password_hash(r["password_hash"], password or ""):
            raise AccountError("wrong_password", "סיסמה שגויה", "password", 401)
        return self._user(r)


class LoginThrottle:
    """Failed logins per (email, IP): after 5 within the window the pair is blocked for 60 s."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._fails = {}
        self._lock = threading.Lock()

    def _key(self, email, ip):
        return normalize_email(email), ip or ""

    def fail(self, email, ip) -> None:
        now = self._clock()
        with self._lock:
            k = self._key(email, ip)
            self._fails[k] = [t for t in self._fails.get(k, []) if now - t < BLOCK_SECONDS] + [now]

    def blocked_for(self, email, ip) -> int:
        """Seconds left of the block (0 = not blocked)."""
        now = self._clock()
        with self._lock:
            recent = [t for t in self._fails.get(self._key(email, ip), []) if now - t < BLOCK_SECONDS]
            if len(recent) < MAX_ATTEMPTS:
                return 0
            return max(1, int(round(BLOCK_SECONDS - (now - recent[MAX_ATTEMPTS - 1]))))

    def reset(self, email, ip) -> None:
        with self._lock:
            self._fails.pop(self._key(email, ip), None)
