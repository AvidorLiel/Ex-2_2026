# Use Cases: Smart Classroom Tools

**Related:** [SoW](SoW.md) · [SRS](SRS.md) · [Components](components.md) · implementation in [`attendance/`](../attendance/)

UC-1..UC-7 describe Feature 1 (attendance) as it is implemented in `attendance/`. Messages shown to users are quoted from the code (Hebrew, with an English gloss). UC-8..UC-11 describe features 2–5, which are **designed, not implemented**.

## Overview

| UC | Title | Primary actor | Status | Related FR |
|---|---|---|---|---|
| UC-1 | Open a lecture | Lecturer | Implemented | FR-1 |
| UC-2 | Project the rotating QR | Lecturer (projector page) | Implemented | FR-2, FR-3, FR-8, FR-13 |
| UC-3 | Check in | Student | Implemented | FR-3..FR-7 |
| UC-4 | Monitor live attendance | Lecturer | Implemented | FR-8, FR-9, FR-12 |
| UC-5 | Verify with a photo headcount | Lecturer | Implemented | FR-10, FR-11, FR-12 |
| UC-6 | Close registration | Lecturer | Implemented | FR-13 |
| UC-7 | Download the Excel report | Lecturer | Implemented | FR-8, FR-12, FR-14 |
| UC-12 | View the online spreadsheet | Lecturer | Implemented | FR-12, FR-15 |
| UC-8 | Send a comment or suggestion | Student | Designed, not implemented | FR-20..FR-22 |
| UC-9 | Run an on-the-spot poll | Lecturer, Student | Designed, not implemented | FR-23..FR-25 |
| UC-10 | Summarize a recorded class | Lecturer | Designed, not implemented | FR-26..FR-28 |
| UC-11 | Review homework with an LLM | Lecturer | Designed, not implemented | FR-29..FR-31 |

Secondary actors: **Headcount model** (Gemini API / local YOLO / local OpenCV), **cloudflared tunnel** (gives the laptop server a public HTTPS address).

---

## UC-1 Open a lecture

- **Actor:** Lecturer.
- **Preconditions:** The server is running (`python app.py`). For phones, a cloudflared HTTPS address is used.
- **Main flow:**
  1. The lecturer opens `/lecturer` (or `/`, which redirects there).
  2. The lecturer types a course / lecture name and taps "פתח הרצאה" (Open lecture).
  3. The page sends `POST /api/sessions` with `{course}` (the page sends "הרצאה" if the field is empty; the server default is "Lecture").
  4. The server creates a session with a 6-hex-character id and a random admin key and returns both.
  5. The page stores `{sid, key, course}` in browser storage and shows the live view: course title, lecture id, "פתח מסך מקרן" (open projector) link, and the four numbered steps.
- **Alternative flows:**
  - **A1 Page reload / server restart:** the page reads the stored lecture from browser storage and shows the live view again; the session itself is in SQLite (NFR-12).
  - **A2 New lecture:** "הרצאה חדשה" (New lecture) clears the stored lecture and reloads the page.
- **Postconditions:** An open session exists; only the lecturer's browser holds its admin key.
- **Related FR:** FR-1 (and FR-8 for the key).

## UC-2 Project the rotating QR

- **Actor:** Lecturer (through the projector page).
- **Preconditions:** UC-1 done. The projector page is opened from the lecturer page, so the session id and admin key are in the URL `#hash`.
- **Main flow:**
  1. The lecturer clicks "פתח מסך מקרן"; `/projector#sid=..&key=..` opens in a new tab (shown full-screen on the projector).
  2. The page draws a "join" QR holding the URL of `/scan`, with the URL text below it.
  3. Every second the page calls `GET /api/sessions/<sid>/qr` with the `X-Admin-Key` header.
  4. The server returns the payload `ATT:<session>:<token>`, seconds left, the period and the live check-in count.
  5. The page redraws the attendance QR only when the payload changed (every 10 s by default), and updates the countdown bar and the count.
- **Alternative flows:**
  - **A1 Wrong or missing key / unknown session:** the server returns 403; the page shows "אין הרשאה / ההרצאה לא נמצאה" (no permission / lecture not found).
  - **A2 Server unreachable:** the page shows "אין חיבור לשרת..." (no connection) and keeps retrying every second.
  - **A3 Registration closed (UC-6):** the QR is dimmed and "הרישום נסגר" (registration closed) is shown.
