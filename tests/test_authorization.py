import pytest

from app.config import Settings
from app.handlers.common import current_leader
from app.handlers.access import owner_dashboard_url_for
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


def test_owner_dashboard_link_is_only_created_for_configured_owner():
    settings = Settings.model_construct(
        mini_app_enabled=True,
        mini_app_url="https://example.com/app",
        enable_owner_dashboard=True,
        owner_telegram_ids="42, invalid, -7",
    )

    assert owner_dashboard_url_for(settings, 42) == "https://example.com/owner"
    assert owner_dashboard_url_for(settings, 43) is None


def test_owner_dashboard_link_is_hidden_when_dashboard_is_disabled():
    settings = Settings.model_construct(
        mini_app_enabled=True,
        mini_app_url="https://example.com/app",
        enable_owner_dashboard=False,
        owner_telegram_ids="42",
    )

    assert owner_dashboard_url_for(settings, 42) is None
