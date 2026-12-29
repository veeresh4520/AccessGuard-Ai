"""Thread-safe token and request usage tracker distinguishing measured vs. estimated counts."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from app.llm.base import TokenUsage


@dataclass
class UsageTracker:
    token_budget: int = 30000
    request_budget: int = 100
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    measured_requests: int = 0
    estimated_requests: int = 0
    requests: int = 0
    errors: int = 0
    records: list[dict[str, Any]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def has_budget(self, *, estimated_tokens: int = 0) -> bool:
        with self._lock:
            return (self.requests < self.request_budget) and (self.total_tokens + estimated_tokens <= self.token_budget)

    def record(
        self,
        *,
        agent_name: str,
        provider: str,
        model: str,
        usage: TokenUsage,
        latency_ms: float,
        status: str = "ok",
        error_code: str | None = None,
    ) -> None:
        with self._lock:
            self.requests += 1
            self.prompt_tokens += usage.prompt_tokens
            self.completion_tokens += usage.completion_tokens
            self.total_tokens += usage.total_tokens
            if usage.measurement == "measured":
                self.measured_requests += 1
            else:
                self.estimated_requests += 1
            if status != "ok":
                self.errors += 1
            self.records.append(
                {
                    "agent_name": agent_name,
                    "provider": provider,
                    "model": model,
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "total_tokens": usage.total_tokens,
                    "measurement": usage.measurement,
                    "latency_ms": latency_ms,
                    "status": status,
                    "error_code": error_code,
                }
            )

    def summary(self) -> dict[str, Any]:
        with self._lock:
            return {
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "requests": self.requests,
                "measured_requests": self.measured_requests,
                "estimated_requests": self.estimated_requests,
                "errors": self.errors,
                "remaining_tokens": max(0, self.token_budget - self.total_tokens),
                "remaining_requests": max(0, self.request_budget - self.requests),
            }
