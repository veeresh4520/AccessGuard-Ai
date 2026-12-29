import os
import shutil
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import get_settings
from app.ingestion.errors import IngestionError


class SnapshotStorage(ABC):
    """Storage abstraction enabling local volume storage today and object storage later."""

    @abstractmethod
    def create_upload_path(self, job_id: uuid.UUID) -> tuple[str, Path]: ...

    @abstractmethod
    def create_workspace(self, job_id: uuid.UUID) -> Path: ...

    @abstractmethod
    def cleanup_workspace(self, job_id: uuid.UUID) -> None: ...

    @abstractmethod
    def delete_upload(self, storage_key: str | None) -> None: ...

    @abstractmethod
    def finalize_snapshot(self, snapshot_id: uuid.UUID, workspace_dir: Path) -> str: ...

    @abstractmethod
    def resolve_snapshot_file(self, storage_ref: str, relative_path: str) -> Path: ...

    @abstractmethod
    def get_upload_path(self, storage_key: str) -> Path: ...


class LocalSnapshotStorage(SnapshotStorage):
    """Filesystem storage backed by a shared persistent Docker volume."""

    def __init__(self, root_dir: str | None = None) -> None:
        root = Path(root_dir or get_settings().storage_root).resolve()
        self.root = root
        self.uploads_dir = root / "uploads"
        self.workspaces_dir = root / "workspaces"
        self.snapshots_dir = root / "snapshots"
        for d in (self.uploads_dir, self.workspaces_dir, self.snapshots_dir):
            d.mkdir(parents=True, exist_ok=True)

    def _ensure_within(self, base: Path, target: Path) -> Path:
        base_resolved = base.resolve()
        target_resolved = target.resolve()
        if target_resolved != base_resolved and base_resolved not in target_resolved.parents:
            raise IngestionError("path_traversal", "Resolved path escapes allowed storage directory.")
        return target_resolved

    def create_upload_path(self, job_id: uuid.UUID) -> tuple[str, Path]:
        key = f"uploads/{job_id}.zip"
        return key, self._ensure_within(self.uploads_dir, self.uploads_dir / f"{job_id}.zip")

    def get_upload_path(self, storage_key: str) -> Path:
        filename = Path(storage_key).name
        return self._ensure_within(self.uploads_dir, self.uploads_dir / filename)

    def delete_upload(self, storage_key: str | None) -> None:
        if not storage_key:
            return
        try:
            path = self.get_upload_path(storage_key)
            if path.exists():
                path.unlink()
        except Exception:
            pass

    def create_workspace(self, job_id: uuid.UUID) -> Path:
        ws = self._ensure_within(self.workspaces_dir, self.workspaces_dir / str(job_id))
        if ws.exists():
            shutil.rmtree(ws, ignore_errors=True)
        ws.mkdir(parents=True, exist_ok=True)
        return ws

    def cleanup_workspace(self, job_id: uuid.UUID) -> None:
        ws = self.workspaces_dir / str(job_id)
        if ws.exists():
            shutil.rmtree(ws, ignore_errors=True)

    def finalize_snapshot(self, snapshot_id: uuid.UUID, workspace_dir: Path) -> str:
        dest = self._ensure_within(self.snapshots_dir, self.snapshots_dir / str(snapshot_id))
        if dest.exists():
            # Already finalized (idempotent duplicate delivery)
            return f"snapshots/{snapshot_id}"
        try:
            os.replace(workspace_dir, dest)
        except OSError:
            shutil.copytree(workspace_dir, dest, symlinks=False)
            shutil.rmtree(workspace_dir, ignore_errors=True)
        return f"snapshots/{snapshot_id}"

    def resolve_snapshot_file(self, storage_ref: str, relative_path: str) -> Path:
        snap_name = Path(storage_ref).name
        snap_dir = self._ensure_within(self.snapshots_dir, self.snapshots_dir / snap_name)
        candidate = snap_dir / relative_path
        if candidate.is_symlink():
            raise IngestionError("symlink_rejected", "Symbolic links cannot be accessed.")
        return self._ensure_within(snap_dir, candidate)
