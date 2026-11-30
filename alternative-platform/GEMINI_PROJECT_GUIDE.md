# GEMINI_PROJECT_GUIDE.md — Complete Architecture & Technical Guide

> **Project Name:** Ariel University Web-Based Teaching Platform (Introduction to Software Engineering 2 / OOP Project 2)  
> **Workspace Root:** `c:\Users\azuzs\OneDrive\Desktop\Ariel University\שנה ב\תכנות מונחה עצמים\פרוייקט 2`  
> **Primary Audience:** Google Gemini (Incoming Autonomous Lead AI Coding Agent)  
> **Authoritative Specification:** `master_prompt.txt` (Master Requirements Document)  
> **Date:** November 2026  

---

## 1. Executive Summary & Purpose

The **Ariel University Web-Based Teaching Platform** is a production-grade, highly secure, full-stack educational and classroom management system tailored for higher education. It delivers:

1. **Role-Based Academic Administration:** Deep support for Courses, Lectures, and Tutorial Groups with strict hierarchical scoping for Project Owners, Administrators, Lecturers, Teaching Assistants (TAs), and Students.
2. **Multi-Modal Attendance Verification:** An attendance engine supporting GPS geofencing with lecturer-anchored coordinates, high-frequency rotating Shared QR codes (500ms ISO/IEC 18004 tokens), personal QR check-ins, automated randomized background presence checks, and audited manual exception workflows.
3. **Interactive In-Class Engagement:** Real-time polls (with attendance-based student snapshots and auto-closure), structured question/comment feeds with public/private replies, and WebSocket-driven live synchronization.
4. **Pedagogical AI Integration:** Automated lesson summarization and AI-assisted homework grading pipelines (designed for Stage 4–5 expansion).
5. **Native Hebrew RTL Localization:** A modern Hebrew-first user interface (RTL direction, `he-IL` locale) designed for seamless bidirectional text rendering (Hebrew prose with embedded English code/terms).
6. **Isolated Synthetic Demo Sandbox:** A self-contained, pre-seeded demonstration environment populated with realistic synthetic academic data, allowing immediate end-to-end evaluation without exposing or relying on real student records.

---

## 2. Technology Stack & Architectural Rationale

| Layer | Technology | Version | Rationale & Purpose |
|---|---|---|---|
| **Backend API** | FastAPI | 0.111.0 | Asynchronous ASGI framework providing native async route handling, high throughput, dependency injection (`Depends`), and automatic OpenAPI documentation (`/docs`). |
| **Language** | Python | 3.11.18 | Modern typing features, performance gains, native async runtime. |
| **Data Validation** | Pydantic v2 | 2.7.1 / `pydantic-settings` 2.2.1 | Strict schema parsing, type coercion, environment configuration management. |
| **ORM / Query Engine** | SQLAlchemy (Async) | 2.0.30 | Async 2.0-style statements (`select`, `insert`, `update`), transactional integrity, composite unique constraints, partial PostgreSQL indices. |
| **Schema Migrations** | Alembic | 1.13.1 | Deterministic database migrations tracking incremental DDL changes across releases. |
| **Relational Database** | PostgreSQL | 16-alpine | ACID-compliant storage, native UUID primary keys, JSONB for immutable audit logs, partial indices (`postgresql_where`), and row-level concurrency locking. |
| **Driver** | `asyncpg` / `psycopg2-binary` | 0.29.0 / 2.9.9 | High-speed async communication for FastAPI; sync driver for Alembic migrations and database seeding. |
| **In-Memory Cache & Broker** | Redis | 7-alpine | Ephemeral storage for fast-rotating QR tokens (500ms invalidation), WebSocket pub/sub message broadcasting, and rate-limiting. |
| **Object Storage** | MinIO (S3-Compatible) | Latest (`pgsty/minio`) | Local object storage for assignment attachments, slide decks, and generated exports. |
| **Real-Time Layer** | WebSockets (FastAPI native) | ASGI | Bi-directional streaming for live classroom polls, comments, and attendance heartbeats. |
| **Frontend Framework** | React | 18.3.1 | Component-driven declarative UI. |
| **Language & Typings** | TypeScript | 5.5.3 | Strict compile-time safety across all domain models, API contracts, and navigation states. |
| **Build & Dev Server** | Vite | 5.4.21 | Instant Hot Module Replacement (HMR) and optimized Rollup production builds. |
| **Styling & Design System** | Tailwind CSS | 3.4.1 | Utility-first styling with comprehensive RTL flex/grid direction, custom color palettes, and responsive mobile-first layouts. |
| **Icons** | Lucide React | 0.344.0 | Crisp, accessible iconography across all navigation tabs and alert cards. |
| **Containerization** | Docker Compose | Compose v2 | Isolated multi-container environment running 6 interconnected services. |

