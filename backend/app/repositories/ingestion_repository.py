import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ingestion import IngestionJob, RepositorySnapshot
from app.models.source_file import SourceFile

ACTIVE_JOB_STATUSES = ("queued", "running", "cancellation_requested")


class IngestionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def count_active_jobs_for_user(self, user_id: uuid.UUID) -> int:
        stmt = select(func.count(IngestionJob.id)).where(
            IngestionJob.user_id == user_id,
            IngestionJob.status.in_(ACTIVE_JOB_STATUSES),
        )
        return int(self.db.execute(stmt).scalar_one() or 0)

    def create_job(self, job: IngestionJob) -> IngestionJob:
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def get_job(self, job_id: uuid.UUID) -> IngestionJob | None:
        return self.db.get(IngestionJob, job_id)

    def list_jobs_for_project(self, project_id: uuid.UUID) -> list[IngestionJob]:
        stmt = (
            select(IngestionJob)
            .where(IngestionJob.project_id == project_id)
            .order_by(IngestionJob.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_snapshot(self, snapshot_id: uuid.UUID) -> RepositorySnapshot | None:
        return self.db.get(RepositorySnapshot, snapshot_id)

    def list_snapshots_for_project(self, project_id: uuid.UUID) -> list[RepositorySnapshot]:
        stmt = (
            select(RepositorySnapshot)
            .where(RepositorySnapshot.project_id == project_id)
            .order_by(RepositorySnapshot.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def find_snapshot_by_manifest(
        self, project_id: uuid.UUID, manifest_hash: str
    ) -> RepositorySnapshot | None:
        stmt = (
            select(RepositorySnapshot)
            .where(
                RepositorySnapshot.project_id == project_id,
                RepositorySnapshot.manifest_hash == manifest_hash,
            )
            .order_by(RepositorySnapshot.created_at.desc())
        )
        return self.db.execute(stmt).scalars().first()

    def list_files_for_snapshot(
        self,
        snapshot_id: uuid.UUID,
        *,
        search: str | None = None,
        language: str | None = None,
        include_excluded: bool = True,
        page: int = 1,
        page_size: int = 100,
    ) -> tuple[list[SourceFile], int]:
        filters = [SourceFile.snapshot_id == snapshot_id]
        if not include_excluded:
            filters.append(SourceFile.is_excluded.is_(False))
        if language:
            filters.append(SourceFile.language == language)
        if search:
            filters.append(SourceFile.relative_path.ilike(f"%{search}%"))

        total = int(
            self.db.execute(select(func.count(SourceFile.id)).where(*filters)).scalar_one() or 0
        )
        stmt = (
            select(SourceFile)
            .where(*filters)
            .order_by(SourceFile.relative_path.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(self.db.execute(stmt).scalars().all())
        return items, total

    def get_all_files_for_tree(self, snapshot_id: uuid.UUID) -> list[SourceFile]:
        stmt = (
            select(SourceFile)
            .where(SourceFile.snapshot_id == snapshot_id)
            .order_by(SourceFile.relative_path.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_source_file(self, snapshot_id: uuid.UUID, file_id: uuid.UUID) -> SourceFile | None:
        stmt = select(SourceFile).where(
            SourceFile.id == file_id, SourceFile.snapshot_id == snapshot_id
        )
        return self.db.execute(stmt).scalar_one_or_none()
