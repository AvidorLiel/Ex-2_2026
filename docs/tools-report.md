# Tools Report: tools we tested in real life

**Course:** Introduction to Software Engineering (OOP / OOD), Ariel University, Ex2
**Team:** Liel Avidor, Sagi Azuz
**Related:** [SoW](SoW.md) · [SRS](SRS.md) · [Testing strategy](testing-strategy.md) · [Headcount results](headcount-results.md) · implementation in [`attendance/`](../attendance/)

---

This report lists the tools used to build and demo Feature 1 (Smart Verifiable Attendance) and the implemented features 2–5 (§15–§18), why each one was chosen, how we tested it, and what really happened. Only results that we observed are written here. Anything not tested yet is marked **TBD**.

## Summary

| # | Tool | Used for | Decision |
|---|---|---|---|
| 1 | html5-qrcode 2.3.8 | Scanning the QR with the phone camera inside the web page | Used |
| 2 | qrcodejs 1.0.0 | Drawing the rotating QR on the projector page | Used |
| 3 | Flask | Web server and HTTP API (`create_app`) | Used |
| 4 | SQLite | Storage of sessions, check-ins and flags (one local file) | Used |
| 5 | openpyxl | Excel report (Hebrew, right-to-left, 3 sheets) | Used |
| 6 | Gemini / OpenCV / YOLO | Counting people in a class photo | Gemini `gemini-3.5-flash-lite` + thinking `high` by default; manual count as the fallback |
| 7 | cloudflared | HTTPS quick tunnel so phone cameras work | Used (chosen over ngrok) |
| 8 | pytest | Automated tests, TDD, docs traceability | Used |
| 9 | Claude Code | AI coding assistant, with a human in the loop | Used |
| 10–11 | Real-device testing | Found two bugs that automated tests did not find | Both fixed |
| 12 | Docker / Postgres / Redis / React prototype | Full-platform alternative architecture | Rejected (KISS) |
| 13 | GitHub REST API + Gemini (POC) | Feature 5: LLM review of 3 real homework repos | Works (5–8 s per repo); grades not usable as grades |
| 14 | Gemini (POC) on the lecturer's Zoom summary | Feature 4: restructure a class summary into our designed format | Works (8.2 s); cannot recover what the summary lost |
| 15 | Gemini Files API | Feature 4 (implemented): summary of a real lecture recording | Used: ~30.6 MB .mp4 in 62.0 s; file deleted afterwards (DELETE 200, then GET 403) |
| 16 | GitHub REST API + Gemini listwise ranking | Feature 5 (implemented): review + ranking of submissions | Used: 3 repos in 52.7 s; ranking separates what the absolute grades did not |
| 17 | Headless Microsoft Edge | Syntax-check all JS and catch console errors on every page (Node is not installed) | Used: 6 pages, no console errors |
| 18 | Flask Blueprints + plugin architecture | Courses and features 2–5 as separate modules | Used: features built in parallel worktrees, each mostly in its own new files |

---

## 1. html5-qrcode

**Purpose.** The student scans the projector's QR from inside our scan page (`attendance/static/scan.html`), not with the phone's camera app. This way the page knows which student is scanning and sends the token to the server.

**Alternatives considered.** Scanning with the phone's built-in camera app (the QR would then have to be a URL, which can be forwarded). We chose an in-page scanner so the QR can stay plain text `ATT:<session>:<token>`.

**How we tested it.** Loaded from unpkg, version 2.3.8:
`<script src="https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>`. Tested on a real phone through the cloudflared HTTPS tunnel (see §7). The page checks `window.isSecureContext` and shows "המצלמה חסומה: האתר חייב לרוץ ב-https" when the page is not on HTTPS.

**Real result.** Samsung Galaxy S23 Ultra / Chrome on home Wi-Fi: the camera opened, the QR was read and the check-in succeeded. University Wi-Fi rehearsal (2026-11-30): Samsung S23 Ultra / Chrome and iPhone 13 Pro / Safari both checked in (see §7).

