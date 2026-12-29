"""Phase 7 tests: deterministic validator, hash/overlap/traversal/sensitive blocks, diff engine, git apply check, LangGraph workflow, versioning, critic rejection, and cross-user 403 isolation."""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.llm.base import LLMMessage, LLMProvider, LLMResponse, TokenUsage
from app.models.audit import Audit, Finding
from app.models.ingestion import RepositorySnapshot
from app.models.patch import Patch, PatchGenerationJob
from app.models.project import Project
from app.models.source_file import SourceFile
from app.models.user import User
from app.patches.diff_engine import check_patch_with_git_apply, generate_unified_diff
from app.patches.schemas import StructuredEdit
from app.patches.validator import norm_rel_path, validate_and_apply_edits
from app.workers.patch_tasks import execute_patch_job


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class MockPatchLLM(LLMProvider):
    provider_name = "mock"
    model_name = "mock-patch-v1"

    def __init__(self, *, file_hash: str, critic_decision: str = "accepted"):
        self.file_hash = file_hash
        self.critic_decision = critic_decision

    @property
    def is_cloud(self) -> bool:
        return False

    def generate(self, messages: list[LLMMessage], *, max_tokens: int = 1200, temperature: float = 0.0, json_mode: bool = False) -> LLMResponse:
        sys_text = messages[0].content.lower()
        if "planning agent" in sys_text:
            content = json.dumps(
                {
                    "root_cause": "withdraw() does not reject negative amounts.",
                    "repair_strategy": "Add guard throwing IllegalArgumentException when amount <= 0.",
                    "affected_files": ["src/BankAccount.java"],
                    "suggested_tests": ["withdraw(-5) throws IllegalArgumentException"],
                    "insufficient_context": False,
                }
            )
        elif "generation agent" in sys_text:
            content = json.dumps(
                {
                    "edits": [
                        {
                            "file_path": "src/BankAccount.java",
                            "expected_file_hash": self.file_hash,
                            "start_line": 3,
                            "end_line": 3,
                            "expected_original_text": "        balance -= amount;",
                            "replacement_text": '        if (amount <= 0) throw new IllegalArgumentException("Invalid amount");\n        balance -= amount;',
                            "change_reason": "Reject non-positive withdrawal amounts.",
                        }
                    ],
                    "suggested_tests": ["testWithdrawNegativeAmountThrows"],
                }
            )
        else:
            content = json.dumps(
                {
                    "decision": self.critic_decision,
                    "rationale": "Mock critic verdict.",
                    "observations": ["Checked guard condition."],
                }
            )
        return LLMResponse(
            content=content,
            model=self.model_name,
            provider=self.provider_name,
            usage=TokenUsage(prompt_tokens=30, completion_tokens=25, total_tokens=55, measurement="measured"),
            latency_ms=4.0,
        )

    def health_check(self) -> dict:
        return {"provider": self.provider_name, "configured": True, "reachable": True}


