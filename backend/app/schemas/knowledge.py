import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    index_version_id: uuid.UUID | None
    status: str
    stage: str
    eligible_files: int
    processed_files: int
    total_chunks: int
    embeddings_generated: int
    embeddings_reused: int
    failed_chunks: int
    embedding_model: str
    duration_ms: float | None
    error_code: str | None
    error_message: str | None
    retry_count: int
    max_retries: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class KnowledgeStatusResponse(BaseModel):
    snapshot_id: uuid.UUID
    latest_job: KnowledgeJobResponse | None
    active_provider: str
    active_model: str
    embedding_dimension: int
    total_chunks: int
    total_embeddings: int
    embeddings_generated: int
    embeddings_reused: int
    failed_chunks: int
    duration_ms: float | None
    ready: bool


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    mode: Literal["semantic", "keyword", "hybrid"] = "hybrid"
    top_k: int = Field(default=8, ge=1, le=30)
    use_graph: bool = True
    language: str | None = Field(default=None, max_length=40)
    token_budget: int | None = Field(default=None, ge=256, le=32000)


class RetrievedChunkDTO(BaseModel):
    chunk_id: str
    snapshot_id: str
    relative_path: str
    language: str
    symbol_id: str | None
    qualified_symbol_name: str | None
    chunk_type: str
    start_line: int
    end_line: int
    content: str
    token_count: int
    score: float
    retrieval_method: str
    reasons: list[str]
    provenance: dict[str, Any]


class KnowledgeSearchResponse(BaseModel):
    snapshot_id: str
    query: str
    mode: str
    graph_expanded: bool
    insufficient_context: bool
    token_budget: int
    tokens_used: int
    truncated: bool
    items: list[RetrievedChunkDTO]
