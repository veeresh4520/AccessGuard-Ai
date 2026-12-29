import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.exceptions import NotFoundError
from app.database.session import get_db, get_session_factory
from app.models.user import User
from app.repositories.ingestion_repository import IngestionRepository
from app.schemas.ingestion import (
    FileContentResponse,
    GitHubIngestionRequest,
    IngestionJobResponse,
    SnapshotResponse,
    SnapshotStatisticsResponse,
    SourceFileListResponse,
    SourceFileResponse,
    TreeNodeResponse,
)
from app.services.ingestion_service import IngestionService

router = APIRouter(tags=["Repository Ingestion"])


@router.post(
    "/projects/{project_id}/ingestions/github",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_github_ingestion(
    project_id: uuid.UUID,
    payload: GitHubIngestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).start_github_ingestion(
        current_user, project_id, payload.repository_url, payload.branch
    )


@router.post(
    "/projects/{project_id}/ingestions/zip",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_zip_ingestion(
    project_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await IngestionService(db).start_zip_ingestion(current_user, project_id, file)


@router.get("/projects/{project_id}/ingestions", response_model=list[IngestionJobResponse])
def list_project_ingestions(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).list_project_jobs(current_user, project_id)


@router.get("/ingestions/{job_id}", response_model=IngestionJobResponse)
def get_ingestion_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).get_job_owned(current_user, job_id)


@router.get("/ingestions/{job_id}/events")
async def stream_ingestion_events(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Verify ownership before opening SSE stream
    IngestionService(db).get_job_owned(current_user, job_id)

    async def event_generator():
        session_factory = get_session_factory()
        for _ in range(180):
            with session_factory() as s:
                job = IngestionRepository(s).get_job(job_id)
                if job is None:
                    break
                payload = {
                    "id": str(job.id),
                    "status": job.status,
                    "stage": job.stage,
                    "processed_files": job.processed_files,
                    "total_files": job.total_files,
                    "snapshot_id": str(job.snapshot_id) if job.snapshot_id else None,
                    "error_code": job.error_code,
                    "error_message": job.error_message,
                }
                yield f"data: {json.dumps(payload)}\n\n"
                if job.status in {"completed", "failed", "cancelled"}:
                    break
            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/ingestions/{job_id}/cancel", response_model=IngestionJobResponse)
def cancel_ingestion_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).cancel_job(current_user, job_id)


@router.post("/ingestions/{job_id}/retry", response_model=IngestionJobResponse)
def retry_ingestion_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).retry_job(current_user, job_id)


@router.get("/projects/{project_id}/snapshots", response_model=list[SnapshotResponse])
def list_project_snapshots(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).list_project_snapshots(current_user, project_id)


@router.get("/snapshots/{snapshot_id}", response_model=SnapshotResponse)
def get_snapshot(
    snapshot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).get_snapshot_owned(current_user, snapshot_id)


@router.get("/snapshots/{snapshot_id}/tree", response_model=list[TreeNodeResponse])
def get_snapshot_tree(
    snapshot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).get_snapshot_tree(current_user, snapshot_id)


@router.get("/snapshots/{snapshot_id}/files", response_model=SourceFileListResponse)
def list_snapshot_files(
    snapshot_id: uuid.UUID,
    search: str | None = Query(default=None, max_length=200),
    language: str | None = Query(default=None, max_length=50),
    include_excluded: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = IngestionService(db)
    snapshot = service.get_snapshot_owned(current_user, snapshot_id)
    items, total = service.repo.list_files_for_snapshot(
        snapshot.id,
        search=search,
        language=language,
        include_excluded=include_excluded,
        page=page,
        page_size=page_size,
    )
    return SourceFileListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/snapshots/{snapshot_id}/files/{file_id}", response_model=SourceFileResponse)
def get_snapshot_file_meta(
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
    return sf


@router.get("/snapshots/{snapshot_id}/files/{file_id}/content", response_model=FileContentResponse)
def get_snapshot_file_content(
    snapshot_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).get_file_content(current_user, snapshot_id, file_id)


@router.get("/snapshots/{snapshot_id}/statistics", response_model=SnapshotStatisticsResponse)
def get_snapshot_statistics(
    snapshot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return IngestionService(db).get_statistics(current_user, snapshot_id)
