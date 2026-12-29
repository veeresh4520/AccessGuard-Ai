# Conversation Memory (Phase 12)

- **Authoritative Store:** `chat_conversations`, `chat_messages`, `chat_message_citations`, and `chat_feedback` tables (migration `0012_phase12_repository_chat`).
- **Snapshot Isolation:** `send_message` loads only messages from the active `(conversation_id, snapshot_id)`. Switching snapshots via `PATCH /api/v1/conversations/{id}` preserves history without silently mixing source code from different snapshots.
- **Short-Term Window:** `build_bounded_history(messages, max_messages=8, token_budget=1200)` keeps recent chronological messages inside the token budget.
