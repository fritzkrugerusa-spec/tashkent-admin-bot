import pytest

from app.models import Administrator
from app.services.sheets import SheetsService


@pytest.mark.asyncio
async def test_admin_rows_are_cached_between_button_clicks(monkeypatch):
    service = SheetsService("unused.json", "sheet-id", "Администрация", "Магазин")
    expected = Administrator(2, 123, "Test_Admin", "Администратор", "3", "01.01.2026", 5, {})
    calls = 0

    def fake_load():
        nonlocal calls
        calls += 1
        return [expected]

    monkeypatch.setattr(service, "_admins_sync", fake_load)

    assert await service.find_by_telegram_id(123) == expected
    assert await service.find_by_telegram_id(123) == expected
    assert calls == 1


@pytest.mark.asyncio
async def test_force_refresh_bypasses_admin_cache(monkeypatch):
    service = SheetsService("unused.json", "sheet-id", "Администрация", "Магазин")
    calls = 0

    def fake_load():
        nonlocal calls
        calls += 1
        return []

    monkeypatch.setattr(service, "_admins_sync", fake_load)
    await service.list_admins()
    await service.list_admins(force_refresh=True)
    assert calls == 2


@pytest.mark.asyncio
async def test_sheets_diagnostics_report_measured_reads_without_secrets(monkeypatch):
    service = SheetsService("secret-file.json", "private-sheet-id", "Администрация", "Магазин")
    monkeypatch.setattr(service, "_admins_sync", lambda: [])

    await service.list_admins()
    diagnostics = service.diagnostics()

    assert diagnostics["status"] == "AVAILABLE"
    assert diagnostics["requests_total"] == 1
    assert diagnostics["errors_total"] == 0
    assert diagnostics["last_success_at"] is not None
    assert "private-sheet-id" not in repr(diagnostics)
    assert "secret-file.json" not in repr(diagnostics)


@pytest.mark.asyncio
async def test_sheets_diagnostics_record_safe_error_type(monkeypatch):
    service = SheetsService("unused.json", "sheet-id", "Администрация", "Магазин")

    def fail():
        raise RuntimeError("credential path must never be exposed")

    monkeypatch.setattr(service, "_admins_sync", fail)
    with pytest.raises(RuntimeError):
        await service.list_admins(force_refresh=True)

    diagnostics = service.diagnostics()
    assert diagnostics["status"] == "DEGRADED"
    assert diagnostics["errors_total"] == 1
    assert diagnostics["last_error_type"] == "RuntimeError"
    assert "credential path" not in repr(diagnostics)
