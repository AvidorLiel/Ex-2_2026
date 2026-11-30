"""Name search rules for the student's name picker (scan page).

The browser uses static/name_match.js. This module is the SAME algorithm in Python so it
can be unit-tested (no JavaScript runtime is needed for the tests);
tests/test_name_picker.py checks that both files use the same constants.

Rules:
- normalize: lower-case, remove punctuation , . ' " ׳ ״ ; a hyphen becomes a space;
  collapse spaces; trim.
- match: every word of the query must appear somewhere in the name (spaces ignored),
  so "כהן", "נועה כה" and "כהן נועה" all find "נועה כהן", and "בן דוד" finds "בן-דוד".
- at most MAX_RESULTS names are shown; `more` tells the page to say "keep typing".

The server never relies on this: /api/attend checks the exact roster name (Roster.contains).
"""
import re

REMOVE_CHARS = ",.'\"׳״"
HYPHEN = "-"
MAX_RESULTS = 8


def normalize_name(text: str) -> str:
    """Normalize a name or a query for comparison (see module docstring)."""
    s = (text or "").lower()
    s = "".join(ch for ch in s if ch not in REMOVE_CHARS)
    s = s.replace(HYPHEN, " ")
    return re.sub(r"\s+", " ", s).strip()


def match_names(roster, query, limit: int = MAX_RESULTS):
    """Return (names to show, more) for a query. Empty query -> ([], False)."""
    words = normalize_name(query).split()
    if not words:
        return [], False
    found = [n for n in roster
             if all(w in normalize_name(n).replace(" ", "") for w in words)]
    return found[:limit], len(found) > limit
