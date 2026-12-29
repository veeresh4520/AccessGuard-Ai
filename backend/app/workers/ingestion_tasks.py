import logging
import shutil
import uuid
from datetime import datetime, timezone

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.ingestion.errors import IngestionError
from app.ingestion.github_cloner import clone_public_github_repo
from app.ingestion.indexer import index_repository
from app.ingestion.storage import LocalSnapshotStorage, SnapshotStorage
from app.ingestion.validators import validate_github_url
from app.ingestion.zip_extractor import safe_extract_zip
from app.models.ingestion import IngestionJob, RepositorySnapshot
from app.models.source_file import SourceFile
from app.workers.celery_app import celery_app

logger = logging.getLogger("accessguard.ingestion.worker")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _check_cancelled(db: Session, job_id: uuid.UUID) -> bool:
    db.expire_all()
    job = db.get(IngestionJob, job_id)
    if job is None:
        return True
    return job.status in {"cancellation_requested", "cancelled"}


def _set_stage(
    db: Session,
    job: IngestionJob,
    stage: str,
    *,
    processed_files: int | None = None,
    total_files: int | None = None,
) -> None:
    job.stage = stage
    if processed_files is not None:
        job.processed_files = processed_files
    if total_files is not None:
        job.total_files = total_files
    db.commit()


