# Main Software Components: Smart Classroom Tools

**Related:** [SoW](SoW.md) · [SRS](SRS.md) · [Use cases](use-cases.md) · [Diagrams](diagrams.md) · implementation in [`attendance/`](../attendance/)

## 1. Architecture at a glance

One laptop runs a Flask server (Python) with one SQLite file. Phones and the projector reach it through a cloudflared HTTPS tunnel. The HTTP layer (`app.py`) is thin: it reads the request, calls the core classes in `core/`, and returns JSON or a file. All rules live in `core/`. Courses and features 2–5 are **feature modules** in `features/`: each one adds its own Flask Blueprint, its own SQLite tables and (optionally) extra Excel sheets, and its page scripts in `static/plugins/`. `app.py` loads them automatically.

```
 Student phone (scan.html, homework.html) ─┐
 Projector (projector.html)                ├─ HTTPS ─ cloudflared ─ Flask app.py ─┬─ TokenManager
 Lecturer (lecturer.html, sheet.html,      │   (pages load static/plugins.js →     ├─ AttendanceRegistry ─ SQLite (attendance.db)
           tabs in lecturer.html)         ─┘    static/plugins/<feature>.<page>.js) ├─ Roster ─ roster/students.csv
                                                                                   ├─ HeadcountService ─ Gemini API / YOLO / OpenCV
                                                                                   ├─ TrustEvaluator
                                                                                   ├─ AttendanceSheet (online sheet + CSV)
                                                                                   ├─ ReportGenerator (openpyxl) ◄─ extra sheets (ctx.report_sheets)
                                                                                   └─ features/ (register(app, ctx), own Blueprint + tables in the same SQLite file)
                                                                                       ├─ courses.py  ─ CourseRegistry, CourseSummary
                                                                                       ├─ comments.py ─ CommentBoard
                                                                                       ├─ polls.py    ─ PollRepository
                                                                                       ├─ summary.py  ─ LectureSummarizer, SummaryStore ─ core/llm.py ─ Gemini (+ Files API)
                                                                                       └─ homework.py ─ HomeworkRepository, HomeworkReviewer ─ GitHub REST API + core/llm.py
```

## 2. Components

