# Testing Report

## Project-scoped workspace and chat verification (2026-12-28)

- Backend lint passed; full backend suite: **109 passed**, one upstream deprecation warning.
- Frontend typecheck and lint passed; frontend suite: **11 passed**. Tests cover project/snapshot switching and restoration, and the versioned chat endpoint with LLM mode enabled.
- A synthetic prompt to the configured Gemini model returned a non-empty response. This check did not send repository code. The running backend reports Gemini configured with cloud transfer enabled; actual project chat sends selected snapshot evidence when LLM mode is used.
- Docker Compose rebuilt and started the stack. A complete browser-driven import → audit → chat flow was not performed in this verification.

## Current Verification (2026-12-28)

Environment: Windows 11, Python 3.12.10, Node.js v24.14.1, npm 11.18.0, Docker Desktop 29.10.1, Docker Compose v5.8.1.

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend lint | `ruff check app tests` | **Passed** | No lint violations. |
| Backend unit and API suite | `pytest -q --no-header` | **Passed** | **108 passed**, 1 upstream Starlette deprecation warning, 41.71s. |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `tsc --noEmit` exited 0. |
| Frontend lint | `npm run lint` | **Passed** | No lint violations; Next.js reports its `next lint` deprecation notice. |
| Frontend unit suite | `npm test` | **Passed** | **5 files, 9 tests passed**, no React `act(...)` warning. |
| Frontend production build | `npm run build` | **Passed** | **18 routes** compiled, including offline font assets. |
| Docker Compose configuration | `docker compose config --quiet` | **Passed** | Valid configuration. |
| Docker Compose runtime | `docker compose up --build --detach --wait` | **Passed** | PostgreSQL, Redis, backend, Celery worker, and frontend started; service health checks completed. |
| Database migration | `docker compose exec -T backend alembic current` | **Passed** | `0013_phase13_github_integration (head)`. |
| Live health endpoints | HTTP GET backend health/ready and frontend root | **Passed** | Backend `200`, ready with database and Redis true, frontend `200`. |
| Production dependency audit | `npm audit --omit=dev --json` | **Action required** | 2 high and 2 moderate advisories; no non-breaking automated fix. See `KNOWN_ISSUES.md`. |

## Historical Results

### Phase 0 & Phase 0.1 — Live Docker Verification

Date: 2026-12-24  
Environment: Windows 11, Python 3.12.10, Node.js v24.14.1, npm 11.18.0, **Docker Desktop 29.10.1**, **Docker Compose v5.8.1**.

## Summary Results Table

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Docker Connectivity | `docker info` & `docker compose version` | **Passed** | Server `29.10.1`, Compose `v5.8.1` |
| Next.js Security Patch | Upgraded `next` & `eslint-config-next` to `15.5.31` | **Passed** | CVE-2025-66478 warning gone |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `tsc --noEmit` exited 0 |
| Frontend Lint | `npm run lint` | **Passed** | No ESLint warnings or errors |
| Frontend Unit Tests | `npm test` (Vitest) | **Passed** | **3 files, 7 passed**, 0 failed |
| Frontend Production Build | `npm run build` (`next@15.5.31`) | **Passed** | 7/7 static pages compiled |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Backend Unit & API Tests | `pytest -v` | **Passed** | **30 passed**, 0 failed |
| Docker Compose Stack | `docker compose up --build -d --wait` | **Passed** | All 5 services running; `postgres`, `redis`, `backend`, `celery_worker` all **healthy** |
| Alembic Live Migration | `docker compose exec -T backend alembic current` | **Passed** | `0001_initial_users_projects (head)` |
| Frontend Live Routes | HTTP GET `/`, `/login`, `/register`, `/dashboard` | **Passed** | All returned `200 OK` |
| System Status Live | `GET /api/v1/system/status` | **Passed** | `healthy`: `api`, `database`, `redis`, `celery_worker` all `up` (no secrets leaked) |
| Live Auth + HttpOnly Cookie | Register, Login, `/auth/me` | **Passed** | Cookie set, no `password_hash` exposed |
| Live Project Ownership | Create/List User 1; User 2 GET project | **Passed** | User 1 `201/200`; User 2 `403` |
| Live Redis TTL | `SETEX 2`, `GET`, sleep 3s, `GET` | **Passed** | `hello` before expiry, empty after expiry |
| Live Celery Success Task | `POST /api/v1/tasks/demo` (`simulate_failure: false`) | **Passed** | Real states: `queued → running → completed` |
| Live Celery Failure Task | `POST /api/v1/tasks/demo` (`simulate_failure: true`) | **Passed** | Real terminal state: `failed` |
| Live Celery Task Ownership | User 2 GET User 1's `task_id` | **Passed** | `403 Forbidden` |
| Failure Test: Worker Down | `docker compose stop celery_worker` | **Passed** | `/system/status` → `200 degraded`, `celery_worker: down` |
| Failure Test: Redis Down | `docker compose stop redis` | **Passed** | `/ready` → `503` (`database: true, redis: false`) |
| Failure Test: Postgres Down | `docker compose stop postgres` | **Passed** | `/ready` → `503` (`database: false, redis: true`) |
| DB Restart Persistence | `SELECT count(*) FROM projects` before & after restart | **Passed** | `1` before, `1` after |
| Test Data Cleanup | `DELETE FROM users WHERE email LIKE 'int%@example.com'` | **Passed** | `DELETE 2` (cascaded test project) |

