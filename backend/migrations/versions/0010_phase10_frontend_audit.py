"""Phase 10 UI/UX and accessibility auditing tables.

Revision ID: 0010_phase10_frontend_audit
Revises: 0009_phase9_simulations
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_phase10_frontend_audit"
down_revision = "0009_phase9_simulations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "frontend_audits",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("execution_mode", sa.String(length=32), nullable=False, server_default="trusted_fixture"),
        sa.Column("fixture_id", sa.String(length=80), nullable=True),
        sa.Column("framework", sa.String(length=60), nullable=False, server_default="unknown"),
        sa.Column("policy_version", sa.String(length=32), nullable=False, server_default="1.0.0"),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=64), nullable=False, server_default="queued"),
        sa.Column("visual_ai_status", sa.String(length=64), nullable=False, server_default="disabled"),
        sa.Column("total_routes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_findings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_findings", sa.Integer(), nullable=False, server_default="0"),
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
    for col in ("project_id", "user_id", "snapshot_id", "idempotency_key", "status"):
        op.create_index(f"ix_frontend_audits_{col}", "frontend_audits", [col])

    op.create_table(
        "frontend_routes",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("frontend_audit_id", sa.Uuid(), sa.ForeignKey("frontend_audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("route_path", sa.String(length=512), nullable=False),
        sa.Column("source_file", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column("route_type", sa.String(length=32), nullable=False, server_default="static"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="discovered"),
        sa.Column("skip_reason", sa.Text(), nullable=True),
        sa.Column("http_status", sa.Integer(), nullable=True),
    )
    op.create_index("ix_frontend_routes_frontend_audit_id", "frontend_routes", ["frontend_audit_id"])

    op.create_table(
        "frontend_audit_findings",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("frontend_audit_id", sa.Uuid(), sa.ForeignKey("frontend_audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("rule_id", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("confidence", sa.String(length=24), nullable=False, server_default="high"),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("route", sa.String(length=512), nullable=False),
        sa.Column("viewport", sa.String(length=40), nullable=False, server_default="desktop-1440"),
        sa.Column("element_locator", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("dom_evidence", sa.Text(), nullable=False, server_default=""),
        sa.Column("expected_behavior", sa.Text(), nullable=False, server_default=""),
        sa.Column("observed_behavior", sa.Text(), nullable=False, server_default=""),
        sa.Column("reproduction_steps_json", sa.JSON(), nullable=False),
        sa.Column("source_path", sa.String(length=1024), nullable=True),
        sa.Column("source_line", sa.Integer(), nullable=True),
        sa.Column("source_mapping_confidence", sa.String(length=24), nullable=False, server_default="unresolved"),
        sa.Column("user_impact", sa.Text(), nullable=False, server_default=""),
        sa.Column("suggested_correction", sa.Text(), nullable=False, server_default=""),
        sa.Column("wcag_references_json", sa.JSON(), nullable=False),
        sa.Column("evidence_status", sa.String(length=32), nullable=False, server_default="confirmed_observation"),
        sa.Column("manual_review_required", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("affected_routes_json", sa.JSON(), nullable=False),
        sa.Column("affected_viewports_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("frontend_audit_id", "fingerprint", "category", "rule_id", "severity"):
        op.create_index(f"ix_frontend_audit_findings_{col}", "frontend_audit_findings", [col])

    op.create_table(
        "frontend_performance_measurements",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("frontend_audit_id", sa.Uuid(), sa.ForeignKey("frontend_audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("route", sa.String(length=512), nullable=False),
        sa.Column("viewport", sa.String(length=40), nullable=False),
        sa.Column("browser_version", sa.String(length=80), nullable=False, server_default="unavailable"),
        sa.Column("measurement_method", sa.String(length=32), nullable=False, server_default="unavailable"),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_frontend_performance_measurements_frontend_audit_id", "frontend_performance_measurements", ["frontend_audit_id"])

    op.create_table(
        "frontend_artifacts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("frontend_audit_id", sa.Uuid(), sa.ForeignKey("frontend_audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("artifact_type", sa.String(length=48), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_frontend_artifacts_frontend_audit_id", "frontend_artifacts", ["frontend_audit_id"])


def downgrade() -> None:
    op.drop_table("frontend_artifacts")
    op.drop_table("frontend_performance_measurements")
    op.drop_table("frontend_audit_findings")
    op.drop_table("frontend_routes")
    op.drop_table("frontend_audits")
