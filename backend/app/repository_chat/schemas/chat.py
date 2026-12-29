"""Strict Pydantic v2 schemas for Phase 12 Repository AI Chat & Agentic RAG."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

QueryIntent = Literal[
    "repository_overview",
    "code_explanation",
    "symbol_lookup",
    "architecture_explanation",
    "api_request_flow",
    "auth_explanation",
    "bug_investigation",
    "security_investigation",
    "performance_investigation",
    "change_impact",
    "dependency_analysis",
    "finding_explanation",
    "patch_explanation",
    "verification_explanation",
    "frontend_audit_explanation",
    "general_programming",
    "unsupported_or_ambiguous",
]

RetrievalRoute = Literal[
    "symbol_search",
    "hybrid_rag",
    "architecture_service",
    "impact_traversal",
    "findings_and_rag",
    "verification_lookup",
    "frontend_audit_lookup",
    "direct_general",
    "agentic_multi_tool",
]


class QueryClassification(BaseModel):
    intent: QueryIntent
    route: RetrievalRoute
    confidence: Literal["high", "medium", "low"] = "high"
    entities: list[str] = Field(default_factory=list)
    recommended_tools: list[str] = Field(default_factory=list)
    reason: str = ""
    requires_clarification: bool = False


class ChatToolTraceSchema(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result_count: int = 0
    status: Literal["ok", "empty", "error", "blocked"] = "ok"
    duration_ms: float = 0.0
    summary: str = ""


class ChatCitationSchema(BaseModel):
    citation_id: str
    snapshot_id: str
    evidence_type: Literal[
        "source_chunk",
        "symbol",
        "finding",
        "patch",
        "verification",
        "architecture",
        "frontend_audit",
    ] = "source_chunk"
    relative_path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    symbol_name: str | None = None
    excerpt: str = ""
    validated: bool = True
    validation_note: str = ""


class CreateConversationRequest(BaseModel):
    snapshot_id: uuid.UUID
    title: str = Field(default="New repository chat", min_length=1, max_length=160)
    context_ref: dict[str, Any] | None = None


class UpdateConversationRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    snapshot_id: uuid.UUID | None = None


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    use_llm: bool = False
    idempotency_key: str | None = Field(default=None, max_length=120)
    max_tool_calls: int = Field(default=4, ge=1, le=6)


class ChatFeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    comment: str = Field(default="", max_length=500)
