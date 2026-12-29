import math
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.retrieval.chunker import split_identifiers
from app.retrieval.embeddings import EmbeddingProvider, get_embedding_provider
from app.models.knowledge import ChunkEmbedding, CodeChunk


@dataclass
class RetrievedChunk:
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
    retrieval_method: str  # semantic | keyword | hybrid | graph_expanded
    reasons: list[str] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def semantic_search(
    db: Session,
    snapshot_id: uuid.UUID,
    query: str,
    *,
    top_k: int = 10,
    language: str | None = None,
    min_similarity: float = 0.08,
    provider: EmbeddingProvider | None = None,
) -> list[RetrievedChunk]:
    """Vector similarity search scoped to snapshot_id and compatible embedding model/dim."""
    prov = provider or get_embedding_provider()
    q_vec = prov.embed_query(query)
    is_pg = db.get_bind().dialect.name == "postgresql"

    if is_pg:
        if not all(math.isfinite(x) for x in q_vec):
            raise ValueError("Query embedding contains non-finite values.")
        vec_literal = "[" + ",".join(f"{x:.6f}" for x in q_vec) + "]"
        lang_clause = "AND c.language = :lang" if language else ""
        sql = text(
            f"""
            SELECT c.id, c.snapshot_id, c.relative_path, c.language, c.symbol_id,
                   c.qualified_symbol_name, c.chunk_type, c.start_line, c.end_line,
                   c.content, c.token_count,
                   (1.0 - (e.embedding <=> CAST(:qvec AS vector))) AS sim
            FROM chunk_embeddings e
            JOIN code_chunks c ON c.id = e.chunk_id
            WHERE e.snapshot_id = :snap_id
              AND e.embedding_model = :model
              AND e.embedding_model_version = :model_ver
              AND e.embedding_dimension = :dim
              AND (1.0 - (e.embedding <=> CAST(:qvec AS vector))) >= :min_sim
              {lang_clause}
            ORDER BY e.embedding <=> CAST(:qvec AS vector) ASC
            LIMIT :top_k
            """
        )
        params: dict[str, Any] = {
            "qvec": vec_literal,
            "snap_id": str(snapshot_id),
            "model": prov.model_name,
            "model_ver": prov.model_version,
            "dim": prov.dimension,
            "min_sim": min_similarity,
            "top_k": top_k,
        }
        if language:
            params["lang"] = language
        rows = db.execute(sql, params).fetchall()
        return [
            RetrievedChunk(
                chunk_id=str(r.id),
                snapshot_id=str(r.snapshot_id),
                relative_path=r.relative_path,
                language=r.language,
                symbol_id=str(r.symbol_id) if r.symbol_id else None,
                qualified_symbol_name=r.qualified_symbol_name,
                chunk_type=r.chunk_type,
                start_line=r.start_line,
                end_line=r.end_line,
                content=r.content,
                token_count=r.token_count,
                score=round(float(r.sim), 4),
                retrieval_method="semantic",
                reasons=[f"pgvector cosine similarity ({prov.model_name})"],
                provenance={"rank": i + 1, "metric": "cosine_similarity", "model": prov.model_name},
            )
            for i, r in enumerate(rows)
        ]

    # Exact in-Python fallback for SQLite unit tests
    stmt = (
        select(CodeChunk, ChunkEmbedding)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == CodeChunk.id)
        .where(
            ChunkEmbedding.snapshot_id == snapshot_id,
            ChunkEmbedding.embedding_model == prov.model_name,
            ChunkEmbedding.embedding_model_version == prov.model_version,
            ChunkEmbedding.embedding_dimension == prov.dimension,
        )
    )
    if language:
        stmt = stmt.where(CodeChunk.language == language)

    scored: list[tuple[float, CodeChunk]] = []
    for chunk, emb in db.execute(stmt).all():
        sim = _cosine_similarity(q_vec, emb.embedding)
        if sim >= min_similarity:
            scored.append((sim, chunk))
    scored.sort(key=lambda pair: -pair[0])

    return [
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
            score=round(sim, 4),
            retrieval_method="semantic",
            reasons=[f"cosine similarity ({prov.model_name})"],
            provenance={"rank": i + 1, "metric": "cosine_similarity", "model": prov.model_name},
        )
        for i, (sim, c) in enumerate(scored[:top_k])
    ]


