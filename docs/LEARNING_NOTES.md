# Learning Notes (Phase 0)

## Redis vs PostgreSQL
- **PostgreSQL** is a permanent, disk-backed relational database (ACID transactions, foreign keys, unique constraints). We store `users` and `projects` here because losing them would break the app.
- **Redis** is a fast in-memory key-value store. We use it for short-lived health probes, task ownership metadata with a 1-hour TTL, and as the Celery message broker + result backend.

## Why FastAPI + Redis + Celery?
If an HTTP endpoint runs a slow job directly (like auditing a whole repository), the browser waits and times out. Instead:
1. FastAPI validates the request and drops a small JSON job into Redis (`202 Accepted`).
2. A separate **Celery worker** process picks up the job and executes it independently.
3. The browser polls `GET /api/v1/tasks/{task_id}` (and later SSE in Phase 6) to watch the real status change: `queued -> running -> completed` (or `failed`).

## HttpOnly Cookie vs `localStorage`
- JavaScript can read `localStorage` directly — so a single XSS bug lets an attacker steal the user's JWT.
- An `HttpOnly` cookie is automatically sent by the browser on matching requests (`credentials: "include"`) and is **invisible** to `document.cookie` / JavaScript.
