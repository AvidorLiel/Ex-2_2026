"""Class roster: the list of student names (no ID numbers)."""
import csv
from pathlib import Path


class Roster:
    def __init__(self, names):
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
        path = Path(path)
        if not path.exists():
            return cls([])
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        if not rows:
            return cls([])
        header = [h.strip().lower() for h in rows[0]]
        col = header.index("name") if "name" in header else 0
        start = 1 if "name" in header else 0
        return cls(r[col] for r in rows[start:] if len(r) > col)

    def is_empty(self) -> bool:
        return not self.names

    def contains(self, name: str) -> bool:
        # an empty roster means "free text names allowed"
        return self.is_empty() or " ".join(name.split()) in self.names