## Phase 14 Results — Production Hardening, Observability & CI/CD (2026-12-27)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Full Backend Suite | `pytest -q --no-header` | **Passed** | **108 passed, 1 warning** (`57.94s`) |
| Docker Compose (Dev & Prod Merge) | `docker compose config --quiet` (both) | **Passed** | `DEV_COMPOSE_OK` & `PROD_MERGE_OK` (`ports: !reset []`) |
| Independent Review | `reviewer` subagent (read-only) | **Passed** | **APPROVED** (1 High, 6 Medium fixed & verified) |
| Live GitHub App Integration | Deferred per user request | **Deferred** | External write flags remain `false` |
| Public Deployment | Intentionally paused | **Not Run** | Awaiting explicit user approval |

## Phase 13 Results — GitHub App Integration & Automated PR Review (2026-12-27)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Full Backend Suite | `pytest -q` (101 existing + 4 Phase 13 post-fix) | **Passed** | **105 / 105 passing** (`test_phase13_github.py`: `4 passed in 2.77s`) |
| Live Alembic `0013` Migration | `alembic upgrade head` on Docker Postgres | **Passed** | `0013_phase13_github_integration (head)` |
| Frontend Checks | `typecheck` + `lint` + `vitest` | **Passed** | 0 errors, **5 files, 9 passed** |
| Independent Review | `reviewer` subagent (read-only) | **Passed** | **APPROVED** (1 High, 2 Medium, 3 Low fixed & verified) |
| Live GitHub App / Webhook Delivery | Env check | **Pending** | No `GITHUB_*` credentials configured (safe fail-closed defaults) |

## Phase 12.1 Integration Validation Results (2026-12-27)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Docker Compose Services | `docker info` & `GET /api/v1/system/status` | **Passed** | Docker `29.10.1`; `api`, `database` (`489.51ms`), `redis` (`7.66ms`), `celery_worker` (`1 worker`) all **up** |
| Live Alembic `0012` Migration | `alembic upgrade head` on Docker Postgres | **Passed** | `0012_phase12_repository_chat (head)` (56 tables live) |
| Partial Unique Index Verified | `pg_indexes` on `chat_messages` | **Passed** | `uq_chat_msg_asst_idem` present live on PostgreSQL |
| Live Gemini 3-Turn Chat Eval | `gemini-3.5-flash-lite` via `GeminiProvider` + `build_chat_graph` | **Passed** | Q1: `symbol_search`, `216` tok, `1962.5ms`, `1/1` valid · Q2: `architecture_service`, `231` tok, `1668.5ms`, `2/2` valid · Q3: `impact_traversal`, `247` tok, `1669.8ms`, `3/3` valid (honest abstention) |
| Clean Frontend Production Build | Removed `.next` + `npm run build` | **Passed** | Exit 0, **18 / 18 routes** compiled (incl. `/chat`) |
| SSE Token Streaming / Cancel / Reconnect | Runtime check | **Not Implemented** | Phase 12 currently returns synchronous grounded responses (documented limitation) |
| Root `.env` `LLM_MODEL` Placeholder | Sanitized env check | **Reminder** | Still `<active-free-flash-model-id>`; live eval explicitly passed `gemini-3.5-flash-lite` |

