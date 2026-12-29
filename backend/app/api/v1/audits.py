"""Phase 5 REST & SSE endpoints for multi-agent audits, findings, coverage, usage, and LLM status."""

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response, StreamingResponse
from kombu.exceptions import KombuError
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ServiceUnavailableError
from app.database.session import get_db, get_session_factory
from app.llm.provider_factory import get_llm_status
from app.models.audit import AgentRun, Audit, Finding, FindingEvidence, FindingTriageEvent, LLMUsageRecord, ScannerRun
from app.models.project import Project
from app.models.user import User
from app.schemas.audit import (
    AgentRunResponse,
    AuditResponse,
    AuditStartRequest,
    FindingEvidenceResponse,
    FindingResponse,
    PaginatedFindingsResponse,
    TriageEventResponse,
    TriageUpdateRequest,
)
from app.services.audit_analytics import (
    compare_audits,
    generate_html_report,
    generate_json_report,
    get_audit_summary,
    get_finding_source_slice,
    search_audit_findings,
    update_finding_triage,
)
from app.services.ingestion_service import IngestionService
from app.workers.audit_tasks import run_audit_job_task

router = APIRouter(tags=["Multi-Agent Audits"])


def _get_audit_owned(db: Session, user: User, audit_id: uuid.UUID) -> Audit:
    audit = db.get(Audit, audit_id)
    if audit is None:
        raise NotFoundError("Audit not found.")
    if audit.user_id != user.id:
        raise ForbiddenError("You do not have permission to access this audit.")
    return audit


def _dispatch_audit(db: Session, audit: Audit) -> None:
    try:
        res = run_audit_job_task.apply_async(args=[str(audit.id)])
        audit.celery_task_id = res.id
        db.commit()
    except (RedisError, KombuError, OSError) as exc:
        audit.status = "failed"
        audit.error_code = "broker_unavailable"
        audit.error_message = "Background audit queue is currently unavailable."
        db.commit()
        raise ServiceUnavailableError("Background audit queue is currently unavailable.") from exc


@router.get("/llm/status")
def llm_status(current_user: User = Depends(get_current_user)):
    _ = current_user
    return get_llm_status()


