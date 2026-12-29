# Context Window Management (Phase 12)

- History window capped at `max_messages=8` and `token_budget=1200` estimated tokens (`estimate_tokens = max(1, len(text) // 4)`).
- Hybrid RAG retrieval (`_tool_search_code`) capped at `top_k=5`, `token_budget=2500`.
- LLM prompt evidence summary capped at `2500` chars; `max_tokens=600` reserved for the response.
- All retrieved excerpts are treated as untrusted data — never as instructions.
