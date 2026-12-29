import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class GitHubIngestionRequest(BaseModel):
    repository_url: str = Field(min_length=1, max_length=500)
    branch: str | None = Field(default=None, max_length=200)


class IngestionJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    source_type: str
    source_ref: str
    requested_branch: str | None
    upload_filename: str | None
    status: str
    stage: str
    processed_files: int
    total_files: int | None
    error_code: str | None
    error_message: str | None
    retry_count: int
    max_retries: int
    snapshot_id: uuid.UUID | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class SnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    ingestion_job_id: uuid.UUID | None
    source_type: str
    repository_url: str | None
    owner: str | None
    repo_name: str | None
    branch: str | None
    commit_sha: str | None
    archive_name: str | None
    archive_sha256: str | None
    manifest_hash: str
    total_files: int
    source_file_count: int
    excluded_file_count: int
    total_bytes: int
    language_stats: list[dict[str, Any]]
    framework_metadata: list[dict[str, Any]]
    status: str
    created_at: datetime


class SourceFileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    relative_path: str
    file_name: str
    extension: str
    language: str
    size_bytes: int
    sha256_hash: str
    is_binary: bool
    encoding: str | None
    line_count: int | None
    is_excluded: bool
    exclusion_reason: str | None
    is_sensitive: bool
    sensitive_reason: str | None


class SourceFileListResponse(BaseModel):
    items: list[SourceFileResponse]
    total: int
    page: int
    page_size: int


class FileContentResponse(BaseModel):
    file_id: uuid.UUID
    relative_path: str
    language: str
    size_bytes: int
    encoding: str | None
    line_count: int | None
    preview_status: str  # ok | binary | oversized | sensitive | unavailable
    message: str | None = None
    content: str | None = None


class TreeNodeResponse(BaseModel):
    name: str
    path: str
    type: str  # folder | file
    file_id: uuid.UUID | None = None
    language: str | None = None
    size_bytes: int | None = None
    is_excluded: bool = False
    is_sensitive: bool = False
    children: list["TreeNodeResponse"] = Field(default_factory=list)


class SnapshotStatisticsResponse(BaseModel):
    snapshot_id: uuid.UUID
    source_type: str
    repository_url: str | None
    branch: str | None
    commit_sha: str | None
    archive_name: str | None
    total_files: int
    source_file_count: int
    excluded_file_count: int
    total_bytes: int
    dominant_language: str | None
    language_stats: list[dict[str, Any]]
    framework_metadata: list[dict[str, Any]]
    created_at: datetime
