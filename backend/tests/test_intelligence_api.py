import io
import zipfile
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import ingestion as ingestion_api
from app.api.v1 import intelligence as intelligence_api
from app.ingestion.storage import LocalSnapshotStorage
from app.services import ingestion_service as ingestion_service_mod
from app.workers.ingestion_tasks import execute_ingestion_job
from app.workers.intelligence_tasks import execute_intelligence_job
from tests.conftest import register_and_login


def _make_java_and_ts_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "demo/src/StudentController.java",
            'package com.demo;\n@RestController\n@RequestMapping("/api/students")\n'
            'public class StudentController {\n  private final StudentService svc;\n'
            '  @GetMapping("/{id}")\n  public String getStudent(String id) { return svc.findStudent(id); }\n}\n',
        )
        zf.writestr(
            "demo/src/StudentService.java",
            "package com.demo;\npublic class StudentService {\n"
            "  public String findStudent(String id) { return id; }\n}\n",
        )
        zf.writestr("demo/src/index.ts", "export function greet() { return 'hi'; }\n")
    return buf.getvalue()


def test_full_intelligence_pipeline_api_and_isolation(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch,
):
    store = LocalSnapshotStorage(root_dir=str(tmp_path / "storage"))
    monkeypatch.setattr(ingestion_service_mod, "LocalSnapshotStorage", lambda: store)
    monkeypatch.setattr(ingestion_api, "IngestionService", lambda db: ingestion_service_mod.IngestionService(db, storage=store))
    monkeypatch.setattr(intelligence_api, "IngestionService", lambda db: ingestion_service_mod.IngestionService(db, storage=store))
    monkeypatch.setattr(
        ingestion_service_mod.run_ingestion_job_task,
        "apply_async",
        lambda args: SimpleNamespace(id="mock-ing"),
    )
    monkeypatch.setattr(
        intelligence_api.run_intelligence_job_task,
        "apply_async",
        lambda args: SimpleNamespace(id="mock-int"),
    )

    register_and_login(client, email="intel1@example.com", username="intel_one")
    proj = client.post("/api/v1/projects", json={"name": "Intel Repo"}).json()

    up = client.post(
        f"/api/v1/projects/{proj['id']}/ingestions/zip",
        files={"file": ("demo.zip", _make_java_and_ts_zip(), "application/zip")},
    )
    assert up.status_code == 202
    ing_res = execute_ingestion_job(up.json()["id"], db=db_session, storage=store)
    assert ing_res["status"] == "completed"
    snapshot_id = ing_res["snapshot_id"]

    start = client.post(f"/api/v1/snapshots/{snapshot_id}/intelligence")
    assert start.status_code == 202
    job_id = start.json()["id"]

    int_res = execute_intelligence_job(job_id, db=db_session, storage=store)
    assert int_res["status"] == "completed"
    assert int_res["symbols"] >= 4

    summary = client.get(f"/api/v1/snapshots/{snapshot_id}/intelligence").json()
    assert summary["parsed_files"] == 3
    assert summary["endpoints_count"] == 1

    symbols = client.get(f"/api/v1/snapshots/{snapshot_id}/symbols?search=findStudent").json()
    assert symbols["total"] == 1
    assert symbols["items"][0]["relative_path"] == "src/StudentService.java"

    endpoints = client.get(f"/api/v1/snapshots/{snapshot_id}/endpoints").json()
    assert endpoints[0]["route_pattern"] == "/api/students/{id}"
    assert endpoints[0]["http_method"] == "GET"

    graph = client.get(f"/api/v1/snapshots/{snapshot_id}/graph").json()
    assert graph["summary"]["node_count"] >= 2
    assert graph["summary"]["edge_count"] >= 1

    # Cross-user isolation
    client.cookies.clear()
    register_and_login(client, email="intel2@example.com", username="intel_two")
    assert client.get(f"/api/v1/snapshots/{snapshot_id}/intelligence").status_code == 403
    assert client.get(f"/api/v1/snapshots/{snapshot_id}/symbols").status_code == 403
    assert client.get(f"/api/v1/snapshots/{snapshot_id}/graph").status_code == 403
    assert client.get(f"/api/v1/intelligence/jobs/{job_id}").status_code == 403
