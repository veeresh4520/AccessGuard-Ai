# Resilience Evaluation Results (Phase 9)

## Vulnerable vs. Resilient Synthetic Fixtures (`test_phase9_simulations.py`)

Executed in-process via real `asyncio` barriers, locks, idempotency ledgers, transaction rollbacks, timeouts, and recovery probes:

| Fixture | Scenario | Verdict | Expected |
| --- | --- | --- | --- |
| `inventory_race` | `concurrent_requests` | `invariant_violation_detected` | Oversell detected |
| `payment_no_idempotency` | `duplicate_requests` | `invariant_violation_detected` | Duplicate charge detected |
| `tx_partial_leak` | `partial_transaction_failure` | `invariant_violation_detected` | Partial commit / balance leak |
| `api_no_timeout` | `http_timeout` | `invariant_violation_detected` | Unbounded stall detected |
| `baseline_broken_fixture` | `concurrent_requests` | `baseline_failed` | Fault skipped on bad baseline |
| `recovery_failed_fixture` | `db_connection_failure` | `invariant_violation_detected` | Unrecovered health flagged |
| `inventory_atomic` | `concurrent_requests` | `graceful_degradation_observed` | 1× 200, 5× 409, 0 oversells |
| `payment_idempotent` | `duplicate_requests` | `resilient_for_tested_scenario` | 0 duplicate charges |
| `tx_atomic_rollback` | `partial_transaction_failure` | `resilience_weakness_detected` | Balance conserved (200), 100% rolled back |
| `api_with_timeout` | `http_timeout` | `resilient_for_tested_scenario` | Bounded timeout fallback |
| `cache_outage_resilient` | `cache_unavailable` | `resilient_for_tested_scenario` | Clean DB fallback |
| `auth_expired_token` | `expired_auth_token` | `resilient_for_tested_scenario` | 401 rejection, 0 mutations |
| `worker_interruption_idempotent` | `worker_interruption` | `resilient_for_tested_scenario` | 0 duplicate side effects |

## Limitations

- These are **in-process disposable asyncio fixtures**, clearly distinguished from external Toxiproxy/WireMock network proxies (both reported `unavailable` when not installed on the host).
- Results do not generalize to arbitrary production workloads or hostile untrusted repositories.