| Component | File | Responsibility | Interface (main operations) | Depends on |
|---|---|---|---|---|
| **Lecturer page** | `static/lecturer.html` | Open a lecture; show live scans, headcount, trust and flags (polls every 2 s); upload photo or type a manual count; close registration; download report. Keeps `{sid, key, course}` in `localStorage`. | Calls `POST /api/sessions`, then `/status`, `/headcount`, `/close`, `/report.xlsx` with `X-Admin-Key` (or `?key=` for the report link) | Flask API |
| **Projector page** | `static/projector.html` | Show the "join" QR (URL of `/scan`), the rotating attendance QR, a countdown bar and the live count. Gets sid and key from the URL `#hash`. Never computes tokens. | Polls `GET /api/sessions/<sid>/qr` every 1 s | Flask API, qrcode.js (CDN) |
| **Online sheet page** | `static/sheet.html` | FR-15: live table of all roster students (present/absent, time), counts and trust status; refreshes every 3 s; "הורדת CSV" button. Opened from the lecturer page (sid + key in the `#hash`). | Calls `/api/sessions/<sid>/sheet` | Flask API |
| **Scan page** | `static/scan.html` + `static/name_match.js` | Name search with up to 8 tappable name buttons (rules mirrored in `core/name_search.py`); Scan disabled until a name is tapped; remembers name and a random device UUID in `localStorage`; scans the QR with the camera inside the page; shows the server's answer. | `GET /api/roster`, `POST /api/attend` | Flask API, html5-qrcode (CDN), HTTPS for the camera |
| **Flask API** | `app.py` | Composition root (`create_app(db_path, roster_path, secret, counter, period)` wires all objects; dependency injection for tests). Routes, admin-key check, one JSON error format `{ok:false, code, error}`, lazy creation of the headcount counter, 15 MB upload limit. | HTTP routes (table in §3) | All core classes |
| **TokenManager** | `core/token_manager.py` | HMAC-SHA256 time-window tokens. Token = first 12 hex chars of HMAC(secret, `"<session>:<window>"`); window = `QR_PERIOD_SECONDS` (default 10 s); current and previous window accepted; constant-time compare. Nothing stored. Clock is injectable. | `current_token(sid)`, `qr_payload(sid)` → `ATT:<sid>:<token>`, `is_valid(sid, token)`, `seconds_left()`, `parse_payload(text)` (static), `period` | `SECRET_KEY` |
| **AttendanceRegistry** | `core/registry.py` | Repository; the only class that knows SQL. Sessions, registrations and flags. Enforces one check-in per student and one student per device per session; records flags; one lock for all writes (threaded server). | `create_session(course)`, `get_session(sid)`, `close_session(sid)`, `set_headcount(sid, n, method)`, `register(sid, name, device)` (raises `RegistrationError` with code `already_registered` / `name_taken` / `device_used`), `registrations(sid)`, `count(sid)`, `flags(sid)`, `add_flag(...)`. Data classes: `AttendanceSession`, `Registration`, `Flag`. | SQLite |
| **Roster** | `core/roster.py` | Course student names (names only). Loads `roster/students.csv` (column `name`, or first column), normalises whitespace, drops blanks/duplicates. Empty or missing file = any name accepted. | `Roster.from_csv(path)`, `names`, `contains(name)`, `is_empty()` | CSV file (git-ignored) |
| **HeadcountService** (Strategy) | `core/headcount.py` | Abstract interface: photo bytes in → number of people out. Photos are processed in memory only; no identification. | `count(image_bytes) -> int`, `name` | — |
| ├ `GeminiCounter` | | Vision LLM via the Gemini REST API (`gemini-3.5-flash-lite` with thinking level `high` by default = `DEFAULT_GEMINI_MODEL` / `DEFAULT_GEMINI_THINKING`, override with `GEMINI_MODEL` / `GEMINI_THINKING`). Downsizes to JPEG (max side 1600), 90 s timeout, parses the first integer (`parse_count`). | `name = "gemini"` | `GEMINI_API_KEY`, internet |
| ├ `YoloCounter` | | Offline person detection (YOLOv8n, class 0 = person, confidence 0.25). Optional install (`ultralytics`). | `name = "yolo"` | ultralytics, Pillow |
| ├ `OpenCVFaceCounter` | | Baseline Haar frontal-face detection (detection only). | `name = "opencv"` | opencv-python |
| ├ `build_counter(provider)` | | Factory from `HEADCOUNT_PROVIDER`: `gemini` / `yolo` / `opencv`, or `auto` = Gemini if a key is set, else YOLO if installed, else OpenCV. | returns a `HeadcountService` | env settings |
| └ Manual fallback | `app.py` | Not a class: `POST .../headcount` with `count` stores the number with method `manual`. Also suggested in the error message when a counter fails (HTTP 502 `headcount_failed`). | form/JSON field `count` | AttendanceRegistry |
| **TrustEvaluator** | `core/trust.py` | Business rule: tolerance = max(2, ⌈10% × headcount⌉); scans − heads > tol → RED, heads − scans > tol → YELLOW, else GREEN; no headcount → UNKNOWN. Score = min/max × 100. Hebrew message. Never raises. | `evaluate(scans, headcount) -> TrustResult(level, score, scans, headcount, tolerance, message)`, `tolerance_for(headcount)` | — |
| **AttendanceSheet** | `core/sheet.py` | The attendance table of one lecture: whole roster in order, then checked-in names not in the roster (note); counts; CSV with BOM, formula-like names neutralized. Shared by the online sheet and the Excel Attendance sheet, so both always show the same rows. No HTTP, no SQL. | `rows(roster, registrations)` → `SheetRow` list, `summary(rows)`, `to_csv(rows)` | Roster, Registration |
| **ReportGenerator** | `core/report.py` | Excel workbook (Hebrew, RTL) in memory: סיכום (Summary), נוכחות (Attendance: whole roster present/absent + names not in roster), התראות (Flags). Status row coloured like the lecturer screen. | `build(session, registrations, flags, roster, trust) -> bytes` | openpyxl, TrustResult |
| **Feature loader** | `app.py` + `features/__init__.py` | Every `features/<name>.py` with `register(app, ctx)` is imported at start-up. `ctx` gives a feature the shared objects (`registry`, `roster`, `db_path`, `admin_session`, `is_checked_in`, `err`) and two hooks: `ctx.report_sheets` (callables `sid → [(title, headers, rows)]`, added to the Excel report) and `ctx.lecture_signals` (callables `sid → text`, extra input for the lecture summary). | `register(app, ctx)`; `GET /api/plugins?page=<page>` lists `static/plugins/*.<page>.js` | Flask Blueprints |
| **Plugin loader (browser)** | `static/plugins.js` | Loaded by every page. `ATT_LOAD_PLUGINS(page)` adds the feature scripts; pages announce their context with `ATT_EMIT("lecture" / "checkin" / "course", data)` and scripts listen with `ATT_ON` (runs at once if the event already happened); `ATT_CARD(id, title)` creates a card; `escapeHtml(s)` for XSS-safe HTML (the scripts use `textContent`). | `ATT_ON`, `ATT_EMIT`, `ATT_CARD`, `ATT_LOAD_PLUGINS`, `escapeHtml` | — |
| **Course tab (lecturer page)** | `static/lecturer.html` (tab "📊 הקורס"; `/course` opens it) | FR-16: course lectures (with report links) + attendance summary across lectures; "סיכום קורס" Excel; hosts the homework card. Course id + key in the `#hash`. | `GET /api/courses/<cid>`, `/report.xlsx` | Flask API |
| **Homework page** | `static/homework.html` | FR-29/31: student page `/homework/<id>`: criteria + deadline, name picker, GitHub link + note, "הבדיקה שלי" (own review + anonymized comparison). | `/api/homework/<id>/info`, `/submit`, `/mine` | Flask API |
| **CourseRegistry** | `core/courses.py` (+ `features/courses.py`) | Repository for courses (`courses`) and the link lecture → course (`course_sessions`); random course key; constant-time key check. A lecture without a link is an old lecture and still works. | `create_course(name)`, `get(cid)`, `check_key(cid, key)`, `add_session(cid, sid)`, `session_ids(cid)`, `course_of(sid)` | SQLite |
| **CourseSummary** | `core/courses.py` | Attendance across the lectures of a course: one row per roster student, ✔ per lecture, total, percent; Excel "סיכום קורס" (RTL). No SQL. | `headers(titles)`, `rows(names, lectures_present)`, `workbook(headers, rows)` | openpyxl |
| **CommentBoard** | `core/comments.py` (+ `features/comments.py`, `static/plugins/comments.*.js`) | FR-20..22: comments per lecture (`comments_items`, `comments_projector`); 1–300 chars; one message per device per 10 s (injectable clock); anonymous = hidden from the class only; projector items; Excel rows; summary signal. | `add(...)` (raises `CommentError` code/status), `list`, `set_answered`, `set_projector`, `projector_items`, `report_rows`, `signal_text` | SQLite |
| **PollRepository** | `core/polls.py` (+ `features/polls.py`, `static/plugins/polls.*.js`) | FR-23..25: polls and votes (`polls_polls`, `polls_votes` with UNIQUE per device and per name); question ≤200, 2–5 unique options ≤80; one active poll per lecture; results with percent; Excel rows; summary signal. | `create`, `close`, `active`, `vote` (raises `PollError`), `results`, `report_rows`, `signal_text` | SQLite |
| **LectureSummarizer** | `core/lecture_summary.py` (+ `features/summary.py`, `static/plugins/summary.lecturer.js`) | FR-26..28: transcript → Gemini text prompt; recording → Gemini Files API upload → wait ACTIVE → generate → delete (always). 7 sections, "לא מופיע במקור", signals from comments/polls. HTTP functions injectable. Helpers: `classify_upload`, `decode_transcript`, `clean_vtt`, `build_prompt`, `normalize`, `to_markdown`. | `summarize_transcript(text, signals)`, `summarize_recording(data, mime, name, signals)` | `core/llm.py`, Gemini |
| **SummaryStore** | `core/lecture_summary.py` | Stores only the summary JSON, source type, time and duration (`summary_results`). | `save(...)`, `latest(sid)` | SQLite |
| **HomeworkRepository** | `core/homework.py` (+ `features/homework.py`, `static/plugins/homework.course.js`) | FR-29/31: assignments (`hw_assignments`) and submissions (`hw_submissions`); validation, deadline, one submission per name, replace only from the same device until reviewed; the student view (own review + anonymized comparison, thirds). | `create_assignment`, `assignments`, `submit` (raises `HomeworkError`), `submissions`, `save_review`, `set_comparison`, `student_view` | SQLite |
| **HomeworkReviewer** | `core/homework.py` | FR-30/31: for each pending submission read README + up to 8 files from GitHub (`tools/homework_review_poc.fetch_repo`, optional `GITHUB_TOKEN`), one Gemini review (label `S1..Sn`, data guard); then one listwise ranking over scrubbed, anonymized reviews → rank, reason, common strengths, recurring mistakes. GitHub and Gemini injectable. | `review(repo, assignment)` | GitHub REST API, `core/llm.py` |
| **LLM helper** | `core/llm.py` | One Gemini `generateContent` call shared by the summary and the homework review; same settings as the headcount (`GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_THINKING`); JSON mode; errors (`LLMError`) never contain the key. | `generate(parts, json_mode)`, `generate_json(parts)`, `gemini_settings()` | Gemini REST API |
| **SQLite** | `attendance.db` (`DB_PATH`) | Persistence: tables `sessions`, `registrations` (PK `session_id, student_name`), `flags`; each feature adds its own tables in the same file (`courses`, `course_sessions`, `comments_*`, `polls_*`, `summary_results`, `hw_*`). Sessions survive a server restart. | SQL via the repositories only | Python standard library |
| **Gemini API** (external) | — | Returns the number of people in the photo (prompt asks for a single integer only); writes the lecture summary and the homework reviews / ranking; the Files API holds an uploaded recording during the summary only. | HTTPS `POST .../models/<model>:generateContent`, `.../upload/v1beta/files` | Internet, free-tier key |
| **GitHub REST API** (external) | — | Reads the README and source files of public homework repositories. | HTTPS `GET api.github.com/repos/...` | Internet; `GITHUB_TOKEN` optional (needed for private repos / higher rate limit) |
| **cloudflared tunnel** (external tool) | — | Gives the laptop a public `https://...trycloudflare.com` address, required for the phone camera. | `cloudflared tunnel --url http://localhost:5000` | Internet |

