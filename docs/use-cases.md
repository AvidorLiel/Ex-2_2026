# Use Cases: Smart Classroom Tools

**Related:** [SoW](SoW.md) · [SRS](SRS.md) · [Components](components.md) · implementation in [`attendance/`](../attendance/)

UC-1..UC-7 describe Feature 1 (attendance) as it is implemented in `attendance/`. Messages shown to users are quoted from the code (Hebrew, with an English gloss). UC-13 describes courses (FR-16). UC-8..UC-11 describe features 2–5, which are now **implemented** as feature modules (`attendance/features/`).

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
| UC-13 | Manage a course | Lecturer | Implemented | FR-16 |
| UC-14 | Register, log in, log out | Student, Lecturer | Implemented (branch feature/accounts) | FR-32..FR-34, FR-38 |
| UC-15 | Join a course and check in with the account | Student, Lecturer | Implemented (branch feature/accounts) | FR-35..FR-37 |
| UC-16 | Join a course and link to a roster name | Student, Lecturer | Implemented (branch feature/accounts) | FR-45, FR-46 |
| UC-8 | Send a comment or suggestion | Student, Lecturer | Implemented | FR-20..FR-22 |
| UC-9 | Run an on-the-spot poll | Lecturer, Student | Implemented | FR-23..FR-25 |
| UC-10 | Summarize a recorded class | Lecturer | Implemented | FR-26..FR-28 |
| UC-11 | Review homework with an LLM | Lecturer, Student | Implemented | FR-29..FR-31 |

Secondary actors: **Headcount model** (Gemini API / local YOLO / local OpenCV), **LLM** (Gemini, for the summary and the homework review), **GitHub REST API** (reads public homework repositories), **cloudflared tunnel** (gives the laptop server a public HTTPS address).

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

## UC-13 Manage a course

- **Actor:** Lecturer.
- **Preconditions:** The server is running; the lecturer page is open.
- **Main flow:**
  1. In the card "הקורס שלי" the lecturer types a course name and taps "צור קורס" (create course).
  2. The page sends `POST /api/courses` with `{name}`; the server returns the course id and a random course key. The page keeps `{id, name, key}` in browser storage and shows "מזהה קורס: … · מפתח קורס: …".
  3. With the course selected, the lecturer opens a lecture (UC-1); the page calls `POST /api/courses/<cid>/sessions` with `X-Course-Key`, so the lecture belongs to the course.
  4. The lecturer opens the tab "📊 הקורס" (the old link `/course#cid=..&key=..` opens the same tab) and calls `GET /api/courses/<cid>` with the key.
  5. The dashboard shows the lectures (date, title, scans, report link) and the course summary: one row per roster student, ✔ per lecture, total and percentage.
  6. The lecturer taps "⬇️ הורד אקסל "סיכום קורס"" → `GET /api/courses/<cid>/report.xlsx?key=..` → `course_<cid>.xlsx`.
- **Alternative flows:**
  - **A1 Another device:** the lecturer types the course id + key under "add" ("הוסף") and the course appears in the list.
  - **A2 Wrong or missing key:** every course endpoint returns HTTP 403 (another lecturer cannot open the course).
  - **A3 Empty or too long name (>120):** HTTP 400, "שם קורס חסר או ארוך מדי".
  - **A4 No course selected ("— ללא קורס —"):** the lecture is opened as before with `POST /api/sessions` (FR-1).
- **Postconditions:** The course and the lecture → course link are stored in SQLite (`courses`, `course_sessions`).
- **Related FR:** FR-16 (and FR-1, FR-14).

---

## UC-14 Register, log in, log out

- **Actor:** Student or lecturer. **Preconditions:** the server runs; for a lecturer account `LECTURER_CODE` is set in `.env`.
- **Main flow:**
  1. The user opens `/` and is sent to `/login`; with no account they open `/register`.
  2. They type full name, email, password (≥ 8) and role; a lecturer also types the lecturer code.
  3. `POST /api/auth/register` creates the account (hashed password) and logs in; a student lands on "הקורסים שלי", a lecturer on the lecturer page.
  4. Later: `/login` → email + password → `POST /api/auth/login`; "התנתקות" in the header → `POST /api/auth/logout`.
