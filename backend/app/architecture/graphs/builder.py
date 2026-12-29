"""Build NetworkX MultiDiGraph architecture projections from Phase 3 intelligence."""

from __future__ import annotations

import uuid
from pathlib import PurePosixPath
from typing import Any

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.architecture.classifiers.layer_classifier import classify_layer
from app.architecture.schemas.architecture import ArchitectureEdgeSchema, ArchitectureNodeSchema, LayerType
from app.models.intelligence import ApiEndpoint, CodeRelationship
from app.models.source_file import SourceFile


def _module_and_package(rel_path: str) -> tuple[str, str]:
    parts = PurePosixPath(rel_path.replace("\\", "/")).parts
    if len(parts) <= 1:
        return "root", "root"
    module = parts[0]
    package = "/".join(parts[:-1])
    return module, package


def build_multidigraph_from_records(
    nodes: list[ArchitectureNodeSchema],
    edges: list[ArchitectureEdgeSchema],
    *,
    exclude_containment: bool = False,
) -> nx.MultiDiGraph:
    """Create a typed NetworkX MultiDiGraph preserving parallel relationship types."""
    g = nx.MultiDiGraph()
    for n in nodes:
        g.add_node(n.node_id, **n.model_dump())
    for e in edges:
        if exclude_containment and e.relationship_type == "BELONGS_TO":
            continue
        if e.source_id in g and e.target_id in g:
            g.add_edge(e.source_id, e.target_id, key=e.relationship_type, **e.model_dump())
    return g


