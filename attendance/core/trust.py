"""Compares QR check-ins with the photo headcount."""
import math
from dataclasses import dataclass
from typing import Optional

GREEN, YELLOW, RED, UNKNOWN = "GREEN", "YELLOW", "RED", "UNKNOWN"


@dataclass
class TrustResult:
    level: str            # GREEN / YELLOW / RED / UNKNOWN
    score: Optional[int]  # 0-100, how well scans and headcount agree
    scans: int
    headcount: Optional[int]
    tolerance: int
    message: str


class TrustEvaluator:
    """Asymmetric check:
    more scans than heads  -> RED (possible fake check-ins)
    fewer scans than heads -> YELLOW (people present who didn't scan)
    within tolerance       -> GREEN (normal counting noise)
    """

    def __init__(self, min_tolerance: int = 2, tolerance_ratio: float = 0.10):
        self.min_tolerance = min_tolerance
        self.tolerance_ratio = tolerance_ratio

    def tolerance_for(self, headcount: int) -> int:
        return max(self.min_tolerance, math.ceil(headcount * self.tolerance_ratio))

    def evaluate(self, scans: int, headcount: Optional[int]) -> TrustResult:
        if headcount is None:
            return TrustResult(UNKNOWN, None, scans, None, 0,
                               "עדיין אין צילום כיתה - העלו תמונה כדי לאמת את הנוכחות.")
        tol = self.tolerance_for(headcount)
        biggest = max(scans, headcount)
        score = 100 if biggest == 0 else round(100 * min(scans, headcount) / biggest)
        diff = scans - headcount
        if diff > tol:
            return TrustResult(RED, score, scans, headcount, tol,
                               f"יש {diff} סריקות יותר מאנשים בתמונה - חשד לרישום של נעדרים.")
        if -diff > tol:
            return TrustResult(YELLOW, score, scans, headcount, tol,
                               f"יש {-diff} אנשים בתמונה יותר מסריקות - חלק מהנוכחים לא סרקו.")
        return TrustResult(GREEN, score, scans, headcount, tol,
                           f"הסריקות תואמות לספירה (הפרש {abs(diff)}, בתוך טולרנס ±{tol}).")
