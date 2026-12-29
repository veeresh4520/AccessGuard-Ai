"""Exact latency percentile and phase metric aggregation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.simulation.schemas.simulation import PhaseMetricsSchema

MIN_RELIABLE_TAIL_SAMPLES = 20


@dataclass
class RequestRecord:
    request_id: str
    status_code: int
    ok: bool
    latency_ms: float
    retried: bool = False
    duplicate_processed: bool = False
    error: str | None = None


def compute_percentile(values: list[float], pct: float) -> float | None:
    """Linear-interpolation percentile matching numpy's default method."""
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return round(s[0], 3)
    k = (len(s) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return round(s[f], 3)
    return round(s[f] + (s[c] - s[f]) * (k - f), 3)


def summarize_phase_metrics(
    phase: Literal["baseline", "fault", "recovery"],
    records: list[RequestRecord],
    *,
    retry_count: int | None = None,
    duplicate_operations: int | None = None,
) -> PhaseMetricsSchema:
    n = len(records)
    if n == 0:
        return PhaseMetricsSchema(
            phase=phase,
            sample_size=0,
            tail_latency_reliable=False,
            measurement_source="unavailable",
        )
    success = sum(1 for r in records if r.ok)
    failure = n - success
    status_codes: dict[str, int] = {}
    for r in records:
        key = str(r.status_code)
        status_codes[key] = status_codes.get(key, 0) + 1
    latencies = [r.latency_ms for r in records]
    retries = retry_count if retry_count is not None else sum(1 for r in records if r.retried)
    dupes = duplicate_operations if duplicate_operations is not None else sum(1 for r in records if r.duplicate_processed)
    return PhaseMetricsSchema(
        phase=phase,
        request_count=n,
        success_count=success,
        failure_count=failure,
        status_codes=status_codes,
        error_rate=round(failure / n, 4),
        avg_latency_ms=round(sum(latencies) / n, 3),
        median_latency_ms=compute_percentile(latencies, 50.0),
        p95_latency_ms=compute_percentile(latencies, 95.0),
        p99_latency_ms=compute_percentile(latencies, 99.0),
        retry_count=retries,
        duplicate_operations=dupes,
        sample_size=n,
        tail_latency_reliable=n >= MIN_RELIABLE_TAIL_SAMPLES,
        measurement_source="measured",
    )
