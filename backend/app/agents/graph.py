"""Real LangGraph StateGraph orchestration for AccessGuard AI Phase 5 multi-agent audits."""

from __future__ import annotations

import operator
import uuid
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.evidence_validator import (
    compute_finding_fingerprint,
    deduplicate_findings,
    summarize_coverage,
    validate_candidate_against_snapshot,
)
from app.agents.schemas import AuditTaskSpec, CandidateFindingSchema
from app.agents.specialists import (
    run_critic_agent,
    run_specialist_agent,
    run_supervisor_planning,
)
from app.agents.tools import AgentToolkit
from app.llm.base import LLMProvider
from app.llm.circuit_breaker import CircuitBreaker
from app.llm.rate_limiter import RedisRateLimiter
from app.llm.retry_policy import RetryPolicy
from app.llm.usage_tracker import UsageTracker
from app.models.source_file import SourceFile
from app.scanners.runner import run_all_scanners


class AuditGraphState(TypedDict, total=False):
    audit_id: str
    project_id: str
    snapshot_id: str
    user_id: str
    eligible_files: list[str]
    overview: dict[str, Any]
    scanner_results: list[dict[str, Any]]
    scanner_findings: list[dict[str, Any]]
    planned_tasks: list[dict[str, Any]]
    candidate_findings: Annotated[list[dict[str, Any]], operator.add]
    agent_runs: Annotated[list[dict[str, Any]], operator.add]
    reviewed_files: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]
    deduplicated_findings: list[dict[str, Any]]
    invalid_candidates: list[dict[str, Any]]
    critic_decisions: list[dict[str, Any]]
    coverage: dict[str, Any]
    cancelled: bool


