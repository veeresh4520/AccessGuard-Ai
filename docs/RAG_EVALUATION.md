# RAG & Chat Evaluation (Phase 12)

Verified deterministically by `backend/tests/test_phase12_repository_chat.py`:
- **Query Routing:** Impact, architecture, verification, frontend audit, security, and exact symbol queries route to the expected specialized tools.
- **Follow-up Rewriting:** Pronoun follow-up resolves `"its method"` to `OrderService` from recent history.
- **Bounded History:** 10× 400-char messages trimmed cleanly under `token_budget=250`.
- **Tool Allowlist Security:** `run_shell_command` blocked (`status="blocked"`).
- **Citation Validation:** Cross-snapshot citation rejected, fabricated path flagged `validated=False`, real snapshot file flagged `validated=True`.
- **API Persistence, Idempotency & Isolation:** Replay with same `idempotency_key` returns identical message ID; snapshot switch preserves history; cross-user GET/POST/DELETE return `403 Forbidden`.

**Limitations:** Docker Desktop was stopped during Phase 12 verification, so live PostgreSQL migration `0012` and live Gemini chat evaluation remain pending until Docker Desktop is started.
