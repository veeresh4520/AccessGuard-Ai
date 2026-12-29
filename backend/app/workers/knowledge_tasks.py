import logging
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.ingestion.storage import LocalSnapshotStorage, SnapshotStorage
from app.models.ingestion import RepositorySnapshot
from app.models.intelligence import CodeSymbol
from app.models.knowledge import (
    ChunkEmbedding,
    CodeChunk,
    KnowledgeIndexingJob,
    KnowledgeIndexVersion,
)
from app.models.source_file import SourceFile
from app.retrieval.chunker import ChunkDraft, chunk_source_file
from app.retrieval.embeddings import EmbeddingProvider, get_embedding_provider
from app.workers.celery_app import celery_app

logger = logging.getLogger("accessguard.knowledge.worker")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_cancelled(db: Session, job_id: uuid.UUID) -> bool:
    db.expire_all()
    job = db.get(KnowledgeIndexingJob, job_id)
    return job is None or job.status in {"cancellation_requested", "cancelled"}


def execute_knowledge_indexing_job(
    job_id_str: str,
    *,
    db: Session | None = None,
    storage: SnapshotStorage | None = None,
    provider: EmbeddingProvider | None = None,
) -> dict:
    """Chunk snapshot files using Phase 3 symbols, reuse compatible embeddings, persist to pgvector."""
    t0 = time.perf_counter()
    settings = get_settings()
    store = storage or LocalSnapshotStorage()
    own_session = db is None
    session = db or get_session_factory()()
    job_id = uuid.UUID(job_id_str)

    try:
        claim = session.execute(
            update(KnowledgeIndexingJob)
            .where(KnowledgeIndexingJob.id == job_id, KnowledgeIndexingJob.status == "queued")
            .values(status="running", started_at=_utc_now(), stage="loading_snapshot", error_code=None, error_message=None)
        )
        session.commit()
        if claim.rowcount != 1:
            curr = session.get(KnowledgeIndexingJob, job_id)
            return {"status": curr.status if curr else "missing"}

        job = session.get(KnowledgeIndexingJob, job_id)
        if job is None:
            return {"status": "missing"}

        prov = provider or get_embedding_provider()
        snapshot = session.get(RepositorySnapshot, job.snapshot_id)
        if snapshot is None:
            job.status = "failed"
            job.error_code = "snapshot_missing"
            job.error_message = "Repository snapshot no longer exists."
            job.completed_at = _utc_now()
            session.commit()
            return {"status": "failed"}

        # Preload existing compatible embeddings strictly within the SAME PROJECT (never cross-user!)
        reusable_vectors: dict[str, list[float]] = {}
        existing_rows = session.execute(
            select(ChunkEmbedding.embedding_input_hash, ChunkEmbedding.embedding).where(
                ChunkEmbedding.project_id == snapshot.project_id,
                ChunkEmbedding.embedding_model == prov.model_name,
                ChunkEmbedding.embedding_model_version == prov.model_version,
                ChunkEmbedding.embedding_dimension == prov.dimension,
            )
        ).all()
        for inp_hash, vec in existing_rows:
            reusable_vectors[inp_hash] = vec

        files = list(
            session.execute(
                select(SourceFile)
                .where(
                    SourceFile.snapshot_id == snapshot.id,
                    SourceFile.is_excluded.is_(False),
                    SourceFile.is_binary.is_(False),
                    SourceFile.is_sensitive.is_(False),
                )
                .order_by(SourceFile.relative_path.asc())
            )
            .scalars()
            .all()
        )
        job.eligible_files = len(files)
        job.stage = "chunking_source_files"
        session.commit()

        symbols_by_file: dict[uuid.UUID, list[CodeSymbol]] = {}
        for sym in session.execute(select(CodeSymbol).where(CodeSymbol.snapshot_id == snapshot.id)).scalars().all():
            symbols_by_file.setdefault(sym.source_file_id, []).append(sym)

        all_drafts: list[ChunkDraft] = []
        for idx, sf in enumerate(files, start=1):
            if idx % 10 == 0 and _is_cancelled(session, job_id):
                jc = session.get(KnowledgeIndexingJob, job_id)
                if jc:
                    jc.status = "cancelled"
                    jc.completed_at = _utc_now()
                    session.commit()
                return {"status": "cancelled"}

            if sf.size_bytes > settings.max_parsed_file_bytes:
                continue
            try:
                path = store.resolve_snapshot_file(snapshot.storage_ref, sf.relative_path)
                if not path.is_file():
                    continue
                text_content = path.read_text(encoding=sf.encoding or "utf-8", errors="replace")
            except Exception:
                continue

            drafts = chunk_source_file(
                source_file_id=sf.id,
                relative_path=sf.relative_path,
                language=sf.language,
                text=text_content,
                symbols=symbols_by_file.get(sf.id, []),
                max_tokens=settings.chunk_max_tokens,
                overlap_lines=settings.chunk_overlap_lines,
                chunking_config_version=settings.chunking_config_version,
                embedding_model=prov.model_name,
                embedding_model_version=prov.model_version,
                embedding_dimension=prov.dimension,
            )
            all_drafts.extend(drafts)
            if idx % 20 == 0 or idx == len(files):
                job.processed_files = idx
                session.commit()

        # Generate/reuse embeddings BEFORE replacing existing index rows (atomic swap safety)
        job.stage = "generating_embeddings"
        job.total_chunks = len(all_drafts)
        session.commit()

        reused_count = 0
        generated_count = 0
        failed_count = 0
        vectors_by_hash: dict[str, list[float]] = {}
        missing_drafts: list[ChunkDraft] = []
        seen_missing: set[str] = set()

        for d in all_drafts:
            cached = reusable_vectors.get(d.embedding_input_hash)
            if cached is not None and len(cached) == prov.dimension:
                vectors_by_hash[d.embedding_input_hash] = cached
                reused_count += 1
            elif d.embedding_input_hash not in seen_missing:
                seen_missing.add(d.embedding_input_hash)
                missing_drafts.append(d)

        batch_size = settings.embedding_batch_size
        for i in range(0, len(missing_drafts), batch_size):
            if _is_cancelled(session, job_id):
                jc = session.get(KnowledgeIndexingJob, job_id)
                if jc:
                    jc.status = "cancelled"
                    jc.completed_at = _utc_now()
                    session.commit()
                return {"status": "cancelled"}

            batch = missing_drafts[i:i + batch_size]
            try:
                vectors = prov.embed_documents([d.embedding_text for d in batch])
                for d, vec in zip(batch, vectors):
                    vectors_by_hash[d.embedding_input_hash] = vec
                    generated_count += 1
            except Exception:
                logger.exception("Embedding batch failed for job %s", job_id)
                failed_count += len(batch)

        if _is_cancelled(session, job_id):
            jc = session.get(KnowledgeIndexingJob, job_id)
            if jc:
                jc.status = "cancelled"
                jc.completed_at = _utc_now()
                session.commit()
            return {"status": "cancelled"}

        # Atomic swap: replace previous rows only AFTER new chunks & embeddings are ready
        session.execute(delete(ChunkEmbedding).where(ChunkEmbedding.snapshot_id == snapshot.id))
        session.execute(delete(CodeChunk).where(CodeChunk.snapshot_id == snapshot.id))
        session.execute(
            delete(KnowledgeIndexVersion).where(
                KnowledgeIndexVersion.snapshot_id == snapshot.id,
                KnowledgeIndexVersion.embedding_model == prov.model_name,
                KnowledgeIndexVersion.chunking_config_version == settings.chunking_config_version,
            )
        )

        chunk_records: list[tuple[CodeChunk, ChunkDraft]] = []
        for d in all_drafts:
            rec = CodeChunk(
                id=uuid.uuid4(),
                project_id=snapshot.project_id,
                snapshot_id=snapshot.id,
                source_file_id=d.source_file_id,
                symbol_id=d.symbol_id,
                relative_path=d.relative_path,
                language=d.language,
                qualified_symbol_name=d.qualified_symbol_name,
                chunk_type=d.chunk_type,
                start_line=d.start_line,
                end_line=d.end_line,
                content=d.content,
                content_hash=d.content_hash,
                embedding_input_hash=d.embedding_input_hash,
                token_count=d.token_count,
                chunking_config_version=d.chunking_config_version,
                search_text=d.search_text,
            )
            session.add(rec)
            chunk_records.append((rec, d))
        session.flush()

        for rec, d in chunk_records:
            vec = vectors_by_hash.get(d.embedding_input_hash)
            if vec is not None and len(vec) == prov.dimension:
                session.add(
                    ChunkEmbedding(
                        project_id=snapshot.project_id,
                        snapshot_id=snapshot.id,
                        chunk_id=rec.id,
                        embedding_provider=prov.provider_name,
                        embedding_model=prov.model_name,
                        embedding_model_version=prov.model_version,
                        embedding_dimension=prov.dimension,
                        embedding_input_hash=d.embedding_input_hash,
                        embedding=vec,
                    )
                )

        index_ver = KnowledgeIndexVersion(
            project_id=snapshot.project_id,
            snapshot_id=snapshot.id,
            embedding_provider=prov.provider_name,
            embedding_model=prov.model_name,
            embedding_model_version=prov.model_version,
            embedding_dimension=prov.dimension,
            chunking_config_version=settings.chunking_config_version,
            status="partial" if failed_count > 0 else "ready",
            total_chunks=len(chunk_records),
            embeddings_generated=generated_count,
            embeddings_reused=reused_count,
            failed_chunks=failed_count,
        )
        session.add(index_ver)
        session.flush()

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        job = session.get(KnowledgeIndexingJob, job_id)
        if job is None:
            session.rollback()
            return {"status": "missing"}
        if job.status in {"cancellation_requested", "cancelled"}:
            session.rollback()
            jc = session.get(KnowledgeIndexingJob, job_id)
            if jc:
                jc.status = "cancelled"
                jc.completed_at = _utc_now()
                session.commit()
            return {"status": "cancelled"}

        job.index_version_id = index_ver.id
        job.status = "partial" if failed_count > 0 else "completed"
        job.stage = "completed"
        job.processed_files = len(files)
        job.total_chunks = len(chunk_records)
        job.embeddings_generated = generated_count
        job.embeddings_reused = reused_count
        job.failed_chunks = failed_count
        if failed_count > 0:
            job.error_code = "embedding_batch_failed"
            job.error_message = f"{failed_count} chunk embedding(s) failed during indexing."
        job.duration_ms = elapsed_ms
        job.completed_at = _utc_now()
        session.commit()

        logger.info(
            "Knowledge job %s finished (%s): chunks=%d generated=%d reused=%d failed=%d",
            job_id,
            job.status,
            len(chunk_records),
            generated_count,
            reused_count,
            failed_count,
        )
        return {
            "status": job.status,
            "total_chunks": len(chunk_records),
            "embeddings_generated": generated_count,
            "embeddings_reused": reused_count,
            "failed_chunks": failed_count,
        }

    except Exception:
        session.rollback()
        job = session.get(KnowledgeIndexingJob, job_id)
        if job:
            job.status = "failed"
            job.error_code = "indexing_failed"
            job.error_message = "Knowledge indexing failed unexpectedly."
            job.completed_at = _utc_now()
            session.commit()
        logger.exception("Knowledge indexing job %s failed", job_id)
        return {"status": "failed"}

    finally:
        if own_session:
            session.close()


@celery_app.task(
    bind=True,
    name="accessguard.run_knowledge_indexing_job",
    soft_time_limit=180,
    time_limit=210,
)
def run_knowledge_indexing_job_task(self, job_id_str: str) -> dict:
    return execute_knowledge_indexing_job(job_id_str)
