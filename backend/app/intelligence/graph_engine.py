from collections import deque
from typing import Any

import networkx as nx

from app.models.intelligence import CodeRelationship


def build_dependency_graph(relationships: list[CodeRelationship]) -> nx.MultiDiGraph:
    """Build a directed multigraph from persisted CodeRelationship rows."""
    g = nx.MultiDiGraph()
    for rel in relationships:
        src = rel.source_node_id
        g.add_node(src, node_type=rel.source_node_type, label=rel.source_label, path=rel.relative_path)
        tgt = rel.target_node_id or f"unresolved:{rel.target_label}"
        g.add_node(tgt, node_type=rel.target_node_type, label=rel.target_label)
        g.add_edge(
            src,
            tgt,
            key=str(rel.id),
            relationship_type=rel.relationship_type,
            resolution_status=rel.resolution_status,
            relative_path=rel.relative_path,
            start_line=rel.start_line,
            evidence=rel.evidence,
        )
    return g


def bounded_bfs_neighbors(
    g: nx.MultiDiGraph,
    start_node: str,
    *,
    direction: str = "outgoing",
    max_depth: int = 3,
    max_nodes: int = 100,
) -> list[dict[str, Any]]:
    """Bounded BFS traversal returning reachable nodes with hop distance."""
    if start_node not in g:
        return []
    visited: dict[str, int] = {start_node: 0}
    queue: deque[tuple[str, int]] = deque([(start_node, 0)])
    results: list[dict[str, Any]] = []

    while queue and len(visited) < max_nodes:
        node, depth = queue.popleft()
        if depth >= max_depth:
            continue
        neighbors = (
            g.successors(node)
            if direction == "outgoing"
            else g.predecessors(node)
            if direction == "incoming"
            else set(g.successors(node)) | set(g.predecessors(node))
        )
        for nxt in neighbors:
            if nxt in visited:
                continue
            visited[nxt] = depth + 1
            data = g.nodes[nxt]
            results.append({
                "node_id": nxt,
                "label": data.get("label", nxt),
                "node_type": data.get("node_type", "unknown"),
                "path": data.get("path"),
                "depth": depth + 1,
            })
            queue.append((nxt, depth + 1))
            if len(visited) >= max_nodes:
                break
    return results


def bounded_shortest_path(
    g: nx.MultiDiGraph, source: str, target: str, *, max_depth: int = 6
) -> list[str] | None:
    if source not in g or target not in g:
        return None
    try:
        path = nx.shortest_path(g, source=source, target=target)
        return path if len(path) - 1 <= max_depth else None
    except nx.NetworkXNoPath:
        return None


def detect_bounded_cycles(g: nx.MultiDiGraph, *, max_cycles: int = 20) -> list[list[str]]:
    """Detect simple directed cycles (capped so huge graphs cannot stall workers)."""
    simple = nx.DiGraph(g)
    cycles: list[list[str]] = []
    for cycle in nx.simple_cycles(simple):
        cycles.append(cycle)
        if len(cycles) >= max_cycles:
            break
    return cycles


def graph_summary(g: nx.MultiDiGraph) -> dict[str, Any]:
    simple = nx.DiGraph(g)
    sccs = [sorted(c) for c in nx.strongly_connected_components(simple) if len(c) > 1]
    return {
        "node_count": g.number_of_nodes(),
        "edge_count": g.number_of_edges(),
        "cycle_count": len(detect_bounded_cycles(g, max_cycles=20)),
        "strongly_connected_components": sccs[:10],
    }
