"""Thread-safe circuit breaker protecting audits from cascading LLM provider outages."""

from __future__ import annotations

import threading
import time
from typing import Literal

from app.llm.exceptions import LLMCircuitOpenError

CircuitState = Literal["closed", "open", "half_open"]


class CircuitBreaker:
    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        reset_seconds: float = 60.0,
        clock=time.monotonic,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.reset_seconds = reset_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._state: CircuitState = "closed"
        self._failures = 0
        self._opened_at = 0.0

    @property
    def state(self) -> CircuitState:
        with self._lock:
            if self._state == "open" and (self._clock() - self._opened_at) >= self.reset_seconds:
                self._state = "half_open"
            return self._state

    def before_call(self) -> None:
        st = self.state
        if st == "open":
            raise LLMCircuitOpenError("LLM provider circuit breaker is open due to repeated failures.")

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._state = "closed"

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.failure_threshold:
                self._state = "open"
                self._opened_at = self._clock()
