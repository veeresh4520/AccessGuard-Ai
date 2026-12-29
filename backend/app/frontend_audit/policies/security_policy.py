"""Fail-closed browser and origin security policy for Phase 10 frontend auditing."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

from app.frontend_audit.schemas.frontend_audit import (
    BrowserCapabilities,
    CreateFrontendAuditRequest,
)

FRONTEND_AUDIT_POLICY_VERSION = "1.0.0"

SUPPORTED_FRAMEWORKS = ["Next.js", "React", "Vite", "Static HTML/CSS"]

ALLOWED_INTERACTION_ACTIONS = [
    "navigate",
    "click",
    "fill",
    "select",
    "toggle_checkbox",
    "press_key",
    "scroll",
    "inspect_element",
    "capture_screenshot",
    "assert_visible_text",
    "assert_navigation",
]

_FORBIDDEN_ORIGIN_SUBSTRINGS = (
    "accessguard-postgres",
    "accessguard-redis",
    "accessguard-backend",
    "accessguard-celery-worker",
    "file://",
    "javascript:",
    "data:",
    "169.254.",
    "stripe.com",
    "paypal.com",
    "razorpay.com",
)
_FIXTURE_ORIGIN_RE = re.compile(r"^fixture://[a-zA-Z0-9._-]+$")
_SHELL_META_RE = re.compile(r"[;&|`$<>\\]")


def validate_approved_origin(origin: str | None) -> tuple[bool, str | None]:
    if not origin:
        return True, None
    low = origin.strip().lower()
    if _SHELL_META_RE.search(origin):
        return False, "Approved origin contains forbidden shell metacharacters."
    for sub in _FORBIDDEN_ORIGIN_SUBSTRINGS:
        if sub in low:
            return False, f"Origin '{origin}' matches forbidden pattern '{sub}'."
    if not _FIXTURE_ORIGIN_RE.match(origin.strip()):
        return (
            False,
            "Only disposable synthetic origins ('fixture://<name>') are permitted; external crawling is blocked.",
        )
    return True, None


def validate_frontend_audit_policy(req: CreateFrontendAuditRequest) -> tuple[bool, str | None, str | None]:
    """Return (allowed, status_override, reason)."""
    if req.execution_mode == "untrusted_repository":
        return (
            False,
            "execution_unavailable",
            "Untrusted repository browser execution is disabled (fail-closed) until gVisor/microVM isolation is verified.",
        )

    if not req.authorized:
        return (
            False,
            "security_policy_blocked",
            "Explicit authorization (authorized=true) is required before launching a frontend audit.",
        )

    origin_ok, origin_err = validate_approved_origin(req.approved_origin)
    if not origin_ok:
        return False, "security_policy_blocked", origin_err

    if req.fixture_id is not None:
        from app.frontend_audit.fixtures.synthetic_frontends import SUPPORTED_FRONTEND_FIXTURES

        if req.fixture_id not in SUPPORTED_FRONTEND_FIXTURES:
            return False, "unsupported", f"Frontend fixture '{req.fixture_id}' is not in the approved fixture registry."

    if req.enable_visual_ai and not req.allow_external_screenshot_transfer:
        return (
            False,
            "security_policy_blocked",
            "Explicit allow_external_screenshot_transfer=true is required before sending screenshots to an external LLM.",
        )

    return True, None, None


def detect_frontend_audit_capabilities() -> BrowserCapabilities:
    py_pw = bool(importlib.util.find_spec("playwright"))
    # Only report Node Playwright available when the package is actually installed locally
    pw_pkg = Path(__file__).resolve().parents[4] / "frontend" / "node_modules" / "@playwright" / "test"
    node_pw = pw_pkg.is_dir()
    return BrowserCapabilities(
        policy_version=FRONTEND_AUDIT_POLICY_VERSION,
        python_playwright_available=py_pw,
        node_playwright_available=node_pw,
        axe_core_available=False,
        chromium_available=False,
        trusted_fixture_enabled=True,
        untrusted_repository_enabled=False,
        untrusted_reason=(
            "Arbitrary untrusted frontend execution is disabled (fail-closed) until a stronger "
            "isolation backend (gVisor runsc or microVM) is installed and verified."
        ),
        visual_ai_available=False,
        visual_ai_reason=(
            "Multimodal screenshot input has not been explicitly authorized or capability-verified "
            "for the active text model; deterministic frontend auditing remains operational."
        ),
        supported_frameworks=SUPPORTED_FRAMEWORKS,
        allowed_actions=ALLOWED_INTERACTION_ACTIONS,
        blocked_targets_summary=[
            "Arbitrary external website crawling and unauthorized redirects",
            "file://, javascript:, data: URLs and host/private metadata endpoints",
            "AccessGuard control-plane PostgreSQL, Redis, FastAPI, and Celery services",
            "Unrestricted LLM-generated JavaScript evaluation or shell commands",
        ],
    )
