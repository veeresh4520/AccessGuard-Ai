import io
import zipfile
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import ingestion as ingestion_api
from app.ingestion.storage import LocalSnapshotStorage
from app.services import ingestion_service as ingestion_service_mod
from app.workers.ingestion_tasks import execute_ingestion_job
from tests.conftest import register_and_login


def _make_sample_zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("demo-repo/package.json", '{"dependencies":{"express":"4.18.2"}}')
        zf.writestr("demo-repo/src/server.js", "console.log('hello');\n")
        zf.writestr("demo-repo/.env", "API_KEY=super-secret-value\n")
    return buf.getvalue()


def test_zip_ingestion_lifecycle_and_ownership_isolation(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch,
):
    store = LocalSnapshotStorage(root_dir=str(tmp_path / "storage"))
    monkeypatch.setattr(ingestion_service_mod, "LocalSnapshotStorage", lambda: store)
    monkeypatch.setattr(
        ingestion_service_mod.run_ingestion_job_task,
        "apply_async",
        lambda args: SimpleNamespace(id="mock-celery-id"),
    )
    monkeypatch.setattr(ingestion_api, "IngestionService", lambda db: ingestion_service_mod.IngestionService(db, storage=store))

    register_and_login(client, email="owner1@example.com", username="owner_one")
    proj = client.post("/api/v1/projects", json={"name": "Sample ZIP Repo"}).json()

    upload = client.post(
        f"/api/v1/projects/{proj['id']}/ingestions/zip",
        files={"file": ("demo-repo.zip", _make_sample_zip_bytes(), "application/zip")},
    )
    assert upload.status_code == 202, upload.text
    job_id = upload.json()["id"]

    # Execute worker synchronously against the real isolated test DB & LocalSnapshotStorage
    res = execute_ingestion_job(job_id, db=db_session, storage=store)
    assert res["status"] == "completed"
    snapshot_id = res["snapshot_id"]

    # Idempotency: duplicate execution skips cleanly
    dup = execute_ingestion_job(job_id, db=db_session, storage=store)
    assert dup["status"] == "completed"
    assert dup["snapshot_id"] == snapshot_id

    # Verify stats & framework detection
    stats = client.get(f"/api/v1/snapshots/{snapshot_id}/statistics")
    assert stats.status_code == 200
    assert stats.json()["total_files"] == 3
    fw_names = {f["name"] for f in stats.json()["framework_metadata"]}
    assert "Express.js" in fw_names

    # Verify file tree & content preview restrictions
    files = client.get(f"/api/v1/snapshots/{snapshot_id}/files").json()["items"]
    env_file = next(f for f in files if f["file_name"] == ".env")
    js_file = next(f for f in files if f["file_name"] == "server.js")

    env_preview = client.get(f"/api/v1/snapshots/{snapshot_id}/files/{env_file['id']}/content").json()
    assert env_preview["preview_status"] == "sensitive"
    assert env_preview["content"] is None
    assert "super-secret-value" not in str(env_preview)

    js_preview = client.get(f"/api/v1/snapshots/{snapshot_id}/files/{js_file['id']}/content").json()
    assert js_preview["preview_status"] == "ok"
    assert "console.log('hello')" in js_preview["content"]

    # Cross-user isolation: User B gets 403 on job, snapshot, tree, and file content
    client.cookies.clear()
    register_and_login(client, email="other2@example.com", username="other_two")
    assert client.get(f"/api/v1/ingestions/{job_id}").status_code == 403
    assert client.get(f"/api/v1/snapshots/{snapshot_id}").status_code == 403
    assert client.get(f"/api/v1/snapshots/{snapshot_id}/tree").status_code == 403
    assert client.get(f"/api/v1/snapshots/{snapshot_id}/files/{js_file['id']}/content").status_code == 403
