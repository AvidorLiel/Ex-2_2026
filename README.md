# Smart Classroom Tools
A KISS, LLM-ready web-based teaching tool — Ex2, Introduction to Software Engineering.

**Team:** Liel Avidor, Sagi Azuz

## 1. Problem Statement
Current online teaching tools are complex, fragmented, and not built for
modern LLM capabilities. Taking attendance is slow, easy to fake, and
gives the lecturer no reliable data. We aim to build simple, smartphone-
friendly tools that make in-class teaching smarter.

## 2. Scope

### In scope — MVP (implemented & demoed)
**Smart Verifiable Attendance** (the main feature):
- The lecturer projects a dynamic QR code that refreshes every few seconds.
- Students scan it using a web app on their phone (no installation).
- The lecturer photographs the class; an ML model counts the people.
- The system compares scans vs. headcount and flags discrepancies.
- The lecturer downloads an Excel report with attendance and a trust indicator.

### In scope — Designed only (documented, not implemented)
- Real-time / offline student comments and suggestions.
- On-the-spot lecturer polls.
- ML summary of recorded class videos.
- LLM-based homework review and comparison.

### Out of scope
- Integration with Moodle, Zoom, or Google Classroom.
- Storing personal ID numbers.
- Facial recognition or storing class photos.

## 3. Repository Structure
| Folder | Content |
|---|---|
| `docs/` | SoW, SRS, use cases, tools report, diagrams |
| `backend/` | Python server (FastAPI) |
| `frontend/` | Projector, student scanner, and lecturer web pages |
| `data/` | Student list and sample class photos |
| `tests/` | Automated tests |

## 4. Status
🚧 In progress — design phase.