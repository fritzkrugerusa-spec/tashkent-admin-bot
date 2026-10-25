from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
import time
from typing import Any, Awaitable, Callable


@dataclass
class BotTelemetry:
    max_users: int = 10_000
    clock: Callable[[], float] = time.monotonic
    updates_total: int = 0
    commands_total: int = 0
    handler_errors_total: int = 0
    processing_seconds_total: float = 0.0
    _users: OrderedDict[int, None] = field(default_factory=OrderedDict)

    def observe(self, event: Any, duration_seconds: float, *, failed: bool) -> None:
        self.updates_total += 1
        self.processing_seconds_total += max(0.0, duration_seconds)
        if failed:
            self.handler_errors_total += 1
        text = getattr(event, "text", None)
        if isinstance(text, str) and text.lstrip().startswith("/"):
            self.commands_total += 1
        user = getattr(event, "from_user", None)
        user_id = getattr(user, "id", None)
        if isinstance(user_id, int) and user_id > 0:
            self._users.pop(user_id, None)
            self._users[user_id] = None
            while len(self._users) > max(1, self.max_users):
                self._users.popitem(last=False)

    def snapshot(self) -> dict[str, int | float | str]:
        average = self.processing_seconds_total / self.updates_total if self.updates_total else 0.0
        return {
            "status": "AVAILABLE",
            "updates_total": self.updates_total,
            "commands_total": self.commands_total,
            "handler_errors_total": self.handler_errors_total,
            "active_users": len(self._users),
            "average_processing_ms": round(average * 1000, 2),
            "scope": "current process; bounded counters reset on restart",
        }


class TelemetryMiddleware:
    def __init__(self, telemetry: BotTelemetry):
        self.telemetry = telemetry

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        started = self.telemetry.clock()
        failed = False
        try:
            return await handler(event, data)
        except Exception:
            failed = True
            raise
        finally:
            self.telemetry.observe(event, self.telemetry.clock() - started, failed=failed)
