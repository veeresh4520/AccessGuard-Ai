import io
import uuid
import zipfile
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import ingestion as ingestion_api
from app.api.v1 import intelligence as intelligence_api
from app.api.v1 import knowledge as knowledge_api
from app.ingestion.storage import LocalSnapshotStorage
from app.retrieval.chunker import chunk_source_file, estimate_tokens, split_identifiers
from app.retrieval.embeddings import LocalHashEmbeddingProvider
from app.retrieval.search import reciprocal_rank_fusion, RetrievedChunk
from app.services import ingestion_service as ingestion_service_mod
from app.workers.ingestion_tasks import execute_ingestion_job
from app.workers.intelligence_tasks import execute_intelligence_job
from app.workers.knowledge_tasks import execute_knowledge_indexing_job
from tests.conftest import register_and_login


def test_chunker_identifiers_and_rrf():
    assert "find" in split_identifiers("findStudentById")
    assert "student" in split_identifiers("findStudentById")
    assert estimate_tokens("abcd" * 10) == 10

    drafts = chunk_source_file(
        source_file_id=uuid.uuid4(),
        relative_path="src/large.ts",
        language="TypeScript",
        text="\n".join(f"export const line{i} = {i};" for i in range(120)),
        symbols=[],
        max_tokens=100,
        overlap_lines=2,
    )
    assert len(drafts) >= 2
    assert drafts[0].start_line == 1

    # Provider determinism & L2 normalization
    prov = LocalHashEmbeddingProvider(dimension=64)
    v1 = prov.embed_query("findStudentById authentication")
    v2 = prov.embed_query("findStudentById authentication")
    assert v1 == v2 and len(v1) == 64

    a = RetrievedChunk("c1", "s1", "a.ts", "TypeScript", None, "foo", "function", 1, 5, "x", 5, 0.9, "semantic")
    b = RetrievedChunk("c2", "s1", "b.ts", "TypeScript", None, "bar", "function", 1, 5, "y", 5, 0.7, "keyword")
    fused = reciprocal_rank_fusion([a], [b, a], k=60, top_k=2)
    assert fused[0].chunk_id == "c1"  # present in both lists -> higher RRF score!


def _make_eval_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "eval/src/StudentController.java",
            'package com.demo;\n@RestController\npublic class StudentController {\n'
            '  private final StudentService studentService;\n'
            '  public String getStudent(String id) { return studentService.findStudent(id); }\n}\n',
        )
        zf.writestr(
            "eval/src/StudentService.java",
            "package com.demo;\npublic class StudentService {\n"
            "  public String findStudent(String id) { return fetchFromDatabase(id); }\n}\n",
        )
        zf.writestr(
            "eval/src/AuthMiddleware.ts",
            "export function verifyJwtToken(token: string) { return token.length > 10; }\n",
        )
    return buf.getvalue()


def test_knowledge_pipeline_reuse_search_and_isolation(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch,
):
    store = LocalSnapshotStorage(root_dir=str(tmp_path / "storage"))
    prov = LocalHashEmbeddingProvider(dimension=64)
    monkeypatch.setattr(ingestion_service_mod, "LocalSnapshotStorage", lambda: store)
    monkeypatch.setattr(ingestion_api, "IngestionService", lambda db: ingestion_service_mod.IngestionService(db, storage=store))
    monkeypatch.setattr(intelligence_api, "IngestionService", lambda db: ingestion_service_mod.IngestionService(db, storage=store))
    monkeypatch.setattr(knowledge_api, "IngestionService", lambda db: ingestion_service_mod.IngestionService(db, storage=store))
    monkeypatch.setattr(ingestion_service_mod.run_ingestion_job_task, "apply_async", lambda args: SimpleNamespace(id="i1"))
    monkeypatch.setattr(intelligence_api.run_intelligence_job_task, "apply_async", lambda args: SimpleNamespace(id="i2"))
    monkeypatch.setattr(knowledge_api.run_knowledge_indexing_job_task, "apply_async", lambda args: SimpleNamespace(id="i3"))
    monkeypatch.setattr(knowledge_api, "assemble_context", lambda *a, **kw: __import__("app.retrieval.context_assembler", fromlist=["assemble_context"]).assemble_context(*a, provider=prov, **kw))

    register_and_login(client, email="rag1@example.com", username="rag_one")
    proj = client.post("/api/v1/projects", json={"name": "RAG Repo"}).json()
    up = client.post(
        f"/api/v1/projects/{proj['id']}/ingestions/zip",
        files={"file": ("eval.zip", _make_eval_zip(), "application/zip")},
    )
    snap_id = execute_ingestion_job(up.json()["id"], db=db_session, storage=store)["snapshot_id"]
    int_job = client.post(f"/api/v1/snapshots/{snap_id}/intelligence").json()["id"]
    execute_intelligence_job(int_job, db=db_session, storage=store)

    # First knowledge indexing -> all embeddings generated
    kb1 = client.post(f"/api/v1/snapshots/{snap_id}/knowledge/index").json()["id"]
    r1 = execute_knowledge_indexing_job(kb1, db=db_session, storage=store, provider=prov)
    assert r1["status"] == "completed"
    assert r1["total_chunks"] >= 3
    assert r1["embeddings_generated"] == r1["total_chunks"]
    assert r1["embeddings_reused"] == 0

    # Re-index same project/snapshot -> embeddings REUSED from cache!
    kb2 = client.post(f"/api/v1/snapshots/{snap_id}/knowledge/index").json()["id"]
    r2 = execute_knowledge_indexing_job(kb2, db=db_session, storage=store, provider=prov)
    assert r2["status"] == "completed"
    assert r2["embeddings_reused"] == r2["total_chunks"]
    assert r2["embeddings_generated"] == 0

    # Hybrid search finds verifyJwtToken
    search = client.post(
        f"/api/v1/snapshots/{snap_id}/knowledge/search",
        json={"query": "verifyJwtToken jwt", "mode": "hybrid", "top_k": 3, "use_graph": True},
    )
    assert search.status_code == 200
    body = search.json()
    assert not body["insufficient_context"]
    assert any("AuthMiddleware.ts" in item["relative_path"] for item in body["items"])

    # Insufficient context check when keyword query matches nothing
    empty = client.post(
        f"/api/v1/snapshots/{snap_id}/knowledge/search",
        json={"query": "nonexistent_xyzzy_qwert_999", "mode": "keyword", "top_k": 3, "use_graph": False},
    ).json()
    assert empty["insufficient_context"] is True

    # Cross-user isolation
    client.cookies.clear()
    register_and_login(client, email="rag2@example.com", username="rag_two")
    assert client.get(f"/api/v1/snapshots/{snap_id}/knowledge/status").status_code == 403
    assert client.post(f"/api/v1/snapshots/{snap_id}/knowledge/search", json={"query": "jwt"}).status_code == 403
    assert client.get(f"/api/v1/knowledge/jobs/{kb1}").status_code == 403