def build_audit_graph(
    *,
    db: Session,
    snapshot_id: uuid.UUID,
    snapshot_root: Path | None,
    provider: LLMProvider | None,
    rate_limiter: RedisRateLimiter | None = None,
    retry_policy: RetryPolicy | None = None,
    circuit_breaker: CircuitBreaker | None = None,
    usage_tracker: UsageTracker | None = None,
    max_tasks: int = 8,
    max_output_tokens: int = 1200,
    scanner_enabled: bool = True,
    scanner_timeout_seconds: int = 60,
    max_workers: int = 2,
    is_cancelled=lambda: False,
    on_checkpoint=None,
):
    """Compile and return the LangGraph StateGraph for a single audit run."""
    step_counter = {"n": 0}
    toolkit = AgentToolkit(db, snapshot_id, snapshot_root)

    def _checkpoint(node_name: str, state: AuditGraphState) -> None:
        if on_checkpoint is None:
            return
        step_counter["n"] += 1
        on_checkpoint(
            node_name,
            step_counter["n"],
            {
                "node": node_name,
                "planned_tasks": len(state.get("planned_tasks") or []),
                "candidates": len(state.get("candidate_findings") or []),
                "cancelled": bool(state.get("cancelled")),
            },
        )

    def node_collect_overview(state: AuditGraphState) -> dict[str, Any]:
        if is_cancelled():
            return {"cancelled": True}
        # Load full non-excluded file set for accurate scanner/evidence validation
        files = list(
            db.execute(
                select(SourceFile.relative_path)
                .where(SourceFile.snapshot_id == snapshot_id, SourceFile.is_excluded.is_(False))
                .order_by(SourceFile.relative_path.asc())
            ).scalars()
        )
        overview = toolkit.get_repository_overview()
        _checkpoint("collect_overview", {**state, "overview": overview})
        return {"eligible_files": files, "overview": overview, "cancelled": False}

    def node_run_scanners(state: AuditGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled():
            return {"cancelled": True}
        eligible = state.get("eligible_files") or []
        raw_results = (
            run_all_scanners(
                snapshot_root,
                eligible,
                timeout_seconds=scanner_timeout_seconds,
                enabled=scanner_enabled,
            )
            if snapshot_root
            else []
        )
        results_dicts: list[dict[str, Any]] = []
        scanner_candidates: list[dict[str, Any]] = []
        flat_findings: list[dict[str, Any]] = []

        for r in raw_results:
            r_findings = [
                {
                    "scanner": f.scanner,
                    "rule_id": f.rule_id,
                    "category": f.category,
                    "severity": f.severity,
                    "title": f.title,
                    "message": f.message,
                    "relative_path": f.relative_path,
                    "start_line": f.start_line,
                    "end_line": f.end_line,
                    "excerpt": f.excerpt,
                    "confidence": f.confidence,
                    "metadata": f.metadata,
                }
                for f in r.findings
            ]
            flat_findings.extend(r_findings)
            results_dicts.append(
                {
                    "scanner": r.scanner,
                    "version": r.version,
                    "status": r.status,
                    "files_scanned": r.files_scanned,
                    "duration_ms": r.duration_ms,
                    "error": r.error,
                    "findings": r_findings,
                }
            )
            for f in r.findings:
                cand = CandidateFindingSchema(
                    source_type="scanner",
                    agent_name=f"scanner:{f.scanner}",
                    category=f.category,
                    title=f.title,
                    severity=f.severity,
                    confidence=f.confidence,
                    relative_path=f.relative_path,
                    start_line=f.start_line,
                    end_line=f.end_line,
                    original_excerpt=f.excerpt,
                    root_cause=f.message,
                    failure_explanation=f"Detected deterministically by {f.scanner} rule `{f.rule_id}`.",
                    trigger_conditions="Static pattern match in snapshot source.",
                    failure_scenario="Requires manual verification against surrounding application logic.",
                    impact="Depends on runtime reachability and surrounding controls.",
                    suggested_fix="Review and remediate according to framework security/reliability best practices.",
                    scanner_evidence=[{"scanner": f.scanner, "rule_id": f.rule_id, **f.metadata}],
                    prompt_version="deterministic",
                    llm_model=None,
                )
                cand.fingerprint = compute_finding_fingerprint(cand)
                scanner_candidates.append(cand.model_dump())

        toolkit.scanner_findings = flat_findings
        _checkpoint("run_scanners", {**state, "candidate_findings": scanner_candidates})
        return {
            "scanner_results": results_dicts,
            "scanner_findings": flat_findings,
            "candidate_findings": scanner_candidates,
        }

    def node_supervisor_plan(state: AuditGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled():
            return {"cancelled": True}
        specs = run_supervisor_planning(
            overview=state.get("overview") or {},
            scanner_findings=state.get("scanner_findings") or [],
            max_tasks=max_tasks,
        )
        planned = [s.model_dump() for s in specs]
        _checkpoint("supervisor_plan", {**state, "planned_tasks": planned})
        return {"planned_tasks": planned}

    def node_specialist_analysis(state: AuditGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled():
            return {"cancelled": True}
        specs = [AuditTaskSpec(**t) for t in (state.get("planned_tasks") or [])]

        def _exec_one(spec: AuditTaskSpec):
            # Each worker uses its own toolkit wrapper with read-only DB calls kept bounded
            return run_specialist_agent(
                task=spec,
                toolkit=toolkit,
                provider=provider,
                max_output_tokens=max_output_tokens,
                rate_limiter=rate_limiter,
                retry_policy=retry_policy,
                circuit_breaker=circuit_breaker,
                usage_tracker=usage_tracker,
            )

        all_cands: list[dict[str, Any]] = []
        all_runs: list[dict[str, Any]] = []
        all_reviewed: list[str] = []
        all_errors: list[str] = []

        for spec in specs:
            if is_cancelled():
                return {
                    "cancelled": True,
                    "candidate_findings": all_cands,
                    "agent_runs": all_runs,
                    "reviewed_files": all_reviewed,
                    "errors": all_errors,
                }
            cands, run_rec, rev = _exec_one(spec)
            all_cands.extend(c.model_dump() for c in cands)
            all_runs.append(run_rec)
            all_reviewed.extend(sorted(rev))
            if run_rec.get("error_message"):
                all_errors.append(f"{spec.agent_name}: {run_rec['error_message']}")

        _checkpoint("specialist_analysis", {**state, "candidate_findings": all_cands})
        return {
            "candidate_findings": all_cands,
            "agent_runs": all_runs,
            "reviewed_files": all_reviewed,
            "errors": all_errors,
        }

    def node_validate_and_deduplicate(state: AuditGraphState) -> dict[str, Any]:
        known = set(state.get("eligible_files") or [])
        valid_schemas: list[CandidateFindingSchema] = []
        invalid: list[dict[str, Any]] = []

        for raw in state.get("candidate_findings") or []:
            cand = CandidateFindingSchema(**raw)
            ok, reason, verified_excerpt = validate_candidate_against_snapshot(cand, snapshot_root, known)
            if not ok:
                invalid.append({"candidate": raw, "reason": reason})
                continue
            cand.original_excerpt = verified_excerpt
            valid_schemas.append(cand)

        kept, dupes = deduplicate_findings(valid_schemas)
        for d, reason in dupes:
            invalid.append({"candidate": d.model_dump(), "reason": reason, "duplicate": True})

        _checkpoint("validate_and_deduplicate", state)
        return {
            "deduplicated_findings": [k.model_dump() for k in kept],
            "invalid_candidates": invalid,
        }

    def node_critic_review(state: AuditGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled():
            return {"cancelled": True}
        schemas = [CandidateFindingSchema(**d) for d in (state.get("deduplicated_findings") or [])]
        decisions, run_rec = run_critic_agent(
            candidates=schemas,
            toolkit=toolkit,
            provider=provider,
            max_output_tokens=max_output_tokens,
            rate_limiter=rate_limiter,
            retry_policy=retry_policy,
            circuit_breaker=circuit_breaker,
            usage_tracker=usage_tracker,
        )
        cov = summarize_coverage(
            eligible_files=state.get("eligible_files") or [],
            scanner_results=state.get("scanner_results") or [],
            reviewed_files=set(state.get("reviewed_files") or []),
            llm_enabled=provider is not None,
        )
        _checkpoint("critic_review", state)
        critic_errors = [f"critic: {run_rec['error_message']}"] if run_rec.get("error_message") else []
        return {
            "critic_decisions": [d.model_dump() for d in decisions],
            "agent_runs": [run_rec],
            "coverage": cov,
            "errors": critic_errors,
        }

    def _route_after_cancel(state: AuditGraphState) -> str:
        return END if state.get("cancelled") else "continue"

    graph = StateGraph(AuditGraphState)
    graph.add_node("collect_overview", node_collect_overview)
    graph.add_node("run_scanners", node_run_scanners)
    graph.add_node("supervisor_plan", node_supervisor_plan)
    graph.add_node("specialist_analysis", node_specialist_analysis)
    graph.add_node("validate_and_deduplicate", node_validate_and_deduplicate)
    graph.add_node("critic_review", node_critic_review)

    graph.add_edge(START, "collect_overview")
    graph.add_conditional_edges("collect_overview", _route_after_cancel, {"continue": "run_scanners", END: END})
    graph.add_conditional_edges("run_scanners", _route_after_cancel, {"continue": "supervisor_plan", END: END})
    graph.add_conditional_edges("supervisor_plan", _route_after_cancel, {"continue": "specialist_analysis", END: END})
    graph.add_conditional_edges(
        "specialist_analysis", _route_after_cancel, {"continue": "validate_and_deduplicate", END: END}
    )
    graph.add_edge("validate_and_deduplicate", "critic_review")
    graph.add_edge("critic_review", END)

    return graph.compile(), toolkit