- **Alternative flows:** A1 unknown email → "אין חשבון עם המייל הזה. להירשם?" + button to `/register` with the email filled in. A2 wrong password → "סיסמה שגויה"; after 5 failures → wait 60 s. A3 wrong lecturer code → "קוד מרצה שגוי"; no code on the server → lecturer sign-up closed.
- **Related FR:** FR-32, FR-33, FR-34, FR-38.

## UC-15 Join a course and check in with the account

- **Actors:** Lecturer, student. **Preconditions:** both logged in; the lecturer owns the course.
- **Main flow:**
  1. In the tab "📊 הקורס" the lecturer shows "הצטרפות לקורס": the 6-character join code, large, with "📋 העתק קוד" (no QR – the only QR is the attendance QR).
  2. The student types the code on "הקורסים שלי" (or opens a `/join?code=...` link) → `POST /api/enroll` → the course appears in "הקורסים שלי".
  3. In class the student opens "📷 לסריקת הקוד" and scans the rotating QR; no name picker – `POST /api/attend` takes the name from the account.
  4. Homework is submitted the same way, and the student sees only their own reviews and attendance %.
- **Alternative flows:** A1 not enrolled → "אינך רשום/ה לקורס הזה. הזינו קוד הצטרפות" + a button to the join box. A2 not logged in → "יש להתחבר..." unless the lecturer allowed guests (then the old name picker). A3 another lecturer's course → HTTP 403. A4 an old course link with a key → still works; the first logged-in lecturer becomes the owner.
- **Related FR:** FR-35, FR-36, FR-37.

---

## UC-16 Join a course and link to a roster name

- **Actors:** Student (logged in), lecturer (course owner). **Preconditions:** the course exists; optionally the lecturer imported a CSV roster (`name`, optional `email`).
- **Main flow:**
  1. The student types the join code on "הקורסים שלי" (or opens a `/join?code=...` link) → `POST /api/enroll`.
  2. The system links automatically when it can: an imported row with the same email, or – in a course without an imported roster – the account name is added to the roster.
  3. Otherwise the student sees "בחרו את שמכם ברשימת הקורס" with the *unclaimed* names (search with the same normalisation as the name picker) and taps their name → `POST /api/courses/<cid>/claim`.
  4. From now on the student checks in, submits homework, comments and votes under the linked name; the Excel shows it.
  5. The lecturer's course tab shows every name as "🔗 מקושר" / "טרם הצטרף" and "X מתוך Y הצטרפו".
- **Alternative flows:** A1 the name is already linked → "השם הזה כבר מקושר לחשבון אחר..." and a 🚩 flag for the lecturer. A2 "השם שלי לא ברשימה" → waiting list; the lecturer approves (a name is created and linked) or rejects. A3 a wrong link → the lecturer presses "ביטול קישור" (confirmation) and the student picks again. A4 another lecturer tries to unlink / approve → 403.
- **Related FR:** FR-45, FR-46 (and FR-36, FR-37).

---

## Use cases of features 2–5 (implemented)

