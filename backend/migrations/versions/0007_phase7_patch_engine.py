"""Phase 7 AI-powered patch generation engine tables.

Revision ID: 0007_phase7_patch_engine
Revises: 0006_phase6_triage_reports
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_phase7_patch_engine"
down_revision = "0006_phase6_triage_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "patch_generation_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finding_id", sa.Uuid(), sa.ForeignKey("findings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=64), nullable=False, server_default="validating_request"),
        sa.Column("revision_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_revisions", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("llm_provider", sa.String(length=40), nullable=False, server_default="disabled"),
        sa.Column("llm_model", sa.String(length=120), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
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
    op.create_index("ix_patch_generation_jobs_project_id", "patch_generation_jobs", ["project_id"])
    op.create_index("ix_patch_generation_jobs_user_id", "patch_generation_jobs", ["user_id"])
    op.create_index("ix_patch_generation_jobs_audit_id", "patch_generation_jobs", ["audit_id"])
    op.create_index("ix_patch_generation_jobs_finding_id", "patch_generation_jobs", ["finding_id"])
    op.create_index("ix_patch_generation_jobs_snapshot_id", "patch_generation_jobs", ["snapshot_id"])
    op.create_index("ix_patch_generation_jobs_status", "patch_generation_jobs", ["status"])

    op.create_table(
        "patches",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("patch_job_id", sa.Uuid(), sa.ForeignKey("patch_generation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finding_id", sa.Uuid(), sa.ForeignKey("findings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("parent_patch_id", sa.Uuid(), sa.ForeignKey("patches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("validation_status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("review_status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("runtime_verification_status", sa.String(length=24), nullable=False, server_default="not_executed"),
        sa.Column("root_cause", sa.Text(), nullable=False, server_default=""),
        sa.Column("repair_strategy", sa.Text(), nullable=False, server_default=""),
        sa.Column("plan_json", sa.JSON(), nullable=False),
        sa.Column("unified_diff", sa.Text(), nullable=False, server_default=""),
        sa.Column("files_changed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lines_added", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lines_removed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("static_validation_json", sa.JSON(), nullable=False),
        sa.Column("critic_review_json", sa.JSON(), nullable=False),
        sa.Column("impact_json", sa.JSON(), nullable=False),
        sa.Column("suggested_tests", sa.JSON(), nullable=False),
        sa.Column("llm_provider", sa.String(length=40), nullable=False, server_default="disabled"),
        sa.Column("llm_model", sa.String(length=120), nullable=True),
        sa.Column("prompt_version", sa.String(length=20), nullable=False, server_default="v1"),
        sa.Column("token_usage_json", sa.JSON(), nullable=False),
        sa.Column("reviewer_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("reviewed_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("finding_id", "version_number", name="uq_patches_finding_version"),
    )
    op.create_index("ix_patches_patch_job_id", "patches", ["patch_job_id"])
    op.create_index("ix_patches_finding_id", "patches", ["finding_id"])
    op.create_index("ix_patches_project_id", "patches", ["project_id"])
    op.create_index("ix_patches_snapshot_id", "patches", ["snapshot_id"])
    op.create_index("ix_patches_validation_status", "patches", ["validation_status"])
    op.create_index("ix_patches_review_status", "patches", ["review_status"])

    op.create_table(
        "patch_edits",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("patch_id", sa.Uuid(), sa.ForeignKey("patches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("edit_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_path", sa.String(length=1024), nullable=False),
        sa.Column("expected_file_hash", sa.String(length=64), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("expected_original_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("replacement_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("change_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("validation_status", sa.String(length=24), nullable=False, server_default="valid"),
        sa.Column("validation_reason", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_patch_edits_patch_id", "patch_edits", ["patch_id"])

    op.create_table(
        "patch_changed_files",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("patch_id", sa.Uuid(), sa.ForeignKey("patches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_path", sa.String(length=1024), nullable=False),
        sa.Column("original_hash", sa.String(length=64), nullable=False),
        sa.Column("candidate_hash", sa.String(length=64), nullable=False),
        sa.Column("lines_added", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lines_removed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("syntax_check_status", sa.String(length=32), nullable=False, server_default="skipped"),
        sa.Column("syntax_errors_before", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("syntax_errors_after", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_patch_changed_files_patch_id", "patch_changed_files", ["patch_id"])

    op.create_table(
        "patch_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("patch_id", sa.Uuid(), sa.ForeignKey("patches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_type", sa.String(length=24), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("observations_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_patch_reviews_patch_id", "patch_reviews", ["patch_id"])


def downgrade() -> None:
    op.drop_table("patch_reviews")
    op.drop_table("patch_changed_files")
    op.drop_table("patch_edits")
    op.drop_table("patches")
    op.drop_table("patch_generation_jobs")
