"""The attendance table of one lecture: who was here (FR-15 online spreadsheet, FR-14 Excel)."""
import csv
import io
from dataclasses import dataclass

PRESENT, ABSENT = "נוכח/ת", "נעדר/ת"
NOT_IN_ROSTER = "לא ברשימת הקורס"
HEADERS = ["#", "שם הסטודנט", "סטטוס", "שעת סריקה", "הערה"]
AFTER_CLOSE = "נרשם אחרי סגירה"      # checked in after the lecturer reopened registration
FORMULA_START = ("=", "+", "-", "@")


@dataclass
class SheetRow:
    """One student line of the table."""
    number: int
    name: str
    present: bool
    time: str   # check-in time, "" when absent
    note: str   # NOT_IN_ROSTER (not in the course list) and/or AFTER_CLOSE (after a reopen)

    @property
    def status(self) -> str:
        return PRESENT if self.present else ABSENT


class AttendanceSheet:
    """Builds the attendance table from the roster and the check-ins.

    Single responsibility: the table itself (rows, counts, CSV). Used by the online
    spreadsheet page (/api/sessions/<sid>/sheet, sheet.csv) and by ReportGenerator for the
    Excel "Attendance" sheet, so both always show the same rows. No HTTP, no SQL.
    """

    def rows(self, roster, registrations) -> list:
        """Whole roster in its order (absent students too), then checked-in names that are
        not in the roster (marked, unless there is no roster file at all)."""
        by_name = {r.student_name: r for r in registrations}
        extra = [n for n in by_name if n not in roster.names]
        out = []
        for i, name in enumerate(list(roster.names) + extra, start=1):
            reg = by_name.get(name)
            notes = [NOT_IN_ROSTER] if name in extra and not roster.is_empty() else []
            if reg is not None and getattr(reg, "after_close", False):
                notes.append(AFTER_CLOSE)
            note = " · ".join(notes)
            out.append(SheetRow(i, name, reg is not None, reg.created_at if reg else "", note))
        return out

    @staticmethod
    def summary(rows) -> dict:
        present = sum(r.present for r in rows)
        return {"total": len(rows), "present": present, "absent": len(rows) - present}

    def to_csv(self, rows) -> bytes:
        """CSV with a UTF-8 BOM (Excel shows Hebrew correctly; Google Sheets imports it).
        A cell that starts like a formula gets a leading ' so it is shown as text only
        (names can be typed by students when there is no roster: CSV injection)."""
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(HEADERS)
        for r in rows:
            w.writerow([r.number, self._safe(r.name), r.status, r.time, r.note])
        return ("﻿" + buf.getvalue()).encode("utf-8")

    @staticmethod
    def _safe(text: str) -> str:
        return "'" + text if text.startswith(FORMULA_START) else text
