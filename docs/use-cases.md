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
| UC-11 | Review homework with an LLM | Lecturer, Student | Designed, not implemented | FR-29..FR-31 |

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
- **Actors:** Lecturer, Student. Secondary: LLM reviewer.
- **Preconditions:** The lecturer has a short rubric and a list of submissions (repository URLs or files); or a student submits their own repository / files.
- **Main flow:** 1. The lecturer provides submissions and the rubric. 2. For each submission the system produces a review: strengths, issues, suggestions. 3. The system produces a comparison table across submissions (rubric scores side by side, similar solutions highlighted). 4. The lecturer sees all reviews and the identified comparison and exports it as Excel. 5. Each student opens their own private result: their own review plus an anonymized class comparison (score distribution, common strengths, recurring mistakes) with no other student's name, review or code.
- **Alternative flows:** A submission cannot be read → marked as failed in the table; the others continue.
- **Postconditions:** The lecturer sees all reviews (identified); a student sees only their own review and the anonymized comparison.
- **Related FR:** FR-29, FR-30, FR-31.

---

## Client stories

The use cases above describe *how* the system behaves step by step. The client stories below describe *what* each user wants and *why*, in the short form the client (the course staff) can read and accept.

- **Format:** "As a <role>, I want <goal>, so that <benefit>." Each story has 2–4 testable acceptance criteria (Given / When / Then), the related use case(s) and FR ids from [SRS.md](SRS.md), and a status.
- **Roles:** **Lecturer** (uses the lecturer page, the projector page and the online spreadsheet) and **Student** (uses the scan page on a smartphone).
- **Status:** **Implemented** = feature 1, works in `attendance/` and is covered by tests. **Designed only** = features 2–5, specified in the SRS but not implemented; their acceptance criteria repeat the SRS text.

### Feature 1: Smart Verifiable Attendance (implemented)

#### Lecturer stories

**CS-1 Open a lecture.** As a lecturer, I want to open a lecture with one click, so that students can start checking in right away.
- Given the lecturer page, when I enter a course name and open a lecture, then the system returns a new session id and a new random admin key.
- Given an empty course name field, when I open a lecture, then the lecture is named "הרצאה".
- Given an open lecture, when the page is reloaded or the server restarts, then the lecturer page shows the same lecture again (NFR-12).
- Links: UC-1; FR-1, FR-8. Status: Implemented.

**CS-2 Project a rotating QR.** As a lecturer, I want the projector to show a QR code that changes every few seconds, so that a photo of the code sent to a friend at home quickly stops working.
- Given an open lecture, when the projector page is shown, then the attendance QR holds the text `ATT:<session>:<token>` and the token changes every 10 s (default), with a countdown bar and the live check-in count.
- Given a token, when it is used after its own window and the next one (10–20 s in total), then the check-in is rejected.
- Given the projector page, then it also shows a separate "join" QR with the URL of the scan page.
- Links: UC-2; FR-2, FR-3. Status: Implemented.

**CS-3 See the live count.** As a lecturer, I want to see how many students have checked in while I teach, so that I know when most of the class is registered.
- Given an open lecture, when students check in, then within about 2 s the lecturer page shows the number of check-ins, the roster size and the last 8 names.
- Given suspicious attempts, then the lecturer page shows the number of flags.
- Given a request without the session's admin key, then the status endpoint returns HTTP 403.
- Links: UC-4; FR-8, FR-9. Status: Implemented.

**CS-4 Verify with a class photo.** As a lecturer, I want to photograph the class and get an automatic people count compared with the check-ins, so that I can see at a glance whether the attendance list is believable.
- Given an open lecture, when I upload a class photo (up to 15 MB), then the configured provider returns the number of people, and the number and method are saved.
- Given a headcount, then the trust status is computed with tolerance max(2, ⌈10%⌉): RED if check-ins exceed the headcount by more than the tolerance, YELLOW if the headcount exceeds the check-ins by more than the tolerance, else GREEN; UNKNOWN when there is no headcount.
- Given a photo over 15 MB, then it is refused with HTTP 413 ("התמונה גדולה מדי").
- Links: UC-5; FR-10, FR-12. Status: Implemented.