---

## 3. Directory & File Structure

```
.
├── .dockerignore
├── .env                              # Active environment file (LOCAL ONLY - NEVER COMMIT/TRANSFER)
├── .env.example                      # Sanitized environment template with placeholders
├── docker-compose.yml                # Multi-service container orchestration definition
├── master_prompt.txt                 # AUTHORITATIVE MASTER SPECIFICATION (Must never be violated)
├── IMPLEMENTATION_STATUS.md          # Implementation progress and traceability matrix
├── GEMINI_PROJECT_GUIDE.md           # [This Document] Full architecture and technical guide
├── GEMINI_DOCKER_AND_DEVELOPMENT_GUIDE.md # Container operations and developer commands
├── GEMINI_IMPLEMENTATION_HANDOFF.md  # Detailed verification status and remaining roadmap
├── GEMINI_MASTER_HANDOFF_PROMPT.md   # Immediate execution prompt for incoming Gemini agent
├── GEMINI_TRANSFER_CHECKLIST.md      # File transfer manifest and exclusion rules
│
├── backups/                          # Binary database dumps and source checkpoints
│   ├── pre_005_20261127_1805.dump    # Pre-Group 1 snapshot
│   ├── group1_source_checkpoint_20261128.zip
│   ├── pre_006_20261129.dump         # Pre-Group 2 snapshot (Verified TOC 272 entries)
│   └── group2_source_checkpoint_20261129.zip
│
├── backend/
│   ├── Dockerfile                    # Python 3.11-slim container definition
│   ├── requirements.txt              # Pinned Python package dependencies
│   ├── alembic.ini                   # Alembic migration configuration
│   ├── alembic/
│   │   ├── env.py                    # Migration runtime environment (sync DB engine)
│   │   ├── script.py.mako            # Migration template
│   │   └── versions/                 # 6 Sequential Migration Scripts
│   │       ├── 001_initial_core_schema.py
│   │       ├── 002_attendance_schema.py
│   │       ├── 003_polls_comments_notifications.py
│   │       ├── 004_qr_only_verification_mode.py
│   │       ├── 005_multi_session_and_demo_flag.py
│   │       └── 006_group2_notifications_and_presence.py (Rev ID: 006_group2_notif_presence)
│   │
│   ├── app/
│   │   ├── main.py                   # FastAPI initialization, CORS, router mounting
│   │   ├── worker.py                 # Background worker daemon entrypoint
│   │   ├── api/
│   │   │   ├── deps.py               # Authentication & RBAC FastAPI dependencies
│   │   │   └── v1/                   # REST & WebSocket Endpoints
│   │   │       ├── health.py         # Container healthcheck route (/api/v1/health)
│   │   │       ├── auth.py           # Login, token refresh, role simulation, synthetic reset
│   │   │       ├── academic.py       # Courses, tutorial groups, lessons, rosters, transfers
│   │   │       ├── attendance.py     # Attendance lifecycle, rounds, QR validation, presence
│   │   │       ├── polls.py          # Poll creation, snapshot generation, voting, aggregation
│   │   │       ├── comments.py       # Discussion feed, threaded replies, visibility checks
│   │   │       ├── notifications.py  # In-app notification listing, unread counts, mark-read
│   │   │       └── ws.py             # WebSocket connection manager for live lesson feeds
│   │   │
│   │   ├── core/
│   │   │   ├── config.py             # Pydantic BaseSettings, server PO allowlist logic
│   │   │   └── security.py           # Bcrypt hashing, JWT creation & decoding
│   │   │
│   │   ├── db/
│   │   │   ├── base.py               # DeclarativeBase, UUIDPrimaryKeyMixin, TimestampMixin
│   │   │   └── session.py            # Async engine, AsyncSessionLocal, SyncSessionLocal
│   │   │
│   │   ├── models/                   # SQLAlchemy Declarative Models
│   │   │   ├── auth.py               # User, Role, Permission, UserRole, RolePermission
│   │   │   ├── academic.py           # Course, TutorialGroup, Lesson, CourseStaff, History
│   │   │   ├── attendance.py         # AttendanceSession, Round, Record, Result, QR, Presence
│   │   │   └── polls_comments.py     # Poll, Option, Participant, Response, Comment, Notification
│   │   │
│   │   ├── schemas/                  # Pydantic Validation & Serialization Schemas
│   │   │   ├── auth.py
│   │   │   ├── academic.py
│   │   │   ├── attendance.py
│   │   │   └── polls_comments.py
│   │   │
│   │   ├── seeds/
│   │   │   └── seed.py               # Synthetic academic data seeder (14 users, 1 course, etc.)
│   │   │
│   │   └── services/                 # Domain Business Logic
│   │       ├── attendance_service.py # Haversine distance, location threshold, presence intervals
│   │       └── polls_comments_service.py # Access verification, participant snapshots
│   │
│   └── tests/                        # Pytest Automated Test Suite (50 Tests)
│       ├── conftest.py               # Fixtures, test client, isolated test database session
│       ├── test_academic.py          # Tutorial intervals, feature flags
│       ├── test_api_live.py          # Health and live login workflows
│       ├── test_attendance.py        # 12 Extensive Attendance security & workflow tests
│       ├── test_auth.py              # Bcrypt, JWT, PO server allowlist, synthetic reset
│       ├── test_course_workspace.py  # RBAC scoping, TA boundary, roster access, transfer
│       └── test_polls_comments.py    # Poll snapshots, comments visibility, duplicate block
│
└── frontend/
    ├── Dockerfile                    # Node 20-alpine container with Vite dev server
    ├── package.json                  # Pinned frontend dependencies and scripts
    ├── tsconfig.json                 # TypeScript strict compiler options
    ├── vite.config.ts                # Vite config (proxying `/api` -> `http://backend:8000`)
    ├── tailwind.config.js            # Tailwind theme, RTL font family, custom color tokens
    ├── index.html                    # HTML entry with `dir="rtl"` and `lang="he"`
    │
    ├── src/
    │   ├── main.tsx                  # React DOM root render
    │   ├── App.tsx                   # Top-level state, active view routing, role switching
    │   ├── index.css                 # Global styles, RTL font faces, Tailwind directives
    │   ├── types/
    │   │   └── index.ts              # Unified TypeScript domain definitions (100% synced with schemas)
    │   ├── services/
    │   │   └── api.ts                # Axios-like typed fetch client for all backend endpoints
    │   ├── components/               # Modular UI Components
    │   │   ├── AppHeader.tsx         # User profile, role badge, notification bell, simulation bar
    │   │   ├── Sidebar.tsx           # RTL navigation menu filtered by user role
    │   │   ├── Breadcrumbs.tsx       # Hierarchical navigation breadcrumb trail
    │   │   ├── LoginPage.tsx         # Interactive login and 1-click Demo quick-login buttons
    │   │   ├── RoleSwitcherModal.tsx # Project Owner modal to simulate any university role
    │   │   ├── QrMatrixDisplay.tsx   # Canvas-rendered high-density rotating QR display
    │   │   ├── StatCard.tsx          # Analytical metric display card
    │   │   ├── CourseCard.tsx        # Card display for academic courses
    │   │   └── LessonCard.tsx        # Lesson status, time, and quick action cards
    │   │
    │   └── views/                    # Full Page Views
    │       ├── DashboardView.tsx     # Personalized role-based overview dashboard
    │       ├── CoursesView.tsx       # Course catalog, enrollment list, tutorial group transfers
    │       ├── CourseWorkspaceView.tsx # Multi-tab workspace for a course (Lessons, Roster, etc.)
    │       ├── LessonWorkspaceView.tsx # Single lesson command center (Attendance, Polls, Q&A)
    │       ├── AttendanceView.tsx    # Complete attendance manager (Rounds, QR, Presence panel)
    │       ├── PollsView.tsx         # Active and historical live polls
    │       ├── QuestionsView.tsx     # Threaded Q&A / comment board with private TA replies
    │       ├── NotificationsView.tsx # In-app notification center with click-to-navigate
    │       ├── AiInsightsView.tsx    # Stage 4 placeholder for AI summaries & transcripts
    │       ├── HomeworkView.tsx      # Stage 5 placeholder for assignment submissions
    │       ├── SettingsView.tsx      # User profile, language, notification preferences
    │       └── ProjectOwnerView.tsx  # Superuser tools (synthetic reset, system diagnostics)
    │
    └── tests/
        └── qr-scannability.mjs       # Headless QR matrix ISO/IEC 18004 validation script
