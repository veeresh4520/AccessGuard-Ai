"""Phase 8 sandbox execution & automated fix verification database models."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class VerificationJob(Base):
    __tablename__ = "verification_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True, nullable=False)
    finding_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("findings.id", ondelete="CASCADE"), index=True, nullable=False)
    patch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("patches.id", ondelete="CASCADE"), index=True, nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), default="untrusted_repository", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True, nullable=False)
    stage: Mapped[str] = mapped_column(String(64), default="validating_request", nullable=False)
    verdict: Mapped[str] = mapped_column(String(40), default="inconclusive", index=True, nullable=False)
    verdict_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    environment_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    security_policy_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    original_snapshot_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    patch_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    candidate_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    test_artifact_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    baseline_build_status: Mapped[str] = mapped_column(String(32), default="not_run", nullable=False)
    patched_build_status: Mapped[str] = mapped_column(String(32), default="not_run", nullable=False)
    comparison_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    analysis_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    logs_sanitized: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    celery_task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SandboxExecution(Base):
    __tablename__ = "sandbox_executions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    verification_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("verification_jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    target: Mapped[str] = mapped_column(String(24), nullable=False)  # original | patched
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    runtime_image: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timed_out: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    resource_limits_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    logs_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)


class VerificationTestResult(Base):
    __tablename__ = "verification_test_results"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    verification_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("verification_jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    target: Mapped[str] = mapped_column(String(24), nullable=False)  # original | patched
    stage: Mapped[str] = mapped_column(String(32), nullable=False)  # reproduction | regression | boundary
    suite_name: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    test_name: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # passed | failed | skipped | error
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    failure_type: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)


class VerificationArtifact(Base):
    __tablename__ = "verification_artifacts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    verification_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("verification_jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    artifact_type: Mapped[str] = mapped_column(String(40), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