**CS-5 Hint to retake the photo.** As a lecturer, I want a clear hint when the photo may have missed people, so that I retake the photo before suspecting the students.
- Given a RED trust status, then the lecturer page and the Excel summary show "ייתכן שהספירה מהתמונה חסרה – מומלץ לצלם שוב מזווית שרואים את כל השורות".
- Given a GREEN or YELLOW status, then no retake hint is shown.
- Given a new photo, when I upload it, then the new count replaces the earlier one and the trust status is computed again.
- Links: UC-5; FR-10, FR-12. Status: Implemented.

**CS-6 Type the count by hand.** As a lecturer, I want to type the headcount myself when automatic counting fails, so that the verification works even without internet or an API key.
- Given automatic counting fails (e.g. the model is overloaded or times out), then I get an error message that suggests manual entry.
- Given a non-negative integer, when I submit it, then it is saved with method `manual` and replaces any earlier value.
- Given a negative or non-numeric value, then it is rejected with "מספר לא תקין"; an empty field gets "יש להזין מספר".
- Links: UC-5; FR-10, FR-11. Status: Implemented.

**CS-7 Close registration.** As a lecturer, I want to close registration at a time I choose, so that nobody can check in after that point.
- Given an open lecture, when I close registration, then every later check-in is rejected with code `closed`.
- Given a closed lecture, then the projector dims the QR and shows that registration is closed.
- Links: UC-6, UC-2; FR-13. Status: Implemented.

**CS-8 Online spreadsheet and CSV.** As a lecturer, I want a live online table of all students with present/absent, so that I can follow attendance and open it in Google Sheets or Excel.
- Given an open lecture, when I open the online spreadsheet from the lecturer page, then it shows every roster student (number, name, present/absent, check-in time), checked-in names not in the roster with the note "לא ברשימת הקורס", the counts and the trust status, refreshed every 3 s.
- Given the spreadsheet, when I press "הורדת CSV", then `attendance_<session>.csv` is downloaded (UTF-8 with BOM), and cells that start like a formula get a leading apostrophe.
- Given a request without the admin key, then HTTP 403 is returned.
- Links: UC-12; FR-12, FR-15. Status: Implemented.

**CS-9 Excel report.** As a lecturer, I want to download one Excel file with the summary, the attendance list and the flags, so that I keep an offline record of the lecture.
- Given a lecture, when I download the report, then I get `attendance_<session>.xlsx` in Hebrew, right-to-left, with the sheets Summary, Attendance and Flags.
- Given the Attendance sheet, then every roster student is marked present (with scan time) or absent, and checked-in names not in the roster are marked as such.
- Given a request without the admin key, then HTTP 403 is returned.
- Links: UC-7; FR-8, FR-12, FR-14. Status: Implemented.

**CS-10 See suspicious attempts.** As a lecturer, I want attempts to check in several students from one phone to be blocked and recorded, so that I can see when someone tried to register absent friends.
- Given a device that already checked in one student, when it tries to check in a second student in the same lecture, then the attempt is rejected (HTTP 409) and a `device_reuse` flag is recorded.
- Given a name already checked in from another device, when it is sent again from a new device, then it is rejected (HTTP 409) and a `name_from_other_device` flag is recorded.
- Given flags exist, then the lecturer page shows their number and the Flags sheet of the Excel report lists the time, kind and detail of each one.
- Links: UC-3, UC-4, UC-7; FR-7, FR-9, FR-14. Status: Implemented.

#### Student stories

**CS-11 Check in fast.** As a student, I want to find my name by typing a few letters and then scan the code, so that checking in takes only a few seconds.
- Given the scan page, when I type part of my first or last name (spaces, punctuation and upper/lower case are ignored), then up to 8 large buttons with matching roster names appear.
- Given no name was tapped, then the "Scan" button stays disabled.
- Given I tapped my name, when I scan the projector QR while its token is valid, then I see a success message.
- Links: UC-3; FR-4, FR-5. Status: Implemented.

**CS-12 Name remembered.** As a student, I want my phone to remember my name, so that in the next lectures I only tap "Scan" and point the camera.
- Given I chose my name once, when I open the scan page again on the same phone, then it shows "את/ה <name>? [החלף]" without asking for the name again.
- Given the server answers `unknown_student` for the saved name, then the saved name is cleared and the name search is shown again.
- Links: UC-3; FR-4. Status: Implemented.

