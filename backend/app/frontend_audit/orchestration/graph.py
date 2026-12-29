"""Bounded LangGraph StateGraph orchestration for Phase 10 Frontend & Accessibility Auditing."""

from __future__ import annotations

from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from app.frontend_audit.agents.critic import review_frontend_findings
from app.frontend_audit.fixtures.synthetic_frontends import get_frontend_fixture
from app.frontend_audit.policies.security_policy import validate_frontend_audit_policy
from app.frontend_audit.scanners.html_a11y_scanner import scan_html_document
from app.frontend_audit.schemas.frontend_audit import (
    CreateFrontendAuditRequest,
    DiscoveredRoute,
    FrontendFindingCandidate,
    PerformanceMetricsSchema,
)


class FrontendAuditGraphState(TypedDict, total=False):
    request: dict[str, Any]
    allowed: bool
    status_override: str | None
    policy_reason: str | None
    routes: list[dict[str, Any]]
    raw_findings: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    rejected: list[dict[str, str]]
    performance: list[dict[str, Any]]
    visual_ai_status: str
    cancelled: bool
    cleaned_up: bool


def build_frontend_audit_graph(
    *,
    is_cancelled: Callable[[], bool] = lambda: False,
    on_stage: Callable[[str], None] | None = None,
):
    def _emit(stage: str) -> None:
        if on_stage is not None:
            on_stage(stage)

    def node_validate_policy(state: FrontendAuditGraphState) -> dict[str, Any]:
        _emit("validating_policy")
        req = CreateFrontendAuditRequest(**state["request"])
        allowed, override, reason = validate_frontend_audit_policy(req)
        return {
            "allowed": allowed,
            "status_override": override,
            "policy_reason": reason,
            "cancelled": is_cancelled(),
        }

    def node_scan_fixture(state: FrontendAuditGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled():
            return {"cancelled": True}
        _emit("scanning_accessibility_and_responsive")
        req = CreateFrontendAuditRequest(**state["request"])
        fixture_id = req.fixture_id or "a11y_buggy_form"
        fixture = get_frontend_fixture(fixture_id)
        if fixture is None:
            return {"allowed": False, "status_override": "unsupported", "policy_reason": f"Unknown fixture '{fixture_id}'."}

        known_routes: set[str] = set(fixture["known_routes"])
        routes_out: list[dict[str, Any]] = []
        raw: list[dict[str, Any]] = []
        perf: list[dict[str, Any]] = []

        for page in fixture["pages"][: req.max_routes]:
            if is_cancelled():
                return {"cancelled": True, "routes": routes_out, "raw_findings": raw}
            routes_out.append(
                DiscoveredRoute(
                    route_path=page["route"],
                    source_file=page["source_path"],
                    route_type="static",
                    status="visited",
                    http_status=200,
                ).model_dump()
            )
            found = scan_html_document(
                page["html"],
                route=page["route"],
                source_path=page["source_path"],
                known_routes=known_routes,
            )
            raw.extend(f.model_dump() for f in found)
            perf.append(
                PerformanceMetricsSchema(
                    route=page["route"],
                    viewport="desktop-1440",
                    browser_version="static-html-scanner",
                    measurement_method="unavailable",
                    note="Python Playwright not installed in backend venv; laboratory Web Vitals unavailable.",
                ).model_dump()
            )

        return {
            "routes": routes_out,
            "raw_findings": raw,
            "performance": perf,
            "visual_ai_status": "unavailable_text_only_model" if req.enable_visual_ai else "disabled",
        }

    def node_critic_and_dedupe(state: FrontendAuditGraphState) -> dict[str, Any]:
        _emit("reviewing_and_deduplicating")
        cands = [FrontendFindingCandidate(**r) for r in (state.get("raw_findings") or [])]
        kept, rejected = review_frontend_findings(cands)
        return {
            "findings": [k.model_dump() for k in kept],
            "rejected": rejected,
        }

    def node_cleanup(state: FrontendAuditGraphState) -> dict[str, Any]:
        _emit("cleanup")
        return {"cleaned_up": True}

    def _route_after_policy(state: FrontendAuditGraphState) -> str:
        if state.get("cancelled") or not state.get("allowed"):
            return "cleanup"
        return "scan"

    def _route_after_scan(state: FrontendAuditGraphState) -> str:
        if state.get("cancelled") or not state.get("allowed", True):
            return "cleanup"
        return "critic"

    graph = StateGraph(FrontendAuditGraphState)
    graph.add_node("validate_policy", node_validate_policy)
    graph.add_node("scan", node_scan_fixture)
    graph.add_node("critic", node_critic_and_dedupe)
    graph.add_node("cleanup", node_cleanup)

    graph.add_edge(START, "validate_policy")
    graph.add_conditional_edges("validate_policy", _route_after_policy, {"scan": "scan", "cleanup": "cleanup"})
    graph.add_conditional_edges("scan", _route_after_scan, {"critic": "critic", "cleanup": "cleanup"})
    graph.add_edge("critic", "cleanup")
    graph.add_edge("cleanup", END)
    return graph.compile()
