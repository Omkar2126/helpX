"""Minimal process-local Prometheus-style metrics (no external dependency)."""

from __future__ import annotations

import threading
from collections import defaultdict

_lock = threading.Lock()
_request_counts: dict[tuple[str, str, int], int] = defaultdict(int)
_duration_sum: dict[tuple[str, str], float] = defaultdict(float)
_duration_count: dict[tuple[str, str], int] = defaultdict(int)
_in_flight = 0


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def observe_request(method: str, path: str, status: int, duration_seconds: float) -> None:
    key = (method.upper(), path, int(status))
    with _lock:
        _request_counts[key] += 1
        _duration_sum[(method.upper(), path)] += max(0.0, duration_seconds)
        _duration_count[(method.upper(), path)] += 1


def inc_in_flight(delta: int) -> None:
    global _in_flight
    with _lock:
        _in_flight = max(0, _in_flight + delta)


def reset_metrics() -> None:
    global _in_flight
    with _lock:
        _request_counts.clear()
        _duration_sum.clear()
        _duration_count.clear()
        _in_flight = 0


def render_prometheus() -> str:
    lines: list[str] = []
    with _lock:
        in_flight = _in_flight
        counts = dict(_request_counts)
        dur_sum = dict(_duration_sum)
        dur_count = dict(_duration_count)

    lines.append("# HELP helpx_http_requests_in_flight Requests currently being processed.")
    lines.append("# TYPE helpx_http_requests_in_flight gauge")
    lines.append(f"helpx_http_requests_in_flight {in_flight}")
    lines.append("# HELP helpx_http_requests_total Total HTTP requests processed.")
    lines.append("# TYPE helpx_http_requests_total counter")
    for (method, path, status), value in sorted(counts.items()):
        lines.append(
            f'helpx_http_requests_total{{method="{_escape(method)}",path="{_escape(path)}",status="{status}"}} {value}'
        )
    lines.append("# HELP helpx_http_request_duration_seconds_sum Sum of request durations.")
    lines.append("# TYPE helpx_http_request_duration_seconds_sum counter")
    for (method, path), value in sorted(dur_sum.items()):
        lines.append(
            f'helpx_http_request_duration_seconds_sum{{method="{_escape(method)}",path="{_escape(path)}"}} {value:.6f}'
        )
    lines.append("# HELP helpx_http_request_duration_seconds_count Count of timed requests.")
    lines.append("# TYPE helpx_http_request_duration_seconds_count counter")
    for (method, path), value in sorted(dur_count.items()):
        lines.append(
            f'helpx_http_request_duration_seconds_count{{method="{_escape(method)}",path="{_escape(path)}"}} {value}'
        )
    return "\n".join(lines) + "\n"