**CS-13 Clear error messages.** As a student, I want a short, clear message when my check-in fails, so that I know what to do next.
- Given an expired token, when I scan, then I see "הקוד התחלף - סרקו שוב את הקוד שעל הלוח.".
- Given a closed lecture, when I scan, then I see "הרישום להרצאה הזו נסגר.".
- Given a QR that is not an attendance code, when I scan it, then I see "זה לא קוד נוכחות של המערכת.".
- Given a name that is not in the roster, then I see "השם לא נמצא ברשימת הקורס.".
- Links: UC-3, UC-6; FR-3, FR-5, FR-13. Status: Implemented.

**CS-14 Safe to scan again.** As a student, I want a second scan of my own check-in to be harmless, so that nothing bad happens if I am not sure the first scan worked.
- Given I already checked in from my phone, when I scan again from the same phone, then the answer is "already registered", it counts as success, and no flag is recorded.
- Given the same lecture, then I appear only once in the attendance list.
- Links: UC-3; FR-6. Status: Implemented.

**CS-15 Privacy of my face.** As a student, I want the class photo not to be stored and not to be used to identify me, so that the attendance check does not put my privacy at risk.
- Given a class photo is uploaded, then it is processed in memory only and never written to disk or to the database; only the number and the method are stored.
- Given the headcount, then no face recognition or identification is performed: the photo gives a number, not names.
- Given my data, then no ID number is stored: only my name from the roster and a random device id.
- Links: UC-5, UC-3; FR-10 (NFR-3, NFR-4). Status: Implemented.

### Feature 2: Comments and suggestions (designed only)

**CS-16 Send a comment.** As a student, I want to send a short anonymous question or comment from my phone, so that I can ask something without speaking in front of the whole class.
- Given an open session, when I send a short text from the scan page, then it is saved, anonymous by default, and its length is limited (e.g. 280 characters).
- Given the lecture has ended but the lecturer has not closed the session, when I send a comment, then it is still accepted ("offline" feedback).
- Links: UC-8; FR-20, FR-22. Status: Designed only.

**CS-17 Read the comments.** As a lecturer, I want to see the students' comments in a live list and in the report, so that I can answer questions during the lecture and read the feedback later.
- Given comments were sent, then the lecturer page shows them in a live list, newest first.
- Given the report is downloaded, then the comments appear in an extra sheet.
- Links: UC-8; FR-21, FR-22. Status: Designed only.

### Feature 3: On-the-spot polls (designed only)

**CS-18 Run a poll.** As a lecturer, I want to ask the class a quick multiple-choice question and see the results live, so that I can check understanding during the lecture.
- Given an open session, when I create a poll with one question and 2–4 options, then it becomes the only active poll of the session.
- Given students answer, then the lecturer page and the projector show live result counts.
- Given I close the poll, then the results are included in the report.
- Links: UC-9; FR-23, FR-25. Status: Designed only.

**CS-19 Answer a poll.** As a student, I want to answer the poll from the same scan page, so that I do not need another app.
- Given an active poll, when I choose an option on the scan page, then my vote is counted.
- Given my device already voted in this poll, when I vote again, then the second vote is rejected (one vote per device per poll).
- Links: UC-9; FR-24. Status: Designed only.

### Feature 4: Summary of a recorded class (designed only)

A proof of concept exists: see docs/feature4-video-summary-analysis.md.

**CS-20 Summarize a recording.** As a lecturer, I want to upload the transcript of a recorded class and get a structured summary, so that students who missed the class can get the main points quickly.
- Given a transcript file exported manually from Zoom, Meet or Classroom (e.g. `.vtt` / `.txt`), when I upload it, then the system accepts it; there is no API integration with these platforms.
- Given the transcript, then the system returns a summary with main topics, key points and open questions, produced through a replaceable summarizer interface.
- Links: UC-10; FR-26, FR-27. Status: Designed only.

**CS-21 Download the summary, do not keep the transcript.** As a lecturer, I want to download the summary as a file while the transcript is not kept, so that I can share the summary and the full text of the class does not stay on the server.
- Given a summary, when I download it, then I get a Markdown or text file.
- Given the summary was created, then the transcript is no longer stored.
- Links: UC-10; FR-28. Status: Designed only.