def execute_ingestion_job(
    job_id_str: str,
    *,
    db: Session | None = None,
    storage: SnapshotStorage | None = None,
) -> dict:
    """Core ingestion execution routine (callable directly in unit tests or via Celery)."""
    settings = get_settings()
    store = storage or LocalSnapshotStorage()
    own_session = db is None
    session = db or get_session_factory()()
    job_id = uuid.UUID(job_id_str)
    workspace_created = False
    finalized_snapshot_id: uuid.UUID | None = None

    try:
        job = session.get(IngestionJob, job_id)
        if job is None:
            logger.warning("Ingestion job %s not found.", job_id)
            return {"status": "missing"}

        # Atomic conditional claim prevents concurrent duplicate Celery delivery races
        claim = session.execute(
            update(IngestionJob)
            .where(IngestionJob.id == job_id, IngestionJob.status == "queued")
            .values(
                status="running",
                started_at=_utc_now(),
                stage="validating_input",
                error_code=None,
                error_message=None,
            )
        )
        session.commit()
        if claim.rowcount != 1:
            session.expire_all()
            current = session.get(IngestionJob, job_id)
            current_status = current.status if current else "missing"
            if current_status == "cancellation_requested" and current is not None:
                current.status = "cancelled"
                current.completed_at = _utc_now()
                session.commit()
                return {"status": "cancelled"}
            logger.info("Skipping duplicate/non-queued delivery for job %s (status=%s).", job_id, current_status)
            return {
                "status": current_status,
                "snapshot_id": str(current.snapshot_id) if current and current.snapshot_id else None,
            }

        job = session.get(IngestionJob, job_id)
        if job is None:
            return {"status": "missing"}

        logger.info("Starting ingestion job %s (type=%s)", job_id, job.source_type)

        workspace = store.create_workspace(job_id)
        workspace_created = True

        resolved_branch: str | None = None
        commit_sha: str | None = None
        repo_url: str | None = None
        owner: str | None = None
        repo_name: str | None = None

        if job.source_type == "github":
            parsed = validate_github_url(job.source_ref, job.requested_branch)
            repo_url = parsed.normalized_url
            owner = parsed.owner
            repo_name = parsed.repo_name
            _set_stage(session, job, "downloading_repository")
            resolved_branch, commit_sha = clone_public_github_repo(
                parsed,
                workspace,
                timeout_seconds=settings.ingestion_timeout_seconds,
            )
        elif job.source_type == "zip":
            if not job.upload_storage_key:
                raise IngestionError("upload_missing", "Uploaded ZIP file is no longer available.")
            upload_path = store.get_upload_path(job.upload_storage_key)
            if not upload_path.exists():
                raise IngestionError("upload_missing", "Uploaded ZIP file could not be found.")
            _set_stage(session, job, "extracting_archive")
            safe_extract_zip(
                upload_path,
                workspace,
                max_files=settings.max_repo_file_count,
                max_total_bytes=settings.max_extracted_repo_bytes,
                max_single_file_bytes=settings.max_individual_file_bytes,
                max_compression_ratio=settings.max_zip_compression_ratio,
            )
        else:
            raise IngestionError("unsupported_source", "Unsupported repository source type.")

        if _check_cancelled(session, job_id):
            job = session.get(IngestionJob, job_id)
            if job:
                job.status = "cancelled"
                job.completed_at = _utc_now()
                session.commit()
            return {"status": "cancelled"}

        _set_stage(session, job, "inspecting_files")

        def _on_progress(processed: int, total: int) -> None:
            _set_stage(session, job, "calculating_hashes", processed_files=processed, total_files=total)

        index = index_repository(
            workspace,
            max_files=settings.max_repo_file_count,
            max_total_bytes=settings.max_extracted_repo_bytes,
            on_progress=_on_progress,
        )

        if _check_cancelled(session, job_id):
            job = session.get(IngestionJob, job_id)
            if job:
                job.status = "cancelled"
                job.completed_at = _utc_now()
                session.commit()
            return {"status": "cancelled"}

        _set_stage(session, job, "finalizing_snapshot", processed_files=index.total_files, total_files=index.total_files)

        snapshot_id = uuid.uuid4()
        storage_ref = store.finalize_snapshot(snapshot_id, workspace)
        workspace_created = False  # moved atomically to snapshots/
        finalized_snapshot_id = snapshot_id

        snapshot = RepositorySnapshot(
            id=snapshot_id,
            project_id=job.project_id,
            ingestion_job_id=job.id,
            source_type=job.source_type,
            repository_url=repo_url,
            owner=owner,
            repo_name=repo_name or (job.upload_filename or "archive").removesuffix(".zip"),
            branch=resolved_branch,
            commit_sha=commit_sha,
            archive_name=job.upload_filename if job.source_type == "zip" else None,
            archive_sha256=job.upload_sha256 if job.source_type == "zip" else None,
            storage_ref=storage_ref,
            manifest_hash=index.manifest_hash,
            total_files=index.total_files,
            source_file_count=index.source_file_count,
            excluded_file_count=index.excluded_file_count,
            total_bytes=index.total_bytes,
            language_stats=index.language_stats,
            framework_metadata=index.framework_metadata,
            status="completed",
        )
        session.add(snapshot)
        session.flush()

        for f in index.files:
            session.add(
                SourceFile(
                    project_id=job.project_id,
                    snapshot_id=snapshot.id,
                    relative_path=f["relative_path"],
                    file_name=f["file_name"],
                    extension=f["extension"],
                    language=f["language"],
                    size_bytes=f["size_bytes"],
                    sha256_hash=f["sha256_hash"],
                    is_binary=f["is_binary"],
                    encoding=f["encoding"],
                    line_count=f["line_count"],
                    is_excluded=f["is_excluded"],
                    exclusion_reason=f["exclusion_reason"],
                    is_sensitive=f["is_sensitive"],
                    sensitive_reason=f["sensitive_reason"],
                )
            )

        job.status = "completed"
        job.stage = "completed"
        job.snapshot_id = snapshot.id
        job.completed_at = _utc_now()
        session.commit()
        finalized_snapshot_id = None  # committed successfully

        # Remove temporary ZIP upload once snapshot is safely finalized
        if job.source_type == "zip" and job.upload_storage_key:
            store.delete_upload(job.upload_storage_key)

        logger.info(
            "Completed ingestion job %s -> snapshot %s (files=%d, excluded=%d)",
            job_id,
            snapshot.id,
            index.total_files,
            index.excluded_file_count,
        )
        return {"status": "completed", "snapshot_id": str(snapshot.id)}

    except SoftTimeLimitExceeded:
        session.rollback()
        job = session.get(IngestionJob, job_id)
        if job:
            job.status = "failed"
            job.error_code = "ingestion_timeout"
            job.error_message = "Repository ingestion exceeded the allowed execution time limit."
            job.completed_at = _utc_now()
            session.commit()
        logger.warning("Ingestion job %s exceeded soft time limit.", job_id)
        return {"status": "failed", "error_code": "ingestion_timeout"}

    except IngestionError as exc:
        session.rollback()
        job = session.get(IngestionJob, job_id)
        if job:
            job.status = "failed"
            job.error_code = exc.code
            job.error_message = exc.message
            job.completed_at = _utc_now()
            session.commit()
            if job.source_type == "zip" and job.upload_storage_key and not exc.retryable:
                store.delete_upload(job.upload_storage_key)
        logger.warning("Ingestion job %s failed (%s): %s", job_id, exc.code, exc.message)
        return {"status": "failed", "error_code": exc.code}

    except Exception:
        session.rollback()
        job = session.get(IngestionJob, job_id)
        if job:
            job.status = "failed"
            job.error_code = "unexpected_error"
            job.error_message = "An unexpected error occurred during repository ingestion."
            job.completed_at = _utc_now()
            session.commit()
        logger.exception("Unexpected error in ingestion job %s", job_id)
        return {"status": "failed", "error_code": "unexpected_error"}

    finally:
        if workspace_created:
            store.cleanup_workspace(job_id)
        if finalized_snapshot_id is not None and isinstance(store, LocalSnapshotStorage):
            orphan = store.snapshots_dir / str(finalized_snapshot_id)
            if orphan.exists():
                shutil.rmtree(orphan, ignore_errors=True)
        if own_session:
            session.close()


@celery_app.task(
    bind=True,
    name="accessguard.run_ingestion_job",
    soft_time_limit=180,
    time_limit=210,
)
def run_ingestion_job_task(self, job_id_str: str) -> dict:
    return execute_ingestion_job(job_id_str)
