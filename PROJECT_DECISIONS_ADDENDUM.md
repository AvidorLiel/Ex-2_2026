# Project Decisions Addendum

## 1. Purpose and relationship to master_prompt.txt

This addendum records later decisions, clarifications, unresolved questions, and proposals concerning the Ariel University Web-Based Teaching Platform. The restored master_prompt.txt remains the original requirements baseline. This document does not alter it.

Entries below distinguish the classification of a decision from the state of its implementation. A requirement may be approved while its implementation remains partial or unverified.

## 2. Authority and precedence rules

1. The original master_prompt.txt is the historical baseline and remains unchanged.
2. A later decision supersedes the baseline only when the user has explicitly approved that change. A statement in a status document, handoff, source comment, test, or implementation is evidence of what was documented or built; by itself it does not prove user approval.
3. This addendum records the decision set explicitly supplied by the user in the request to create it. That request is the approval evidence for entries classified as Approved decision or Clarification here; no earlier approval dates are inferred.
4. Where source documents conflict, preserve the conflict as an open question until the user resolves it.
5. Implementation status is based on the available source and audit evidence. Historical test claims in project documents are not treated as freshly verified in this addendum.

## 3. Approved additional decisions

The following six entries were supplied as known decisions in the user’s addendum request. Their inclusion records the current direction; it does not assert that every part is already implemented.

### AD-1. Dedicated synthetic Demo environment alongside Production

**Classification:** Approved decision  
**Decision:** Demo is a permanent first-class environment alongside the future real-university Production environment. Demo uses synthetic data and supports realistic role and workflow testing. Demo and Production data must be isolated, and the application architecture should permit future university use without rebuilding the application.  
**Original baseline:** master_prompt.txt §§1–3, 6–8, 21–22.  
**Evidence and implementation:** GEMINI_PROJECT_GUIDE.md §7 describes a synthetic Demo sandbox. backend/app/models/auth.py has an is_synthetic_demo field; backend/app/seeds/seed.py seeds synthetic accounts and course data; backend/app/api/v1/auth.py provides synthetic Demo user/reset endpoints. docker-compose.yml currently defines one local development stack, not separate Demo and Production deployments. backend/app/core/config.py defaults ENVIRONMENT to development and allows database URLs to be supplied through configuration.  
**Implementation status:** Partially implemented. Synthetic Demo data and Demo-specific behavior exist. A separately deployed, enforced Demo/Production data boundary is not established by the inspected Compose and settings structure.

### AD-2. Server-enforced roles, Project Owner simulation, and academic scope

**Classification:** Approved decision  
**Decision:** Project Owners are separate from ordinary roles and authorized server-side. Both Project Owners can test Student, Lecturer, Teaching Assistant, and Administrator experiences. Lecturers are course-scoped. Teaching Assistants are limited to assigned tutorial groups, with any wider access explicitly granted; viewing the course Lectures area must not imply management rights for other groups. A student has at most one active tutorial group per course, and transfer history is preserved.  
**Original baseline:** master_prompt.txt §§6 and 8.  
**Evidence and implementation:** backend/app/api/v1/auth.py implements owner checks and role simulation; backend/app/core/config.py contains the server-side owner allowlist configuration. backend/app/api/v1/academic.py and backend/app/models/academic.py implement course/group and transfer behavior. backend/tests/test_course_workspace.py and backend/tests/test_academic.py contain related tests. IMPLEMENTATION_STATUS.md describes strict TA scoping and historical intervals. The exact Lectures-area viewing rule should be checked against the current endpoint/UI behavior before claiming complete coverage.  
**Implementation status:** Partially implemented based on source and project records; not freshly test-verified here. The recorded tests share the application database configuration, so their presence does not make running them safe.

### AD-3. Attendance modes, evidence, and safe failure handling

