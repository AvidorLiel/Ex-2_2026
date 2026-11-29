"""Class roster: the list of student names (no ID numbers)."""
import csv
from pathlib import Path


class Roster:
    """The list of students allowed to check in to the course.

    Single responsibility: answer "is this a student of the course?".
    Used by app.py (/api/roster for the name picker, /api/attend for validation) and by
    ReportGenerator (to list absent students too). Privacy: names only, no ID numbers;
    the real file is git-ignored.
    """

    def __init__(self, names):
        """names: any iterable of strings. Whitespace is normalised, blanks and
        duplicates are dropped, the original order is kept."""
        # keep order, drop blanks and duplicates
        seen, clean = set(), []
        for n in names:
            n = " ".join(str(n).split())
            if n and n not in seen:
                seen.add(n)
                clean.append(n)
        self.names = clean

    @classmethod
    def from_csv(cls, path) -> "Roster":
        """Load names from a CSV with a 'name' column (or the first column if there is
        no header). A missing or empty file returns an empty Roster - never raises."""
        path = Path(path)
        if not path.exists():
            return cls([])
        # utf-8-sig: Excel saves CSV with a BOM; this strips it so Hebrew names match.
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        if not rows:
            return cls([])
        header = [h.strip().lower() for h in rows[0]]
        col = header.index("name") if "name" in header else 0
        start = 1 if "name" in header else 0
        return cls(r[col] for r in rows[start:] if len(r) > col)

    def is_empty(self) -> bool:
        """True if no roster was loaded (then any name is accepted)."""
        return not self.names

    def contains(self, name: str) -> bool:
        """True if the (whitespace-normalised) name is in the roster, or the roster is empty."""
        # an empty roster means "free text names allowed"
        return self.is_empty() or " ".join(name.split()) in self.names
