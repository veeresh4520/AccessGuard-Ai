"""Comprehensive Phase 13 webhook HMAC, outbox idempotency, diff parser, review & API tests."""

from __future__ import annotations

import hashlib
import hmac
import json

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import config as cfg_mod
from app.github_integration.client import GitHubAPIClient, GitHubAPIError
from app.github_integration.diff_parser import extract_valid_right_lines, parse_github_pr_files
from app.github_integration.review_engine import build_check_run_summary, classify_pr_findings
from app.github_integration.security import sanitize_review_markdown, verify_webhook_signature
from app.models.github import GitHubEventOutbox, GitHubWebhookEvent
from tests.conftest import register_and_login


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def test_webhook_signature_verification_and_sanitization():
    body = b'{"action":"opened","number":1}'
    secret = "test-webhook-secret"
    sig = _sign(body, secret)

    assert verify_webhook_signature(body, sig, secret) == (True, "ok")
    assert verify_webhook_signature(body, None, secret)[0] is False
    assert verify_webhook_signature(body, "sha1=deadbeef", secret)[0] is False
    assert verify_webhook_signature(body, sig, "")[0] is False
    assert verify_webhook_signature(body + b" ", sig, secret)[0] is False  # Tampered raw body

    san = sanitize_review_markdown("Hey @admin api_key=SUPERSECRET999 <script>alert(1)</script>")
    assert "SUPERSECRET999" not in san
    assert "`@admin`" in san
    assert "<script>" not in san


def test_diff_parser_and_finding_classification():
    patch = "@@ -1,2 +1,3 @@\n line1\n+added_line\n line3"
    assert extract_valid_right_lines(patch) == [1, 2, 3]
    files = parse_github_pr_files(
        [
            {"filename": "src/a.py", "status": "modified", "additions": 1, "deletions": 0, "patch": patch},
            {"filename": "assets/logo.png", "status": "added"},
            {"filename": "src/old.py", "status": "removed"},
        ]
    )
    assert files[0].valid_right_lines == [1, 2, 3]
    assert files[1].status == "binary"
    assert files[2].status == "deleted"

    classified = classify_pr_findings(
        base_fingerprints={"old-fp", "gone-fp"},
        head_findings=[
            {"fingerprint": "new-fp", "title": "SQLi", "severity": "high", "relative_path": "src/a.py", "start_line": 2},
            {"fingerprint": "old-fp", "title": "Old", "severity": "low", "relative_path": "src/a.py", "start_line": 99},
        ],
        diff_files=files,
    )
    by_fp = {c.fingerprint: c for c in classified}
    assert by_fp["new-fp"].classification == "new" and by_fp["new-fp"].inline_mappable is True
    assert by_fp["old-fp"].classification == "existing" and by_fp["old-fp"].inline_mappable is False
    assert by_fp["gone-fp"].classification == "no_longer_observed"

    chk = build_check_run_summary(classified, fail_on_severities=["high"], head_sha="abcdef1234567890")
    assert chk.conclusion == "failure"


def test_github_api_client_pagination_and_rate_limit():
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if "page=1" in str(req.url):
            return httpx.Response(200, json=[{"filename": "a.py"}])
        return httpx.Response(429, headers={"Retry-After": "12"})

    c = GitHubAPIClient("tok", client=httpx.Client(transport=httpx.MockTransport(handler)))
    files = c.list_pr_files("acme/repo", 1, per_page=100)
    assert len(files) == 1

    rl_client = GitHubAPIClient(
        "tok",
        client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(429, headers={"Retry-After": "7"}))),
    )
    try:
        rl_client.list_pr_files("acme/repo", 1)
        assert False, "Expected GitHubAPIError"
    except GitHubAPIError as exc:
        assert exc.status_code == 429 and exc.retry_after == 7.0


def test_webhook_endpoint_dedup_outbox_and_connection_isolation(
    client: TestClient, db_session: Session, monkeypatch
):
    secret = "whsec-test-12345"
    monkeypatch.setattr(cfg_mod.get_settings(), "github_webhook_secret", secret)

    register_and_login(client, email="gh1@example.com", username="gh1_user", password="StrongPass123")
    proj_id = client.post("/api/v1/projects", json={"name": "GHProj"}).json()["id"]

    st = client.get("/api/v1/github/status")
    assert st.status_code == 200
    assert st.json()["webhook_secret_configured"] is True

    conn = client.post(
        "/api/v1/github/connections",
        json={"project_id": proj_id, "installation_id": 42, "repository_full_name": "acme/demo"},
    )
    assert conn.status_code == 201
    conn_id = conn.json()["id"]

    payload_bytes = json.dumps(
        {
            "action": "opened",
            "installation": {"id": 42},
            "repository": {"full_name": "acme/demo"},
            "pull_request": {
                "number": 7,
                "title": "Add checkout",
                "base": {"sha": "aaa1111"},
                "head": {"sha": "bbb2222"},
                "user": {"login": "octocat"},
            },
        }
    ).encode("utf-8")

    # Invalid signature rejected
    bad = client.post(
        "/api/v1/webhooks/github",
        content=payload_bytes,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "deliv-bad",
            "X-Hub-Signature-256": "sha256=wrong",
        },
    )
    assert bad.status_code == 401

    # Valid signed webhook accepted + outbox created
    headers = {
        "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": "deliv-001",
        "X-Hub-Signature-256": _sign(payload_bytes, secret),
    }
    ok = client.post("/api/v1/webhooks/github", content=payload_bytes, headers=headers)
    assert ok.status_code == 202 and ok.json()["status"] == "accepted"
    assert db_session.query(GitHubWebhookEvent).filter_by(delivery_id="deliv-001").count() == 1
    assert db_session.query(GitHubEventOutbox).count() == 1

    # Duplicate delivery safely deduplicated
    dup = client.post("/api/v1/webhooks/github", content=payload_bytes, headers=headers)
    assert dup.status_code == 202 and dup.json()["status"] == "duplicate"
    assert db_session.query(GitHubWebhookEvent).filter_by(delivery_id="deliv-001").count() == 1

    # Cross-user isolation
    client.post("/api/v1/auth/logout")
    register_and_login(client, email="gh2@example.com", username="gh2_user", password="StrongPass123")
    assert client.get(f"/api/v1/github/connections/{conn_id}/pull-requests").status_code == 403
    assert client.delete(f"/api/v1/github/connections/{conn_id}").status_code == 403
