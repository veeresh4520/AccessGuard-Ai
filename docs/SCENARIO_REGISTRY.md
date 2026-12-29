# Simulation Scenario Registry (Phase 9)

All 14 typed scenarios defined in `backend/app/simulation/scenarios/registry.py`:

1. `db_connection_failure` — Temporary database outage & pool recovery
2. `db_timeout` — Bounded query timeout enforcement
3. `http_latency` — Downstream HTTP latency injection (P50/P95/P99)
4. `http_timeout` — Downstream timeout past caller deadline
5. `http_error_response` — Synthetic HTTP 429/500/503 responses
6. `http_malformed_response` — Invalid JSON / unexpected schema
7. `duplicate_requests` — Replay identical idempotency key
8. `concurrent_requests` — Barrier-synchronized race/oversell testing
9. `partial_transaction_failure` — Debit succeeds, credit fails (rollback check)
10. `cache_unavailable` — Cache outage with DB fallback
11. `stale_cache_data` — Stale cache read / invalidation behavior
12. `expired_auth_token` — Expired/invalid token rejection without mutation
13. `worker_interruption` — Mid-job worker interruption & retry idempotency
14. `resource_exhaustion` — Bounded burst load & backpressure

Unsupported scenarios and unknown `fixture_id` values fail fast with HTTP `400` (`unsupported`).
