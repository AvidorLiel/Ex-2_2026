# GEMINI_DOCKER_AND_DEVELOPMENT_GUIDE.md — Docker & Operations Manual

> **Target Audience:** Google Gemini (Incoming Autonomous Lead AI Coding Agent)  
> **Environment:** Windows 11 + Docker Desktop (WSL2 Engine)  
> **Authoritative Specification:** `master_prompt.txt`  
> **Date:** November 2026  

---

## 1. Container Infrastructure Overview

The Ariel University Teaching Platform runs in an isolated multi-container setup managed by Docker Compose (`docker-compose.yml`).

There are **6 dedicated services**:

```
+-----------------------------------------------------------------------------------------+
|                                    Docker Compose Network                               |
|                                                                                         |
|  +----------------+     +----------------+     +----------------+     +---------------+  |
|  | frontend       |     | backend        |     | worker         |     | minio         |  |
|  | Node 20 / Vite |     | FastAPI / Uvic |     | Python Daemon  |     | S3 Storage    |  |
|  | Port: 3000     |     | Port: 8000     |     |                |     | Ports:        |  |
|  +-------+--------+     +-------+--------+     +-------+--------+     |  9000 & 9001  |  |
|          |                      |                      |              +-------+-------+  |
|          +--------------------->|                      |                      |          |
|                                 v                      v                      v          |
|                         +---------------+      +---------------+      +---------------+  |
|                         | postgres      |      | redis         |      | Named Volumes |  |
|                         | Postgres 16   |      | Redis 7       |      | postgres_data |  |
|                         | Port: 5432    |      | Port: 6379    |      | redis_data    |  |
|                         +---------------+      +---------------+      | minio_data    |  |
+-----------------------------------------------------------------------------------------+
```

---

## 2. Docker Compose Services Reference

### 1. `postgres` (Relational Database)
- **Container Name:** `teaching_platform_postgres`
- **Image:** `postgres:16-alpine`
- **Host Port Mapping:** `5432:5432`
- **Volume / Persistence:** `postgres_data:/var/lib/postgresql/data` (Persistent named volume)
- **Configuration:** Reads `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` from `.env`.
- **Healthcheck:** `pg_isready -U ${POSTGRES_USER:-app_user} -d ${POSTGRES_DB:-teaching_platform}` (Interval: 5s, Retries: 5).
- **Critical Safety Rule:** **NEVER run `docker compose down -v`**. This deletes the `postgres_data` volume and destroys all database history.

### 2. `redis` (Cache & Real-Time Broker)
- **Container Name:** `teaching_platform_redis`
- **Image:** `redis:7-alpine`
- **Host Port Mapping:** `6379:6379`
- **Volume / Persistence:** `redis_data:/data` (Persistent named volume)
- **Healthcheck:** `redis-cli ping` (Interval: 5s, Retries: 5).
- **Purpose:** Ephemeral storage for fast-rotating QR tokens (500ms invalidation window) and live presence tracking.

### 3. `minio` (Local S3-Compatible Object Store)
- **Container Name:** `teaching_platform_minio`
- **Image:** `pgsty/minio:latest`
- **Host Port Mapping:** `9000:9000` (API), `9001:9001` (Web Console)
- **Volume / Persistence:** `minio_data:/data`
- **Command:** `server /data --console-address ":9001"`
- **Purpose:** File attachment storage for course materials and homework submissions.

### 4. `backend` (FastAPI Core Service)
- **Container Name:** `teaching_platform_backend`
- **Build Context:** `./backend` (Dockerfile based on `python:3.11-slim`)
- **Host Port Mapping:** `8000:8000`
- **Volume Mounts:** `./backend:/app` (Live host code bind-mount with auto-reload).
- **Startup Command:** `sh -c "alembic upgrade head && python -m app.seeds.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"`
- **Dependencies:** Waits for `postgres` and `redis` to be healthy, and `minio` to start.
- **Healthcheck:** Probes `http://localhost:8000/api/v1/health` (Interval: 10s, Timeout: 5s).

### 5. `worker` (Asynchronous Background Task Consumer)
- **Container Name:** `teaching_platform_worker`
- **Build Context:** `./backend`
- **Startup Command:** `python -m app.worker`
- **Volume Mounts:** `./backend:/app`
- **Purpose:** Background worker daemon ready for queue processing (AI batch processing, bulk notifications).

### 6. `frontend` (React + Vite Development Server)
- **Container Name:** `teaching_platform_frontend`
- **Build Context:** `./frontend` (Dockerfile based on `node:20-alpine`)
- **Host Port Mapping:** `3000:3000`
- **Volume Mounts:** `./frontend:/app` and anonymous volume `/app/node_modules` (prevents host OS node_modules collision).
- **Environment:** `VITE_API_BASE_URL=/api/v1`, `VITE_WS_BASE_URL=ws://localhost:8000/ws`.

---

## 3. Standard Operational Commands

> **NOTE ON COMMAND SYNTAX (WINDOWS / POWERSHELL):**  
> On the host Windows machine, Docker Compose is invoked as `docker-compose` or `docker compose`. In PowerShell, do not use bash `&&` chaining unless wrapped in `cmd /c` or using `;`.

### Starting & Checking Containers
```powershell
# Check status of all containers (safe, read-only)
docker-compose ps

# Start all containers in background
docker-compose up -d

# View container logs
docker-compose logs --tail=100 backend
docker-compose logs --tail=100 frontend
docker-compose logs --tail=100 postgres

# Stop containers without removing volumes (SAFE)
docker-compose stop

# Bring containers down preserving volumes (SAFE)
docker-compose down
```

### Automated Testing Commands
```powershell
# 1. Run the entire backend test suite (All 50 unit/integration tests)
docker-compose exec -T backend python -m pytest -v

# 2. Run focused attendance tests (12 tests)
docker-compose exec -T backend python -m pytest -v tests/test_attendance.py

# 3. Run frontend TypeScript type checking and production build
docker-compose exec -T frontend sh -c "npx tsc --noEmit && npm run build"

# 4. Run QR scannability audit (Node script)
docker-compose exec -T frontend node tests/qr-scannability.mjs
```

### Alembic Migration & Database Inspection
```powershell
# Check current database revision (MUST BE AT HEAD)
docker-compose exec -T backend alembic current

# View migration history
docker-compose exec -T backend alembic history

# Safe inspection of database tables via Python SQLAlchemy
docker-compose exec -T backend python -c "from sqlalchemy import create_engine, inspect; from app.core.config import settings; e = create_engine(settings.get_sync_database_url()); insp = inspect(e); print('Tables:', insp.get_table_names())"
```

---

## 4. Operational Safety Rules for Gemini

1. **NEVER run `docker compose down -v` or `docker volume rm`:** This permanently destroys the PostgreSQL data volume.
2. **NEVER modify `.env` without user approval:** Never log, echo, or commit database passwords, JWT secrets, or connection strings.
3. **NEVER manually run `alembic upgrade` or `alembic downgrade` unless creating an approved migration:** The backend container already executes `alembic upgrade head` upon boot.
4. **Use Checkpoints Before New Database Migrations:** Always create a `pg_dump` backup before creating or applying any new Alembic revision.
5. **Preserve Container Port Bindings:** Do not change host ports (`3000`, `8000`, `5432`, `6379`, `9000`, `9001`) as existing browser sessions and tests rely on them.