- **Postconditions:** A fresh, signed token is visible in class at all times; the token is never stored.
- **Related FR:** FR-2, FR-3, FR-8, FR-13.

## UC-3 Check in

- **Actor:** Student.
- **Preconditions:** A session is open and its QR is projected (UC-2). The student's phone opens `/scan` over HTTPS (via the "join" QR or link).
- **Main flow:**
  1. The page loads the roster (`GET /api/roster`) into a name picker. If a name is saved on this phone and is in the roster, the page shows "את/ה <name>? [החלף]"; otherwise the student types part of the name and taps it in the list of up to 8 buttons (Scan is disabled until then).
  2. The student picks their name and taps "סרוק את הקוד שעל הלוח" (Scan the code on the board).
  3. The page saves the name on the phone and opens the back camera inside the page (html5-qrcode).
  4. The student points the camera at the attendance QR. When it is decoded, the camera stops and the page sends `{qr, student_name, device_id}` to `POST /api/attend`. The device id is a random UUID kept in browser storage.
  5. The server checks: payload format → name and device present → session exists → session open → token valid → name in roster → duplicate rules.
  6. The server records the check-in and the page shows "נרשמת בהצלחה, <name> ✔" (checked in successfully).
- **Alternative flows:**
  - **A1 No name / name not in list (client side):** "קודם בחר/י את שמך." (pick your name first) or "בחר/י שם מתוך הרשימה." (pick a name from the list); the camera does not open.
  - **A2 Camera blocked / no HTTPS:** if the page is not in a secure context: "המצלמה חסומה: האתר חייב לרוץ ב-https (ראו הוראות cloudflared)." (camera blocked, site must run on https); otherwise "לא הצלחנו לפתוח את המצלמה. אשרו גישה למצלמה ונסו שוב." (allow camera access and retry).
  - **A3 Not our QR** (e.g. the "join" QR or any other code): `bad_qr`, "זה לא קוד נוכחות של המערכת." (not an attendance code of the system).
  - **A4 Expired QR** (older than the current + previous window, or forged): `expired`, "הקוד התחלף - סרקו שוב את הקוד שעל הלוח." (the code changed, scan again). The student re-scans.
  - **A5 Unknown session:** HTTP 404 `no_session`, "ההרצאה לא נמצאה." (lecture not found).
  - **A6 Registration closed:** `closed`, "הרישום להרצאה הזו נסגר." (registration for this lecture is closed).
  - **A7 Name not in roster (server side):** `unknown_student`, "השם לא נמצא ברשימת הקורס." If the roster is empty or missing, any name is accepted.
  - **A8 Re-scan by the same student on the same phone:** HTTP 200, `already_registered`, "כבר נרשמת להרצאה הזו ✔" (already checked in). No flag.
  - **A9 Name already taken from another phone:** HTTP 409 `name_taken`, "השם הזה כבר נרשם ממכשיר אחר. פנה/י למרצה." (this name was checked in from another device, see the lecturer). A `name_from_other_device` flag is recorded.
  - **A10 Device reuse** (this phone already checked in another student): HTTP 409 `device_used`, "המכשיר הזה כבר שימש לרישום סטודנט אחר." A `device_reuse` flag is recorded.
  - **A11 Network error:** "אין חיבור לשרת. נסו שוב." (no connection, try again).
- **Postconditions:** On success, one registration (name, device id, time) is stored. On A9/A10, no registration, but a flag is stored for the report.
- **Related FR:** FR-3, FR-4, FR-5, FR-6, FR-7.

## UC-4 Monitor live attendance

- **Actor:** Lecturer.
- **Preconditions:** UC-1 done; the lecturer page holds the admin key.
- **Main flow:**
  1. Every 2 s the lecturer page calls `GET /api/sessions/<sid>/status` with `X-Admin-Key`.
  2. The server returns: number of check-ins, roster size, headcount and method, trust level/score/tolerance/message, number of flags, and the last 8 names (newest first).
  3. The page shows step 1 "סריקות בזמן אמת" (live scans): scans, headcount, roster size and recent names; step 3 shows the trust verdict and, if any, "🚩 <n> ניסיונות רישום חשודים (מפורטים בדוח)" (n suspicious attempts, detailed in the report).
