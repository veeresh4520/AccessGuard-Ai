"""REST & SSE API endpoints for Phase 10 UI/UX & Accessibility Auditing."""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.session import get_db, get_session_factory
from app.frontend_audit.discovery.framework_detector import detect_frontend_framework
from app.frontend_audit.policies.security_policy import (
    FRONTEND_AUDIT_POLICY_VERSION,
    detect_frontend_audit_capabilities,
    validate_frontend_audit_policy,
)
from app.frontend_audit.schemas.frontend_audit import BrowserCapabilities, CreateFrontendAuditRequest
from app.models.frontend_audit import (
    FrontendArtifact,
    FrontendAudit,
    FrontendAuditFinding,
    FrontendPerformanceMeasurement,
    FrontendRouteRecord,
)
from app.models.ingestion import RepositorySnapshot
from app.models.project import Project
from app.models.user import User
from app.workers.frontend_audit_tasks import run_frontend_audit_job_task

router = APIRouter(tags=["frontend_audits"])


def _verify_snapshot_owner(db: Session, snapshot_id: uuid.UUID, user: User) -> tuple[RepositorySnapshot, Project]:
    snap = db.get(RepositorySnapshot, snapshot_id)
    if snap is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot not found.")
    proj = db.get(Project, snap.project_id)
    if proj is None or proj.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this snapshot.")
    return snap, proj


def _verify_audit_owner(db: Session, audit_id: uuid.UUID, user: User) -> FrontendAudit:
    audit = db.get(FrontendAudit, audit_id)
    if audit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Frontend audit not found.")
    if audit.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this frontend audit.")
    return audit


def _serialize_audit(a: FrontendAudit) -> dict:
    return {
        "id": str(a.id),
        "project_id": str(a.project_id),
        "snapshot_id": str(a.snapshot_id),
        "execution_mode": a.execution_mode,
        "fixture_id": a.fixture_id,
        "framework": a.framework,
        "policy_version": a.policy_version,
        "status": a.status,
        "stage": a.stage,
        "visual_ai_status": a.visual_ai_status,
        "total_routes": a.total_routes,
        "total_findings": a.total_findings,
        "rejected_findings": a.rejected_findings,
        "duration_ms": a.duration_ms,
        "retry_count": a.retry_count,
        "error_code": a.error_code,
        "error_message": a.error_message,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "completed_at": a.completed_at.isoformat() if a.completed_at else None,
    }


@router.get("/frontend-audit/capabilities", response_model=BrowserCapabilities)
def get_frontend_audit_capabilities(_: User = Depends(get_current_user)):
    return detect_frontend_audit_capabilities()


