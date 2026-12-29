"""Distributed Redis rate limiter (RPM, TPM, daily budget) with thread-safe in-memory fallback."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from redis.exceptions import RedisError

from app.llm.exceptions import LLMQuotaExhaustedError, LLMRateLimitError


_LUA_CHECK_AND_INCR = """
local rpm_key = KEYS[1]
local tpm_key = KEYS[2]
local day_key = KEYS[3]
local rpm_limit = tonumber(ARGV[1])
local tpm_limit = tonumber(ARGV[2])
local day_limit = tonumber(ARGV[3])
local est_tokens = tonumber(ARGV[4])

local day_val = tonumber(redis.call('GET', day_key) or '0')
if day_val + 1 > day_limit then
  return 'day'
end
local rpm_val = tonumber(redis.call('GET', rpm_key) or '0')
if rpm_val + 1 > rpm_limit then
  return 'rpm'
end
local tpm_val = tonumber(redis.call('GET', tpm_key) or '0')
if tpm_val + est_tokens > tpm_limit then
  return 'tpm'
end
local new_day = redis.call('INCR', day_key)
if new_day == 1 then redis.call('EXPIRE', day_key, 90000) end
local new_rpm = redis.call('INCR', rpm_key)
if new_rpm == 1 then redis.call('EXPIRE', rpm_key, 120) end
local new_tpm = redis.call('INCRBY', tpm_key, est_tokens)
if new_tpm == est_tokens then redis.call('EXPIRE', tpm_key, 120) end
return 'ok'
"""


class RedisRateLimiter:
    """Enforces per-provider RPM, TPM, and daily request budgets."""

    def __init__(
        self,
        *,
        redis_client=None,
        rpm_limit: int = 10,
        tpm_limit: int = 8000,
        daily_request_budget: int = 100,
        key_prefix: str = "accessguard:llm:rl",
    ) -> None:
        self._redis = redis_client
        self.rpm_limit = rpm_limit
        self.tpm_limit = tpm_limit
        self.daily_request_budget = daily_request_budget
        self._prefix = key_prefix
        self._lock = threading.Lock()
        self._mem_req_window: dict[str, int] = {}
        self._mem_tok_window: dict[str, int] = {}
        self._mem_daily: dict[str, int] = {}

    def _window_keys(self, scope: str) -> tuple[str, str, str]:
        now = datetime.now(timezone.utc)
        minute_bucket = int(time.time() // 60)
        day_bucket = now.strftime("%Y-%m-%d")
        return (
            f"{self._prefix}:{scope}:rpm:{minute_bucket}",
            f"{self._prefix}:{scope}:tpm:{minute_bucket}",
            f"{self._prefix}:{scope}:day:{day_bucket}",
        )

    def acquire(self, scope: str, *, estimated_tokens: int = 500) -> None:
        rpm_key, tpm_key, day_key = self._window_keys(scope)
        if self._redis is not None:
            try:
                est = max(1, estimated_tokens)
                outcome = self._redis.eval(
                    _LUA_CHECK_AND_INCR,
                    3,
                    rpm_key,
                    tpm_key,
                    day_key,
                    self.rpm_limit,
                    self.tpm_limit,
                    self.daily_request_budget,
                    est,
                )
                if isinstance(outcome, bytes):
                    outcome = outcome.decode("utf-8")
                if outcome == "day":
                    raise LLMQuotaExhaustedError(
                        f"Daily LLM request budget exhausted ({self.daily_request_budget}/day)."
                    )
                if outcome == "rpm":
                    raise LLMRateLimitError(
                        f"LLM RPM limit exceeded ({self.rpm_limit}/min).",
                        retry_after=float(60 - (int(time.time()) % 60)),
                    )
                if outcome == "tpm":
                    raise LLMRateLimitError(
                        f"LLM TPM limit exceeded ({self.tpm_limit}/min).",
                        retry_after=float(60 - (int(time.time()) % 60)),
                    )
                return
            except RedisError:
                pass  # Fall through to bounded in-memory limiter if Redis is unavailable

        with self._lock:
            day_count = self._mem_daily.get(day_key, 0) + 1
            if day_count > self.daily_request_budget:
                raise LLMQuotaExhaustedError(
                    f"Daily LLM request budget exhausted ({self.daily_request_budget}/day)."
                )
            rpm_count = self._mem_req_window.get(rpm_key, 0) + 1
            if rpm_count > self.rpm_limit:
                raise LLMRateLimitError(
                    f"LLM RPM limit exceeded ({self.rpm_limit}/min).",
                    retry_after=5.0,
                )
            tpm_count = self._mem_tok_window.get(tpm_key, 0) + max(1, estimated_tokens)
            if tpm_count > self.tpm_limit:
                raise LLMRateLimitError(
                    f"LLM TPM limit exceeded ({self.tpm_limit}/min).",
                    retry_after=5.0,
                )
            self._mem_daily[day_key] = day_count
            self._mem_req_window[rpm_key] = rpm_count
            self._mem_tok_window[tpm_key] = tpm_count
