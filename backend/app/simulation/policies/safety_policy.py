"""Fail-closed safety policy for Phase 9 failure simulation."""

from __future__ import annotations

import os
import re
import shutil

from app.simulation.schemas.simulation import (
    CapabilitiesResponse,
    ScenarioDefinition,
    StartSimulationRequest,
)

SIMULATION_POLICY_VERSION = "1.0.0"

_FORBIDDEN_SUBSTRINGS = (
    "accessguard-postgres",
    "accessguard-redis",
    "accessguard-backend",
    "accessguard-celery-worker",
    "accessguard_net",
    "stripe.com",
    "paypal.com",
    "razorpay.com",
    "adyen.com",
    "square.com",
    "braintreegateway.com",
    "localhost",
    "127.0.0.1",
    "::1",
    "0.0.0.0",
    "169.254.",
    "http://",
    "https://",
    "postgres://",
    "postgresql://",
    "redis://",
)

_FORBIDDEN_EXACT_NAMES = frozenset({"postgres", "redis", "backend", "celery_worker", "host"})

_PRIVATE_IP_RE = re.compile(
    r"(^|[^\d])(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})"
)
_SHELL_META_RE = re.compile(r"[;&|`$<>\\]")
_ALLOWED_TARGET_RE = re.compile(r"^(fixture|disposable):[a-zA-Z0-9._-]+$")


def is_forbidden_target(target: str) -> tuple[bool, str | None]:
    raw = (target or "").strip()
    if not raw:
        return True, "Target identifier must not be empty."
    low = raw.lower()
    if _SHELL_META_RE.search(raw):
        return True, "Target identifier contains forbidden shell metacharacters."
    if low in _FORBIDDEN_EXACT_NAMES:
        return True, f"Target '{raw}' references forbidden infrastructure."
    for sub in _FORBIDDEN_SUBSTRINGS:
        if sub in low:
            return True, f"Target '{raw}' matches forbidden target pattern '{sub}'."
    if _PRIVATE_IP_RE.search(low):
        return True, f"Target '{raw}' references a forbidden private IP range."
    if not _ALLOWED_TARGET_RE.match(raw):
        return True, "Target must use an approved disposable namespace ('fixture:*' or 'disposable:*')."
    return False, None


def validate_experiment_policy(
    req: StartSimulationRequest,
    scenario: ScenarioDefinition | None,
) -> tuple[bool, str | None, str | None]:
    """Validate execution safety policy.

    Returns (allowed, verdict_override_if_blocked, reason).
    """
    if scenario is None:
        return False, "unsupported", f"Scenario '{req.scenario_type}' is not in the supported registry."

    if req.execution_mode == "untrusted_repository":
        return (
            False,
            "execution_unavailable",
            "Untrusted repository simulation is disabled because no gVisor (runsc) or microVM runtime is verified.",
        )

    if req.execution_mode not in scenario.supported_modes:
        return (
            False,
            "unsupported",
            f"Scenario '{req.scenario_type}' is not supported in '{req.execution_mode}' mode.",
        )

    if not req.authorized:
        return (
            False,
            "security_policy_blocked",
            "Explicit execution authorization (authorized=true) is required before running any simulation.",
        )

    forbidden, reason = is_forbidden_target(req.target_identifier)
    if forbidden:
        return False, "security_policy_blocked", reason

    if req.execution_deadline_seconds > 180:
        return False, "security_policy_blocked", "Execution deadline exceeds maximum allowed 180 seconds."

    if req.workload_parameters.concurrency > 32:
        return False, "security_policy_blocked", "Concurrency exceeds maximum allowed limit (32)."

    if req.workload_parameters.total_requests > 200:
        return False, "security_policy_blocked", "Total requests exceed maximum allowed limit (200)."

    if req.fault_parameters.duration_seconds > 60:
        return False, "security_policy_blocked", "Fault duration exceeds maximum allowed 60 seconds."

    if req.fixture_id is not None:
        from app.simulation.fixtures.synthetic_apps import SUPPORTED_FIXTURES

        if req.fixture_id not in SUPPORTED_FIXTURES:
            return False, "unsupported", f"Fixture '{req.fixture_id}' is not in the approved fixture registry."

    return True, None, None


def detect_simulation_capabilities() -> CapabilitiesResponse:
    from app.simulation.scenarios.registry import list_scenarios

    return CapabilitiesResponse(
        policy_version=SIMULATION_POLICY_VERSION,
        trusted_fixture_enabled=True,
        untrusted_repository_enabled=False,
        untrusted_reason=(
            "Arbitrary untrusted repository fault injection is disabled (fail-closed) until "
            "a stronger isolation backend (gVisor runsc or Firecracker/Kata microVM) is installed and verified."
        ),
        toxiproxy_available=bool(os.getenv("TOXIPROXY_URL") or shutil.which("toxiproxy-server")),
        wiremock_available=bool(os.getenv("WIREMOCK_URL")),
        docker_available=bool(shutil.which("docker")),
        supported_scenarios=list_scenarios(),
        blocked_targets_summary=[
            "Production applications and arbitrary external URLs",
            "Real payment gateways (Stripe, PayPal, Razorpay, Adyen, Square)",
            "AccessGuard control-plane PostgreSQL, Redis, FastAPI, and Celery workers",
            "Host networking, loopback, and private RFC1918 IP ranges",
        ],
    )
