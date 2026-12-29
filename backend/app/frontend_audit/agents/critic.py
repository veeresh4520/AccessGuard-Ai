"""Deterministic Frontend Critic Agent — validates evidence & deduplicates without overriding scanners."""

from __future__ import annotations

from app.frontend_audit.scanners.html_a11y_scanner import deduplicate_frontend_findings
from app.frontend_audit.schemas.frontend_audit import FrontendFindingCandidate


def review_frontend_findings(
    candidates: list[FrontendFindingCandidate],
) -> tuple[list[FrontendFindingCandidate], list[dict[str, str]]]:
    """Filter unsupported claims, deduplicate component occurrences, keep deterministic evidence."""
    kept: list[FrontendFindingCandidate] = []
    rejected: list[dict[str, str]] = []

    for c in candidates:
        if not c.dom_evidence and c.evidence_status == "confirmed_observation":
            rejected.append({"title": c.title, "reason": "Missing DOM evidence for confirmed observation."})
            continue
        if not c.reproduction_steps:
            c.reproduction_steps = [f"Open route {c.route} ({c.viewport}) and inspect {c.element_locator or 'element'}."]
        kept.append(c)

    deduped = deduplicate_frontend_findings(kept)
    return deduped, rejected
