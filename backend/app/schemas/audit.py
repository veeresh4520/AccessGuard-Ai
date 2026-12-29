import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuditStartRequest(BaseModel):
    use_llm: bool = True
    run_scanners: bool = True
    max_tasks: int = Field(default=8, ge=1, le=20)
    token_budget: int | None = Field(default=None, ge=1000, le=200000)


class AuditResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    status: str
    stage: str
    config_json: dict[str, Any]
    llm_provider: str
    llm_model: str | None
    coverage_json: dict[str, Any]
    total_candidate_findings: int
    total_findings: int
    rejected_findings: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    total_requests: int
    duration_ms: float | None
    error_code: str | None
    error_message: str | None
    retry_count: int
    max_retries: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    audit_id: uuid.UUID
    agent_name: str
    prompt_name: str
    prompt_version: str
    prompt_checksum: str
    llm_provider: str
    llm_model: str | None
    status: str
    findings_count: int
    prompt_tokens: int
    completion_tokens: int
    token_measurement: str
    duration_ms: float | None
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    audit_id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    fingerprint: str
    category: str
    title: str
    description: str
    severity: str
    evidence_status: str
    confidence: str
    runtime_verification_status: str
    triage_status: str = "open"
    triage_version: int = 1
    relative_path: str
    start_line: int
    end_line: int
    original_excerpt: str
    related_locations: list[Any]
    root_cause: str
    failure_explanation: str
    trigger_conditions: str
    failure_scenario: str
    impact: str
    suggested_fix: str
    suggested_code: str
    affected_symbols: list[Any]
    suggested_tests: list[Any]
    scanner_evidence: list[Any]
    agent_name: str
    prompt_version: str
    llm_model: str | None
    limitations: str
    created_at: datetime


class FindingEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    finding_id: uuid.UUID
    evidence_type: str
    relative_path: str
    start_line: int
    end_line: int
    excerpt: str
    metadata_json: dict[str, Any]
    created_at: datetime


class PaginatedFindingsResponse(BaseModel):
    items: list[FindingResponse]
    total: int
    limit: int
    offset: int
    has_more: bool


class TriageUpdateRequest(BaseModel):
    status: str = Field(min_length=2, max_length=32)
    reason: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=2000)
    expected_version: int | None = Field(default=None, ge=1)


class TriageEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    finding_id: uuid.UUID
    audit_id: uuid.UUID
    user_id: uuid.UUID | None
    previous_status: str
    new_status: str
    reason: str
    notes: str
    created_at: datetime
