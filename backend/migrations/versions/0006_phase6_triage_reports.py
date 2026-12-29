"""Phase 6 triage workflow, report artifacts, and finding aggregation indexes.

Revision ID: 0006_phase6_triage_reports
Revises: 0005_multi_agent_audits
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_phase6_triage_reports"
down_revision = "0005_multi_agent_audits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "findings",
        sa.Column("triage_status", sa.String(length=32), nullable=False, server_default="open"),
    )
    op.add_column(
        "findings",
        sa.Column("triage_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_index("ix_findings_triage_status", "findings", ["triage_status"])
    op.create_index("ix_findings_audit_sev_cat", "findings", ["audit_id", "severity", "category"])
    op.create_index("ix_findings_audit_triage", "findings", ["audit_id", "triage_status"])
    op.create_index("ix_findings_audit_created", "findings", ["audit_id", "created_at"])

    op.create_table(
        "finding_triage_events",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("finding_id", sa.Uuid(), sa.ForeignKey("findings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("previous_status", sa.String(length=32), nullable=False),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_finding_triage_events_finding_id", "finding_triage_events", ["finding_id"])
    op.create_index("ix_finding_triage_events_audit_id", "finding_triage_events", ["audit_id"])

    op.create_table(
        "report_artifacts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_report_artifacts_audit_id", "report_artifacts", ["audit_id"])
    op.create_index("ix_report_artifacts_user_id", "report_artifacts", ["user_id"])


def downgrade() -> None:
    op.drop_table("report_artifacts")
    op.drop_table("finding_triage_events")
    op.drop_index("ix_findings_audit_created", table_name="findings")
    op.drop_index("ix_findings_audit_triage", table_name="findings")
    op.drop_index("ix_findings_audit_sev_cat", table_name="findings")
    op.drop_index("ix_findings_triage_status", table_name="findings")
    op.drop_column("findings", "triage_version")
    op.drop_column("findings", "triage_status")
