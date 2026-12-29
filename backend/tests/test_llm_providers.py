"""Unit tests for Phase 5 LLM provider abstraction, privacy gates, and reliability controls."""

from __future__ import annotations

import httpx
import pytest

from app.core.config import Settings
from app.llm.base import LLMMessage, TokenUsage, parse_json_object
from app.llm.circuit_breaker import CircuitBreaker
from app.llm.exceptions import (
    LLMAuthError,
    LLMCircuitOpenError,
    LLMInvalidOutputError,
    LLMPrivacyBlockedError,
    LLMQuotaExhaustedError,
    LLMRateLimitError,
    LLMUnavailableError,
)
from app.llm.gemini_provider import GeminiProvider
from app.llm.groq_provider import GroqProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.provider_factory import get_llm_status
from app.llm.rate_limiter import RedisRateLimiter
from app.llm.retry_policy import RetryPolicy
from app.llm.usage_tracker import UsageTracker


def test_parse_json_object_tolerates_fences_and_rejects_garbage():
    assert parse_json_object('```json\n{"findings": []}\n```') == {"findings": []}
    with pytest.raises(LLMInvalidOutputError):
        parse_json_object("not json at all")


def test_gemini_blocks_cloud_transfer_by_default():
    prov = GeminiProvider(api_key="test-key", model="gemini-test", allow_cloud_code_transfer=False)
    with pytest.raises(LLMPrivacyBlockedError):
        prov.generate([LLMMessage(role="user", content="hello")])


def test_gemini_uses_header_key_and_reads_measured_usage():
    captured_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        assert "test-key" not in str(request.url)
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": '{"findings": []}'}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 8, "totalTokenCount": 20},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    prov = GeminiProvider(api_key="test-key", model="gemini-test", allow_cloud_code_transfer=True, client=client)
    resp = prov.generate_structured([LLMMessage(role="user", content="audit")])
    assert captured_headers.get("x-goog-api-key") == "test-key"
    assert resp.parsed_json == {"findings": []}
    assert resp.usage.measurement == "measured"
    assert resp.usage.total_tokens == 20


def test_groq_maps_429_rate_limit_and_daily_quota():
    def rl_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "3"}, text="Rate limit reached")

    prov = GroqProvider(
        api_key="g-key",
        model="qwen-test",
        allow_cloud_code_transfer=True,
        client=httpx.Client(transport=httpx.MockTransport(rl_handler)),
    )
    with pytest.raises(LLMRateLimitError) as exc_info:
        prov.generate([LLMMessage(role="user", content="hi")])
    assert exc_info.value.retry_after == 3.0

    def quota_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Exceeded requests per day quota")

    prov2 = GroqProvider(
        api_key="g-key",
        model="qwen-test",
        allow_cloud_code_transfer=True,
        client=httpx.Client(transport=httpx.MockTransport(quota_handler)),
    )
    with pytest.raises(LLMQuotaExhaustedError):
        prov2.generate([LLMMessage(role="user", content="hi")])


def test_ollama_local_works_without_cloud_transfer():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"content": '{"findings": []}'}, "prompt_eval_count": 10, "eval_count": 5},
        )

    prov = OllamaProvider(model="qwen2.5:3b", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert prov.is_cloud is False
    resp = prov.generate_structured([LLMMessage(role="user", content="audit")])
    assert resp.parsed_json == {"findings": []}
    assert resp.usage.total_tokens == 15
    assert resp.usage.measurement == "measured"


def test_retry_policy_retries_transient_but_not_quota_or_auth():
    sleeps: list[float] = []
    policy = RetryPolicy(max_retries=2, base_delay=0.1, sleep_fn=sleeps.append)

    attempts = {"n": 0}

    def flaky():
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise LLMUnavailableError("temp outage")
        return "ok"

    assert policy.execute(flaky) == "ok"
    assert len(sleeps) == 1

    def auth_fail():
        raise LLMAuthError("bad key")

    with pytest.raises(LLMAuthError):
        policy.execute(auth_fail)
    assert len(sleeps) == 1  # No extra retry sleep

    def quota_fail():
        raise LLMQuotaExhaustedError("daily cap")

    with pytest.raises(LLMQuotaExhaustedError):
        policy.execute(quota_fail)
    assert len(sleeps) == 1


def test_rate_limiter_and_circuit_breaker_and_usage_tracker():
    rl = RedisRateLimiter(redis_client=None, rpm_limit=2, tpm_limit=1000, daily_request_budget=5)
    rl.acquire("test", estimated_tokens=100)
    rl.acquire("test", estimated_tokens=100)
    with pytest.raises(LLMRateLimitError):
        rl.acquire("test", estimated_tokens=100)

    clock_val = {"t": 0.0}
    cb = CircuitBreaker(failure_threshold=2, reset_seconds=10.0, clock=lambda: clock_val["t"])
    cb.record_failure()
    cb.record_failure()
    with pytest.raises(LLMCircuitOpenError):
        cb.before_call()
    clock_val["t"] = 12.0
    assert cb.state == "half_open"
    cb.record_success()
    assert cb.state == "closed"

    tracker = UsageTracker(token_budget=100, request_budget=5)
    tracker.record(
        agent_name="security",
        provider="ollama",
        model="qwen2.5:3b",
        usage=TokenUsage(prompt_tokens=20, completion_tokens=10, total_tokens=30, measurement="measured"),
        latency_ms=42.0,
    )
    assert tracker.has_budget(estimated_tokens=50) is True
    assert tracker.has_budget(estimated_tokens=80) is False
    assert tracker.summary()["measured_requests"] == 1


def test_get_llm_status_never_exposes_api_keys():
    s = Settings(
        llm_provider="gemini",
        llm_model="gemini-test",
        gemini_api_key="SUPER_SECRET_KEY_123456",
        llm_allow_cloud_code_transfer=False,
    )
    st = get_llm_status(s)
    assert "SUPER_SECRET_KEY_123456" not in str(st)
    assert st["cloud_transfer_allowed"] is False
