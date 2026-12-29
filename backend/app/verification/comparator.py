"""Deterministic before-and-after verification comparator & honest verdict rules."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.verification.parsers import ParsedTestCase


@dataclass(frozen=True)
class VerificationDecision:
    verdict: str
    reason: str
    comparison: dict[str, Any]


def compare_and_decide(
    *,
    baseline_build_status: str,
    patched_build_status: str,
    baseline_tests: list[ParsedTestCase],
    patched_tests: list[ParsedTestCase],
    target_test_names: set[str],
    policy_blocked: bool = False,
    infra_unavailable: bool = False,
    timed_out: bool = False,
    cancelled: bool = False,
) -> VerificationDecision:
    if cancelled:
        return VerificationDecision("cancelled", "Verification was cancelled.", {})
    if policy_blocked:
        return VerificationDecision("security_policy_blocked", "Execution blocked by sandbox security policy.", {})
    if infra_unavailable:
        return VerificationDecision("execution_unavailable", "Required isolated sandbox backend is not available.", {})
    if timed_out:
        return VerificationDecision("inconclusive", "Sandbox execution timed out before completing.", {})

    b_map = {(t.suite_name, t.test_name): t for t in baseline_tests}
    p_map = {(t.suite_name, t.test_name): t for t in patched_tests}

    # Key by (suite_name, test_name) to avoid collisions across test suites
    reproduced_keys = {
        (t.suite_name, t.test_name)
        for t in baseline_tests
        if (not target_test_names or t.test_name in target_test_names) and t.status in {"failed", "error"}
    }
    fixed_keys = {
        k
        for k in reproduced_keys
        if k in p_map and p_map[k].status == "passed"
    }
    still_failing_keys = {
        k
        for k in reproduced_keys
        if k in p_map and p_map[k].status in {"failed", "error"}
    }
    missing_or_skipped_keys = reproduced_keys - fixed_keys - still_failing_keys
    newly_failed = [
        f"{t.suite_name}::{t.test_name}"
        for k, t in p_map.items()
        if t.status in {"failed", "error"} and (k in b_map and b_map[k].status == "passed")
    ]

    reproduced_targets = sorted(f"{s}::{n}" if s else n for s, n in reproduced_keys)
    fixed_targets = sorted(f"{s}::{n}" if s else n for s, n in fixed_keys)
    still_failing = sorted(f"{s}::{n}" if s else n for s, n in still_failing_keys)
    missing_or_skipped = sorted(f"{s}::{n}" if s else n for s, n in missing_or_skipped_keys)

    comparison = {
        "baseline_build_status": baseline_build_status,
        "patched_build_status": patched_build_status,
        "baseline_total": len(baseline_tests),
        "patched_total": len(patched_tests),
        "reproduced_targets": reproduced_targets,
        "fixed_targets": fixed_targets,
        "still_failing_targets": still_failing,
        "missing_or_skipped_targets": missing_or_skipped,
        "newly_introduced_failures": newly_failed,
    }

    if patched_build_status == "failed":
        return VerificationDecision("fix_failed", "Patched repository failed to build/compile.", comparison)
    if newly_failed:
        return VerificationDecision("regression_detected", f"Patch introduced {len(newly_failed)} regression failure(s).", comparison)
    if not baseline_tests or not patched_tests:
        if patched_build_status == "passed":
            return VerificationDecision("build_passed_only", "Patched build passed, but no structured test results were available.", comparison)
        return VerificationDecision("inconclusive", "Insufficient structured test evidence to verify fix.", comparison)
    if not reproduced_keys:
        return VerificationDecision("original_failure_not_reproduced", "Target failure did not reproduce on original baseline code.", comparison)
    if still_failing_keys:
        return VerificationDecision("fix_failed", "Original target test still fails against the patched code.", comparison)
    if missing_or_skipped_keys:
        return VerificationDecision(
            "inconclusive",
            f"{len(missing_or_skipped_keys)} reproduced target test(s) were skipped or missing on patched code.",
            comparison,
        )
    if fixed_keys == reproduced_keys and patched_build_status in {"passed", "not_required"}:
        return VerificationDecision(
            "verified_for_tested_scenarios",
            f"Reproduced {len(reproduced_keys)} target failure(s) on baseline and verified all pass on patched code with 0 regressions.",
            comparison,
        )
    return VerificationDecision("inconclusive", "Verification completed without conclusive pass/fail criteria.", comparison)