## Phase 12 Results — Repository AI Chat & Agentic RAG (2026-12-27)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Full Backend Suite | `pytest -q` (97 existing + 4 Phase 12 post-fix) | **Passed** | **101 / 101 passing** (`test_phase12_repository_chat.py`: `4 passed in 4.41s`) |
| Frontend TypeScript | `npm run typecheck` | **Passed** | 0 errors |
| Frontend ESLint | `npm run lint` | **Passed** | No ESLint warnings or errors |
| Frontend Unit Tests | `npm test` (Vitest) | **Passed** | **5 files, 9 passed** |
| Frontend Clean Build | Removed stale `.next` + `npm run build` | **Passed** | **18 / 18 pages compiled** (finalizing traces) |
| Independent Review | `reviewer` subagent (read-only) | **Passed** | **APPROVED** (4/4 findings fixed & verified: 2 Medium, 2 Low) |
| Live Alembic `0012` Migration | Docker Desktop daemon check | **Pending** | Docker Desktop stopped during Phase 12 session |

## Phase 11 Results — Architecture Visualization & Dependency Intelligence (2026-12-26)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Full Backend Suite | `pytest -q --no-header` | **Passed** | **97 passed, 1 warning** (`21.95s`) |
| Live Alembic Migration | `alembic upgrade head` on Docker Postgres | **Passed** | `0011_phase11_architecture (head)` |
| Phase 11 Benchmark | 500-node / 499-edge metrics, SCC, cycles, topo sort | **Passed** | `< 2000ms` budget |
| Mermaid Security | `<script>` / quote / bracket / pipe sanitization | **Passed** | Clean sanitized `flowchart LR` |
| Independent Review | `reviewer` subagent (read-only) | **Passed** | **APPROVED** (2 Medium + 2 targeted Low fixed & verified) |

## Phase 10 Results — UI/UX & Accessibility Auditing (2026-12-26)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Full Backend Suite | `pytest -q --no-header` | **Passed** | **91 passed, 1 warning** (`27.28s`) |
| Phase 10 Suite (post-fix) | `pytest tests/test_phase10_frontend_audit.py -q` | **Passed** | **5 / 5 passed** (`1.34s`) |
| Live Alembic Migration | `alembic upgrade head` on Docker Postgres | **Passed** | `0010_phase10_frontend_audit (head)` |
| Frontend Build & Checks | `typecheck` + `lint` + `vitest` + `next build` | **Passed** | 0 errors, 18/18 pages compiled |
| Independent Review | `reviewer` subagent (read-only) | **Passed** | **APPROVED** (7/7 findings fixed & verified: 4 Medium, 3 Low) |
| Python Playwright / axe-core | Capability check | **Not Installed** | Honestly reported `false`; deterministic static HTML/DOM scanner active |
| Visual AI Screenshot Transfer | Capability & policy gate | **Disabled** | Requires vision-capable model + explicit `allow_external_screenshot_transfer=true` |
| `UNTRUSTED_REPOSITORY` Mode | Policy check | **Fail-Closed** | Disabled (`execution_unavailable`); no gVisor/microVM present |

## Phase 9 Results — Real-World Failure Simulation & Chaos Engineering (2026-12-26)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Full Backend Suite | `pytest -q --no-header` | **Passed** | **86 passed, 1 warning** (`19.58s`) |
| Live Alembic Migration | `alembic upgrade head` on Docker Postgres | **Passed** | `0009_phase9_simulations (head)` |
| Chaos Fixture Suite | `test_phase9_simulations.py` | **Passed** | **6 / 6 passed** (13 real asyncio vulnerable & resilient fixtures + security & ownership checks) |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `tsc --noEmit` exited 0 |
| Frontend ESLint | `npm run lint` | **Passed** | No ESLint warnings or errors |
| Frontend Unit Tests | `npm test` (Vitest) | **Passed** | **5 files, 9 passed** |
| Frontend Production Build | `npm run build` | **Passed** | **18/18 routes** compiled (including `/simulations`) |
| Independent Review | `reviewer` subagent (read-only) | **Passed** | **APPROVED** (6/6 findings fixed & verified: 3 Medium, 3 Low) |
| `UNTRUSTED_REPOSITORY` Mode | Policy check | **Fail-Closed** | Disabled (`execution_unavailable`); no gVisor/microVM present |
| Toxiproxy / WireMock | Host capability probe | **Not Installed** | Reported honestly as `unavailable`; in-process controlled fixtures used |

