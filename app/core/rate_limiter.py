"""In-memory rate limiter. Swap for Redis-based in production."""

import time
from collections import defaultdict


class RateLimiter:
    def __init__(self, max_req: int = 10, window: int = 60):
        self.max_req = max_req
        self.window = window
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str) -> bool:
        now = time.time()
        self._hits[key] = [t for t in self._hits[key] if now - t < self.window]
        if len(self._hits[key]) >= self.max_req:
            return False
        self._hits[key].append(now)
        return True
