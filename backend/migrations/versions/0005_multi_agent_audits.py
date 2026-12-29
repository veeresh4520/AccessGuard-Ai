"""Phase 5 multi-agent audit engine tables.

Revision ID: 0005_multi_agent_audits
Revises: 0004_rag_pgvector
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_multi_agent_audits"
down_revision = "0004_rag_pgvector"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audits",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=64), nullable=False, server_default="initializing"),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("llm_provider", sa.String(length=40), nullable=False, server_default="disabled"),
        sa.Column("llm_model", sa.String(length=120), nullable=True),
        sa.Column("coverage_json", sa.JSON(), nullable=False),
        sa.Column("total_candidate_findings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_findings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_findings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_requests", sa.Integer(), nullable=False, server_default="0"),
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
    op.create_index("ix_audits_project_id", "audits", ["project_id"])
    op.create_index("ix_audits_user_id", "audits", ["user_id"])
    op.create_index("ix_audits_snapshot_id", "audits", ["snapshot_id"])
    op.create_index("ix_audits_status", "audits", ["status"])

    op.create_table(
        "audit_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_name", sa.String(length=60), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("target_files", sa.JSON(), nullable=False),
        sa.Column("retrieval_queries", sa.JSON(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("token_budget", sa.Integer(), nullable=False, server_default="4000"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_audit_tasks_audit_id", "audit_tasks", ["audit_id"])
    op.create_index("ix_audit_tasks_agent_name", "audit_tasks", ["agent_name"])

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("audit_tasks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("agent_name", sa.String(length=60), nullable=False),
        sa.Column("prompt_name", sa.String(length=60), nullable=False),
        sa.Column("prompt_version", sa.String(length=20), nullable=False),
        sa.Column("prompt_checksum", sa.String(length=64), nullable=False),
        sa.Column("llm_provider", sa.String(length=40), nullable=False, server_default="disabled"),
        sa.Column("llm_model", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="completed"),
        sa.Column("findings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("token_measurement", sa.String(length=20), nullable=False, server_default="none"),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_runs_audit_id", "agent_runs", ["audit_id"])
    op.create_index("ix_agent_runs_agent_name", "agent_runs", ["agent_name"])

    op.create_table(
        "agent_tool_calls",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tool_name", sa.String(length=80), nullable=False),
        sa.Column("input_summary", sa.JSON(), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("truncated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ok"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_tool_calls_audit_id", "agent_tool_calls", ["audit_id"])

    op.create_table(
        "scanner_runs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scanner", sa.String(length=60), nullable=False),
        sa.Column("version", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("files_scanned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("findings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_scanner_runs_audit_id", "scanner_runs", ["audit_id"])

    op.create_table(
        "candidate_findings",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("agent_name", sa.String(length=60), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("confidence", sa.String(length=24), nullable=False),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("validation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_candidate_findings_audit_id", "candidate_findings", ["audit_id"])
    op.create_index("ix_candidate_findings_snapshot_id", "candidate_findings", ["snapshot_id"])
    op.create_index("ix_candidate_findings_fingerprint", "candidate_findings", ["fingerprint"])

    op.create_table(
        "findings",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_file_id", sa.Uuid(), sa.ForeignKey("source_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("evidence_status", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.String(length=24), nullable=False),
        sa.Column("runtime_verification_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("original_excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("related_locations", sa.JSON(), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=False, server_default=""),
        sa.Column("failure_explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("trigger_conditions", sa.Text(), nullable=False, server_default=""),
        sa.Column("failure_scenario", sa.Text(), nullable=False, server_default=""),
        sa.Column("impact", sa.Text(), nullable=False, server_default=""),
        sa.Column("suggested_fix", sa.Text(), nullable=False, server_default=""),
        sa.Column("suggested_code", sa.Text(), nullable=False, server_default=""),
        sa.Column("affected_symbols", sa.JSON(), nullable=False),
        sa.Column("suggested_tests", sa.JSON(), nullable=False),
        sa.Column("scanner_evidence", sa.JSON(), nullable=False),
        sa.Column("agent_name", sa.String(length=60), nullable=False),
        sa.Column("prompt_version", sa.String(length=20), nullable=False, server_default="v1"),
        sa.Column("llm_model", sa.String(length=120), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_findings_audit_id", "findings", ["audit_id"])
    op.create_index("ix_findings_project_id", "findings", ["project_id"])
    op.create_index("ix_findings_snapshot_id", "findings", ["snapshot_id"])
    op.create_index("ix_findings_fingerprint", "findings", ["fingerprint"])
    op.create_index("ix_findings_category", "findings", ["category"])
    op.create_index("ix_findings_severity", "findings", ["severity"])
    op.create_index("ix_findings_evidence_status", "findings", ["evidence_status"])
    op.create_index("ix_findings_agent_name", "findings", ["agent_name"])

    op.create_table(
        "finding_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("finding_id", sa.Uuid(), sa.ForeignKey("findings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evidence_type", sa.String(length=40), nullable=False),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_finding_evidence_finding_id", "finding_evidence", ["finding_id"])

    op.create_table(
        "finding_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finding_id", sa.Uuid(), sa.ForeignKey("findings.id", ondelete="SET NULL"), nullable=True),
        sa.Column("candidate_finding_id", sa.Uuid(), sa.ForeignKey("candidate_findings.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewer_agent", sa.String(length=60), nullable=False, server_default="critic"),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("reviewed_severity", sa.String(length=24), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("contradictory_evidence", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_finding_reviews_audit_id", "finding_reviews", ["audit_id"])

    op.create_table(
        "llm_usage_records",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("agent_name", sa.String(length=60), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("measurement", sa.String(length=20), nullable=False, server_default="estimated"),
        sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ok"),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_llm_usage_records_audit_id", "llm_usage_records", ["audit_id"])
    op.create_index("ix_llm_usage_records_user_id", "llm_usage_records", ["user_id"])

    op.create_table(
        "audit_checkpoints",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("node_name", sa.String(length=64), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("state_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_checkpoints_audit_id", "audit_checkpoints", ["audit_id"])


def downgrade() -> None:
    op.drop_table("audit_checkpoints")
    op.drop_table("llm_usage_records")
    op.drop_table("finding_reviews")
    op.drop_table("finding_evidence")
    op.drop_table("findings")
    op.drop_table("candidate_findings")
    op.drop_table("scanner_runs")
    op.drop_table("agent_tool_calls")
    op.drop_table("agent_runs")
    op.drop_table("audit_tasks")
    op.drop_table("audits")