## Phase 8.1 Results — Verification Engine Integration & Reliability (2026-12-26)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Flaky Test Root-Cause Fix | `test_full_langgraph_audit_validates_rejects_and_isolates` | **Passed** | **20 / 20 passed** (isolated from Redis DNS + `llm_tpm_limit=50000` test override; production `8000` preserved) |
| Critic Failure Status Regression | `test_critic_failure_marks_audit_partial` | **Passed** | Verified `audit.status == "partial"` when Critic fails |
| Full Backend Suite (3× Stability) | `pytest -q --no-header` × 3 | **Passed** | **3 / 3 passed** (`80 passed, 1 warning` each: `19.17s`, `18.12s`, `17.71s`) |
| Live `TRUSTED_FIXTURE` Docker Runs | `accessguard-sandbox:latest` (hardened flags) | **Passed** | **7 / 7 fixtures** produced expected deterministic verdicts (`openjdk-21` & `node-20`) |
| Live Sandbox Security Probes | Non-root, read-only FS, clean env, no net, timeout | **Passed** | **5 / 5 probes passed** (`0 65534`, `BLOCKED`, `CLEAN_ENV`, `NET_BLOCKED`, `KILLED 3027.4ms`) |
| Control-Plane Socket Check | `accessguard-backend` `/var/run/docker.sock` | **Passed** | `NOT_MOUNTED` |
| `UNTRUSTED_REPOSITORY` Isolation | Runtime check (`runc`, `containerd`, `nvidia`) | **Fail-Closed** | Disabled (`execution_unavailable`); no gVisor/microVM present |
| Independent Fix Review | `reviewer` subagent (read-only) | **Passed** | **APPROVED** (0 Critical/High/Medium) |
| Interactive Playwright Verify-Fix Click | Re-scripted browser Verify-Fix E2E | **Not Run** | Phase 7.1 Playwright verified landing, login, dashboard, issues & fixes (8 screenshots) |

## Phase 8 Results — Sandbox Execution & Automated Fix Verification (2026-12-26)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests migrations/versions/0008_phase8_verification.py` | **Passed** | `All checks passed!` |
| Backend Phase 8 Tests | `pytest tests/test_phase8_verification.py -q` | **Passed** | **5 passed** (policy fail-closed, Docker flags, XXE block, parsers, comparator verdicts, ANSI sanitization, 403 isolation) |
| Full Backend Suite | `pytest -q` (79 tests) | **78 passed / 1 flaky** | All 5 Phase 8 tests + 73 prior tests passed; `test_full_langgraph_audit_validates_rejects_and_isolates` intermittently saw `rejected_findings=0` inside the combined run |
| Alembic Live Migration `0008` | `docker compose exec -T backend alembic current` | **Passed** | `0008_phase8_verification (head)` |
| Frontend Vitest (post `e2e/` exclude fix) | `npm test` | **Passed** | **5 files, 9 passed**, 0 failed |
| Independent Code Review | `reviewer` subagent (2 passes) | **Passed** | **REVIEW PASSED — APPROVED** (1 High, 3 Medium, 2 Low fixed; `trusted_fixture` restriction & `defusedxml` noted for future execution wiring) |
| Untrusted Sandbox Execution | `docker info --format '{{json .Runtimes}}'` | **Unavailable (Expected)** | No gVisor (`runsc`) or microVM runtime present; `untrusted_repository` fails closed with `execution_unavailable` |

