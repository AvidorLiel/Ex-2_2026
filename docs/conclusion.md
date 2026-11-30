# Conclusion and results

**Project:** Smart Classroom Tools, Ex2, Introduction to Software Engineering, Ariel University.
**Team:** Liel Avidor, Sagi Azuz.

This document compares what we delivered with what the assignment asked for, lists the real measurements, and states the limitations honestly. Anything not tested is marked **TBD**; nothing here is estimated.

---

## 1. Results vs. the assignment ("To Do" list)

The 12 items mirror the deliverables table in the [SoW](SoW.md) §3.

| # | To Do item | Delivered by | Status |
|---|---|---|---|
| 1 | Repository, problem and scope in the README | [README.md](../README.md) | Done |
| 2 | Submit via the form | Course submission form | Done |
| 3 | Tools report (tested in real life) | [tools-report.md](tools-report.md) | Done |
| 4 | SoW | [SoW.md](SoW.md) | Done |
| 5 | SRS | [SRS.md](SRS.md) | Done |
| 6 | Main use cases (client stories) | [use-cases.md](use-cases.md) (UC-1..UC-13 + 27 client stories) | Done |
| 7 | Main software components | [components.md](components.md) | Done |
| 8 | Class diagrams and sequence diagrams | [diagrams.md](diagrams.md) | Done |
| 9 | Testing strategy (per class) | [testing-strategy.md](testing-strategy.md) + `attendance/tests/` | Done |
| 10 | KISS demo web application | [attendance/](../attendance/README.md) (Flask + SQLite; attendance, courses, features 2–5) | Done |
| 11 | 10-minute demo in class | [demo-script.md](demo-script.md) + the live demo | Done (script); live demo date TBD |
| 12 | Conclusion and results | this document | Done |

Requirements coverage: feature 1 (Smart Verifiable Attendance, FR-1..FR-15), courses (FR-16) and features 2–5 (FR-20..FR-31) are **all implemented**, and every FR is mapped to automated tests in the [testing strategy](testing-strategy.md). Features 2–5 were added as feature modules (`attendance/features/`) without changing the attendance core. The earlier proofs of concept are kept: [feature 4 analysis](feature4-video-summary-analysis.md) and [feature 5 POC](feature5-homework-poc.md). The online/offline spreadsheet of the main feature is covered by FR-15 (live online sheet + CSV) and FR-14 (Excel, now with up to 7 sheets).

---

## 2. What worked

- **The full attendance flow** works end to end: open a lecture → rotating HMAC QR on the projector → students check in from the phone → photo headcount → trust level → Excel report (Summary / Attendance / Flags).
- **Anti-fraud rules:** one check-in per student and per device per lecture; rejected attempts are kept as flags in the report. The QR token lives 10-20 s and is plain text (`ATT:<session>:<token>`), not a URL.
- **KISS architecture:** Flask + one SQLite file, plain HTML/JS pages, no Docker, no database server. Runs with `pip install -r requirements.txt` and `python app.py`.
- **Strategy pattern for the headcount** made it easy to measure three models on the same photos and switch the default by configuration only.
- **Courses and features 2–5** work in the same app: courses with a secret course key and a course dashboard; live comments (anonymous to the class); polls with live bars; lecture summary from a recording or a transcript; homework review with a per-submission review and an anonymized ranking. The lecture Excel report has the sheets סיכום, נוכחות, התראות, הערות, סקרים, סיכום הרצאה, מטלות.
- **Integration smoke test (2026-11-30):** 35 of 35 checks passed on the integrated app (temporary DB, fake example roster, real Gemini), and every page loaded in headless Microsoft Edge with no JavaScript console errors (details in [testing-strategy.md](testing-strategy.md) §3).
- **TDD and traceability:** 643 automated tests pass, including tests that keep the SRS, testing strategy, diagrams, SoW and README consistent with each other and with the code.
- **Public URL support:** `PUBLIC_BASE_URL` in `attendance/.env` makes the projector's join QR and printed URL point to the https tunnel address (`GET /api/config`); otherwise the page's own origin is used. The lecturer page warns when it is opened via `localhost` and no public URL is set ("סטודנטים לא יוכלו להיכנס דרך localhost – פתחו דרך כתובת ה-https").
- **RED retake hint:** when the trust level is RED, the lecturer page and the Excel Summary sheet add "ייתכן שהספירה מהתמונה חסרה – מומלץ לצלם שוב מזווית שרואים את כל השורות", because a RED can come from an undercount in the photo, not only from fraud.

---

## 3. Real measurements

### 3.1 Headcount on real class photos

Full details: [headcount-results.md](headcount-results.md). 4 real class photos, true counts 38-46, counted by hand.

