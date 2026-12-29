import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.intelligence.graph_engine import bounded_bfs_neighbors, build_dependency_graph
from app.models.intelligence import CodeRelationship
from app.models.knowledge import CodeChunk
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.search import (
    RetrievedChunk,
    keyword_search,
    reciprocal_rank_fusion,
    semantic_search,
)


def expand_with_graph(
    db: Session,
    snapshot_id: uuid.UUID,
    seeds: list[RetrievedChunk],
    *,
    max_depth: int = 2,
    max_extra_chunks: int = 5,
) -> list[RetrievedChunk]:
    """Bounded BFS expansion over Phase 3 NetworkX dependency graph."""
    if not seeds or max_extra_chunks <= 0:
        return []

    rels = list(
        db.execute(select(CodeRelationship).where(CodeRelationship.snapshot_id == snapshot_id))
        .scalars()
        .all()
    )
    if not rels:
        return []

    g = build_dependency_graph(rels)
    seen_chunk_ids = {s.chunk_id for s in seeds}
    seen_paths = {s.relative_path for s in seeds}
    candidate_paths: list[tuple[str, int, str]] = []

    for seed in seeds[:5]:
        file_node = f"file:{seed.relative_path}"
        for direction in ("outgoing", "incoming"):
            neighbors = bounded_bfs_neighbors(g, file_node, direction=direction, max_depth=max_depth, max_nodes=25)
            for nb in neighbors:
                path = nb.get("path")
                if path and path not in seen_paths:
                    seen_paths.add(path)
                    candidate_paths.append((path, nb["depth"], f"graph {direction} from {seed.relative_path} (hop {nb['depth']})"))

    if not candidate_paths:
        return []

    extra: list[RetrievedChunk] = []
    for rel_path, depth, reason in candidate_paths:
        chunks = list(
            db.execute(
                select(CodeChunk)
                .where(CodeChunk.snapshot_id == snapshot_id, CodeChunk.relative_path == rel_path)
                .order_by(CodeChunk.start_line.asc())
                .limit(1)
            )
            .scalars()
            .all()
        )
        for c in chunks:
            if str(c.id) in seen_chunk_ids:
                continue
            seen_chunk_ids.add(str(c.id))
            extra.append(
                RetrievedChunk(
                    chunk_id=str(c.id),
                    snapshot_id=str(c.snapshot_id),
                    relative_path=c.relative_path,
                    language=c.language,
                    symbol_id=str(c.symbol_id) if c.symbol_id else None,
                    qualified_symbol_name=c.qualified_symbol_name,
                    chunk_type=c.chunk_type,
                    start_line=c.start_line,
                    end_line=c.end_line,
                    content=c.content,
                    token_count=c.token_count,
                    score=round(0.01 / max(1, depth), 6),
                    retrieval_method="graph_expanded",
                    reasons=[reason],
                    provenance={"graph_hop": depth},
                )
            )
            if len(extra) >= max_extra_chunks:
                return extra
    return extra


def assemble_context(
    db: Session,
    snapshot_id: uuid.UUID,
    query: str,
    *,
    mode: str = "hybrid",
    top_k: int = 8,
    use_graph: bool = True,
    token_budget: int | None = None,
    language: str | None = None,
    provider: EmbeddingProvider | None = None,
) -> dict[str, Any]:
    """Assemble deduplicated, token-budgeted code evidence with explicit citations."""
    settings = get_settings()
    budget = token_budget or settings.rag_default_token_budget
    fetch_k = min(max(top_k * 2, 10), 40)

    if mode == "semantic":
        primary = semantic_search(db, snapshot_id, query, top_k=top_k, language=language, provider=provider)
    elif mode == "keyword":
        primary = keyword_search(db, snapshot_id, query, top_k=top_k, language=language)
    else:
        sem = semantic_search(db, snapshot_id, query, top_k=fetch_k, language=language, provider=provider)
        kw = keyword_search(db, snapshot_id, query, top_k=fetch_k, language=language)
        primary = reciprocal_rank_fusion(sem, kw, k=settings.rag_rrf_k, top_k=top_k)

    expanded = expand_with_graph(db, snapshot_id, primary) if use_graph else []
    combined = primary + expanded

    selected: list[RetrievedChunk] = []
    used_tokens = 0
    truncated = False
    for item in combined:
        if used_tokens + item.token_count > budget and selected:
            truncated = True
            continue
        selected.append(item)
        used_tokens += item.token_count

    return {
        "snapshot_id": str(snapshot_id),
        "query": query,
        "mode": mode,
        "graph_expanded": use_graph,
        "insufficient_context": len(selected) == 0,
        "token_budget": budget,
        "tokens_used": used_tokens,
        "truncated": truncated,
        "items": [
            {
                "chunk_id": i.chunk_id,
                "snapshot_id": i.snapshot_id,
                "relative_path": i.relative_path,
                "language": i.language,
                "symbol_id": i.symbol_id,
                "qualified_symbol_name": i.qualified_symbol_name,
                "chunk_type": i.chunk_type,
                "start_line": i.start_line,
                "end_line": i.end_line,
                "content": i.content,
                "token_count": i.token_count,
                "score": i.score,
                "retrieval_method": i.retrieval_method,
                "reasons": i.reasons,
                "provenance": i.provenance,
            }
            for i in selected
        ],
    }
