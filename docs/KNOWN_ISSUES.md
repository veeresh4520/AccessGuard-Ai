# Known Issues, Limitations & Blockers

## Current Validation Notes (2026-12-28)

- **Simulation and browser audits:** The UI shows live capability status, but does not yet provide complete project-specific workflows for those features. Execution of untrusted repositories remains disabled until a suitable isolated runtime is available.
- **Architecture display:** Project architecture is fetched from the API and displayed as a bounded node and relationship list; an interactive live graph is not yet implemented.
- **Repository chat:** The configured Gemini provider can generate responses, but project answers depend on available snapshot intelligence and retrieval data. AI requests can send selected repository evidence to Gemini because cloud transfer is enabled in the local configuration.

- **Frontend dependency advisories:** `npm audit --omit=dev` reports 2 high and 2 moderate production-dependency advisories, through Monaco/DOMPurify and Next.js's bundled PostCSS. `npm audit fix --dry-run` has no non-breaking remediation; its available fixes require deliberate major upgrades (including Next.js 16). The full development audit also reports 3 critical advisories through Vitest/Vite and requires a Vitest 5 upgrade. Do not use `npm audit fix --force` without testing a planned upgrade.
- **Tooling deprecations:** `next lint` and Vite's CJS Node API each emit an upstream deprecation notice, but linting, unit tests, and production builds pass. Plan migrations before adopting their next major versions.

1. **Refresh Token Rotation Not Implemented:**
   Phase 0 issues a single short-lived JWT access token (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30`). Users must log in again after expiry.
2. **Original Archive Came From OneDrive:**
   The supplied archive was stored under `OneDrive\Desktop\GenAi`. The working copy is now in the Codex workspace, but avoid keeping `.venv/` and `node_modules/` in a sync folder because file locks and slow installs can occur.
3. **No Rate Limiting or CSRF Double-Submit Token Yet:**
   Authentication endpoints currently rely on `SameSite=Lax` cookies. Add explicit rate limiting (e.g., Redis sliding window) before exposing publicly.
4. **Historical Phase 0 UI Scope:**
   The original Phase 0 dashboard was intentionally limited to System Status, basic Projects CRUD, and the Demo Task runner. This limitation was resolved in later phases; the current UI includes the Phase 1–14 features.
5. **Orphan Container Warning in Docker Compose:**
   `docker compose up` reported an orphan container named `accessguard-ai-service` on 2026-12-28. It was left untouched to avoid destroying unrelated data.

*Resolved in Phase 0.1:*
- Docker Desktop connectivity confirmed (`ServerVersion=29.10.1`, Compose `v5.8.1`).
- Next.js upgraded from `15.1.6` to `15.5.31` (patching CVE-2025-66478).
- Missing `packaging==24.2` and unpinned `kombu` mismatch (`kombu>=5.3.4,<5.5.0`) fixed in `backend/requirements.txt`.


## Phase 12.1 Integration Validation Notes (2026-12-27)
- **Live PostgreSQL & Services Verified:** Docker `29.10.1`, `backend`, `celery_worker`, `postgres` (`0012_phase12_repository_chat`, 56 tables + `uq_chat_msg_asst_idem`), and `redis` are all healthy.
- **Live Gemini Verified (`gemini-3.5-flash-lite`):** 3-turn synthetic evaluation passed (`216`, `231`, `247` tokens; `1.67–1.96s` latency; `100%` valid citations; honest abstention on missing architecture analysis).
- **Root `.env` `LLM_MODEL`:** Still set to placeholder `<active-free-flash-model-id>`. Change to `gemini-3.5-flash-lite` for default live Gemini usage.
- **SSE Token Streaming & Automatic Long-Term Summarization:** Not implemented in the Phase 12 synchronous chat endpoint; documented as a future enhancement.
- **Rewriter Pronoun Heuristic:** Broad `"this"` in `"this repository"` can append `(referring to OrderService)` unnecessarily — harmless in the tested query, worth tightening in a future polish pass.

## Phase 8.1 Notes (2026-12-26)
- **Resolved — Intermittent `test_full_langgraph_audit_validates_rejects_and_isolates` Failure:** Root cause was the 5 LLM calls in `execute_audit_job` summing to `8226` estimated tokens (`> llm_tpm_limit=8000`) within a single UTC minute bucket (`1644 + 1704 + 1617 + 1607 + 1654`), causing the Critic call to hit `LLMRateLimitError` unless retry/DNS latency crossed a `:59 → :00` minute boundary. Fixed by isolating the unit test from Redis DNS timeouts with a test-only `llm_tpm_limit=50000` (production default `8000` preserved) and fixing `node_critic_review` in `app/agents/graph.py` to propagate Critic errors so failed Critic runs mark the audit `partial` instead of `completed`.
- **Untrusted Repository Execution Disabled (Fail-Closed):** Host Docker runtimes are `runc`, `io.containerd.runc.v2`, and `nvidia` — no gVisor (`runsc`) or microVM runtime is installed, so `UNTRUSTED_REPOSITORY` stays disabled and returns `execution_unavailable`.
- **Default `accessguard-sandbox:latest` Entrypoint:** The image's default entrypoint (`/usr/local/bin/verify_patch.sh`) attempts writes outside tmpfs; `TRUSTED_FIXTURE` runs override `--entrypoint /bin/sh` with `--tmpfs /tmp:rw,noexec,nosuid,size=128m` to satisfy `--read-only`.
- **Placeholder `.env` Model Name:** The root `.env` still has `LLM_MODEL=<active-free-flash-model-id>` — set it to `gemini-3.5-flash-lite` for live Gemini runs.
- **Playwright Interactive Verify-Fix E2E:** Playwright verified desktop/mobile landing, login, dashboard, issues, and fixes in Phase 7.1 (8 screenshots). Interactive browser clicking of `Verify Fix` on a live fixture repository was not re-scripted in Phase 8.1.
- **Pre-existing Dead Loop in `MockAuditLLM`:** Reviewer noted an unused `if "False positive" in user_text and fp in user_text: pass` loop in `tests/test_multi_agent_audit.py` (Low, non-blocking).

## Phase 7.1 Notes (2026-12-26)
- **Upstream Starlette Deprecation Warning:** `pytest` emits 1 warning from `starlette/testclient.py:40` (`The anyio.abc.BlockingPortal alias is deprecated, use anyio.from_thread.BlockingPortal instead`). This comes from the pinned `starlette`/`anyio` dependency pair, not AccessGuard application code.
- **Optional Local Ollama Provider:** Ollama is supported by `OllamaProvider`, but live container-to-host integration (`http://host.docker.internal:11434`) remains **unverified** because the local Ollama daemon was not listening during validation.
- **Playwright Scope:** `frontend/e2e/accessguard.spec.ts` verifies `/` landing, real FastAPI user registration + UI `/login`, `/dashboard`, `/issues`, and `/fixes` on desktop and mobile with zero unexpected console errors. Full browser-click testing of live repository import → audit → Generate Fix → approve/reject remains a future E2E expansion.
- **Free-Tier Gemini Burst Behavior:** During the 6-fixture sequential burst, `BankAccount.java` and `OrderController.java` returned `insufficient_context` cleanly (`calls=[]`), likely due to free-tier transient/RPM behavior. No fabricated patches were produced.