**Decision.** Used. It needs HTTPS and internet access to the CDN (risk listed in the SoW §8).

## 2. qrcodejs

**Purpose.** Draw the rotating QR (new token every 10 s) and the "join" QR on the projector page (`attendance/static/projector.html`).

**Alternatives considered.** Generating the QR image on the server in Python. Drawing it in the browser keeps the server simpler (it only returns the token text).

**How we tested it.** Loaded from cdnjs, version 1.0.0:
`<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>`. The QR drawn on the laptop screen was scanned by a real phone.

**Real result.** The S23 Ultra read the projector QR and the check-in succeeded; the projector counter went to 1.

**Decision.** Used.

## 3. Flask

**Purpose.** The web server: serves the three pages (lecturer, projector, scan) and the JSON API.

**Alternatives considered.** Sagi's heavier platform (see §12). Flask was chosen because it is small, Python only, and easy to explain.

**How we tested it.** `app.py` uses an app factory, `create_app(db_path, roster_path, secret, counter, period)`. Tests inject a temporary SQLite file, a test roster, a fixed secret and a fake headcount counter, and call the API through Flask's test client (`app.test_client()`). Manually: `python app.py` → http://localhost:5000.

**Real result.** The server runs on the lecturer laptop and served the real phone check-in through the tunnel. All API integration tests pass (see §8).

**Decision.** Used.

## 4. SQLite

**Purpose.** Store sessions, check-ins and flags.

**Alternatives considered.** Postgres (used in the rejected prototype, §12). It needs a database server; SQLite is one file and is part of Python's standard library (`sqlite3`).

**How we tested it.** Every test uses its own temporary SQLite file. Sessions survive a server restart because they are in the file (NFR-12).

**Real result.** Works with no installation. Load with a real class of 104 students: TBD (NFR-8).

**Decision.** Used.

## 5. openpyxl

**Purpose.** The lecturer downloads `attendance_<session>.xlsx` (FR-14): Hebrew, right-to-left (`sheet_view.rightToLeft = True`), with three sheets: Summary ("סיכום"), Attendance ("נוכחות") and Flags ("התראות").

**Alternatives considered.** A plain CSV file (one table only, no colours or several sheets).

**How we tested it.** Unit tests in `test_core.py` / `test_fr_coverage.py` open the generated workbook and check sheets and content.

**Real result.** Automated tests pass. University Wi-Fi rehearsal: the Summary sheet was correct (104 in the roster, 2 scans, manual count 2, GREEN, 1 suspicious attempt). Attendance sheet: not recorded – TBD. Flags sheet: not checked – TBD.

**Decision.** Used.

## 6. Headcount: Gemini vs OpenCV vs YOLO

Full numbers: [headcount-results.md](headcount-results.md). Code: `attendance/core/headcount.py` (Strategy: `GeminiCounter`, `YoloCounter`, `OpenCVFaceCounter`, plus manual entry).

**Purpose.** The lecturer photographs the class and the system counts the people, so it can compare check-ins with the people really in the room (trust level GREEN / YELLOW / RED, FR-10..FR-12).

**Alternatives considered.**
- **Gemini** (vision LLM through the REST API; needs internet and an API key).
- **OpenCV** Haar cascade face detection (offline).
- **YOLO** YOLOv8n person detector (`ultralytics`, offline after a ~6 MB download).
- **Manual entry** by the lecturer (always available, FR-11).

**How we tested it.** On 2026-11-29, 4 real photos of our class (true counts 45, 46, 38, 38, counted by hand) were run through the same classes as the app with `attendance/tools/compare_headcount.py`, which measures time per call. The photos stay in the git-ignored `sample_photos/` folder. Then a latency study (headcount-results §7) compared Gemini models and thinking levels, and the real endpoint `POST /api/sessions/<id>/headcount` was tested.

