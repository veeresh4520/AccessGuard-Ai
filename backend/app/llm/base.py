"""Abstract LLM provider contract (Strategy Pattern + Dependency Inversion)."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from app.llm.exceptions import LLMInvalidOutputError

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


@dataclass(frozen=True)
class LLMMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    measurement: Literal["measured", "estimated"] = "estimated"


@dataclass(frozen=True)
class LLMResponse:
    content: str
    model: str
    provider: str
    usage: TokenUsage
    latency_ms: float
    parsed_json: dict[str, Any] | None = None
    raw_finish_reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def estimate_token_count(text: str) -> int:
    """Conservative heuristic (~4 chars/token) used when providers omit usage counts."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, tolerating optional markdown fences."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise LLMInvalidOutputError("Model returned empty output when JSON was required.")

    candidates = [cleaned]
    fence_match = _JSON_FENCE_RE.search(cleaned)
    if fence_match:
        candidates.insert(0, fence_match.group(1).strip())

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])

    for cand in candidates:
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj

    raise LLMInvalidOutputError("Model output could not be parsed as a JSON object.")


class LLMProvider(ABC):
    """Vendor-agnostic interface consumed by all AccessGuard AI agents."""

    provider_name: str
    model_name: str

    @property
    @abstractmethod
    def is_cloud(self) -> bool:
        """True if prompts/source code leave the local machine/network."""

    def estimate_tokens(self, text: str) -> int:
        return estimate_token_count(text)

    @abstractmethod
    def generate(
        self,
        messages: list[LLMMessage],
        *,
        max_tokens: int = 1200,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Invoke the model and return a normalized response."""

    def generate_structured(
        self,
        messages: list[LLMMessage],
        *,
        max_tokens: int = 1200,
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Invoke the model in JSON mode and return a validated JSON dict."""
        resp = self.generate(messages, max_tokens=max_tokens, temperature=temperature, json_mode=True)
        parsed = resp.parsed_json if resp.parsed_json is not None else parse_json_object(resp.content)
        return LLMResponse(
            content=resp.content,
            model=resp.model,
            provider=resp.provider,
            usage=resp.usage,
            latency_ms=resp.latency_ms,
            parsed_json=parsed,
            raw_finish_reason=resp.raw_finish_reason,
            metadata=resp.metadata,
        )

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Return sanitized provider availability without exposing credentials."""
