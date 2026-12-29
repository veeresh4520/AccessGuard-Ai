"""Bounded dependency impact analysis reusing Phase 3 NetworkX graph."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.intelligence.graph_engine import bounded_bfs_neighbors, build_dependency_graph
from app.models.intelligence import CodeRelationship


def analyze_file_impact(
    db: Session,
    snapshot_id: uuid.UUID,
    file_path: str,
    *,
    max_depth: int = 2,
) -> dict[str, Any]:
    rels = list(
        db.execute(select(CodeRelationship).where(CodeRelationship.snapshot_id == snapshot_id)).scalars()
    )
    if not rels:
        return {
            "target_file": file_path,
            "incoming_dependents": [],
            "outgoing_dependencies": [],
            "note": "No dependency graph edges indexed for this snapshot yet.",
        }

    g = build_dependency_graph(rels)
    node_id = f"file:{file_path.replace(chr(92), '/')}"
    incoming = bounded_bfs_neighbors(g, node_id, direction="incoming", max_depth=max_depth, max_nodes=20)
    outgoing = bounded_bfs_neighbors(g, node_id, direction="outgoing", max_depth=max_depth, max_nodes=20)
    return {
        "target_file": file_path,
        "incoming_dependents": incoming,
        "outgoing_dependencies": outgoing,
        "note": "Static graph traversal identifies potential impact candidates, not confirmed runtime effects.",
    }