- **Alternative flows:**
  - **A1 Invalid key:** the server returns 403 and the page simply does not update.
  - **A2 No photo yet:** trust is UNKNOWN, "עדיין אין תמונה" (no photo yet).
- **Postconditions:** No data changes (read only).
- **Related FR:** FR-8, FR-9, FR-12.

## UC-5 Verify with a photo headcount

- **Actor:** Lecturer. Secondary: headcount model (Gemini / YOLO / OpenCV).
- **Preconditions:** UC-1 done. Students have checked in (UC-3).
- **Main flow:**
  1. In step 2 "צילום הכיתה וספירת ראשים", the lecturer takes or picks a class photo and taps "ספור אנשים בתמונה" (count people in the photo).
  2. The page uploads the photo (multipart `photo`, up to 15 MB) to `POST /api/sessions/<sid>/headcount` and shows "סופר..." (counting).
  3. The server builds the counter on first use (`build_counter(HEADCOUNT_PROVIDER)`), counts the photo in memory and stores only the number and the method. The photo is not saved.
  4. The page shows "נספרו <n> אנשים (שיטה: <method>)" (n people counted, method).
  5. On the next status refresh, step 3 shows the trust level (GREEN / YELLOW / RED), the 0–100 score and a Hebrew explanation.
- **Alternative flows:**
  - **A1 Model failure → manual count:** any counter error (no API key, Gemini HTTP error, no number in the answer, unreadable image, model not installed) returns HTTP 502 `headcount_failed`: "הספירה נכשלה: <error>. אפשר להזין מספר ידנית." (counting failed, you can enter a number manually). The lecturer continues with A2.
  - **A2 Manual entry:** the lecturer types a number and taps "שמור מספר" (save number). The server stores it with method `manual`, replacing any earlier value; the page shows "נשמר: <n> (ידני)".
  - **A3 Invalid manual number** (negative or not an integer): "מספר לא תקין" (invalid number).
  - **A4 No photo chosen:** the page shows "בחר/י תמונה קודם." (choose a photo first) without calling the server.
- **Postconditions:** The session has a headcount and method; the trust verdict is computed from it on every status/report request.
- **Related FR:** FR-10, FR-11, FR-12.

## UC-6 Close registration

- **Actor:** Lecturer.
- **Preconditions:** UC-1 done.
- **Main flow:**
  1. The lecturer taps "⏹ סגור רישום" (close registration).
  2. The page sends `POST /api/sessions/<sid>/close` with the admin key.
  3. The server marks the session closed. The button becomes disabled with "הרישום סגור"; the projector dims the QR and shows "הרישום נסגר".
- **Alternative flows:**
  - **A1 Late scan:** a student scanning after closing gets `closed`, "הרישום להרצאה הזו נסגר." (UC-3 A6).
  - **A2 Invalid key:** HTTP 403, nothing changes.
- **Postconditions:** No more check-ins are accepted. Headcount and report still work.
- **Related FR:** FR-13.

## UC-7 Download the Excel report

- **Actor:** Lecturer.
- **Preconditions:** UC-1 done (usually after UC-5 and UC-6).
- **Main flow:**
  1. In step 4 "דוח למרצה", the lecturer taps "⬇️ הורד דוח אקסל" (download Excel report).
  2. The link calls `GET /api/sessions/<sid>/report.xlsx?key=<admin key>`.
  3. The server builds the workbook in memory and sends `attendance_<sid>.xlsx` (Hebrew, right-to-left) with three sheets: סיכום (Summary), נוכחות (Attendance: every roster student present/absent, plus checked-in names not in the roster), התראות (Flags).
- **Alternative flows:**
  - **A1 No headcount yet:** the Summary status is "לא נבדק (אין תמונה)" (not checked, no photo).
  - **A2 No flags:** the Flags sheet shows "אין התראות ✔" (no flags).
  - **A3 Invalid key:** HTTP 403 JSON error instead of a file.
- **Postconditions:** The lecturer has the spreadsheet; nothing is written to disk on the server.
- **Related FR:** FR-8, FR-12, FR-14.

---

## UC-12 View the online spreadsheet

