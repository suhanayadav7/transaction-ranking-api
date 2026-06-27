"""
Simple in-memory sliding-window rate limiter.

Limit: MAX_REQUESTS_PER_WINDOW transactions per user per WINDOW_SECONDS.
This is intentionally kept in-memory (not Redis) as the assignment targets
a single-process deployment. For multi-process or distributed deployments,
replace with a Redis-backed atomic counter.
"""

import asyncio
import time
from collections import defaultdict, deque

MAX_REQUESTS_PER_WINDOW = 20
WINDOW_SECONDS = 3600  # 1 hour


class RateLimiter:
    def __init__(self, max_requests: int = MAX_REQUESTS_PER_WINDOW, window: int = WINDOW_SECONDS):
        self._max = max_requests
        self._window = window
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, user_id: str) -> tuple[bool, int]:
        """
        Returns (allowed, remaining).
        Prunes expired timestamps and checks the count.
        """
        async with self._lock:
            now = time.monotonic()
            bucket = self._buckets[user_id]
            cutoff = now - self._window

            while bucket and bucket[0] < cutoff:
                bucket.popleft()

            if len(bucket) >= self._max:
                return False, 0

            bucket.append(now)
            return True, self._max - len(bucket)


rate_limiter = RateLimiter()