@router.post("/snapshots/{snapshot_id}/frontend-audits", status_code=status.HTTP_202_ACCEPTED)
def start_frontend_audit(
    snapshot_id: uuid.UUID,
    payload: CreateFrontendAuditRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    snap, proj = _verify_snapshot_owner(db, snapshot_id, current_user)

    if payload.idempotency_key:
        existing = db.execute(
            select(FrontendAudit).where(
                FrontendAudit.snapshot_id == snap.id,
                FrontendAudit.user_id == current_user.id,
                FrontendAudit.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return _serialize_audit(existing)

    allowed, status_override, reason = validate_frontend_audit_policy(payload)
    if not allowed:
        http_code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if status_override == "execution_unavailable"
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=http_code, detail={"status": status_override, "message": reason})

    fw = detect_frontend_framework(db, snap.id)
    audit = FrontendAudit(
        project_id=proj.id,
        user_id=current_user.id,
        snapshot_id=snap.id,
        execution_mode=payload.execution_mode,
        fixture_id=payload.fixture_id or "a11y_buggy_form",
        framework=fw.framework,
        policy_version=FRONTEND_AUDIT_POLICY_VERSION,
        idempotency_key=payload.idempotency_key,
        config_json=payload.model_dump(mode="json"),
        status="queued",
        stage="queued",
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)

    try:
        async_res = run_frontend_audit_job_task.delay(str(audit.id))
        audit.celery_task_id = async_res.id
        db.commit()
    except Exception:
        audit.error_code = "broker_unavailable"
        audit.error_message = "Celery broker unavailable; audit remains queued."
        db.commit()

    return _serialize_audit(audit)


@router.get("/frontend-audits/{audit_id}")
def get_frontend_audit(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _serialize_audit(_verify_audit_owner(db, audit_id, current_user))


@router.get("/frontend-audits/{audit_id}/routes")
def get_frontend_audit_routes(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    audit = _verify_audit_owner(db, audit_id, current_user)
    rows = list(db.execute(select(FrontendRouteRecord).where(FrontendRouteRecord.frontend_audit_id == audit.id)).scalars())
    return {
        "audit_id": str(audit.id),
        "routes": [
            {
                "route_path": r.route_path,
                "source_file": r.source_file,
                "route_type": r.route_type,
                "status": r.status,
                "skip_reason": r.skip_reason,
                "http_status": r.http_status,
            }
            for r in rows
        ],
    }


def _serialize_finding(f: FrontendAuditFinding) -> dict:
    return {
        "id": str(f.id),
        "fingerprint": f.fingerprint,
        "category": f.category,
        "rule_id": f.rule_id,
        "severity": f.severity,
        "confidence": f.confidence,
        "title": f.title,
        "route": f.route,
        "viewport": f.viewport,
        "element_locator": f.element_locator,
        "dom_evidence": f.dom_evidence,
        "expected_behavior": f.expected_behavior,
        "observed_behavior": f.observed_behavior,
        "reproduction_steps": f.reproduction_steps_json,
        "source_path": f.source_path,
        "source_line": f.source_line,
        "source_mapping_confidence": f.source_mapping_confidence,
        "user_impact": f.user_impact,
        "suggested_correction": f.suggested_correction,
        "wcag_references": f.wcag_references_json,
        "evidence_status": f.evidence_status,
        "manual_review_required": f.manual_review_required,
        "affected_routes": f.affected_routes_json,
        "affected_viewports": f.affected_viewports_json,
    }


@router.get("/frontend-audits/{audit_id}/findings")
def get_frontend_audit_findings(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    audit = _verify_audit_owner(db, audit_id, current_user)
    rows = list(db.execute(select(FrontendAuditFinding).where(FrontendAuditFinding.frontend_audit_id == audit.id)).scalars())
    return {"audit_id": str(audit.id), "findings": [_serialize_finding(f) for f in rows]}


@router.get("/frontend-audits/{audit_id}/accessibility")
def get_frontend_audit_accessibility(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    audit = _verify_audit_owner(db, audit_id, current_user)
    rows = list(
        db.execute(
            select(FrontendAuditFinding).where(
                FrontendAuditFinding.frontend_audit_id == audit.id,
                FrontendAuditFinding.category == "accessibility",
            )
        ).scalars()
    )
    return {"audit_id": str(audit.id), "violations": [_serialize_finding(f) for f in rows]}


@router.get("/frontend-audits/{audit_id}/performance")
def get_frontend_audit_performance(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    audit = _verify_audit_owner(db, audit_id, current_user)
    rows = list(
        db.execute(
            select(FrontendPerformanceMeasurement).where(FrontendPerformanceMeasurement.frontend_audit_id == audit.id)
        ).scalars()
    )
    return {"audit_id": str(audit.id), "measurements": [r.metrics_json for r in rows]}


@router.get("/frontend-audits/{audit_id}/artifacts")
def get_frontend_audit_artifacts(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    audit = _verify_audit_owner(db, audit_id, current_user)
    rows = list(db.execute(select(FrontendArtifact).where(FrontendArtifact.frontend_audit_id == audit.id)).scalars())
    return {
        "audit_id": str(audit.id),
        "artifacts": [
            {
                "id": str(r.id),
                "artifact_type": r.artifact_type,
                "sha256_hash": r.sha256_hash,
                "size_bytes": r.size_bytes,
                "metadata": r.metadata_json,
            }
            for r in rows
        ],
    }


@router.get("/frontend-audits/{audit_id}/events")
async def stream_frontend_audit_events(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    max_ticks: int = Query(default=30, ge=1, le=120),
):
    session_factory = get_session_factory()
    with session_factory() as auth_db:
        _verify_audit_owner(auth_db, audit_id, current_user)

    async def _gen():
        for _ in range(max_ticks):
            with session_factory() as poll_db:
                a = poll_db.get(FrontendAudit, audit_id)
                if a is None:
                    break
                payload = {"status": a.status, "stage": a.stage, "total_findings": a.total_findings}
            yield f"data: {json.dumps(payload)}\n\n"
            if payload["status"] in {"completed", "failed", "cancelled", "blocked"}:
                break
            await asyncio.sleep(1.0)

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.post("/frontend-audits/{audit_id}/cancel")
def cancel_frontend_audit(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    audit = _verify_audit_owner(db, audit_id, current_user)
    if audit.status in {"completed", "failed", "cancelled", "blocked"}:
        return _serialize_audit(audit)
    next_status = "cancelled" if audit.status == "queued" else "cancellation_requested"
    db.execute(
        update(FrontendAudit)
        .where(
            FrontendAudit.id == audit.id,
            FrontendAudit.status.notin_(("completed", "failed", "cancelled", "blocked")),
        )
        .values(status=next_status, stage=next_status)
    )
    db.commit()
    db.refresh(audit)
    return _serialize_audit(audit)


@router.post("/frontend-audits/{audit_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_frontend_audit(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    audit = _verify_audit_owner(db, audit_id, current_user)
    claimed = db.execute(
        update(FrontendAudit)
        .where(
            FrontendAudit.id == audit.id,
            FrontendAudit.status.in_(("failed", "cancelled")),
            FrontendAudit.retry_count < FrontendAudit.max_retries,
        )
        .values(
            retry_count=FrontendAudit.retry_count + 1,
            status="queued",
            stage="queued",
            completed_at=None,
            error_code=None,
            error_message=None,
        )
    )
    db.commit()
    if claimed.rowcount == 0:
        db.refresh(audit)
        if audit.status not in {"failed", "cancelled"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only failed or cancelled frontend audits can be retried (current status: {audit.status}).",
            )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Maximum retry limit reached.")
    db.refresh(audit)
    try:
        async_res = run_frontend_audit_job_task.delay(str(audit.id))
        audit.celery_task_id = async_res.id
        db.commit()
    except Exception:
        audit.error_code = "broker_unavailable"
        audit.error_message = "Celery broker unavailable; audit remains queued."
        db.commit()
    return _serialize_audit(audit)
