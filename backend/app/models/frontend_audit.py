"""SQLAlchemy models for Phase 10 UI/UX & Accessibility Auditing."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class FrontendAudit(Base):
    __tablename__ = "frontend_audits"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True
    )
    execution_mode: Mapped[str] = mapped_column(String(32), default="trusted_fixture")
    fixture_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    framework: Mapped[str] = mapped_column(String(60), default="unknown")
    policy_version: Mapped[str] = mapped_column(String(32), default="1.0.0")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    stage: Mapped[str] = mapped_column(String(64), default="queued")
    visual_ai_status: Mapped[str] = mapped_column(String(64), default="disabled")
    total_routes: Mapped[int] = mapped_column(Integer, default=0)
    total_findings: Mapped[int] = mapped_column(Integer, default=0)
    rejected_findings: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=2)
    celery_task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FrontendRouteRecord(Base):
    __tablename__ = "frontend_routes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    frontend_audit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("frontend_audits.id", ondelete="CASCADE"), index=True
    )
    route_path: Mapped[str] = mapped_column(String(512))
    source_file: Mapped[str] = mapped_column(String(1024), default="")
    route_type: Mapped[str] = mapped_column(String(32), default="static")
    status: Mapped[str] = mapped_column(String(32), default="discovered")
    skip_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)


class FrontendAuditFinding(Base):
    __tablename__ = "frontend_audit_findings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    frontend_audit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("frontend_audits.id", ondelete="CASCADE"), index=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(48), index=True)
    rule_id: Mapped[str] = mapped_column(String(80), index=True)
    severity: Mapped[str] = mapped_column(String(24), index=True)
    confidence: Mapped[str] = mapped_column(String(24), default="high")
    title: Mapped[str] = mapped_column(String(240))
    route: Mapped[str] = mapped_column(String(512))
    viewport: Mapped[str] = mapped_column(String(40), default="desktop-1440")
    element_locator: Mapped[str] = mapped_column(String(512), default="")
    dom_evidence: Mapped[str] = mapped_column(Text, default="")
    expected_behavior: Mapped[str] = mapped_column(Text, default="")
    observed_behavior: Mapped[str] = mapped_column(Text, default="")
    reproduction_steps_json: Mapped[list] = mapped_column(JSON, default=list)
    source_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_mapping_confidence: Mapped[str] = mapped_column(String(24), default="unresolved")
    user_impact: Mapped[str] = mapped_column(Text, default="")
    suggested_correction: Mapped[str] = mapped_column(Text, default="")
    wcag_references_json: Mapped[list] = mapped_column(JSON, default=list)
    evidence_status: Mapped[str] = mapped_column(String(32), default="confirmed_observation")
    manual_review_required: Mapped[bool] = mapped_column(Boolean, default=True)
    affected_routes_json: Mapped[list] = mapped_column(JSON, default=list)
    affected_viewports_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class FrontendPerformanceMeasurement(Base):
    __tablename__ = "frontend_performance_measurements"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    frontend_audit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("frontend_audits.id", ondelete="CASCADE"), index=True
    )
    route: Mapped[str] = mapped_column(String(512))
    viewport: Mapped[str] = mapped_column(String(40))
    browser_version: Mapped[str] = mapped_column(String(80), default="unavailable")
    measurement_method: Mapped[str] = mapped_column(String(32), default="unavailable")
    metrics_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class FrontendArtifact(Base):
    __tablename__ = "frontend_artifacts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    frontend_audit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("frontend_audits.id", ondelete="CASCADE"), index=True
    )
    artifact_type: Mapped[str] = mapped_column(String(48))
    sha256_hash: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