def build_snapshot_architecture_graph(
    db: Session,
    snapshot_id: uuid.UUID,
    *,
    layer_overrides: dict[str, LayerType] | None = None,
    max_nodes: int = 500,
) -> tuple[list[ArchitectureNodeSchema], list[ArchitectureEdgeSchema], nx.MultiDiGraph]:
    """Transform Phase 3 DB records into hierarchical architecture nodes & MultiDiGraph."""
    overrides = layer_overrides or {}
    nodes_by_id: dict[str, ArchitectureNodeSchema] = {}
    edges: list[ArchitectureEdgeSchema] = []

    files = list(
        db.execute(
            select(SourceFile)
            .where(SourceFile.snapshot_id == snapshot_id, SourceFile.is_excluded.is_(False))
            .order_by(SourceFile.relative_path.asc())
            .limit(max_nodes)
        ).scalars()
    )

    path_to_file_node: dict[str, str] = {}
    for sf in files:
        norm = sf.relative_path.replace("\\", "/")
        mod, pkg = _module_and_package(norm)
        mod_id = f"module:{mod}"
        pkg_id = f"package:{pkg}"
        if mod_id not in nodes_by_id:
            nodes_by_id[mod_id] = ArchitectureNodeSchema(
                node_id=mod_id,
                node_type="module",
                display_name=mod,
                qualified_name=mod,
                module=mod,
                package=mod,
                layer=classify_layer(f"/{mod}/", mod, overrides.get(mod_id)),
                is_synthetic_group=True,
                confidence="confirmed",
            )
        if pkg_id not in nodes_by_id and pkg != mod:
            nodes_by_id[pkg_id] = ArchitectureNodeSchema(
                node_id=pkg_id,
                node_type="package",
                display_name=pkg.split("/")[-1],
                qualified_name=pkg,
                module=mod,
                package=pkg,
                layer=classify_layer(f"/{pkg}/", pkg, overrides.get(pkg_id)),
                parent_node_id=mod_id,
                is_synthetic_group=True,
                confidence="confirmed",
            )
            edges.append(
                ArchitectureEdgeSchema(
                    source_id=pkg_id,
                    target_id=mod_id,
                    relationship_type="BELONGS_TO",
                    evidence="Directory hierarchy",
                )
            )

        file_node_id = f"file:{norm}"
        path_to_file_node[norm] = file_node_id
        parent_id = pkg_id if pkg != mod else mod_id
        nodes_by_id[file_node_id] = ArchitectureNodeSchema(
            node_id=file_node_id,
            node_type="file",
            display_name=sf.file_name,
            qualified_name=norm,
            module=mod,
            package=pkg,
            layer=classify_layer(norm, sf.file_name, overrides.get(file_node_id)),
            technology=sf.language or "",
            source_path=norm,
            parent_node_id=parent_id,
            confidence="confirmed",
        )
        edges.append(
            ArchitectureEdgeSchema(
                source_id=file_node_id,
                target_id=parent_id,
                relationship_type="BELONGS_TO",
                source_path=norm,
                evidence="File containment",
            )
        )

    # API endpoints from Phase 3 intelligence
    endpoints = list(
        db.execute(select(ApiEndpoint).where(ApiEndpoint.snapshot_id == snapshot_id).limit(200)).scalars()
    )
    for ep in endpoints:
        norm = ep.relative_path.replace("\\", "/")
        ep_id = f"endpoint:{ep.http_method}:{ep.route_pattern}"
        if ep_id not in nodes_by_id:
            mod, pkg = _module_and_package(norm)
            nodes_by_id[ep_id] = ArchitectureNodeSchema(
                node_id=ep_id,
                node_type="endpoint",
                display_name=f"{ep.http_method} {ep.route_pattern}",
                qualified_name=f"{ep.http_method} {ep.route_pattern}",
                module=mod,
                package=pkg,
                layer="api",
                technology=ep.framework,
                source_path=norm,
                start_line=ep.start_line,
                end_line=ep.end_line,
                parent_node_id=path_to_file_node.get(norm),
                confidence="confirmed",
            )
        if norm in path_to_file_node:
            edges.append(
                ArchitectureEdgeSchema(
                    source_id=ep_id,
                    target_id=path_to_file_node[norm],
                    relationship_type="HANDLES_ROUTE",
                    source_path=norm,
                    start_line=ep.start_line,
                    evidence=f"{ep.framework} handler {ep.handler_name or ''}".strip(),
                )
            )

    # File/symbol relationships from Phase 3 intelligence
    rels = list(
        db.execute(select(CodeRelationship).where(CodeRelationship.snapshot_id == snapshot_id).limit(2000)).scalars()
    )
    rel_map: dict[str, Any] = {
        "imports": "IMPORTS",
        "calls": "CALLS",
        "extends": "EXTENDS",
        "implements": "IMPLEMENTS",
        "depends_on": "DEPENDS_ON",
    }
    for r in rels:
        src_norm = r.relative_path.replace("\\", "/")
        src_id = path_to_file_node.get(src_norm)
        if not src_id:
            continue
        tgt_label = (r.target_label or "").replace("\\", "/")
        tgt_id = path_to_file_node.get(tgt_label)
        if tgt_id is None:
            # Fuzzy match basename only when unambiguous
            matches = [fid for p, fid in path_to_file_node.items() if p.endswith(f"/{tgt_label}") or p.endswith(f"/{tgt_label}.py") or p.endswith(f"/{tgt_label}.ts")]
            tgt_id = matches[0] if len(matches) == 1 else None
        if tgt_id is None or tgt_id == src_id:
            continue
        mapped_type = rel_map.get((r.relationship_type or "").lower(), "DEPENDS_ON")
        edges.append(
            ArchitectureEdgeSchema(
                source_id=src_id,
                target_id=tgt_id,
                relationship_type=mapped_type,
                confidence="confirmed" if r.resolution_status == "complete" else "inferred",
                resolution_status=r.resolution_status,
                source_path=src_norm,
                start_line=r.start_line,
                evidence=r.evidence or "",
            )
        )

    nodes = list(nodes_by_id.values())
    graph = build_multidigraph_from_records(nodes, edges, exclude_containment=False)
    return nodes, edges, graph
