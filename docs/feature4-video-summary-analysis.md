# Feature 4 – Video summary: analysis and LLM proof of concept

> **Now implemented** – see [SRS](SRS.md) FR-26..FR-28 (`attendance/features/summary.py`, `attendance/core/lecture_summary.py`) and the real results in [tools-report.md](tools-report.md) §15. This document keeps the earlier analysis/POC.

**Purpose:** feature 4 of the assignment is an "ML summary of a recorded class video". In our design it is **designed only** (SRS FR-26..FR-28, use case UC-10, component `TranscriptSummarizer` in [components.md](components.md)). This document checks the design against one real example and runs one small, real LLM call.

**Honest scope:**
- We have **no recording and no transcript** of any class. Nothing below is based on one, and none was invented.
- The only real input is the automatic **Zoom AI meeting summary** of one course session (Hebrew, ~7.7 KB, duration 01:33:52) that the lecturer shared in the course Q&A, saying it is "nothing to write home about".
- So this is (1) an evaluation of that summary against what a lecturer needs, and (2) a proof of concept (POC): can an LLM **restructure** such a summary into our designed output format?

**Privacy:** the summary file stays in `attendance/sample_video/` (git-ignored) and is **not** in the repository. No person names appear here: the lecturer is "the lecturer"; the summary names no students. The recording share link was removed before sending the text to Gemini.

## 1. Evaluation: Zoom summary vs. lecturer needs

| Lecturer need | Present in the Zoom summary? | Evidence (paraphrase / short quote) |
|---|---|---|
| Topics covered | **Yes** | Sections on attendance design (course Task 2), feedback features (comments, polls), a teaching-analysis tool, and the autonomous-car project (course Task 4). |
| Questions students asked | **No** | No question is recorded. Only general wording such as "the discussion focused on…". |
| Unclear points / where students struggled | **No** | Nothing about confusion, repeated explanations or difficult parts. |
| Pacing / time per topic | **Partly** | Only total duration (01:33:52) and "spent much time on Task 2". No time per topic. It even contradicts itself: one section says the whole class was on Task 2, another describes Task 4 in detail. |
| Action items / homework | **Yes** | A clear "Next steps" list: lecturer (upload Task 4 materials, remove the ID column from Task 2 materials, publish the Task 2 deadline, schedule a Task 4 demo) and students (Task 2 scope with happy/edge cases; Task 4 simulator, control loop, overlay video, CSV, report). |
| Teaching feedback for the lecturer | **No** | It describes *what* was said, not *how* it was taught (pace, clarity, engagement, interaction). |

**Quality problems of the automatic Zoom summary (errors of the AI summarizer, not of the class):**
- **Inconsistent numbering:** one section lists five tasks with different numbers (e.g. "Task 4" = reviewing student submissions, "Task 5" = autonomous car), while the rest calls the car project Task 4.
- **Some inaccuracies:** like any automatic summary, it contains some inaccuracies, so it cannot be used without checking.
- **Machine-translation artefacts**, e.g. "פתרון פשוט וקושי" ("a simple and hard solution") where "simple" was clearly meant.
- Generic phrases repeat in almost every section (the lecturer "emphasized the importance of simplicity").

**Verdict:** the Zoom summary is useful as a **topic list and a to-do list** (2 of 6 needs fully met). It gives the lecturer **no feedback on the teaching itself**: no student questions, no difficult points, no time per topic. This matches the lecturer's own opinion. It also confirms the design choice in FR-26: the input of our feature should be the **transcript**, not Zoom's summary.

## 2. Gemini restructuring POC (run once, for real)

**Setup:** a small one-off script (outside the repository) sent the summary text to the Gemini REST API (`generateContent`), with the API key from `attendance/.env` (never printed). No code was added to the app.

| Item | Value |
|---|---|
| Date | 2026-11-30 |
| Model | `gemini-3.5-flash-lite` |
| Thinking level | `high` |
| Result | HTTP 200, success |
| Time | 8.2 s (one call, measured around the HTTP request) |
| Output size | 1,951 characters |

**Prompt (exact text; the summary was appended after it):**

```text
You are helping a university lecturer review a recorded class. Below is an automatic meeting summary (not a transcript) of one class session. Restructure it, in English, into exactly these Markdown headings:

## Main topics
## Key points per topic
## Questions students asked
## Unclear points / where students struggled
## Action items (lecturer / students)
## Teaching feedback (pacing, engagement, suggestions)
## Missing information

Rules:
- Use only information that is in the source. If a heading has no support in the source, write "not in the source". Do not guess or invent.
- Replace every person name with "the lecturer" (for the teacher) or "Student 1", "Student 2", ... (for students). Do not output any names, emails or links.
- Under "Missing information", list what cannot be known from this summary (for example: exact questions, time per topic, student reactions).
- Keep it short: bullet points, at most about 300 words in total.

Source summary:
```