**Classification:** Approved decision  
**Decision:** Attendance supports QR_ONLY and GPS + QR. QR_ONLY must not request GPS. GPS + QR uses the lecturer’s location as its anchor. Personal and shared rotating QR have distinct authorization and fallback rules; the built-in scanner submits automatically. GPS or network failure must not automatically mark a student absent. Inconclusive outcomes, attendance corrections, reviews, per-round results, and relevant history must remain distinguishable and auditable.  
**Original baseline:** master_prompt.txt §9 and §20.  
**Evidence and implementation:** backend/app/models/attendance.py defines verification modes and attendance state; backend/app/api/v1/attendance.py enforces mode and fallback rules; frontend/src/views/AttendanceView.tsx implements student/staff attendance flows and QR scanning; backend/tests/test_attendance.py contains mode, fallback, and history tests. IMPLEMENTATION_STATUS.md documents automatic QR submission and pending physical-device checks.  
**Implementation status:** Partially implemented and partly verified in prior project records. Physical GPS/camera behavior and all relevant device/browser conditions remain unverified.

### AD-4. Product and interface direction

**Classification:** Approved decision  
**Decision:** The product should have a distinctive professional SaaS interface, full Hebrew RTL support including mixed-direction content, persistent right-side navigation, role-specific experiences, and clear distinction between implemented and Coming Soon modules. Avoid generic/repetitive layouts, excessive color, and unnecessary animation. Realtime updates should not require manual refresh.  
**Original baseline:** master_prompt.txt §§5 and 23.  
**Evidence and implementation:** frontend/src/components/Sidebar.tsx, frontend/src/App.tsx, frontend/src/views, and frontend/index.html implement the shell, navigation, RTL, and role-based views. IMPLEMENTATION_STATUS.md records responsive refinements. Polls and Questions views contain WebSocket event handling, but the runtime audit did not exercise actual event delivery or automatic reconnect.  
**Implementation status:** Partially implemented. Some interface and role flows were inspected at runtime; complete visual, accessibility, and event-driven update coverage is not established.

### AD-5. Isolated test infrastructure

**Classification:** Approved decision  
**Decision:** Automated tests must not run against the current Demo database. A dedicated isolated PostgreSQL test target is required; test configuration must fail closed on an incorrect environment or database target and must not fall back to Demo or Production credentials. Tests that write records must remain isolated. Database/service creation, migrations, and test execution require separate approval before those operations.  
**Original baseline:** master_prompt.txt §§3, 21, 23, and 25; the isolation requirement is an additional decision stated in the user’s addendum request and prior runtime-safety instructions.  
**Evidence and implementation:** backend/app/core/config.py and backend/app/db/session.py create settings-bound global database engines. backend/alembic/env.py uses the configured sync URL. No backend/tests/conftest.py or separate pytest database configuration was found. docker-compose.yml has only the shared PostgreSQL service and volume. Multiple test modules create, commit, and delete records.  
**Implementation status:** Not implemented. The current test suite remains unsafe to run against the active Demo database.

### AD-6. Privacy, data handling, and local-development safety

**Classification:** Approved decision  
**Decision:** Use synthetic Demo data for development and testing. Do not access the quarantined real-student CSV without explicit authorization. Do not expose secrets or .env contents. Do not delete Docker volumes or reset application databases. Sensitive operations require narrow approval. Basic local development must not require paid AI APIs or paid hosting.  
**Original baseline:** master_prompt.txt §§3, 14, 21, and 22.  
**Evidence and implementation:** GEMINI_TRANSFER_CHECKLIST.md records the quarantine and secret-handling rules; .gitignore and .dockerignore provide repository exclusions; the project has a deterministic AI provider in backend/app/core. These controls do not prove Production security or complete data isolation.  
**Implementation status:** The stated handling constraints were followed during the audits and this addendum task. Full production security and Demo/Production isolation remain unverified.

## 4. Clarifications to original requirements

### CL-1. Student-facing attendance explanations and browser limits

**Classification:** Clarification  
Students should receive a clear explanation of attendance and location behavior, but should not be shown randomized internal timing mechanics unnecessarily. Browser background suspension and unavailable location services must be handled without promising reliable background GPS checks. Failed or inconclusive checks must not be presented as confirmed absence.  
**Original baseline:** master_prompt.txt §§5, 9, and 20.  
**Implementation evidence:** frontend/src/views/AttendanceView.tsx contains student-facing attendance status and timer behavior; backend/app/api/v1/attendance.py and backend/app/services/attendance_service.py represent periodic check outcomes. Actual locked-phone/background behavior remains a physical-device verification item.  
**Implementation status:** Partially implemented; device behavior and the final student-facing language need review.

### CL-2. QR_ONLY and GPS + QR are distinct workflows

