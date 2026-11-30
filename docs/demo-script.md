# Demo script: 10-minute class demo

**Presenters:** Liel Avidor and Sagi Azuz (together). **What is shown:** the `attendance/` module (Flask + SQLite) live in class, then the design documents.
**Roles:** Liel drives the laptop (lecturer page, projector, Excel). Sagi drives the phones and the class (asks classmates to scan, shows the device-reuse block, takes the class photo). Both talk.

---

## (a) Pre-demo checklist

Do this **before** the class starts. The tunnel must be up at least 10 minutes before the demo.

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
- [ ] Backup video of the full flow is ready on the laptop (and on a USB stick).
- [ ] Projector window in full-screen (its URL contains the admin key - threat T3 in the [SRS](SRS.md)).
- [ ] Docs open in browser tabs: [SRS](SRS.md), [diagrams](diagrams.md), [testing strategy](testing-strategy.md), [headcount results](headcount-results.md).

---

## (b) Live flow: minute by minute

| Minute | Who | What is shown | What is said |
|---|---|---|---|
| 0:00-1:00 | Liel | Title slide / root README | The problem: calling names wastes time, paper sheets and static QR codes are easy to fake, and the lecturer gets no reliable data. Our scope: feature 1 (attendance) is implemented; features 2-5 are designed only. KISS: Flask + one SQLite file, no Docker. |
| 1:00-2:00 | Liel | Lecturer page (via https): type a course name, open a lecture | Opening a lecture creates a session id and a secret admin key. Every lecturer action needs that key. |
| 2:00-3:00 | Liel | Open the projector page (full-screen) | The big QR changes every 10 s and is signed with HMAC. The small "join" QR opens the scan page. The QR text is `ATT:<session>:<token>`, not a URL, so a normal camera app does nothing with it. |
| 3:00-5:00 | Sagi + class | Classmates scan the join QR, pick their name once, tap "Scan", point at the board; the projector counter rises | One page, no install, no login. The name is remembered on the phone, so next time it is one tap. |
| 5:00-6:00 | Sagi | Same phone: tap "החלף", pick a **second** name, scan again → rejected; lecturer page shows the flag count rise | One check-in per student and one student per device per lecture. The rejected attempt is still recorded as a `device_reuse` flag for the report. |
| 6:00-7:00 | Sagi → Liel | Photograph the class with the laptop/phone and upload it on the lecturer page ("סופר... זה יכול לקחת עד דקה") | The photo is processed in memory and never saved; only a number comes back. No face recognition. Gemini takes about 7-9 s through our endpoint. |
| 7:00-7:20 | Liel | Trust result (GREEN / YELLOW / RED + score) | Tolerance is max(2, 10% of the headcount). More scans than heads → RED (fake check-ins). More heads than scans → YELLOW (someone did not scan). |
| 7:20-7:40 | Liel | Tap "📊 גיליון אונליין": the live online spreadsheet of all students (present rows green), counts and trust; tap "הורדת CSV" | The online spreadsheet (FR-15) updates every 3 s while students scan; the CSV opens in Google Sheets. |
| 7:40-8:00 | Liel | Download the Excel report (the offline copy), open it: Summary / Attendance / Flags | Hebrew, right-to-left; the same table as the online sheet, plus the summary and the flags. |
| 8:00-9:30 | Sagi | Docs: SRS (FR/NFR, threats T1-T7), class + sequence diagrams, testing strategy, traceability tests, headcount results | Every FR is mapped to tests; 250 automated tests run green; the headcount choice was made from real measured photos, not guesses. |
| 9:30-10:00 | Liel + Sagi | Conclusion | What worked, honest limitations (cellular data, Gemini variance), future work (features 2-5). Questions. |

---

## (c) Talking points

- **HMAC rotating QR.** The token is an HMAC-SHA256 of the session and the current 10-second window, using the server's `SECRET_KEY`. The token of the **previous window is also accepted**, so a token lives 10-20 s. A photo forwarded to a friend at home expires.
- **Plain-text QR.** The payload is `ATT:<session>:<token>`, not a URL. Only our scan page understands it and sends it to the server.
- **Admin key.** Each lecture gets a random admin key. The QR, status, headcount, close and report endpoints return 403 without it, so nobody can fetch the current token from home.
- **One check-in per student and per device per lecture.** A second name from the same phone, or the same name from another phone, is rejected with HTTP 409 and recorded as a flag.
- **Asymmetric trust rule.** tolerance = max(2, 10% of headcount); scans > heads + tolerance → **RED**; heads > scans + tolerance → **YELLOW**; else **GREEN**. RED means possible fraud; YELLOW only means someone present did not scan.
- **Strategy pattern.** `HeadcountService` delegates to a counter: `GeminiCounter`, `YoloCounter` or `OpenCVFaceCounter`, chosen by `HEADCOUNT_PROVIDER`; manual entry always works. A new model is added without touching the rest of the code.
- **Privacy.** The class photo is kept in memory only and never saved; no face recognition, only a number. The real roster (`roster/students.csv`) and `.env` are git-ignored and never committed; only names are used, no ID numbers.
- **TDD.** Tests were written first; 250 automated tests, including docs traceability tests (SRS ↔ testing strategy ↔ diagrams ↔ SoW ↔ README links).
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
   A: TDD with pytest: 250 automated tests (unit, API integration, robustness, docs traceability), plus real tests on a phone and on real class photos.
8. **Q: Why not integrate with Moodle or the university portal?**
   A: The assignment guidelines exclude Moodle, Zoom and "מידע אישי". The lecturer gets a plain Excel file that can be uploaded anywhere.
9. **Q: What happened to the Docker / React platform in the repository?**
   A: That is Sagi's platform prototype, an alternative architecture we considered and rejected because of KISS (6 Docker services, Postgres, Redis, MinIO; GPS, Moodle sync). It is kept for reference.
10. **Q: Why does the projector need internet if the server is on the laptop?**
    A: Phones need HTTPS for the camera, so we expose the laptop through a cloudflared tunnel; the QR libraries also load from public CDNs.
