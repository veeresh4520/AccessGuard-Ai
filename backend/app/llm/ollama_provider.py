"""Local Ollama REST adapter (offline, zero cloud code transfer, zero API fees)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.llm.base import LLMMessage, LLMProvider, LLMResponse, TokenUsage, estimate_token_count
from app.llm.exceptions import LLMTimeoutError, LLMUnavailableError


class OllamaProvider(LLMProvider):
    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str = "http://host.docker.internal:11434",
        model: str = "qwen2.5:3b",
        timeout_seconds: float = 90.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self.model_name = model
        self._timeout = timeout_seconds
        self._client = client

    @property
    def is_cloud(self) -> bool:
        return False

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        max_tokens: int = 1200,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if json_mode:
            payload["format"] = "json"

        url = f"{self._base_url}/api/chat"
        t0 = time.perf_counter()
        try:
            if self._client is not None:
                resp = self._client.post(url, json=payload, timeout=self._timeout)
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.post(url, json=payload)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama local inference timed out.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Ollama server unreachable: {type(exc).__name__}") from exc

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        if resp.status_code >= 400:
            raise LLMUnavailableError(f"Ollama returned HTTP {resp.status_code}.")

        data = resp.json()
        text = (data.get("message") or {}).get("content") or ""
        prompt_eval = data.get("prompt_eval_count")
        eval_count = data.get("eval_count")
        if prompt_eval is not None and eval_count is not None:
            pt, ct = int(prompt_eval), int(eval_count)
            usage = TokenUsage(prompt_tokens=pt, completion_tokens=ct, total_tokens=pt + ct, measurement="measured")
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
            raw_finish_reason=data.get("done_reason"),
        )

    def health_check(self) -> dict[str, Any]:
        reachable = False
        available_models: list[str] = []
        try:
            if self._client is not None:
                r = self._client.get(f"{self._base_url}/api/tags", timeout=3.0)
            else:
                with httpx.Client(timeout=3.0) as client:
                    r = client.get(f"{self._base_url}/api/tags")
            if r.status_code == 200:
                reachable = True
                available_models = [m.get("name", "") for m in r.json().get("models", []) if isinstance(m, dict)]
        except httpx.HTTPError:
            reachable = False
        return {
            "provider": self.provider_name,
            "model": self.model_name,
            "configured": bool(self.model_name.strip()),
            "is_cloud": False,
            "cloud_transfer_allowed": True,
            "reachable": reachable,
            "available_models": available_models,
        }
