import hashlib
import logging
import uuid
from typing import Any

from fastapi import UploadFile
from kombu.exceptions import KombuError
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AppException,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.ingestion.errors import IngestionError
from app.ingestion.storage import LocalSnapshotStorage, SnapshotStorage
from app.ingestion.validators import validate_github_url
from app.models.ingestion import IngestionJob, RepositorySnapshot
from app.models.user import User
from app.repositories.ingestion_repository import IngestionRepository
from app.schemas.ingestion import (
    FileContentResponse,
    SnapshotStatisticsResponse,
    TreeNodeResponse,
)
from app.services.project_service import ProjectService
from app.workers.ingestion_tasks import run_ingestion_job_task

logger = logging.getLogger("accessguard.ingestion.service")


class IngestionService:
    def __init__(self, db: Session, storage: SnapshotStorage | None = None) -> None:
        self.db = db
        self.settings = get_settings()
        self.repo = IngestionRepository(db)
        self.projects = ProjectService(db)
        self.storage = storage or LocalSnapshotStorage()

    def _enforce_concurrency(self, user: User) -> None:
        active = self.repo.count_active_jobs_for_user(user.id)
        if active >= self.settings.max_concurrent_ingestions_per_user:
            raise ConflictError(
                f"Maximum concurrent ingestion limit reached ({self.settings.max_concurrent_ingestions_per_user})."
            )

    def _dispatch_job(self, job: IngestionJob) -> None:
        try:
            result = run_ingestion_job_task.apply_async(args=[str(job.id)])
            job.celery_task_id = result.id
            self.db.commit()
        except (RedisError, KombuError, OSError) as exc:
            job.status = "failed"
            job.error_code = "broker_unavailable"
            job.error_message = "Background ingestion queue is currently unavailable."
            self.db.commit()
            logger.warning("Failed to dispatch ingestion job %s: %s", job.id, type(exc).__name__)
            raise ServiceUnavailableError(
                "Background ingestion queue is currently unavailable."
            ) from exc

    def start_github_ingestion(
        self,
        user: User,
        project_id: uuid.UUID,
        raw_url: str,
        branch: str | None = None,
    ) -> IngestionJob:
        project = self.projects.get_project(user, project_id)
        self._enforce_concurrency(user)

        try:
            parsed = validate_github_url(raw_url, branch)
        except IngestionError as exc:
            raise AppException(exc.message, status_code=422, code=exc.code) from exc

        job = IngestionJob(
            project_id=project.id,
            user_id=user.id,
            source_type="github",
            source_ref=parsed.normalized_url,
            requested_branch=parsed.branch,
            status="queued",
            stage="validating_input",
            max_retries=self.settings.ingestion_max_retries,
        )
        job = self.repo.create_job(job)
        self._dispatch_job(job)
        return job

    async def start_zip_ingestion(
        self,
        user: User,
        project_id: uuid.UUID,
        upload: UploadFile,
    ) -> IngestionJob:
        project = self.projects.get_project(user, project_id)
        self._enforce_concurrency(user)

        filename = (upload.filename or "repository.zip").strip()
        if not filename.lower().endswith(".zip"):
            raise AppException("Only .zip archives are accepted.", status_code=422, code="invalid_file_type")

        job_id = uuid.uuid4()
        storage_key, upload_path = self.storage.create_upload_path(job_id)
        hasher = hashlib.sha256()
        total_bytes = 0
        chunk_size = 64 * 1024

        try:
            with open(upload_path, "wb") as out:
                while True:
                    chunk = await upload.read(chunk_size)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > self.settings.max_zip_upload_bytes:
                        raise AppException(
                            "ZIP archive exceeds maximum allowed upload size.",
                            status_code=413,
                            code="upload_too_large",
                        )
                    hasher.update(chunk)
                    out.write(chunk)
        except AppException:
            self.storage.delete_upload(storage_key)
            raise
        except OSError as exc:
            self.storage.delete_upload(storage_key)
            raise ServiceUnavailableError("Failed to store uploaded archive.") from exc

        if total_bytes == 0:
            self.storage.delete_upload(storage_key)
            raise AppException("Uploaded ZIP archive is empty.", status_code=422, code="empty_zip")

        job = IngestionJob(
            id=job_id,
            project_id=project.id,
            user_id=user.id,
            source_type="zip",
            source_ref=f"zip:{filename[:255]}",
            upload_storage_key=storage_key,
            upload_filename=filename[:255],
            upload_sha256=hasher.hexdigest(),
            status="queued",
            stage="validating_input",
            max_retries=self.settings.ingestion_max_retries,
        )
        job = self.repo.create_job(job)
        self._dispatch_job(job)
        return job

    def get_job_owned(self, user: User, job_id: uuid.UUID) -> IngestionJob:
        job = self.repo.get_job(job_id)
        if job is None:
            raise NotFoundError("Ingestion job not found.")
        if job.user_id != user.id:
            raise ForbiddenError("You do not have permission to access this ingestion job.")
        return job

    def list_project_jobs(self, user: User, project_id: uuid.UUID) -> list[IngestionJob]:
        project = self.projects.get_project(user, project_id)
        return self.repo.list_jobs_for_project(project.id)

    def cancel_job(self, user: User, job_id: uuid.UUID) -> IngestionJob:
        job = self.get_job_owned(user, job_id)
        if job.status in {"completed", "failed", "cancelled"}:
            return job
        if job.status == "queued":
            job.status = "cancelled"
        else:
            job.status = "cancellation_requested"
        self.db.commit()
        self.db.refresh(job)
        return job

    def retry_job(self, user: User, job_id: uuid.UUID) -> IngestionJob:
        job = self.get_job_owned(user, job_id)
        if job.status not in {"failed", "cancelled"}:
            raise ConflictError("Only failed or cancelled ingestion jobs can be retried.")
        if job.retry_count >= job.max_retries:
            raise ConflictError("Maximum retry attempts reached for this ingestion job.")
        if job.source_type == "zip" and (not job.upload_storage_key or not self.storage.get_upload_path(job.upload_storage_key).exists()):
            raise ConflictError("Original ZIP upload is no longer available; please upload it again.")

        self._enforce_concurrency(user)
        job.retry_count += 1
        job.status = "queued"
        job.stage = "validating_input"
        job.error_code = None
        job.error_message = None
        job.completed_at = None
        self.db.commit()
        self._dispatch_job(job)
        self.db.refresh(job)
        return job

    def list_project_snapshots(self, user: User, project_id: uuid.UUID) -> list[RepositorySnapshot]:
        project = self.projects.get_project(user, project_id)
        return self.repo.list_snapshots_for_project(project.id)

    def get_snapshot_owned(self, user: User, snapshot_id: uuid.UUID) -> RepositorySnapshot:
        snapshot = self.repo.get_snapshot(snapshot_id)
        if snapshot is None:
            raise NotFoundError("Repository snapshot not found.")
        # Reuse project ownership check
        self.projects.get_project(user, snapshot.project_id)
        return snapshot

    def get_snapshot_tree(self, user: User, snapshot_id: uuid.UUID) -> list[TreeNodeResponse]:
        snapshot = self.get_snapshot_owned(user, snapshot_id)
        files = self.repo.get_all_files_for_tree(snapshot.id)

        root_children: dict[str, Any] = {}
        for f in files:
            parts = f.relative_path.split("/")
            cursor = root_children
            accum: list[str] = []
            for part in parts[:-1]:
                accum.append(part)
                node = cursor.setdefault(
                    part,
                    {"_meta": {"name": part, "path": "/".join(accum), "type": "folder"}, "_children": {}},
                )
                cursor = node["_children"]
            leaf_name = parts[-1]
            cursor[leaf_name] = {
                "_meta": {
                    "name": leaf_name,
                    "path": f.relative_path,
                    "type": "file",
                    "file_id": f.id,
                    "language": f.language,
                    "size_bytes": f.size_bytes,
                    "is_excluded": f.is_excluded,
                    "is_sensitive": f.is_sensitive,
                },
                "_children": {},
            }

        def _convert(mapping: dict[str, Any]) -> list[TreeNodeResponse]:
            items: list[TreeNodeResponse] = []
            for key in sorted(mapping.keys()):
                entry = mapping[key]
                meta = entry["_meta"]
                children = _convert(entry["_children"]) if meta["type"] == "folder" else []
                items.append(TreeNodeResponse(**meta, children=children))
            items.sort(key=lambda n: (0 if n.type == "folder" else 1, n.name.lower()))
            return items

        return _convert(root_children)

    def get_file_content(
        self, user: User, snapshot_id: uuid.UUID, file_id: uuid.UUID
    ) -> FileContentResponse:
        snapshot = self.get_snapshot_owned(user, snapshot_id)
        sf = self.repo.get_source_file(snapshot.id, file_id)
        if sf is None:
            raise NotFoundError("Source file not found in this snapshot.")

        base = {
            "file_id": sf.id,
            "relative_path": sf.relative_path,
            "language": sf.language,
            "size_bytes": sf.size_bytes,
            "encoding": sf.encoding,
            "line_count": sf.line_count,
        }
        if sf.is_sensitive:
            return FileContentResponse(
                **base,
                preview_status="sensitive",
                message="Preview restricted: file may contain sensitive credentials or secrets.",
            )
        if sf.is_binary:
            return FileContentResponse(
                **base,
                preview_status="binary",
                message="Binary file preview is not supported.",
            )
        if sf.is_excluded:
            return FileContentResponse(
                **base,
                preview_status="unavailable",
                message=f"Preview restricted for excluded file ({sf.exclusion_reason or 'excluded'}).",
            )
        if sf.size_bytes > self.settings.max_preview_file_bytes:
            return FileContentResponse(
                **base,
                preview_status="oversized",
                message="File exceeds the 1 MB text preview limit.",
            )

        try:
            path = self.storage.resolve_snapshot_file(snapshot.storage_ref, sf.relative_path)
            if not path.is_file():
                return FileContentResponse(
                    **base,
                    preview_status="unavailable",
                    message="Stored snapshot file is unavailable.",
                )
            content = path.read_text(encoding=sf.encoding or "utf-8", errors="replace")
            return FileContentResponse(**base, preview_status="ok", content=content)
        except IngestionError as exc:
            return FileContentResponse(**base, preview_status="unavailable", message=exc.message)

    def get_statistics(self, user: User, snapshot_id: uuid.UUID) -> SnapshotStatisticsResponse:
        snapshot = self.get_snapshot_owned(user, snapshot_id)
        dominant = snapshot.language_stats[0]["language"] if snapshot.language_stats else None
        return SnapshotStatisticsResponse(
            snapshot_id=snapshot.id,
            source_type=snapshot.source_type,
            repository_url=snapshot.repository_url,
            branch=snapshot.branch,
            commit_sha=snapshot.commit_sha,
            archive_name=snapshot.archive_name,
            total_files=snapshot.total_files,
            source_file_count=snapshot.source_file_count,
            excluded_file_count=snapshot.excluded_file_count,
            total_bytes=snapshot.total_bytes,
            dominant_language=dominant,
            language_stats=snapshot.language_stats,
            framework_metadata=snapshot.framework_metadata,
            created_at=snapshot.created_at,
        )
