"""Compare two architecture snapshots deterministically."""

from __future__ import annotations

from typing import Any

import networkx as nx


def compare_architecture_snapshots(
    base_graph: nx.MultiDiGraph,
    head_graph: nx.MultiDiGraph,
) -> dict[str, Any]:
    base_nodes = set(base_graph.nodes())
    head_nodes = set(head_graph.nodes())

    base_edges = {
        (u, v, d.get("relationship_type", "DEPENDS_ON"))
        for u, v, d in base_graph.edges(data=True)
        if d.get("relationship_type") != "BELONGS_TO"
    }
    head_edges = {
        (u, v, d.get("relationship_type", "DEPENDS_ON"))
        for u, v, d in head_graph.edges(data=True)
        if d.get("relationship_type") != "BELONGS_TO"
    }

    return {
        "added_nodes": sorted(head_nodes - base_nodes),
        "removed_nodes": sorted(base_nodes - head_nodes),
        "added_relationships": [
            {"source": u, "target": v, "relationship_type": rt} for u, v, rt in sorted(head_edges - base_edges)
        ],
        "removed_relationships": [
            {"source": u, "target": v, "relationship_type": rt} for u, v, rt in sorted(base_edges - head_edges)
        ],
        "node_count_delta": len(head_nodes) - len(base_nodes),
        "edge_count_delta": len(head_edges) - len(base_edges),
    }
