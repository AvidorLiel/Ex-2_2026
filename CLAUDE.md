# CLAUDE.md — Project context for Claude Code

## Who I am working with
- **Liel Avidor** (owner of this machine). Partner: **Sagi Azuz**.
- **Always answer Liel in Hebrew.** She asked for explanations that are very detailed,
  precise and simple: explain *what* we are doing and *why*, then give numbered
  step-by-step instructions (exact file names, exact buttons, exact commands, where to click
  in VS Code / Windows). After each step, say how to check it worked. Never assume she knows
  a term — explain it in one simple sentence.
- Work one stage at a time. After finishing a stage, stop, summarize in Hebrew what changed,
  and ask before moving on.
- Liel has an exam on 30/11, so she wants to **finish everything today**. Keep focus; no
  extra features.

## The assignment
- Course: Introduction to Software Engineering (OOP / OOD), Ariel University. Ex2.
- Spec: `I2SE_Exe2.docx.pdf` (in Liel's Downloads folder; Sagi also committed a copy at the repo root). **Deadline: 30/11/2026** (extended).
- It is mainly a **design** assignment. Deliverables (the "To Do" list in the PDF):
  1. Repo + README (problem + scope)  2. Submit form  3. Tools report (tested in real life)
  4. SoW  5. SRS  6. Use cases  7. Main software components
  8. Class diagrams + sequence diagrams  9. Testing strategy (per class)
  10. KISS demo web app  11. 10-minute demo in class  12. Conclusion
- Main feature (most important): attendance — students check in simply; lecturer verifies by
  photographing the class with automatic people count; lecturer gets a spreadsheet.
- Other features (2–5: comments, polls, video ML summary, LLM homework review):
  **designed in the documents only, not implemented.**
- Guidelines: KISS, smartphone web app, no Moodle/Zoom/"מידע אישי" integration,
  "design only what can be implemented".
  - Note: "מידע אישי" in the guidelines is the **name of Ariel University's student portal**
    (do not integrate with it), NOT "personal data".

## Decisions already made (do not reopen)
- **Sagi's platform prototype is in the repo** under `alternative-platform/` (`backend/`, `frontend/`,
  docker-compose*.yml, .env.example, IMPLEMENTATION_STATUS.md, GEMINI_*.md, master_prompt.txt ...); moved there with
  `git mv` on 2026-11-30 with Sagi's agreement (history kept). Otherwise keep it **exactly as is** —
  do not delete, move or edit his files. It is documented as "platform prototype – alternative
  architecture considered and rejected (KISS)". We do not build on it.
- In the docs, Sagi's Docker/Postgres/React platform is presented as **"an alternative
  architecture we considered and rejected because of KISS"**: heavy (6 Docker services,
  Postgres, Redis, MinIO) and over-scoped (GPS, Moodle sync, 500 ms QR). Do not invent any
  details beyond that.
- **The demo is the `attendance/` module** (read `attendance/README.md`):
  Flask + SQLite (no Docker), Python only.
  - `core/token_manager.py` TokenManager — HMAC time-window QR token, 10 s, previous window
    accepted. QR text is `ATT:<session>:<token>` (not a URL).
  - `core/registry.py` AttendanceRegistry — sessions, check-ins, flags. One check-in per
    student and per device per lecture; suspicious attempts become flags.
  - `core/roster.py` Roster — names from `roster/students.csv` (column `name`).
  - `core/headcount.py` HeadcountService (Strategy): GeminiCounter / YoloCounter /
    OpenCVFaceCounter + manual entry fallback. Photos processed in memory, never saved.
  - `core/trust.py` TrustEvaluator — tolerance = max(2, 10% of headcount);
    scans > heads + tol → RED, heads > scans + tol → YELLOW, else GREEN.
  - `core/report.py` ReportGenerator — Excel (Hebrew, RTL): Summary / Attendance / Flags.
  - `app.py` Flask routes; `static/` lecturer.html, projector.html, scan.html.
  - `tests/` — 250 pytest tests (must stay green).
- Phones need HTTPS for the camera → use cloudflared everywhere (not ngrok):
  `winget install --id Cloudflare.cloudflared`, then `cloudflared tunnel --url http://localhost:5000`.

## Privacy rules
- `attendance/roster/students.csv` holds **real student names** → must be in
  `attendance/.gitignore` and never committed/pushed.
- `Intro2SE_Ex1 inks (Responses) - Form Responses 1.csv` — do not open or use.
- `attendance/.env` holds `SECRET_KEY` and `GEMINI_API_KEY` → never commit, never print the key.
- Liel's and Sagi's university emails in Sagi's code are OK (they are the project owners).
  The assignment PDF `I2SE_Exe2.docx.pdf` in the repo is OK.

