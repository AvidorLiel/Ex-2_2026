# Smart Verifiable Attendance (MVP) + courses + features 2–5

The main feature of Ex2: students check in by scanning a **rotating QR code** from the
board, the lecturer **photographs the class** and an ML model counts the people, and the
system compares both numbers and produces an **Excel report** with a trust indicator.

On top of it (feature modules in `features/`): **courses** (secret course key, course tab "📊 הקורס"), **live comments**, **quick polls**, **lecture summary** (recording or transcript, Gemini) and **homework review** (public GitHub repos, LLM review + anonymized ranking).

No Docker, no database server - Python + one SQLite file.

## Run (Windows / Mac / Linux)
```bash
cd attendance
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Mac/Linux: cp .env.example .env   (then edit SECRET_KEY)
python app.py
```
Open http://localhost:5000 (lecturer screen).

### Phones need HTTPS
Browsers only allow the camera on `https://` (or `localhost`). Install cloudflared once:
```bash
winget install --id Cloudflare.cloudflared
```
Then, while `python app.py` is running, in a second terminal:
```bash
cloudflared tunnel --url http://localhost:5000
```
Use the `https://....trycloudflare.com` address it prints for everything (lecturer, projector, students).

## Pages
| URL | Who | What |
|---|---|---|
| `/lecturer` | Lecturer | open lecture, live counter, upload class photo, trust check, download Excel |
| `/projector#sid=..&key=..` | Projector | rotating attendance QR + "join" QR + live count (opened from the lecturer page) |
| `/scan` | Students | pick your name once, scan the board QR inside the app; after check-in: send a comment, vote in the active poll |
| `/sheet#sid=..&key=..` | Lecturer | live online spreadsheet of all students + CSV download |
| `/course#cid=..&key=..` | Lecturer | opens the lecturer page on the tab "📊 הקורס": lectures, attendance across lectures, Excel "סיכום קורס", homework assignments + review |
| `/homework/<id>` | Students | submit a public GitHub repo; later see your own review + anonymized comparison (same phone only) |

The lecturer page also has the cards "הקורס שלי" (courses), "שאלות והערות" (comments), "סקר מהיר" (polls) and "סיכום הרצאה" (summary). The Excel report has the sheets סיכום, נוכחות, התראות and, when a feature has data, הערות, סקרים, סיכום הרצאה, מטלות.

## How it prevents fake attendance
| Threat | Answer |
|---|---|
| Photo of the QR sent to a friend at home | QR changes every 10 s (previous code accepted as grace) |
| Scanning with a normal phone camera | QR holds `ATT:<session>:<token>`, not a URL - only our app understands it |
| Fetching the token from home | token endpoint requires the lecture's secret admin key |
| One phone checks in several friends | one check-in per device per lecture; attempts are flagged in the report |
| Everything else | the photo headcount: more check-ins than people -> RED |

## Headcount (Strategy pattern - `core/headcount.py`)
`HEADCOUNT_PROVIDER` in `.env`: `auto` (default) | `gemini` | `yolo` | `opencv`.
- **gemini** - Vision LLM, free API key from aistudio.google.com -> `GEMINI_API_KEY`.
- **yolo** - offline person detection: `pip install ultralytics` (downloads a 6 MB model once).
- **opencv** - Haar face detection baseline (weak for classrooms, kept for comparison).
- Lecturer can always type the number manually if the model fails.

Photos are processed in memory and never stored. No face recognition - only a number.

## Trust rule (`core/trust.py`)
tolerance = max(2, 10% of headcount)
- scans − heads > tolerance -> **RED** (possible fake check-ins)
- heads − scans > tolerance -> **YELLOW** (present but didn't scan)
- otherwise **GREEN**; trust score = min/max × 100

## Class roster
`roster/students.csv` - one column `name` (names only, no ID numbers). It holds real
student names, so it is **git-ignored and never committed**. To set it up:
```bash
copy roster\students.example.csv roster\students.csv   # Mac/Linux: cp roster/students.example.csv roster/students.csv
```
then replace the 6 fake sample names with the real course list.
If the file is empty/missing, students may type any name.

## Tests
```bash
python -m pytest
```
644 tests: token expiry/forgery, trust thresholds, device/name duplication, Excel content,
full API flow, admin-key protection, headcount fallbacks, courses, comments, polls, lecture summary,
homework review (Gemini and GitHub faked), and docs traceability (SRS ↔ tests ↔ diagrams).

## Structure
```
app.py              Flask routes (thin HTTP layer)
core/token_manager.py   TokenManager       - HMAC time-window tokens
core/registry.py        AttendanceRegistry - sessions, check-ins, flags (SQLite)
core/roster.py          Roster             - course student list
core/headcount.py       HeadcountService   - YoloCounter / GeminiCounter / OpenCVFaceCounter
core/trust.py           TrustEvaluator     - scans vs headcount
core/report.py          ReportGenerator    - Excel (Summary / Attendance / Flags + feature sheets)
core/sheet.py           AttendanceSheet    - online sheet + CSV
core/courses.py         CourseRegistry, CourseSummary
core/comments.py        CommentBoard
core/polls.py           PollRepository
core/lecture_summary.py LectureSummarizer, SummaryStore (Gemini Files API)
core/homework.py        HomeworkRepository, HomeworkReviewer (GitHub + Gemini)
core/llm.py             shared Gemini helper
features/               courses, comments, polls, summary, homework: register(app, ctx) -> Blueprint
static/                 lecturer.html, projector.html, scan.html, sheet.html, homework.html, theme.css,
                        plugins.js + plugins/<feature>.<page>.js
tests/                  unit + integration tests
```