## 3. API endpoints (from `app.py`)

| Method | Path | Called by | Purpose | Auth |
|---|---|---|---|---|
| GET | `/` | Browser | Redirect to `/lecturer` | None |
| GET | `/lecturer` | Lecturer | Lecturer page | None |
| GET | `/projector` | Projector (opened from lecturer page) | Projector page; sid and key in `#hash` | None (the page's API calls need the key) |
| GET | `/scan` | Student | Scan page | None |
| GET | `/sheet` | Lecturer (opened from lecturer page) | Online spreadsheet page; sid and key in `#hash` | None (the page's API calls need the key) |
| GET | `/static/<path>` | All pages | `style.css` etc. | None |
| GET | `/api/roster` | Scan page | `{names: [...]}` for the name picker | None (names only) |
| POST | `/api/attend` | Scan page | Check-in, body `{qr, student_name, device_id}`. Errors: `bad_qr`, `missing_fields`, `no_session` (404), `closed`, `expired`, `unknown_student` (400); `name_taken`, `device_used` (409); `already_registered` returns 200 ok | None (protected by the token) |
| POST | `/api/sessions` | Lecturer page | Open a lecture, body `{course}`; returns `session_id`, `admin_key`, `course` | None |
| GET | `/api/sessions/<sid>/qr` | Projector page | Current payload, `seconds_left`, `period`, `closed`, `scans` | Admin key (403 otherwise) |
| GET | `/api/sessions/<sid>/status` | Lecturer page | Scans, roster size, headcount + method, trust, flag count, last 8 names | Admin key |
| POST | `/api/sessions/<sid>/headcount` | Lecturer page | Manual `count` (form or JSON) or multipart `photo` counted by the model; 502 `headcount_failed` on model error; 413 `too_large` (JSON) for a photo over 15 MB; empty `count` → 400 "יש להזין מספר" | Admin key |
| POST | `/api/sessions/<sid>/close` | Lecturer page | Close registration | Admin key |
| GET | `/api/sessions/<sid>/report.xlsx` | Lecturer page (link) | Download `attendance_<sid>.xlsx` | Admin key (`?key=` works for a plain link) |
| GET | `/api/sessions/<sid>/sheet` | Online sheet page | FR-15: `{course, closed, summary{total, present, absent, scans, headcount}, trust, rows[]}` | Admin key |
| GET | `/api/sessions/<sid>/sheet.csv` | Online sheet page (button) | Download `attendance_<sid>.csv` | Admin key (`?key=` works for a plain link) |
| GET | `/api/plugins?page=<page>` | All pages (`plugins.js`) | List of feature scripts `static/plugins/*.<page>.js` | None |
| GET | `/course` | Lecturer | Lecturer page opened on the tab "📊 הקורס"; course id and key in `#hash` | None (the page's API calls need the course key) |
| POST | `/api/courses` | Lecturer page | FR-16: create a course `{name}` → `course_id`, `course_key` | None |
| POST | `/api/courses/<cid>/sessions` | Lecturer page | FR-16: open a lecture in the course `{title}` → `session_id`, `admin_key` | Course key (`X-Course-Key` or `?key=`) |
| GET | `/api/courses/<cid>` | Course page | FR-16: lectures + attendance summary across lectures | Course key |
| GET | `/api/courses/<cid>/report.xlsx` | Course page (link) | FR-16: `course_<cid>.xlsx`, sheet "סיכום קורס" | Course key |
| POST | `/api/comments/<sid>` | Scan page | FR-20: send a comment `{name, device_id, text, anonymous}`; 403 not checked in, 429 too fast | Check-in (name + device) |
| GET | `/api/comments/<sid>` | Lecturer page | FR-21: all comments + projector state | Admin key |
| POST | `/api/comments/<sid>/<id>/answered` | Lecturer page | FR-21: mark / toggle answered | Admin key |
| GET / POST | `/api/comments/<sid>/projector` | Projector / lecturer page | FR-21: show-on-projector state and the latest 5 unanswered comments (anonymous names hidden) | Admin key |
| POST | `/api/polls/<sid>` | Lecturer page | FR-23: open a poll `{question, options}`; 409 if one is active | Admin key |
| POST | `/api/polls/<sid>/<poll_id>/close` | Lecturer page | FR-23: close the poll | Admin key |
| GET | `/api/polls/<sid>/results` | Lecturer page, projector | FR-25: all polls with votes and percent | Admin key |
| GET | `/api/polls/<sid>/active` | Scan page | FR-24: the active poll (question + options) or `null` | None |
| POST | `/api/polls/<sid>/<poll_id>/vote` | Scan page | FR-24: vote `{name, device_id, option}`; 409 already voted / closed | Check-in (name + device) |
| POST | `/api/summary/<sid>` | Lecturer page | FR-26/27: multipart `file` (recording ≤100 MB or transcript ≤2 MB) → summary; 502 on LLM error | Admin key |
| GET | `/api/summary/<sid>` | Lecturer page | FR-28: the latest summary | Admin key |
| GET | `/api/summary/<sid>.md` | Lecturer page (link) | FR-28: `summary_<sid>.md` | Admin key |
| GET | `/homework/<aid>` | Student | FR-29: homework page | None |
| POST / GET | `/api/courses/<cid>/assignments` | Course page | FR-29: create / list assignments | Course key |
| GET | `/api/courses/<cid>/assignments/<aid>` | Course page | FR-31: all submissions with names, reviews, ranks | Course key (and the assignment must belong to the course) |
| POST | `/api/courses/<cid>/assignments/<aid>/review` | Course page | FR-30/31: run the review + ranking (synchronous); 409 if already running | Course key |
| GET | `/api/homework/<aid>/info` | Homework page | FR-29: title, criteria, deadline | None |
| POST | `/api/homework/<aid>/submit` | Homework page | FR-29: `{name, device_id, repo_url, text}` | None (roster name; device id) |
| GET | `/api/homework/<aid>/mine?name=..&device_id=..` | Homework page | FR-31: own review + anonymized comparison | Same device as the submission (403 otherwise) |

The admin key is accepted in the `X-Admin-Key` header or the `?key=` query parameter; the course key in `X-Course-Key` or `?key=`.

## 4. Configuration (`attendance/.env`, git-ignored)

`SECRET_KEY` (HMAC secret; random per run if missing), `QR_PERIOD_SECONDS` (default 10), `HEADCOUNT_PROVIDER` (default `auto`), `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_THINKING`, `GITHUB_TOKEN` (optional, homework review), `PUBLIC_BASE_URL`, `DB_PATH`, `ROSTER_PATH`, `PORT` (default 5000). Real environment variables override the file.

## 5. Feature modules (features 2–5 and courses)

**Status: Implemented.** Each feature plugs into the same layering without editing `app.py` or the other features: one file in `features/` (HTTP only), the rules in one or two `core/` classes with their own tables, one or more page scripts in `static/plugins/`, and optional hooks (Excel sheet, summary signal). This let the features be built in parallel (one git worktree each), each mostly in its own new files, to avoid merge conflicts.

| Feature | Module + page scripts | Core classes | Excel sheet / hooks | FR |
|---|---|---|---|---|
| Courses | `features/courses.py`, `static/lecturer.html` (tab "📊 הקורס") | `CourseRegistry`, `CourseSummary` | course Excel "סיכום קורס" | FR-16 |
| 2 Comments | `features/comments.py`, `plugins/comments.{scan,lecturer,projector}.js` | `CommentBoard` | "הערות"; summary signal | FR-20..FR-22 |
| 3 Polls | `features/polls.py`, `plugins/polls.{scan,lecturer,projector}.js` | `PollRepository` | "סקרים"; summary signal | FR-23..FR-25 |
| 4 Lecture summary | `features/summary.py`, `plugins/summary.lecturer.js` | `LectureSummarizer`, `SummaryStore` (+ `core/llm.py`) | "סיכום הרצאה"; reads the signals | FR-26..FR-28 |
| 5 Homework review | `features/homework.py`, `static/homework.html`, `plugins/homework.course.js` | `HomeworkRepository`, `HomeworkReviewer` (+ `core/llm.py`) | "מטלות" (lectures of the course) | FR-29..FR-31 |

## 6. Alternative architecture considered: Sagi's platform prototype (Docker/Postgres/React) – why rejected (KISS)

Sagi built a full-platform prototype. It is kept in the repository in [`alternative-platform/`](../alternative-platform/README.md) (`backend/`, `frontend/`, `docker-compose.yml`) as a prototype only; it is not part of the deliverable and is not used by the demo.

| | Platform prototype (rejected) | Attendance module (selected) |
|---|---|---|
| Runtime | 6 Docker services, PostgreSQL, Redis, MinIO, React frontend | Python + Flask, one SQLite file, plain HTML/JS |
| Scope | Over-scoped: GPS location checks, Moodle sync, a QR that rotates every ~500 ms | Feature 1 end to end + courses + features 2–5 as small feature modules |
| Fit to the assignment | Conflicts with KISS and with "no Moodle integration" | KISS, "design only what can be implemented", runs on any laptop |

**Decision:** the KISS attendance module (see also [SoW §9](SoW.md#9-alternatives-considered)).

**Accounts (branch feature/accounts):** `core/accounts.py` (`UserRepository`, `LoginThrottle`) + `features/accounts.py` (login / register / logout, `/` per role, student dashboard) + course ownership, join code and enrollment in `core/courses.py` / `features/courses.py` (one access rule `ctx.course_access` used by every course and assignment endpoint). Concepts (role-based dashboards, RBAC, honest empty / error states, a demo environment) were taken from Sagi Azuz's platform prototype and design brief (`alternative-platform/`); no code was reused.

**Complementary, not competing:** Sagi's platform prototype (`alternative-platform/`: `backend/`, `frontend/`, Docker) is **complementary infrastructure**, not a competitor: what is in its code is a login layer (passwords hashed with bcrypt + JWT tokens), roles and permissions (RBAC), and courses / lessons / tutorial groups; it also contains endpoints for polls and comments and 9 test files (63 test functions) that we did not run. We kept our KISS module for the demo. Future work: connect our features to his login / roles layer instead of the secret course and admin keys.
