"""Static per-engine sliding-window rate limiter to respect free API tiers."""

from __future__ import annotations

import threading
import time
from collections import deque


class RateLimiter:
    """Thread-safe sliding-window rate limiter keyed by engine name."""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, engine: str, max_requests: int) -> tuple[bool, float]:
        """Check whether a request is allowed now.

        Returns (allowed, retry_after_seconds).
        """
        if max_requests <= 0:
            return True, 0.0

        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits.setdefault(engine, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(0.0, self.window_seconds - (now - bucket[0]))
                return False, retry_after
            bucket.append(now)
            return True, 0.0
