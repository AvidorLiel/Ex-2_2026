# GEMINI_TRANSFER_CHECKLIST.md — Project Transfer Manifest & File Classification

> **Primary Audience:** User & Google Gemini  
> **Workspace Root:** `c:\Users\azuzs\OneDrive\Desktop\Ariel University\שנה ב\תכנות מונחה עצמים\פרוייקט 2`  
> **Date:** November 2026  

---

## 1. File Classification Matrix

### Category A: Essential Project Specifications & Handoff Guides (TRANSFER)
These documents establish project requirements, architectural rules, and implementation status.
- `master_prompt.txt` — Authoritative requirements document (MANDATORY).
- `GEMINI_PROJECT_GUIDE.md` — Complete architecture, technology rationale, and data models.
- `GEMINI_DOCKER_AND_DEVELOPMENT_GUIDE.md` — Docker setup and operational commands.
- `GEMINI_IMPLEMENTATION_HANDOFF.md` — Verified module status and remaining roadmap.
- `GEMINI_MASTER_HANDOFF_PROMPT.md` — Self-contained prompt to initialize Gemini.
- `GEMINI_TRANSFER_CHECKLIST.md` — [This document] Transfer manifest and safety rules.
- `IMPLEMENTATION_STATUS.md` — Requirements traceability matrix.
- `I2SE_Exe2.docx.pdf` — Original university assignment specification.

### Category B: Core Source Code & Tests (TRANSFER)
- `docker-compose.yml` — Container orchestration definition.
- `.dockerignore`
- `.env.example` — Sanitized environment template (contains placeholders only).
- `backend/`
  - `Dockerfile`
  - `requirements.txt`
  - `alembic.ini`
  - `alembic/` (all migration scripts: 001 through 006, `env.py`, `script.py.mako`)
  - `app/` (all models, APIs, schemas, services, core, db, seeds, `main.py`, `worker.py`)
  - `tests/` (all test modules: `conftest.py`, `test_academic.py`, `test_attendance.py`, `test_auth.py`, `test_course_workspace.py`, `test_polls_comments.py`, `test_api_live.py`)
- `frontend/`
  - `Dockerfile`
  - `package.json`, `package-lock.json`
  - `tsconfig.json`, `tsconfig.node.json`
  - `vite.config.ts`, `tailwind.config.js`, `postcss.config.js`
  - `index.html`
  - `src/` (all React components, views, services, types, styles)
  - `tests/` (`qr-scannability.mjs`)

### Category C: Backups & Checkpoints (LOCAL STORAGE / TRANSFER OPTIONAL)
- `backups/pre_005_20261127_1805.dump`
- `backups/group1_source_checkpoint_20261128.zip`
- `backups/pre_006_20261129.dump` (Verified valid PostgreSQL binary dump)
- `backups/group2_source_checkpoint_20261129.zip`
> **Recommendation:** Keep backups on the local development machine. They do not need to be uploaded to Gemini unless database restoration is required.

---

## 2. STRICTLY EXCLUDED FILES (DO NOT TRANSFER / DO NOT EXPOSE)

The following files **MUST NEVER** be transferred to an external service or exposed:

1. **Active Environment File (`.env`):**
   - Contains live PostgreSQL credentials, JWT secret keys, and MinIO passwords.
   - Use `.env.example` instead.
2. **Quarantined Real Student CSV:**
   - File: `Intro2SE_Ex1 inks (Responses) - Form Responses 1.csv`
   - Contains real student names, emails, and university IDs.
   - **STRICT QUARANTINE:** Must remain local and untracked.
3. **Dependencies & Build Artifacts:**
   - `frontend/node_modules/`
   - `backend/.venv/`, `__pycache__/`
   - `frontend/dist/`
   - `.pytest_cache/`, `.mypy_cache/`
   - Git internal database: `.git/` (unless sharing via an authorized private Git remote).

---

## 3. How to Transfer the Project to Gemini

1. **Option A (Local Filesystem Access / VS Code Gemini Extension):**
   - Point Gemini directly to the project folder:  
     `c:\Users\azuzs\OneDrive\Desktop\Ariel University\שנה ב\תכנות מונחה עצמים\פרוייקט 2`
   - Paste the contents of `GEMINI_MASTER_HANDOFF_PROMPT.md` into the Gemini chat.

2. **Option B (Archive / Zip Transfer):**
   - Create a clean archive of the project folder **excluding** `.env`, the quarantined CSV, `node_modules`, and `.git`.
   - Provide the archive to Gemini alongside `GEMINI_MASTER_HANDOFF_PROMPT.md`.
