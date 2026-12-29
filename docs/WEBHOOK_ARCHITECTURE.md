# Webhook Architecture & Transactional Outbox (Phase 13)

1. GitHub sends signed webhook to `POST /api/v1/webhooks/github`.
2. FastAPI checks payload size (`github_max_webhook_bytes`) and verifies `X-Hub-Signature-256` against the **exact raw HTTP body** using HMAC-SHA256 + `hmac.compare_digest`.
3. `X-GitHub-Delivery` is persisted in `github_webhook_events` with a `UNIQUE` index; concurrent duplicates return `{status: "duplicate"}` cleanly.
4. A `github_event_outbox` row is inserted atomically in the **same PostgreSQL transaction** so events are never lost between DB commit and worker dispatch.
5. No full audit runs synchronously inside the webhook HTTP handler.