## Phase 7.1 Results — Live Gemini Integration Validation (2026-12-26)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Full Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Full Backend Regression Suite | `pytest -q` | **Passed** | **74 passed, 1 warning**, 0 failed (`55.21s`). Warning is upstream Starlette `DeprecationWarning` (`anyio.abc.BlockingPortal` in `starlette/testclient.py:40`). |
| Live Gemini Connectivity (`ListModels` + JSON mode) | `GeminiProvider` (`gemini-3.5-flash-lite`) | **Passed** | `HTTP 200`, `parsed={'ok': True}`, `19` measured tokens, `1070.14ms` |
| Failure Tests (`invalid_api_key`, `malformed_json`, `stale_hash`) | `verify_phase7_1_live.py` | **Passed** | `LLMAuthError`, `LLMInvalidOutputError`, deterministic hash mismatch rejection |
| Live AI Patch #1 (`src/BankAccount.java`) | Real Gemini `gemini-3.5-flash-lite` + LangGraph + PostgreSQL | **Passed** | `ready_for_review`, `git apply --check: passed`, Critic `accepted`, `+6/-0`, `revs=1`, `1993` tokens, `7589.5ms`, `runtime=not_executed` |
| Live AI Patch #2 (`src/userFormat.ts`) | Real Gemini `gemini-3.5-flash-lite` + LangGraph + PostgreSQL | **Passed** | `ready_for_review`, `git apply --check: passed`, Critic `accepted`, `+1/-1`, `revs=1`, `1986` tokens, `4410.6ms`, `runtime=not_executed` |
| Playwright Browser E2E & Screenshots | `npx playwright test` (Chromium `1280×800` & `390×844`) | **Passed** | **2 passed (`11.2s`)**, 0 unexpected console errors; 8 screenshots saved under `frontend/e2e/screenshots/` (`landing`, `dashboard`, `issues`, `fixes` × desktop/mobile); synthetic users cleaned (`DELETE 2`). *Scope note:* Interactive Generate Fix/approve/reject button clicks on a real uploaded repo were verified at the backend/API level rather than scripted in Playwright. |
| 6-Fixture Live Gemini Eval (per-agent trace) | `verify_phase7_1_6fixtures.py` (`gemini-3.5-flash-lite`) | **Passed (4/6 burst; 5/6 distinct across runs)** | `userFormat.ts` (`1992` tok, `12.98s`, `revs=2`), `pagination.ts` (`2180` tok, `12.13s`), `userQuery.js` (`1855` tok, `11.33s`), `FileReaderUtil.java` (`1876` tok, `6.27s`) all reached `ready_for_review` + `git apply --check: passed` + Critic `accepted` with explicit `patch_planner` → `patch_generator` → `patch_critic` calls logged. `BankAccount.java` (passed in prior 2-fixture run) and `OrderController.java` returned `insufficient_context` cleanly during the burst (`calls=[]`). Total burst: `7,903` measured tokens, `45.0s`. |
| Local Ollama from Docker | `GET http://host.docker.internal:11434/api/tags` | **Unverified / Blocked** | Optional local provider; Ollama server was not listening during validation (`ConnectError`). |

### Bugs Discovered & Fixed in Phase 7.1
1. **`gemini_provider.py` HTTP `400` API key mapping:** Google Gemini returns HTTP `400` (`API_KEY_INVALID`) rather than `401`/`403` for invalid keys → mapped cleanly to `LLMAuthError`.
2. **`patches/schemas.py` & `patch_planner/v1.md` boolean `uncertainty`:** `gemini-3.5-flash-lite` returned `"uncertainty": false` instead of a string, causing Pydantic validation to fall back to `insufficient_context`. Added `@field_validator("uncertainty", mode="before")` coercion and clarified the prompt schema.
3. **User `.env` placeholder:** Root `.env` had `LLM_MODEL=<active-free-flash-model-id>` — user should set `LLM_MODEL=gemini-3.5-flash-lite` and restart `backend` + `celery_worker`.

## Phase 7 Results — AI-Powered Patch Generation Engine (2026-12-26)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests migrations/versions/0007_phase7_patch_engine.py` | **Passed** | `All checks passed!` |
| Backend Phase 5 + 7 Tests | `pytest tests/test_multi_agent_audit.py tests/test_phase7_patches.py -q` | **Passed** | **6 passed, 1 warning**, 0 failed (`36.85s`) |
| Alembic Live Migrations `0006` + `0007` | `docker compose exec -T backend alembic current` | **Passed** | `0007_phase7_patch_engine (head)` |
| Frontend TypeScript / Lint / Vitest / Build | `typecheck`, `lint`, `vitest`, `next build` | **Passed** | `tsc` 0 errors, ESLint clean, **5 files / 9 passed**, **18/18 routes** compiled |
| Independent Code Review | `reviewer` subagent (2 passes) | **Passed** | **REVIEW PASSED — APPROVED** (1 High, 4 Medium, 5 Low all fixed & verified) |
| Live LLM Patch Evaluation (Gemini/Groq/Ollama) | Requires active LLM provider | **Not Run** | Default `LLM_PROVIDER=disabled`; deterministic fallback works for findings carrying `suggested_code` |
| Playwright Browser Screenshots | Browser E2E on `PatchReviewPanel` | **Not Run** | Playwright not installed |

## Phase 6 Results — Audit Dashboard & Findings Intelligence (2026-12-26)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests migrations/versions/0006_phase6_triage_reports.py` | **Passed** | `All checks passed!` |
| Backend Unit & Regression Tests | `pytest -q` | **Passed** | **72 passed, 1 warning**, 0 failed (`55.36s`) |
| 1,000-Finding Perf Smoke Test | `test_1000_findings_aggregation_and_pagination_performance` | **Passed** | Aggregated 1,002 rows & paginated top 25 critical rows (201 total) well under 2s on SQLite |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `tsc --noEmit` exited 0 |
| Frontend Lint / Vitest / Build | `lint`, `vitest`, `next build` | **Passed** | ESLint clean, **5 files, 9 passed**, **18/18 routes** compiled |
| Independent Code Review | `reviewer` subagent (2 passes) | **Passed** | **REVIEW PASSED — APPROVED** (3 Medium + Low CSP/dead-const fixes verified) |
| Live Docker Migration `0006` & E2E | `docker compose exec backend alembic upgrade head` | **Blocked** | Docker Desktop daemon not running at verification time (`npipe:////./pipe/dockerDesktopLinuxEngine`) |
| Playwright Browser Screenshots | Browser E2E on `AuditDashboardPanel` | **Not Run** | Playwright not installed; Docker Desktop offline |

