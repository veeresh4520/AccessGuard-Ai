"""Strict Pydantic v2 schemas for Phase 13 GitHub Integration & Automated PR Review."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

SUPPORTED_WEBHOOK_EVENTS = frozenset(
    {
        "pull_request",
        "installation",
        "installation_repositories",
    }
)

SUPPORTED_PR_ACTIONS = frozenset({"opened", "reopened", "synchronize", "closed"})


class GitHubStatusResponse(BaseModel):
    integration_enabled: bool
    review_publishing_enabled: bool
    fix_pr_enabled: bool
    app_configured: bool
    webhook_secret_configured: bool
    app_slug: str = ""
    required_permissions: dict[str, str]
    missing_configuration: list[str] = Field(default_factory=list)


class CreateGitHubConnectionRequest(BaseModel):
    project_id: uuid.UUID
    installation_id: int = Field(ge=1)
    repository_full_name: str = Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
    repository_id: int | None = Field(default=None, ge=1)
    default_branch: str = Field(default="main", min_length=1, max_length=120)
    review_on_pr: bool = True
    fail_check_on_severities: list[Literal["critical", "high", "medium", "low"]] = Field(
        default_factory=lambda: ["critical", "high"]
    )


class TriggerPRReviewRequest(BaseModel):
    base_sha: str | None = Field(default=None, max_length=64)
    head_sha: str | None = Field(default=None, max_length=64)
    idempotency_key: str | None = Field(default=None, max_length=120)


class CreateFixPRRequest(BaseModel):
    connection_id: uuid.UUID
    target_branch: str = Field(default="main", min_length=1, max_length=120)
    expected_base_sha: str = Field(min_length=7, max_length=64)
    expected_patch_hash: str = Field(min_length=32, max_length=64)
    approved_by_user: bool = False
    confirm_create_pr: bool = False
    title: str = Field(default="", max_length=200)


class DiffFileSchema(BaseModel):
    path: str
    previous_path: str | None = None
    status: Literal["added", "modified", "deleted", "renamed", "binary"] = "modified"
    additions: int = 0
    deletions: int = 0
    valid_right_lines: list[int] = Field(default_factory=list)
    truncated: bool = False
    patch: str = ""


class ClassifiedFinding(BaseModel):
    fingerprint: str
    classification: Literal["new", "existing", "affected", "no_longer_observed", "uncertain"]
    severity: str
    title: str
    path: str | None = None
    line: int | None = None
    inline_mappable: bool = False
    body_markdown: str = ""


class CheckRunSummary(BaseModel):
    conclusion: Literal["success", "failure", "neutral", "cancelled"]
    title: str
    summary: str
    findings_by_severity: dict[str, int] = Field(default_factory=dict)
    details: dict[str, Any] = Field(default_factory=dict)
