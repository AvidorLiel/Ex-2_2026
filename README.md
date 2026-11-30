# Smart Classroom Tools: Smart Verifiable Attendance + 4 teaching features

[![tests](https://github.com/AvidorLiel/Ex-2_2026/actions/workflows/tests.yml/badge.svg)](https://github.com/AvidorLiel/Ex-2_2026/actions/workflows/tests.yml)

> **▶ Run the project: the attendance/ folder**
>
> ```bat
> cd attendance
> .venv\Scripts\activate
> python app.py
> ```
>
> All 5 features live here. (First time: see [Quick start](#quick-start-windows) for creating the venv and `.env`.)

Ex2, Introduction to Software Engineering (OOP / OOD), Ariel University.
**Team:** Liel Avidor, Sagi Azuz.

## Screenshots

[🎬 סרטון הדרכה (93 שניות): attendance/tutorial_video/tutorial.mp4](attendance/tutorial_video/tutorial.mp4)

All screenshots use an invented demo roster (no real students).

| Projector (rotating QR + poll + questions) | Phone check-in |
|---|---|
| ![Projector](docs/screenshots/projector.png) | ![Phone check-in](docs/screenshots/checkin.png) |

| Lecturer page (tab "🎓 הרצאה": live scans, photo headcount, trust = RED) | Assignments (tab "📝 מטלות") |
|---|---|
| ![Lecturer page](docs/screenshots/lecturer.png) | ![Assignments](docs/screenshots/assignments.png) |

**Excel report** (sheets "סיכום" and "נוכחות" of the same demo lecture):

![Excel report](docs/screenshots/excel.png)

## Problem

"The current use of online tools for teaching are not 'doing it'. We need better, simpler and LLM-ready tools for proper learning." (assignment)

Attendance shows the problem clearly: calling out names wastes class time, a paper sheet or a static QR code is easy to fake (a friend signs for you or forwards a photo of the code), and the lecturer gets no reliable data afterwards.

## Scope

**Implemented and demoed: Feature 1, Smart Verifiable Attendance** (in [`attendance/`](attendance/README.md))
- The projector shows a rotating QR code (new every 10 s, signed with HMAC).
- Students open a web page on their own phone, pick their name once, and scan the QR inside the page. One check-in per student and per device per lecture; suspicious attempts are flagged.
- The lecturer photographs the class; a model counts the people (only a number).
- The system compares check-ins with the headcount and shows a trust level (GREEN / YELLOW / RED).
- The lecturer sees a live **online spreadsheet** of all students (present/absent, time, trust status; refreshes every 3 s; CSV download for Google Sheets / Excel) and downloads an Excel report (Summary / Attendance / Flags).

**Also implemented** (feature modules in `attendance/features/`) - [SRS](docs/SRS.md) FR-16, FR-20..FR-31:
- **Look and navigation:** one theme (`static/theme.css`, blue + sky accent, Hebrew RTL, mobile-first, contrast ≥ 4.5:1); the lecturer page has a course selector "קורס: ... ▾" and three tabs "🎓 הרצאה" / "📝 מטלות" / "📊 הקורס".
- **Courses:** lectures grouped in a course with a secret course key; course tab ("📊 הקורס") with attendance across lectures and the Excel "סיכום קורס".
- **Feature 2, comments:** checked-in students send short questions (optionally anonymous to the class); live list for the lecturer, optional projector view.
- **Feature 3, polls:** the lecturer opens a 2–5 option poll; phones vote once; live bars on the lecturer page and projector.
- **Feature 4, lecture summary:** upload a recording (Gemini Files API, deleted afterwards) or a transcript → structured Hebrew summary, `.md` download ([earlier analysis](docs/feature4-video-summary-analysis.md)).
- **Feature 5, homework review:** students submit a public GitHub repo; one LLM review per submission + one anonymized listwise ranking; each student sees only their own review and an anonymized comparison ([earlier POC](docs/feature5-homework-poc.md)).
- The lecture Excel report gets extra sheets when a feature has data: הערות, סקרים, סיכום הרצאה, מטלות.

**Pages:** `/lecturer` (lecturer), `/scan` (students), `/projector` (class screen), `/sheet` (online spreadsheet), `/course` (opens the "📊 הקורס" tab of the lecturer page; course dashboard), `/homework/<id>` (homework submission and own review).

**Out of scope**
- No integration with Moodle, Zoom, or the university's "מידע אישי" student portal.
- No face recognition; class photos are **not stored** (processed in memory only).
- No ID numbers (names only), no GPS, no student accounts or login.

## Architecture (6 lines)

1. **Flask + SQLite**: one Python server (`attendance/app.py`, a thin HTTP layer) and one SQLite file - no Docker, no database server.
2. **Core classes** in `attendance/core/`: `TokenManager` (HMAC QR tokens), `AttendanceRegistry` (sessions, check-ins, flags), `Roster`, `TrustEvaluator`, `ReportGenerator` (Excel); for the features `CourseRegistry`, `CommentBoard`, `PollRepository`, `LectureSummarizer`, `HomeworkRepository` / `HomeworkReviewer`, and `core/llm.py` (shared Gemini helper).
3. **Static pages** in `attendance/static/`: `lecturer.html`, `projector.html`, `scan.html`, `sheet.html`, `homework.html`, `theme.css` (one theme for all pages) (plain HTML/JS, Hebrew RTL).
4. **Feature modules (plugins)**: each `attendance/features/<name>.py` has `register(app, ctx)` (own Flask Blueprint, own SQLite tables, optional Excel sheet); its page scripts are `static/plugins/<name>.<page>.js`, loaded by `static/plugins.js`.
5. **Headcount via the Strategy pattern**: `HeadcountService` with `GeminiCounter` (default: `gemini-3.5-flash-lite`, thinking `high`), `YoloCounter`, `OpenCVFaceCounter`, plus manual entry.
6. **HTTPS for phones** (needed for the camera) through a `cloudflared` quick tunnel; its URL goes into `PUBLIC_BASE_URL`.

Details: [components](docs/components.md) and [diagrams](docs/diagrams.md).

## Quick start (Windows)

```
cd attendance
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edit `attendance/.env`: set `SECRET_KEY` (a long random string) and `GEMINI_API_KEY` (free key from aistudio.google.com; without it, enter the headcount manually; the summary and the homework review need it). Optional: `GITHUB_TOKEN` for private repos / a higher GitHub rate limit. Then:

```
python app.py
```

Open http://localhost:5000/lecturer on the laptop. For phones, in a second terminal (install once with `winget install --id Cloudflare.cloudflared`):

```
cloudflared tunnel --url http://localhost:5000
```

Copy the printed `https://....trycloudflare.com` address into `PUBLIC_BASE_URL` in `attendance/.env`, restart `python app.py`, and open the lecturer page through that https address.

Real class roster: `attendance/roster/students.csv` (one column `name`); start from [`students.example.csv`](attendance/roster/students.example.csv). More: [attendance/README.md](attendance/README.md).

**Before a live demo:** follow the checklist in [docs/demo-script.md](docs/demo-script.md).

## Accounts (branch feature/accounts)

- **First lecturer:** set the variable `LECTURER_CODE` in `attendance/.env` to a code you choose (never commit it), restart the server, open `/register`, choose "מרצה" and type that code. Students register without a code and join a course with its 6-character join code / QR.
- **Demo logins:** `python tools/seed_demo.py` (invented lecturer + 15 invented students; prints the logins).
- Old course links with a secret key keep working; the first logged-in lecturer who opens one becomes its owner.

## 👥 משתמשים, תפקידים והרשאות

(ענף `feature/accounts`.) כל פעולה נבדקת **בשרת** – גם אם מישהו מנסה לגשת ישירות ל-API, הוא מקבל 403.

| פעולה | אורח (לא מחובר) | סטודנט | מרצה (לא הבעלים של הקורס) | מרצה בעל הקורס |
|---|---|---|---|---|
| צפייה בקורס | ✗ | רק קורסים שנרשם אליהם – הנוכחות, המטלות והביקורות **שלו** | ✗ (403) | ✓ הרצאות, נוכחות, סיכום קורס |
| סריקת נוכחות | רק בהרצאה בלי קורס, בקורס ישן, או בקורס שמאפשר רישום בלי חשבון | ✓ בקורס שנרשם אליו (בלי בחירת שם) | – | – |
| הערות | ✓ אחרי רישום להרצאה | ✓ אחרי רישום להרצאה | ✗ (403) | ✓ רואה, מסמן "נענה", מציג במקרן |
| סקרים | ✓ הצבעה אחרי רישום להרצאה | ✓ הצבעה אחרי רישום להרצאה | ✗ (403) | ✓ פותח, סוגר, רואה תוצאות |
| הגשת מטלה | כמו סריקת נוכחות | ✓ בקורס שנרשם אליו | – | – |
| יצירת מטלה | ✗ | ✗ | ✗ (403) | ✓ |
| דוח Excel | ✗ | ✗ | ✗ (403) | ✓ דוח הרצאה + "סיכום קורס" |
| הגדרות קורס (קוד הצטרפות, רישום בלי חשבון, ייבוא רשימה) | ✗ | ✗ | ✗ (403) | ✓ |

**בעלות על קורס.** קורס שמרצה מחובר יוצר שייך לו (`owner_id`). מרצה רואה ומנהל **רק** את הקורסים שבבעלותו; מרצה אחר מקבל 403 בכל נקודת קצה של הקורס, של ההרצאות שלו (נוכחות, הערות, סקרים, Excel) ושל המטלות – גם אם יש בידו מפתח של הרצאה. מסך המקרן (מחשב שלא מחובר) ממשיך לעבוד עם מפתח ההרצאה.

**קורסים ישנים (מלפני מערכת החשבונות).** לקורס כזה אין בעלים, והוא ממשיך לעבוד עם המפתח הסודי שלו. המרצה המחובר **הראשון** שפותח אותו עם קישור הכניסה (המפתח) הופך לבעלים שלו; מרצה שני שמנסה אחריו נחסם (403), ומרגע זה גם המפתח לבדו כבר לא מספיק.

**חשבונות דמו** – נוצרים **רק מקומית** כשמריצים `python tools/seed_demo.py` (מתוך `attendance/`), או `python tools/reset_demo.py` – שמעביר קודם את מסד הנתונים הנוכחי לגיבוי עם תאריך ב-`attendance/backups/` (לא מוחק) ומתחיל מסד נקי. כל השמות בדויים. הסקריפט מדפיס את קודי ההצטרפות של הקורסים (הם לא כתובים כאן כי כל הרצה יוצרת קוד אחר).

| חשבון | תפקיד | סיסמה | מה יש בו |
|---|---|---|---|
| `lecturer@demo.local` | מרצה | `demo1234` | הקורס "מבוא להנדסת תוכנה – דמו" (3 הרצאות, סקר, מטלה) |
| `lecturer2@demo.local` | מרצה | `demo1234` | הקורס "מבני נתונים – דמו" (הרצאה אחת) – לא רואה את הקורס של `lecturer` ולהפך |
| `student01@demo.local` … `student10@demo.local` | סטודנט | `demo1234` | רשומים לקורס של `lecturer` ומקושרים לשמם ברשימת הדמו |
| `student11@demo.local` … `student15@demo.local` | סטודנט | `demo1234` | חשבונות בלי קישור – להדגמת הצטרפות ובחירת שם; `student13`–`student15` רשומים לקורס של `lecturer2` |

**איך רשימת הקורס מתחברת לחשבונות.** לכל קורס יש רשימה **משלו** (לא עוד רשימה גלובלית אחת לכל הקורסים): המרצה מייבא CSV (עמודה `name`, ועמודה `email` – רשות), או שהרשימה נבנית מהסטודנטים שמצטרפים. כל שם ברשימה מקושר לחשבון אחד לכל היותר, וכל חשבון לשם אחד בכל קורס. אחרי הזנת קוד ההצטרפות: אם המייל מופיע ברשימה – הקישור אוטומטי; בקורס בלי רשימה מיובאת – השם מהחשבון נוסף לרשימה; אחרת הסטודנט בוחר את שמו מבין השמות הפנויים, או לוחץ "השם שלי לא ברשימה" ומחכה לאישור המרצה. ניסיון לתבוע שם תפוס נחסם ומסומן למרצה (🚩). מרגע הקישור – הנוכחות, ההגשות, ההערות והסקרים נרשמים בשם המקושר, וה-Excel מציג אותו. המרצה רואה לכל שם "🔗 מקושר" / "טרם הצטרף" ויכול לבטל קישור.

**הרשמת מרצה.** כדי להירשם כמרצה צריך קוד מרצה, שמוגדר במשתנה `LECTURER_CODE` בקובץ `attendance/.env` (הקובץ לא עולה ל-git). מקבלים את הקוד ממי שמפעיל את השרת. אם המשתנה ריק – הרשמת מרצים סגורה. סטודנטים נרשמים בלי קוד ומצטרפים לקורס בהזנת קוד ההצטרפות (6 תווים) בדף הבית שלהם – אין QR להצטרפות; ה-QR היחיד הוא קוד הנוכחות במקרן.

## Documents

| Document | Content |
|---|---|
| [SoW](docs/SoW.md) | Statement of Work: scope, deliverables, risks, alternatives |
| [SRS](docs/SRS.md) | Requirements FR/NFR (FR-1..FR-16 attendance + courses, FR-20..FR-31 features 2-5), threats and mitigations |
| [Use cases](docs/use-cases.md) | UC-1..UC-13, all implemented; 27 client stories |
| [Components](docs/components.md) | Main software components, feature modules, API endpoints |
| [Diagrams](docs/diagrams.md) | Class, sequence and deployment diagrams (Mermaid) |
| [Testing strategy](docs/testing-strategy.md) | Per-class testing, FR → tests mapping |
| [Headcount results](docs/headcount-results.md) | Real measurements: Gemini vs. YOLO vs. OpenCV on class photos |
| [Feature 4 analysis](docs/feature4-video-summary-analysis.md) | Zoom summary vs. lecturer needs; Gemini restructuring POC (now implemented: FR-26..FR-28) |
| [Tools report](docs/tools-report.md) | Tools tested in real life |
| [Demo script](docs/demo-script.md) | 10-minute class demo, checklist, backup plan |
| [Tutorial video script](docs/tutorial-script.md) | ~90-second tutorial video (lecturer + student): captions per screen, one-command re-recording |
| [Conclusion](docs/conclusion.md) | Results vs. requirements, limitations, lessons, future work |
| [Feature 5 POC](docs/feature5-homework-poc.md) | LLM homework review proof of concept on 3 real repos (now implemented: FR-29..FR-31) |
| [Attendance module README](attendance/README.md) | How to run the module, pages, trust rule |

## Tests

651 automated pytest tests (unit, API integration, robustness, features 2-5, docs traceability, README links):

```
cd attendance
.venv\Scripts\activate
python -m pytest -q
```

## Team

- **Liel Avidor**
- **Sagi Azuz**

## Note on [`alternative-platform/`](alternative-platform/README.md) (`backend/`, `frontend/`, `docker-compose*.yml`)

These folders are **Sagi's platform prototype** (Docker, Postgres, React): an alternative architecture we considered and **rejected because of KISS** (6 Docker services, Postgres, Redis, MinIO; GPS, Moodle sync, 500 ms QR). It is kept in the repository for reference only and is not part of the delivered demo. See [SoW](docs/SoW.md) §9.

## Privacy

- The real class roster (`attendance/roster/students.csv`), the secrets file (`attendance/.env`) and class photos (`attendance/sample_photos/`) are **git-ignored** and never committed. Only a fake `students.example.csv` is in the repository.
- Class photos are processed in memory and never saved; only the number of people is stored.
- Lecture recordings are kept in memory, uploaded to Gemini only for the summary and deleted there afterwards; only the summary is stored. Homework prompts contain no student names or repo URLs.

## Credits

Ideas (not code) were inspired by a classmate's public project "Class-Companion", used with permission.
