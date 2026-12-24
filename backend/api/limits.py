"""Limits on requests (per IP address and per user) and on open streams. In memory: there is one
server. The expensive part, starting runs, has database quotas instead."""
import threading
import time
from collections import defaultdict, deque


MAX_KEYS = 10_000  # then idle ones are forgotten, so visitors can't fill the memory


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
            if len(self._hits) >= MAX_KEYS:
                self._hits = defaultdict(deque, {k: h for k, h in self._hits.items()
                                                 if h and h[-1] > now - 60})
            hits = self._hits[key]
            while hits and hits[0] <= now - 60:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return int(hits[0] + 60 - now) + 1
            hits.append(now)
            return 0


class StreamLimiter:
    """Progress streams one user may hold open at once: each polls the database until it ends."""

    def __init__(self, per_user: int):
        self.per_user = per_user
        self._open: dict[str, int] = {}
        self._lock = threading.Lock()

    def acquire(self, user: str) -> bool:
        with self._lock:
            if self._open.get(user, 0) >= self.per_user:
                return False
            self._open[user] = self._open.get(user, 0) + 1
            return True

    def release(self, user: str) -> None:
        with self._lock:
            self._open[user] -= 1
            if not self._open[user]:
                del self._open[user]