**Real result.**
- **OpenCV and YOLO** found only about a third of the students: mean absolute error ~29 (OpenCV 29.2) and ~28.5 (YOLO) people. An honest class would get a **false RED** on every photo.
- **`gemini-2.5-flash`** (the original default) failed on every photo with **HTTP 404** ("no longer available").
- **`gemini-3.5-flash`** was accurate (mean absolute error 1.5 and 0.7 in two runs) but slow (mean 25–43 s per photo) and failed on several calls (60 s timeout, HTTP 503 "high demand").
- **Latency study:** `gemini-3.5-flash-lite` with thinking level `high` gave mean absolute error **2.6** over all photos, mean **11.6 s** per probe call, 13 of 13 calls answered. Through the real endpoint it answered in **7.4–8.6 s** (3 of 3, counts 43, 42, 43 for a true 45). Faster levels (`minimal` / `low`) overcounted by up to 20.
- **Limitation:** one call on photo p24 undercounted by **−7** (31 for a true 38, tolerance 4), which would have shown a **false RED**. A fix branch `fix/red-retake-hint` now shows the lecturer, when the level is RED, the hint "ייתכן שהספירה מהתמונה חסרה – מומלץ לצלם שוב מזווית שרואים את כל השורות".
- **University Wi-Fi rehearsal (2026-11-30), real endpoint, photo `class_p32` (true 45):** the 1st try failed with "אין חיבור לשרת" (transient); the 2nd try gave **41** (error −4), method `gemini`, trust **YELLOW** 5/100. Lesson: if counting fails, press again; if it fails twice, enter the number manually.
- **OpenCV 5.x finding:** `opencv-python` 5.1.0 has no `cv2.CascadeClassifier`, so the OpenCV counter crashed. `requirements.txt` now pins `opencv-python>=4.8,<5` (4.14.0 installed).

**Decision.**
- Default: **`gemini-3.5-flash-lite` + thinking `high`**, request timeout **90 s**. Both are configurable in `.env`: `GEMINI_MODEL`, `GEMINI_THINKING`.
- **No automatic runtime fallback to OpenCV/YOLO** when Gemini fails during a lecture: a wrong number is worse than no number. The app answers with an error and the lecturer types the number (**manual count**). OpenCV/YOLO are used only in `auto` mode when no Gemini key is configured.
- **Privacy:** the photo is processed in memory and never saved. Only a number is produced; there is no face recognition.

## 7. cloudflared

**Purpose.** Phone browsers open the camera only on HTTPS. cloudflared gives the laptop's `http://localhost:5000` a public HTTPS address (a "quick tunnel").

**Alternatives considered.** ngrok. We chose cloudflared.

**How we tested it.** Installed with `winget install --id Cloudflare.cloudflared`, run with `cloudflared tunnel --url http://localhost:5000`. Every start gives a **new random `trycloudflare.com` URL**.

**Real result.**
- On the home network the new trycloudflare hostname did **not resolve at first** with the home router's DNS, while it did resolve through public DNS (8.8.8.8). This is a DNS propagation delay. **Lesson: start the tunnel at least 10 minutes before use.**
- Phone tests:

| Device | Network | Result |
|---|---|---|
| Phone 1 (Liel): Samsung Galaxy S23 Ultra (Android) / Chrome | Home Wi-Fi | Page opened, name picker buttons worked, camera opened, check-in succeeded and the projector counter went to 1 |
| Phone 1 (Liel): Samsung Galaxy S23 Ultra (Android) / Chrome | Cellular data | Page did **not** open ("no network connection"). Mitigation: campus Wi-Fi + start the tunnel ≥10 minutes before the demo |
| Laptop + phones | University Wi-Fi | Rehearsal done – see the table below |
| Phone 2 (Sagi) | — | Not tested yet – TBD |
| iPhone 13 Pro / Safari (iOS version not recorded) | University Wi-Fi | Check-in succeeded (see the table below) |

Edge cases (comma search, unknown name, editing after selection, remembered name, a second name from the same phone) were **not tested on the phone**; they are covered by automated tests.

