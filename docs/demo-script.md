# Demo script: 10-minute class demo

**Presenters:** Liel Avidor and Sagi Azuz (together). **What is shown:** the `attendance/` module (Flask + SQLite) live in class: attendance + online sheet (feature 1), courses, comments (2), poll (3), lecture summary (4), homework review (5), then the design documents.
**Roles:** Liel drives the laptop (lecturer page, projector, Excel). Sagi drives the phones and the class (asks classmates to scan, shows the device-reuse block, takes the class photo). Both talk.

---

## (a) Pre-demo checklist

Do this **before** the class starts. The tunnel must be up at least 10 minutes before the demo.

- [ ] **Clean demo data (accounts branch):** stop the server, run `python tools/reset_demo.py` (from `attendance/`), start the server again. The current database is moved to `attendance/backups/attendance-<date-time>.db` (nothing is deleted) and a clean database is seeded with invented names only: `lecturer@demo.local`, `lecturer2@demo.local`, `student01`–`student15@demo.local` (password `demo1234`). `student01`–`student10` are already linked to their names in the demo roster; `student11`–`student15` are not – use one of them to show joining with the code and picking the name live. The script prints the join codes.

- [ ] Laptop is on power; Windows sleep / screen-off is turned off for the session.
- [ ] Terminal 1: start the tunnel **at least 10 minutes before** the demo:
      `cloudflared tunnel --url http://localhost:5000`
      (a quick tunnel gets a **new URL every time** - never reuse yesterday's URL).
- [ ] Copy the printed `https://....trycloudflare.com` URL into `PUBLIC_BASE_URL=` in `attendance/.env`
      (the projector then puts this URL in the "join" QR and prints it on screen).
- [ ] Terminal 2: start the server (one command per line):

  ```
  cd attendance
  .venv\Scripts\activate
  python app.py
  ```

  Always from `C:\projects_2026-2027\Ex-2_2026\attendance` (not from a git worktree copy): the lectures are kept in
  `attendance\attendance.db` next to `app.py`, so an open lecture survives a restart only with the same folder.
  **Do not restart the server during the demo; if it was restarted, open a new lecture and reopen the projector.**

- [ ] Open the lecturer page **through the https URL** (`https://....trycloudflare.com/lecturer`), not `localhost`.
      If it is opened via `localhost` while `PUBLIC_BASE_URL` is empty, the page warns:
      "סטודנטים לא יוכלו להיכנס דרך localhost – פתחו דרך כתובת ה-https".
- [ ] Test `/scan` from **one phone on the campus Wi-Fi** (page opens, name picker works, camera opens).
      Do not rely on cellular data: in our test the page did not open over cellular data.
      (A full rehearsal on the university Wi-Fi was done on 2026-11-30 – see conclusion.md §3.2.)
- [ ] Gemini key works: upload **one** test photo in a test lecture and get a number (expect about 7-9 s).
- [ ] Roster loaded: the scan page finds a real name when typing part of it (`roster/students.csv` present locally).
- [ ] **Course:** on the lecturer page create the course before class ("צור קורס"), keep it selected; open the demo lecture inside it.
- [ ] **Summary file:** prepare a short transcript (`.txt` / `.vtt`) and/or a short recording on the laptop. Summarize **from the laptop via `http://localhost:5000/lecturer`** (a long recording can exceed Cloudflare's ~100 s proxy timeout).
- [ ] **Homework:** in the tab "📝 מטלות" click "➕ מטלה חדשה" and create an assignment, submit 2–3 demo repos in advance (Repo A/B/C, fake names) and **run "🔍 בדוק הגשות" BEFORE the demo** (≈1 minute for 3 repos). Keep one demo phone that submitted, to show the student view.
- [ ] Each demo phone that will comment / vote must **check in to the demo lecture** first (comments and polls are only for checked-in phones).
- [ ] Backup video of the full flow is ready on the laptop (and on a USB stick).
- [ ] Projector window in full-screen (its URL contains the admin key - threat T3 in the [SRS](SRS.md)).
- [ ] Docs open in browser tabs: [SRS](SRS.md), [diagrams](diagrams.md), [testing strategy](testing-strategy.md), [headcount results](headcount-results.md).

---

**Two rules for the live demo (from the rehearsal):**
- For the live lecture summary use a **SHORT recording (1–2 min) or a transcript** file – a long recording can exceed the Cloudflare ~100 s limit.
- Open the lecturer page from the **SAME address during the whole demo** (the https tunnel address). Saved courses and lectures live in that browser address; switching between localhost and the tunnel looks like an empty start.

**Demo accounts (branch feature/accounts):** run `python tools/seed_demo.py` once (from `attendance/`). It prints the logins: lecturer `lecturer@demo.local`, students `student01@demo.local` … `student15@demo.local`, password `demo1234` for all, and the course join code. All names are invented – never real students.

**~30 s – lecturers are isolated (FR-42):** log in as `lecturer2@demo.local` in a second browser (or a private window): only "מבני נתונים – דמו" is listed, with the line "מוצגים כאן רק הקורסים שבבעלותך...". Switch back to `lecturer@demo.local`: only "מבוא להנדסת תוכנה – דמו". Say: every endpoint checks the owner on the server – the other lecturer gets 403 even with a link.

## (b) Live flow: minute by minute

| Minute | Who | What is shown | What is said |
|---|---|---|---|
| 0:00-0:40 | Liel | Root README | The problem: calling names wastes time, static QR codes are easy to fake, the lecturer gets no reliable data and no feedback. Scope: all 5 features + courses, KISS: Flask + one SQLite file, no Docker. |
| 0:40-1:20 | Liel | Lecturer page (https): the course is selected, open a lecture; open the projector (full-screen) | A lecture belongs to a course with a secret course key; each lecture has a secret admin key. The big QR changes every 10 s (HMAC); its text is `ATT:<session>:<token>`, not a URL. |
| 1:20-3:00 | Sagi + class | Classmates scan the join QR, pick their name, tap "Scan"; the counter rises. Same phone + second name → rejected, flag count rises | One page, no install, no login. One check-in per student and one student per device; the rejected attempt is recorded as a flag. |
| 3:00-4:00 | Sagi → Liel | Class photo → headcount → trust colour; "📊 גיליון אונליין" (live sheet) | Photo in memory only, only a number comes back. Tolerance max(2, 10%): RED = more scans than heads. The online sheet refreshes every 3 s. |
| 4:00-5:00 | Sagi + class | Feature 2: a phone sends a question with "אנונימי לכיתה"; Liel sees it with the name, marks "סמן כנענה", turns on the projector view → "אנונימי" | Only checked-in phones can write; 300 chars, one message per 10 s; anonymous hides the name from the class, not from the lecturer. |
| 5:00-6:00 | Liel + class | Feature 3: open a poll (2–5 options), phones vote, bars move on the projector; a second vote is rejected; close the poll | One active poll per lecture, one vote per device and per name. |
| 6:00-7:00 | Liel | Feature 4 (laptop, localhost): upload the short transcript → summary (7 sections, "לא מופיע במקור") → "⬇️ הורד .md" | A recording goes to the Gemini Files API and is deleted right after (measured: 30.6 MB in 62 s, then DELETE 200 / GET 403). Comments and poll results are extra signals. |
| 7:00-8:00 | Liel → Sagi | Tab "📊 הקורס": lectures + "סיכום קורס" (search, filter "מתחת ל-80% נוכחות", dots of the last 5 lectures); the assignment with the review already run (rank, reasons, common strengths, recurring mistakes); Sagi's phone shows the student view ("k מתוך n", third, no other names) | One review per submission + one listwise ranking (the POC's absolute grades clustered at 96–97). Prompts see only S1..Sn; a student sees only their own review, only from the submitting phone. |
| 8:00-8:30 | Liel | Download the lecture Excel: סיכום, נוכחות, התראות, הערות, סקרים, סיכום הרצאה, מטלות | Extra sheets appear only when the feature has data; each feature adds its sheet through a hook. |
| 8:30-9:30 | Sagi | Docs: SRS (FR-1..FR-31, threats T1-T12), diagrams (class + sequence), testing strategy, traceability tests, tools report | Every FR is mapped to tests; 643 automated tests run green; plugin architecture let us build the features in parallel. |
| 9:30-10:00 | Liel + Sagi | Conclusion | What worked, honest limitations (synchronous summary/review, Cloudflare timeout, LLM variance), future work. Questions. |

---

## (c) Talking points

- **Live relay (threat T12).** "What if a student video-calls the QR to a friend at home?" The rotating token alone cannot stop that – the friend scans a fresh, valid code. The class photo does: the friend is not in the photo, so there are more scans than heads → RED. (Test: `test_live_relay.py`, 20 in the photo, 23 scans → RED.)
- **HMAC rotating QR.** The token is an HMAC-SHA256 of the session and the current 10-second window, using the server's `SECRET_KEY`. The token of the **previous window is also accepted**, so a token lives 10-20 s. A photo forwarded to a friend at home expires.
- **Plain-text QR.** The payload is `ATT:<session>:<token>`, not a URL. Only our scan page understands it and sends it to the server.
- **Admin key.** Each lecture gets a random admin key. The QR, status, headcount, close and report endpoints return 403 without it, so nobody can fetch the current token from home.
- **One check-in per student and per device per lecture.** A second name from the same phone, or the same name from another phone, is rejected with HTTP 409 and recorded as a flag.
- **Asymmetric trust rule.** tolerance = max(2, 10% of headcount); scans > heads + tolerance → **RED**; heads > scans + tolerance → **YELLOW**; else **GREEN**. RED means possible fraud; YELLOW only means someone present did not scan.
- **Strategy pattern.** `HeadcountService` delegates to a counter: `GeminiCounter`, `YoloCounter` or `OpenCVFaceCounter`, chosen by `HEADCOUNT_PROVIDER`; manual entry always works. A new model is added without touching the rest of the code.
- **Privacy.** The class photo is kept in memory only and never saved; no face recognition, only a number. The real roster (`roster/students.csv`) and `.env` are git-ignored and never committed; only names are used, no ID numbers.
- **Feature modules.** Courses and features 2–5 are `features/<name>.py` with `register(app, ctx)` (own Blueprint, tables, Excel sheet) + `static/plugins/<name>.<page>.js`; `app.py` was not changed per feature.
- **LLM privacy.** Recordings are deleted from Gemini after the summary; homework prompts contain only labels S1..Sn, student content is wrapped as data (prompt-injection guard).
- **TDD.** Tests were written first; 643 automated tests, including docs traceability tests (SRS ↔ testing strategy ↔ diagrams ↔ SoW ↔ README links).
- **Real measured results.** Default model `gemini-3.5-flash-lite` with thinking `high`: 7.4-8.6 s per photo through the real endpoint, mean absolute error 2.6 people; OpenCV and YOLO found only about a third of the students ([headcount-results.md](headcount-results.md)).

---

## (d) Backup plan

| Problem | What we do |
|---|---|
| No internet in class (tunnel, CDN or Gemini unreachable) | Play the recorded backup video of the full flow; then run live on the laptop over `localhost` (lecturer + projector pages) and enter the headcount manually. |
| Counting fails ("אין חיבור לשרת", HTTP 503 / timeout) | **If counting fails, press again; if it fails twice, enter the number manually** (FR-11). In the rehearsal the 1st try failed with "אין חיבור לשרת" and the 2nd try worked. There is no automatic switch to OpenCV/YOLO, on purpose (they undercount → false RED). |
| A phone camera is blocked | Explain: browsers allow the camera only on HTTPS. Make sure the phone opened the `https://....trycloudflare.com` address (the join QR), not `localhost` or `http://`. |
| RED caused by an undercount in the photo | The lecturer page shows "ייתכן שהספירה מהתמונה חסרה – מומלץ לצלם שוב מזווית שרואים את כל השורות": retake the photo from the front, at head height, with all rows in the frame and away from the projector light; or enter the number manually. |
| Projector shows "בעיית רשת – מנסה שוב..." | The tunnel or Wi-Fi dropped for a moment (seen once in the rehearsal, ~36 s; the server and the lecture were fine). Wait: the message clears by itself after the next good refresh. Keep the projector tab in front, full screen (a hidden tab refreshes slowly; it refreshes at once when shown again). If it does not clear within a minute, check the tunnel terminal. |
| Projector shows "אין הרשאה / ההרצאה לא נמצאה" | A real answer from our server: wrong key or unknown lecture (for example the server was restarted from another folder). Open a new lecture and reopen the projector from the lecturer page. |
| A phone shows "no network connection" | It is probably on cellular data; switch it to the campus Wi-Fi. |
| Summary request fails or times out through the tunnel | Run it from the laptop via `http://localhost:5000/lecturer`; use the short transcript instead of the recording; or show a summary made before class. |
| Homework review is slow / fails during the demo | Do not run it live: it was run before the demo; just open the results in the tab "📝 מטלות" ("הצג הגשות"). If Gemini is down, show the tools report results. |
| A phone cannot comment / vote (403) | It did not check in to this lecture from this phone: check in first. |
| A student is not in the roster | They cannot check in; mention it as a known limitation (the lecturer edits the CSV). |

---

## (e) Likely questions from the lecturer

1. **Q: What stops a student from sending a photo of the QR to a friend at home?**
   A: The token changes every 10 s and is valid for at most 20 s. A friend on a live call could still make it in time, but then scans exceed heads and the trust level turns RED.
2. **Q: Why not just use GPS?**
   A: KISS and privacy. GPS needs permissions, is inaccurate indoors and is easy to spoof. The photo headcount checks the one thing that matters: how many people are really in the room.
3. **Q: Do you store the class photo or recognise faces?**
   A: No. The photo is processed in memory and discarded; only the number and the method are stored. No face recognition.
4. **Q: Why Gemini and not an offline model?**
   A: We measured on 4 real class photos: YOLO and OpenCV found about a third of the students, which would give a false RED for an honest class. Gemini 3.5 Flash Lite (thinking high) had a mean error of 2.6 people.
5. **Q: What if Gemini is down?**
   A: The lecturer types the number manually. A wrong automatic number is worse than no number, so there is no silent fallback.
6. **Q: Can one student check in several friends from one phone?**
   A: No. One student per device per lecture; the attempt is rejected and appears in the Flags sheet. Clearing browser data creates a new device id, but then the headcount catches the extra scans.
7. **Q: How did you test it?**
   A: TDD with pytest: 643 automated tests (unit, API integration, robustness, docs traceability), plus real tests on a phone and on real class photos.
8. **Q: Why not integrate with Moodle or the university portal?**
   A: The assignment guidelines exclude Moodle, Zoom and "מידע אישי". The lecturer gets a plain Excel file that can be uploaded anywhere.
9. **Q: What happened to the Docker / React platform in the repository?**
   A: That is Sagi's platform prototype, an alternative architecture we considered and rejected because of KISS (6 Docker services, Postgres, Redis, MinIO; GPS, Moodle sync). It is kept for reference.
10. **Q: Why does the projector need internet if the server is on the laptop?**
    A: Phones need HTTPS for the camera, so we expose the laptop through a cloudflared tunnel; the QR libraries also load from public CDNs.
11. **Q: Can the LLM homework review be trusted as a grade?**
    A: No, it is advice for the lecturer. We use a listwise ranking with reasons because absolute grades clustered at 96–97; prompts are anonymized and guarded against prompt injection.
12. **Q: Where does the lecture recording go?**
    A: It stays in memory on the laptop, is uploaded to the Gemini Files API only for the summary, and is deleted there right after (also on failure). Only the summary is stored.
13. **Q: Can one lecturer see another lecturer's course?**
    A: No. Every course endpoint needs the course's random key (403 otherwise).
