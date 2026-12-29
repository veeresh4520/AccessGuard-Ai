"""Deterministic code intelligence service tools (foundation for Phase 4 RAG & Phase 5 agents)."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.storage import LocalSnapshotStorage
from app.intelligence.graph_engine import (
    bounded_bfs_neighbors,
    bounded_shortest_path,
    build_dependency_graph,
)
from app.models.intelligence import ApiEndpoint, CodeRelationship, CodeSymbol
from app.models.source_file import SourceFile


def list_repository_files(db: Session, snapshot_id: uuid.UUID, *, limit: int = 200) -> list[dict[str, Any]]:
    stmt = (
        select(SourceFile)
        .where(SourceFile.snapshot_id == snapshot_id)
        .order_by(SourceFile.relative_path.asc())
        .limit(min(limit, 500))
    )
    return [
        {
            "file_id": str(f.id),
            "relative_path": f.relative_path,
            "language": f.language,
            "size_bytes": f.size_bytes,
            "is_excluded": f.is_excluded,
        }
        for f in db.execute(stmt).scalars().all()
    ]


def get_source_range(
    storage_ref: str, relative_path: str, start_line: int, end_line: int, *, max_lines: int = 200
) -> str:
    """Return exact 1-based line slice from an immutable snapshot file."""
    path = LocalSnapshotStorage().resolve_snapshot_file(storage_ref, relative_path)
    if not path.is_file():
        return ""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    s = max(1, start_line) - 1
    e = min(len(lines), max(start_line, end_line), s + max_lines)
    return "\n".join(lines[s:e])


def find_symbol(
    db: Session,
    snapshot_id: uuid.UUID,
    query: str,
    *,
    symbol_type: str | None = None,
    limit: int = 50,
) -> list[CodeSymbol]:
    filters = [CodeSymbol.snapshot_id == snapshot_id, CodeSymbol.name.ilike(f"%{query}%")]
    if symbol_type:
        filters.append(CodeSymbol.symbol_type == symbol_type)
    stmt = select(CodeSymbol).where(*filters).order_by(CodeSymbol.name.asc()).limit(min(limit, 200))
    return list(db.execute(stmt).scalars().all())


def get_file_symbols(db: Session, snapshot_id: uuid.UUID, file_id: uuid.UUID) -> list[CodeSymbol]:
    stmt = (
        select(CodeSymbol)
        .where(CodeSymbol.snapshot_id == snapshot_id, CodeSymbol.source_file_id == file_id)
        .order_by(CodeSymbol.start_line.asc())
    )
    return list(db.execute(stmt).scalars().all())


def get_file_dependencies(db: Session, snapshot_id: uuid.UUID, relative_path: str) -> dict[str, list[dict[str, Any]]]:
    file_node = f"file:{relative_path}"
    outgoing = db.execute(
        select(CodeRelationship).where(
            CodeRelationship.snapshot_id == snapshot_id,
            CodeRelationship.source_node_id == file_node,
        )
    ).scalars().all()
    incoming = db.execute(
        select(CodeRelationship).where(
            CodeRelationship.snapshot_id == snapshot_id,
            CodeRelationship.target_node_id == file_node,
        )
    ).scalars().all()

    return {
        "outgoing": [
            {
                "target": r.target_label,
                "target_node_id": r.target_node_id,
                "relationship_type": r.relationship_type,
                "resolution_status": r.resolution_status,
                "start_line": r.start_line,
                "evidence": r.evidence,
            }
            for r in outgoing
        ],
        "incoming": [
            {
                "source": r.source_label,
                "source_node_id": r.source_node_id,
                "relationship_type": r.relationship_type,
                "resolution_status": r.resolution_status,
                "relative_path": r.relative_path,
                "start_line": r.start_line,
            }
            for r in incoming
        ],
    }


def list_api_endpoints(db: Session, snapshot_id: uuid.UUID, *, limit: int = 200) -> list[ApiEndpoint]:
    stmt = (
        select(ApiEndpoint)
        .where(ApiEndpoint.snapshot_id == snapshot_id)
        .order_by(ApiEndpoint.route_pattern.asc())
        .limit(min(limit, 500))
    )
    return list(db.execute(stmt).scalars().all())


def get_impact_candidates(
    db: Session, snapshot_id: uuid.UUID, node_id: str, *, max_depth: int | None = None
) -> dict[str, Any]:
    depth = max_depth or get_settings().max_traversal_depth
    rels = list(
        db.execute(select(CodeRelationship).where(CodeRelationship.snapshot_id == snapshot_id))
        .scalars()
        .all()
    )
    g = build_dependency_graph(rels)
    dependents = bounded_bfs_neighbors(g, node_id, direction="incoming", max_depth=depth, max_nodes=100)
    dependencies = bounded_bfs_neighbors(g, node_id, direction="outgoing", max_depth=depth, max_nodes=100)
    return {
        "node_id": node_id,
        "max_depth": depth,
        "potential_dependents": dependents,
        "outgoing_dependencies": dependencies,
        "note": "Static graph analysis indicates potential impact, not guaranteed runtime impact.",
    }


def get_dependency_path(
    db: Session, snapshot_id: uuid.UUID, source_node_id: str, target_node_id: str
) -> list[str] | None:
    rels = list(
        db.execute(select(CodeRelationship).where(CodeRelationship.snapshot_id == snapshot_id))
        .scalars()
        .all()
    )
    g = build_dependency_graph(rels)
    return bounded_shortest_path(g, source_node_id, target_node_id, max_depth=get_settings().max_traversal_depth)


def search_source_text(
    db: Session,
    storage_ref: str,
    snapshot_id: uuid.UUID,
    query: str,
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Bounded plain-text keyword search skipping binary/sensitive/excluded files."""
    if not query.strip():
        return []
    q = query.lower()
    store = LocalSnapshotStorage()
    files = db.execute(
        select(SourceFile).where(
            SourceFile.snapshot_id == snapshot_id,
            SourceFile.is_excluded.is_(False),
            SourceFile.is_binary.is_(False),
            SourceFile.is_sensitive.is_(False),
        )
    ).scalars().all()

    matches: list[dict[str, Any]] = []
    for f in files:
        if f.size_bytes > 1_048_576:
            continue
        try:
            path = store.resolve_snapshot_file(storage_ref, f.relative_path)
            if not path.is_file():
                continue
            for idx, line in enumerate(path.read_text(encoding=f.encoding or "utf-8", errors="replace").splitlines(), start=1):
                if q in line.lower():
                    matches.append({
                        "file_id": str(f.id),
                        "relative_path": f.relative_path,
                        "line": idx,
                        "snippet": line[:240],
                    })
                    if len(matches) >= limit:
                        return matches
        except Exception:
            continue
    return matches
