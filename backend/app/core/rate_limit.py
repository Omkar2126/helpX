"""In-process fixed-window rate limiting.

Buckets live in memory in the API process (no Redis or other shared store). That
means limits apply per API process: with several replicas behind a load
balancer each replica counts independently, so enforce global limits at the
ingress/proxy if you run more than one instance.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.errors import RateLimitError


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    reset_after: int


class _MemoryStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[int, float]] = {}
        self._last_sweep = time.monotonic()

    def incr(self, key: str, window_seconds: int) -> tuple[int, int]:
        now = time.monotonic()
        with self._lock:
            count, reset_at = self._buckets.get(key, (0, 0.0))
            if reset_at <= now:
                count, reset_at = 0, now + window_seconds
            count += 1
            self._buckets[key] = (count, reset_at)
            if now - self._last_sweep > 60:
                self._sweep(now)
            return count, max(1, int(reset_at - now))

    def _sweep(self, now: float) -> None:
        expired = [k for k, (_, reset_at) in self._buckets.items() if reset_at <= now]
        for key in expired:
            self._buckets.pop(key, None)
        self._last_sweep = now

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


_memory = _MemoryStore()


def reset_rate_limits() -> None:
    """Clear in-memory buckets (tests, or an operator-triggered reset)."""
    _memory.reset()


def check_rate_limit(key: str, *, limit: int, window_seconds: int) -> RateLimitResult:
    """Increment the counter for ``key`` and raise ``RateLimitError`` when over ``limit``."""
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return RateLimitResult(allowed=True, limit=limit, remaining=limit, reset_after=0)

    count, reset_after = _memory.incr(key, window_seconds)
    remaining = max(0, limit - count)
    if count > limit:
        raise RateLimitError(
            retry_after=reset_after,
            message=f"Too many requests. Please try again in {reset_after} seconds.",
        )
    return RateLimitResult(allowed=True, limit=limit, remaining=remaining, reset_after=reset_after)
