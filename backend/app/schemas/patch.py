import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PatchJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    audit_id: uuid.UUID
    finding_id: uuid.UUID
    snapshot_id: uuid.UUID
    status: str
    stage: str
    revision_attempts: int
    max_revisions: int
    llm_provider: str
    llm_model: str | None
    total_tokens: int
    duration_ms: float | None
    error_code: str | None
    error_message: str | None
    retry_count: int
    max_retries: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class PatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patch_job_id: uuid.UUID
    finding_id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    version_number: int
    parent_patch_id: uuid.UUID | None
    validation_status: str
    review_status: str
    runtime_verification_status: str
    root_cause: str
    repair_strategy: str
    plan_json: dict[str, Any]
    unified_diff: str
    files_changed_count: int
    lines_added: int
    lines_removed: int
    static_validation_json: dict[str, Any]
    critic_review_json: dict[str, Any]
    impact_json: dict[str, Any]
    suggested_tests: list[Any]
    llm_provider: str
    llm_model: str | None
    prompt_version: str
    token_usage_json: dict[str, Any]
    reviewer_notes: str
    reviewed_at: datetime | None
    created_at: datetime


class PatchChangedFileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patch_id: uuid.UUID
    file_path: str
    original_hash: str
    candidate_hash: str
    lines_added: int
    lines_removed: int
    syntax_check_status: str
    syntax_errors_before: int
    syntax_errors_after: int


class PatchUserReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: str = Field(default="", max_length=2000)
