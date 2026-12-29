"""REST & HMAC-verified Webhook endpoints for Phase 13 GitHub App Integration."""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.github_integration.schemas import (
    SUPPORTED_PR_ACTIONS,
    SUPPORTED_WEBHOOK_EVENTS,
    CreateFixPRRequest,
    CreateGitHubConnectionRequest,
    GitHubStatusResponse,
    TriggerPRReviewRequest,
)
from app.github_integration.security import verify_webhook_signature
from app.models.github import (
    GitHubEventOutbox,
    GitHubFixPRRequest,
    GitHubPRReview,
    GitHubPullRequest,
    GitHubRepositoryConnection,
    GitHubWebhookEvent,
)
from app.models.patch import Patch
from app.models.project import Project
from app.models.user import User

router = APIRouter(tags=["github"])


def _verify_conn_owner(db: Session, connection_id: uuid.UUID, user: User) -> GitHubRepositoryConnection:
    conn = db.get(GitHubRepositoryConnection, connection_id)
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="GitHub connection not found.")
    if conn.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this connection.")
    return conn


def _serialize_conn(c: GitHubRepositoryConnection) -> dict:
    return {
        "id": str(c.id),
        "project_id": str(c.project_id),
        "installation_id": c.installation_id,
        "repository_id": c.repository_id,
        "repository_full_name": c.repository_full_name,
        "default_branch": c.default_branch,
        "review_on_pr": c.review_on_pr,
        "fail_check_on_severities": c.fail_check_on_severities_json,
        "status": c.status,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


@router.get("/github/status", response_model=GitHubStatusResponse)
def get_github_status(_: User = Depends(get_current_user)):
    s = get_settings()
    missing: list[str] = []
    if not s.github_app_id:
        missing.append("GITHUB_APP_ID")
    if not s.github_app_private_key_path:
        missing.append("GITHUB_APP_PRIVATE_KEY_PATH")
    if not s.github_webhook_secret:
        missing.append("GITHUB_WEBHOOK_SECRET")
    return GitHubStatusResponse(
        integration_enabled=s.github_integration_enabled,
        review_publishing_enabled=s.github_review_publishing_enabled,
        fix_pr_enabled=s.github_fix_pr_enabled,
        app_configured=bool(s.github_app_id and s.github_app_private_key_path),
        webhook_secret_configured=bool(s.github_webhook_secret),
        app_slug=s.github_app_slug,
        required_permissions={
            "metadata": "read",
            "contents": "read (write only for approved fix PRs)",
            "pull_requests": "read (write only for review publishing)",
            "checks": "write (check runs)",
        },
        missing_configuration=missing,
    )


@router.post("/github/connections", status_code=status.HTTP_201_CREATED)
def create_github_connection(
    payload: CreateGitHubConnectionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    proj = db.get(Project, payload.project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if proj.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this project.")

    conn = GitHubRepositoryConnection(
        project_id=proj.id,
        user_id=current_user.id,
        installation_id=payload.installation_id,
        repository_id=payload.repository_id,
        repository_full_name=payload.repository_full_name,
        default_branch=payload.default_branch,
        review_on_pr=payload.review_on_pr,
        fail_check_on_severities_json=list(payload.fail_check_on_severities),
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return _serialize_conn(conn)


@router.get("/github/connections")
def list_github_connections(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = list(
        db.execute(
            select(GitHubRepositoryConnection).where(GitHubRepositoryConnection.user_id == current_user.id)
        ).scalars()
    )
    return {"connections": [_serialize_conn(c) for c in rows]}


@router.delete("/github/connections/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_github_connection(
    connection_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conn = _verify_conn_owner(db, connection_id, current_user)
    db.delete(conn)
    db.commit()
    return None


@router.get("/github/connections/{connection_id}/pull-requests")
def list_connection_pull_requests(
    connection_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conn = _verify_conn_owner(db, connection_id, current_user)
    rows = list(
        db.execute(
            select(GitHubPullRequest).where(GitHubPullRequest.connection_id == conn.id)
        ).scalars()
    )
    return {
        "pull_requests": [
            {
                "id": str(pr.id),
                "pr_number": pr.pr_number,
                "title": pr.title,
                "state": pr.state,
                "base_sha": pr.base_sha,
                "head_sha": pr.head_sha,
                "author_login": pr.author_login,
            }
            for pr in rows
        ]
    }


@router.post("/github/pull-requests/{pr_id}/reviews", status_code=status.HTTP_202_ACCEPTED)
def trigger_pr_review(
    pr_id: uuid.UUID,
    payload: TriggerPRReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pr = db.get(GitHubPullRequest, pr_id)
    if pr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pull request not found.")
    conn = _verify_conn_owner(db, pr.connection_id, current_user)
    idem_key = (payload.idempotency_key or "").strip() or None
    if idem_key:
        existing = (
            db.execute(
                select(GitHubPRReview).where(
                    GitHubPRReview.pull_request_id == pr.id,
                    GitHubPRReview.idempotency_key == idem_key,
                )
            )
            .scalars()
            .first()
        )
        if existing is not None:
            return {
                "id": str(existing.id),
                "pull_request_id": str(pr.id),
                "base_sha": existing.base_sha,
                "head_sha": existing.head_sha,
                "status": existing.status,
            }
    review = GitHubPRReview(
        connection_id=conn.id,
        pull_request_id=pr.id,
        user_id=current_user.id,
        base_sha=payload.base_sha or pr.base_sha,
        head_sha=payload.head_sha or pr.head_sha,
        status="queued",
        idempotency_key=idem_key,
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return {
        "id": str(review.id),
        "pull_request_id": str(pr.id),
        "base_sha": review.base_sha,
        "head_sha": review.head_sha,
        "status": review.status,
    }


@router.get("/github/reviews/{review_id}")
def get_pr_review(
    review_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = db.get(GitHubPRReview, review_id)
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")
    if r.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this review.")
    return {
        "id": str(r.id),
        "pull_request_id": str(r.pull_request_id),
        "base_sha": r.base_sha,
        "head_sha": r.head_sha,
        "status": r.status,
        "conclusion": r.conclusion,
        "findings": r.findings_json,
        "summary_markdown": r.summary_markdown,
        "published_to_github": r.published_to_github,
    }


@router.post("/patches/{patch_id}/github-fix-pr", status_code=status.HTTP_202_ACCEPTED)
def request_approved_fix_pr(
    patch_id: uuid.UUID,
    payload: CreateFixPRRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    s = get_settings()
    if not s.github_fix_pr_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub fix PR creation is disabled (GITHUB_FIX_PR_ENABLED=false).",
        )
    if not payload.approved_by_user or not payload.confirm_create_pr:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user approval (approved_by_user=true and confirm_create_pr=true) is required.",
        )

    patch = db.get(Patch, patch_id)
    if patch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patch not found.")
    proj = db.get(Project, patch.project_id)
    if proj is None or proj.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this patch.")
    conn = _verify_conn_owner(db, payload.connection_id, current_user)
    if conn.project_id != patch.project_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Connection does not match patch project.")

    branch_name = f"accessguard/fix-{str(patch.id)[:8]}-{uuid.uuid4().hex[:6]}"
    req = GitHubFixPRRequest(
        patch_id=patch.id,
        connection_id=conn.id,
        user_id=current_user.id,
        target_branch=payload.target_branch,
        fix_branch_name=branch_name,
        expected_base_sha=payload.expected_base_sha,
        expected_patch_hash=payload.expected_patch_hash,
        approved_by_user=True,
        status="pending_publication",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return {
        "id": str(req.id),
        "patch_id": str(patch.id),
        "fix_branch_name": req.fix_branch_name,
        "target_branch": req.target_branch,
        "status": req.status,
        "auto_merge": False,
    }


@router.post("/webhooks/github", status_code=status.HTTP_202_ACCEPTED)
async def receive_github_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    s = get_settings()
    cl_header = request.headers.get("Content-Length")
    if cl_header and cl_header.isdigit() and int(cl_header) > s.github_max_webhook_bytes:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Webhook payload too large.")

    chunks: list[bytes] = []
    total_bytes = 0
    async for chunk in request.stream():
        total_bytes += len(chunk)
        if total_bytes > s.github_max_webhook_bytes:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Webhook payload too large.")
        chunks.append(chunk)
    raw_body = b"".join(chunks)

    sig_header = request.headers.get("X-Hub-Signature-256")
    valid, reason = verify_webhook_signature(raw_body, sig_header, s.github_webhook_secret)
    if not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Webhook verification failed: {reason}.")

    delivery_id = (request.headers.get("X-GitHub-Delivery") or "").strip()
    event_type = (request.headers.get("X-GitHub-Event") or "").strip()
    if not delivery_id or not event_type:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing required GitHub webhook headers.")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed webhook JSON.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Webhook payload must be a JSON object.")

    action = payload.get("action") if isinstance(payload.get("action"), str) else None
    repo_obj = payload.get("repository") if isinstance(payload.get("repository"), dict) else {}
    repo_full_name = repo_obj.get("full_name") if isinstance(repo_obj.get("full_name"), str) else None
    inst_obj = payload.get("installation") if isinstance(payload.get("installation"), dict) else {}
    installation_id = inst_obj.get("id") if isinstance(inst_obj.get("id"), int) else None

    if event_type not in SUPPORTED_WEBHOOK_EVENTS:
        return {"status": "ignored", "reason": "unsupported_event", "delivery_id": delivery_id}

    if event_type == "pull_request" and action not in SUPPORTED_PR_ACTIONS:
        return {"status": "ignored", "reason": "unsupported_action", "delivery_id": delivery_id}

    event_row = GitHubWebhookEvent(
        delivery_id=delivery_id,
        event_type=event_type,
        action=action,
        installation_id=installation_id,
        repository_full_name=repo_full_name,
        signature_valid=True,
        status="accepted",
        payload_summary_json={"event_type": event_type, "action": action, "repository": repo_full_name},
    )
    db.add(event_row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return {"status": "duplicate", "delivery_id": delivery_id}

    # Transactional outbox row committed atomically with webhook event
    db.add(
        GitHubEventOutbox(
            webhook_event_id=event_row.id,
            event_type=event_type,
            status="pending",
            payload_json={"delivery_id": delivery_id, "event_type": event_type, "action": action},
        )
    )

    # Track pull request metadata for connected repositories (MUST match installation_id)
    if event_type == "pull_request" and repo_full_name and installation_id is not None:
        pr_obj = payload.get("pull_request") if isinstance(payload.get("pull_request"), dict) else {}
        pr_num = pr_obj.get("number")
        if isinstance(pr_num, int):
            conns = list(
                db.execute(
                    select(GitHubRepositoryConnection).where(
                        GitHubRepositoryConnection.installation_id == installation_id,
                        GitHubRepositoryConnection.repository_full_name == repo_full_name,
                        GitHubRepositoryConnection.status == "active",
                    )
                ).scalars()
            )
            base_sha = str((pr_obj.get("base") or {}).get("sha") or "")[:64]
            head_sha = str((pr_obj.get("head") or {}).get("sha") or "")[:64]
            for c in conns:
                existing_pr = (
                    db.execute(
                        select(GitHubPullRequest).where(
                            GitHubPullRequest.connection_id == c.id,
                            GitHubPullRequest.pr_number == pr_num,
                        )
                    )
                    .scalars()
                    .first()
                )
                if existing_pr is None:
                    db.add(
                        GitHubPullRequest(
                            connection_id=c.id,
                            pr_number=pr_num,
                            title=str(pr_obj.get("title") or "")[:300],
                            state="closed" if action == "closed" else "open",
                            base_sha=base_sha,
                            head_sha=head_sha,
                            author_login=str((pr_obj.get("user") or {}).get("login") or "")[:120],
                        )
                    )
                else:
                    existing_pr.title = str(pr_obj.get("title") or existing_pr.title)[:300]
                    existing_pr.state = "closed" if action == "closed" else "open"
                    existing_pr.base_sha = base_sha or existing_pr.base_sha
                    existing_pr.head_sha = head_sha or existing_pr.head_sha

    db.commit()
    return {"status": "accepted", "delivery_id": delivery_id, "event_id": str(event_row.id)}