## Phase 5 Results — Multi-Agent AI & Error Detection Engine (2026-12-25)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests migrations/versions/0005_multi_agent_audits.py` | **Passed** | `All checks passed!` |
| Backend Unit & Regression Tests | `pytest -q` | **Passed** | **68 passed, 1 warning**, 0 failed (49.57s) |
| Alembic Live Migration `0005` | `docker compose exec -T backend alembic current` | **Passed** | `0005_multi_agent_audits (head)` |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `tsc --noEmit` exited 0 |
| Frontend Lint / Vitest / Build | `lint`, `vitest`, `next build` | **Passed** | ESLint clean, **5 files, 9 passed**, **18/18 routes** compiled |
| Independent Code Review | `reviewer` subagent (3 passes) | **Passed** | **REVIEW PASSED — APPROVED** (3 High, 4 Medium, 2 Low + `FindingEvidence` retry fix verified; Low #9 partial unique index noted) |
| Live Docker Phase 5 E2E | ZIP → Audit (`builtin` + LangGraph + Critic) → Retry → `403` | **Passed** | `4` findings (secret redacted, SQLi, balance check, empty catch); `semgrep`/`gitleaks`/`osv_scanner` honestly `unavailable`; retry dedup `4`→`4`; all 6 cross-user probes `403`; cleanup `DELETE 2` |
| Live Cloud LLM Integration (Gemini/Groq) | Requires API keys + `LLM_ALLOW_CLOUD_CODE_TRANSFER=true` | **Blocked** | Not configured (free-first, privacy-first default `LLM_PROVIDER=disabled`) |
| Live Local Ollama (`qwen2.5:3b`) | `ollama list` detected `qwen2.5:3b` & `llama3.2:1b` | **Not Run** | Verified model availability; container `.env` defaults to `LLM_PROVIDER=disabled` |
| Playwright Browser Screenshots | Browser E2E on `AuditPanel` | **Not Run** | Playwright not installed; port `3000` held by local dev server |

## Phase 4 Results — Codebase RAG & Knowledge Retrieval Engine (2026-12-25)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Backend Unit & API Tests | `pytest -q` | **Passed** | **56 passed, 1 warning**, 0 failed (16.44s) |
| Alembic Live Migration `0004` | `docker compose exec -T backend alembic current` | **Passed** | `0004_rag_pgvector (head)` |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `tsc --noEmit` exited 0 |
| Frontend Lint | `npm run lint` | **Passed** | No ESLint warnings or errors |
| Frontend Unit Tests | `npm test` (Vitest) | **Passed** | **5 files, 9 passed**, 0 failed |
| Frontend Production Build | `npm run build` (`next@15.5.31`) | **Passed** | **18/18 routes** compiled cleanly |
| Independent Code Review | `reviewer` subagent (2 passes) | **Passed** | **REVIEW PASSED — Approved** (2 High, 3 Medium, 4 Low + `min_similarity` follow-up all fixed) |
| Live Docker Phase 4 E2E | ZIP → Ingest → Intel → Index #1/#2 → `pgvector`/FTS/RRF/Graph → `403` | **Passed** | Run #1: `7` generated / `0` reused (`111.3ms`); Run #2: `0` generated / `7` reused (`75.8ms`); `semantic`/`keyword`/`hybrid` `67.8–68.3ms`; `CONTEXT[graph=True]` `78.6ms` (`5` items, `202/1500` tokens); missing query `insufficient_context=True` (`0` items); all 6 cross-user probes `403`; cleanup `DELETE 4` |
| Smoke Eval (3-query synthetic sample) | `verify_phase4.py` | **Passed** | `Recall@1=1.00`, `Recall@3=1.00`, `MRR=1.00` (small 4-file smoke repo only — not a general benchmark) |
| Live Browser Screenshots / Playwright | Browser E2E on `KnowledgePanel` | **Not Run** | Playwright not installed; host port `3000` held by local dev server |

### Bugs Discovered & Fixed in Phase 4
1. **Live `pgvector` noise on nonexistent queries (`search.py`):** Query `"nonexistent_xyzzy_qwert_999"` returned 5 noise chunks (`sim` `-0.062`..`0.0375` vs. `0.114`..`0.7305` for real hits), so `insufficient_context` was `False`. Fixed by adding `min_similarity: float = 0.08` to both PostgreSQL `pgvector` and SQLite fallback paths.
2. **All 9 initial reviewer findings resolved:** Atomic swap instead of delete-before-rebuild (`knowledge_tasks.py`), `409 Conflict` active-job guard (`knowledge.py`), cancellation checks during embedding/swap/commit, `embedding_model_version` filter on search & status, `len(vectors) != len(inputs)` guard (`embeddings.py`), escaped SQL `LIKE` wildcards (`search.py`), `math.isfinite` guard on vector literal (`search.py`), sanitized `embedding_batch_failed` partial-error metadata, and frontend `cancellation_requested` polling + state reset on `snapshotId` change (`knowledge-panel.tsx`).

## Phase 3 Results — Repository Intelligence Engine (2026-12-25)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Backend Unit & API Tests | `pytest -q` | **Passed** | **54 passed**, 0 failed (15.31s) |
| Alembic Live Migration `0003` | `alembic current` (live Postgres) | **Passed** | `0003_intelligence_engine (head)` |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `TSC_EXIT=0` |
| Frontend Lint / Vitest / Build | `lint`, `vitest`, `next build` | **Passed** | ESLint clean, **5 files, 9 passed**, **18/18 routes** built |
| Independent Code Review | `reviewer` subagent | **Passed** | **REVIEW PASSED (Approved)** (1 High, 4 Medium, 2 Low fixed) |
| Live Docker Phase 3 E2E | ZIP → Celery → Tree-sitter → NetworkX → APIs | **Passed** | `parsed=3`, `symbols=7`, `endpoints=2` (`GET /api/students/{id}` Spring Boot & `GET /api/orders` Next.js), `edges=4`, cross-user `403` |

### Bugs Discovered & Fixed in Phase 3
1. **Missing `source_file_id` on `ApiEndpointDTO`** (`frontend/types/intelligence.ts`) caught by both reviewer and `tsc` → added.
2. **Dead code dropping nested Java types** (`java_adapter.py`) → refactored to `_handle_type_decl` + AST-based `implements`.
3. **Cancellation ignored by running intelligence jobs** (`intelligence_tasks.py`) → added `_is_cancelled` checks in loop and before Pass 2.
4. **Next.js arrow-function route handlers missed** (`js_ts_adapter.py`) → added detection for top-level `export const GET = async () => ...`.
5. **Stale polling timer on snapshot switch** (`intelligence-panel.tsx`, `[projectId]/page.tsx`) → cleared timer on cleanup + `key={activeSnap.id}`.
6. **Pre-read size check & same-file Express handler resolution** (`intelligence_tasks.py`).
7. **Java class byte-span assertion:** Tree-sitter includes class annotations (`@RestController\r\n...`), updated test assertion to verify exact behavior.

## Phase 2 Results — Repository Ingestion Engine (2026-12-25)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Backend Unit & API Tests | `pytest -q` | **Passed** | **49 passed**, 0 failed |
| Alembic Migration `0002` | `alembic current` (live Postgres) | **Passed** | `0002_ingestion_snapshots_files (head)` |
| Frontend TypeScript / Lint / Vitest | `typecheck`, `lint`, `vitest` | **Passed** | `tsc` 0, ESLint clean, **5 files, 9 passed** |
| Frontend Clean Build | Cleared `.next` & `npm run build` | **Passed** | **18/18 routes** compiled cleanly |
| Independent Security Review | `reviewer` subagent | **Passed** | **REVIEW PASSED** (2 High, 5 Medium, 3 Low fixed & verified) |
| Live Docker ZIP Ingestion | Real Celery worker + shared volume | **Passed** | Snapshot created, `Next.js`/`React`/`Node.js` detected, `.env` blocked, User 2 `403` |
| Live Docker GitHub Clone | `octocat/Hello-World` via Celery worker | **Passed** | `completed`, `sha=7fd1a60b01f91b314f59955a4e4d4e80d8edf11d`, `branch=master` |
| Live Docker Frontend Container | `docker compose up` port `3000` | **Blocked** | Host port `3000` already in use by local dev server (left untouched) |

### Real Bugs Discovered & Fixed in Phase 2
1. **`python-multipart` missing in local `.venv`:** Added `python-multipart==0.0.20` to `backend/requirements.txt` and installed locally.
2. **Git protocol config bug caught by live clone:** `fatal: unknown value for config 'protocol.allow': https` → replaced with `-c protocol.allow=never -c protocol.https.allow=always` in `backend/app/ingestion/github_cloner.py`.
3. **Reviewer security fixes:** Atomic conditional job claim (`UPDATE ... WHERE status='queued'`), orphan snapshot cleanup on commit failure, secret scanning across excluded & `.example` files up to 1 MB, blocking previews of excluded files, `too_many_files` / `repo_too_large` errors, UUID flatten temp dir, `SoftTimeLimitExceeded` handling, `package.json` size guard, `source_ref` truncation, and polling timer dedup.

## Phase 1.1 Results — Warm Cream & Green Design System (2026-12-25)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Leftover dark-purple token scan | `Select-String` | **Passed** | Only 2 hits found in `preview-data.ts` (SQL chart color & contrast text) — both updated |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `tsc --noEmit` exited 0 |
| Frontend Lint | `npm run lint` | **Passed** | No ESLint warnings or errors |
| Frontend Unit Tests | `npm test` (Vitest) | **Passed** | **5 files, 9 passed**, 0 failed (10.67s) |
| Frontend Clean Build | Removed stale `.next` & `npm run build` | **Passed** | **18/18 routes** compiled cleanly (27.0s) |
| Live Browser Screenshots & `axe-core` | Playwright against running stack | **Blocked** | Docker Desktop daemon not running / Playwright not installed |

*Note:* Initial `next build` failed on a stale `.next` cache (`Invariant: no direct app page entry found for /_not-found`). Deleting `.next` and rebuilding resolved it cleanly.

## Phase 1 Results (2026-12-25)

| Check / Suite | Command / Method | Status | Result |
| :--- | :--- | :--- | :--- |
| Backend Regression Lint | `ruff check app tests` | **Passed** | `All checks passed!` |
| Backend Regression Tests | `pytest -q` | **Passed** | **30 passed**, 0 failed (7.79s) |
| Docker Compose Config | `docker compose config --quiet` | **Passed** | `COMPOSE_CONFIG_OK` |
| Frontend TypeScript | `npm run typecheck` | **Passed** | `tsc --noEmit` exited 0 |
| Frontend Lint | `npm run lint` | **Passed** | No ESLint warnings or errors |
| Frontend Unit Tests | `npm test` (Vitest) | **Passed** | **5 files, 9 passed**, 0 failed (6.70s) |
| Frontend Production Build | `npm run build` (`next@15.5.31`) | **Passed** | **18/18 routes** compiled cleanly |
| Independent Code Review | `reviewer` subagent | **Passed** | **PHASE 1 APPROVED** (0 Critical, 0 High; 3 Medium & 3 Low fixed) |
| Live Docker Runtime & Playwright Screenshots / axe-core | Start containers + browser E2E | **Blocked** | Docker Desktop daemon not running on 2026-12-25 |

### Phase 1 Bugs Fixed
1. **`@xyflow/react` TypeScript error (`colorMode` prop):** Removed unsupported `colorMode="dark"` from `/architecture` and `/audit` (dark styling already applied).
2. **Review accessibility & correctness fixes:** `<MotionConfig reducedMotion="user">` on landing page, Escape + `role="dialog"` on mobile drawer, Escape + outside-click close on header menu, `useId()` in `Dialog`, syncing `/fixes?issue=` query param, safe JSON parse handling in `api-client.ts`.

## Bugs Discovered & Fixed in Phase 0.1

1. **`ModuleNotFoundError: No module named 'packaging'` in `celery_worker` container:**
   `kombu`'s Redis transport imported `packaging.version.Version`, which was absent in the minimal Docker image (masked locally by `pytest`). Fixed by pinning `packaging==24.2` in `backend/requirements.txt`.
2. **`kombu.exceptions.VersionMismatch` in `celery_worker` container:**
   `celery==5.4.0` installed an unpinned `kombu` requiring `redis>=6.1.0` while `requirements.txt` pinned `redis==5.2.1`. Fixed by pinning `kombu>=5.3.4,<5.5.0` in `backend/requirements.txt`.
3. **Next.js `15.1.6` Security Advisory (`CVE-2025-66478`):**
   Upgraded both `next` and `eslint-config-next` to `15.5.31` and re-verified typecheck, lint, tests, build, and Docker image rebuild.