Full rehearsal on the **university Wi-Fi** (2026-11-30), laptop + phones on the campus network:

| Item | Result |
|---|---|
| Projector "join" QR shows the `https://` address | **Confirmed**: `https://formed-photo-pharmacy-everyone.trycloudflare.com/scan`, not localhost |
| Samsung Galaxy S23 Ultra / Chrome: check-in | **Succeeded** (one of the 2 scans); its later attempt to register a second name was blocked |
| iPhone 13 Pro / Safari (iOS version not recorded) | Check-in **succeeded** (the second of the 2 scans), so the name picker and the camera worked. Opening the page via the normal camera + join QR: not recorded – TBD |
| Device reuse (same phone, second name) | **Blocked**; **1 suspicious attempt** shown on the lecturer page ("1 ניסיונות רישום חשודים") and counted in the Excel Summary sheet (1). Flags sheet: not checked – TBD |
| Photo `class_p32` (true count 45) | 1st try failed with "אין חיבור לשרת" (transient; cause not investigated); 2nd try succeeded: **41 people** (error −4), method `gemini` |
| Trust level after the photo | **YELLOW**, trust score **5/100** (more people in the photo than check-ins, as FR-12 defines) |
| GREEN after a manual count of 2 | **GREEN**, trust score **100**, explanation "difference 0, tolerance ±2" (seen in the Excel Summary sheet) |
| Excel report | **Summary sheet correct** (104 in the roster, 2 scans, manual count 2, GREEN, 1 suspicious attempt). Attendance sheet: not recorded – TBD. Flags sheet: not checked – TBD |
| Other problems | None besides the one transient "אין חיבור לשרת" on the first photo count |
| Projector after the rehearsal | Later showed "אין הרשאה / ההרצאה לא נמצאה" and the QR stopped changing. The server was **not** restarted and the lecture was still open in `attendance.db`. Cause (server log + tunnel log): the tunnel lost its network connection for ~36 s (12:44:18–12:44:54); Cloudflare answered with an error page, and the projector showed this message for any failed answer and never cleared it; a hidden tab refreshed only once a minute. The first, failed photo count is not in the server log, so it most likely happened during the same drop. **Fixed** (branch `fix/projector-network-error`): network / non-JSON / 5xx answers show "בעיית רשת – מנסה שוב...", the message clears after the next good refresh, and the projector refreshes at once when its tab becomes visible again. |

**Decision.** Used for the demo, with the tunnel started early and campus Wi-Fi. A quick tunnel can drop for a few seconds (seen once in the rehearsal, ~36 s); the server and the open lecture are not affected. Since `fix/projector-network-error` the projector then shows "בעיית רשת – מנסה שוב..." and clears it by itself after the next good refresh.

## 8. pytest

**Purpose.** Automated tests for every implemented requirement, written TDD (failing test first, then the code).

**Alternatives considered.** Manual testing only. Not enough: the token time window, duplicate rules and trust rule have many cases.

**How we tested it.** Test files in `attendance/tests/`: `test_core.py` (unit), `test_api.py` (integration through the Flask test client), `test_fr_coverage.py` (FR coverage), `test_robustness.py` (regressions for found bugs), `test_compare_headcount.py`, `test_gemini_latency.py`, `test_name_picker.py`, and `test_docs_traceability.py`. The docs traceability tests check that every SRS FR id appears in the testing strategy, every use case cites a real FR, every core class appears in the diagrams, and every SoW row marked "Done" points to a file that exists. Tests run offline: Gemini's HTTP call and the YOLO module are faked, and time is injected.

**Real result.** `python -m pytest -q` → **610 passed** (2026-11-30, after courses + features 2–5; the new feature tests fake Gemini and GitHub).

**Decision.** Used. All tests must pass before every commit.

## 9. Claude Code

**Purpose.** AI coding assistant used for "vibe coding" with a **human in the loop**: Liel gives the requirements and approves every merge.

**Alternatives considered.** Writing everything by hand (too slow for the deadline).

