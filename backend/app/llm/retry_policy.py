"""Bounded exponential backoff with jitter respecting Retry-After."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from typing import TypeVar

from app.llm.exceptions import LLMError, LLMRateLimitError

T = TypeVar("T")


class RetryPolicy:
    """Retries only transient, retryable LLM errors — never auth, privacy, or daily quotas."""

    def __init__(
        self,
        *,
        max_retries: int = 3,
        base_delay: float = 0.5,
        max_delay: float = 15.0,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self._sleep = sleep_fn

    def execute(self, fn: Callable[[], T]) -> T:
        attempt = 0
        while True:
            try:
                return fn()
            except LLMError as exc:
                if not exc.retryable or attempt >= self.max_retries:
                    raise
                delay = min(self.max_delay, self.base_delay * (2**attempt))
                jitter = random.uniform(0.0, delay * 0.25)
                if isinstance(exc, LLMRateLimitError) and exc.retry_after is not None:
                    delay = min(self.max_delay, max(delay, exc.retry_after))
                self._sleep(delay + jitter)
                attempt += 1
