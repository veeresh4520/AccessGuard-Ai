"""Enable pgvector and add Phase 4 knowledge/RAG tables.

Revision ID: 0004_rag_pgvector
Revises: 0003_intelligence_engine
Create Date: 2026-12-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "0004_rag_pgvector"
down_revision: Union[str, None] = "0003_intelligence_engine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "knowledge_index_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("embedding_provider", sa.String(length=40), nullable=False),
        sa.Column("embedding_model", sa.String(length=120), nullable=False),
        sa.Column("embedding_model_version", sa.String(length=40), nullable=False),
        sa.Column("embedding_dimension", sa.Integer(), nullable=False),
        sa.Column("chunking_config_version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="ready"),
        sa.Column("total_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embeddings_generated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embeddings_reused", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_id", "embedding_model", "chunking_config_version", name="uq_kiv_snap_model_chunk"),
    )
    op.create_index("ix_knowledge_index_versions_project_id", "knowledge_index_versions", ["project_id"])
    op.create_index("ix_knowledge_index_versions_snapshot_id", "knowledge_index_versions", ["snapshot_id"])

    op.create_table(
        "knowledge_indexing_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("index_version_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=60), nullable=False, server_default="validating_snapshot"),
        sa.Column("eligible_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embeddings_generated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embeddings_reused", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding_model", sa.String(length=120), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=True),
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
        sa.ForeignKeyConstraint(["index_version_id"], ["knowledge_index_versions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_knowledge_indexing_jobs_project_id", "knowledge_indexing_jobs", ["project_id"])
    op.create_index("ix_knowledge_indexing_jobs_user_id", "knowledge_indexing_jobs", ["user_id"])
    op.create_index("ix_knowledge_indexing_jobs_snapshot_id", "knowledge_indexing_jobs", ["snapshot_id"])
    op.create_index("ix_knowledge_indexing_jobs_status", "knowledge_indexing_jobs", ["status"])

    op.create_table(
        "code_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("source_file_id", sa.Uuid(), nullable=False),
        sa.Column("symbol_id", sa.Uuid(), nullable=True),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("language", sa.String(length=40), nullable=False),
        sa.Column("qualified_symbol_name", sa.String(length=512), nullable=True),
        sa.Column("chunk_type", sa.String(length=40), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding_input_hash", sa.String(length=64), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunking_config_version", sa.String(length=40), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_file_id"], ["source_files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["symbol_id"], ["code_symbols.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_id", "relative_path", "start_line", "end_line", "chunk_type", name="uq_code_chunks_span"),
    )
    op.create_index("ix_code_chunks_project_id", "code_chunks", ["project_id"])
    op.create_index("ix_code_chunks_snapshot_id", "code_chunks", ["snapshot_id"])
    op.create_index("ix_code_chunks_source_file_id", "code_chunks", ["source_file_id"])
    op.create_index("ix_code_chunks_symbol_id", "code_chunks", ["symbol_id"])
    op.create_index("ix_code_chunks_language", "code_chunks", ["language"])
    op.create_index("ix_code_chunks_content_hash", "code_chunks", ["content_hash"])
    op.create_index("ix_code_chunks_embedding_input_hash", "code_chunks", ["embedding_input_hash"])
    if is_pg:
        op.execute(
            "CREATE INDEX ix_code_chunks_fts ON code_chunks USING gin (to_tsvector('simple', search_text))"
        )

    op.create_table(
        "chunk_embeddings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("embedding_provider", sa.String(length=40), nullable=False),
        sa.Column("embedding_model", sa.String(length=120), nullable=False),
        sa.Column("embedding_model_version", sa.String(length=40), nullable=False),
        sa.Column("embedding_dimension", sa.Integer(), nullable=False),
        sa.Column("embedding_input_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding", Vector() if is_pg else sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["repository_snapshots.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chunk_id"], ["code_chunks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chunk_id", "embedding_model", "embedding_dimension", name="uq_chunk_embeddings_model"),
    )
    op.create_index("ix_chunk_embeddings_project_id", "chunk_embeddings", ["project_id"])
    op.create_index("ix_chunk_embeddings_snapshot_id", "chunk_embeddings", ["snapshot_id"])
    op.create_index("ix_chunk_embeddings_chunk_id", "chunk_embeddings", ["chunk_id"])
    op.create_index("ix_chunk_embeddings_embedding_model", "chunk_embeddings", ["embedding_model"])
    op.create_index("ix_chunk_embeddings_embedding_input_hash", "chunk_embeddings", ["embedding_input_hash"])


def downgrade() -> None:
    op.drop_table("chunk_embeddings")
    op.drop_table("code_chunks")
    op.drop_table("knowledge_indexing_jobs")
    op.drop_table("knowledge_index_versions")
