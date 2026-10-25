import pytest
from pydantic import ValidationError

from app.config import Settings


def build_settings(**overrides):
    values = {
        "bot_token": "123456789:test-token",
        "google_service_account_file": "service-account.json",
        "google_spreadsheet_id": "spreadsheet-id",
        "report_chat_id": -1001234567890,
        "report_thread_id": 10,
        "administration_roles": "Главный Администратор",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_staff_positions_are_normalized_and_deduplicated():
    settings = Settings.model_construct(
        staff_positions=" Хелпер,Администратор, Хелпер ,,Главный Администратор "
    )

    assert settings.allowed_staff_positions == (
        "Хелпер",
        "Администратор",
        "Главный Администратор",
    )


def test_leadership_roles_are_normalized():
    settings = Settings.model_construct(
        administration_roles=" Главный Администратор,Заместитель главного администратора "
    )

    assert settings.leadership_roles == frozenset(
        {"Главный Администратор", "Заместитель главного администратора"}
    )


def test_mini_app_is_disabled_by_default():
    settings = build_settings()

    assert settings.mini_app_enabled is False
    assert settings.mini_app_url == ""
    assert settings.mini_app_auth_max_age_seconds == 600


def test_enabled_mini_app_accepts_https_url():
    settings = build_settings(
        mini_app_enabled=True,
        mini_app_url="https://sso-bot-admin62-2.onrender.com/app",
    )

    assert settings.mini_app_is_configured is True


def test_enabled_mini_app_rejects_external_http_without_breaking_bot_settings():
    settings = build_settings(
        mini_app_enabled=True,
        mini_app_url="http://example.com/app",
    )

    assert settings.mini_app_is_configured is False


def test_enabled_mini_app_allows_loopback_http_for_local_testing():
    settings = build_settings(
        mini_app_enabled=True,
        mini_app_url="http://127.0.0.1:10000/app",
    )

    assert settings.mini_app_is_configured is True


@pytest.mark.parametrize("max_age", [59, 3601])
def test_mini_app_auth_max_age_is_bounded(max_age):
    with pytest.raises(ValidationError):
        build_settings(mini_app_auth_max_age_seconds=max_age)
