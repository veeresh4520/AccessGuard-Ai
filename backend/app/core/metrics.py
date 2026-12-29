"""Bounded-cardinality Prometheus metrics collector (no user/repo/path/job labels)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._req_total: dict[tuple[str, str], int] = defaultdict(int)
        self._err_total: dict[str, int] = defaultdict(int)
        self._duration_sum = 0.0
        self._duration_count = 0
        self._started_at = time.time()

    def record_http(self, method: str, status_code: int, duration_seconds: float) -> None:
        # Strict bounded labels: HTTP verb + status class (2xx, 4xx, 5xx) only
        safe_method = method.upper() if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"} else "OTHER"
        status_class = f"{status_code // 100}xx"
        with self._lock:
            self._req_total[(safe_method, status_class)] += 1
            if status_code >= 400:
                self._err_total[status_class] += 1
            self._duration_sum += max(0.0, duration_seconds)
            self._duration_count += 1

    def render_prometheus(self) -> str:
        lines = [
            "# HELP accessguard_http_requests_total Total HTTP requests by method and status class.",
            "# TYPE accessguard_http_requests_total counter",
        ]
        with self._lock:
            for (method, status_class), count in sorted(self._req_total.items()):
                lines.append(
                    f'accessguard_http_requests_total{{method="{method}",status_class="{status_class}"}} {count}'
                )
            lines.extend(
                [
                    "# HELP accessguard_http_errors_total Total HTTP 4xx/5xx responses by status class.",
                    "# TYPE accessguard_http_errors_total counter",
                ]
            )
            for status_class, count in sorted(self._err_total.items()):
                lines.append(f'accessguard_http_errors_total{{status_class="{status_class}"}} {count}')
            uptime = round(time.time() - self._started_at, 2)
            lines.extend(
                [
                    "# HELP accessguard_http_request_duration_seconds Cumulative HTTP request duration.",
                    "# TYPE accessguard_http_request_duration_seconds summary",
                    f"accessguard_http_request_duration_seconds_sum {self._duration_sum:.6f}",
                    f"accessguard_http_request_duration_seconds_count {self._duration_count}",
                    "# HELP accessguard_process_uptime_seconds Backend process uptime in seconds.",
                    "# TYPE accessguard_process_uptime_seconds gauge",
                    f"accessguard_process_uptime_seconds {uptime}",
                ]
            )
        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()
