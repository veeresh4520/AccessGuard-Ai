"""Strict Pydantic schemas for agent plans, candidate findings, and critic reviews."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SeverityLiteral = Literal["critical", "high", "medium", "low", "informational"]
ConfidenceLiteral = Literal["high", "medium", "low"]
EvidenceStatusLiteral = Literal["suspected", "evidence_supported", "rejected", "insufficient_evidence"]
SpecialistLiteral = Literal["bug_detection", "security", "edge_case", "performance"]


class AuditTaskSpec(BaseModel):
    task_id: str
    agent_name: SpecialistLiteral
    objective: str = Field(min_length=4, max_length=500)
    target_files: list[str] = Field(default_factory=list, max_length=20)
    retrieval_queries: list[str] = Field(default_factory=list, max_length=8)
    priority: int = Field(default=2, ge=1, le=3)
    token_budget: int = Field(default=4000, ge=256, le=20000)


class CandidateFindingSchema(BaseModel):
    source_type: Literal["scanner", "agent"] = "agent"
    agent_name: str
    category: str = Field(min_length=2, max_length=60)
    title: str = Field(min_length=3, max_length=240)
    severity: SeverityLiteral = "medium"
    confidence: ConfidenceLiteral = "medium"
    relative_path: str = Field(min_length=1, max_length=1024)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    original_excerpt: str = ""
    root_cause: str = ""
    failure_explanation: str = ""
    trigger_conditions: str = ""
    failure_scenario: str = ""
    impact: str = ""
    suggested_fix: str = ""
    suggested_code: str = ""
    affected_symbols: list[str] = Field(default_factory=list)
    suggested_tests: list[str] = Field(default_factory=list)
    scanner_evidence: list[dict[str, Any]] = Field(default_factory=list)
    prompt_version: str = "v1"
    llm_model: str | None = None
    limitations: str = "Static analysis only; runtime verification pending."
    fingerprint: str = ""


class CriticReviewDecision(BaseModel):
    fingerprint: str
    decision: Literal["accept", "reject", "insufficient_evidence", "downgrade"]
    reviewed_severity: SeverityLiteral | None = None
    rationale: str = ""
    contradictory_evidence: str = ""