**How we tested it.** We used it for the whole project:
- Parallel subagents, each in **its own git worktree and branch**. The built-in automatic worktree isolation failed on this Windows machine because of a `c:` / `C:` drive-letter case mismatch, so worktrees were created manually with `git worktree add`.
- TDD: a failing test first, then the code.
- One branch per feature; merges with `--no-ff` only after Liel's approval.

**Real result / lessons.** It must be told explicitly **never to invent results**; untested items are written as "TBD". A human checked the real phones and the real class photos, which found the two bugs below.

**Decision.** Used, with these rules.

## 10. Bug found in real testing: `<datalist>` on mobile

**Purpose.** The student picks their name from the roster on the scan page.

**What happened.** The first version used an HTML `<datalist>`. On the phone the suggestion list appeared, but **tapping a name did not select it**. Automated tests did not catch this.

**Fix (branch `fix/name-picker`).** A search box + up to 8 large tappable name buttons (`min-height: 48px`). Scan is disabled until a name is tapped. The same matching rules are in `static/name_match.js` and `core/name_search.py`; the Python version is unit-tested and a parity test compares the two. The server still checks the exact roster name.

**Real result.** The name picker buttons worked on the S23 Ultra / Chrome.

## 11. Bug found in real testing: join QR pointing to localhost

**What happened.** The projector's "join" QR showed `http://localhost:5000/scan`, because the projector was opened through `localhost` and the page used `location.origin`. Phones could not open it.

**Fix (branch `fix/public-url`).** A new setting `PUBLIC_BASE_URL` in `attendance/.env` (example in `.env.example`). A small endpoint `GET /api/config` returns it. The projector uses it for the join QR and the printed URL when it is set, else `location.origin`. The lecturer page shows the warning "סטודנטים לא יוכלו להיכנס דרך localhost – פתחו דרך כתובת ה-https" when it is opened through localhost and `PUBLIC_BASE_URL` is empty.

**Real result.** Phone retest after the fix (university Wi-Fi rehearsal): the join QR showed `https://formed-photo-pharmacy-everyone.trycloudflare.com/scan`, not localhost – **confirmed**.

## 12. Rejected alternative: Sagi's Docker/Postgres/Redis/React prototype (KISS)

**Purpose.** A full-platform architecture for the project.

**Why rejected** (SoW §9): it is **heavy** (6 Docker services, Postgres, Redis, MinIO, React) and **over-scoped** (GPS, Moodle sync, a QR that refreshes every 500 ms). This conflicts with KISS and with "no Moodle integration".

**Decision.** Rejected in favour of the KISS module (Flask + SQLite, Python only). The prototype is kept in the repository unchanged in `alternative-platform/` (`backend/`, `frontend/`, `docker-compose*.yml`) as the alternative considered.

## 13. Proof of concept: LLM homework review (feature 5)

**Purpose.** Test the designed feature 5 (SRS FR-29..FR-31) on the real Ex1 repositories the lecturer shared in the
course Q&A. Details: [feature5-homework-poc.md](feature5-homework-poc.md).

**Alternatives considered.** Uploading files by hand; cloning repos with git. We used the GitHub REST API + raw files
(no clone, no install) and the Gemini model we already use for the headcount.

**How we tested it.** `attendance/tools/homework_review_poc.py` (not part of the web app). 23 automated tests with faked
GitHub and Gemini (TDD), then one real run on 2026-11-30 with `gemini-3.5-flash-lite`, thinking `high`: the first 3
public repos from the lecturer's list, README + up to 5 small source files each, one review call per repo + one
comparison call. Privacy: only the GitHub-link column of the list is read (the list has student emails and stays
git-ignored); repos are reported as Repo A/B/C.

**Real result.**

| Repo | Fetch (s) | Gemini review (s) | Suggested grade (unofficial) |
|---|---|---|---|
| Repo A | 5.31 | 8.2 | 96 |
| Repo B | 5.84 | 5.7 | 96 |
| Repo C | 6.2 | 5.1 | 97 |

