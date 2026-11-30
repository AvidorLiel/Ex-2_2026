# Statement of Work (SoW): Smart Classroom Tools

**Course:** Introduction to Software Engineering (OOP / OOD), Ariel University, Ex2
**Team:** Liel Avidor, Sagi Azuz
**Deadline:** 30/11/2026

---

## 1. Purpose and background

**Problem statement (from the assignment):** "The current use of online tools for teaching are not 'doing it'. We need better, simpler and LLM-ready tools for proper learning."

Taking attendance shows the problem clearly:
- Calling out names takes class time.
- A paper sheet or a static QR code is easy to fake, because a friend can sign for you or forward a photo of the code.
- The lecturer gets no reliable data afterwards.

The assignment defines five teaching features. Feature 1, attendance, is named as the most important one.

The goal of this project is to **design** the whole set of features and to **implement and demo** them (the main one first), using a KISS web app that students open on their own smartphones. All five features and courses are implemented.

## 2. Scope

### 2.1 MVP: implemented and demoed (Feature 1: Smart Verifiable Attendance)
The code is in `attendance/`.
- The lecturer opens a lecture and gets a lecture id and a secret admin key.
- The projector shows a **rotating QR code**. It changes every 10 s, and the server signs it with HMAC.
- Students open a web page on their phone, pick their name from the course roster once, and scan the QR from inside the page.
- The rules: one check-in per student, and one student per device, per lecture. Suspicious attempts are recorded as **flags**.
- The lecturer photographs the class. A pluggable headcount model counts the people: Gemini, YOLO, or OpenCV, with manual entry as a fallback.
- The system compares check-ins with the headcount and shows a **trust level** (GREEN / YELLOW / RED).
- The lecturer downloads an **Excel report** with three sheets: Summary, Attendance (present and absent), and Flags (plus one sheet per feature 2–5 when it has data), and follows a live online spreadsheet.
- **Courses** (FR-16): lectures grouped in a course with a secret course key, a course dashboard and the Excel "סיכום קורס".

### 2.2 Features 2–5: implemented as feature modules
| # | Feature (from the assignment) | Where it is implemented (module + requirements) |
|---|---|---|
| 2 | Students comment and raise suggestions in real time / offline | `features/comments.py`, `core/comments.py`; SRS FR-20..FR-22 |
| 3 | On-the-spot KISS polls by the lecturer | `features/polls.py`, `core/polls.py`; SRS FR-23..FR-25 |
| 4 | ML summary of a recorded class video | `features/summary.py`, `core/lecture_summary.py`, `core/llm.py`; SRS FR-26..FR-28 (earlier analysis: `docs/feature4-video-summary-analysis.md`) |
| 5 | LLM deep review of homework, including comparison to other students | `features/homework.py`, `core/homework.py`, `static/homework.html`; SRS FR-29..FR-31 (earlier POC: `docs/feature5-homework-poc.md`, `attendance/tools/homework_review_poc.py`) |