**Classification:** Clarification  
QR_ONLY skips GPS entirely. GPS + QR uses the lecturer’s device location as the attendance anchor, with the documented personal/shared QR authorization and fallback paths. A QR scan should be submitted by the built-in scanner rather than requiring students to copy a token.  
**Original baseline:** master_prompt.txt §9.  
**Implementation evidence:** backend/app/api/v1/attendance.py, backend/app/models/attendance.py, and frontend/src/views/AttendanceView.tsx implement these paths; backend/tests/test_attendance.py contains synthetic workflow tests.  
**Implementation status:** Implemented in source with test coverage recorded in project documents; actual mobile permissions and scan reliability are not verified.

## 5. Superseding decisions

**No confirmed superseding decision is recorded in this addendum.**

GEMINI_IMPLEMENTATION_HANDOFF.md §“Important Implementation Notes” describes the 5–15 minute range and Demo 60-second interval as approved. However, the available conversation and files do not provide a separate explicit user approval for replacing the original master_prompt.txt interval. Therefore, this handoff statement is not treated here as sufficient proof of a superseding decision.

## 6. Open questions and conflicts requiring user confirmation

### OQ-1. Periodic attendance interval

**Classification:** Open question / conflict  
master_prompt.txt §9 specifies randomized checks every 7–13 minutes. IMPLEMENTATION_STATUS.md contains that earlier range in its Stage 2 and decision table, while GEMINI_IMPLEMENTATION_HANDOFF.md §“Important Implementation Notes” claims an approved configurable 5–15 minute Production range and 60 seconds in Demo. Current source defaults to 300–900 seconds and contains a Demo 60-second mode; backend/app/api/v1/attendance.py also has a stale “7-13 min” comment. No explicit approval changing the original range was located.  
**Confirmation needed:** Confirm the intended Production range and whether the Demo 60-second interval is permitted only in a dedicated Demo environment.

### OQ-2. Demo and Production isolation boundary

**Classification:** Open question / conflict  
The required outcome—synthetic Demo data isolated from real Production data—is explicit. The implementation boundary is not: the current Compose file contains a single development stack and the settings permit target URLs to be configured, but no separate Production deployment, database, or enforced deployment boundary was established in the inspected project files.  
**Confirmation needed:** Confirm the intended deployment boundary (for example, separate deployments and database instances) before designing or claiming Production isolation.

### OQ-3. Periodic checks under browser suspension

**Classification:** Open question / conflict  
The desired experience avoids unnecessary student interaction, while the original prompt also recognizes browser background/geolocation limitations. Current frontend/src/views/AttendanceView.tsx initiates periodic requests with a browser timer; no independent backend scheduler was identified in the audit. Browser suspension can delay that timer.  
**Confirmation needed:** Confirm whether browser-timer initiation is an acceptable limitation for the intended use, or whether the product requirement is for checks to be initiated independently of the student page’s foreground state. Do not promise background behavior until verified and technically supported.

## 7. Proposals not yet approved

### P-1. Temporary Cloudflare Quick Tunnel support for mobile testing

**Classification:** Proposal only  
IMPLEMENTATION_STATUS.md §1 mentions temporary Cloudflare Quick Tunnel support for mobile testing. No explicit user approval of this tunnel workflow was located in the reviewed project records. It must not be treated as permission to create a tunnel, expose the application, or change network configuration.  
**Implementation status:** The status document claims a Vite proxy/allowed-host setup; actual tunnel operation was not verified in this task.

No other proposal from older documentation is elevated to an approved decision solely because it appears in a handoff or implementation note.

## 8. Implementation status and verification gaps

