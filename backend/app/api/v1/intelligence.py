import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from kombu.exceptions import KombuError
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ServiceUnavailableError
from app.database.session import get_db, get_session_factory
from app.intelligence.graph_engine import build_dependency_graph, graph_summary
from app.intelligence.tools import (
    get_file_dependencies,
    get_file_symbols,
    get_impact_candidates,
    search_source_text,
)
from app.models.intelligence import (
    ApiEndpoint,
    CodeRelationship,
    CodeSymbol,
    IntelligenceJob,
    ParsedFileRecord,
    ParsingDiagnostic,
)
from app.models.user import User
from app.schemas.intelligence import (
    ApiEndpointResponse,
    CodeSymbolResponse,
    DiagnosticResponse,
    GraphEdgeDTO,
    GraphNodeDTO,
    GraphResponse,
    IntelligenceJobResponse,
    IntelligenceSummaryResponse,
    SymbolListResponse,
)
from app.services.ingestion_service import IngestionService
from app.workers.intelligence_tasks import run_intelligence_job_task

router = APIRouter(tags=["Repository Intelligence"])


def _get_job_owned(db: Session, user: User, job_id: uuid.UUID) -> IntelligenceJob:
    job = db.get(IntelligenceJob, job_id)
    if job is None:
        raise NotFoundError("Intelligence job not found.")
    if job.user_id != user.id:
        raise ForbiddenError("You do not have permission to access this intelligence job.")
    return job


def _dispatch_intelligence(db: Session, job: IntelligenceJob) -> None:
    try:
        res = run_intelligence_job_task.apply_async(args=[str(job.id)])
        job.celery_task_id = res.id
        db.commit()
    except (RedisError, KombuError, OSError) as exc:
        job.status = "failed"
        job.error_code = "broker_unavailable"
        job.error_message = "Background intelligence queue is currently unavailable."
        db.commit()
        raise ServiceUnavailableError("Background intelligence queue is currently unavailable.") from exc


