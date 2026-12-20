"""Request rate limit per user. In memory, so per server: Step 6 adds AWS WAF in front for
per-IP limits across servers. The expensive part, starting runs, has database quotas instead."""
import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, per_minute: int, clock=time.monotonic):
        self.per_minute = per_minute
        self.clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def retry_after(self, key: str) -> int:
        """0 and the request is counted, or seconds to wait (sliding one-minute window)."""
        now = self.clock()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - 60:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return int(hits[0] + 60 - now) + 1
            hits.append(now)
            return 0