**Output (verbatim; checked for names – none slipped through, nothing redacted; headings demoted one level to fit this page):**

> #### Main topics
> - Explanation of Task 2 (student attendance systems and educational platform feedback features).
> - Explanation of Task 4 (autonomous vehicle control systems).
> - Overview of educational technology and teaching analysis tools.
>
> #### Key points per topic
> - **Task 2 (Attendance & Feedback):** Emphasized simplicity and practical implementation (using a Dropbox analogy) over complex technologies like facial recognition. Covered basic image-based registration, manual professor checks, handling "Happy Cases" and "Edge Cases," simple student notes, and online polls.
> - **Task 4 (Autonomous Vehicles):** Required building a system using video input to follow a marked track. Projects must involve finding a realistic simulator, developing control algorithms, outputting steering/speed values, and remaining simple enough for high school students to implement.
> - **Teaching Analysis Tools:** Discussed simple tools for lecturers to analyze video and transcripts for speech errors, stutter, and audio quality to generate concise reports.
>
> #### Questions students asked
> - not in the source
>
> #### Unclear points / where students struggled
> - not in the source
>
> #### Action items (lecturer / students)
> - **The lecturer:** Upload Task 4 materials immediately after class; remove the ID column from Task 2 materials; publish the Task 2 deadline in Q&A; schedule a Task 4 demo meeting for the end of Sunday's class.
> - **Students:** Complete Task 2 planning and scoping (including "Happy Case" and "Edge Cases"). For Task 4: find or create a realistic simulator, develop a control loop, produce an overlay video (showing the yellow line, steering, and speed), create a CSV file with frame/steering/speed values, and write a project report.
>
> #### Teaching feedback (pacing, engagement, suggestions)
> - not in the source
>
> #### Missing information
> - Exact questions asked by students, time spent per topic, student reactions, classroom pacing, and engagement levels.

**Observations:**
- All 7 headings were produced; the output is in clean English from a Hebrew source.
- **No hallucination seen:** the 3 headings without support say "not in the source", as instructed. Every bullet can be traced back to the source.
- It **silently resolved** the source's numbering conflict (it kept Task 2 / Task 4 and dropped the five-task list) – useful, but the lecturer is not told about the conflict.
- It added no lecturer name, link or email.

## 3. Designed pipeline (FR-26..FR-28)

```mermaid
flowchart LR
    A["Zoom / Meet recording<br/>(lecturer exports transcript<br/>.vtt / .txt manually)"] --> B["Upload page<br/>(lecturer only)"]
    B --> C["Pre-process<br/>strip timestamps,<br/>names → Student N,<br/>split into chunks"]
    C --> D{{"TranscriptSummarizer<br/>(Strategy interface)"}}
    D --> E["GeminiSummarizer"]
    D --> F["Other LLM / local model"]
    E --> G["Structured summary<br/>+ teaching feedback<br/>(headings of section 2)"]
    F --> G
    G --> H["Download .md / .txt<br/>transcript deleted"]
```

- **Input:** a transcript exported by hand from Zoom/Meet (FR-26). No API integration with these platforms.
- **Summarizer:** a replaceable interface `TranscriptSummarizer.summarize(text) -> str`, chosen by a factory, exactly like `HeadcountService` + `build_counter` for headcount (FR-27).
- **Output:** the 7 headings used in section 2, downloaded as Markdown/text; the transcript is not stored (FR-28).

**What is needed to run it for real:**
1. **A real transcript export** (`.vtt` with timestamps). Only then can the "questions", "struggled" and "time per topic" headings be filled – timestamps give time per topic, speaker turns give student questions.
2. **Consent and privacy:** the lecturer and students must agree to recording; student names in the transcript are replaced by "Student N" before sending to the LLM; the transcript is deleted after the summary.
3. **Long-context handling:** a 90-minute class is roughly 12–15 thousand words (estimate). Either a long-context model in one call, or split into chunks (e.g. 10–15 minutes each), summarize each, then merge.
4. **Cost and time:** measure on a real transcript (here a 7.7 KB input took 8.2 s); a full transcript is likely about 10× larger (estimate, not measured).
5. **Evaluation:** compare the generated summary with the lecturer's own notes for the same class (topics found / missed, wrong facts), on a few classes, before trusting it.

## 4. Conclusion

- **What the POC shows:** an LLM with a strict prompt can turn a messy, partly mistranslated Hebrew summary into our designed structure in about 8 seconds, keep the action items, avoid names, and honestly mark what is missing instead of guessing.
- **Limits:** the input is **already a summary**, so the details were lost before the LLM saw them. The LLM can only **restructure, not recover**: 3 of 7 headings (student questions, unclear points, teaching feedback) stay empty. One run on one input is a demonstration, not an evaluation.
- **Design consequence:** feature 4 stays as designed – input must be the full transcript, the summarizer stays behind a replaceable interface, and real use needs consent, chunking and evaluation against the lecturer's notes.
