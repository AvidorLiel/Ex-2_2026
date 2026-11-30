"""Compares QR check-ins with the photo headcount."""
import math
from dataclasses import dataclass
from typing import Optional

GREEN, YELLOW, RED, UNKNOWN = "GREEN", "YELLOW", "RED", "UNKNOWN"

# RED can also mean the photo missed people (real finding: Gemini once undercounted an
# honest class by 7 - docs/headcount-results.md §7), so with RED we suggest a retake.
RETAKE_HINT = "ייתכן שהספירה מהתמונה חסרה – מומלץ לצלם שוב מזווית שרואים את כל השורות"


@dataclass
class TrustResult:
    """Value object with the verdict of one comparison (shown on screen and in the report)."""
    level: str            # GREEN / YELLOW / RED / UNKNOWN
    score: Optional[int]  # 0-100, how well scans and headcount agree
    scans: int
    headcount: Optional[int]
    tolerance: int
    message: str
    hint: str = ""        # extra advice for the lecturer (only with RED)


class TrustEvaluator:
    """Asymmetric check:
    more scans than heads  -> RED (possible fake check-ins)
    fewer scans than heads -> YELLOW (people present who didn't scan)
    within tolerance       -> GREEN (normal counting noise)

    Single responsibility: the business rule "can the lecturer trust this attendance?".
    It knows nothing about HTTP, SQLite or Excel - it only gets two numbers - so it is
    trivial to unit-test. Used by app.py (/status, report) and by ReportGenerator.

    Why asymmetric: more check-ins than people in the room means someone checked in
    for an absent friend - that is the fraud we want to catch, so it is RED. Fewer
    check-ins than people only means some students did not bother to scan; nobody is
    gaining attendance unfairly, so it is only a YELLOW warning.
    """

    def __init__(self, min_tolerance: int = 2, tolerance_ratio: float = 0.10):
        """min_tolerance: allowed difference for small classes; tolerance_ratio: share of
        the headcount allowed for big classes (both configurable, defaults 2 and 10%)."""
        self.min_tolerance = min_tolerance
        self.tolerance_ratio = tolerance_ratio

    def tolerance_for(self, headcount: int) -> int:
        """Return the allowed difference: max(2, 10% of headcount, rounded up).

        Why: the photo count is never perfect (a hidden head, the lecturer in the
        picture, a student who stepped out). In a small class 10% would be 0-1 people,
        too strict, so at least 2. In a big class a fixed 2 would be too strict, so the
        tolerance grows with the class (80 people -> 8).
        """
        return max(self.min_tolerance, math.ceil(headcount * self.tolerance_ratio))

    def evaluate(self, scans: int, headcount: Optional[int]) -> TrustResult:
        """Compare number of check-ins with the headcount and return a TrustResult.

        headcount=None (no photo yet) -> level UNKNOWN. Never raises.
        """
        if headcount is None:
            return TrustResult(UNKNOWN, None, scans, None, 0,
                               "עדיין אין צילום כיתה - העלו תמונה כדי לאמת את הנוכחות.")
        tol = self.tolerance_for(headcount)
        biggest = max(scans, headcount)
        # Score = smaller/bigger * 100: 100 when the numbers are equal, lower as they drift apart.
        score = 100 if biggest == 0 else round(100 * min(scans, headcount) / biggest)
        diff = scans - headcount
        if diff > tol:
            return TrustResult(RED, score, scans, headcount, tol,
                               f"יש {diff} סריקות יותר מאנשים בתמונה - חשד לרישום של נעדרים.",
                               RETAKE_HINT)
        if -diff > tol:
            return TrustResult(YELLOW, score, scans, headcount, tol,
                               f"יש {-diff} אנשים בתמונה יותר מסריקות - חלק מהנוכחים לא סרקו.")
        return TrustResult(GREEN, score, scans, headcount, tol,
                           f"הסריקות תואמות לספירה (הפרש {abs(diff)}, בתוך טולרנס ±{tol}).")
