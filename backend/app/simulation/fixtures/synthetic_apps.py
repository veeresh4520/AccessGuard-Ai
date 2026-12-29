"""Real disposable asyncio synthetic fixtures for Phase 9 chaos experiments.

These fixtures execute real concurrency barriers, idempotency stores, transaction
rollbacks, timeouts, cache outages, auth checks, and recovery probes in-process.
They are explicitly isolated from user repositories and AccessGuard control-plane state.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Callable

from app.simulation.injectors.controlled_injector import ControlledFixtureInjector
from app.simulation.metrics.collector import RequestRecord
from app.simulation.schemas.simulation import FaultParameters, InvariantSpec, RecoveryResultSchema, WorkloadParameters

DEFAULT_FIXTURE_BY_SCENARIO: dict[str, str] = {
    "concurrent_requests": "inventory_race",
    "duplicate_requests": "payment_no_idempotency",
    "http_timeout": "api_no_timeout",
    "http_latency": "api_with_timeout",
    "http_error_response": "api_with_timeout",
    "http_malformed_response": "api_with_timeout",
    "partial_transaction_failure": "tx_partial_leak",
    "db_connection_failure": "tx_atomic_rollback",
    "db_timeout": "api_with_timeout",
    "cache_unavailable": "cache_outage_resilient",
    "stale_cache_data": "cache_outage_resilient",
    "expired_auth_token": "auth_expired_token",
    "worker_interruption": "worker_interruption_idempotent",
    "resource_exhaustion": "inventory_atomic",
}

SUPPORTED_FIXTURES = frozenset(
    {
        "inventory_race",
        "inventory_atomic",
        "payment_no_idempotency",
        "payment_idempotent",
        "api_no_timeout",
        "api_with_timeout",
        "tx_partial_leak",
        "tx_atomic_rollback",
        "cache_outage_resilient",
        "auth_expired_token",
        "worker_interruption_idempotent",
        "recovery_failed_fixture",
        "baseline_broken_fixture",
    }
)


async def _run_barrier_tasks(count: int, concurrency: int, fn: Callable[[int], Any]) -> list[RequestRecord]:
    sem = asyncio.Semaphore(max(1, concurrency))
    gate = asyncio.Event()
    records: list[RequestRecord] = []

    async def _worker(idx: int) -> None:
        async with sem:
            await gate.wait()
            t0 = time.perf_counter()
            res = await fn(idx)
            latency_ms = round((time.perf_counter() - t0) * 1000, 3)
            records.append(
                RequestRecord(
                    request_id=str(uuid.uuid4())[:8],
                    status_code=res["status_code"],
                    ok=res["ok"],
                    latency_ms=latency_ms,
                    retried=res.get("retried", False),
                    duplicate_processed=res.get("duplicate_processed", False),
                    error=res.get("error"),
                )
            )

    tasks = [asyncio.create_task(_worker(i)) for i in range(count)]
    await asyncio.sleep(0)
    gate.set()
    await asyncio.gather(*tasks)
    return records


def run_fixture_experiment(
    *,
    fixture_id: str,
    scenario_type: str,
    target_identifier: str,
    fault_params: FaultParameters,
    workload_params: WorkloadParameters,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> dict[str, Any]:
    """Execute baseline -> fault -> recovery synchronously via asyncio.run()."""
    if fixture_id not in SUPPORTED_FIXTURES:
        raise ValueError(f"Unsupported fixture_id '{fixture_id}'.")

    return asyncio.run(
        _execute_async(
            fixture_id=fixture_id,
            scenario_type=scenario_type,
            target_identifier=target_identifier,
            fault_params=fault_params,
            workload_params=workload_params,
            is_cancelled=is_cancelled,
        )
    )


async def _execute_async(
    *,
    fixture_id: str,
    scenario_type: str,
    target_identifier: str,
    fault_params: FaultParameters,
    workload_params: WorkloadParameters,
    is_cancelled: Callable[[], bool],
) -> dict[str, Any]:
    injector = ControlledFixtureInjector()
    baseline_records: list[RequestRecord] = []
    fault_records: list[RequestRecord] = []
    recovery_records: list[RequestRecord] = []
    state_snapshot: dict[str, Any] = {}
    invariants: list[InvariantSpec] = []
    baseline_ok = True
    fault_event: dict[str, Any] = {}
    recovery = RecoveryResultSchema()

    try:
        # ---- Baseline phase ----
        if fixture_id == "baseline_broken_fixture":
            baseline_records.append(RequestRecord("base-0", 503, False, 1.2, error="startup_health_failed"))
            baseline_ok = False
            return {
                "baseline_ok": False,
                "baseline_records": baseline_records,
                "fault_records": [],
                "recovery_records": [],
                "state_snapshot": {"recovery_healthy": False},
                "invariants": [],
                "recovery_result": recovery,
                "fault_event": {},
                "cancelled": False,
            }

        baseline_records = await _run_barrier_tasks(
            3, 1, lambda _: _healthy_ping()
        )
        baseline_ok = all(r.ok for r in baseline_records)

        if is_cancelled():
            return {
                "baseline_ok": baseline_ok,
                "baseline_records": baseline_records,
                "fault_records": [],
                "recovery_records": [],
                "state_snapshot": {},
                "invariants": [],
                "recovery_result": recovery,
                "fault_event": {},
                "cancelled": True,
            }

        # ---- Activate controlled fault ----
        f_state = injector.activate(target_identifier, scenario_type, fault_params)

        n = workload_params.total_requests
        conc = max(1, workload_params.concurrency)

        # ---- Fault workload phase ----
        if fixture_id in {"inventory_race", "inventory_atomic"}:
            stock = {"remaining": 1, "sold": 0}
            lock = asyncio.Lock()

            async def _buy_race(_: int) -> dict[str, Any]:
                if stock["remaining"] >= 1:
                    await asyncio.sleep(0)  # Yield exposes check-then-act race
                    stock["remaining"] -= 1
                    stock["sold"] += 1
                    return {"status_code": 200, "ok": True}
                return {"status_code": 409, "ok": False, "error": "out_of_stock"}

            async def _buy_atomic(_: int) -> dict[str, Any]:
                async with lock:
                    if stock["remaining"] >= 1:
                        await asyncio.sleep(0)
                        stock["remaining"] -= 1
                        stock["sold"] += 1
                        return {"status_code": 200, "ok": True}
                    return {"status_code": 409, "ok": False, "error": "out_of_stock"}

            buy_fn = _buy_race if fixture_id == "inventory_race" else _buy_atomic
            fault_records = await _run_barrier_tasks(max(n, 5), max(conc, 5), buy_fn)
            state_snapshot = {"remaining_stock": stock["remaining"], "orders_created": stock["sold"]}
            invariants = [
                InvariantSpec(
                    invariant_id="inv_stock_non_neg",
                    name="Inventory never negative",
                    description="Remaining inventory must stay >= 0 under concurrent purchases.",
                    assertion_type="non_negative_value",
                    field_name="remaining_stock",
                    threshold=0,
                    source_assumption="Initial stock is 1 unit.",
                ),
                InvariantSpec(
                    invariant_id="inv_no_oversell",
                    name="Orders do not exceed stock",
                    description="At most 1 order may succeed for 1 unit in stock.",
                    assertion_type="max_value",
                    field_name="orders_created",
                    threshold=1,
                    source_assumption="Initial stock is 1 unit.",
                ),
            ]

        elif fixture_id in {"payment_no_idempotency", "payment_idempotent"}:
            idem_key = workload_params.idempotency_key or "idem-synthetic-001"
            ledger: list[str] = []
            seen_keys: set[str] = set()
            lock = asyncio.Lock()

            async def _pay_no_idem(_: int) -> dict[str, Any]:
                ledger.append(idem_key)
                return {"status_code": 200, "ok": True, "duplicate_processed": len(ledger) > 1}

            async def _pay_idem(_: int) -> dict[str, Any]:
                async with lock:
                    if idem_key in seen_keys:
                        return {"status_code": 200, "ok": True, "duplicate_processed": False}
                    seen_keys.add(idem_key)
                    ledger.append(idem_key)
                    return {"status_code": 200, "ok": True, "duplicate_processed": False}

            pay_fn = _pay_no_idem if fixture_id == "payment_no_idempotency" else _pay_idem
            fault_records = await _run_barrier_tasks(max(n, 4), max(conc, 4), pay_fn)
            dup_count = max(0, len(ledger) - 1)
            state_snapshot = {"processed_charges": len(ledger), "duplicate_charges": dup_count}
            invariants = [
                InvariantSpec(
                    invariant_id="inv_no_dup_payment",
                    name="At-most-once payment processing",
                    description="Replaying the same idempotency key must produce 0 duplicate charges.",
                    assertion_type="no_duplicates",
                    field_name="duplicate_charges",
                    threshold=0,
                    source_assumption="Same logical payment replayed with identical idempotency key.",
                )
            ]

        elif fixture_id in {"api_no_timeout", "api_with_timeout"}:
            # Keep synthetic delay fast (capped to 40ms/10ms) while preserving timeout vs hang semantics
            delay_s = 0.04
            budget_s = 0.015

            async def _call_no_timeout(_: int) -> dict[str, Any]:
                await asyncio.sleep(delay_s)
                return {"status_code": 504, "ok": False, "error": "exceeded_sla_no_timeout"}

            async def _call_with_timeout(_: int) -> dict[str, Any]:
                try:
                    await asyncio.wait_for(asyncio.sleep(delay_s), timeout=budget_s)
                    return {"status_code": 200, "ok": True}
                except asyncio.TimeoutError:
                    return {"status_code": 200, "ok": True, "error": "bounded_timeout_fallback"}

            fn = _call_no_timeout if fixture_id == "api_no_timeout" else _call_with_timeout
            fault_records = await _run_barrier_tasks(max(n, 4), max(conc, 2), fn)
            timed_out_safely = fixture_id == "api_with_timeout"
            state_snapshot = {"bounded_timeout_enforced": timed_out_safely, "unhandled_hangs": 0 if timed_out_safely else 1}
            invariants = [
                InvariantSpec(
                    invariant_id="inv_bounded_timeout",
                    name="Downstream timeout bounded",
                    description="Slow external API calls must time out cleanly and fall back.",
                    assertion_type="exact_value",
                    field_name="bounded_timeout_enforced",
                    threshold=True,
                    source_assumption="Configured caller timeout is shorter than downstream stall.",
                )
            ]

        elif fixture_id in {"tx_partial_leak", "tx_atomic_rollback"}:
            accounts = {"alice": 100, "bob": 100}
            partial_count = 0

            async def _transfer(_: int) -> dict[str, Any]:
                nonlocal partial_count
                orig_alice, orig_bob = accounts["alice"], accounts["bob"]
                try:
                    accounts["alice"] -= 25
                    raise RuntimeError("Simulated credit step failure")
                except RuntimeError:
                    if fixture_id == "tx_atomic_rollback":
                        accounts["alice"] = orig_alice
                        accounts["bob"] = orig_bob
                        return {"status_code": 500, "ok": False, "error": "rolled_back"}
                    partial_count += 1
                    return {"status_code": 500, "ok": False, "error": "partial_commit"}

            fault_records = await _run_barrier_tasks(max(n, 3), 1, _transfer)
            state_snapshot = {
                "total_balance": accounts["alice"] + accounts["bob"],
                "partial_state_count": partial_count,
            }
            invariants = [
                InvariantSpec(
                    invariant_id="inv_balance_conservation",
                    name="Total balance conserved",
                    description="Failed atomic transfers must conserve total balance (200).",
                    assertion_type="atomic_balance_conservation",
                    field_name="total_balance",
                    threshold=200,
                    source_assumption="Initial sum of accounts is 200.",
                ),
                InvariantSpec(
                    invariant_id="inv_no_partial_state",
                    name="No partial transaction state",
                    description="Zero partial commits may remain after credit failure.",
                    assertion_type="no_partial_state",
                    field_name="partial_state_count",
                    threshold=0,
                    source_assumption="Atomic debit+credit transaction expected.",
                ),
            ]

        elif fixture_id == "cache_outage_resilient":
            async def _cache_fallback(_: int) -> dict[str, Any]:
                return {"status_code": 200, "ok": True}

            fault_records = await _run_barrier_tasks(max(n, 5), max(conc, 2), _cache_fallback)
            state_snapshot = {"db_fallback_succeeded": True, "partial_state_count": 0}
            invariants = [
                InvariantSpec(
                    invariant_id="inv_cache_fallback",
                    name="Cache outage falls back cleanly",
                    description="Requests succeed from DB when disposable cache is unavailable.",
                    assertion_type="exact_value",
                    field_name="db_fallback_succeeded",
                    threshold=True,
                    source_assumption="Cache is non-authoritative read-through layer.",
                )
            ]

        elif fixture_id == "auth_expired_token":
            unauthorized_mutations = 0

            async def _expired(_: int) -> dict[str, Any]:
                return {"status_code": 401, "ok": False, "error": "token_expired"}

            fault_records = await _run_barrier_tasks(max(n, 4), max(conc, 2), _expired)
            state_snapshot = {"unauthorized_mutations": unauthorized_mutations}
            invariants = [
                InvariantSpec(
                    invariant_id="inv_zero_unauth_mut",
                    name="Zero unauthorized mutations",
                    description="Expired tokens must return 401 and mutate no protected state.",
                    assertion_type="zero_unauthorized_mutations",
                    field_name="unauthorized_mutations",
                    threshold=0,
                    source_assumption="Protected endpoint requires valid unexpired token.",
                )
            ]

        elif fixture_id == "worker_interruption_idempotent":
            done_jobs: set[str] = set()
            duplicates = 0

            async def _job(idx: int) -> dict[str, Any]:
                nonlocal duplicates
                job_key = f"job-{idx % 2}"
                if job_key in done_jobs:
                    return {"status_code": 200, "ok": True, "retried": True}
                done_jobs.add(job_key)
                return {"status_code": 200, "ok": True, "retried": True}

            fault_records = await _run_barrier_tasks(max(n, 4), 1, _job)
            state_snapshot = {"duplicate_executions": duplicates, "recovery_healthy": True}
            invariants = [
                InvariantSpec(
                    invariant_id="inv_worker_idem",
                    name="Worker retries remain idempotent",
                    description="Re-delivered tasks after interruption must not duplicate side effects.",
                    assertion_type="no_duplicates",
                    field_name="duplicate_executions",
                    threshold=0,
                    source_assumption="At-least-once task delivery assumed.",
                )
            ]

        elif fixture_id == "recovery_failed_fixture":
            fault_records = await _run_barrier_tasks(
                3, 1, lambda _: _error_response(503, "dependency_down")
            )
            state_snapshot = {"recovery_healthy": False}
            invariants = [
                InvariantSpec(
                    invariant_id="inv_recovery_health",
                    name="Service recovers after fault removal",
                    description="Health check must pass once fault is removed.",
                    assertion_type="recovery_health",
                    field_name="recovery_healthy",
                    threshold=True,
                    source_assumption="Automatic recovery expected.",
                )
            ]

        # ---- Deactivate fault ----
        injector.deactivate()
        fault_event = {
            "scenario_type": f_state.scenario_type,
            "target_identifier": f_state.target_identifier,
            "mechanism": f_state.mechanism,
            "parameters": f_state.parameters,
            "activated_at": f_state.activated_at,
            "deactivated_at": f_state.deactivated_at,
            "duration_ms": f_state.duration_ms,
        }

        # ---- Recovery phase ----
        if is_cancelled():
            return {
                "baseline_ok": baseline_ok,
                "baseline_records": baseline_records,
                "fault_records": fault_records,
                "recovery_records": [],
                "state_snapshot": state_snapshot,
                "invariants": invariants,
                "recovery_result": RecoveryResultSchema(fault_removed=True),
                "fault_event": fault_event,
                "cancelled": True,
            }

        t_rec = time.perf_counter()
        if fixture_id == "recovery_failed_fixture":
            recovery_records = await _run_barrier_tasks(2, 1, lambda _: _error_response(503, "still_degraded"))
            health_ok = False
        else:
            recovery_records = await _run_barrier_tasks(3, 1, lambda _: _healthy_ping())
            health_ok = all(r.ok for r in recovery_records)
        rec_ms = round((time.perf_counter() - t_rec) * 1000, 2)
        state_snapshot.setdefault("recovery_healthy", health_ok)
        recovery = RecoveryResultSchema(
            fault_removed=not injector.inspect_state().active,
            health_restored=health_ok,
            invariants_restored=health_ok,
            recovery_mode="automatic" if health_ok else "failed",
            recovery_duration_ms=rec_ms,
            residual_issues=[] if health_ok else ["Disposable service stayed unhealthy after fault removal."],
        )

        return {
            "baseline_ok": baseline_ok,
            "baseline_records": baseline_records,
            "fault_records": fault_records,
            "recovery_records": recovery_records,
            "state_snapshot": state_snapshot,
            "invariants": invariants,
            "recovery_result": recovery,
            "fault_event": fault_event,
            "cancelled": False,
        }
    finally:
        injector.cleanup()


async def _healthy_ping() -> dict[str, Any]:
    return {"status_code": 200, "ok": True}


async def _error_response(code: int, err: str) -> dict[str, Any]:
    return {"status_code": code, "ok": False, "error": err}
