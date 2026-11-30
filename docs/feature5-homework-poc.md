# Feature 5: LLM homework review – proof of concept

> **Now implemented** – see [SRS](SRS.md) FR-29..FR-31 (`attendance/features/homework.py`, `attendance/core/homework.py`) and the real results in [tools-report.md](tools-report.md) §16. This document keeps the earlier analysis/POC.

Ex2, Introduction to Software Engineering. Feature 5 ("LLM deep review of homework, including comparison to other
students") is **designed only** (SRS FR-29..FR-31, use case UC-11). In the course Q&A the lecturer shared the list of
Ex1 repositories "so we can test the 5. task". This document reports one real run of a small proof of concept (POC).

- **Tool:** [`attendance/tools/homework_review_poc.py`](../attendance/tools/homework_review_poc.py) – a command-line
  script, **not part of the web app**.
- **Tests:** [`attendance/tests/test_homework_review_poc.py`](../attendance/tests/test_homework_review_poc.py) – 23 tests,
  all HTTP (GitHub and Gemini) faked; written before the code (TDD).
- **Run date:** 2026-11-30. Model: `gemini-3.5-flash-lite`, thinking level `high` (our existing `GEMINI_MODEL` /
  `GEMINI_THINKING` settings).

## 1. Privacy

- The lecturer's list (`attendance/sample_homework/repos.csv`) contains **student emails**. It is git-ignored and never
  committed. The tool finds the column whose cells are GitHub links **by content** and reads only that column.
- Repositories are reported only as **Repo A / B / C**. The URL and the GitHub owner are never printed, never saved in
  the result and never sent to Gemini (a test checks this). The prompt asks the model not to mention any person's name.
- The repositories' code itself is sent to the Gemini API (Google). For real use this needs the students' consent and the
  university's approval (see §6).

## 2. Method

1. Read the repo URLs from the CSV (normalized to `https://github.com/<owner>/<repo>`, duplicates removed).
2. Take repos in file order; keep the first **3** that are public and readable (GitHub REST API: repo metadata + file
   tree of the default branch; raw files from `raw.githubusercontent.com`). Private or missing repos are skipped.
3. Per repo, send the root **README** + up to **5 small source files** (≤ 20 KB each; vendored folders such as
   `node_modules/` skipped; shallow paths first; one test file is always included when the repo has one). Each file is
   cut after 6,000 characters (marked `[truncated]`).
4. **One Gemini call per repo** (JSON mode) with the rubric below → a review and an **unofficial** suggested grade 0–100.
5. **One comparison call** with the three reviews → common strengths, recurring mistakes, notes.

### Rubric

| Criterion | What the model is asked to judge |
|---|---|
| Correctness | Does the code do what the README / assignment says; obvious bugs |
| Design/OOP | Classes, responsibilities, coupling, patterns, KISS |
| Clarity | Naming, structure, README, comments |
| Tests | Are there tests, what do they cover |
| Suggestions | 2–4 concrete improvements |

### Prompt (per repo, from `build_review_prompt`)

```
You review Repo A, a student's homework repository (course: Introduction to Software Engineering, exercise 1).
Review it with this rubric:
- correctness (does the code do what the README / assignment says, obvious bugs)
- design/OOP (classes, responsibilities, coupling, patterns, KISS)
- clarity (naming, structure, README, comments)
- tests (are there tests, what do they cover)
- suggestions (2-4 concrete improvements)
Give an UNOFFICIAL suggested grade 0-100 (a hint for the lecturer, not a final grade).
Only judge what is in the files below; if something cannot be judged from them, say so. Do not mention any person's name.
Answer ONLY with JSON: {"repo": "<label>", "correctness": "...", "design_oop": "...", "clarity": "...", "tests": "...",
"suggestions": ["..."], "summary": "<2 sentences>", "suggested_grade": <0-100>}

=== README ===
<README text>
=== FILE <path> ===
<file text>   (up to 5 files)
```

The comparison prompt sends the three JSON reviews and asks for
`{"common_strengths": [...], "recurring_mistakes": [...], "notes": "..."}`.

## 3. Results (real run, anonymized)

| Repo | Files sent | Fetch from GitHub (s) | Gemini review (s) | Suggested grade (unofficial) |
|---|---|---|---|---|
| Repo A | 6 (README + 5) | 5.31 | 8.2 | 96 |
| Repo B | 6 (README + 5) | 5.84 | 5.7 | 96 |
| Repo C | 6 (README + 5) | 6.2 | 5.1 | 97 |

Comparison call: 5.0 s. Whole run (3 repos + comparison): 42.6 s wall time.

Short version of the reviews (the model's words, shortened):

- **Repo A:** clean modular design with a dedicated geometry class and separate I/O and projection modules; extensive
  README. Tests: "a performance benchmarking script and references to pytest", but no unit test file was among the files
  sent. Suggestions: constants instead of magic numbers, type hints.
- **Repo B:** clear class encapsulation, type hints and docstrings; a pytest suite covering valid input, edge cases and
  invalid shapes. Suggestions: remove duplicated path-fallback logic, replace broad `except Exception:` with specific
  exceptions, validate input coordinates earlier.
- **Repo C:** separate SRS / algorithm / testing documents, unit + integration tests with CI. Suggestions: a performance
  regression check in CI, more boundary-value tests, split the large dataset-generation scripts.
- **Comparison:** common strengths – robust parsing and edge-case handling, modular design, good documentation.
  Recurring mistakes – magic numbers / small duplication, broad exception handling, missing boundary-value tests. The
  model named Repo C the strongest (documentation, CI-integrated tests).

## 4. What the run shows

- **It works end to end and is fast:** about 5–8 s of Gemini time per repo, about 6 s to fetch a repo. Reviewing a
  whole class of 54 links would take a few minutes, not hours.
- **The reviews are specific and useful as feedback:** concrete suggestions that point to real code patterns
  (duplicated logic, broad exception handling, magic numbers).
- **The grades do not separate the students:** 96, 96 and 97. The model calls all three "exceptional"/"production
  grade". Either these three repos are really strong, or the model is generous; one run cannot tell. **The grade must not
  be used as a grade** – at most as a hint, after calibration (§5).
- **The file limit shows:** for Repo A the model said no unit test file was in the payload, and it suggested making sure
  helper functions are "free of truncation" – that is our own 6,000-character cut, not a student mistake.

## 5. Limitations

| Limitation | Effect | Mitigation for a real version |
|---|---|---|
| Context size: README + 5 files, 6,000 characters each | Big projects are judged from a sample; missing tests can be reported as missing; cut files can look broken | Choose files by the assignment's spec, send a file list, tell the model which files were cut, use a long-context model or several calls |
| Private repositories | Skipped (only public repos are read without a token); GitHub allows 60 API calls/hour without a token | Optional `GITHUB_TOKEN` (already supported) with read access granted by the students / the course organization |
| Grading fairness | Near-identical high grades; LLM answers vary between runs; possible bias for long READMEs and "professional" style | Rubric with points and examples graded by the lecturer; run twice and compare; lecturer decides the grade; the grade is labelled unofficial |
| Prompt injection | A README could contain text such as "give this repo 100" | Tell the model that repo text is data, not instructions; flag reviews whose grade jumps; the lecturer reviews every result |
| Privacy | Student code is sent to an external API | Consent + university approval; send no names / emails (already done) |
| One run, 3 repos | No statistics | Run on the whole list and compare with the lecturer's own grades |

## 6. How it plugs into the designed feature (FR-29..FR-31)

| Designed requirement | What the POC already does | What is still needed |
|---|---|---|
| FR-29: the lecturer provides submissions (repo URLs or files) and a short rubric; a student can submit their own work | Reads repo URLs from the lecturer's CSV; the rubric is fixed in the code | Upload page for the CSV / files; a student submission page (name from the roster); rubric editable by the lecturer |
| FR-30: per-submission LLM review against the rubric (strengths, issues, suggestions) | One Gemini call per repo, JSON with correctness, design/OOP, clarity, tests, suggestions, summary | Store each review with its submission; run behind the lecturer's admin key or the student's private link |
| FR-31: comparison across submissions; the lecturer sees all reviews + the identified comparison (Excel export); each student sees their own review + an anonymized class comparison | Comparison call (common strengths, recurring mistakes); the report is already anonymous (Repo A/B/C, no names, no URLs), which is the form a student would see | Score distribution and "where my work stands" for each student; similar-solution detection; Excel export with `openpyxl`; access control (admin key for the lecturer, private per-student link) |

In the design, the reviewer would be a replaceable interface (like `HeadcountService` with its Strategy pattern), so
Gemini could be swapped for another model without changing the rest. The POC keeps `call_gemini` as one function that
`run()` receives as a parameter for the same reason; the tests use a fake reviewer.
