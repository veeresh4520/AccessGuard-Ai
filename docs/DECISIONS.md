# Technical Decisions & Trade-offs (Phase 0)

## 1. HttpOnly Cookie for JWT Storage (Instead of `localStorage`)
- **Decision:** Store JWT access tokens in an `HttpOnly`, `SameSite=Lax` cookie (with `Secure=true` enforced in production). Keep `Authorization: Bearer` header fallback for Swagger/API testing.
- **Alternative:** Store JWT in browser `localStorage`.
- **Trade-off:** `localStorage` is vulnerable to any XSS script reading tokens directly. HttpOnly cookies hide the token from JavaScript, while `SameSite=Lax` protects against common CSRF cases. In production, cross-origin cookies require HTTPS + proper CORS/domain configuration.

## 2. No Refresh Token Rotation Yet (Phase 0)
- **Decision:** Single short-lived access token (default 30 min) for Phase 0.
- **Trade-off:** Simpler foundation to understand and test. Users must re-authenticate after expiry. Refresh token rotation + server-side revocation list can be added in a later hardening pass.

## 3. Redis Metadata Key for Celery Task Ownership
- **Decision:** Write `accessguard:task_meta:{task_id}` (containing `owner_id`) to Redis *before* dispatching `apply_async`.
- **Why:** Celery's default `AsyncResult` stores only task state and return value—not *who* submitted the task. Storing owner metadata first prevents both IDOR (users reading each other's tasks) and race conditions with very fast workers.

## 4. Private Docker Network for PostgreSQL & Redis
- **Decision:** Do not publish `5432` or `6379` in `docker-compose.yml`.
- **Why:** Minimizes accidental exposure on shared Wi-Fi or cloud hosts. Services talk over `accessguard_net` by service name (`postgres`, `redis`).

## 5. Modular Monolith + Separate Celery Worker
- **Decision:** One FastAPI codebase with clean layers (`api` -> `services` -> `repositories` -> `models`) and a separate Celery worker container using the same image.
- **Alternative:** Separate microservices per feature.
- **Trade-off:** Far easier to develop, debug, and deploy for a solo/student project while still isolating slow background work from HTTP request handling.

## 6. Warm Cream + Deep Navy + Forest Green Design System (Phase 1.1)
- **Decision:** Replaced the initial dark-purple theme (`#0B0F19` / `#8B5CF6`) with a warm cream (`#FCFCF6`), crisp white card (`#FFFFFF`), secondary surface (`#F0F2E9`), deep navy text (`#001E2B`), and forest green accent (`#00684A`) system paired with `Anton` (hero display only), `Plus Jakarta Sans` (UI), and `JetBrains Mono` (code).
- **Why:** Better long-session readability, stronger editorial hierarchy on the landing page, and centralized CSS/Tailwind tokens so future phases stay visually consistent without hardcoded colors.
