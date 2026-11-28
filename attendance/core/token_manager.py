"""Dynamic QR tokens (TOTP-style).

The token is never stored. It is derived from a server secret, the session id
and the current time window, so the server can re-compute and verify it.
"""
import hashlib
import hmac
import time

QR_PREFIX = "ATT"  # QR payload is plain text (not a URL), so phone cameras won't open it


class TokenManager:
    def __init__(self, secret: str, period_seconds: int = 10, clock=time.time):
        if not secret:
            raise ValueError("secret must not be empty")
        self._secret = secret.encode()
        self.period = period_seconds
        self._clock = clock

    def _window(self, offset: int = 0) -> int:
        return int(self._clock() // self.period) + offset

    def _token_for(self, session_id: str, window: int) -> str:
        msg = f"{session_id}:{window}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()[:12]

    def current_token(self, session_id: str) -> str:
        return self._token_for(session_id, self._window())

    def seconds_left(self) -> float:
        return self.period - (self._clock() % self.period)

    def qr_payload(self, session_id: str) -> str:
        return f"{QR_PREFIX}:{session_id}:{self.current_token(session_id)}"

    def is_valid(self, session_id: str, token: str) -> bool:
        """Accept the current window and the previous one (grace window)."""
        for offset in (0, -1):
            expected = self._token_for(session_id, self._window(offset))
            if hmac.compare_digest(expected, token or ""):
                return True
        return False

    @staticmethod
    def parse_payload(payload: str):
        """'ATT:<session>:<token>' -> (session, token), or None if malformed."""
        parts = (payload or "").strip().split(":")
        if len(parts) != 3 or parts[0] != QR_PREFIX:
            return None
        return parts[1], parts[2]
