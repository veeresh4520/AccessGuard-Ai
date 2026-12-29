"""SQLAlchemy models for Phase 9 Failure Simulation and Chaos Engineering."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SimulationPlan(Base):
    __tablename__ = "simulation_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="ready", index=True)
    policy_version: Mapped[str] = mapped_column(String(32), default="1.0.0")
    planning_mode: Mapped[str] = mapped_column(String(32), default="deterministic")
    dependencies_json: Mapped[list] = mapped_column(JSON, default=list)
    proposals_json: Mapped[list] = mapped_column(JSON, default=list)
    llm_provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class SimulationJob(Base):
    __tablename__ = "simulation_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("simulation_plans.id", ondelete="SET NULL"), nullable=True, index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True
    )
    scenario_type: Mapped[str] = mapped_column(String(64), index=True)
    execution_mode: Mapped[str] = mapped_column(String(32), default="trusted_fixture")
    fixture_id: Mapped[str] = mapped_column(String(80), default="")
    target_identifier: Mapped[str] = mapped_column(String(120), default="fixture:default")
    policy_version: Mapped[str] = mapped_column(String(32), default="1.0.0")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    stage: Mapped[str] = mapped_column(String(64), default="queued")
    verdict: Mapped[str] = mapped_column(String(48), default="inconclusive", index=True)
    verdict_reason: Mapped[str] = mapped_column(Text, default="")
    analysis_json: Mapped[dict] = mapped_column(JSON, default=dict)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=2)
    celery_task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FaultInjectionEvent(Base):
    __tablename__ = "fault_injection_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("simulation_jobs.id", ondelete="CASCADE"), index=True
    )
    scenario_type: Mapped[str] = mapped_column(String(64))
    target_identifier: Mapped[str] = mapped_column(String(120))
    mechanism: Mapped[str] = mapped_column(String(64))
    parameters_json: Mapped[dict] = mapped_column(JSON, default=dict)
    activated_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    deactivated_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    cleaned_up: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class SimulationMetric(Base):
    __tablename__ = "simulation_metrics"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("simulation_jobs.id", ondelete="CASCADE"), index=True
    )
    phase: Mapped[str] = mapped_column(String(24))
    request_count: Mapped[int] = mapped_column(Integer, default=0)
    success_count: Mapped[int] = mapped_column(Integer, default=0)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    status_codes_json: Mapped[dict] = mapped_column(JSON, default=dict)
    error_rate: Mapped[float] = mapped_column(Float, default=0.0)
    avg_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    p95_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    p99_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_operations: Mapped[int] = mapped_column(Integer, default=0)
    sample_size: Mapped[int] = mapped_column(Integer, default=0)
    tail_latency_reliable: Mapped[bool] = mapped_column(Boolean, default=False)
    measurement_source: Mapped[str] = mapped_column(String(24), default="measured")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class InvariantResult(Base):
    __tablename__ = "invariant_results"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("simulation_jobs.id", ondelete="CASCADE"), index=True
    )
    invariant_id: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(24))
    expected_json: Mapped[dict] = mapped_column(JSON, default=dict)
    actual_json: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence: Mapped[str] = mapped_column(Text, default="")
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class RecoveryResult(Base):
    __tablename__ = "recovery_results"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("simulation_jobs.id", ondelete="CASCADE"), index=True
    )
    fault_removed: Mapped[bool] = mapped_column(Boolean, default=False)
    health_restored: Mapped[bool] = mapped_column(Boolean, default=False)
    invariants_restored: Mapped[bool] = mapped_column(Boolean, default=False)
    recovery_mode: Mapped[str] = mapped_column(String(32), default="not_tested")
    recovery_duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    residual_issues_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class SimulationArtifact(Base):
    __tablename__ = "simulation_artifacts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("simulation_jobs.id", ondelete="CASCADE"), index=True
    )
    artifact_type: Mapped[str] = mapped_column(String(48))
    sha256_hash: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
