import pytest

from app.config import Settings
from app.handlers.common import current_leader
from app.models import Administrator


class FakeSheets:
    def __init__(self, admin):
        self.admin = admin
        self.force_refresh = None

    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        self.force_refresh = force_refresh
        return self.admin if self.admin and self.admin.telegram_id == telegram_id else None


def make_admin(position):
    return Administrator(2, 101, "Test_Admin", position, "5", "01.01.2026", 0, {})


@pytest.mark.asyncio
async def test_current_leader_uses_configured_roles_and_fresh_sheet_data():
    sheets = FakeSheets(make_admin("Руководитель"))
    settings = Settings.model_construct(administration_roles="Руководитель,Заместитель")

    result = await current_leader(101, sheets, settings)

    assert result.nickname == "Test_Admin"
    assert sheets.force_refresh is True


@pytest.mark.asyncio
async def test_current_leader_rejects_regular_admin():
    sheets = FakeSheets(make_admin("Администратор"))
    settings = Settings.model_construct(administration_roles="Руководитель")

    assert await current_leader(101, sheets, settings) is None
