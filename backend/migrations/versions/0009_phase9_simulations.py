"""Phase 9 failure simulation and chaos engineering tables.

Revision ID: 0009_phase9_simulations
Revises: 0008_phase8_verification
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_phase9_simulations"
down_revision = "0008_phase8_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulation_plans",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ready"),
        sa.Column("policy_version", sa.String(length=32), nullable=False, server_default="1.0.0"),
        sa.Column("planning_mode", sa.String(length=32), nullable=False, server_default="deterministic"),
        sa.Column("dependencies_json", sa.JSON(), nullable=False),
        sa.Column("proposals_json", sa.JSON(), nullable=False),
        sa.Column("llm_provider", sa.String(length=40), nullable=True),
        sa.Column("llm_model", sa.String(length=120), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("project_id", "user_id", "snapshot_id", "status"):
        op.create_index(f"ix_simulation_plans_{col}", "simulation_plans", [col])

    op.create_table(
        "simulation_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("simulation_plans.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scenario_type", sa.String(length=64), nullable=False),
        sa.Column("execution_mode", sa.String(length=32), nullable=False, server_default="trusted_fixture"),
        sa.Column("fixture_id", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("target_identifier", sa.String(length=120), nullable=False, server_default="fixture:default"),
        sa.Column("policy_version", sa.String(length=32), nullable=False, server_default="1.0.0"),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=64), nullable=False, server_default="queued"),
        sa.Column("verdict", sa.String(length=48), nullable=False, server_default="inconclusive"),
        sa.Column("verdict_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("analysis_json", sa.JSON(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("celery_task_id", sa.String(length=120), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    for col in ("plan_id", "project_id", "user_id", "snapshot_id", "scenario_type", "idempotency_key", "status", "verdict"):
        op.create_index(f"ix_simulation_jobs_{col}", "simulation_jobs", [col])

    op.create_table(
        "fault_injection_events",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("simulation_id", sa.Uuid(), sa.ForeignKey("simulation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scenario_type", sa.String(length=64), nullable=False),
        sa.Column("target_identifier", sa.String(length=120), nullable=False),
        sa.Column("mechanism", sa.String(length=64), nullable=False),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("activated_at", sa.String(length=64), nullable=True),
        sa.Column("deactivated_at", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("cleaned_up", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fault_injection_events_simulation_id", "fault_injection_events", ["simulation_id"])

    op.create_table(
        "simulation_metrics",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("simulation_id", sa.Uuid(), sa.ForeignKey("simulation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phase", sa.String(length=24), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status_codes_json", sa.JSON(), nullable=False),
        sa.Column("error_rate", sa.Float(), nullable=False, server_default="0"),
        sa.Column("avg_latency_ms", sa.Float(), nullable=True),
        sa.Column("median_latency_ms", sa.Float(), nullable=True),
        sa.Column("p95_latency_ms", sa.Float(), nullable=True),
        sa.Column("p99_latency_ms", sa.Float(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_operations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sample_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tail_latency_reliable", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("measurement_source", sa.String(length=24), nullable=False, server_default="measured"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_simulation_metrics_simulation_id", "simulation_metrics", ["simulation_id"])

    op.create_table(
        "invariant_results",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("simulation_id", sa.Uuid(), sa.ForeignKey("simulation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invariant_id", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("expected_json", sa.JSON(), nullable=False),
        sa.Column("actual_json", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False, server_default=""),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_invariant_results_simulation_id", "invariant_results", ["simulation_id"])

    op.create_table(
        "recovery_results",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("simulation_id", sa.Uuid(), sa.ForeignKey("simulation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fault_removed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("health_restored", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("invariants_restored", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("recovery_mode", sa.String(length=32), nullable=False, server_default="not_tested"),
        sa.Column("recovery_duration_ms", sa.Float(), nullable=True),
        sa.Column("residual_issues_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recovery_results_simulation_id", "recovery_results", ["simulation_id"])

    op.create_table(
        "simulation_artifacts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("simulation_id", sa.Uuid(), sa.ForeignKey("simulation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("artifact_type", sa.String(length=48), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_simulation_artifacts_simulation_id", "simulation_artifacts", ["simulation_id"])


def downgrade() -> None:
    op.drop_table("simulation_artifacts")
    op.drop_table("recovery_results")
    op.drop_table("invariant_results")
    op.drop_table("simulation_metrics")
    op.drop_table("fault_injection_events")
    op.drop_table("simulation_jobs")
    op.drop_table("simulation_plans")
