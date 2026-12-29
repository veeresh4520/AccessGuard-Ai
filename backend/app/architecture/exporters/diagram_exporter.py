"""Safe, injection-sanitized architecture diagram exporters (JSON & Mermaid)."""

from __future__ import annotations

import hashlib
import re
from typing import Any

import networkx as nx

_SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_]")


def _sanitize_label(text: str) -> str:
    # Strip quotes, brackets, HTML angle brackets, pipes, and newlines to prevent Mermaid/XSS injection
    cleaned = re.sub(r'["\'<>`\[\]{}|\r\n;]', " ", str(text or ""))
    return re.sub(r"\s+", " ", cleaned).strip()[:80]


def _safe_node_key(node_id: str) -> str:
    prefix = _SAFE_ID_RE.sub("_", node_id)[:24]
    h = hashlib.sha256(node_id.encode("utf-8")).hexdigest()[:6]
    return f"n_{prefix}_{h}"


def export_mermaid_flowchart(graph: nx.MultiDiGraph, *, max_nodes: int = 80, max_edges: int = 150) -> str:
    lines = ["flowchart LR"]
    node_list = list(graph.nodes(data=True))[:max_nodes]
    allowed = {n for n, _ in node_list}
    for nid, data in node_list:
        key = _safe_node_key(nid)
        label = _sanitize_label(data.get("display_name") or nid)
        layer = _sanitize_label(data.get("layer") or "unknown")
        lines.append(f'  {key}["{label} ({layer})"]')

    count = 0
    for u, v, data in graph.edges(data=True):
        if data.get("relationship_type") == "BELONGS_TO":
            continue
        if u in allowed and v in allowed:
            rt = _sanitize_label(data.get("relationship_type") or "DEPENDS_ON")
            lines.append(f"  {_safe_node_key(u)} -->|{rt}| {_safe_node_key(v)}")
            count += 1
            if count >= max_edges:
                break
    return "\n".join(lines)


def export_json(graph: nx.MultiDiGraph, *, max_nodes: int = 200) -> dict[str, Any]:
    node_items = list(graph.nodes(data=True))[:max_nodes]
    allowed = {n for n, _ in node_items}
    return {
        "nodes": [dict(d, node_id=n) for n, d in node_items],
        "edges": [
            dict(d, source_id=u, target_id=v)
            for u, v, d in graph.edges(data=True)
            if u in allowed and v in allowed
        ],
    }
