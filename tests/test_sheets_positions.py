import pytest

from app.models import Administrator
from app.services.sheets import SheetsService


def admin(position="Хелпер"):
    return Administrator(2, 101, "Test_Admin", position, "2", "01.01.2026", 0, {})


@pytest.mark.asyncio
async def test_update_position_checks_expected_value_and_clears_cache(monkeypatch):
    service = SheetsService("unused.json", "sheet-id", "Администрация", "Магазин")
    service._admins_cache = (admin(),)
    monkeypatch.setattr(service, "_admins_sync", lambda: [admin()])
    updates = []
    monkeypatch.setattr(
        service,
        "_update_position_sync",
        lambda current, new_position: updates.append((current.nickname, new_position)),
    )

    updated = await service.update_position(2, "Test_Admin", "Хелпер", "Администратор")

    assert updated is not None
    assert updated.position == "Администратор"
    assert updates == [("Test_Admin", "Администратор")]
    assert service._admins_cache is None


@pytest.mark.asyncio
async def test_update_position_rejects_stale_employee_card(monkeypatch):
    service = SheetsService("unused.json", "sheet-id", "Администрация", "Магазин")
    monkeypatch.setattr(service, "_admins_sync", lambda: [admin("Старший администратор")])
    monkeypatch.setattr(
        service,
        "_update_position_sync",
        lambda current, new_position: pytest.fail("Google Sheets must not be updated for stale data"),
    )

    result = await service.update_position(2, "Test_Admin", "Хелпер", "Администратор")

    assert result is None