### Feature 5: LLM homework review (designed only)

A proof of concept exists: see docs/feature5-homework-poc.md.

**CS-22 Review each submission.** As a lecturer, I want an LLM to review every submission against my rubric, so that I get a first review of many submissions quickly.
- Given a list of submissions (repository URLs or uploaded files) and a short rubric, when I start the review, then each submission gets a review with strengths, issues and suggestions.
- Given a submission that cannot be read, then it is marked as failed and the others continue (alternative flow of UC-11).
- Links: UC-11; FR-29, FR-30. Status: Designed only.

**CS-23 Compare submissions.** As a lecturer, I want a comparison table across all submissions, so that I can grade consistently and notice similar solutions.
- Given the reviews, then the system produces a table with the rubric scores side by side and similar solutions highlighted.
- Given the table, when I export it, then I get an Excel file.
- Given the reviews, then the identified comparison (names, every review) is shown only to the lecturer.
- Links: UC-11; FR-31. Status: Designed only.

#### Student stories

**CS-24 Get a deep review of my own homework.** As a student, I want an LLM review of my own homework against the lecturer's rubric, so that I can improve my work before or after the deadline.
- Given the lecturer's rubric, when I submit my own repository URL or files (picking my name from the roster), then I get a review with strengths, issues and suggestions for my submission.
- Given my review, then only I and the lecturer can see it; other students cannot.
- Given a repository that cannot be read (e.g. private), then I get a clear error and can upload the files instead.
- Links: UC-11; FR-29, FR-30, FR-31. Status: Designed only.

**CS-25 See how my work compares to the class.** As a student, I want an anonymized comparison with the other submissions, so that I know where my work stands and which mistakes are common.
- Given the class comparison, then I see the rubric score distribution, common strengths and recurring mistakes, and where my own submission stands.
- Given the comparison, then it contains no other student's name, review or code.
- Links: UC-11; FR-31. Status: Designed only.

### Story traceability

| Story | Role | Use case | FR | Status |
|---|---|---|---|---|
| CS-1 | Lecturer | UC-1 | FR-1, FR-8 | Implemented |
| CS-2 | Lecturer | UC-2 | FR-2, FR-3 | Implemented |
| CS-3 | Lecturer | UC-4 | FR-8, FR-9 | Implemented |
| CS-4 | Lecturer | UC-5 | FR-10, FR-12 | Implemented |
| CS-5 | Lecturer | UC-5 | FR-10, FR-12 | Implemented |
| CS-6 | Lecturer | UC-5 | FR-10, FR-11 | Implemented |
| CS-7 | Lecturer | UC-6, UC-2 | FR-13 | Implemented |
| CS-8 | Lecturer | UC-12 | FR-12, FR-15 | Implemented |
| CS-9 | Lecturer | UC-7 | FR-8, FR-12, FR-14 | Implemented |
| CS-10 | Lecturer | UC-3, UC-4, UC-7 | FR-7, FR-9, FR-14 | Implemented |
| CS-11 | Student | UC-3 | FR-4, FR-5 | Implemented |
| CS-12 | Student | UC-3 | FR-4 | Implemented |
| CS-13 | Student | UC-3, UC-6 | FR-3, FR-5, FR-13 | Implemented |
| CS-14 | Student | UC-3 | FR-6 | Implemented |
| CS-15 | Student | UC-5, UC-3 | FR-10 (NFR-3, NFR-4) | Implemented |
| CS-16 | Student | UC-8 | FR-20, FR-22 | Designed only |
| CS-17 | Lecturer | UC-8 | FR-21, FR-22 | Designed only |
| CS-18 | Lecturer | UC-9 | FR-23, FR-25 | Designed only |
| CS-19 | Student | UC-9 | FR-24 | Designed only |
| CS-20 | Lecturer | UC-10 | FR-26, FR-27 | Designed only |
| CS-21 | Lecturer | UC-10 | FR-28 | Designed only |
| CS-22 | Lecturer | UC-11 | FR-29, FR-30 | Designed only |
| CS-23 | Lecturer | UC-11 | FR-31 | Designed only |
| CS-24 | Student | UC-11 | FR-29, FR-30, FR-31 | Designed only |
| CS-25 | Student | UC-11 | FR-31 | Designed only |
