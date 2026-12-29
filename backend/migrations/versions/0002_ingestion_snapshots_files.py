"""Add ingestion_jobs, repository_snapshots, and source_files tables.

Revision ID: 0002_ingestion_snapshots_files
Revises: 0001_initial_users_projects
Create Date: 2026-12-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_ingestion_snapshots_files"
down_revision: Union[str, None] = "0001_initial_users_projects"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "repository_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("ingestion_job_id", sa.Uuid(), nullable=True),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("repository_url", sa.String(length=500), nullable=True),
        sa.Column("owner", sa.String(length=100), nullable=True),
        sa.Column("repo_name", sa.String(length=200), nullable=True),
        sa.Column("branch", sa.String(length=200), nullable=True),
        sa.Column("commit_sha", sa.String(length=64), nullable=True),
        sa.Column("archive_name", sa.String(length=255), nullable=True),
        sa.Column("archive_sha256", sa.String(length=64), nullable=True),
        sa.Column("storage_ref", sa.String(length=255), nullable=False),
        sa.Column("manifest_hash", sa.String(length=64), nullable=False),
        sa.Column("total_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_file_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("excluded_file_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("language_stats", sa.JSON(), nullable=False),
        sa.Column("framework_metadata", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="completed"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_repository_snapshots_project_id", "repository_snapshots", ["project_id"])
    op.create_index("ix_repository_snapshots_ingestion_job_id", "repository_snapshots", ["ingestion_job_id"])
    op.create_index("ix_repository_snapshots_manifest_hash", "repository_snapshots", ["manifest_hash"])

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("source_ref", sa.String(length=500), nullable=False),
        sa.Column("requested_branch", sa.String(length=200), nullable=True),
        sa.Column("upload_storage_key", sa.String(length=255), nullable=True),
        sa.Column("upload_filename", sa.String(length=255), nullable=True),
        sa.Column("upload_sha256", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=60), nullable=False, server_default="validating_input"),
        sa.Column("processed_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_files", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("celery_task_id", sa.String(length=120), nullable=True),
        sa.Column("snapshot_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ingestion_jobs_project_id", "ingestion_jobs", ["project_id"])
    op.create_index("ix_ingestion_jobs_user_id", "ingestion_jobs", ["user_id"])
    op.create_index("ix_ingestion_jobs_status", "ingestion_jobs", ["status"])
    op.create_index("ix_ingestion_jobs_snapshot_id", "ingestion_jobs", ["snapshot_id"])

    op.create_table(
        "source_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("extension", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("language", sa.String(length=50), nullable=False, server_default="Other"),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("is_binary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("encoding", sa.String(length=40), nullable=True),
        sa.Column("line_count", sa.Integer(), nullable=True),
        sa.Column("is_excluded", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("exclusion_reason", sa.String(length=120), nullable=True),
        sa.Column("is_sensitive", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sensitive_reason", sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_id", "relative_path", name="uq_source_files_snapshot_path"),
    )
    op.create_index("ix_source_files_project_id", "source_files", ["project_id"])
    op.create_index("ix_source_files_snapshot_id", "source_files", ["snapshot_id"])
    op.create_index("ix_source_files_language", "source_files", ["language"])
    op.create_index("ix_source_files_sha256_hash", "source_files", ["sha256_hash"])


def downgrade() -> None:
    op.drop_index("ix_source_files_sha256_hash", table_name="source_files")
    op.drop_index("ix_source_files_language", table_name="source_files")
    op.drop_index("ix_source_files_snapshot_id", table_name="source_files")
    op.drop_index("ix_source_files_project_id", table_name="source_files")
    op.drop_table("source_files")

    op.drop_index("ix_ingestion_jobs_snapshot_id", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_status", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_user_id", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_project_id", table_name="ingestion_jobs")
    op.drop_table("ingestion_jobs")

    op.drop_index("ix_repository_snapshots_manifest_hash", table_name="repository_snapshots")
    op.drop_index("ix_repository_snapshots_ingestion_job_id", table_name="repository_snapshots")
    op.drop_index("ix_repository_snapshots_project_id", table_name="repository_snapshots")
    op.drop_table("repository_snapshots")
