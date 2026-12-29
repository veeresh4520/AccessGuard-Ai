# Observability Guide (Phase 14)

- **Health Probes:** `GET /health/live`, `GET /health/startup`, `GET /health/ready` (plus detailed `/api/v1/system/status`).
- **Prometheus Metrics:** `GET /metrics` (internal-only; blocked at Nginx with `403`). Exposes bounded-cardinality counters/summaries: `accessguard_http_requests_total{method,status_class}`, `accessguard_http_errors_total{status_class}`, `accessguard_http_request_duration_seconds_sum/count`, `accessguard_process_uptime_seconds`.
- **Structured Logging:** JSON logs with `request_id` correlation via `RequestIDMiddleware` (zero passwords, API keys, tokens, or private keys logged).
- **Load Testing:** `backend/loadtests/locustfile.py` targets `/health/live`, `/health/ready`, and `/api/v1/system/status` without incurring live LLM charges.
