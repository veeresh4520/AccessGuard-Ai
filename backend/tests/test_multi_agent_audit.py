"""Unit & pipeline tests for Phase 5 scanners, evidence validator, LangGraph workflow, and isolation."""

from __future__ import annotations

import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.agents.evidence_validator import (
    compute_finding_fingerprint,
    deduplicate_findings,
    validate_candidate_against_snapshot,
)
from app.agents.schemas import CandidateFindingSchema
from app.llm.base import LLMMessage, LLMProvider, LLMResponse, TokenUsage
from app.models.audit import Audit, CandidateFinding, Finding, FindingReview
from app.models.ingestion import RepositorySnapshot
from app.models.project import Project
from app.models.source_file import SourceFile
from app.models.user import User
from app.scanners.builtin_scanner import run_builtin_scanner
from app.workers.audit_tasks import execute_audit_job


class MockAuditLLM(LLMProvider):
    provider_name = "mock"
    model_name = "mock-auditor-v1"

    @property
    def is_cloud(self) -> bool:
        return False

    def generate(self, messages: list[LLMMessage], *, max_tokens: int = 1200, temperature: float = 0.1, json_mode: bool = False) -> LLMResponse:
        sys_text = messages[0].content.lower()
        user_text = messages[1].content

        if "critic agent" in sys_text:
            # Reject findings titled "False positive style note", accept genuine negative withdrawal bug
            reviews = []
            for line in user_text.splitlines():
                if line.startswith("Fingerprint: "):
                    fp = line.split("Fingerprint: ", 1)[1].strip()
                    if "False positive" in user_text and fp in user_text:
                        pass
            # Parse blocks
            for block in user_text.split("---"):
                if "Fingerprint:" not in block:
                    continue
                fp = block.split("Fingerprint:", 1)[1].splitlines()[0].strip()
                decision = "reject" if "False positive style note" in block else "accept"
                reviews.append({"fingerprint": fp, "decision": decision, "rationale": "Mock critic decision."})
            import json

            content = json.dumps({"reviews": reviews})
        elif "bug detection agent" in sys_text:
            content = """{
              "findings": [
                {
                  "category": "business_logic",
                  "title": "Negative withdrawal amount accepted",
                  "severity": "high",
                  "confidence": "high",
                  "relative_path": "src/BankAccount.java",
                  "start_line": 2,
                  "end_line": 4,
                  "original_excerpt": "balance -= amount;",
                  "root_cause": "withdraw() does not reject negative amounts."
                },
                {
                  "category": "logical_error",
                  "title": "Hallucinated file finding",
                  "severity": "medium",
                  "confidence": "low",
                  "relative_path": "src/DoesNotExist.java",
                  "start_line": 1,
                  "end_line": 1,
                  "original_excerpt": "foo();"
                },
                {
                  "category": "logical_error",
                  "title": "False positive style note",
                  "severity": "low",
                  "confidence": "low",
                  "relative_path": "src/BankAccount.java",
                  "start_line": 1,
                  "end_line": 1,
                  "original_excerpt": "public class BankAccount {"
                }
              ]
            }"""
        else:
            content = '{"findings": []}'

        return LLMResponse(
            content=content,
            model=self.model_name,
            provider=self.provider_name,
            usage=TokenUsage(prompt_tokens=40, completion_tokens=20, total_tokens=60, measurement="measured"),
            latency_ms=5.0,
        )

    def health_check(self) -> dict:
        return {"provider": self.provider_name, "configured": True, "reachable": True}


def test_builtin_scanner_redacts_secrets_and_detects_patterns(tmp_path: Path):
    src = tmp_path / "app.ts"
    fake_pw = "MySuperSecretPassword99!"
    src.write_text(
        f'const api_key = "{fake_pw}";\n'
        'const q = "SELECT * FROM users WHERE id = " + userId;\n'
        "try { doWork(); } catch (e) {}\n",
        encoding="utf-8",
    )
    res = run_builtin_scanner(tmp_path, ["app.ts"])
    assert res.status == "completed"
    rules = {f.rule_id for f in res.findings}
    assert "secret_hardcoded_credential" in rules
    assert "sql_string_concat" in rules
    assert "empty_catch_block" in rules
    # CRITICAL: Raw secret must NEVER appear in any finding excerpt or message
    for f in res.findings:
        assert fake_pw not in f.excerpt
        assert fake_pw not in f.message


