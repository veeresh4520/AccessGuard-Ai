"""Bounded LangGraph StateGraph orchestration for Phase 9 failure simulation."""

from __future__ import annotations

from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from app.simulation.agents.analyst import analyze_simulation_evidence
from app.simulation.evaluators.invariants import evaluate_invariants
from app.simulation.evaluators.verdict import determine_verdict
from app.simulation.fixtures.synthetic_apps import DEFAULT_FIXTURE_BY_SCENARIO, run_fixture_experiment
from app.simulation.metrics.collector import summarize_phase_metrics
from app.simulation.policies.safety_policy import validate_experiment_policy
from app.simulation.scenarios.registry import get_scenario
from app.simulation.schemas.simulation import (
    FaultParameters,
    PhaseMetricsSchema,
    RecoveryResultSchema,
    StartSimulationRequest,
    WorkloadParameters,
)


class SimulationGraphState(TypedDict, total=False):
    request: dict[str, Any]
    allowed: bool
    verdict_override: str | None
    policy_reason: str | None
    fixture_id: str
    baseline_ok: bool
    baseline_metrics: dict[str, Any] | None
    fault_metrics: dict[str, Any] | None
    recovery_metrics: dict[str, Any] | None
    state_snapshot: dict[str, Any]
    invariant_specs: list[dict[str, Any]]
    invariant_results: list[dict[str, Any]]
    recovery_result: dict[str, Any] | None
    fault_event: dict[str, Any]
    verdict: str
    verdict_reason: str
    analysis: dict[str, Any]
    cancelled: bool
    cleaned_up: bool
    events: list[dict[str, Any]]


def build_simulation_graph(
    *,
    is_cancelled: Callable[[], bool] = lambda: False,
    on_stage: Callable[[str, dict[str, Any]], None] | None = None,
):
    def _emit(stage: str, state: SimulationGraphState) -> None:
        if on_stage is not None:
            on_stage(stage, {"stage": stage})

    def node_validate_policy(state: SimulationGraphState) -> dict[str, Any]:
        _emit("validating_policy", state)
        req = StartSimulationRequest(**state["request"])
        scenario = get_scenario(req.scenario_type)
        allowed, override, reason = validate_experiment_policy(req, scenario)
        fixture_id = req.fixture_id or DEFAULT_FIXTURE_BY_SCENARIO.get(req.scenario_type, "")
        return {
            "allowed": allowed,
            "verdict_override": override,
            "policy_reason": reason,
            "fixture_id": fixture_id,
            "cancelled": is_cancelled(),
        }

    def node_execute_experiment(state: SimulationGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled():
            return {"cancelled": True}
        _emit("executing_experiment", state)
        req = StartSimulationRequest(**state["request"])
        result = run_fixture_experiment(
            fixture_id=state["fixture_id"],
            scenario_type=req.scenario_type,
            target_identifier=req.target_identifier,
            fault_params=FaultParameters(**req.fault_parameters.model_dump()),
            workload_params=WorkloadParameters(**req.workload_parameters.model_dump()),
            is_cancelled=is_cancelled,
        )
        base_m = summarize_phase_metrics("baseline", result["baseline_records"])
        fault_m = summarize_phase_metrics("fault", result["fault_records"])
        rec_m = summarize_phase_metrics("recovery", result["recovery_records"])
        return {
            "baseline_ok": result["baseline_ok"],
            "baseline_metrics": base_m.model_dump(),
            "fault_metrics": fault_m.model_dump(),
            "recovery_metrics": rec_m.model_dump(),
            "state_snapshot": result["state_snapshot"],
            "invariant_specs": [s.model_dump() for s in result["invariants"]],
            "recovery_result": result["recovery_result"].model_dump(),
            "fault_event": result["fault_event"],
            "cancelled": result.get("cancelled", False),
        }

    def node_evaluate(state: SimulationGraphState) -> dict[str, Any]:
        _emit("evaluating_invariants", state)
        from app.simulation.schemas.simulation import InvariantSpec

        req = StartSimulationRequest(**state["request"])
        specs = [InvariantSpec(**s) for s in (state.get("invariant_specs") or [])]
        inv_results = evaluate_invariants(specs, state.get("state_snapshot") or {})
        base_m = PhaseMetricsSchema(**state["baseline_metrics"]) if state.get("baseline_metrics") else None
        fault_m = PhaseMetricsSchema(**state["fault_metrics"]) if state.get("fault_metrics") else None
        rec_res = RecoveryResultSchema(**state["recovery_result"]) if state.get("recovery_result") else None

        override = state.get("verdict_override")
        verdict, reason = determine_verdict(
            baseline_ok=bool(state.get("baseline_ok", False)),
            fault_metrics=fault_m,
            recovery_result=rec_res,
            invariant_results=inv_results,
            scenario_type=req.scenario_type,
            cancelled=bool(state.get("cancelled")),
            policy_error=state.get("policy_reason"),
            execution_unavailable=(override == "execution_unavailable"),
            unsupported=(override == "unsupported"),
        )
        analysis = analyze_simulation_evidence(
            scenario_type=req.scenario_type,
            verdict=verdict,
            verdict_reason=reason,
            baseline_metrics=base_m,
            fault_metrics=fault_m,
            recovery_result=rec_res,
            invariant_results=inv_results,
        )
        return {
            "invariant_results": [r.model_dump() for r in inv_results],
            "verdict": verdict,
            "verdict_reason": reason,
            "analysis": analysis,
        }

    def node_cleanup(state: SimulationGraphState) -> dict[str, Any]:
        _emit("cleanup", state)
        return {"cleaned_up": True}

    def _route_after_policy(state: SimulationGraphState) -> str:
        if state.get("cancelled") or not state.get("allowed"):
            return "evaluate"
        return "execute"

    graph = StateGraph(SimulationGraphState)
    graph.add_node("validate_policy", node_validate_policy)
    graph.add_node("execute", node_execute_experiment)
    graph.add_node("evaluate", node_evaluate)
    graph.add_node("cleanup", node_cleanup)

    graph.add_edge(START, "validate_policy")
    graph.add_conditional_edges(
        "validate_policy",
        _route_after_policy,
        {"execute": "execute", "evaluate": "evaluate"},
    )
    graph.add_edge("execute", "evaluate")
    graph.add_edge("evaluate", "cleanup")
    graph.add_edge("cleanup", END)
    return graph.compile()
