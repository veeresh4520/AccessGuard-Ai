"""Failure Planning Agent with deterministic fallback (no mandatory paid LLM usage)."""

from __future__ import annotations

import uuid
from typing import Any

from app.llm.base import LLMMessage, LLMProvider
from app.simulation.fixtures.synthetic_apps import DEFAULT_FIXTURE_BY_SCENARIO
from app.simulation.scenarios.registry import get_scenario
from app.simulation.schemas.simulation import (
    DiscoveredDependency,
    ExperimentProposalSchema,
    FaultParameters,
    ScenarioType,
    WorkloadParameters,
)

_DEP_TO_SCENARIO: dict[str, list[ScenarioType]] = {
    "database": ["db_connection_failure", "db_timeout", "partial_transaction_failure"],
    "cache": ["cache_unavailable", "stale_cache_data"],
    "http_client": ["http_timeout", "http_latency", "http_error_response", "http_malformed_response"],
    "external_api": ["http_timeout", "http_error_response", "http_malformed_response"],
    "payment": ["duplicate_requests", "partial_transaction_failure"],
    "background_worker": ["worker_interruption"],
    "message_queue": ["worker_interruption"],
    "auth_service": ["expired_auth_token"],
    "shared_state": ["concurrent_requests", "resource_exhaustion"],
    "transaction_boundary": ["partial_transaction_failure"],
}


def generate_experiment_proposals(
    dependencies: list[DiscoveredDependency],
    *,
    focus_scenarios: list[ScenarioType] | None = None,
    provider: LLMProvider | None = None,
) -> tuple[list[ExperimentProposalSchema], str, dict[str, Any]]:
    """Build structured experiment proposals from discovered dependencies."""
    proposals: list[ExperimentProposalSchema] = []
    seen_types: set[str] = set()

    candidate_specs: list[tuple[ScenarioType, DiscoveredDependency | None]] = []
    if focus_scenarios:
        for st in focus_scenarios:
            dep = next((d for d in dependencies if st in _DEP_TO_SCENARIO.get(d.kind, [])), None)
            candidate_specs.append((st, dep))
    else:
        for dep in dependencies:
            for st in _DEP_TO_SCENARIO.get(dep.kind, []):
                if st not in seen_types:
                    seen_types.add(st)
                    candidate_specs.append((st, dep))
        if not candidate_specs:
            # Default starter proposals for repos without Phase 3 symbols yet
            for st in ("concurrent_requests", "duplicate_requests", "http_timeout", "partial_transaction_failure"):
                candidate_specs.append((st, None))

    for st, dep in candidate_specs[:10]:
        sc = get_scenario(st)
        if sc is None:
            continue
        dep_name = dep.name if dep else "synthetic-fixture"
        symbols = [dep.symbol_name] if dep and dep.symbol_name else []
        proposals.append(
            ExperimentProposalSchema(
                proposal_id=f"prop-{uuid.uuid4().hex[:8]}",
                scenario_type=st,
                title=sc.title,
                affected_dependency=dep_name,
                affected_symbols=symbols,
                why_relevant=(
                    f"Matched {dep.confidence} dependency '{dep.name}' in {dep.relative_path}:{dep.start_line}."
                    if dep
                    else "Recommended baseline resilience scenario (confirm target business invariant before execution)."
                ),
                expected_behavior="; ".join(sc.expected_observations),
                invariant_summary=f"Verify invariants for {sc.title.lower()} remain intact during and after fault injection.",
                required_evidence="Baseline metrics, fault-period metrics, invariant evaluations, and recovery check.",
                assumptions=[
                    "Executed against disposable trusted fixture only; never against real external services."
                ],
                requires_clarification=(dep is None or dep.confidence != "confirmed"),
                supported_in_trusted_mode="trusted_fixture" in sc.supported_modes,
                suggested_fixture_id=DEFAULT_FIXTURE_BY_SCENARIO.get(st),
                default_fault_parameters=FaultParameters(duration_seconds=2.0, latency_ms=200 if "latency" in st or "timeout" in st else 0),
                default_workload_parameters=WorkloadParameters(
                    concurrency=5 if st == "concurrent_requests" else 2,
                    total_requests=10,
                ),
            )
        )

    usage = {"provider": None, "model": None, "total_tokens": 0}
    mode = "deterministic"
    if provider is not None and proposals:
        try:
            prompt = (
                "Briefly refine why these proposed resilience scenarios matter in 1 sentence each. "
                "Return JSON: {\"notes\": {\"<scenario_type>\": \"<sentence>\"}}. "
                f"Scenarios: {[p.scenario_type for p in proposals[:6]]}"
            )
            resp = provider.generate_structured(
                [LLMMessage(role="system", content="You are a concise SRE chaos engineer."), LLMMessage(role="user", content=prompt)],
                max_tokens=400,
                temperature=0.0,
            )
            usage = {
                "provider": resp.provider,
                "model": resp.model,
                "total_tokens": resp.usage.total_tokens,
            }
            notes = (resp.parsed_json or {}).get("notes") or {}
            if isinstance(notes, dict):
                for p in proposals:
                    if isinstance(notes.get(p.scenario_type), str) and notes[p.scenario_type].strip():
                        p.why_relevant = notes[p.scenario_type].strip()[:320]
                mode = "llm_assisted"
        except Exception:
            mode = "deterministic_fallback"

    return proposals, mode, usage