def test_evidence_validator_rejects_fabricated_paths_and_out_of_range_lines(tmp_path: Path):
    (tmp_path / "ok.java").write_text("line1\nline2\nbalance -= amount;\n", encoding="utf-8")
    known = {"ok.java"}

    bad_file = CandidateFindingSchema(
        agent_name="bug_detection",
        category="logical_error",
        title="Fake",
        relative_path="ghost.java",
        start_line=1,
        end_line=1,
    )
    ok, reason, _ = validate_candidate_against_snapshot(bad_file, tmp_path, known)
    assert ok is False
    assert "does not exist" in reason

    bad_line = CandidateFindingSchema(
        agent_name="bug_detection",
        category="logical_error",
        title="OOB",
        relative_path="ok.java",
        start_line=99,
        end_line=100,
    )
    ok2, _, _ = validate_candidate_against_snapshot(bad_line, tmp_path, known)
    assert ok2 is False

    good = CandidateFindingSchema(
        agent_name="bug_detection",
        category="business_logic",
        title="Missing overdraft guard",
        relative_path="ok.java",
        start_line=3,
        end_line=3,
        original_excerpt="balance -= amount;",
    )
    ok3, _, excerpt = validate_candidate_against_snapshot(good, tmp_path, known)
    assert ok3 is True
    assert "balance -= amount" in excerpt


def test_deduplication_preserves_distinct_categories_on_same_line():
    a = CandidateFindingSchema(
        agent_name="security",
        category="injection",
        title="SQLi",
        relative_path="a.ts",
        start_line=10,
        end_line=10,
    )
    b = CandidateFindingSchema(
        agent_name="performance",
        category="n_plus_one",
        title="Query inside loop",
        relative_path="a.ts",
        start_line=10,
        end_line=10,
    )
    a_dup = a.model_copy(deep=True)
    kept, dupes = deduplicate_findings([a, b, a_dup])
    assert len(kept) == 2
    assert len(dupes) == 1
    assert compute_finding_fingerprint(a) != compute_finding_fingerprint(b)


def test_full_langgraph_audit_validates_rejects_and_isolates(db_session: Session, tmp_path: Path, monkeypatch):
    from app.core import config as cfg_mod

    snap_dir = tmp_path / "snapshots" / "s1"
    (snap_dir / "src").mkdir(parents=True)
    java_code = (
        "public class BankAccount {\n"
        "  public void withdraw(double amount) {\n"
        "    balance -= amount;\n"
        "  }\n"
        "}\n"
    )
    (snap_dir / "src" / "BankAccount.java").write_text(java_code, encoding="utf-8")

    monkeypatch.setattr(cfg_mod.get_settings(), "storage_root", str(tmp_path))
    monkeypatch.setattr(cfg_mod.get_settings(), "llm_tpm_limit", 50000)
    monkeypatch.setattr("app.workers.audit_tasks.Redis.from_url", lambda *args, **kwargs: None)

    u1 = User(email="p5a@example.com", username="p5a", password_hash="x", is_active=True)
    db_session.add(u1)
    db_session.flush()
    proj = Project(user_id=u1.id, name="Bank")
    db_session.add(proj)
    db_session.flush()
    snap = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj.id,
        source_type="zip",
        storage_ref="snapshots/s1",
        manifest_hash="0" * 64,
        status="completed",
    )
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
            size_bytes=len(java_code),
            sha256_hash="a" * 64,
            is_binary=False,
            is_excluded=False,
        )
    )
    audit = Audit(
        project_id=proj.id,
        user_id=u1.id,
        snapshot_id=snap.id,
        status="queued",
        stage="initializing",
        config_json={"use_llm": True, "run_scanners": True, "max_tasks": 4},
    )
    db_session.add(audit)
    db_session.commit()

    finished = execute_audit_job(db_session, audit.id, provider_override=MockAuditLLM())
    assert finished is not None
    assert finished.status == "completed"
    assert finished.total_requests > 0
    assert finished.rejected_findings == 1  # Critic rejected "False positive style note"

    findings = list(db_session.query(Finding).filter(Finding.audit_id == audit.id).all())
    assert len(findings) == 1
    assert findings[0].category == "business_logic"
    assert findings[0].evidence_status == "evidence_supported"  # Scanner + agent merged cleanly
    assert findings[0].relative_path == "src/BankAccount.java"

    invalid_rows = list(
        db_session.query(CandidateFinding)
        .filter(CandidateFinding.audit_id == audit.id, CandidateFinding.validation_status == "invalid")
        .all()
    )
    assert any(r.title == "Hallucinated file finding" for r in invalid_rows)

    rejected_reviews = list(
        db_session.query(FindingReview)
        .filter(FindingReview.audit_id == audit.id, FindingReview.decision == "reject")
        .all()
    )
    assert len(rejected_reviews) == 1


