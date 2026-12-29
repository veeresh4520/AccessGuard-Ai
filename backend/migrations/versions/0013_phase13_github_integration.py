"""Phase 13 GitHub App integration and automated PR review tables.

Revision ID: 0013_phase13_github_integration
Revises: 0012_phase12_repository_chat
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_phase13_github_integration"
down_revision = "0012_phase12_repository_chat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "github_repository_connections",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("installation_id", sa.BigInteger(), nullable=False),
        sa.Column("repository_id", sa.BigInteger(), nullable=True),
        sa.Column("repository_full_name", sa.String(length=200), nullable=False),
        sa.Column("default_branch", sa.String(length=120), nullable=False, server_default="main"),
        sa.Column("review_on_pr", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("fail_check_on_severities_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("project_id", "user_id", "installation_id", "repository_full_name", "status"):
        op.create_index(f"ix_github_repository_connections_{col}", "github_repository_connections", [col])

    op.create_table(
        "github_webhook_events",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("delivery_id", sa.String(length=120), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=True),
        sa.Column("installation_id", sa.BigInteger(), nullable=True),
        sa.Column("repository_full_name", sa.String(length=200), nullable=True),
        sa.Column("signature_valid", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="accepted"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("payload_summary_json", sa.JSON(), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_github_webhook_events_delivery_id", "github_webhook_events", ["delivery_id"], unique=True)
    for col in ("event_type", "installation_id", "repository_full_name", "status"):
        op.create_index(f"ix_github_webhook_events_{col}", "github_webhook_events", [col])

    op.create_table(
        "github_event_outbox",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("webhook_event_id", sa.Uuid(), sa.ForeignKey("github_webhook_events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("webhook_event_id", "status"):
        op.create_index(f"ix_github_event_outbox_{col}", "github_event_outbox", [col])

    op.create_table(
        "github_pull_requests",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("github_repository_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pr_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("state", sa.String(length=24), nullable=False, server_default="open"),
        sa.Column("base_sha", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("head_sha", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("author_login", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("connection_id", "pr_number", "head_sha"):
        op.create_index(f"ix_github_pull_requests_{col}", "github_pull_requests", [col])

    op.create_table(
        "github_pr_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("github_repository_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pull_request_id", sa.Uuid(), sa.ForeignKey("github_pull_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("base_sha", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("head_sha", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("conclusion", sa.String(length=24), nullable=True),
        sa.Column("findings_json", sa.JSON(), nullable=False),
        sa.Column("summary_markdown", sa.Text(), nullable=False, server_default=""),
        sa.Column("published_to_github", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("github_check_run_id", sa.BigInteger(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("connection_id", "pull_request_id", "user_id", "head_sha", "status", "idempotency_key"):
        op.create_index(f"ix_github_pr_reviews_{col}", "github_pr_reviews", [col])

    op.create_table(
        "github_fix_pr_requests",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("patch_id", sa.Uuid(), sa.ForeignKey("patches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("github_repository_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_branch", sa.String(length=120), nullable=False, server_default="main"),
        sa.Column("fix_branch_name", sa.String(length=160), nullable=False),
        sa.Column("expected_base_sha", sa.String(length=64), nullable=False),
        sa.Column("expected_patch_hash", sa.String(length=64), nullable=False),
        sa.Column("approved_by_user", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_publication"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("patch_id", "connection_id", "user_id"):
        op.create_index(f"ix_github_fix_pr_requests_{col}", "github_fix_pr_requests", [col])


def downgrade() -> None:
    op.drop_table("github_fix_pr_requests")
    op.drop_table("github_pr_reviews")
    op.drop_table("github_pull_requests")
    op.drop_table("github_event_outbox")
    op.drop_table("github_webhook_events")
    op.drop_table("github_repository_connections")