@router.post(
    "/snapshots/{snapshot_id}/intelligence",
    response_model=IntelligenceJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_intelligence(
    snapshot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    settings = get_settings()

    job = IntelligenceJob(
        project_id=snapshot.project_id,
        user_id=current_user.id,
        snapshot_id=snapshot.id,
        status="queued",
        stage="loading_snapshot",
        parser_config_version=settings.intelligence_parser_version,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    _dispatch_intelligence(db, job)
    return job


@router.get("/snapshots/{snapshot_id}/intelligence", response_model=IntelligenceSummaryResponse)
def get_intelligence_summary(
    snapshot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    latest_job = db.execute(
        select(IntelligenceJob)
        .where(IntelligenceJob.snapshot_id == snapshot.id)
        .order_by(IntelligenceJob.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    parse_counts = dict(
        db.execute(
            select(ParsedFileRecord.parse_status, func.count(ParsedFileRecord.id))
            .where(ParsedFileRecord.snapshot_id == snapshot.id)
            .group_by(ParsedFileRecord.parse_status)
        ).all()
    )
    sym_counts = dict(
        db.execute(
            select(CodeSymbol.symbol_type, func.count(CodeSymbol.id))
            .where(CodeSymbol.snapshot_id == snapshot.id)
            .group_by(CodeSymbol.symbol_type)
        ).all()
    )
    endpoints_count = int(
        db.execute(select(func.count(ApiEndpoint.id)).where(ApiEndpoint.snapshot_id == snapshot.id)).scalar_one() or 0
    )
    rels_count = int(
        db.execute(select(func.count(CodeRelationship.id)).where(CodeRelationship.snapshot_id == snapshot.id)).scalar_one() or 0
    )
    unresolved_count = int(
        db.execute(
            select(func.count(CodeRelationship.id)).where(
                CodeRelationship.snapshot_id == snapshot.id,
                CodeRelationship.resolution_status.in_(("unresolved", "ambiguous")),
            )
        ).scalar_one() or 0
    )
    diags_count = int(
        db.execute(select(func.count(ParsingDiagnostic.id)).where(ParsingDiagnostic.snapshot_id == snapshot.id)).scalar_one() or 0
    )

    return IntelligenceSummaryResponse(
        snapshot_id=snapshot.id,
        latest_job=latest_job,
        parsed_files=int(parse_counts.get("parsed", 0)),
        parsed_with_errors=int(parse_counts.get("parsed_with_errors", 0)),
        unsupported_files=int(parse_counts.get("unsupported", 0)),
        skipped_files=int(parse_counts.get("skipped", 0)),
        failed_files=int(parse_counts.get("failed", 0)),
        total_symbols=sum(int(v) for v in sym_counts.values()),
        classes_count=int(sym_counts.get("class", 0)) + int(sym_counts.get("interface", 0)) + int(sym_counts.get("enum", 0)),
        methods_count=int(sym_counts.get("method", 0)) + int(sym_counts.get("constructor", 0)),
        functions_count=int(sym_counts.get("function", 0)),
        components_count=int(sym_counts.get("react_component", 0)),
        endpoints_count=endpoints_count,
        relationships_count=rels_count,
        unresolved_relationships_count=unresolved_count,
        diagnostics_count=diags_count,
    )


@router.get("/intelligence/jobs/{job_id}", response_model=IntelligenceJobResponse)
def get_intelligence_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_job_owned(db, current_user, job_id)


@router.get("/intelligence/jobs/{job_id}/events")
async def stream_intelligence_events(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_job_owned(db, current_user, job_id)

    async def event_generator():
        session_factory = get_session_factory()
        for _ in range(180):
            with session_factory() as s:
                job = s.get(IntelligenceJob, job_id)
                if job is None:
                    break
                payload = {
                    "id": str(job.id),
                    "status": job.status,
                    "stage": job.stage,
                    "processed_files": job.processed_files,
                    "total_eligible_files": job.total_eligible_files,
                    "error_code": job.error_code,
                }
                yield f"data: {json.dumps(payload)}\n\n"
                if job.status in {"completed", "partial", "failed", "cancelled"}:
                    break
            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/intelligence/jobs/{job_id}/cancel", response_model=IntelligenceJobResponse)
def cancel_intelligence_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_job_owned(db, current_user, job_id)
    if job.status in {"completed", "partial", "failed", "cancelled"}:
        return job
    job.status = "cancelled" if job.status == "queued" else "cancellation_requested"
    db.commit()
    db.refresh(job)
    return job


@router.post("/intelligence/jobs/{job_id}/retry", response_model=IntelligenceJobResponse)
def retry_intelligence_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_job_owned(db, current_user, job_id)
    if job.status not in {"failed", "cancelled", "partial"}:
        raise ConflictError("Only failed, partial, or cancelled intelligence jobs can be retried.")
    if job.retry_count >= job.max_retries:
        raise ConflictError("Maximum retries reached for this intelligence job.")
    job.retry_count += 1
    job.status = "queued"
    job.stage = "loading_snapshot"
    job.error_code = None
    job.error_message = None
    job.completed_at = None
    db.commit()
    _dispatch_intelligence(db, job)
    db.refresh(job)
    return job


@router.get("/snapshots/{snapshot_id}/symbols", response_model=SymbolListResponse)
def list_symbols(
    snapshot_id: uuid.UUID,
    search: str | None = Query(default=None, max_length=200),
    symbol_type: str | None = Query(default=None, max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    filters = [CodeSymbol.snapshot_id == snapshot.id]
    if symbol_type:
        filters.append(CodeSymbol.symbol_type == symbol_type)
    if search:
        filters.append(CodeSymbol.name.ilike(f"%{search}%"))

    total = int(db.execute(select(func.count(CodeSymbol.id)).where(*filters)).scalar_one() or 0)
    items = list(
        db.execute(
            select(CodeSymbol)
            .where(*filters)
            .order_by(CodeSymbol.relative_path.asc(), CodeSymbol.start_line.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return SymbolListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/snapshots/{snapshot_id}/symbols/{symbol_id}", response_model=CodeSymbolResponse)
def get_symbol_detail(
    snapshot_id: uuid.UUID,
    symbol_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    sym = db.execute(
        select(CodeSymbol).where(CodeSymbol.id == symbol_id, CodeSymbol.snapshot_id == snapshot.id)
    ).scalar_one_or_none()
    if sym is None:
        raise NotFoundError("Symbol not found in this snapshot.")
    return sym


@router.get("/snapshots/{snapshot_id}/files/{file_id}/symbols", response_model=list[CodeSymbolResponse])
def list_file_symbols(
    snapshot_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    return get_file_symbols(db, snapshot.id, file_id)


@router.get("/snapshots/{snapshot_id}/files/{file_id}/dependencies")
def list_file_dependencies(
    snapshot_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = IngestionService(db)
    snapshot = service.get_snapshot_owned(current_user, snapshot_id)
    sf = service.repo.get_source_file(snapshot.id, file_id)
    if sf is None:
        raise NotFoundError("Source file not found in this snapshot.")
    return get_file_dependencies(db, snapshot.id, sf.relative_path)


@router.get("/snapshots/{snapshot_id}/graph", response_model=GraphResponse)
def get_dependency_graph(
    snapshot_id: uuid.UUID,
    relationship_type: str | None = Query(default=None, max_length=40),
    limit_edges: int = Query(default=200, ge=1, le=2000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    filters = [CodeRelationship.snapshot_id == snapshot.id]
    if relationship_type:
        filters.append(CodeRelationship.relationship_type == relationship_type)

    rels = list(db.execute(select(CodeRelationship).where(*filters).limit(limit_edges + 1)).scalars().all())
    truncated = len(rels) > limit_edges
    rels = rels[:limit_edges]

    g = build_dependency_graph(rels)
    nodes = [
        GraphNodeDTO(
            id=nid,
            label=str(data.get("label", nid)),
            node_type=str(data.get("node_type", "unknown")),
            path=data.get("path"),
        )
        for nid, data in g.nodes(data=True)
    ]
    edges = [
        GraphEdgeDTO(
            id=str(r.id),
            source=r.source_node_id,
            target=r.target_node_id or f"unresolved:{r.target_label}",
            relationship_type=r.relationship_type,
            resolution_status=r.resolution_status,
            relative_path=r.relative_path,
            start_line=r.start_line,
            evidence=r.evidence,
        )
        for r in rels
    ]
    return GraphResponse(
        snapshot_id=snapshot.id,
        nodes=nodes,
        edges=edges,
        summary=graph_summary(g),
        truncated=truncated,
    )


@router.get("/snapshots/{snapshot_id}/endpoints", response_model=list[ApiEndpointResponse])
def list_endpoints(
    snapshot_id: uuid.UUID,
    framework: str | None = Query(default=None, max_length=50),
    method: str | None = Query(default=None, max_length=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    filters = [ApiEndpoint.snapshot_id == snapshot.id]
    if framework:
        filters.append(ApiEndpoint.framework == framework)
    if method:
        filters.append(ApiEndpoint.http_method == method.upper())
    return list(
        db.execute(select(ApiEndpoint).where(*filters).order_by(ApiEndpoint.route_pattern.asc())).scalars().all()
    )


@router.get("/snapshots/{snapshot_id}/diagnostics", response_model=list[DiagnosticResponse])
def list_diagnostics(
    snapshot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    return list(
        db.execute(
            select(ParsingDiagnostic)
            .where(ParsingDiagnostic.snapshot_id == snapshot.id)
            .order_by(ParsingDiagnostic.relative_path.asc(), ParsingDiagnostic.start_line.asc())
            .limit(500)
        )
        .scalars()
        .all()
    )


@router.get("/snapshots/{snapshot_id}/impact")
def get_impact(
    snapshot_id: uuid.UUID,
    node_id: str = Query(..., min_length=1, max_length=255),
    max_depth: int = Query(default=4, ge=1, le=6),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    return get_impact_candidates(db, snapshot.id, node_id, max_depth=max_depth)


@router.get("/snapshots/{snapshot_id}/search")
def search_source(
    snapshot_id: uuid.UUID,
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    return {
        "query": q,
        "results": search_source_text(db, snapshot.storage_ref, snapshot.id, q, limit=limit),
    }