| Topic | Current status | Evidence and limitation |
|---|---|---|
| Synthetic Demo accounts/data | Partially implemented | Seed and synthetic-user/reset paths exist. This is not proof of a separate Production boundary. |
| Production separation | Unknown / requires inspection | No separate Production deployment/database configuration established in the inspected Compose/source files. |
| Project Owner authorization and role simulation | Implemented in source; not fully verified here | Auth/config source and tests exist; no fresh test run was made. |
| Course, group, and historical transfer scoping | Partially implemented | Academic source/tests and status documentation exist; exact “Lectures area” view permission requires targeted review. |
| Attendance QR_ONLY and GPS + QR | Implemented in source; partly verified | Source and tests cover flows; physical camera/GPS verification remains outstanding. |
| Periodic attendance timing | Implemented with unresolved policy | Source uses 300–900 second defaults and a 60-second Demo path; documents conflict with original 7–13 minutes. |
| Periodic check initiation | Partially implemented | Browser timer initiates requests; no independent backend scheduler was found. |
| WebSocket connectivity | Partially runtime-verified | Prior runtime audit in this conversation verified authenticated/authorized connections, concurrent clients, disconnect, and manual reconnection. Actual event delivery was not tested. |
| WebSocket automatic reconnect | Not implemented in inspected frontend | PollsView.tsx and QuestionsView.tsx create sockets but do not implement reconnect/backoff handlers. |
| Redis | Connectivity verified; queue processing unknown | Prior runtime audit recorded successful PING; backend/app/worker.py is a heartbeat loop, not a demonstrated queue consumer. |
| MinIO | Health endpoint verified; object workflow unknown | Prior runtime audit recorded health GET success; upload/download workflows were not tested. |
| Dedicated isolated test database | Not implemented | Shared global DB settings, no test DB fixture/config, and write/delete test fixtures exist. Tests were not run. |
| Mobile GPS/camera/background behavior | Not verified on physical devices | Existing status documents explicitly list physical-device checks as pending. |

The implementation observations above summarize available source and prior runtime-audit results; they do not change requirements or establish new approvals.

## 9. Traceability table

| ID | Classification | Master prompt baseline | Supporting evidence | Implementation status |
|---|---|---|---|---|
| AD-1 | Approved decision | §§1–3, 6–8, 21–22 | User addendum request; GEMINI_PROJECT_GUIDE.md §7; backend/app/models/auth.py; backend/app/seeds/seed.py; docker-compose.yml | Partial; separate Production boundary unverified |
| AD-2 | Approved decision | §§6, 8 | User addendum request; backend/app/api/v1/auth.py; backend/app/api/v1/academic.py; backend/app/models/academic.py; backend/tests/test_course_workspace.py | Partial; specific Lectures view scope needs review |
| AD-3 | Approved decision | §§9, 20 | User addendum request; backend/app/api/v1/attendance.py; backend/app/models/attendance.py; frontend/src/views/AttendanceView.tsx | Partial; physical-device verification pending |
| AD-4 | Approved decision | §§5, 23 | User addendum request; frontend/src/components/Sidebar.tsx; frontend/src/App.tsx; frontend/src/views; prior runtime audit | Partial; end-to-end real-time behavior not verified |
| AD-5 | Approved decision | §§3, 21, 23, 25 | User addendum request and prior safety instructions; backend/app/core/config.py; backend/app/db/session.py; backend/alembic/env.py; docker-compose.yml | Not implemented |
| AD-6 | Approved decision | §§3, 14, 21, 22 | User addendum request; GEMINI_TRANSFER_CHECKLIST.md; .gitignore; .dockerignore | Constraints followed in audits; Production controls unverified |
| CL-1 | Clarification | §§5, 9, 20 | User addendum request; frontend/src/views/AttendanceView.tsx; backend/app/api/v1/attendance.py | Partial; physical behavior unverified |
| CL-2 | Clarification | §9 | User addendum request; backend/app/api/v1/attendance.py; frontend/src/views/AttendanceView.tsx; backend/tests/test_attendance.py | Source implemented; mobile verification pending |
| OQ-1 | Open question / conflict | §9 | master_prompt.txt; IMPLEMENTATION_STATUS.md; GEMINI_IMPLEMENTATION_HANDOFF.md; backend/app/services/attendance_service.py; backend/app/api/v1/attendance.py | Policy unresolved |
| OQ-2 | Open question / conflict | §§1–3, 21 | User addendum request; docker-compose.yml; backend/app/core/config.py | Architecture boundary unresolved |
| OQ-3 | Open question / conflict | §§9, 20 | User addendum request; frontend/src/views/AttendanceView.tsx; backend/app/api/v1/attendance.py | Product requirement unresolved |
| P-1 | Proposal only | §§3, 20, 23 | IMPLEMENTATION_STATUS.md §1; frontend/vite.config.ts | Not approved as a tunnel/exposure operation |

## 10. Change history

- 2026-11-29 — Created this addendum at the user’s request using the supplied decision set and available project-file/source evidence. No earlier decision dates or approvals have been inferred. The original master_prompt.txt was not modified.
