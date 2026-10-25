from __future__ import annotations

from collections import deque
from collections.abc import Callable
import time


class BoundedRateLimiter:
    """Process-local sliding window with bounded client state."""

    def __init__(self, limit: int, window_seconds: int, *, max_clients: int = 10_000, clock: Callable[[], float] = time.monotonic):
        self.limit = max(1, limit)
        self.window = max(1, window_seconds)
        self.max_clients = max(1, max_clients)
        self.clock = clock
        self._clients: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        now = float(self.clock())
        cutoff = now - self.window
        if len(self._clients) >= self.max_clients and key not in self._clients:
            expired = [client for client, events in self._clients.items() if not events or events[-1] <= cutoff]
            for client in expired:
                self._clients.pop(client, None)
            if len(self._clients) >= self.max_clients:
                return False
        events = self._clients.setdefault(key, deque())
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= self.limit:
            return False
        events.append(now)
        return True
