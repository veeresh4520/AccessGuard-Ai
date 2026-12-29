"""Resilience Analysis Agent — explains evidence without overriding deterministic verdicts."""

from __future__ import annotations

from typing import Any

from app.simulation.schemas.simulation import (
    InvariantResultSchema,
    PhaseMetricsSchema,
    RecoveryResultSchema,
    SimulationVerdict,
)

_RECOMMENDATIONS_BY_SCENARIO: dict[str, list[str]] = {
    "concurrent_requests": [
        "Use atomic conditional SQL updates (UPDATE ... WHERE stock >= 1) or SELECT ... FOR UPDATE.",
        "Add optimistic locking with a version column for contested records.",
    ],
    "duplicate_requests": [
        "Enforce database-backed idempotency keys with a UNIQUE constraint.",
        "Return the stored original response for duplicate logical requests.",
    ],
    "http_timeout": [
        "Set explicit connect and read timeouts on all outbound HTTP clients.",
        "Add bounded exponential backoff with jitter and a circuit breaker.",
    ],
    "partial_transaction_failure": [
        "Wrap debit and credit steps inside a single atomic DB transaction with rollback on error.",
        "Use the transactional outbox pattern when publishing external events.",
    ],
    "cache_unavailable": [
        "Treat cache as a non-authoritative optimization with safe DB fallback.",
        "Apply short cache timeouts and circuit breaking so outages do not stall callers.",
    ],
    "expired_auth_token": [
        "Validate signature and expiration strictly before executing any state mutation.",
    ],
    "worker_interruption": [
        "Design background tasks to be idempotent under at-least-once delivery.",
        "Configure dead-letter queues and bounded retry limits.",
    ],
}


def analyze_simulation_evidence(
    *,
    scenario_type: str,
    verdict: SimulationVerdict,
    verdict_reason: str,
    baseline_metrics: PhaseMetricsSchema | None,
    fault_metrics: PhaseMetricsSchema | None,
    recovery_result: RecoveryResultSchema | None,
    invariant_results: list[InvariantResultSchema],
) -> dict[str, Any]:
    """Produce structured, evidence-grounded resilience analysis & recommendations."""
    failed_invs = [r.name for r in invariant_results if r.status == "failed"]
    recommendations = list(_RECOMMENDATIONS_BY_SCENARIO.get(scenario_type, [
        "Validate behavior against documented SLOs, timeouts, and retry budgets."
    ]))
    if recovery_result and recovery_result.recovery_mode == "failed":
        recommendations.append("Add automated health checks, pool reset logic, and alerting for stalled recovery.")

    summary_parts = [f"Deterministic verdict: {verdict}. {verdict_reason}"]
    if failed_invs:
        summary_parts.append(f"Failed invariants: {', '.join(failed_invs)}.")
    if fault_metrics and fault_metrics.sample_size > 0:
        summary_parts.append(
            f"Fault-period error rate: {fault_metrics.error_rate:.1%} over {fault_metrics.sample_size} samples "
            f"(tail_latency_reliable={fault_metrics.tail_latency_reliable})."
        )
    if recovery_result and recovery_result.recovery_mode != "not_tested":
        summary_parts.append(
            f"Recovery mode: {recovery_result.recovery_mode} "
            f"(duration_ms={recovery_result.recovery_duration_ms})."
        )

    return {
        "summary": " ".join(summary_parts),
        "recommendations": recommendations,
        "limitations": [
            "Results apply only to the tested disposable scenario and parameters.",
            "Passing a chaos experiment does not prove the entire application is production-ready.",
            "Absence of an observed race condition does not guarantee no race exists under different timing.",
        ],
        "verdict_overridden": False,
    }
