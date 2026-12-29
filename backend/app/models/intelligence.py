import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class IntelligenceJob(Base):
    __tablename__ = "intelligence_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("repository_snapshots.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(30), default="queued", index=True, nullable=False)
    stage: Mapped[str] = mapped_column(String(60), default="loading_snapshot", nullable=False)
    processed_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_eligible_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    parser_config_version: Mapped[str] = mapped_column(String(40), default="1.0.0", nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    celery_task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ParsedFileRecord(Base):
    __tablename__ = "parsed_files"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "source_file_id", name="uq_parsed_files_snapshot_file"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("source_files.id", ondelete="CASCADE"), index=True, nullable=False
    )
    language: Mapped[str] = mapped_column(String(40), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(40), nullable=False)
    parse_status: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    syntax_error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    symbol_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)


class CodeSymbol(Base):
    __tablename__ = "code_symbols"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("source_files.id", ondelete="CASCADE"), index=True, nullable=False
    )
    relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    qualified_name: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    symbol_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    parent_symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("code_symbols.id", ondelete="SET NULL"), nullable=True
    )
    visibility: Mapped[str | None] = mapped_column(String(30), nullable=True)
    modifiers: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    parameters: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    return_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 1-based line numbers for display; 0-based columns; byte offsets
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    start_col: Mapped[int] = mapped_column(Integer, nullable=False)
    end_col: Mapped[int] = mapped_column(Integer, nullable=False)
    start_byte: Mapped[int] = mapped_column(Integer, nullable=False)
    end_byte: Mapped[int] = mapped_column(Integer, nullable=False)


class CodeRelationship(Base):
    __tablename__ = "code_relationships"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_node_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    source_node_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_label: Mapped[str] = mapped_column(String(512), nullable=False)
    target_node_id: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    target_node_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_label: Mapped[str] = mapped_column(String(512), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    extra_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class ApiEndpoint(Base):
    __tablename__ = "api_endpoints"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("source_files.id", ondelete="CASCADE"), index=True, nullable=False
    )
    http_method: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    route_pattern: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    framework: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    handler_symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("code_symbols.id", ondelete="SET NULL"), nullable=True
    )
    handler_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    controller_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    middleware_refs: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    related_calls: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(30), default="complete", nullable=False)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)


class ParsingDiagnostic(Base):
    __tablename__ = "parsing_diagnostics"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("source_files.id", ondelete="CASCADE"), index=True, nullable=False
    )
    diagnostic_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    start_col: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
