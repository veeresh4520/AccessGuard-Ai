"""Comprehensive Phase 12 unit, security, citation, memory, and API ownership tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.ingestion import RepositorySnapshot
from app.models.intelligence import ApiEndpoint, CodeSymbol
from app.models.repository_chat import ChatMessage
from app.models.source_file import SourceFile
from app.repository_chat.citations.validator import validate_citations
from app.repository_chat.memory.context_builder import build_bounded_history
from app.repository_chat.routing.classifier import classify_query, rewrite_followup_query
from app.repository_chat.schemas.chat import ChatCitationSchema
from app.repository_chat.tools.registry import ChatToolkit
from tests.conftest import register_and_login


def test_message_history_returns_latest_messages_in_chronological_order(client: TestClient, db_session: Session):
    register_and_login(client, email="recent@example.com", username="recent_user")
    project_id = uuid.UUID(client.post("/api/v1/projects", json={"name": "Recent"}).json()["id"])
    snapshot = RepositorySnapshot(project_id=project_id, source_type="zip", storage_ref="snapshots/recent", manifest_hash="f" * 64, status="completed")
    db_session.add(snapshot)
    db_session.commit()
    conversation_id = client.post(f"/api/v1/projects/{project_id}/conversations", json={"snapshot_id": str(snapshot.id), "title": "Recent"}).json()["id"]
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    db_session.add_all([ChatMessage(conversation_id=uuid.UUID(conversation_id), snapshot_id=snapshot.id, role="user", content=f"message {i}", created_at=start + timedelta(seconds=i)) for i in range(60)])
    db_session.commit()
    response = client.get(f"/api/v1/conversations/{conversation_id}/messages")
    assert response.status_code == 200
    assert [m["content"] for m in response.json()["messages"]] == [f"message {i}" for i in range(10, 60)]


def test_query_classifier_routing_and_followup_rewriting():
    assert classify_query("What breaks if I modify OrderService?").route == "impact_traversal"
    assert classify_query("Show circular dependencies in the architecture").route == "architecture_service"
    assert classify_query("Explain the latest verification result").route == "verification_lookup"
    assert classify_query("Are there WCAG accessibility issues?").route == "frontend_audit_lookup"
    assert classify_query("Explain the security vulnerability").route == "findings_and_rag"
    assert classify_query("Where is createOrder defined?").route == "symbol_search"

    rewritten = rewrite_followup_query(
        "What happens if I modify its method?",
        [{"role": "assistant", "content": "OrderService handles checkout orchestration."}],
    )
    assert "OrderService" in rewritten


def test_bounded_history_respects_token_budget():
    msgs = [{"role": "user", "content": "a" * 400} for _ in range(10)]
    selected, used = build_bounded_history(msgs, max_messages=8, token_budget=250)
    assert len(selected) <= 3
    assert used <= 300


def test_tool_registry_blocks_non_allowlisted_tools_and_validates_citations(client: TestClient, db_session: Session):
    register_and_login(client, email="chatsec@example.com", username="chatsec_user", password="StrongPass123")
    proj_id = uuid.UUID(client.post("/api/v1/projects", json={"name": "ChatSec"}).json()["id"])
    snap = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj_id,
        source_type="zip",
        storage_ref="snapshots/c1",
        manifest_hash="a" * 64,
        status="completed",
    )
    db_session.add(snap)
    db_session.flush()
    db_session.add(
        SourceFile(
            project_id=proj_id,
            snapshot_id=snap.id,
            relative_path="src/OrderService.java",
            file_name="OrderService.java",
            extension=".java",
            language="Java",
            size_bytes=120,
            sha256_hash="b" * 64,
            is_binary=False,
            is_excluded=False,
        )
    )
    db_session.commit()

    toolkit = ChatToolkit(db_session, proj_id, snap.id, uuid.uuid4())
    blocked = toolkit.execute_tool("run_shell_command", {"cmd": "rm -rf /"})
    assert "error" in blocked
    assert toolkit.traces[-1].status == "blocked"

    cites = [
        ChatCitationSchema(citation_id="c1", snapshot_id=str(snap.id), relative_path="src/OrderService.java"),
        ChatCitationSchema(citation_id="c2", snapshot_id=str(snap.id), relative_path="src/FakeGhost.java"),
        ChatCitationSchema(citation_id="c3", snapshot_id=str(uuid.uuid4()), relative_path="src/OrderService.java"),
    ]
    checked = validate_citations(db_session, snap.id, cites)
    assert len(checked) == 2  # Cross-snapshot citation rejected completely
    assert checked[0].validated is True
    assert checked[1].validated is False


def test_chat_api_persistence_idempotency_snapshot_switch_and_isolation(client: TestClient, db_session: Session):
    register_and_login(client, email="chat1@example.com", username="chat1_user", password="StrongPass123")
    proj_id = uuid.UUID(client.post("/api/v1/projects", json={"name": "ChatProj"}).json()["id"])

    snap1 = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj_id,
        source_type="zip",
        storage_ref="snapshots/cs1",
        manifest_hash="c" * 64,
        status="completed",
    )
    snap2 = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj_id,
        source_type="zip",
        storage_ref="snapshots/cs2",
        manifest_hash="d" * 64,
        status="completed",
    )
    db_session.add_all([snap1, snap2])
    db_session.flush()
    sf = SourceFile(
        project_id=proj_id,
        snapshot_id=snap1.id,
        relative_path="src/OrderService.java",
        file_name="OrderService.java",
        extension=".java",
        language="Java",
        size_bytes=200,
        sha256_hash="e" * 64,
        is_binary=False,
        is_excluded=False,
    )
    db_session.add(sf)
    db_session.flush()
    db_session.add(
        CodeSymbol(
            project_id=proj_id,
            snapshot_id=snap1.id,
            source_file_id=sf.id,
            relative_path="src/OrderService.java",
            name="OrderService",
            qualified_name="OrderService",
            symbol_type="class",
            start_line=1,
            end_line=20,
            start_col=0,
            end_col=1,
            start_byte=0,
            end_byte=100,
        )
    )
    db_session.add(
        ApiEndpoint(
            snapshot_id=snap1.id,
            source_file_id=sf.id,
            framework="Spring Boot",
            http_method="POST",
            route_pattern="/api/orders",
            handler_name="createOrder",
            relative_path="src/OrderService.java",
            start_line=5,
            end_line=12,
        )
    )
    db_session.commit()

    conv_resp = client.post(
        f"/api/v1/projects/{proj_id}/conversations",
        json={"snapshot_id": str(snap1.id), "title": "Order Investigation"},
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    m1 = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "Where is OrderService defined?", "use_llm": False, "idempotency_key": "k1"},
    )
    assert m1.status_code == 201
    msg_id = m1.json()["id"]
    assert m1.json()["route"] == "symbol_search"
    assert m1.json()["citations"]
    assert all(c["validated"] for c in m1.json()["citations"])

    # Idempotent replay returns same message id
    m1_dup = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "Where is OrderService defined?", "use_llm": False, "idempotency_key": "k1"},
    )
    assert m1_dup.json()["id"] == msg_id

    # Feedback works
    fb = client.post(f"/api/v1/messages/{msg_id}/feedback", json={"rating": "up", "comment": "Helpful"})
    assert fb.status_code == 201

    # Snapshot switch preserves history
    sw = client.patch(f"/api/v1/conversations/{conv_id}", json={"snapshot_id": str(snap2.id)})
    assert sw.status_code == 200
    assert sw.json()["snapshot_id"] == str(snap2.id)
    assert len(client.get(f"/api/v1/conversations/{conv_id}/messages").json()["messages"]) == 2

    # Cross-user isolation
    client.post("/api/v1/auth/logout")
    register_and_login(client, email="chat2@example.com", username="chat2_user", password="StrongPass123")
    assert client.get(f"/api/v1/conversations/{conv_id}").status_code == 403
    assert client.get(f"/api/v1/conversations/{conv_id}/messages").status_code == 403
    assert client.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hack"}).status_code == 403
    assert client.delete(f"/api/v1/conversations/{conv_id}").status_code == 403
