# Architecture — AccessGuard AI (Phase 0)

## Current Scope

Phase 0 establishes the working application foundation across five containerized services on a private Docker network (`accessguard_net`):

```mermaid
flowchart LR
    U["Browser"] --> FE["Next.js Frontend (:3000)"]
    FE -- "REST API + HttpOnly Cookie\n(NEXT_PUBLIC_API_URL)" --> BE["FastAPI Backend (:8000)"]

    subgraph InternalNet["Private Docker Network (accessguard_net)"]
        BE --> PG[("PostgreSQL 16 + pgvector\n(users, projects)")]
        BE --> RD[("Redis 7\n(health probe, task metadata,\nCelery broker/results)")]
        RD --> CW["Celery Worker\n(Linux Container)"]
        CW --> RD
    end
```

## Backend Layering (Modular Monolith)

```text
HTTP Request
  -> RequestIDMiddleware (X-Request-ID correlation)
  -> CORSMiddleware (allow_credentials=True)
  -> FastAPI Router (/api/v1/...)
  -> Pydantic Schema Validation
  -> Auth Dependency (get_current_user via HttpOnly cookie or Bearer header)
  -> Service Layer (business logic, ownership checks)
  -> Repository Layer (SQLAlchemy queries) / Redis / Celery
  -> PostgreSQL / Redis / Celery Worker
```

## Implemented vs Planned

- **Implemented (Phase 0):** System health/readiness/status, Argon2id + JWT auth, project create/list/get with ownership enforcement, Redis health probe, Celery demo background task with Redis-backed ownership metadata, minimal Next.js shell, Docker Compose.
- **Not Yet Implemented:** Full Phase 1 dashboard UI, repository ingestion, Tree-sitter parsing, pgvector embeddings/RAG, LangGraph multi-agent engine, static scanners, patch generation, sandboxing.
