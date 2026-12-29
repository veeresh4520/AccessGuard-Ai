"""Phase 12 repository AI chat and agentic RAG tables.

Revision ID: 0012_phase12_repository_chat
Revises: 0011_phase11_architecture
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_phase12_repository_chat"
down_revision = "0011_phase11_architecture"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_conversations",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False, server_default="New repository chat"),
        sa.Column("context_ref_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("project_id", "user_id", "snapshot_id"):
        op.create_index(f"ix_chat_conversations_{col}", "chat_conversations", [col])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("conversation_id", sa.Uuid(), sa.ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("repository_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("rewritten_query", sa.Text(), nullable=True),
        sa.Column("intent", sa.String(length=64), nullable=True),
        sa.Column("route", sa.String(length=64), nullable=True),
        sa.Column("generation_mode", sa.String(length=40), nullable=False, server_default="user"),
        sa.Column("tool_traces_json", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("llm_provider", sa.String(length=40), nullable=True),
        sa.Column("llm_model", sa.String(length=120), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("conversation_id", "snapshot_id", "idempotency_key"):
        op.create_index(f"ix_chat_messages_{col}", "chat_messages", [col])
    op.create_index(
        "uq_chat_msg_asst_idem",
        "chat_messages",
        ["conversation_id", "role", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL AND role = 'assistant'"),
        sqlite_where=sa.text("idempotency_key IS NOT NULL AND role = 'assistant'"),
    )

    op.create_table(
        "chat_message_citations",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("message_id", sa.Uuid(), sa.ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("citation_id", sa.String(length=40), nullable=False),
        sa.Column("snapshot_id", sa.String(length=64), nullable=False),
        sa.Column("evidence_type", sa.String(length=32), nullable=False, server_default="source_chunk"),
        sa.Column("relative_path", sa.String(length=1024), nullable=True),
        sa.Column("start_line", sa.Integer(), nullable=True),
        sa.Column("end_line", sa.Integer(), nullable=True),
        sa.Column("symbol_name", sa.String(length=255), nullable=True),
        sa.Column("excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("validated", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("validation_note", sa.String(length=255), nullable=False, server_default=""),
    )
    op.create_index("ix_chat_message_citations_message_id", "chat_message_citations", ["message_id"])

    op.create_table(
        "chat_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("message_id", sa.Uuid(), sa.ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.String(length=8), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("message_id", "user_id"):
        op.create_index(f"ix_chat_feedback_{col}", "chat_feedback", [col])


def downgrade() -> None:
    op.drop_table("chat_feedback")
    op.drop_table("chat_message_citations")
    op.drop_table("chat_messages")
    op.drop_table("chat_conversations")
