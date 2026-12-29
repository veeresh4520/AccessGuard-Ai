# Repository AI Chat (Phase 12)

Snapshot-scoped conversational Q&A backed by deterministic query routing, Phase 4 hybrid RAG (`assemble_context`), read-only tool calling across Phases 3–11, deterministic citation validation, and persistent PostgreSQL/SQLAlchemy conversation memory.

## Key Modules (`backend/app/repository_chat/`)
- `schemas/chat.py` — Typed intents, retrieval routes, tool traces, citations, and API request schemas.
- `routing/classifier.py` — Deterministic intent classifier, route selector, and follow-up pronoun query rewriter.
- `tools/registry.py` — 11 strictly read-only, snapshot-scoped tools (`READ_ONLY_TOOL_NAMES`).
- `citations/validator.py` — Validates cited file paths and snapshot ownership against `SourceFile`.
- `memory/context_builder.py` — Token-aware short-term history window.
- `orchestration/graph.py` — Bounded LangGraph `StateGraph` (`rewrite → classify → tools → generate → validate_citations → END`) with deterministic evidence fallback.
- API: `backend/app/api/v1/repository_chat.py` (10 owner-checked endpoints).
- Migration: `backend/migrations/versions/0012_phase12_repository_chat.py`.
- Frontend: `frontend/components/chat/RepositoryChatPanel.tsx` (`/chat`).

## Live Integration Validation (2026-12-27)
- **Database:** `0012_phase12_repository_chat (head)` live on Docker PostgreSQL (`56` tables, partial unique index `uq_chat_msg_asst_idem` verified).
- **Live Gemini (`gemini-3.5-flash-lite`):** 3-turn eval verified routing (`symbol_search`, `architecture_service`, `impact_traversal`), follow-up rewriting, tool execution, citation validation (`6/6` valid), measured tokens (`216`/`231`/`247`), latency (`1.67s–1.96s`), and honest abstention when architecture analysis is missing.
- **Remaining:** Token-level SSE streaming/cancellation and automatic long-term summarization remain future enhancements; root `.env` `LLM_MODEL` should be updated from `<active-free-flash-model-id>` to `gemini-3.5-flash-lite`.
