# Production Architecture (Phase 14)

AccessGuard AI retains its **modular monolith** architecture (FastAPI + Next.js + PostgreSQL/`pgvector` + Redis + Celery + LangGraph) fronted by **Nginx** as the controlled reverse proxy.

```text
Client (HTTPS) -> Nginx (:80/:443)
  ├── /              -> Next.js Frontend (:3000)
  ├── /api/          -> FastAPI Backend (:8000, least_conn)
  ├── /api/v1/*/events -> FastAPI SSE (proxy_buffering off)
  ├── /health/       -> Liveness / Readiness / Startup probes
  └── /metrics       -> BLOCKED externally (deny all; 403)

Private Docker Network (`accessguard_net`):
  PostgreSQL 16 + pgvector (no host port)
  Redis 7 (no host port)
  Celery Worker (no docker.sock)
```