def test_critic_failure_marks_audit_partial(db_session: Session, tmp_path: Path, monkeypatch):
    from app.core import config as cfg_mod
    from app.llm.exceptions import LLMRateLimitError
    from app.models.audit import AgentRun

    class FailingCriticLLM(MockAuditLLM):
        def generate(self, messages: list[LLMMessage], *, max_tokens: int = 1200, temperature: float = 0.1, json_mode: bool = False) -> LLMResponse:
            if "critic agent" in messages[0].content.lower():
                raise LLMRateLimitError("Simulated critic rate limit", retry_after=0.0)
            return super().generate(messages, max_tokens=max_tokens, temperature=temperature, json_mode=json_mode)

    snap_dir = tmp_path / "snapshots" / "s2"
    (snap_dir / "src").mkdir(parents=True)
    java_code = (
        "public class BankAccount {\n"
        "  public void withdraw(double amount) {\n"
        "    balance -= amount;\n"
        "  }\n"
        "}\n"
    )
    (snap_dir / "src" / "BankAccount.java").write_text(java_code, encoding="utf-8")

    monkeypatch.setattr(cfg_mod.get_settings(), "storage_root", str(tmp_path))
    monkeypatch.setattr(cfg_mod.get_settings(), "llm_tpm_limit", 50000)
    monkeypatch.setattr(cfg_mod.get_settings(), "llm_max_retries", 0)
    monkeypatch.setattr("app.workers.audit_tasks.Redis.from_url", lambda *args, **kwargs: None)

    u1 = User(email="p5partial@example.com", username="p5partial", password_hash="x", is_active=True)
    db_session.add(u1)
    db_session.flush()
    proj = Project(user_id=u1.id, name="BankPartial")
    db_session.add(proj)
    db_session.flush()
    snap = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj.id,
        source_type="zip",
        storage_ref="snapshots/s2",
        manifest_hash="0" * 64,
        status="completed",
    )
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
            size_bytes=len(java_code),
            sha256_hash="b" * 64,
            is_binary=False,
            is_excluded=False,
        )
    )
    audit = Audit(
        project_id=proj.id,
        user_id=u1.id,
        snapshot_id=snap.id,
        status="queued",
        stage="initializing",
        config_json={"use_llm": True, "run_scanners": True, "max_tasks": 4},
    )
    db_session.add(audit)
    db_session.commit()

    finished = execute_audit_job(db_session, audit.id, provider_override=FailingCriticLLM())
    assert finished is not None
    assert finished.status == "partial"
    assert finished.error_code == "partial_agent_failure"
    assert "critic:" in (finished.error_message or "")
    critic_run = (
        db_session.query(AgentRun)
        .filter(AgentRun.audit_id == audit.id, AgentRun.agent_name == "critic")
        .one()
    )
    assert critic_run.status == "failed"
