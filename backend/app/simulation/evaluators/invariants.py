"""Deterministic application invariant evaluator (never LLM-overridable)."""

from __future__ import annotations

from typing import Any

from app.simulation.schemas.simulation import InvariantResultSchema, InvariantSpec


def evaluate_invariants(
    specs: list[InvariantSpec],
    state_snapshot: dict[str, Any],
) -> list[InvariantResultSchema]:
    results: list[InvariantResultSchema] = []
    for spec in specs:
        if spec.field_name not in state_snapshot:
            results.append(
                InvariantResultSchema(
                    invariant_id=spec.invariant_id,
                    name=spec.name,
                    status="inconclusive",
                    expected=spec.threshold,
                    actual=None,
                    evidence=f"Field '{spec.field_name}' absent from observed state.",
                    message="Insufficient runtime state evidence to evaluate invariant.",
                )
            )
            continue

        actual = state_snapshot[spec.field_name]
        at = spec.assertion_type
        passed = False
        expected_desc: Any = spec.threshold

        def _is_num(val: Any) -> bool:
            return isinstance(val, (int, float)) and not isinstance(val, bool)

        def _is_int(val: Any) -> bool:
            return isinstance(val, int) and not isinstance(val, bool)

        if at == "non_negative_value":
            expected_desc = ">= 0"
            passed = _is_num(actual) and actual >= 0
        elif at == "max_value":
            expected_desc = f"<= {spec.threshold}"
            passed = _is_num(actual) and spec.threshold is not None and actual <= float(spec.threshold)
        elif at == "exact_value":
            expected_desc = spec.threshold
            if _is_num(actual) and _is_num(spec.threshold):
                passed = abs(float(actual) - float(spec.threshold)) < 1e-6
            else:
                passed = actual == spec.threshold
        elif at == "no_duplicates":
            expected_desc = 0
            passed = _is_int(actual) and actual == 0
        elif at == "zero_unauthorized_mutations":
            expected_desc = 0
            passed = _is_int(actual) and actual == 0
        elif at == "atomic_balance_conservation":
            expected_desc = spec.threshold
            passed = (
                _is_num(actual)
                and _is_num(spec.threshold)
                and abs(float(actual) - float(spec.threshold)) < 1e-6
            )
        elif at == "no_partial_state":
            expected_desc = 0
            passed = _is_int(actual) and actual == 0
        elif at == "recovery_health":
            expected_desc = True
            passed = actual is True

        results.append(
            InvariantResultSchema(
                invariant_id=spec.invariant_id,
                name=spec.name,
                status="passed" if passed else "failed",
                expected=expected_desc,
                actual=actual,
                evidence=f"Observed {spec.field_name}={actual!r} ({spec.source_assumption}).",
                message=(
                    f"Invariant '{spec.name}' satisfied."
                    if passed
                    else f"Invariant '{spec.name}' violated: expected {expected_desc}, observed {actual!r}."
                ),
            )
        )
    return results
