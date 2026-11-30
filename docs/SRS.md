# Software Requirements Specification (SRS): Smart Classroom Tools

**Course:** Introduction to Software Engineering (OOP / OOD), Ariel University, Ex2
**Team:** Liel Avidor, Sagi Azuz
**Related:** [SoW](SoW.md) · implementation in [`attendance/`](../attendance/)

---

## 1. Introduction

### 1.1 Purpose
This document specifies the requirements of the Smart Classroom Tools.
- **Feature 1 (Smart Verifiable Attendance)** is implemented. Its requirements (FR-1..FR-15) describe the code in `attendance/` as it is.
- **Features 2–5** are *designed, not implemented* (FR-20..FR-31).

### 1.2 Scope
This document follows the scope in the [SoW](SoW.md) §2:
- MVP = attendance.
- Designed only = comments, polls, video summary, homework review.
- Out of scope = integration with Moodle/Zoom/Classroom/"מידע אישי" (Ariel University's student portal), ID numbers (names only), face recognition, storing photos, GPS.

### 1.3 Actors
| Actor | Description | Interface |
|---|---|---|
| **Lecturer** | Opens a lecture, takes the class photo, reads the trust result, downloads the report | `/lecturer` page (laptop or phone) |
| **Student** | Checks in from their own smartphone | `/scan` page (mobile browser) |
| **Projector screen** | Shows the rotating attendance QR, a "join" QR, and the live count | `/projector` page, opened from the lecturer page |
| **Headcount model** | External or local model that returns the number of people in a photo | `HeadcountService` implementations: Gemini, YOLO, OpenCV |

### 1.4 Glossary
| Term | Meaning |
|---|---|
| **Session** | One lecture. It has a 6-hex-character id, a course name, a secret **admin key**, an open/closed state, and an optional headcount. |
| **Admin key** | A random secret created with the session. Only the lecturer's and projector's pages hold it. Lecturer API calls must send it. |
| **Token / token window** | Time is divided into windows of `QR_PERIOD_SECONDS` (default 10 s). The token is the first 12 hex characters of HMAC-SHA256(server secret, `"<session>:<window>"`). It is computed, never stored. |
| **QR payload** | The plain text `ATT:<session>:<token>` shown in the attendance QR. It is not a URL. |
| **Device id** | A random UUID that the scan page creates once and keeps in the phone's browser storage. It identifies the browser, not the person. |
| **Check-in (registration)** | An accepted record of student name + device id + time for a session. |
| **Flag** | A recorded suspicious attempt. Kinds: `device_reuse` (a phone already used for another student) and `name_from_other_device` (a name already checked in from a different phone). |
| **Headcount** | The number of people in the class photo, plus the method used: `gemini`, `yolo`, `opencv` or `manual`. |
| **Tolerance** | The allowed difference between check-ins and headcount: max(2, ⌈10% × headcount⌉). |
| **Trust level** | GREEN (within tolerance), YELLOW (more people than check-ins), RED (more check-ins than people), UNKNOWN (no headcount yet). |
| **Trust score** | 0–100 = min(scans, headcount) / max(scans, headcount) × 100. It is 100 when both are 0. |

---

## 2. Functional requirements: Feature 1, implemented

| ID | Requirement |
|---|---|
| **FR-1 Open session** | The lecturer enters a course name and opens a session. If the field is empty, the lecturer page sends "הרצאה"; if the API request has no `course` at all, the server default is "Lecture". The system returns a new session id and a new random admin key (`POST /api/sessions`). |
| **FR-2 Rotating projector QR** | The projector page shows an attendance QR whose payload is the plain text `ATT:<session>:<token>`. The token changes every `QR_PERIOD_SECONDS` (default 10 s). The page polls the server every second. It also shows a countdown bar, the live check-in count, and a separate "join" QR that holds the URL of the `/scan` page. The "join" QR (a normal URL to `/scan`) uses `PUBLIC_BASE_URL` from `.env` (via `GET /api/config`) when set, else the page's own address; the lecturer page warns when it is opened via localhost and `PUBLIC_BASE_URL` is empty. |
| **FR-3 Token validity** | A token is accepted only in its own window and the next one, so it lives 10–20 s with the default period. It is valid only for the session it was made for. Tokens made with another secret, guessed tokens, and malformed payloads are rejected. |
| **FR-4 Student name selection** | The scan page loads the roster (`GET /api/roster`). The student types part of the first or last name (spaces, punctuation and upper/lower case are ignored) and taps their name in a list of up to 8 large buttons; "Scan" stays disabled until a name is tapped, and editing the text clears the choice. The name is remembered on the phone ("את/ה <name>? [החלף]"); if the server later answers `unknown_student`, the saved name is cleared. The server still checks the exact roster name: a name that is not in the roster is rejected. If the roster file is missing or empty, any name of at least 2 characters is accepted. Known limitation: two students with exactly the same name appear once (the roster drops duplicates), so only one of them can check in - add a distinguishing letter to the CSV. |
| **FR-5 Check-in** | The student scans the projector QR from inside the scan page. The page sends `{qr, student_name, device_id}` to `POST /api/attend`. The server checks, in this order: payload format → student name and device id present (`missing_fields`) → session exists → session open → token valid → name in roster → duplicate rules (FR-6, FR-7). The student sees a success or error message. |
| **FR-6 One check-in per student** | A student can be checked in at most once per session. A re-scan by the same student from the same device is accepted as "already registered", returns success, and is **not** flagged. |
| **FR-7 One student per device** | A device can check in at most one student per session, and both rules below return HTTP 409. **(a)** A device that tries to check in a second student is rejected and a `device_reuse` flag is recorded. **(b)** A name already checked in from another device is rejected and a `name_from_other_device` flag is recorded. The flag is kept even though the check-in is rejected. The same device may check in to different sessions. |
| **FR-8 Lecturer authorization** | The QR, status, headcount, close and report endpoints require the session's admin key, in the `X-Admin-Key` header or the `?key=` parameter. Without a valid key they return HTTP 403. |
| **FR-9 Live status** | The lecturer page shows these values and refreshes every 2 s (`GET /status`): number of check-ins, roster size, headcount and its method, trust level/score/message, number of flags, and the last 8 names checked in. |
| **FR-10 Photo headcount** | The lecturer uploads a class photo (up to 15 MB). The configured provider (`HEADCOUNT_PROVIDER` = `auto` / `gemini` / `yolo` / `opencv`) returns the number of people, and the number and method are saved. `auto` means: Gemini if an API key is set, else YOLO if installed and it loads, else OpenCV. If counting fails (e.g. Gemini overloaded or timeout), the lecturer gets an error that suggests manual entry; the system does not switch to another model at runtime. The Gemini model and thinking level are set in `.env` (`GEMINI_MODEL`, `GEMINI_THINKING`). A photo over 15 MB is refused with a JSON error (HTTP 413, "התמונה גדולה מדי"). |
| **FR-11 Manual headcount** | The lecturer can type the headcount instead. It must be a non-negative integer, otherwise it is rejected ("מספר לא תקין"; an empty field gets "יש להזין מספר"). It is saved with method `manual` and replaces any earlier value. |
| **FR-12 Trust evaluation** | From the number of check-ins and the headcount, the system computes the tolerance max(2, ⌈10%⌉): RED if check-ins − headcount > tolerance, YELLOW if headcount − check-ins > tolerance, else GREEN, and UNKNOWN when there is no headcount. It also computes the trust score and a Hebrew explanation. With RED, the lecturer page and the Excel summary add the hint "ייתכן שהספירה מהתמונה חסרה – מומלץ לצלם שוב מזווית שרואים את כל השורות" (the photo may have missed people). |
| **FR-13 Close registration** | The lecturer can close a session. After that, check-ins are rejected with code `closed` and the projector dims the QR and shows "registration closed". |
| **FR-14 Excel report** | The lecturer downloads `attendance_<session>.xlsx` (Hebrew, right-to-left) with three sheets. **Summary:** course, session id, open time, roster size, check-ins, headcount, method, tolerance, score, coloured status, explanation, flag count. **Attendance:** every roster student marked present (with scan time) or absent, plus checked-in names not in the roster, marked as such. **Flags:** time, kind and detail of each flag. |
| **FR-15 Online spreadsheet** | The lecturer opens a live "online spreadsheet" page (`/sheet`, opened from the lecturer page; session id and admin key in the URL `#hash`). It shows a table of ALL roster students (number, name, present/absent, check-in time, note "לא ברשימת הקורס" for checked-in names not in the roster), the counts (present / absent / total, scans, headcount) and the trust status (level, score, message, retake hint). It refreshes every 3 s (and at once when the tab becomes visible). A "הורדת CSV" button downloads the same table as `attendance_<session>.csv` (UTF-8 with BOM, opens in Google Sheets / Excel; cells that start like a formula get a leading `'`). Both endpoints need the admin key (403 otherwise). The Excel report (FR-14) is the offline copy of the same table. |

## 3. Functional requirements: Features 2–5, designed, not implemented

> **Status: Designed, not implemented.** These requirements reuse the existing building blocks:
> - the session id and the "join" QR, so there is no login;
> - the device id, to limit repeats;
> - the admin key for lecturer actions;
> - the Strategy pattern, so the LLM/ML provider can be replaced.

**Feature 2: Comments and suggestions**
| ID | Requirement |
|---|---|
| FR-20 | During an open session, a student can send a short text comment or question from the scan page. It is anonymous by default, and the length is limited (e.g. 280 characters). |
| FR-21 | The lecturer sees the session's comments in a live list on the lecturer page, newest first. |
| FR-22 | Students can still add comments after the lecture until the lecturer closes the session ("offline" feedback). Comments are exported as an extra sheet in the report. |

**Feature 3: On-the-spot polls**
| ID | Requirement |
|---|---|
| FR-23 | The lecturer creates a poll: one question and 2–4 options. Only one poll is active per session. |
| FR-24 | Students answer from the scan page. Each device has one vote per poll. |
| FR-25 | The lecturer and projector show live result counts. The lecturer can close the poll and include the results in the report. |

**Feature 4: ML summary of a recorded class**
| ID | Requirement |
|---|---|
| FR-26 | The lecturer uploads a transcript file exported manually from Zoom, Meet or Classroom (e.g. `.vtt` / `.txt`). There is no API integration with these platforms. |
| FR-27 | The system sends the transcript to an LLM through a replaceable summarizer interface and returns a structured summary: main topics, key points, open questions. |
| FR-28 | The lecturer can download the summary as a Markdown or text file. The transcript is not stored after the summary is created. |

**Feature 5: LLM homework review**
| ID | Requirement |
|---|---|
| FR-29 | The lecturer provides a list of submissions (repository URLs or uploaded files) and a short rubric. A student can also submit their own repository URL or files for a review against the lecturer's rubric (the student picks their name from the roster, as in check-in). |
| FR-30 | For each submission, the system produces an LLM review against the rubric: strengths, issues, suggestions. |
| FR-31 | The system produces a comparison across submissions (rubric scores side by side, similar solutions highlighted). Visibility: the **lecturer** sees all reviews and the identified comparison table and can export it as an Excel file; each **student** sees only their **own** review plus an **anonymized class comparison** (rubric score distribution, common strengths, recurring mistakes, where their work stands) with no other student's name, review or code. |

---

## 4. Non-functional requirements

| ID | Category | Requirement |
|---|---|---|
| **NFR-1** | Usability (student) | One mobile page, no installation, no login. A student whose name is saved checks in with one tap ("Scan") plus pointing the camera. Hebrew, right-to-left. |
| **NFR-2** | Usability (lecturer) | The whole lecturer flow is on one page in four numbered steps: live scans → photo → trust check → report. Hebrew, right-to-left. |
| **NFR-3** | Privacy (photo) | The class photo is processed in memory and never written to disk or database. Only the number and method are stored. No face recognition or identification is performed. |
| **NFR-4** | Privacy (data) | No ID numbers are stored: the roster holds names only, and the device id is a random UUID. The real roster (`roster/students.csv`) and secrets (`.env`) are git-ignored and never committed. |
| **NFR-5** | Security (tokens) | Tokens use HMAC-SHA256 with a server secret (`SECRET_KEY`) and are compared with `hmac.compare_digest`, which takes constant time. The secret never reaches the browser. |
| **NFR-6** | Security (access) | Lecturer endpoints require a per-session admin key generated with Python's `secrets` module, compared with `hmac.compare_digest` (constant time). Phones reach the server only over HTTPS (cloudflared). |
| **NFR-7** | Performance (targets) | Targets, not measured yet: check-in response under 1 s on the class network; report generation under 2 s for 104 students; automatic headcount under 30 s. The Gemini request has a hard timeout of 90 s. Measured: automatic headcount 5–23 s per photo (mean 11.6 s) with `gemini-3.5-flash-lite` + thinking `high`; 7.4–8.6 s through the real endpoint ([headcount-results.md](headcount-results.md) §7). Check-in and report times: TBD. |
| **NFR-8** | Concurrency | The server runs threaded, and all database writes go through one lock, so simultaneous check-ins cannot break the duplicate rules. Target: a full class of 104 students checks in within 2 minutes. Measured: TBD. |
| **NFR-9** | Portability | Python 3 + `pip install -r requirements.txt`. One SQLite file, no database server, no Docker. Runs on Windows, macOS and Linux. YOLO is an optional extra install. |
| **NFR-10** | Maintainability | Thin HTTP layer (`app.py`) over core classes, each with a single responsibility. Strategy + Factory for headcount, so a provider can be added without changing other code. Dependencies are injected through `create_app(...)`. |
| **NFR-11** | Testability | 250 automated pytest tests (unit + API integration + docs traceability) must pass before every commit. Time and the headcount model are injectable, so tests need no sleeping and no ML model. |
| **NFR-12** | Demo reliability | Fallbacks need no internet or API key: manual headcount and OpenCV. Sessions survive a server restart because they are in SQLite, and the lecturer page restores the open lecture from browser storage. A recorded backup video of the flow is part of the demo plan (TBD). |

---

## 5. Threats and mitigations

| # | Threat | Mitigation in the system | Requirement | Residual risk |
|---|---|---|---|---|
| T1 | A photo of the QR is sent to a friend at home | The token changes every 10 s and is valid for at most 20 s | FR-2, FR-3 | A friend on a live video call could scan in time. The headcount then shows RED (T6). |
| T2 | A student scans with the normal phone camera, or a QR from another source | The payload is plain text `ATT:...`, not a URL. Only the scan page sends it, and malformed payloads are rejected (`bad_qr`). | FR-2, FR-5 | — |
| T3 | Fetching the current token from home through the API | The QR endpoint requires the session's admin key (403 otherwise). Tokens can't be computed without the server secret. | FR-8, NFR-5 | If the projector browser is not full-screen, its URL (which holds the key) may be visible on screen. Use full-screen. |
| T4 | One phone checks in several friends | One student per device per session; rejected attempts are flagged | FR-7a | Clearing browser data or using another browser creates a new device id. Caught by the headcount (T6). |
| T5 | A name is checked in again from a second device | One check-in per student; rejected and flagged `name_from_other_device` | FR-6, FR-7b | — |
| T6 | More check-ins than people in the room (any remaining trick) | Photo headcount + trust evaluation; RED when check-ins exceed the headcount beyond the tolerance | FR-10..FR-12 | Small frauds within the tolerance (±2 or ±10%) are not detected. |
| T7 | The admin key leaks from the Excel download link (`report.xlsx?key=...`), e.g. through the browser history | The key is random per lecture (not reused), compared in constant time, and the link is opened only on the lecturer's own device | FR-8, NFR-6 | **Known limitation, accepted for the KISS demo:** anyone who later reads that browser history can use the key of that one lecture. |

---

## 6. Traceability
Each FR above is mapped to the automated tests in `attendance/tests/` in [`docs/testing-strategy.md`](testing-strategy.md). FRs that are checked only manually (e.g. camera scanning on real phones) are marked as such there. `tests/test_docs_traceability.py` checks automatically that every FR appears in that document.
