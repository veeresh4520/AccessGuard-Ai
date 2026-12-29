"""Phase 8 sandbox execution & automated fix verification tables.

Revision ID: 0008_phase8_verification
Revises: 0007_phase7_patch_engine
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_phase8_verification"
down_revision = "0007_phase7_patch_engine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "verification_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finding_id", sa.Uuid(), sa.ForeignKey("findings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patch_id", sa.Uuid(), sa.ForeignKey("patches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("execution_mode", sa.String(length=32), nullable=False, server_default="untrusted_repository"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=64), nullable=False, server_default="validating_request"),
        sa.Column("verdict", sa.String(length=40), nullable=False, server_default="inconclusive"),
        sa.Column("verdict_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("environment_id", sa.String(length=120), nullable=True),
        sa.Column("security_policy_version", sa.String(length=32), nullable=False, server_default="1.0.0"),
        sa.Column("original_snapshot_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("patch_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("candidate_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("test_artifact_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("baseline_build_status", sa.String(length=32), nullable=False, server_default="not_run"),
        sa.Column("patched_build_status", sa.String(length=32), nullable=False, server_default="not_run"),
        sa.Column("comparison_json", sa.JSON(), nullable=False),
        sa.Column("analysis_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("logs_sanitized", sa.Text(), nullable=False, server_default=""),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("celery_task_id", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    for col in ("project_id", "user_id", "snapshot_id", "finding_id", "patch_id", "status", "verdict"):
        op.create_index(f"ix_verification_jobs_{col}", "verification_jobs", [col])

    op.create_table(
        "sandbox_executions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("verification_id", sa.Uuid(), sa.ForeignKey("verification_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target", sa.String(length=24), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("runtime_image", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("timed_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("resource_limits_json", sa.JSON(), nullable=False),
        sa.Column("logs_excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sandbox_executions_verification_id", "sandbox_executions", ["verification_id"])

    op.create_table(
        "verification_test_results",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("verification_id", sa.Uuid(), sa.ForeignKey("verification_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target", sa.String(length=24), nullable=False),
        sa.Column("stage", sa.String(length=32), nullable=False),
        sa.Column("suite_name", sa.String(length=240), nullable=False, server_default=""),
        sa.Column("test_name", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("failure_type", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verification_test_results_verification_id", "verification_test_results", ["verification_id"])

    op.create_table(
        "verification_artifacts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("verification_id", sa.Uuid(), sa.ForeignKey("verification_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("artifact_type", sa.String(length=40), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verification_artifacts_verification_id", "verification_artifacts", ["verification_id"])


def downgrade() -> None:
    op.drop_table("verification_artifacts")
    op.drop_table("verification_test_results")
    op.drop_table("sandbox_executions")
    op.drop_table("verification_jobs")