def test_validator_handles_exact_match_hash_overlap_traversal_sensitive_and_immutability(tmp_path: Path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    orig_text = "line1\nline2\nbalance -= amount;\nline4"  # No trailing newline!
    target = src_dir / "Bank.java"
    orig_bytes = orig_text.encode("utf-8")
    target.write_bytes(orig_bytes)
    h = _sha256_bytes(orig_bytes)

    env_file = tmp_path / ".env"
    env_file.write_text("SECRET=123456\n", encoding="utf-8")

    indexed = {
        "src/Bank.java": {"is_sensitive": False, "is_binary": False, "sha256_hash": h},
        ".env": {"is_sensitive": True, "is_binary": False, "sha256_hash": _sha256_bytes(env_file.read_bytes())},
    }

    assert norm_rel_path("./.env") == ".env"

    # Reject hash mismatch
    bad_hash = validate_and_apply_edits(
        edits=[StructuredEdit(file_path="src/Bank.java", expected_file_hash="0" * 64, start_line=3, end_line=3, expected_original_text="balance -= amount;", replacement_text="x;")],
        snapshot_root=tmp_path,
        indexed_files=indexed,
    )
    assert bad_hash.valid is False

    # Reject overlapping edits
    overlap = validate_and_apply_edits(
        edits=[
            StructuredEdit(file_path="src/Bank.java", expected_file_hash=h, start_line=2, end_line=3, expected_original_text="line2\nbalance -= amount;", replacement_text="a;"),
            StructuredEdit(file_path="src/Bank.java", expected_file_hash=h, start_line=3, end_line=4, expected_original_text="balance -= amount;\nline4", replacement_text="b;"),
        ],
        snapshot_root=tmp_path,
        indexed_files=indexed,
    )
    assert overlap.valid is False

    # Reject path traversal & sensitive file
    trav = validate_and_apply_edits(
        edits=[StructuredEdit(file_path="../escape.java", expected_file_hash=h, start_line=1, end_line=1, expected_original_text="x", replacement_text="y")],
        snapshot_root=tmp_path,
        indexed_files=indexed,
    )
    assert trav.valid is False

    sens = validate_and_apply_edits(
        edits=[StructuredEdit(file_path=".env", expected_file_hash=indexed[".env"]["sha256_hash"], start_line=1, end_line=1, expected_original_text="SECRET=123456", replacement_text="SECRET=")],
        snapshot_root=tmp_path,
        indexed_files=indexed,
    )
    assert sens.valid is False

    # Valid edit + diff + git apply --check + snapshot immutability check
    ok = validate_and_apply_edits(
        edits=[StructuredEdit(file_path="src/Bank.java", expected_file_hash=h, start_line=3, end_line=3, expected_original_text="balance -= amount;", replacement_text="if (amount > 0) balance -= amount;")],
        snapshot_root=tmp_path,
        indexed_files=indexed,
    )
    assert ok.valid is True
    assert target.read_bytes() == orig_bytes  # Original snapshot UNMODIFIED!

    diff_res = generate_unified_diff(ok.candidate_files)
    assert "+if (amount > 0) balance -= amount;" in diff_res.unified_diff
    assert diff_res.total_added == 1 and diff_res.total_removed == 1
    git_st, git_msg = check_patch_with_git_apply(ok.candidate_files, diff_res.unified_diff)
    assert git_st in {"passed", "skipped"}, git_msg


def test_full_patch_workflow_versioning_and_isolation(client: TestClient, db_session: Session, tmp_path: Path, monkeypatch):
    from app.core import config as cfg_mod

    snap_dir = tmp_path / "snapshots" / "p7s1"
    (snap_dir / "src").mkdir(parents=True)
    code = (
        "public class BankAccount {\n"
        "    private double balance = 100;\n"
        "        balance -= amount;\n"
        "}\n"
    )
    (snap_dir / "src" / "BankAccount.java").write_text(code, encoding="utf-8")
    fhash = _sha256_bytes((snap_dir / "src" / "BankAccount.java").read_bytes())

    monkeypatch.setattr(cfg_mod.get_settings(), "storage_root", str(tmp_path))

    u1 = User(email="p7a@example.com", username="p7a", password_hash="x", is_active=True)
    db_session.add(u1)
    db_session.flush()
    proj = Project(user_id=u1.id, name="P7Bank")
    db_session.add(proj)
    db_session.flush()
    snap = RepositorySnapshot(id=uuid.uuid4(), project_id=proj.id, source_type="zip", storage_ref="snapshots/p7s1", manifest_hash="0" * 64, status="completed")
    db_session.add(snap)
    db_session.flush()
    db_session.add(
        SourceFile(
            project_id=proj.id,
            snapshot_id=snap.id,
            relative_path="src/BankAccount.java",
            file_name="BankAccount.java",
            extension=".java",
            language="Java",
            size_bytes=len(code),
            sha256_hash=fhash,
            is_binary=False,
            is_excluded=False,
        )
    )
    audit = Audit(project_id=proj.id, user_id=u1.id, snapshot_id=snap.id, status="completed", stage="completed")
    db_session.add(audit)
    db_session.flush()
    finding = Finding(
        audit_id=audit.id,
        project_id=proj.id,
        snapshot_id=snap.id,
        fingerprint="fp_p7_1",
        category="business_logic",
        title="Negative withdrawal allowed",
        severity="high",
        evidence_status="evidence_supported",
        confidence="high",
        relative_path="src/BankAccount.java",
        start_line=3,
        end_line=3,
        original_excerpt="        balance -= amount;",
        agent_name="bug_detection",
    )
    db_session.add(finding)
    db_session.flush()

    job1 = PatchGenerationJob(project_id=proj.id, user_id=u1.id, audit_id=audit.id, finding_id=finding.id, snapshot_id=snap.id, status="queued")
    db_session.add(job1)
    db_session.commit()

    res1 = execute_patch_job(db_session, job1.id, provider_override=MockPatchLLM(file_hash=fhash, critic_decision="accepted"))
    assert res1 is not None and res1.status == "completed"
    p1 = db_session.query(Patch).filter(Patch.finding_id == finding.id, Patch.version_number == 1).one()
    assert p1.validation_status == "ready_for_review"
    assert p1.runtime_verification_status == "not_executed"
    assert p1.lines_added == 1 and p1.lines_removed == 0  # Pure 1-line guard insertion

    # Second run creates version 2 referencing parent version 1
    job2 = PatchGenerationJob(project_id=proj.id, user_id=u1.id, audit_id=audit.id, finding_id=finding.id, snapshot_id=snap.id, status="queued")
    db_session.add(job2)
    db_session.commit()
    execute_patch_job(db_session, job2.id, provider_override=MockPatchLLM(file_hash=fhash, critic_decision="rejected"))
    p2 = db_session.query(Patch).filter(Patch.finding_id == finding.id, Patch.version_number == 2).one()
    assert p2.parent_patch_id == p1.id
    assert p2.validation_status == "critic_rejected"

    # Cross-user 403 isolation
    client.post("/api/v1/auth/register", json={"email": "p7b@example.com", "username": "p7b", "password": "StrongPassword1!"})
    client.post("/api/v1/auth/login", json={"email": "p7b@example.com", "password": "StrongPassword1!"})
    for method, path, body in [
        ("POST", f"/api/v1/findings/{finding.id}/patches", None),
        ("GET", f"/api/v1/findings/{finding.id}/patches", None),
        ("GET", f"/api/v1/patches/{p1.id}", None),
        ("GET", f"/api/v1/patches/{p1.id}/diff", None),
        ("GET", f"/api/v1/patches/{p1.id}/download", None),
        ("POST", f"/api/v1/patches/{p1.id}/review", {"decision": "approved"}),
    ]:
        resp = client.request(method, path, json=body)
        assert resp.status_code == 403, f"Expected 403 for {method} {path}, got {resp.status_code}"
