import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class VerificationStartRequest(BaseModel):
    execution_mode: Literal["trusted_fixture", "untrusted_repository"] = "untrusted_repository"
    authorized: bool = False


class VerificationJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    finding_id: uuid.UUID
    patch_id: uuid.UUID
    execution_mode: str
    status: str
    stage: str
    verdict: str
    verdict_reason: str
    environment_id: str | None
    security_policy_version: str
    baseline_build_status: str
    patched_build_status: str
    comparison_json: dict[str, Any]
    analysis_summary: str
    duration_ms: float | None
    error_code: str | None
    error_message: str | None
    retry_count: int
    max_retries: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class VerificationTestResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    target: str
    stage: str
    suite_name: str
    test_name: str
    status: str
    duration_ms: float
    failure_type: str
    error_message: str
