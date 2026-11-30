# Design Diagrams - Smart Verifiable Attendance

These diagrams describe the attendance demo in `attendance/` as it is implemented
(Flask + SQLite, Python only). Class, method and route names are the real names from
`attendance/app.py` and `attendance/core/*.py`. In routes, `SID` is the session id.
Features 2-5 are designed only (see `docs/SRS.md`) and are not shown here.

All diagrams use [Mermaid](https://mermaid.js.org/); GitHub renders them directly.

---

## 1. Class diagrams

### 1a. Core classes and how the Flask app uses them

`app.py` is a thin HTTP layer: `create_app()` is the composition root that builds one
instance of each core class and shares it with all routes. `AttendanceRegistry` is the
only class that knows SQL; `TokenManager`, `Roster`, `TrustEvaluator` and
`ReportGenerator` have no database access. `FlaskApp` below stands for `create_app()`
in `app.py` (it is not a class in the code).

```mermaid
classDiagram
    direction LR

    class FlaskApp {
        <<composition root>>
        +registry AttendanceRegistry
        +roster Roster
        +tokens TokenManager
        +trust TrustEvaluator
        +reports ReportGenerator
        +sheets AttendanceSheet
        +get_counter() HeadcountService
        +admin_session(sid) AttendanceSession
    }

    class TokenManager {
        +period int
        -_secret bytes
        -_clock function
        +TokenManager(secret, period_seconds=10, clock)
        +current_token(session_id) str
        +seconds_left() float
        +qr_payload(session_id) str
        +is_valid(session_id, token) bool
        +parse_payload(payload)$ tuple
        -_window(offset) int
        -_token_for(session_id, window) str
    }

    class Roster {
        +names List~str~
        +Roster(names)
        +from_csv(path)$ Roster
        +is_empty() bool
        +contains(name) bool
    }

    class AttendanceRegistry {
        -_conn sqlite3.Connection
        -_lock threading.Lock
        +AttendanceRegistry(db_path)
        +create_session(course) AttendanceSession
        +get_session(sid) AttendanceSession
        +close_session(sid) None
        +set_headcount(sid, count, method) None
        +register(sid, student_name, device_id) Registration
        +registrations(sid) List~Registration~
        +count(sid) int
        +add_flag(sid, kind, detail) None
        +flags(sid) List~Flag~
        -_flag(sid, kind, detail)
    }

    class AttendanceSession {
        <<dataclass>>
        +id str
        +admin_key str
        +course str
        +created_at str
        +closed bool
        +headcount Optional~int~
        +headcount_method Optional~str~
    }

    class Registration {
        <<dataclass>>
        +student_name str
        +device_id str
        +created_at str
    }

    class Flag {
        <<dataclass>>
        +kind str
        +detail str
        +created_at str
    }

    class RegistrationError {
        <<exception>>
        +code str
        +message str
    }

    class TrustEvaluator {
        +min_tolerance int
        +tolerance_ratio float
        +TrustEvaluator(min_tolerance=2, tolerance_ratio=0.10)
        +tolerance_for(headcount) int
        +evaluate(scans, headcount) TrustResult
    }

    class TrustResult {
        <<dataclass>>
        +level str
        +score Optional~int~
        +scans int
        +headcount Optional~int~
        +tolerance int
        +message str
    }

    class ReportGenerator {
        +build(session, registrations, flags, roster, trust) bytes
        -_summary(ws, session, registrations, flags, roster, trust)
        -_attendance(ws, registrations, roster)
        -_flags(ws, flags)
    }

    class AttendanceSheet {
        +rows(roster, registrations) list~SheetRow~
        +summary(rows) dict
        +to_csv(rows) bytes
    }

    class SheetRow {
        +number int
        +name str
        +present bool
        +time str
        +note str
        +status str
    }

    Exception <|-- RegistrationError

    FlaskApp --> TokenManager : verify and create tokens
    FlaskApp --> Roster : name check and picker
    FlaskApp --> AttendanceRegistry : sessions, check-ins, flags
    FlaskApp --> TrustEvaluator : evaluate
    FlaskApp --> ReportGenerator : build xlsx
    FlaskApp --> AttendanceSheet : online sheet and CSV
    FlaskApp ..> HeadcountService : count photo
    FlaskApp ..> RegistrationError : catches

    AttendanceRegistry ..> AttendanceSession : creates
    AttendanceRegistry ..> Registration : creates
    AttendanceRegistry ..> Flag : creates
    AttendanceRegistry ..> RegistrationError : raises
    TrustEvaluator ..> TrustResult : creates
    ReportGenerator ..> AttendanceSession : reads
    ReportGenerator ..> Registration : reads
    ReportGenerator ..> Flag : reads
    ReportGenerator ..> Roster : reads
    ReportGenerator ..> TrustResult : reads
    ReportGenerator --> AttendanceSheet : attendance rows
    AttendanceSheet ..> SheetRow : creates
    AttendanceSheet ..> Roster : reads
    AttendanceSheet ..> Registration : reads
```

### 1b. Headcount - Strategy and Factory

`HeadcountService` is the Strategy interface: the app only calls `count(image_bytes)`
and reads `name`. `build_counter` is a **module-level factory function** (not a class;
shown with a `function` stereotype) that picks the concrete strategy from
`HEADCOUNT_PROVIDER`. `parse_count` and `_to_small_jpeg` are helper functions used by
`GeminiCounter`.

```mermaid
classDiagram
    direction TB

    class HeadcountService {
        <<abstract>>
        +name str = base
        +count(image_bytes) int*
    }

    class GeminiCounter {
        +name str = gemini
        +PROMPT str
        -_key str
        -_model str
        +GeminiCounter(api_key, model=gemini-3.5-flash-lite, thinking=high)
        +count(image_bytes) int
    }

    class YoloCounter {
        +name str = yolo
        -_model YOLO
        -_conf float
        +YoloCounter(weights=yolov8n.pt, confidence=0.25)
        +count(image_bytes) int
    }

    class OpenCVFaceCounter {
        +name str = opencv
        -_cv2 module
        -_clf CascadeClassifier
        +OpenCVFaceCounter()
        +count(image_bytes) int
    }

    class HeadcountError {
        <<exception>>
    }

    class build_counter {
        <<function>>
        +build_counter(provider=auto) HeadcountService
    }

    HeadcountService <|-- GeminiCounter
    HeadcountService <|-- YoloCounter
    HeadcountService <|-- OpenCVFaceCounter
    Exception <|-- HeadcountError

    build_counter ..> GeminiCounter : creates
    build_counter ..> YoloCounter : creates
    build_counter ..> OpenCVFaceCounter : creates
    GeminiCounter ..> HeadcountError : raises
    OpenCVFaceCounter ..> HeadcountError : raises

    note for build_counter "Factory function in core/headcount.py.\nauto = Gemini if GEMINI_API_KEY is set,\nelse YOLO if ultralytics is installed,\nelse OpenCV."
```

---

### 1c. Courses and feature modules

Every feature is a module `features/<name>.py` with `register(app, ctx)`: its own Flask Blueprint, its own SQLite
tables and optional extra Excel sheets (`ctx.report_sheets`). `create_app()` loads them all. Pages load
`static/plugins/<name>.<page>.js` through `static/plugins.js`.

```mermaid
classDiagram
    direction LR
    class Course {
        +id str
        +name str
        +key str
        +created_at str
    }
    class CourseRegistry {
        +create_course(name) Course
        +check_key(cid, key) Course
        +add_session(cid, sid)
        +session_ids(cid) list
        +course_of(sid) str
    }
    class CourseSummary {
        +headers(lecture_titles) list
        +rows(roster_names, lectures_present) list
        +workbook(headers, rows) bytes
    }
    class FeatureContext {
        <<ctx passed to features>>
        +registry AttendanceRegistry
        +roster Roster
        +db_path str
        +admin_session(sid)
        +is_checked_in(sid, name, device_id) bool
        +report_sheets list
    }
    class LLMError {
        <<core/llm.py Gemini helper error>>
    }
    CourseRegistry ..> Course : creates
    FeatureContext --> CourseRegistry : courses
    CourseSummary ..> Course : summary of
```

#### Comments (FR-20..FR-22)

Live comments (`attendance/core/comments.py`, HTTP in `features/comments.py`): only a
name+device checked in to the lecture may post; 1..300 chars; one message per device per 10 s.

```mermaid
classDiagram
    class CommentBoard {
        +clock
        +add(sid, name, device_id, text, anonymous) Comment
        +list(sid) List~Comment~
        +set_answered(sid, cid, answered) Comment
        +set_projector(sid, on)
        +projector_items(sid) list
        +report_rows(sid) list
        +signal_text(sid) str
    }
    class Comment {
        +id
        +name
        +text
        +anonymous
        +answered
        +public_name() str
    }
    class CommentError {
        +code
        +message
        +status
    }
    CommentBoard ..> Comment : creates
    CommentBoard ..> CommentError : raises
    FeatureContext --> CommentBoard : comments
```


#### Polls (FR-23..FR-25)

`features/polls.py` (Blueprint, `/api/polls/...`) is a thin HTTP layer over `PollRepository`
(own tables `polls_polls`, `polls_votes`; UNIQUE per device and per name + a lock).
It adds a "סקרים" sheet via `report_sheets` and a text block via `lecture_signals`.

```mermaid
classDiagram
    class PollRepository {
        +create(sid, question, options) Poll
        +close(sid, poll_id)
        +active(sid) Poll
        +vote(sid, poll_id, name, device_id, option)
        +results(sid) list
        +report_rows(sid) list
        +signal_text(sid) str
    }
    class Poll {
        +id: int
        +session_id: str
        +question: str
        +options: list
        +active: bool
    }
    class PollError {
        +code: str
        +message: str
    }
    PollRepository ..> Poll : creates
    PollRepository ..> PollError : raises
    FeatureContext --> PollRepository : polls
```


#### Lecture summary (FR-26..FR-28)

`features/summary.py` (Blueprint `/api/summary/<sid>`) uses the classes below. A recording is
uploaded to the Gemini Files API, summarized and **always deleted** (finally); a transcript is
sent as text. Only the summary JSON is stored (`summary_results`), never the media or transcript.

```mermaid
classDiagram
    class LectureSummarizer {
        +summarize_transcript(text, signals) dict
        +summarize_recording(data, mime, display_name, signals) dict
        -_upload(data, mime, display_name, key) dict
        -_wait_active(file, key) dict
        -_delete(name, key)
    }
    class SummaryStore {
        +save(sid, source_type, summary, duration) str
        +latest(sid) dict
    }
    class InputError {
        <<exception>>
        +code str
        +status int
    }
    LectureSummarizer ..> LLMError : raises
    LectureSummarizer ..> InputError : classify_upload / decode_transcript
    FeatureContext --> LectureSummarizer : summarizer
    FeatureContext --> SummaryStore : report sheet
```


#### Homework review (FR-29..FR-31)

The lecturer creates an assignment in a course; students submit a public GitHub repo on
`/homework/<aid>`. `HomeworkReviewer` makes one Gemini review per submission and ONE listwise
ranking call over anonymized labels S1..Sn (no names, URLs or GitHub owners in any prompt).

```mermaid
classDiagram
    class HomeworkRepository {
      +create_assignment(course_id, title, criteria, deadline) Assignment
      +assignments(course_id) list
      +submit(aid, name, device_id, repo_url, text) Submission
      +submissions(aid) list
      +save_review(submission)
      +student_view(assignment, mine, all) dict
    }
    class HomeworkReviewer {
      +review(repo, assignment) list
      -_rank(...)
    }
    class Assignment {
      +id
      +course_id
      +title
      +criteria
      +deadline
      +comparison
    }
    class Submission {
      +name
      +device_id
      +repo_url
      +status
      +review
      +rank
      +reason
    }
    class HomeworkError {
      +code
      +status
    }
    HomeworkRepository ..> Assignment : stores
    HomeworkRepository ..> Submission : stores
    HomeworkRepository ..> HomeworkError : raises
    HomeworkReviewer ..> HomeworkRepository : reads / saves
    HomeworkReviewer ..> LLM : generate_json (core/llm.py)
    HomeworkReviewer ..> GitHub : fetch_repo (POC)
    FeatureContext --> HomeworkRepository : homework.repo
```


## 2. Sequence diagram - student check-in

The student picks a name on `scan.html` and scans the projector QR with html5-qrcode.
The page sends `{qr, student_name, device_id}` to `POST /api/attend`. The server checks,
in this exact order: QR format, required fields, session exists, session open, token
fresh, name in roster, then the duplicate rules inside `AttendanceRegistry.register`.
Each rejection returns `{ok: false, code, error}`; the `code` values below are the real ones.

```mermaid
sequenceDiagram
    autonumber
    actor Student
    participant Scan as scan.html on phone
    participant App as Flask app.py
    participant TM as TokenManager
    participant Reg as AttendanceRegistry
    participant Ros as Roster
    participant DB as SQLite attendance.db

    Student->>Scan: pick name, tap Scan, point camera at projector QR
    Scan->>Scan: html5-qrcode decodes text ATT SID TOKEN
    Scan->>App: POST /api/attend with qr, student_name, device_id
    App->>TM: parse_payload(qr)
    TM-->>App: (sid, token) or None
    alt payload malformed
        App-->>Scan: 400 code bad_qr
    else name or device_id missing
        App-->>Scan: 400 code missing_fields
    else payload ok
        App->>Reg: get_session(sid)
        Reg->>DB: SELECT session
        Reg-->>App: AttendanceSession or None
        alt session not found
            App-->>Scan: 404 code no_session
        else session.closed is true
            App-->>Scan: 400 code closed
        else session open
            App->>TM: is_valid(sid, token)
            Note over TM: HMAC of current window or previous window, compare_digest
            TM-->>App: True or False
            alt token not current or previous window
                App-->>Scan: 400 code expired
            else token valid
                App->>Ros: contains(name)
                Ros-->>App: True or False
                alt name not in roster and roster not empty
                    App-->>Scan: 400 code unknown_student
                else name accepted
                    App->>Reg: register(sid, name, device_id)
                    Note over Reg: one transaction under the lock
                    Reg->>DB: SELECT by name, SELECT by device
                    alt same name already registered from same device
                        Reg-->>App: raise RegistrationError already_registered
                        App-->>Scan: 200 ok true, code already_registered, no flag
                    else same name already registered from another device
                        Reg->>DB: INSERT flag name_from_other_device
                        Reg-->>App: raise RegistrationError name_taken
                        App-->>Scan: 409 code name_taken
                    else this device already registered another student
                        Reg->>DB: INSERT flag device_reuse
                        Reg-->>App: raise RegistrationError device_used
                        App-->>Scan: 409 code device_used
                    else new student and new device
                        Reg->>DB: INSERT registration
                        Reg-->>App: Registration
                        App-->>Scan: 200 ok true, success message and course
                    end
                end
            end
        end
    end
    Scan-->>Student: show message, green if ok else red
```

---

## 3. Sequence diagram - photo headcount, trust check and Excel report

The lecturer uploads a class photo from `lecturer.html`. The counter is created lazily
on the first photo by `build_counter`; the photo is read into memory, counted and
dropped (only the number is saved). If counting fails, the server returns
`502 headcount_failed` and the lecturer types the number (method `manual`). The trust
verdict is computed on every status poll and again for the report:
tolerance = max(2, ceil(10% of headcount)).

```mermaid
sequenceDiagram
    autonumber
    actor Lecturer
    participant Page as lecturer.html
    participant App as Flask app.py
    participant Reg as AttendanceRegistry
    participant BC as build_counter
    participant HC as HeadcountService
    participant Gem as Gemini API
    participant TE as TrustEvaluator
    participant RG as ReportGenerator

    Lecturer->>Page: choose class photo, tap count
    Page->>App: POST /api/sessions/SID/headcount, form field photo, header X-Admin-Key
    App->>Reg: get_session(sid) and compare admin_key
    alt admin key wrong or session missing
        App-->>Page: 403 code forbidden
    else authorized
        opt first photo since server start
            App->>BC: build_counter(HEADCOUNT_PROVIDER)
            BC-->>App: GeminiCounter or YoloCounter or OpenCVFaceCounter
        end
        App->>HC: count(photo bytes in memory)
        opt strategy is GeminiCounter
            HC->>Gem: POST generateContent with downsized JPEG, thinking level, timeout 90 s
            Gem-->>HC: text answer
            HC->>HC: parse_count(text)
        end
        alt counting failed, any exception
            HC-->>App: exception, for example HeadcountError
            App-->>Page: 502 code headcount_failed, suggests manual entry
            Lecturer->>Page: type number, tap save
            Page->>App: POST /api/sessions/SID/headcount, form field count
            alt count is not a non-negative integer
                App-->>Page: 400 error
            else valid number
                App->>Reg: set_headcount(sid, n, manual)
                App-->>Page: 200 ok, method manual
            end
        else counting succeeded
            HC-->>App: n
            App->>Reg: set_headcount(sid, n, counter.name)
            App-->>Page: 200 ok, headcount n, method gemini or yolo or opencv
        end
    end

    loop every 2 s
        Page->>App: GET /api/sessions/SID/status
        App->>Reg: registrations(sid)
        App->>TE: evaluate(scans, headcount)
        Note over TE: tol = max 2 or ceil 10 percent of headcount. scans greater than heads plus tol is RED. heads greater than scans plus tol is YELLOW. else GREEN. no headcount is UNKNOWN
        TE-->>App: TrustResult level, score, tolerance, message
        App-->>Page: JSON counts, trust, flags, recent names
    end

    Lecturer->>Page: click download report link
    Page->>App: GET /api/sessions/SID/report.xlsx with key in query
    App->>Reg: registrations(sid) and flags(sid)
    App->>TE: evaluate(scans, headcount)
    TE-->>App: TrustResult
    App->>RG: build(session, registrations, flags, roster, trust)
    RG-->>App: xlsx bytes with sheets Summary, Attendance, Flags
    App-->>Page: file attendance_SID.xlsx, built in memory
    Page-->>Lecturer: Excel opens, Hebrew right to left
```

---

## 3b. Sequence diagram - online spreadsheet (FR-15)

The lecturer opens the online sheet from the lecturer page. The page polls every 3 s; the server builds the table
with `AttendanceSheet` (the same rows as the Excel Attendance sheet) and the verdict with `TrustEvaluator`.

```mermaid
sequenceDiagram
    autonumber
    actor Lecturer
    participant Sheet as sheet.html
    participant App as Flask app.py
    participant Reg as AttendanceRegistry
    participant AS as AttendanceSheet
    participant TE as TrustEvaluator

    Lecturer->>Sheet: tap online spreadsheet, opens sheet with sid and key in hash
    loop every 3 s, and when the tab becomes visible
        Sheet->>App: GET /api/sessions/SID/sheet, header X-Admin-Key
        alt admin key wrong or session missing
            App-->>Sheet: 403 code forbidden
        else authorized
            App->>Reg: registrations(sid)
            App->>AS: rows(roster, registrations)
            AS-->>App: SheetRow list, whole roster present or absent
            App->>TE: evaluate(scans, headcount)
            TE-->>App: TrustResult
            App-->>Sheet: JSON summary, trust, rows
            Sheet-->>Lecturer: table, counts, trust status
        end
    end
    Lecturer->>Sheet: tap download CSV
    Sheet->>App: GET /api/sessions/SID/sheet.csv with key in query
    App->>AS: to_csv(rows)
    AS-->>App: CSV bytes with BOM
    App-->>Lecturer: file attendance_SID.csv for Google Sheets or Excel
```

---

## 4. Deployment diagram - lecture-hall setup

Everything runs on the lecturer's laptop: one Python process (Flask) and one SQLite
file, no Docker and no database server. `cloudflared` gives the laptop a public HTTPS
address, because phone browsers allow the camera only over HTTPS. The Gemini API is
optional and is the only external service; the photo is sent from memory and never stored.

```mermaid
flowchart LR
    subgraph Laptop["Lecturer laptop"]
        Flask["Flask app.py on port 5000"]
        Core["core classes: TokenManager, Roster, AttendanceRegistry, HeadcountService, TrustEvaluator, AttendanceSheet, ReportGenerator"]
        DB[("SQLite attendance.db")]
        CSV[/"roster/students.csv, git-ignored"/]
        Env[/".env with SECRET_KEY and GEMINI_API_KEY, git-ignored"/]
        Browser["Lecturer browser: /lecturer page"]
        Proj["Projector screen: /projector page, rotating QR every 10 s"]
        Tunnel["cloudflared tunnel process"]
        Flask --> Core
        Core --> DB
        Core --> CSV
        Flask --> Env
        Browser -- "HTTP localhost" --> Flask
        Proj -- "HTTP localhost, polls qr every 1 s" --> Flask
        Tunnel -- "forwards to localhost:5000" --> Flask
    end

    Cloud["Cloudflare edge: public HTTPS URL trycloudflare.com"]
    Phones["Student phones: /scan page, html5-qrcode camera"]
    Gemini["Google Gemini API, optional"]

    Phones -- "HTTPS GET /scan, GET /api/roster, POST /api/attend" --> Cloud
    Cloud -- "outbound tunnel" --> Tunnel
    Phones -. "camera reads QR from projector" .-> Proj
    Core -. "HTTPS photo bytes in memory, only a number comes back" .-> Gemini
```

Notes:
- The lecturer page and the projector can also be opened through the tunnel URL; the
  projector's "join" QR shows `location.origin + "/scan"`, so it should be opened from
  the public HTTPS URL for students to get a working link.
- Without internet or a Gemini key, `build_counter` falls back to YOLO or OpenCV, and
  the lecturer can always type the headcount manually.
