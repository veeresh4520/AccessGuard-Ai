"""Add Phase 3 repository intelligence tables.

Revision ID: 0003_intelligence_engine
Revises: 0002_ingestion_snapshots_files
Create Date: 2026-12-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_intelligence_engine"
down_revision: Union[str, None] = "0002_ingestion_snapshots_files"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "intelligence_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=60), nullable=False, server_default="loading_snapshot"),
        sa.Column("processed_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_eligible_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("parser_config_version", sa.String(length=40), nullable=False, server_default="1.0.0"),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("celery_task_id", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intelligence_jobs_project_id", "intelligence_jobs", ["project_id"])
    op.create_index("ix_intelligence_jobs_user_id", "intelligence_jobs", ["user_id"])
    op.create_index("ix_intelligence_jobs_snapshot_id", "intelligence_jobs", ["snapshot_id"])
    op.create_index("ix_intelligence_jobs_status", "intelligence_jobs", ["status"])

    op.create_table(
        "parsed_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("source_file_id", sa.Uuid(), nullable=False),
        sa.Column("language", sa.String(length=40), nullable=False),
        sa.Column("parser_version", sa.String(length=40), nullable=False),
        sa.Column("parse_status", sa.String(length=30), nullable=False),
        sa.Column("syntax_error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("symbol_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_file_id"], ["source_files.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_id", "source_file_id", name="uq_parsed_files_snapshot_file"),
    )
    op.create_index("ix_parsed_files_snapshot_id", "parsed_files", ["snapshot_id"])
    op.create_index("ix_parsed_files_source_file_id", "parsed_files", ["source_file_id"])
    op.create_index("ix_parsed_files_parse_status", "parsed_files", ["parse_status"])

    op.create_table(
        "code_symbols",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("source_file_id", sa.Uuid(), nullable=False),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("qualified_name", sa.String(length=512), nullable=False),
        sa.Column("symbol_type", sa.String(length=40), nullable=False),
        sa.Column("parent_symbol_id", sa.Uuid(), nullable=True),
        sa.Column("visibility", sa.String(length=30), nullable=True),
        sa.Column("modifiers", sa.JSON(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("return_type", sa.String(length=255), nullable=True),
        sa.Column("signature", sa.Text(), nullable=True),
        sa.Column("doc_summary", sa.Text(), nullable=True),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("start_col", sa.Integer(), nullable=False),
        sa.Column("end_col", sa.Integer(), nullable=False),
        sa.Column("start_byte", sa.Integer(), nullable=False),
        sa.Column("end_byte", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_file_id"], ["source_files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_symbol_id"], ["code_symbols.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_code_symbols_project_id", "code_symbols", ["project_id"])
    op.create_index("ix_code_symbols_snapshot_id", "code_symbols", ["snapshot_id"])
    op.create_index("ix_code_symbols_source_file_id", "code_symbols", ["source_file_id"])
    op.create_index("ix_code_symbols_name", "code_symbols", ["name"])
    op.create_index("ix_code_symbols_qualified_name", "code_symbols", ["qualified_name"])
    op.create_index("ix_code_symbols_symbol_type", "code_symbols", ["symbol_type"])

    op.create_table(
        "code_relationships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("source_node_id", sa.String(length=255), nullable=False),
        sa.Column("source_node_type", sa.String(length=40), nullable=False),
        sa.Column("source_label", sa.String(length=512), nullable=False),
        sa.Column("target_node_id", sa.String(length=255), nullable=True),
        sa.Column("target_node_type", sa.String(length=40), nullable=False),
        sa.Column("target_label", sa.String(length=512), nullable=False),
        sa.Column("relationship_type", sa.String(length=40), nullable=False),
        sa.Column("resolution_status", sa.String(length=30), nullable=False),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("end_line", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("extra_metadata", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_code_relationships_snapshot_id", "code_relationships", ["snapshot_id"])
    op.create_index("ix_code_relationships_source_node_id", "code_relationships", ["source_node_id"])
    op.create_index("ix_code_relationships_target_node_id", "code_relationships", ["target_node_id"])
    op.create_index("ix_code_relationships_relationship_type", "code_relationships", ["relationship_type"])
    op.create_index("ix_code_relationships_resolution_status", "code_relationships", ["resolution_status"])

    op.create_table(
        "api_endpoints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("source_file_id", sa.Uuid(), nullable=False),
        sa.Column("http_method", sa.String(length=20), nullable=False),
        sa.Column("route_pattern", sa.String(length=512), nullable=False),
        sa.Column("framework", sa.String(length=50), nullable=False),
        sa.Column("handler_symbol_id", sa.Uuid(), nullable=True),
        sa.Column("handler_name", sa.String(length=255), nullable=True),
        sa.Column("controller_name", sa.String(length=255), nullable=True),
        sa.Column("middleware_refs", sa.JSON(), nullable=False),
        sa.Column("related_calls", sa.JSON(), nullable=False),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("resolution_status", sa.String(length=30), nullable=False, server_default="complete"),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_file_id"], ["source_files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["handler_symbol_id"], ["code_symbols.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_api_endpoints_snapshot_id", "api_endpoints", ["snapshot_id"])
    op.create_index("ix_api_endpoints_source_file_id", "api_endpoints", ["source_file_id"])
    op.create_index("ix_api_endpoints_http_method", "api_endpoints", ["http_method"])
    op.create_index("ix_api_endpoints_route_pattern", "api_endpoints", ["route_pattern"])
    op.create_index("ix_api_endpoints_framework", "api_endpoints", ["framework"])

    op.create_table(
        "parsing_diagnostics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("source_file_id", sa.Uuid(), nullable=False),
        sa.Column("diagnostic_type", sa.String(length=40), nullable=False),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("end_line", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("start_col", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_file_id"], ["source_files.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_parsing_diagnostics_snapshot_id", "parsing_diagnostics", ["snapshot_id"])
    op.create_index("ix_parsing_diagnostics_source_file_id", "parsing_diagnostics", ["source_file_id"])
    op.create_index("ix_parsing_diagnostics_diagnostic_type", "parsing_diagnostics", ["diagnostic_type"])


def downgrade() -> None:
    op.drop_table("parsing_diagnostics")
    op.drop_table("api_endpoints")
    op.drop_table("code_relationships")
    op.drop_table("code_symbols")
    op.drop_table("parsed_files")
    op.drop_table("intelligence_jobs")
