# AccessGuard AI

> **Find what breaks before your users do.**

AccessGuard AI is a production-oriented, multi-agent software intelligence and automated code auditing platform.

Currently completed: **Phases 0–14**, including repository ingestion and intelligence, RAG, multi-agent audits, patch verification, resilience simulation, frontend auditing, architecture visualization, repository chat, GitHub integration, and production hardening. Public deployment remains intentionally paused pending explicit approval.

## Current Tech Stack

- **Frontend:** Next.js `15.5.31` (App Router), TypeScript, Tailwind CSS, Lucide icons, Framer Motion, Monaco Editor, React Flow (`@xyflow/react`), Recharts, Vitest
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Uvicorn
- **Database:** PostgreSQL 16 with pgvector
- **Queue / Cache:** Redis 7 + Celery 5.4 (Linux worker container)
- **Auth:** Argon2id password hashing + JWT stored in HttpOnly cookie (`SameSite=Lax`)
- **Infrastructure:** Docker & Docker Compose

## Quick Start (Docker Compose — Recommended on Windows)

1. Ensure **Docker Desktop** is running.
2. Copy the environment template:
   ```powershell
   Copy-Item .env.example .env
   ```
3. Start all services:
   ```powershell
   docker compose up --build
   ```
4. Access the application:
   - Frontend: http://localhost:3000
   - Backend Swagger Docs: http://localhost:8000/docs
   - Backend Health: http://localhost:8000/api/v1/health

PostgreSQL and Redis are intentionally **not** published to host ports; they communicate strictly over the internal `accessguard_net` Docker bridge network.

## Local Development Without Docker (Unit Tests & UI Dev)

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\ruff.exe check app tests
```

### Frontend
```powershell
cd frontend
npm install
npm run typecheck
npm run lint
npm test
npm run build
```

## Documentation

- [AGENTS.md](AGENTS.md) — Permanent engineering & testing rules
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Phase 0 architecture & request flows
- [docs/API.md](docs/API.md) — Implemented API endpoints
- [docs/DATABASE.md](docs/DATABASE.md) — Database schema & relationships
- [docs/DECISIONS.md](docs/DECISIONS.md) — Key technical decisions & trade-offs
- [docs/PROJECT_STATE.md](docs/PROJECT_STATE.md) — Current phase & next steps
- [docs/FRONTEND.md](docs/FRONTEND.md) — Phase 1 frontend architecture, routes & design system
- [docs/TESTING.md](docs/TESTING.md) — Actual test commands & results
- [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) — Limitations & blockers
- [docs/LEARNING_NOTES.md](docs/LEARNING_NOTES.md) — Beginner-friendly explanations
