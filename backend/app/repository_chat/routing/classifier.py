"""Deterministic query classification, intelligent routing, and follow-up rewriting."""

from __future__ import annotations

import re

from app.repository_chat.schemas.chat import QueryClassification

_SYMBOL_RE = re.compile(
    r"\b([A-Z][a-z0-9]+[A-Z][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?|[a-z_][a-zA-Z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*|[a-z_][a-zA-Z0-9_]{2,}\(\))\b"
)
_PRONOUN_RE = re.compile(r"\b(it|its|this|that|they|them|their|that method|this class|that file)\b", re.IGNORECASE)


def rewrite_followup_query(query: str, recent_messages: list[dict[str, str]]) -> str:
    """Resolve simple pronoun references using the latest mentioned symbol/entity."""
    q = (query or "").strip()
    if not q or not recent_messages or not _PRONOUN_RE.search(q):
        return q
    # Scan recent messages in reverse for the most recent PascalCase or dotted symbol
    for msg in reversed(recent_messages[-4:]):
        text = msg.get("content") or ""
        matches = _SYMBOL_RE.findall(text)
        if matches:
            entity = matches[0]
            return f"{q} (referring to {entity})"
    return q


def classify_query(query: str) -> QueryClassification:
    low = (query or "").strip().lower()
    entities = _SYMBOL_RE.findall(query or "")[:6]

    if not low:
        return QueryClassification(
            intent="unsupported_or_ambiguous",
            route="direct_general",
            confidence="low",
            requires_clarification=True,
            reason="Empty question.",
        )

    if any(k in low for k in ("impact", "modify", "what breaks", "blast radius", "dependents", "affected")):
        return QueryClassification(
            intent="change_impact",
            route="impact_traversal",
            entities=entities,
            recommended_tools=["find_symbol", "analyze_change_impact", "search_code"],
            reason="Change-impact question routed to reverse dependency traversal.",
        )
    if any(k in low for k in ("cycle", "circular", "scc", "architecture", "layer", "module", "coupling")):
        return QueryClassification(
            intent="architecture_explanation",
            route="architecture_service",
            entities=entities,
            recommended_tools=["get_architecture_summary", "get_dependency_cycles"],
            reason="Architecture question routed to Phase 11 architecture services.",
        )
    if any(k in low for k in ("verify", "verification", "sandbox", "reproduced", "regression")):
        return QueryClassification(
            intent="verification_explanation",
            route="verification_lookup",
            entities=entities,
            recommended_tools=["get_verification_result"],
            reason="Verification question routed to Phase 8 verification records.",
        )
    if any(k in low for k in ("accessibility", "wcag", "a11y", "responsive", "overflow", "frontend audit", "ui audit")):
        return QueryClassification(
            intent="frontend_audit_explanation",
            route="frontend_audit_lookup",
            entities=entities,
            recommended_tools=["get_frontend_audit_result"],
            reason="UI/accessibility question routed to Phase 10 frontend audit records.",
        )
    if any(k in low for k in ("patch", "generated fix", "diff", "suggested fix")):
        return QueryClassification(
            intent="patch_explanation",
            route="findings_and_rag",
            entities=entities,
            recommended_tools=["get_patch_details", "search_findings"],
            reason="Patch question routed to Phase 7 patch records + findings.",
        )
    if any(k in low for k in ("finding", "vulnerability", "security", "auth", "sql", "secret", "race", "bug", "error")):
        intent = "security_investigation" if any(k in low for k in ("security", "auth", "sql", "secret")) else "bug_investigation"
        return QueryClassification(
            intent=intent,  # type: ignore[arg-type]
            route="findings_and_rag",
            entities=entities,
            recommended_tools=["search_findings", "search_code"],
            reason="Bug/security question routed to existing audit findings + hybrid RAG.",
        )
    if any(k in low for k in ("endpoint", "api route", "request flow", "controller")):
        return QueryClassification(
            intent="api_request_flow",
            route="architecture_service",
            entities=entities,
            recommended_tools=["get_api_endpoints", "search_code"],
            reason="API flow question routed to Phase 3 endpoint discovery + RAG.",
        )
    if any(k in low for k in ("where is", "find symbol", "definition of", "locate")):
        return QueryClassification(
            intent="symbol_lookup",
            route="symbol_search",
            entities=entities,
            recommended_tools=["find_symbol", "search_code"],
            reason="Exact symbol lookup routed to Phase 3 symbol index.",
        )
    if any(k in low for k in ("overview", "summarize", "what does this repo", "structure")):
        return QueryClassification(
            intent="repository_overview",
            route="hybrid_rag",
            entities=entities,
            recommended_tools=["get_repository_overview", "get_api_endpoints"],
            reason="Repository overview routed to metadata overview + endpoints.",
        )
    return QueryClassification(
        intent="code_explanation",
        route="hybrid_rag",
        confidence="medium",
        entities=entities,
        recommended_tools=["search_code", "get_repository_overview"],
        reason="General code explanation routed to Phase 4 hybrid RAG.",
    )