## Workflow rules
- One git branch per feature/deliverable: `feature/<name>` (`chore/<name>` for maintenance).
- Parallel work uses subagents, each in its own git worktree — never on `main` directly.
- TDD: write the failing test first, then the code/docs that make it pass.
  `python -m pytest -q` in `attendance/` must be green before asking for approval.
- Before ANY merge into `main` or push of `main`: show Liel a summary (branch, files changed,
  test result, what to check) and WAIT for the word "מאשרת". Pushing feature branches to
  origin as a backup is allowed.
- Merge with `git merge --no-ff` so each feature is visible in history.

## Git rules
- Remote: `origin` → https://github.com/AvidorLiel/Ex-2_2026 (branch `main`).
- Never `git push` without Liel's explicit OK (Sagi may have work too).
- Commit in small steps with clear messages.
- At the end of each completed stage (tests green), propose a commit with a clear message
  and wait for Liel's OK. Push only at the points the project manager marks with PUSH.

## Status checklist (update this list as work is done)
- [x] `attendance/` exists in the repo, venv created, `pip install -r requirements.txt`
- [x] `python -m pytest` in `attendance/` → 27 passed (now 651 after courses + features 2–5 + homework v2 + reopen registration + ui-theme + repo-clarity + accounts (branch) + repo-clarity, 2026-11-30)
- [x] Server runs: `python app.py` → http://localhost:5000
- [x] Real roster placed in `attendance/roster/students.csv` (104 names) + git-ignored
      (fake sample list committed as `roster/students.example.csv`)
- [x] `GEMINI_API_KEY` set in `attendance/.env`; photo count works (gemini-3.5-flash-lite +
      thinking high, 7–9 s via the endpoint; docs/headcount-results.md)
- [ ] Phone test through cloudflared HTTPS: Android S23 Ultra/Chrome on home Wi-Fi OK;
      cellular failed; iPhone/Safari on university Wi-Fi OK (check-in + anonymous comment, 30/11);
      Sagi's phone, join-QR retest = TBD
- [x] docs/SoW.md
- [x] docs/SRS.md (numbered FR/NFR, threats & mitigations, features 2–5 "designed only")
- [x] Sagi's prototype merged into main (chore/sync-sagi), .gitignore = union of both
- [x] docs traceability tests (attendance/tests/test_docs_traceability.py)
- [x] docs/use-cases.md (UC-1..UC-7 implemented, UC-8..UC-11 designed only)
- [x] docs/components.md
- [x] docs/diagrams.md (Mermaid: class diagram of core/ classes; sequence: student
      check-in, photo headcount + report; deployment) — rendering not yet checked visually
- [x] docs/testing-strategy.md (map each FR → tests in attendance/tests);
      tests now 103 passed + 2 xfailed (known OpenCV 5.x bug) — fix in branch fix/robustness
- [x] docs/tools-report.md (html5-qrcode, qrcode.js, Flask, SQLite, openpyxl,
      Gemini vs YOLO vs OpenCV, cloudflared — real results filled in by Liel, never invented)
- [x] docs/demo-script.md (10 minutes + backup plan: recorded video)
- [x] docs/conclusion.md
- [x] docs/headcount-results.md; fix/public-url (PUBLIC_BASE_URL) + fix/red-retake-hint merged
- [x] Gap closing (2026-11-30): FR-15 online sheet, feature 5 homework POC, feature 4 analysis,
      client stories. attendance/sample_homework/ + sample_video/ are git-ignored (student emails).
- [x] Root README.md rewritten (problem, scope, how to run, links to docs)
- [x] Final merge + push of main (2026-11-30, with Liel's OK)
- [x] Submission via the course form (Liel); SoW row 2 Done
- [x] Courses (FR-16) + feature modules/plugins implemented (integration/all-features)
- [x] Features 2–5 implemented: comments FR-20..22, polls FR-23..25, lecture summary FR-26..28,
      homework review FR-29..31; smoke test 35/35 + headless Edge page check (2026-11-30)
- [x] Docs updated for all features (branch docs/all-features); 651 tests passed
- [x] fix/reopen-registration (FR-17) + feature/ui-theme (theme.css, course selector + 3 tabs, assignments UX,
      tables, 651 tests) pushed as branches – merge into main waits for Liel's "מאשרת"
- [x] main: ui-theme + reopen merged; chore/repo-clarity merged (alternative-platform/, CI, screenshots)
- [x] feature/accounts merged into main (61e082d, 651 tests, 2026-11-30): accounts + roles, lecturer isolation,
      per-course roster + account<->name links, lockout, nav bar. Course join = typing the 6-char code only (no join QR;
      the only QR is the attendance QR on the projector). Demo data: `python tools/reset_demo.py` (backup + seed).
- [ ] Manual browser/phone demo test of the plugin cards (comments, poll, summary, homework) = TBD

## How to start a new session
1. Check the real state (files, `git status`, run the tests) and update the checklist above.
2. Tell Liel in Hebrew: what is done, what is next, and the exact steps for the next item.