@router.post("/snapshots/{snapshot_id}/audits", response_model=AuditResponse, status_code=status.HTTP_202_ACCEPTED)
def start_audit(
    snapshot_id: uuid.UUID,
    payload: AuditStartRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    active = db.execute(
        select(Audit.id).where(
            Audit.snapshot_id == snapshot.id,
            Audit.status.in_(("queued", "planning", "scanning", "analyzing", "reviewing", "cancellation_requested")),
        )
    ).scalar_one_or_none()
    if active is not None:
        raise ConflictError("An audit is already active for this snapshot.")

    req = payload or AuditStartRequest()
    audit = Audit(
        project_id=snapshot.project_id,
        user_id=current_user.id,
        snapshot_id=snapshot.id,
        status="queued",
        stage="initializing",
        config_json=req.model_dump(),
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)
    _dispatch_audit(db, audit)
    return audit


@router.get("/projects/{project_id}/audits", response_model=list[AuditResponse])
def list_project_audits(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    if project.user_id != current_user.id:
        raise ForbiddenError("You do not have permission to access this project.")
    return list(
        db.execute(
            select(Audit).where(Audit.project_id == project.id).order_by(Audit.created_at.desc()).limit(50)
        ).scalars()
    )


@router.get("/audits/{audit_id}", response_model=AuditResponse)
def get_audit(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_audit_owned(db, current_user, audit_id)


@router.get("/audits/{audit_id}/events")
async def stream_audit_events(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_audit_owned(db, current_user, audit_id)

    async def event_gen():
        factory = get_session_factory()
        for _ in range(300):
            with factory() as s:
                a = s.get(Audit, audit_id)
                if a is None:
                    break
                data = {
                    "id": str(a.id),
                    "status": a.status,
                    "stage": a.stage,
                    "total_findings": a.total_findings,
                    "total_candidate_findings": a.total_candidate_findings,
                    "rejected_findings": a.rejected_findings,
                    "total_tokens": a.total_tokens,
                }
                yield f"data: {json.dumps(data)}\n\n"
                if a.status in {"completed", "partial", "failed", "cancelled"}:
                    break
            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/audits/{audit_id}/agents", response_model=list[AgentRunResponse])
def get_audit_agents(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    return list(
        db.execute(select(AgentRun).where(AgentRun.audit_id == audit.id).order_by(AgentRun.started_at.asc())).scalars()
    )


@router.get("/audits/{audit_id}/findings", response_model=list[FindingResponse])
def get_audit_findings(
    audit_id: uuid.UUID,
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    agent_name: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    stmt = select(Finding).where(Finding.audit_id == audit.id)
    if severity:
        stmt = stmt.where(Finding.severity == severity.lower())
    if category:
        stmt = stmt.where(Finding.category == category.lower())
    if agent_name:
        stmt = stmt.where(Finding.agent_name == agent_name)
    stmt = stmt.order_by(Finding.created_at.desc()).offset(offset).limit(limit)
    return list(db.execute(stmt).scalars())


@router.get("/audits/{audit_id}/coverage")
def get_audit_coverage(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    scanners = list(db.execute(select(ScannerRun).where(ScannerRun.audit_id == audit.id)).scalars())
    return {
        "audit_id": str(audit.id),
        "coverage": audit.coverage_json,
        "scanners": [
            {
                "scanner": s.scanner,
                "version": s.version,
                "status": s.status,
                "files_scanned": s.files_scanned,
                "findings_count": s.findings_count,
                "duration_ms": s.duration_ms,
                "error_message": s.error_message,
            }
            for s in scanners
        ],
    }


@router.get("/audits/{audit_id}/usage")
def get_audit_usage(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    recs = list(db.execute(select(LLMUsageRecord).where(LLMUsageRecord.audit_id == audit.id)).scalars())
    return {
        "audit_id": str(audit.id),
        "provider": audit.llm_provider,
        "model": audit.llm_model,
        "total_prompt_tokens": audit.total_prompt_tokens,
        "total_completion_tokens": audit.total_completion_tokens,
        "total_tokens": audit.total_tokens,
        "total_requests": audit.total_requests,
        "records": [
            {
                "agent_name": r.agent_name,
                "provider": r.provider,
                "model": r.model,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "total_tokens": r.total_tokens,
                "measurement": r.measurement,
                "latency_ms": r.latency_ms,
                "status": r.status,
                "error_code": r.error_code,
            }
            for r in recs
        ],
    }


@router.post("/audits/{audit_id}/cancel", response_model=AuditResponse)
def cancel_audit(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    if audit.status in {"completed", "partial", "failed", "cancelled"}:
        return audit
    audit.status = "cancelled" if audit.status == "queued" else "cancellation_requested"
    db.commit()
    db.refresh(audit)
    return audit


@router.post("/audits/{audit_id}/retry", response_model=AuditResponse)
def retry_audit(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    if audit.status not in {"failed", "cancelled", "partial"}:
        raise ConflictError("Only failed, partial, or cancelled audits can be retried.")
    if audit.retry_count >= audit.max_retries:
        raise ConflictError("Maximum retry attempts reached for this audit.")
    audit.retry_count += 1
    audit.status = "queued"
    audit.stage = "initializing"
    audit.error_code = None
    audit.error_message = None
    audit.completed_at = None
    db.commit()
    _dispatch_audit(db, audit)
    db.refresh(audit)
    return audit


@router.get("/findings/{finding_id}", response_model=FindingResponse)
def get_finding(
    finding_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding not found.")
    _get_audit_owned(db, current_user, finding.audit_id)
    return finding


@router.get("/findings/{finding_id}/evidence", response_model=list[FindingEvidenceResponse])
def get_finding_evidence(
    finding_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding not found.")
    _get_audit_owned(db, current_user, finding.audit_id)
    return list(db.execute(select(FindingEvidence).where(FindingEvidence.finding_id == finding.id)).scalars())


# === Phase 6: Aggregation Summary, Paginated Explorer, Source, Triage, Compare, Reports ===


@router.get("/audits/{audit_id}/summary")
def audit_summary(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    return get_audit_summary(db, audit)


@router.get("/audits/{audit_id}/findings/search", response_model=PaginatedFindingsResponse)
def search_findings_endpoint(
    audit_id: uuid.UUID,
    q: str | None = Query(default=None, max_length=200),
    severity: str | None = Query(default=None, max_length=32),
    category: str | None = Query(default=None, max_length=60),
    agent_name: str | None = Query(default=None, max_length=60),
    evidence_status: str | None = Query(default=None, max_length=32),
    triage_status: str | None = Query(default=None, max_length=32),
    file_path: str | None = Query(default=None, max_length=300),
    sort_by: str = Query(default="severity", pattern="^(severity|location|created_at)$"),
    sort_dir: str = Query(default="asc", pattern="^(asc|desc)$"),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    items, total = search_audit_findings(
        db,
        audit.id,
        q=q,
        severity=severity,
        category=category,
        agent_name=agent_name,
        evidence_status=evidence_status,
        triage_status=triage_status,
        file_path=file_path,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    return PaginatedFindingsResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + len(items)) < total,
    )


@router.get("/findings/{finding_id}/source")
def finding_source(
    finding_id: uuid.UUID,
    context_lines: int = Query(default=25, ge=0, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding not found.")
    _get_audit_owned(db, current_user, finding.audit_id)
    settings = get_settings()
    return get_finding_source_slice(db, finding, settings.storage_root, context_lines=context_lines)


@router.post("/findings/{finding_id}/triage", response_model=FindingResponse)
def triage_finding(
    finding_id: uuid.UUID,
    payload: TriageUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding not found.")
    _get_audit_owned(db, current_user, finding.audit_id)
    return update_finding_triage(
        db,
        finding,
        current_user,
        new_status=payload.status,
        reason=payload.reason,
        notes=payload.notes,
        expected_version=payload.expected_version,
    )


@router.get("/findings/{finding_id}/triage-history", response_model=list[TriageEventResponse])
def finding_triage_history(
    finding_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding not found.")
    _get_audit_owned(db, current_user, finding.audit_id)
    return list(
        db.execute(
            select(FindingTriageEvent)
            .where(FindingTriageEvent.finding_id == finding.id)
            .order_by(FindingTriageEvent.created_at.desc())
        ).scalars()
    )


@router.get("/audits/{base_audit_id}/compare/{target_audit_id}")
def compare_two_audits(
    base_audit_id: uuid.UUID,
    target_audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base = _get_audit_owned(db, current_user, base_audit_id)
    target = _get_audit_owned(db, current_user, target_audit_id)
    return compare_audits(db, base, target)


@router.get("/audits/{audit_id}/reports/json")
def download_json_report(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    raw = generate_json_report(db, audit, current_user)
    return Response(
        content=raw,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="accessguard-audit-{audit.id}.json"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/audits/{audit_id}/reports/html")
def download_html_report(
    audit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = _get_audit_owned(db, current_user, audit_id)
    raw = generate_html_report(db, audit, current_user)
    return Response(
        content=raw,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="accessguard-audit-{audit.id}.html"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline';",
        },
    )
