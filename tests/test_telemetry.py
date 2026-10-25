import pytest

from app.core.telemetry import BotTelemetry, TelemetryMiddleware


class User:
    id = 101


class Event:
    from_user = User()


@pytest.mark.asyncio
async def test_bot_telemetry_counts_success_failure_and_bounds_users():
    ticks = iter((10.0, 10.01, 10.02, 10.04))
    telemetry = BotTelemetry(max_users=2, clock=lambda: next(ticks))
    middleware = TelemetryMiddleware(telemetry)

    async def success(_event, _data):
        return "ok"

    assert await middleware(success, Event(), {}) == "ok"
    async def failure(_event, _data):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await middleware(failure, Event(), {})

    snapshot = telemetry.snapshot()
    assert snapshot["updates_total"] == 2
    assert snapshot["handler_errors_total"] == 1
    assert snapshot["active_users"] == 1
    assert snapshot["average_processing_ms"] == 15.0
    assert "boom" not in str(snapshot)