def keyword_search(
    db: Session,
    snapshot_id: uuid.UUID,
    query: str,
    *,
    top_k: int = 10,
    language: str | None = None,
) -> list[RetrievedChunk]:
    """Identifier-aware keyword search using PostgreSQL FTS on Postgres and token scoring on SQLite."""
    cleaned = query.strip()
    if not cleaned:
        return []

    is_pg = db.get_bind().dialect.name == "postgresql"
    terms = [t for t in split_identifiers(cleaned).split() if len(t) >= 2]
    if not terms:
        return []

    if is_pg:
        ts_query = " | ".join(terms[:12])
        lang_clause = "AND language = :lang" if language else ""
        escaped_q = (
            cleaned.lower()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        sql = text(
            f"""
            SELECT id, snapshot_id, relative_path, language, symbol_id,
                   qualified_symbol_name, chunk_type, start_line, end_line,
                   content, token_count,
                   ts_rank_cd(to_tsvector('simple', search_text), to_tsquery('simple', :tsq)) AS kw_rank
            FROM code_chunks
            WHERE snapshot_id = :snap_id
              {lang_clause}
              AND (
                to_tsvector('simple', search_text) @@ to_tsquery('simple', :tsq)
                OR lower(COALESCE(qualified_symbol_name, '')) LIKE :like_q ESCAPE '\\'
                OR lower(relative_path) LIKE :like_q ESCAPE '\\'
              )
            ORDER BY kw_rank DESC
            LIMIT :top_k
            """
        )
        params: dict[str, Any] = {
            "tsq": ts_query,
            "like_q": f"%{escaped_q}%",
            "snap_id": str(snapshot_id),
            "top_k": top_k,
        }
        if language:
            params["lang"] = language
        rows = db.execute(sql, params).fetchall()
        return [
            RetrievedChunk(
                chunk_id=str(r.id),
                snapshot_id=str(r.snapshot_id),
                relative_path=r.relative_path,
                language=r.language,
                symbol_id=str(r.symbol_id) if r.symbol_id else None,
                qualified_symbol_name=r.qualified_symbol_name,
                chunk_type=r.chunk_type,
                start_line=r.start_line,
                end_line=r.end_line,
                content=r.content,
                token_count=r.token_count,
                score=round(float(r.kw_rank or 0.0), 4),
                retrieval_method="keyword",
                reasons=["PostgreSQL full-text / identifier match"],
                provenance={"rank": i + 1, "metric": "ts_rank_cd"},
            )
            for i, r in enumerate(rows)
        ]

    # SQLite fallback scoring
    stmt = select(CodeChunk).where(CodeChunk.snapshot_id == snapshot_id)
    if language:
        stmt = stmt.where(CodeChunk.language == language)
    chunks = list(db.execute(stmt).scalars().all())
    scored: list[tuple[float, CodeChunk]] = []
    q_low = cleaned.lower()
    for c in chunks:
        hay = c.search_text.lower()
        hits = sum(1 for t in terms if t in hay)
        if q_low in (c.qualified_symbol_name or "").lower():
            hits += 3
        if q_low in c.relative_path.lower():
            hits += 2
        if hits > 0:
            scored.append((hits / len(terms), c))
    scored.sort(key=lambda p: -p[0])

    return [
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
            score=round(sc, 4),
            retrieval_method="keyword",
            reasons=["keyword / identifier match"],
            provenance={"rank": i + 1, "metric": "term_overlap"},
        )
        for i, (sc, c) in enumerate(scored[:top_k])
    ]


def reciprocal_rank_fusion(
    semantic_results: list[RetrievedChunk],
    keyword_results: list[RetrievedChunk],
    *,
    k: int = 60,
    top_k: int = 10,
) -> list[RetrievedChunk]:
    """Combine independent semantic and keyword rankings via Reciprocal Rank Fusion."""
    fused: dict[str, RetrievedChunk] = {}
    scores: dict[str, float] = {}
    provenance: dict[str, dict[str, Any]] = {}

    for rank, item in enumerate(semantic_results, start=1):
        cid = item.chunk_id
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
        fused[cid] = item
        provenance.setdefault(cid, {})["semantic_rank"] = rank
        provenance[cid]["semantic_score"] = item.score

    for rank, item in enumerate(keyword_results, start=1):
        cid = item.chunk_id
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
        if cid not in fused:
            fused[cid] = item
        else:
            fused[cid].reasons = list(dict.fromkeys(fused[cid].reasons + item.reasons))
        provenance.setdefault(cid, {})["keyword_rank"] = rank
        provenance[cid]["keyword_score"] = item.score

    ordered = sorted(fused.values(), key=lambda c: -scores[c.chunk_id])[:top_k]
    for idx, item in enumerate(ordered, start=1):
        item.score = round(scores[item.chunk_id], 6)
        item.retrieval_method = "hybrid"
        item.provenance = {**provenance[item.chunk_id], "rrf_rank": idx, "rrf_k": k}
    return ordered