| Method | Result |
|---|---|
| **Gemini `gemini-3.5-flash-lite`, thinking `high` (default)** | 13 / 13 probe calls answered; mean absolute error **2.6** people over all photos (1.8 on two photos); largest error **−7** (on a class of 38, which would have shown a false RED). Through the real endpoint: **7.4-8.6 s** per photo, 3 / 3 calls answered (43, 42, 43 for a true 45). |
| Gemini `gemini-3.5-flash` (earlier default) | Accurate when it answered (error 0-2), but 9-57 s per photo and 3 of 9 calls failed (timeout or HTTP 503). Replaced. |
| OpenCV (Haar faces) | Found 11-15 of 38-46 people (mean absolute error 29.2) → false RED for an honest class. |
| YOLOv8n | Found 13-14 of 38-46 people (mean absolute error 28.5) → false RED for an honest class. |

Decision: Gemini 3.5 Flash Lite with thinking `high` is the default. There is **no automatic runtime fallback** to OpenCV/YOLO, because a wrong number is worse than no number; if Gemini fails, the lecturer types the number (FR-11).

### 3.2 Phones (real-life test)

| Phone | Network | Result |
|---|---|---|
| Phone 1 (Liel): Samsung Galaxy S23 Ultra (Android), Chrome | Home Wi-Fi | Page opened, name picker buttons worked, camera opened, check-in succeeded and the projector counter went to 1. |
| Phone 1 | Cellular data | Page did **not** open ("no network connection"). Mitigation: campus Wi-Fi + start the tunnel at least 10 minutes before the demo. |
| Laptop + phones | University Wi-Fi | Rehearsal done (2026-11-30) – see the table below. |
| Phone 1 | Edge cases (device reuse, expired QR, etc.) | Not tested on the phone - covered by automated tests. |
| Phone 2 (Sagi) | - | TBD |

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

### 3.3 Features 4 and 5 with real data (2026-11-30)

| Feature | Input | Result |
|---|---|---|
| 4 Lecture summary | Recording, ~30.6 MB `.mp4` test lecture | Success in **62.0 s** (upload + processing + generation). The file was deleted from Gemini afterwards (DELETE 200, then GET 403). 1 field "לא מופיע במקור" (action items). Content: a probability lecture (probability space, multiple experiments, disjoint vs pairwise-disjoint events) incl. real student questions; pacing calm with pauses for questions. |
| 4 Lecture summary | Transcript: the lecturer's Zoom summary (7.7 KB) | **6.0 s**; 2 fields "לא מופיע במקור" (student questions, unclear points). |
| 5 Homework review | 3 public repos from the lecturer's list, fake names, README + 8 files each | Ranking: **Repo B** 1st (advanced OOP design, deep math documentation, robust error recovery), **Repo C** 2nd (automated tests, typing, modular clean code), **Repo A** 3rd (wide tests and professional docs, but one file holds too much math logic). Review time 18.3 / 13.9 / 13.7 s, total **52.7 s** incl. a ~7 s ranking call. Student view of Repo A: "3 מתוך 3", bottom third, no other names. The per-repo summaries still all say "very high level" (like the POC's 96/96/97); the listwise ranking with reasons is what separates them. An earlier identical run gave the same order. |

---

## 4. Limitations (honest)

| Limitation | Effect | Current handling |
|---|---|---|
| Cellular data failed in our phone test | Students on cellular data may not reach the page | Use the campus Wi-Fi; start the tunnel ≥10 min before class. Root cause not investigated (TBD). |
| Gemini variance | The same photo can get different counts; once −7 on a class of 38, which gives a **false RED** | RED retake hint; manual count always available; tolerance max(2, 10%). |
| Duplicate names in the roster | Two students with exactly the same name appear once, so only one of them can check in | Add a distinguishing letter in the CSV (SRS FR-4). |
| Admin key in the Excel download link (`report.xlsx?key=...`) | Anyone who later reads that browser history can use the key of that one lecture | Accepted for the KISS demo; threat **T7** in the [SRS](SRS.md). Key is random per lecture. |
| Students not on the roster cannot check in | A late-registered student is rejected | The lecturer must edit `roster/students.csv`. |
| iPhone tested only once | iPhone 13 Pro / Safari checked in on the university Wi-Fi; the iOS version and the normal-camera path were not recorded | Test more iPhones (TBD) |
| Projector error after a short tunnel drop – **fixed** | Seen once in the rehearsal: after a ~36 s tunnel drop the projector showed "אין הרשאה / ההרצאה לא נמצאה" and kept it; a hidden tab refreshed only once a minute | Fixed in `fix/projector-network-error`: "בעיית רשת – מנסה שוב..." for network / non-JSON / 5xx answers, the message clears after the next good refresh, immediate refresh when the tab becomes visible. Still keep the projector tab in front, full screen |
| Internet required | The tunnel, the CDN libraries and Gemini need internet | Backup video; manual headcount; laptop demo over `localhost`. |
| Small frauds inside the tolerance | ±2 or ±10% is not detected | By design, to avoid false alarms from the model's error. |
| Summary and homework review are synchronous requests | The lecturer waits (about 1 minute for a recording or 3 repos); a big class takes minutes | KISS choice; run the homework review before class; a second review request while one runs gets 409. |
| Cloudflare proxy timeout (~100 s) | A long recording summary through the tunnel can fail | Summarize from the laptop via `http://localhost:5000`. |
| Browser JavaScript only syntax- and console-checked | Plugin cards that appear after a lecture / check-in event were not clicked through in a browser automatically | Manual demo test (TBD, testing strategy M22–M26). |
| LLM variance | Summaries and reviews can differ between runs; the per-repo summaries do not separate the students | Listwise ranking with reasons; the review is advice for the lecturer, not a grade; "לא מופיע במקור" instead of guessing. |
| API rate limits (Gemini free tier, GitHub without a token) | Many submissions / calls in a short time can fail | Failed items are marked ("שגיאה בבדיקה") and the others continue; set `GITHUB_TOKEN`. |
| Private repositories | Cannot be read without a token → "לא ניתן לקרוא" | `GITHUB_TOKEN` in `.env`; students are asked for a public repo. |

