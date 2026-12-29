# API Reference (Phase 0)

Base URL: `http://localhost:8000/api/v1` (Interactive docs: `/docs`, `/redoc`).

Every response includes an `X-Request-ID` header. Errors use a consistent envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "request_id": "uuid",
    "details": [{ "field": "email", "message": "value is not a valid email address" }]
  }
}
```

## System Endpoints

### `GET /health`
Liveness check. Returns `200`: `{ "status": "ok", "service": "accessguard-api" }`.

### `GET /ready`
Readiness check for PostgreSQL and Redis.
- `200`: `{ "status": "ready", "checks": { "database": true, "redis": true } }`
- `503`: `{ "status": "not_ready", "checks": { "database": false, "redis": true } }`

### `GET /system/status`
Sanitized status of `api`, `database`, `redis`, and `celery_worker` (never exposes URLs, credentials, or secrets).

## Authentication Endpoints

### `POST /auth/register` (`201`)
Body: `{ "email": "user@example.com", "username": "dev_user", "password": "StrongPassword1" }`
Returns `UserResponse` (never includes `password_hash`). Errors: `409` duplicate email/username, `422` validation failure.

### `POST /auth/login` (`200`)
Body: `{ "email": "user@example.com", "password": "StrongPassword1" }`
Sets HttpOnly cookie (`accessguard_access_token`, `SameSite=Lax`, `Secure` from env). Returns `{ user, token_type: "bearer", expires_in }`.

### `POST /auth/logout` (`200`)
Clears the HttpOnly auth cookie.

### `GET /auth/me` (`200`, protected)
Returns current authenticated `UserResponse`. Returns `401` when missing, invalid, or expired.

## Project Endpoints (Protected)

### `POST /projects` (`201`)
Body: `{ "name": "My Repo", "description": "Optional" }`. Unique per `(user_id, name)`. Returns `409` on duplicate name for the same user.

### `GET /projects` (`200`)
Returns only projects owned by the authenticated user.

### `GET /projects/{project_id}` (`200`)
Returns project if owned by user. Errors: `403` owned by another user, `404` not found, `422` invalid UUID.

## Background Task Demo Endpoints (Protected)

### `POST /tasks/demo` (`202`)
Body: `{ "message": "hello", "simulate_failure": false }`
Stores owner metadata in Redis (`accessguard:task_meta:{task_id}`, 1h TTL) and dispatches Celery task. Returns `{ task_id, status: "queued" }` or `503` if broker/Redis is unavailable.

### `GET /tasks/{task_id}` (`200`)
Checks Redis owner metadata before reading Celery result. Maps state to `queued | running | completed | failed`. Errors: `403` another user's task, `404` unknown/expired task, `503` Redis unavailable.

## Codebase RAG & Knowledge Endpoints (Phase 4, Protected)

All endpoints enforce authentication and project/snapshot ownership (`403` for cross-user access).

### `POST /snapshots/{snapshot_id}/knowledge/index` (`202`)
Queues a Celery job to chunk the snapshot, reuse project-scoped compatible embeddings, generate missing embeddings, and atomically swap chunks/embeddings. Returns `409` if a job is already `queued`, `running`, or `cancellation_requested`.

### `GET /snapshots/{snapshot_id}/knowledge/status` & `GET /snapshots/{snapshot_id}/knowledge/statistics` (`200`)
Returns `KnowledgeStatusResponse`: latest job, active embedding provider/model/dimension, chunk & embedding counts (filtered by active model/version/dimension), reuse/failure stats, duration, and `ready`.

### `GET /knowledge/jobs/{job_id}` (`200`)
Returns `KnowledgeJobResponse` for an owned knowledge indexing job.

### `GET /knowledge/jobs/{job_id}/events` (`200`, SSE)
Streams live job progress events (`id`, `status`, `stage`, `processed_files`, `eligible_files`, `total_chunks`, `embeddings_generated`, `embeddings_reused`) until a terminal state.

### `POST /knowledge/jobs/{job_id}/cancel` (`200`)
Cancels a `queued` job immediately or sets `cancellation_requested` for a running job (checked before each embedding batch, swap, and final commit).

### `POST /knowledge/jobs/{job_id}/retry` (`200`)
Retries a `failed`, `partial`, or `cancelled` job up to `max_retries`.

### `POST /snapshots/{snapshot_id}/knowledge/search` & `POST /snapshots/{snapshot_id}/knowledge/context` (`200`)
Body: `{ "query": "...", "mode": "hybrid|semantic|keyword", "top_k": 8, "use_graph": true, "language": null, "token_budget": 3500 }`
Returns `KnowledgeSearchResponse` with exact source citations, retrieval provenance, token usage, `truncated`, and `insufficient_context`.

## Multi-Agent Audit Endpoints (Phase 5, Protected)

- `GET /llm/status` — Sanitized LLM provider/model/privacy/budget status (never exposes API keys).
- `POST /snapshots/{snapshot_id}/audits` (`202`) — Start LangGraph audit (`409` if already active).
- `GET /projects/{project_id}/audits` — List owned audits for a project.
- `GET /audits/{audit_id}` — Retrieve audit status, stage, finding totals, coverage, and token usage.
- `GET /audits/{audit_id}/events` — SSE stream of live audit progress.
- `GET /audits/{audit_id}/agents` — Agent run records with prompt version/checksum and token measurement.
- `GET /audits/{audit_id}/findings` — Filterable/paginated validated findings (`severity`, `category`, `agent_name`).
- `GET /audits/{audit_id}/coverage` — Honest scanner & file coverage summary.
- `GET /audits/{audit_id}/usage` — Per-call LLM token usage (`measured` vs. `estimated`).
- `POST /audits/{audit_id}/cancel` — Cooperative cancellation (`cancelled` / `cancellation_requested`).
- `POST /audits/{audit_id}/retry` — Clean retry replacing prior child artifacts (bounded by `max_retries`).
- `GET /findings/{finding_id}` & `GET /findings/{finding_id}/evidence` — Finding detail and supporting evidence records.

## Audit Dashboard & Findings Intelligence Endpoints (Phase 6, Protected)

- `GET /audits/{audit_id}/summary` — Pure SQL `GROUP BY` aggregations (severity, category, agent, evidence, triage, agent run statuses, token usage, disclaimer).
- `GET /audits/{audit_id}/findings/search` — Server-side search (`q`, escaped `ILIKE`), multi-filter (`severity`, `category`, `agent_name`, `evidence_status`, `triage_status`, `file_path`), stable sorting (`severity|location|created_at` with unique `id` tie-breaker), offset pagination (`{items, total, limit, offset, has_more}`).
- `GET /findings/{finding_id}/source` — Exact read-only source slice from the finding's immutable `snapshot_id` (fail-closed if unindexed, restricts sensitive/binary/>1 MB files).
- `POST /findings/{finding_id}/triage` — Transactional triage update (`open|acknowledged|dismissed|accepted_risk|resolved`) requiring `reason` for `dismissed`/`accepted_risk`, optimistic locking via `expected_version` (`409` on conflict).
- `GET /findings/{finding_id}/triage-history` — Immutable history of triage status transitions.
- `GET /audits/{base_audit_id}/compare/{target_audit_id}` — Fingerprint-based comparison (`newly_detected`, `recurring`, `not_detected` + uncertainties including cross-project warning).
- `GET /audits/{audit_id}/reports/json` & `GET /audits/{audit_id}/reports/html` — Downloadable reports (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, HTML-escaped + strict CSP header).

## Patch Generation Engine Endpoints (Phase 7, Protected)

- `POST /findings/{finding_id}/patches` (`202`) — Queue patch generation job (`409` if already active).
- `GET /findings/{finding_id}/patches` — List versioned patches for a finding.
- `GET /patch-jobs/{job_id}`, `/events` (SSE), `/cancel`, `/retry` — Track, stream, cancel, and retry patch jobs.
- `GET /patches/{patch_id}`, `/files`, `/diff`, `/impact`, `/download` (`.patch` attachment with `nosniff`).
- `POST /patches/{patch_id}/review` — Record human `approved|rejected` review metadata (never modifies repo or resolves finding).
- `POST /patches/{patch_id}/regenerate` (`202`) — Queue a new patch version referencing the prior version.

## Sandbox Fix Verification Endpoints (Phase 8, Protected)

- `GET /sandbox/capabilities` — Reports available isolation modes (`untrusted_repository` vs. `trusted_fixture`) and default resource limits.
- `POST /patches/{patch_id}/verifications` (`202`) — Requires explicit `authorized: true` (`422` otherwise); returns `409` if already active.
- `GET /patches/{patch_id}/verifications` — List verification history for a patch.
- `GET /verifications/{verification_id}`, `/events` (SSE), `/tests`, `/comparison`, `/logs`, `/artifacts`, `/cancel`, `/retry`.
