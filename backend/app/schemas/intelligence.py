import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class IntelligenceJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    status: str
    stage: str
    processed_files: int
    total_eligible_files: int
    parser_config_version: str
    error_code: str | None
    error_message: str | None
    retry_count: int
    max_retries: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class IntelligenceSummaryResponse(BaseModel):
    snapshot_id: uuid.UUID
    latest_job: IntelligenceJobResponse | None
    parsed_files: int
    parsed_with_errors: int
    unsupported_files: int
    skipped_files: int
    failed_files: int
    total_symbols: int
    classes_count: int
    methods_count: int
    functions_count: int
    components_count: int
    endpoints_count: int
    relationships_count: int
    unresolved_relationships_count: int
    diagnostics_count: int


class CodeSymbolResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    snapshot_id: uuid.UUID
    source_file_id: uuid.UUID
    relative_path: str
    name: str
    qualified_name: str
    symbol_type: str
    parent_symbol_id: uuid.UUID | None
    visibility: str | None
    modifiers: list[str]
    parameters: list[dict[str, Any]]
    return_type: str | None
    signature: str | None
    doc_summary: str | None
    start_line: int
    end_line: int
    start_col: int
    end_col: int
    start_byte: int
    end_byte: int


class SymbolListResponse(BaseModel):
    items: list[CodeSymbolResponse]
    total: int
    page: int
    page_size: int


class ApiEndpointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    snapshot_id: uuid.UUID
    source_file_id: uuid.UUID
    http_method: str
    route_pattern: str
    framework: str
    handler_symbol_id: uuid.UUID | None
    handler_name: str | None
    controller_name: str | None
    middleware_refs: list[str]
    related_calls: list[str]
    relative_path: str
    start_line: int
    end_line: int
    resolution_status: str
    evidence: str | None


class DiagnosticResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    snapshot_id: uuid.UUID
    source_file_id: uuid.UUID
    diagnostic_type: str
    relative_path: str
    start_line: int
    end_line: int
    start_col: int
    message: str


class GraphNodeDTO(BaseModel):
    id: str
    label: str
    node_type: str
    path: str | None = None


class GraphEdgeDTO(BaseModel):
    id: str
    source: str
    target: str
    relationship_type: str
    resolution_status: str
    relative_path: str
    start_line: int
    evidence: str | None = None


class GraphResponse(BaseModel):
    snapshot_id: uuid.UUID
    nodes: list[GraphNodeDTO]
    edges: list[GraphEdgeDTO]
    summary: dict[str, Any]
    truncated: bool = False