---

### 4.1 Known limitations of the design (added after manual testing)
- **Secret keys instead of accounts:** a course is protected by its course key and a lecture by its admin key (both in links). Anyone with the link has access; there are no user accounts.
- **Device = browser:** "one device" is a random id in the browser; an incognito window or cleared site data counts as a new device.
- **PDF review:** depends on Gemini reading the file; unreadable documents are marked, not guessed.

## 5. Lessons learned

- **Measure before choosing.** Our assumptions about the headcount models were wrong: the offline models (YOLO, OpenCV) found only about a third of the students in a lecture hall, and the fastest Gemini settings overcounted by up to 20. Only real photos showed this.
- **Cloud models change under you.** The original default `gemini-2.5-flash` started returning HTTP 404 (model retired), and the regular Flash models were often overloaded (HTTP 503). Making the model and thinking level configurable in `.env` turned this into a one-line change.
- **A wrong answer is worse than no answer.** We removed the idea of a silent runtime fallback to a weak model; a clear error plus manual entry is safer.
- **Test on a real phone early.** The HTML `datalist` name list was not mobile-safe, so we replaced it with large tappable name buttons; cellular data and HTTPS issues are only visible on a real device.
- **KISS pays off.** A Flask + SQLite module was small enough to test fully (TDD) and to explain in 10 minutes, unlike the heavier Docker / Postgres / React platform prototype that we considered and rejected.
- **A plugin architecture lets parallel agents work without merge conflicts.** Each feature (courses, comments, polls, summary, homework) was built by a separate AI agent in its own git worktree. Because a feature is one `features/<name>.py` + its own `core/` classes + its own `static/plugins/` scripts, after the foundation commit (courses + hooks) each feature commit modified only one existing file (`docs/diagrams.md`; the homework feature also a POC helper) - everything else was new files, so the merges into one integration branch were small.
- **Rank, don't grade.** Absolute LLM grades clustered (96/96/97); one listwise ranking with reasons separated the same repos.
- **Traceability tests keep documents honest.** Tests that link SRS ↔ testing strategy ↔ diagrams ↔ SoW ↔ README caught missing or stale references automatically.

---

## 6. Future work
- **Accounts, next steps:** "forgot password" (reset by email) and email verification are future work; today a lecturer account is protected by `LECTURER_CODE` and a student by the course join code. Sessions have no server-side list / expiry yet.
- **Sagi's prototype as the login layer:** Sagi's platform prototype (`alternative-platform/`: `backend/`, `frontend/`, Docker) is **complementary infrastructure**, not a competitor: what is in its code is a login layer (passwords hashed with bcrypt + JWT tokens), roles and permissions (RBAC), and courses / lessons / tutorial groups; it also contains endpoints for polls and comments and 9 test files (63 test functions) that we did not run. We kept our KISS module for the demo. Next step: connect our features to his login / roles layer instead of secret keys.

- **Features 2–5:** run the summary and the homework review in the background (no waiting request, no Cloudflare timeout); a points rubric calibrated by the lecturer; more repos per run; a full manual browser test of all plugin cards on real phones.
- **"Add student" button for the lecturer**, so a student who is not on the roster can be added during the lecture without editing the CSV.
- **YOLO with a larger model** (instead of YOLOv8n), to check whether an offline counter can become accurate enough to serve as a real fallback when there is no internet.
- Finish the open real-life tests: Phone 2 (Sagi), more iPhones, and the rehearsal items marked "not recorded" (campus Wi-Fi rehearsal done 2026-11-30).