```

---

## 4. Complete Application Architecture & Relationships

```
                                      +------------------------------------+
                                      |            Web Browser             |
                                      |  (React 18 + Vite + Tailwind RTL)  |
                                      |   http://localhost:3000 (dir=rtl)  |
                                      +-----------------+------------------+
                                                        |
                                          HTTP REST /   |  WebSocket
                                          JSON APIs     |  Connection
                                                        v
                                      +-----------------+------------------+
                                      |          FastAPI Backend           |
                                      |       http://backend:8000          |
                                      +----+------------+------------+----+
                                           |            |            |
                     Async SQLAlchemy 2.0  |            | Async      | S3 API
                     (asyncpg)             |            | (redis-py) | (minio-py)
                                           v            v            v
+--------------------+        +------------+----+  +----+------+  +--+-------+
| Background Worker  |        | PostgreSQL 16   |  | Redis 7   |  | MinIO    |
| (python -m worker) |<-------| Relational DB   |  | In-Memory |  | Object   |
+--------------------+        | Port: 5432      |  | Cache/Pub |  | Storage  |
                              +-----------------+  +-----------+  +----------+
```

### Communication Flow
1. **Frontend to Backend:** The frontend communicates with the backend via `/api/v1` (proxied by Vite during development to `http://backend:8000`). All authenticated requests include `Authorization: Bearer <JWT_TOKEN>`.
2. **Real-Time WebSockets:** The frontend connects to `ws://localhost:8000/api/v1/ws/lessons/{lesson_id}?token={JWT}`. The connection manager (`ws.py`) authenticates the token, validates lesson access, and registers the client for targeted broadcasts (poll updates, comments).
3. **Database Layer:** Backend routes interact with PostgreSQL asynchronously through `AsyncSessionLocal` (`asyncpg`). Background seeding and Alembic use synchronous SQLAlchemy (`psycopg2`).
4. **Cache & Tokens:** High-frequency Shared QR codes and challenge tokens leverage Redis for sub-second retrieval and TTL-based expiration.

