"""Phase 7 AI-powered patch generation, validation, versioning, and human review models."""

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
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PatchGenerationJob(Base):
    __tablename__ = "patch_generation_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    audit_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("audits.id", ondelete="CASCADE"), index=True, nullable=False)
    finding_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("findings.id", ondelete="CASCADE"), index=True, nullable=False)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True, nullable=False)
    stage: Mapped[str] = mapped_column(String(64), default="validating_request", nullable=False)
    revision_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_revisions: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    llm_provider: Mapped[str] = mapped_column(String(40), default="disabled", nullable=False)
    llm_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    celery_task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Patch(Base):
    __tablename__ = "patches"
    __table_args__ = (
        UniqueConstraint("finding_id", "version_number", name="uq_patches_finding_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    patch_job_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("patch_generation_jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    finding_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("findings.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_patch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("patches.id", ondelete="SET NULL"), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(32), default="draft", index=True, nullable=False)
    review_status: Mapped[str] = mapped_column(String(24), default="pending", index=True, nullable=False)
    runtime_verification_status: Mapped[str] = mapped_column(String(24), default="not_executed", nullable=False)
    root_cause: Mapped[str] = mapped_column(Text, default="", nullable=False)
    repair_strategy: Mapped[str] = mapped_column(Text, default="", nullable=False)
    plan_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    unified_diff: Mapped[str] = mapped_column(Text, default="", nullable=False)
    files_changed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lines_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lines_removed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    static_validation_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    critic_review_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    impact_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    suggested_tests: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    llm_provider: Mapped[str] = mapped_column(String(40), default="disabled", nullable=False)
    llm_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(20), default="v1", nullable=False)
    token_usage_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    reviewer_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)


class PatchEdit(Base):
    __tablename__ = "patch_edits"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    patch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("patches.id", ondelete="CASCADE"), index=True, nullable=False)
    edit_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    expected_file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_original_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    replacement_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    change_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    validation_status: Mapped[str] = mapped_column(String(24), default="valid", nullable=False)
    validation_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)


class PatchChangedFile(Base):
    __tablename__ = "patch_changed_files"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    patch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("patches.id", ondelete="CASCADE"), index=True, nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    original_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    lines_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lines_removed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    syntax_check_status: Mapped[str] = mapped_column(String(32), default="skipped", nullable=False)
    syntax_errors_before: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    syntax_errors_after: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class PatchReview(Base):
    __tablename__ = "patch_reviews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    patch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("patches.id", ondelete="CASCADE"), index=True, nullable=False)
    reviewer_type: Mapped[str] = mapped_column(String(24), nullable=False)  # critic_agent | user
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    observations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
