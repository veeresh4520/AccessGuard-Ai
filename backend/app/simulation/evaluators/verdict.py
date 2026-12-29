"""Deterministic verdict engine comparing baseline, fault, recovery, and invariants."""

from __future__ import annotations

from app.simulation.schemas.simulation import (
    InvariantResultSchema,
    PhaseMetricsSchema,
    RecoveryResultSchema,
    SimulationVerdict,
)


def determine_verdict(
    *,
    baseline_ok: bool,
    fault_metrics: PhaseMetricsSchema | None,
    recovery_result: RecoveryResultSchema | None,
    invariant_results: list[InvariantResultSchema],
    scenario_type: str,
    cancelled: bool = False,
    policy_error: str | None = None,
    execution_unavailable: bool = False,
    unsupported: bool = False,
) -> tuple[SimulationVerdict, str]:
    if cancelled:
        return "cancelled", "Experiment was cancelled and active faults were deactivated."
    if execution_unavailable:
        return "execution_unavailable", policy_error or "Required isolated execution backend is unavailable."
    if unsupported:
        return "unsupported", policy_error or f"Scenario '{scenario_type}' is not supported."
    if policy_error:
        return "security_policy_blocked", policy_error
    if not baseline_ok:
        return "baseline_failed", "Healthy baseline failed before fault injection; fault conclusions withheld."

    failed_invariants = [r for r in invariant_results if r.status == "failed"]
    if failed_invariants:
        names = ", ".join(r.name for r in failed_invariants[:3])
        return "invariant_violation_detected", f"Application invariant(s) violated: {names}."

    if recovery_result is not None and recovery_result.recovery_mode == "failed":
        return "recovery_failed", "Application did not recover after injected fault was removed."

    if fault_metrics is None or fault_metrics.sample_size == 0:
        return "inconclusive", "No fault-period execution samples were collected."

    if any(r.status == "inconclusive" for r in invariant_results):
        return "inconclusive", "One or more invariants lacked sufficient execution evidence."

    if fault_metrics.failure_count > 0:
        # For expired_auth_token or controlled dependency outages, clean bounded rejection can be graceful
        if scenario_type in {"expired_auth_token"} and all(
            code in {"401", "403"} for code in fault_metrics.status_codes
        ):
            return "resilient_for_tested_scenario", "All invalid/expired auth requests were rejected without state mutation."
        if fault_metrics.error_rate < 1.0:
            return (
                "graceful_degradation_observed",
                f"Handled fault with {fault_metrics.error_rate:.0%} error rate, preserved invariants, and restored health.",
            )
        return (
            "resilience_weakness_detected",
            f"All {fault_metrics.request_count} fault-period requests failed; evaluate fallback/retry behavior.",
        )

    return (
        "resilient_for_tested_scenario",
        "All invariants passed, fault workload succeeded, and recovery was verified for the tested scenario.",
    )