---

## 5. Main Data Models & Entity Relationships

### Academic & Organizational Hierarchy
- **Course:** Represents an academic course (`code`, `name`, `academic_year`, `is_active`).
- **TutorialGroup:** Sub-division of a course (`name`, `room`, `max_students`).
- **Lesson:** Belongs to a Course. If `lesson_type == 'LECTURE'`, `tutorial_group_id` is `None` (open to all enrolled students). If `lesson_type == 'TUTORIAL'`, `tutorial_group_id` points to a specific TutorialGroup.
- **CourseEnrollment:** Associates a Student with a Course and tracks `current_tutorial_group_id`.
- **StudentTutorialGroupHistory:** Implements **half-open intervals** (`[start_date, end_date)`) tracking group changes over time. When a student transfers, the old record receives `end_date = now()`, and a new record starts with `start_date = now(), end_date = None`.
- **CourseStaff & TutorialGroupStaff:** Explicit assignment of Lecturers to Courses and TAs to specific Tutorial Groups.

### Attendance Engine Models
- **AttendanceSession:** One session per lesson (enforced by a partial unique index `status = 'OPEN'`). Stores classroom anchor GPS (`latitude`, `longitude`, `allowed_radius_meters`), verification mode, and presence-check parameters (`presence_checks_enabled`, `presence_demo_mode`, `presence_interval_min_seconds`, `presence_interval_max_seconds`).
- **AttendanceRound:** A session consists of multiple sequential rounds (`round_number`). Only one round can be active per session at any time (`ix_one_active_round_per_session`). Holds round-specific `verification_mode` and `gps_failure_notified` flag.
- **AttendanceRecord:** Cumulative attendance status for a student in a session (`PRESENT`, `ABSENT`, `LATE`, `INCONCLUSIVE`, `EXCUSED`). Contains JSONB `audit_history` tracking all manual overrides.
- **AttendanceRoundResult:** Independent record of verification for a student in a specific round (`PRESENT`, `PENDING`, `INCONCLUSIVE`, `FAILED`).
- **AttendanceQRToken:** Ephemeral tokens for Personal QR (linked to `student_id`) or Shared QR (null student ID, fast rotating challenge).
- **AttendancePresenceCheck:** Periodic randomized background heartbeats (`scheduled_for`, `checked_at`, `status`).
- **AttendanceManualRequest:** Student exception request submitted when physical/GPS issues occur (`reason`, `status`, `reviewed_by`, `review_note`).