Comparison call 5.0 s; whole run 42.6 s. The reviews are specific (duplicated logic, broad `except Exception:`, magic
numbers, missing boundary tests), but the grades do not separate the students (96/96/97), and the 5-file / 6,000-character
limit showed (a missing test file and our own truncation were reported as issues).

**Decision (at POC time; now implemented, see §16).** Keep feature 5 as designed + proof of concept. The LLM review is useful as feedback for the lecturer; the
suggested grade is only a hint and needs a points rubric calibrated by the lecturer.

## 14. Proof of concept: class summary (feature 4)

**Purpose.** Test the designed feature 4 (SRS FR-26..FR-28). We have no recording or transcript, only the lecturer's
example of a Zoom automatic summary. Details: [feature4-video-summary-analysis.md](feature4-video-summary-analysis.md).

**Alternatives considered.** The Zoom AI summary as is (the lecturer's example); our designed pipeline (transcript → LLM
→ structured summary + teaching feedback).

**How we tested it.** (1) Compared the Zoom summary with six things a lecturer needs (topics, student questions, unclear
points, pacing, action items, teaching feedback). (2) One real Gemini call (`gemini-3.5-flash-lite`, thinking `high`,
2026-11-30) to restructure the same summary into our designed headings, with the rule "write *not in the source* instead
of guessing".

**Real result.** The Zoom summary fully covers 2 of the 6 needs (topics, action items) and pacing only partly; student
questions, unclear points and teaching feedback are missing. Gemini answered in 8.2 s with all headings; the three
headings with no support in the source say "not in the source" – nothing was invented, and nothing more could be
recovered.

**Decision (at POC time; now implemented, see §15).** Keep feature 4 as designed + proof of concept. A useful summary needs the full transcript as input, not a
summary.

## 15. Gemini Files API: summary of a real recording (feature 4, implemented)

**Purpose.** FR-26..FR-28: summarize a lecture from its recording (or from a transcript). A recording is too big for one
request, so it is uploaded to the Gemini Files API, used once, and deleted.

**Alternatives considered.** Only transcripts (the POC in §14 showed that the Zoom *summary* is not enough as input);
local speech-to-text (heavy, against KISS).

**How we tested it.** 40 automated tests with a fake Gemini (`tests/test_lecture_summary.py`: upload → ACTIVE → generate
→ delete order, delete also on every failure, nothing written to disk). Then real runs on 2026-11-30:

| Input | Time | Result |
|---|---|---|
| Recording: a ~30.6 MB `.mp4` test lecture | **62.0 s** (upload + processing + generation) | Success. Content: a probability lecture (probability space, multiple experiments, disjoint vs pairwise-disjoint events), including real student questions; pacing "calm, with pauses for questions". 1 field "לא מופיע במקור" (action items). The file was **deleted** from Gemini afterwards: DELETE 200, then GET 403. |
| Transcript: the lecturer's Zoom summary (7.7 KB) | **6.0 s** | Success; 2 fields "לא מופיע במקור" (student questions, unclear points). |
| Short transcript (smoke test) | 5.2 s | Success, `.md` download worked. |

**Problem found.** A long recording can exceed Cloudflare's ~100 s proxy timeout. Mitigation: the lecturer summarizes
from the laptop via `http://localhost:5000`.

**Decision.** Used.

## 16. GitHub REST API + Gemini listwise ranking (feature 5, implemented)

**Purpose.** FR-29..FR-31: one review per submission, then a comparison that really separates the submissions.

**Alternatives considered.** Absolute grades per repo (the POC in §13: 96/96/97, they do not separate students).
We chose **one listwise ranking call** over the anonymized reviews (labels S1..Sn), with a one-sentence reason per
submission.

**How we tested it.** 25 automated tests with fake GitHub and Gemini (`tests/test_homework.py`). Then a real run on
2026-11-30: 3 public repos from the lecturer's list, fake student names, README + 8 files each.

