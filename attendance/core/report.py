"""Builds the lecturer's Excel report (the main deliverable of the feature).

Three sheets, each answering one question of the lecturer:
- Summary (סיכום):     "Can I trust today's attendance?" - scans vs headcount, trust status.
- Attendance (נוכחות): "Who was here?" - every student of the roster, present / absent.
- Flags (התראות):      "Who tried to cheat?" - suspicious check-in attempts.
"""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .sheet import HEADERS, AttendanceSheet
from .trust import GREEN, RED, UNKNOWN, YELLOW

# Same traffic-light colours as the lecturer screen, so the meaning is recognised at a glance.
FILL = {
    GREEN: PatternFill("solid", fgColor="C6EFCE"),
    YELLOW: PatternFill("solid", fgColor="FFEB9C"),
    RED: PatternFill("solid", fgColor="FFC7CE"),
    UNKNOWN: PatternFill("solid", fgColor="E7E6E6"),
}
LEVEL_HE = {GREEN: "תקין", YELLOW: "יש נוכחים שלא סרקו", RED: "חשד לזיוף נוכחות", UNKNOWN: "לא נבדק (אין תמונה)"}
HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF")
PRESENT_FILL = PatternFill("solid", fgColor="C6EFCE")
ABSENT_FILL = PatternFill("solid", fgColor="F2F2F2")


class ReportGenerator:
    """Turns the data of one lecture into an .xlsx file (Hebrew, right-to-left).

    Single responsibility: presentation of the result as Excel. It receives ready
    objects (session, registrations, flags, roster, trust result) and does not read the
    database itself, so it can be tested without a server. Used by app.py
    (/api/sessions/<sid>/report.xlsx).
    """

    def build(self, session, registrations, flags, roster, trust, extra_sheets=(), events=()) -> bytes:
        """Return the workbook as bytes (sent directly as a download, never saved to disk).
        extra_sheets: (title, headers, rows) from the features (comments, polls, ...).
        events: close / reopen events (times shown in the summary)."""
        wb = Workbook()
        self._summary(wb.active, session, registrations, flags, roster, trust, events)
        self._attendance(wb.create_sheet("נוכחות"), registrations, roster)
        self._flags(wb.create_sheet("התראות"), flags)
        for title, headers, rows in extra_sheets:
            self._extra(wb.create_sheet(title[:31]), headers, rows)
        for ws in wb.worksheets:  # print each sheet on one page width
            ws.sheet_properties.pageSetUpPr.fitToPage = True
            ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    # ---------- sheets ----------
    def _summary(self, ws, session, registrations, flags, roster, trust, events=()):
        # Sheet 1 - the verdict: numbers, tolerance, trust score and coloured status row.
        ws.title = "סיכום"
        ws.sheet_view.rightToLeft = True
        ws["A1"] = "דוח נוכחות"
        ws["A1"].font = Font(bold=True, size=16)
        rows = [
            ("קורס / הרצאה", session.course),
            ("מזהה הרצאה", session.id),
            ("נפתחה ב-", session.created_at),
            ("סטודנטים ברשימת הקורס", len(roster.names) if not roster.is_empty() else "—"),
            ("סריקות QR", trust.scans),
            ("ספירת ראשים מהתמונה", trust.headcount if trust.headcount is not None else "—"),
            ("שיטת הספירה", session.headcount_method or "—"),
            ("טולרנס", f"±{trust.tolerance}" if trust.headcount is not None else "—"),
            ("ציון אמון (0-100)", trust.score if trust.score is not None else "—"),
            ("סטטוס", LEVEL_HE[trust.level]),
            ("הסבר", trust.message),
            ("התראות חשודות", len(flags)),
        ]
        closes = [e.created_at for e in events if e.kind == "close"]
        reopens = [e.created_at for e in events if e.kind == "reopen"]
        at = [r[0] for r in rows].index("נפתחה ב-") + 1    # FR-17: right after "opened at"
        times = [("רישום נסגר ב-", ", ".join(closes))] if closes else []
        if reopens:
            times.append(("רישום נפתח מחדש ב-", ", ".join(reopens)))
        rows[at:at] = times
        if trust.hint:  # RED: the photo may have missed people -> suggest a retake
            rows.insert(rows.index(("הסבר", trust.message)) + 1, ("המלצה", trust.hint))
        for i, (k, v) in enumerate(rows, start=3):
            ws.cell(row=i, column=1, value=k).font = Font(bold=True)
            ws.cell(row=i, column=2, value=v)
        status_row = 3 + [r[0] for r in rows].index("סטטוס")
        for col in (1, 2):
            ws.cell(row=status_row, column=col).fill = FILL[trust.level]
        ws.column_dimensions["A"].width = 26
        ws.column_dimensions["B"].width = 70
        for r in range(3, 3 + len(rows)):
            ws.cell(row=r, column=2).alignment = Alignment(wrap_text=True, vertical="top", horizontal="right")

    def _attendance(self, ws, registrations, roster):
        # Sheet 2 - one row per student: the whole roster (so absent students appear too),
        # then any checked-in name that is not in the roster, marked with a note.
        ws.sheet_view.rightToLeft = True
        # Same rows as the online spreadsheet (FR-15): built once, in AttendanceSheet.
        self._header(ws, list(HEADERS))
        row = 2
        for r in AttendanceSheet().rows(roster, registrations):
            for c, v in enumerate([r.number, r.name, r.status, r.time, r.note], start=1):
                cell = ws.cell(row=row, column=c, value=v)
                cell.fill = PRESENT_FILL if r.present else ABSENT_FILL
            row += 1
        self._widths(ws, [6, 30, 12, 22, 22])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:E{max(row - 1, 1)}"

    def _flags(self, ws, flags):
        # Sheet 3 - the evidence: every rejected suspicious attempt (device reuse, name
        # from a second device), so the lecturer can follow up with the students.
        ws.sheet_view.rightToLeft = True
        self._header(ws, ["זמן", "סוג", "פירוט"])
        for r, f in enumerate(flags, start=2):
            for c, v in enumerate([f.created_at, f.kind, f.detail], start=1):
                ws.cell(row=r, column=c, value=v).fill = FILL[RED]
        if not flags:
            ws.cell(row=2, column=1, value="אין התראות ✔")
        self._widths(ws, [22, 26, 70])

    def _extra(self, ws, headers, rows):
        # A feature's sheet: header row + data rows. Text that starts like a formula gets a
        # leading ' (user text must never run as an Excel formula).
        ws.sheet_view.rightToLeft = True
        self._header(ws, headers)
        for r, row in enumerate(rows, start=2):
            for c, v in enumerate(row, start=1):
                if isinstance(v, str) and v.startswith(("=", "+", "-", "@")):
                    v = "'" + v
                ws.cell(row=r, column=c, value=v)
        self._widths(ws, [24] * len(headers))
        ws.freeze_panes = "A2"

    # ---------- helpers ----------
    @staticmethod
    def _header(ws, titles):
        for c, t in enumerate(titles, start=1):
            cell = ws.cell(row=1, column=c, value=t)
            cell.fill, cell.font = HEADER_FILL, HEADER_FONT

    @staticmethod
    def _widths(ws, widths):
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