---

## 6. Authentication, RBAC & Role Simulation

### User Roles
The platform defines 5 distinct roles:
1. **`project_owner`:** System superusers. Hardened by a **dual-lock server allowlist**: requires both the database `is_project_owner == True` flag AND email presence in `settings.PROJECT_OWNER_EMAILS`.
2. **`administrator`:** Full academic and administrative management.
3. **`lecturer`:** Course instructors. Authorized to manage lectures, create attendance sessions, open polls, and grade.
4. **`teaching_assistant` (TA):** Scoped exclusively to assigned Tutorial Groups. Strictly blocked from managing Lectures or unassigned tutorial groups.
5. **`student`:** Academic participants. Can check in, vote in polls, submit comments, and view enrolled course materials.

### Project Owner Role Simulation
A unique feature of this platform is **Simulation Mode**. A verified Project Owner can switch their active persona to any role (e.g. testing as a Student or TA) using the `RoleSwitcherModal`.
- Handled via `simulated_role` inside the signed JWT.
- In `backend/app/api/deps.py`, the backend inspects both the user's permanent identity and `simulated_role`.
- Security checks strictly enforce the simulated role's constraints during normal operations, while preserving audit trails of the real actor.

---

## 7. Synthetic Demo Environment vs. Real University Data

### Separation Architecture
To ensure compliance and protect sensitive university records, the system maintains strict isolation between Demo and production workflows:
1. **Synthetic User Flag (`is_synthetic_demo`):** Synthetic test accounts have `is_synthetic_demo == True`.
2. **Deterministic Pre-Seeding (`app/seeds/seed.py`):** Ships with 14 pre-seeded users:
   - 2 Project Owners: `sagi_yos.azuz@msmail.ariel.ac.il`, `liel.avidor@msmail.ariel.ac.il`
   - 1 Administrator: `admin@ariel.ac.il`
   - 2 Lecturers: `dr.cohen@ariel.ac.il`, `prof.levi@ariel.ac.il`
   - 2 Teaching Assistants: `ta.ron@ariel.ac.il`, `ta.maya@ariel.ac.il`
   - 7 Students: `student1@msmail.ariel.ac.il` through `student7@msmail.ariel.ac.il`
   - Default password for all synthetic accounts: `Demo1234!`
3. **Safe Reset Endpoint (`POST /api/v1/auth/synthetic-demo-reset`):** Allows resetting attendance records, poll responses, and test data back to default seed state without touching schema or configuration.
4. **Quarantined Real Student Data:** A real student CSV file (`Intro2SE_Ex1 inks (Responses) - Form Responses 1.csv`) exists in the repository for future production import. **IT IS STRICTLY QUARANTINED.** AI agents must never open, read, process, or expose this file until explicit production onboarding is authorized.

---

## 8. Hebrew RTL Localization & UI Standards

- **Document Root:** `frontend/index.html` sets `dir="rtl"` and `lang="he"`.
- **Font Stack:** Heebo / Rubik / system sans-serif optimized for Hebrew legibility.
- **Bi-Directional Support:** Mixed text (Hebrew sentences with English course names, email addresses, or code snippets) uses CSS `unicode-bidi: plaintext` or inline direction wrappers where appropriate.
- **RTL Tailwind Utilities:** Padding, margins, and flex alignments use standard start/end conventions (`ps-`, `pe-`, `ms-`, `me-`, `text-right`).
- **Date & Number Formatting:** Uses `Intl.DateTimeFormat('he-IL')` and standard 24-hour Israeli academic timetables.