| Repo | Review time (s) | Rank | Reason (summarized) |
|---|---|---|---|
| Repo B | 13.9 | 1st | Advanced OOP design, deep math documentation, robust error recovery |
| Repo C | 13.7 | 2nd | Impressive automated tests, typing, modular clean code |
| Repo A | 18.3 | 3rd | Wide tests and professional docs, but one file holds too much math logic |

Total 52.7 s, including a ~7 s ranking call. Common strengths: detailed README, thorough pytest tests, robust error
handling. Recurring mistakes: too big/complex classes or methods (against KISS), over-complex helper scripts. The student
view of Repo A showed "3 מתוך 3", bottom third, and no other names. The per-repo summaries still all say "very high
level" (the same clustering as the POC's 96/96/97); the listwise ranking with reasons is what separates them. An earlier
identical run gave the same order.

**Decision.** Used. The ranking is advice for the lecturer, not a grade. Private repos need `GITHUB_TOKEN`.

## 17. Headless Microsoft Edge: JavaScript checks

**Purpose.** The pytest tests do not run browser JavaScript, and Node is not installed on the laptop. We needed a way
to make sure the new plugin scripts do not break the pages.

**How we tested it.** Every page (lecturer, scan, sheet, projector, course, homework) was loaded in headless Microsoft
Edge on 2026-11-30 and the console was read: **no JavaScript console errors**. A deliberate error was added once to
check that the method really catches errors (it did). All JS files and inline scripts parse in Edge. Together with a
35-check smoke script of the integrated app (35/35 passed, see [testing-strategy.md](testing-strategy.md) §3).

**Limitation.** The pages were loaded without an open lecture, so cards that appear only after a lecture / check-in event
were not clicked through in a browser. Manual demo test: TBD.

**Decision.** Used as a cheap smoke check; not a replacement for the manual demo test.

## 18. Flask Blueprints and a plugin architecture

**Purpose.** Add courses and features 2–5 without growing `app.py` and without the parallel work conflicting.

**How it works.** Every `features/<name>.py` has `register(app, ctx)` and adds its own Blueprint, its own SQLite tables
and optional Excel sheets (`ctx.report_sheets`); its page scripts are `static/plugins/<name>.<page>.js`, loaded by
`static/plugins.js` (`ATT_ON` / `ATT_EMIT` / `ATT_CARD` / `escapeHtml`).

**Real result.** The features were built in parallel, each in its own git worktree, with few shared files to conflict on,
because each one touched mostly its own new files. Tested by `tests/test_plugin_hooks.py`.

**Decision.** Used.

## Credits

Ideas (not code) were inspired by a classmate's public project "Class-Companion", used with permission.

## 19. Real tests after the manual testing round (2026-11-30)

- **PDF homework review (Gemini, PDF sent as a file part):** two generated PDFs. A short math solution (766 bytes) → "נבדק" in 4.7 s with a correct summary (solved the linear equation and checked it). A blank page (576 bytes) → "לא ניתן לקרוא" in 3.6 s: "המסמך שהוגש ריק לחלוטין" – nothing invented. Total 11.3 s.
- **Projector layout (headless Microsoft Edge screenshots):** 1920x1080 and 1366x768, registration open with an open poll + questions → split screen, QR fully visible (~740 px / ~540 px), panels beside it; registration closed → panels side by side in large text; no scrollbars. Before the fix the panels covered half of the QR.
- **Excel after a real projector session:** sheet "הערות" (columns שעה / שם / אנונימי / טקסט / נענה) and sheet "סקרים" (שאלה / אפשרות / קולות / אחוז / סטטוס) contained the session's data.
- **iPhone / Safari on the university Wi-Fi (30/11/2026):** check-in through the cloudflared https address worked, and an anonymous comment was sent and shown to the lecturer. The same test found a bug – the phone showed the open assignments of a *different* course after check-in (old check-in restored from the browser + an empty answer that did not clear the card, and closed assignments were not filtered); fixed in `fix/homework-course-scope`.