### 2.3 Out of scope
- Integration with Moodle, Zoom, Meet, Google Classroom or "מידע אישי" (Ariel University's student portal) (assignment guideline 1).
- ID numbers or other identifying data. Only names are used; the course list was provided without ID numbers.
- Face recognition or identification of any person. Only a **number** of people is computed.
- Storing class photos.
- GPS or location tracking.
- User accounts and login for students.

## 3. Deliverables

These map the 12 "To Do" items of the assignment.

| # | To Do item | Delivered by | Status |
|---|---|---|---|
| 1 | Repository, problem and scope in the README | `README.md` (root) | Done |
| 2 | Submit via the form | Course submission form | Done |
| 3 | Tools report (tested in real life) | `docs/tools-report.md` | Done |
| 4 | SoW | `docs/SoW.md` (this document) | Done |
| 5 | SRS | `docs/SRS.md` | Done |
| 6 | Main use cases (client stories) | `docs/use-cases.md` (use cases + client stories) | Done |
| 7 | Main software components | `docs/components.md` | Done |
| 8 | Class diagrams and sequence diagrams | `docs/diagrams.md` (Mermaid) | Done |
| 9 | Testing strategy (per class) | `docs/testing-strategy.md` + `attendance/tests/` | Done |
| 10 | KISS demo web application | `attendance/` (Flask + SQLite; attendance, courses, features 2–5; Excel + live online spreadsheet) | Done |
| 11 | 10-minute demo in class | `docs/demo-script.md` + the live demo | Done |
| 12 | Conclusion and results | `docs/conclusion.md` | Done |

## 4. Team and roles
| Member | Contribution |
|---|---|
| Liel Avidor | Attendance MVP module (`attendance/`), project documentation, class demo |
| Sagi Azuz | Explored a full-platform alternative architecture (Docker, Postgres, React). It was evaluated and not selected (see §9) |

The attendance module and this documentation are the final deliverable. The exact division of the remaining tasks is TBD.

## 5. Timeline
| Milestone | Status |
|---|---|
| Alternative architectures explored; KISS module selected | Done |
| Attendance MVP implemented | Done |
| Courses + features 2–5 implemented (feature modules, parallel worktrees); 644 automated tests passing | Done (2026-11-30) |
| SoW and SRS | Done |
| Use cases, components, diagrams, testing strategy | Done |
| Real-life tools tests (phones, headcount models, tunnel, recording summary, homework review) | Done |
| Tools report, demo script, conclusion, README | Done |
| **Submission** | **30/11/2026** |
| 10-minute demo in class | Date TBD |

## 6. Assumptions and constraints
- **Web app only.** Students use the phone's browser and install nothing.
- **Phones need HTTPS** to use the camera. The laptop server is exposed with `cloudflared tunnel --url http://localhost:5000`.
- **Internet in class.** The pages load the QR libraries from public CDNs (html5-qrcode, qrcode.js), cloudflared needs internet, and Gemini (headcount, summary, homework review) and GitHub are online APIs.
- **Free tools only:** Python, Flask, SQLite, openpyxl, OpenCV, the free Gemini API tier, and cloudflared quick tunnels.
- **One laptop runs everything.** It needs Python 3 and pip. There is no database server and no Docker. The module was set up and tested with Python 3.11.9.
- **The roster is a CSV of names only.** The real file is kept locally and never committed.
- Each student has a smartphone with a working camera.

## 7. Acceptance criteria
| ID | Criterion | How it is verified |
|---|---|---|
| AC-1 | All automated tests pass (`python -m pytest`: 644 passed) | Run the tests |
| AC-2 | A student whose name is already saved on the phone checks in with **1 tap** ("Scan") plus pointing the camera. A first-time student needs at most **3 taps**: open the link, pick a name, tap Scan. | Manual test on a phone: TBD |
| AC-3 | A QR code older than two periods (more than 20 s with the default setting) is rejected | Automated test + manual |
| AC-4 | The report downloads as `.xlsx` with the sheets Summary, Attendance and Flags. The Attendance sheet lists **every roster student** as present or absent. | Automated test + open the file |
| AC-5 | After a headcount, the lecturer screen shows the trust level (GREEN / YELLOW / RED) and a 0–100 score | Automated test + manual |
| AC-6 | A second student checked in from the same phone is rejected and appears in the Flags sheet | Automated test + manual |
| AC-7 | Check-in works on real phones over HTTPS (Android and iPhone) | Real-life test: TBD |
| AC-8 | The full flow (open lecture, check-ins, photo, trust, report) is shown in 10 minutes or less | Demo rehearsal: TBD |

## 8. Risks and mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| No internet or a weak network in class | Phones can't reach the server; CDN libraries and Gemini don't load | Recorded backup video of the full flow; manual headcount entry; demo on the laptop over `localhost` |
| Phone camera blocked (page not on HTTPS) | Students can't scan | HTTPS through the cloudflared tunnel; the scan page shows a clear message when not in a secure context |
| Gemini quota or API error | No automatic headcount | Configurable provider: OpenCV (no key) or YOLO (offline); manual entry always available |
| Headcount model miscounts | False RED / YELLOW | Tolerance of max(2, 10%); the lecturer can override with a manual count |
| Laptop or server restart during the lecture | Lost state | Data is in a SQLite file; the lecturer page keeps the lecture in browser storage and reconnects |
| Real student names leak to GitHub | Privacy breach | `roster/students.csv` and `.env` are git-ignored; only a fake `students.example.csv` is committed |

## 9. Alternatives considered
| | Full platform (explored, rejected) | KISS attendance module (selected) |
|---|---|---|
| Stack | Docker with 6 services, Postgres, Redis, MinIO, React | Python, Flask, one SQLite file, plain HTML/JS |
| Scope | Included GPS, Moodle sync, and a QR that refreshes every 500 ms | Feature 1 end to end, then courses + features 2–5 as small feature modules |
| Setup on a student laptop | Requires Docker | `pip install -r requirements.txt`, then `python app.py` |
| Fit to the assignment | Conflicts with KISS and with "no Moodle integration" | Matches KISS, "design only what can be implemented", and a real class demo |

**Decision:** the KISS module. It covers the main feature end to end, runs on any laptop with Python, and is small enough to explain and test fully. The heavier architecture stays a documented alternative.
