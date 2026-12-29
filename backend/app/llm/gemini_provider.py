"""Google Gemini REST API adapter (zero heavy SDK dependencies, key in header only)."""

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


class GeminiProvider(LLMProvider):
    provider_name = "gemini"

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
            raise LLMAuthError("GEMINI_API_KEY is not configured.")

        system_parts = [m.content for m in messages if m.role == "system"]
        contents = [
            {
                "role": "model" if m.role == "assistant" else "user",
                "parts": [{"text": m.content}],
            }
            for m in messages
            if m.role != "system"
        ]
        gen_config: dict[str, Any] = {
            "maxOutputTokens": max_tokens,
            "temperature": temperature,
        }
        if json_mode:
            gen_config["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {"contents": contents, "generationConfig": gen_config}
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent"
        headers = {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}

        t0 = time.perf_counter()
        try:
            if self._client is not None:
                resp = self._client.post(url, json=payload, headers=headers, timeout=self._timeout)
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Gemini API request timed out.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Gemini API network error: {type(exc).__name__}") from exc

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        if resp.status_code in (401, 403):
            raise LLMAuthError("Gemini API rejected the configured credentials.")
        if resp.status_code == 400 and (
            "api_key_invalid" in resp.text.lower() or "api key not valid" in resp.text.lower()
        ):
            raise LLMAuthError("Gemini API key is invalid.")
        if resp.status_code == 429:
            body_text = resp.text.lower()
            if "quota" in body_text or "exceeded your current quota" in body_text:
                raise LLMQuotaExhaustedError("Gemini API quota exhausted.")
            raise LLMRateLimitError("Gemini API rate limit exceeded.", retry_after=_parse_retry_after(resp.headers))
        if resp.status_code == 400 and "token" in resp.text.lower() and "limit" in resp.text.lower():
            raise LLMContextOverflowError("Prompt exceeded Gemini context window.")
        if resp.status_code >= 500:
            raise LLMUnavailableError(f"Gemini API returned HTTP {resp.status_code}.")
        if resp.status_code >= 400:
            raise LLMUnavailableError(f"Gemini API request failed with HTTP {resp.status_code}.")

        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (((candidates[0] if candidates else {}).get("content") or {}).get("parts")) or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        finish = (candidates[0] if candidates else {}).get("finishReason")

        meta = data.get("usageMetadata") or {}
        if meta.get("totalTokenCount"):
            usage = TokenUsage(
                prompt_tokens=int(meta.get("promptTokenCount") or 0),
                completion_tokens=int(meta.get("candidatesTokenCount") or 0),
                total_tokens=int(meta.get("totalTokenCount") or 0),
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
            "configured": bool(self._api_key and self._model_ok()),
            "is_cloud": True,
            "cloud_transfer_allowed": self._allow_cloud,
        }

    def _model_ok(self) -> bool:
        return bool(self.model_name and self.model_name.strip())