These use cases are **implemented** as feature modules. They reuse the session id, the "join" QR, the check-in (name + device), the admin key and the course key (see [components](components.md#5-feature-modules-features-25-and-courses)). The cards appear on the existing pages through `static/plugins/<feature>.<page>.js`.

## UC-8 Send a comment or suggestion

**Status: Implemented.**
- **Actors:** Student (sends); Lecturer (reads, marks answered, shows on projector).
- **Preconditions:** The student checked in to this lecture from this phone (UC-3); the scan page announces the check-in to the plugins.
- **Main flow:**
  1. After the check-in, the card "שאלות והערות" appears on the scan page: a text box (counter "n/300"), the checkbox "אנונימי לכיתה (המרצה עדיין רואה את השם)" and "שליחה".
  2. The page sends `POST /api/comments/<sid>` with `{name, device_id, text, anonymous}`.
  3. The server checks: lecture exists → same name **and** device checked in → text 1–300 chars → at most one message per device per 10 s; it stores the comment and returns "ההודעה נשלחה ✔".
  4. Every 3 s the lecturer page loads `GET /api/comments/<sid>` (admin key) and shows the list, newest first, with the name, time and the badge "אנונימי לכיתה".
  5. The lecturer taps "סמן כנענה" (`POST …/<id>/answered`) and may switch on "הצג שאלות על המקרן" (badge "מוצג עכשיו לכיתה"; שמות אנונימיים מוסתרים)"; the projector then shows the latest 5 unanswered comments, with "אנונימי" instead of hidden names.
- **Alternative flows:** Empty text → "אי אפשר לשלוח הודעה ריקה."; more than 300 chars → "ההודעה ארוכה מדי"; second message within 10 s → HTTP 429 "לאט לאט 🙂 …"; not checked in / other device → HTTP 403; unknown lecture → 404; lecturer endpoints without the admin key → 403.
- **Postconditions:** The comment is stored with the lecture; the Excel report gets the sheet "הערות"; the comments (without names) go to the lecture summary as a signal (UC-10).
- **Related FR:** FR-20, FR-21, FR-22.

## UC-9 Run an on-the-spot poll

**Status: Implemented.**
- **Actors:** Lecturer (creates, closes), Student (votes).
- **Preconditions:** A lecture is open in the lecturer page; voters checked in from their phones.
- **Main flow:**
  1. In the card "סקר מהיר" on the lecturer page, the lecturer types a question, 2–5 options ("+ הוסף אפשרות") and taps "פתח סקר" → `POST /api/polls/<sid>` (admin key).
  2. Every 3 s the scan page asks `GET /api/polls/<sid>/active` and shows the question with big option buttons.
  3. The student taps an option → `POST /api/polls/<sid>/<poll_id>/vote` with `{name, device_id, option}`; the server checks the check-in and the one-vote rules → "ההצבעה נקלטה ✔".
  4. Every 2 s the lecturer page and the projector show the result bars (votes, percent, total) from `GET /api/polls/<sid>/results`.
  5. The lecturer taps "סגור סקר" → `POST …/<poll_id>/close`; the poll moves to "סקרים קודמים".
- **Alternative flows:** A second active poll → HTTP 409 "כבר יש סקר פתוח…"; invalid question/options → 400; a second vote from the same device or the same name → 409 "כבר הצבעת בסקר הזה."; vote on a closed poll → 409 "הסקר נסגר."; not checked in → 403; unknown poll → 404.
- **Postconditions:** Polls and votes are stored; the Excel report gets the sheet "סקרים"; the results go to the lecture summary as a signal.
- **Related FR:** FR-23, FR-24, FR-25.

## UC-10 Summarize a recorded class

**Status: Implemented.**
- **Actor:** Lecturer. Secondary: Gemini (Files API for recordings).
- **Preconditions:** A lecture is open in the lecturer page. The lecturer has a recording (`.mp3 .m4a .wav .mp4`, up to 100 MB) or a transcript exported by hand from Zoom/Meet (`.txt .vtt`, up to 2 MB). No API integration.
- **Main flow:**
  1. In the card "סיכום הרצאה" the lecturer chooses the file and taps "סכם הרצאה"; the page shows "מסכם... זה יכול לקחת כמה דקות".
  2. The page sends `POST /api/summary/<sid>` (multipart `file`, admin key). The server keeps the file in memory only.
  3. Transcript: the text (VTT cleaned) + the prompt go to Gemini. Recording: upload to the Gemini Files API → wait until ACTIVE → generate → **delete the file** (always, in `finally`).
  4. The prompt also holds the lecture's comments and poll results as extra signals.
  5. The page shows the 7 sections (topics, key concepts, student questions, unclear points, pacing, action items, teaching feedback); missing information says "לא מופיע במקור".
  6. The lecturer taps "⬇️ הורד .md" → `GET /api/summary/<sid>.md`.
- **Alternative flows:** Wrong file type / no file → 400; too big → 413 (Hebrew message); Gemini error → HTTP 502 "הסיכום נכשל: …" and the lecturer can retry; a long recording through cloudflared may hit the ~100 s proxy timeout → summarize from the laptop via `http://localhost:5000`.
- **Postconditions:** Only the summary JSON, source type, time and duration are stored (`summary_results`); the Excel report gets the sheet "סיכום הרצאה". The recording / transcript is not stored.
- **Related FR:** FR-26, FR-27, FR-28.

## UC-11 Review homework with an LLM

**Status: Implemented.**
- **Actors:** Lecturer, Student. Secondary: GitHub REST API, Gemini.
- **Preconditions:** A course exists (UC-13); the lecturer opened its dashboard with the course key.
- **Main flow:**
  1. In the tab "📝 מטלות" the lecturer clicks "➕ מטלה חדשה" and types the title, the criteria ("קריטריונים לבדיקה (רובריקה)") and the deadline, and taps "➕ צור מטלה" → `POST /api/courses/<cid>/assignments`.
  2. The lecturer taps "📋 העתק קישור לסטודנטים" and shares `/homework/<id>`.
  3. The student opens the link, sees the title, criteria and deadline, picks their name (same name picker as the scan page), pastes a public GitHub link (+ optional note) and taps "📤 הגש" → `POST /api/homework/<id>/submit`.
  4. The lecturer taps "🔍 בדוק הגשות" → `POST …/assignments/<id>/review` ("בודק... זה יכול לקחת כמה דקות"). For each pending submission the server reads the README + up to 8 source files from GitHub and asks Gemini for a review (label `S1..Sn` only); then one listwise ranking call ranks all reviewed submissions.
  5. The lecturer sees the table (rank, name, status, reason, review summary, repository) + "חוזקות נפוצות" and "טעויות חוזרות".
  6. The student opens the same link on the same phone; "הבדיקה שלי" (`GET /api/homework/<id>/mine?name=..&device_id=..`) shows the own review (strengths, issues, suggestions) and "השוואה לכיתה (אנונימית)": "k מתוך n", third, distribution, common strengths, recurring mistakes.
- **Alternative flows:** Bad repository link → 400; same name from another device → 409; resubmission after review → 409; after the deadline → 409 "מועד ההגשה עבר"; name not in the roster → 400; unreadable (e.g. private) repository → status "לא ניתן לקרוא", the others continue; Gemini error → "שגיאה בבדיקה"; review already running → 409; "mine" from another device → 403; wrong course key → 403.
- **Postconditions:** Reviews, ranks and the comparison are stored (`hw_assignments`, `hw_submissions`); the lecture reports of the course get the sheet "מטלות". A student sees only their own review and the anonymized comparison.
- **Related FR:** FR-29, FR-30, FR-31.

---

## Client stories

The use cases above describe *how* the system behaves step by step. The client stories below describe *what* each user wants and *why*, in the short form the client (the course staff) can read and accept.

- **Format:** "As a <role>, I want <goal>, so that <benefit>." Each story has 2–4 testable acceptance criteria (Given / When / Then), the related use case(s) and FR ids from [SRS.md](SRS.md), and a status.
- **Roles:** **Lecturer** (uses the lecturer page, the projector page and the online spreadsheet) and **Student** (uses the scan page on a smartphone).
- **Status:** **Implemented** = works in `attendance/` and is covered by automated tests (all stories, features 1–5 and courses).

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

### Courses (implemented)

**CS-26 Group my lectures in a course.** As a lecturer, I want my lectures grouped in a course with its own secret key, so that I see attendance across the semester and no other lecturer can open my data.
- Given the lecturer page, when I create a course, then I get a course id and a secret course key, and lectures I open with the course selected belong to it.
- Given a request to any course endpoint with a wrong or missing course key, then HTTP 403 is returned.
- Given a lecture opened without a course, then it still works as before.
- Links: UC-13; FR-16. Status: Implemented.

**CS-27 Course attendance summary.** As a lecturer, I want one table of all students across all lectures of my course, so that I can see who attends regularly.
- Given a course with lectures, when I open the tab "📊 הקורס", then I see its lectures and one row per roster student with ✔ per lecture, the total and the percentage.
- Given the dashboard, when I download the course Excel, then it has the sheet "סיכום קורס".
- Links: UC-13; FR-16. Status: Implemented.

### Feature 2: Comments and suggestions (implemented)

**CS-16 Send a comment.** As a student, I want to send a short question or comment from my phone, optionally hidden from the class, so that I can ask something without speaking in front of everybody.
- Given I checked in to this lecture from this phone, when I send 1–300 characters, then the comment is saved and I see "ההודעה נשלחה ✔".
- Given I tick "אנונימי לכיתה", then the projector shows "אנונימי" instead of my name, but the lecturer still sees it.
- Given I sent a comment less than 10 s ago from this phone, then the next one is rejected (HTTP 429).
- Given I did not check in to this lecture from this phone, then the comment is rejected (HTTP 403).
- Links: UC-8; FR-20, FR-22. Status: Implemented.

**CS-17 Read the comments.** As a lecturer, I want to see the students' comments in a live list and in the report, so that I can answer questions during the lecture and read the feedback later.
- Given comments were sent, then the lecturer page shows them newest first (refresh every 3 s) and I can mark each one answered.
- Given I switch on the projector display, then the projector shows the latest 5 unanswered comments.
- Given the report is downloaded, then it has the sheet "הערות".
- Links: UC-8; FR-21, FR-22. Status: Implemented.

### Feature 3: On-the-spot polls (implemented)

**CS-18 Run a poll.** As a lecturer, I want to ask the class a quick multiple-choice question and see the results live, so that I can check understanding during the lecture.
- Given an open lecture, when I create a poll with one question and 2–5 options, then it becomes the only active poll (a second one → HTTP 409).
- Given students vote, then the lecturer page and the projector show votes and percent per option, refreshed every 2 s.
- Given polls were run, then the report has the sheet "סקרים".
- Links: UC-9; FR-23, FR-25. Status: Implemented.

**CS-19 Answer a poll.** As a student, I want to answer the poll from the same scan page, so that I do not need another app.
- Given I checked in and a poll is active, then the scan page shows its options as big buttons within about 3 s, and my vote is counted.
- Given my device or my name already voted in this poll, when I vote again, then the vote is rejected (HTTP 409).
- Given the poll is closed, then a vote is rejected (HTTP 409).
- Links: UC-9; FR-24. Status: Implemented.

### Feature 4: Summary of a recorded class (implemented)

The earlier analysis and POC are kept in docs/feature4-video-summary-analysis.md.

**CS-20 Summarize a recording or a transcript.** As a lecturer, I want to upload the recording or the transcript of a class and get a structured summary, so that students who missed the class can get the main points quickly and I get feedback on my teaching.
- Given a recording (`.mp3 .m4a .wav .mp4`, up to 100 MB) or a transcript (`.txt .vtt`, up to 2 MB), when I upload it, then I get a summary with 7 sections (topics, key concepts, student questions, unclear points, pacing, action items, teaching feedback).
- Given information that is not in the source, then its section says "לא מופיע במקור".
- Given the lecture had comments or polls, then they are added to the prompt as extra signals.
- Links: UC-10; FR-26, FR-27. Status: Implemented.

**CS-21 Download the summary, do not keep the recording.** As a lecturer, I want to download the summary as a file while the recording is not kept, so that I can share the summary and the class audio does not stay anywhere.
- Given a summary, when I download it, then I get `summary_<sid>.md`, and the Excel report has the sheet "סיכום הרצאה".
- Given a recording was uploaded to Gemini, then it is deleted there afterwards, also when the summary fails.
- Given the summary was created, then the database holds only the summary, not the source.
- Links: UC-10; FR-28. Status: Implemented.

### Feature 5: LLM homework review (implemented)

The earlier POC is kept in docs/feature5-homework-poc.md.

**CS-22 Review each submission.** As a lecturer, I want an LLM to review every submission against my criteria, so that I get a first review of many submissions quickly.
- Given an assignment with criteria and submitted public GitHub links, when I press "בדוק הגשות", then each pending submission gets a review with strengths, issues, suggestions and a summary.
- Given a repository that cannot be read, then it is marked "לא ניתן לקרוא" and the others continue.
- Given the prompts, then they contain only labels `S1..Sn`, not student names, URLs or GitHub owners.
- Links: UC-11; FR-29, FR-30. Status: Implemented.

**CS-23 Compare submissions.** As a lecturer, I want a ranking across all submissions, so that I can grade consistently and see what separates them.
- Given the reviews, then one listwise ranking orders all reviewed submissions with a one-sentence reason each, plus common strengths and recurring mistakes.
- Given the tab "📝 מטלות", then I see all submissions with names, ranks, reasons and reviews; the lecture report of the course has the sheet "מטלות".
- Given a wrong course key, then the assignment is not reachable (HTTP 403).
- Links: UC-11; FR-31. Status: Implemented.

#### Student stories

**CS-24 Submit and get a review of my own homework.** As a student, I want to submit my repository and read an LLM review of it, so that I can improve my work.
- Given the assignment link, when I pick my name and submit a public GitHub link before the deadline, then I see "ההגשה נקלטה, <name> ✔".
- Given the review ran, when I open the link on the same phone, then I see my own strengths, issues and suggestions.
- Given another device asks for my review, then HTTP 403 is returned.
- Links: UC-11; FR-29, FR-30, FR-31. Status: Implemented.

**CS-25 See how my work compares to the class.** As a student, I want an anonymized comparison with the other submissions, so that I know where my work stands and which mistakes are common.
- Given the ranking, then I see "k מתוך n", my third (top / middle / bottom), the distribution of thirds, common strengths and recurring mistakes.
- Given the comparison, then it contains no other student's name, review or code.
- Links: UC-11; FR-31. Status: Implemented.

**CS-28 Submit a PDF or a text answer.** As a student, I want to submit my homework as a PDF (or a free-text answer) when the lecturer chose that type, so that handwritten or math solutions can be reviewed too.
- Given an assignment of type PDF, when I upload a real PDF up to 10 MB, then it is accepted; an empty or corrupted file shows "הקובץ לא נקרא, נסו לשמור אותו מחדש".
- Given a PDF that cannot be read, then my review says so and does not invent content.
- Links: UC-11; FR-29, FR-30. Status: Implemented.

**CS-29 Manage assignments safely.** As a lecturer, I want clear deadline messages, duplicate titles blocked and the option to close or delete an assignment, so that I do not publish wrong assignments.
- Given a deadline in the past or more than a year ahead, then I see the exact reason (e.g. "השעה שבחרת (10:00) כבר עברה...") under the field and from the server.
- Given "סגור מטלה", then students cannot submit any more; "מחק מטלה" asks for confirmation and removes the submissions and uploaded files.
- Links: UC-11; FR-29. Status: Implemented.

**CS-30 One login instead of secret links.** As a lecturer, I want to log in and see only my courses on every device, so that I do not have to keep secret course links.
- Given two lecturer accounts, when lecturer B opens lecturer A's course, then the server answers 403.
- Links: UC-14, UC-15; FR-32, FR-35. Status: Implemented (branch feature/accounts).

**CS-31 Check in without picking my name.** As a student, I want to join the course once with a code and then check in without choosing my name, so that nobody can check in as me.
- Given I am enrolled and logged in, when I scan the rotating QR, then I am checked in under my account name; given I am not enrolled, then I am told to enter the join code.
- Links: UC-15; FR-36, FR-37. Status: Implemented (branch feature/accounts).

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
| CS-16 | Student | UC-8 | FR-20, FR-22 | Implemented |
| CS-17 | Lecturer | UC-8 | FR-21, FR-22 | Implemented |
| CS-18 | Lecturer | UC-9 | FR-23, FR-25 | Implemented |
| CS-19 | Student | UC-9 | FR-24 | Implemented |
| CS-20 | Lecturer | UC-10 | FR-26, FR-27 | Implemented |
| CS-21 | Lecturer | UC-10 | FR-28 | Implemented |
| CS-22 | Lecturer | UC-11 | FR-29, FR-30 | Implemented |
| CS-23 | Lecturer | UC-11 | FR-31 | Implemented |
| CS-24 | Student | UC-11 | FR-29, FR-30, FR-31 | Implemented |
| CS-25 | Student | UC-11 | FR-31 | Implemented |
| CS-26 | Lecturer | UC-13 | FR-16 | Implemented |
| CS-27 | Lecturer | UC-13 | FR-16 | Implemented |
| CS-28 | Student | UC-11 | FR-29, FR-30 | Implemented |
| CS-29 | Lecturer | UC-11 | FR-29 | Implemented |
| CS-30 | Lecturer | UC-14, UC-15 | FR-32, FR-35 | Implemented (feature/accounts) |
| CS-31 | Student | UC-15 | FR-36, FR-37 | Implemented (feature/accounts) |