- **Actor:** Lecturer.
- **Preconditions:** UC-1 done (the lecture is open in the lecturer page, which holds the admin key).
- **Main flow:**
  1. The lecturer taps "📊 גיליון אונליין" (online spreadsheet); `/sheet#sid=<sid>&key=<admin key>` opens in a new tab.
  2. Every 3 s the page calls `GET /api/sessions/<sid>/sheet` with the admin key.
  3. The server builds the table with `AttendanceSheet` (all roster students, present/absent, check-in time) and the trust verdict with `TrustEvaluator`.
  4. The page shows the counts, the trust status and the table; present rows are green.
  5. Optional: the lecturer taps "הורדת CSV" → `GET /api/sessions/<sid>/sheet.csv?key=...` → `attendance_<sid>.csv`, opened in Google Sheets or Excel.
- **Alternative flows:**
  - **A1 Invalid key / unknown lecture:** HTTP 403; the page shows "אין הרשאה / ההרצאה לא נמצאה".
  - **A2 Network drop:** the page shows "בעיית רשת – מנסה שוב..." and keeps refreshing.
  - **A3 No roster file:** the table lists only the checked-in names.
- **Postconditions:** Nothing changes on the server (read only).
- **Related FR:** FR-12, FR-15.

---

## Designed-only use cases (features 2–5)

These use cases are **Designed, not implemented**. They reuse the session id, the "join" QR, the device id, the admin key, and the Strategy pattern (see [components](components.md#designed-components-for-features-25)).

## UC-8 Send a comment or suggestion

**Status: Designed, not implemented.**
- **Actor:** Student; the lecturer reads.
- **Preconditions:** A session exists and is not closed.
- **Main flow:** 1. The student writes a short comment (anonymous by default, length-limited) on the scan page and sends it. 2. The lecturer page shows the session's comments live, newest first. 3. Comments can still be added after class until the lecturer closes the session, and are exported as an extra report sheet.
- **Alternative flows:** Text too long → rejected with a message. Session closed → rejected.
- **Postconditions:** The comment is stored with the session (no name unless the student adds one).
- **Related FR:** FR-20, FR-21, FR-22.

## UC-9 Run an on-the-spot poll

**Status: Designed, not implemented.**
- **Actors:** Lecturer (creates), Student (answers).
- **Preconditions:** A session is open; no other poll is active.
- **Main flow:** 1. The lecturer creates a poll: one question and 2–4 options. 2. Students answer from the scan page. 3. The lecturer and projector show live counts. 4. The lecturer closes the poll; results go into the report.
- **Alternative flows:** A second vote from the same device → rejected (one vote per device per poll). Creating a poll while one is active → rejected.
- **Postconditions:** Poll results are stored with the session.
- **Related FR:** FR-23, FR-24, FR-25.

## UC-10 Summarize a recorded class

**Status: Designed, not implemented.**
- **Actor:** Lecturer. Secondary: LLM (through a replaceable summarizer interface).
- **Preconditions:** The lecturer has a transcript file exported manually from Zoom/Meet/Classroom (`.vtt` / `.txt`). No API integration.
- **Main flow:** 1. The lecturer uploads the transcript. 2. The system sends it to the summarizer. 3. The system shows a structured summary: main topics, key points, open questions. 4. The lecturer downloads it as Markdown/text.
- **Alternative flows:** LLM error → error message; the lecturer can retry or switch provider.
- **Postconditions:** The transcript is not stored after the summary is created.
- **Related FR:** FR-26, FR-27, FR-28.

## UC-11 Review homework with an LLM

**Status: Designed, not implemented.**
- **Actor:** Lecturer. Secondary: LLM reviewer.
- **Preconditions:** The lecturer has a list of submissions (repository URLs or files) and a short rubric.
- **Main flow:** 1. The lecturer provides submissions and the rubric. 2. For each submission the system produces a review: strengths, issues, suggestions. 3. The system produces a comparison table across submissions (rubric scores side by side, similar solutions highlighted). 4. The lecturer exports it as Excel.
- **Alternative flows:** A submission cannot be read → marked as failed in the table; the others continue.
- **Postconditions:** Reviews are visible to the lecturer only.
- **Related FR:** FR-29, FR-30, FR-31.
