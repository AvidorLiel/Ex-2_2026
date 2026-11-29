"""Dynamic QR tokens (TOTP-style).

The token is never stored. It is derived from a server secret, the session id
and the current time window, so the server can re-compute and verify it.

Design idea: this is the same idea as the 6-digit codes of authenticator apps
(TOTP). Because the token is a pure function of (secret, session, time window),
there is no token table, no cleanup job and nothing to leak from the database.
"""
import hashlib
import hmac
import time

# The QR payload is plain text ("ATT:<session>:<token>"), NOT a URL. A normal phone
# camera app therefore does not open a link; only our scanner page understands it,
# and it sends the code together with the student's name and device id.
QR_PREFIX = "ATT"


class TokenManager:
    """Creates and verifies the short-lived attendance codes shown on the projector.

    Single responsibility: "is this code valid for this lecture right now?".
    Used by app.py: /api/sessions/<sid>/qr (create) and /api/attend (verify).
    The clock is injected (dependency injection) so tests can move time forward
    without sleeping.
    """

    def __init__(self, secret: str, period_seconds: int = 10, clock=time.time):
        """secret: server secret (SECRET_KEY); period_seconds: how often the QR changes;
        clock: function returning the current time in seconds (replaceable in tests).
        Raises ValueError if the secret is empty (tokens would then be guessable)."""
        if not secret:
            raise ValueError("secret must not be empty")
        self._secret = secret.encode()
        self.period = period_seconds
        self._clock = clock

    def _window(self, offset: int = 0) -> int:
        # Time is cut into numbered windows of `period` seconds; all phones scanning
        # in the same window get the same token.
        return int(self._clock() // self.period) + offset

    def _token_for(self, session_id: str, window: int) -> str:
        # HMAC = keyed hash: without the server secret nobody can compute the next code,
        # even if they saw all previous codes. The session id is inside the message, so a
        # code of one lecture is useless for another lecture.
        msg = f"{session_id}:{window}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()[:12]

    def current_token(self, session_id: str) -> str:
        """Return the token for the current time window of this lecture."""
        return self._token_for(session_id, self._window())

    def seconds_left(self) -> float:
        """Seconds until the QR changes (drives the progress bar on the projector)."""
        return self.period - (self._clock() % self.period)

    def qr_payload(self, session_id: str) -> str:
        """Return the text to encode in the QR: 'ATT:<session>:<token>'."""
        return f"{QR_PREFIX}:{session_id}:{self.current_token(session_id)}"

    def is_valid(self, session_id: str, token: str) -> bool:
        """Accept the current window and the previous one (grace window).

        Returns True if `token` matches the current or previous window, else False.
        """
        # Grace window: a student may scan at second 9.9 and the request reaches the
        # server after the code changed (slow phone / slow Wi-Fi). Accepting the previous
        # window keeps the real lifetime of a code between 10 and 20 seconds - still too
        # short to send a photo of the QR to a friend at home and use it.
        for offset in (0, -1):
            expected = self._token_for(session_id, self._window(offset))
            # compare_digest takes the same time whether the first or the last character
            # differs, so an attacker cannot guess the token character by character
            # from response times (timing attack).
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
