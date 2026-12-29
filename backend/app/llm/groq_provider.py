"""Groq OpenAI-compatible REST adapter (key in Authorization header, privacy-gated)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.llm.base import LLMMessage, LLMProvider, LLMResponse, TokenUsage, estimate_token_count
from app.llm.exceptions import (
    LLMAuthError,
    LLMContextOverflowError,
    LLMPrivacyBlockedError,
    LLMQuotaExhaustedError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)


def _parse_retry_after(headers: httpx.Headers) -> float | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


class GroqProvider(LLMProvider):
    provider_name = "groq"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        allow_cloud_code_transfer: bool = False,
        timeout_seconds: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self.model_name = model
        self._allow_cloud = allow_cloud_code_transfer
        self._timeout = timeout_seconds
        self._client = client

    @property
    def is_cloud(self) -> bool:
        return True

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        max_tokens: int = 1200,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResponse:
        if not self._allow_cloud:
            raise LLMPrivacyBlockedError()
        if not self._api_key:
            raise LLMAuthError("GROQ_API_KEY is not configured.")

        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

        t0 = time.perf_counter()
        try:
            if self._client is not None:
                resp = self._client.post(url, json=payload, headers=headers, timeout=self._timeout)
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Groq API request timed out.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Groq API network error: {type(exc).__name__}") from exc

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        if resp.status_code in (401, 403):
            raise LLMAuthError("Groq API rejected the configured credentials.")
        if resp.status_code == 429:
            body_text = resp.text.lower()
            if "requests per day" in body_text or "tokens per day" in body_text:
                raise LLMQuotaExhaustedError("Groq daily free-tier quota exhausted.")
            raise LLMRateLimitError("Groq API rate limit exceeded.", retry_after=_parse_retry_after(resp.headers))
        if resp.status_code == 413 or (resp.status_code == 400 and "context" in resp.text.lower()):
            raise LLMContextOverflowError("Prompt exceeded Groq context window.")
        if resp.status_code >= 500:
            raise LLMUnavailableError(f"Groq API returned HTTP {resp.status_code}.")
        if resp.status_code >= 400:
            raise LLMUnavailableError(f"Groq API request failed with HTTP {resp.status_code}.")

        data = resp.json()
        choices = data.get("choices") or []
        text = ((choices[0] if choices else {}).get("message") or {}).get("content") or ""
        finish = (choices[0] if choices else {}).get("finish_reason")

        raw_usage = data.get("usage") or {}
        if raw_usage.get("total_tokens"):
            usage = TokenUsage(
                prompt_tokens=int(raw_usage.get("prompt_tokens") or 0),
                completion_tokens=int(raw_usage.get("completion_tokens") or 0),
                total_tokens=int(raw_usage.get("total_tokens") or 0),
                measurement="measured",
            )
        else:
            pt = estimate_token_count(" ".join(m.content for m in messages))
            ct = estimate_token_count(text)
            usage = TokenUsage(prompt_tokens=pt, completion_tokens=ct, total_tokens=pt + ct, measurement="estimated")

        return LLMResponse(
            content=text,
            model=self.model_name,
            provider=self.provider_name,
            usage=usage,
            latency_ms=latency_ms,
            raw_finish_reason=finish,
        )

    def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "model": self.model_name,
            "configured": bool(self._api_key and self.model_name.strip()),
            "is_cloud": True,
            "cloud_transfer_allowed": self._allow_cloud,
        }
