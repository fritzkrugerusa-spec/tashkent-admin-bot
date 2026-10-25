from app.config import Settings
from app.miniapp.api import build_bootstrap_payload, serialize_admin, serialize_product
from app.miniapp.auth import TelegramWebAppUser
from app.models import Administrator, Product


def settings_with_roles():
    return Settings.model_construct(
        administration_roles=(
            "Главный Администратор,Основной зам. главного администратора,"
            "Заместитель главного администратора"
        ),
        staff_positions="Администратор,Старший администратор,Главный Администратор",
    )


def administrator(position="Администратор", points=1280):
    return Administrator(
        row_number=4,
        telegram_id=6200000062,
        nickname="Alexey_Morozov",
        position=position,
        admin_level="3",
        appointed_at="23.09.2026",
        points=points,
        stats={"выговоры": "0/3", "неактивы": "1"},
        telegram_username="old_username",
        is_active=True,
    )


def telegram_user():
    return TelegramWebAppUser(
        id=6200000062,
        first_name="Алексей",
        last_name="Морозов",
        username="alex_morozov",
        language_code="ru",
    )


def test_regular_admin_bootstrap_contains_only_approved_contract():
    payload = build_bootstrap_payload(administrator(), telegram_user(), settings_with_roles())

    assert payload == {
        "data": {
            "user": {
                "telegramId": 6200000062,
                "displayName": "Alexey_Morozov",
                "telegramName": "Алексей Морозов",
                "position": "Администратор",
                "adminLevel": "3",
                "points": 1280,
                "isLeadership": False,
                    "avatarUrl": "",
            },
            "permissions": {
                "canViewLeadership": False,
                "canCheckOthers": False,
                "canBroadcast": False,
                "canChangePosition": False,
            },
            "statistics": {
                "id": 4,
                "nickname": "Alexey_Morozov",
                "position": "Администратор",
                "adminLevel": "3",
                "appointedAt": "23.09.2026",
                "points": 1280,
                "telegramUsername": "old_username",
                "stats": [
                    {"key": "выговоры", "label": "Выговоры", "value": "0/3"},
                    {"key": "неактивы", "label": "Неактивы", "value": "1"},
                ],
            },
            "staff": [],
            "products": [],
            "staffPositions": [],
            "notifications": [],
            "unreadNotificationCount": 0,
            "server": {"number": 92, "dataUpdatedAt": None},
        }
    }


def test_chief_role_allows_common_spelling_from_existing_sheet():
    chief = administrator()
    chief = chief.__class__(
        chief.row_number,
        chief.telegram_id,
        chief.nickname,
        "Главный Администатор",
        "5",
        chief.appointed_at,
        chief.points,
        chief.stats,
        chief.telegram_username,
        chief.is_active,
    )

    payload = build_bootstrap_payload(chief, telegram_user(), settings_with_roles())

    assert payload["data"]["permissions"]["canViewLeadership"] is True
    assert payload["data"]["permissions"]["canChangePosition"] is True
    assert payload["data"]["staffPositions"]
    assert "row_number" not in str(payload)


def test_admin_and_product_serializers_expose_only_existing_sheet_data():
    admin = administrator()
    product = Product("day_off", "Выходной", "Один день без нормы", 600, None, True)

    assert serialize_admin(admin, include_stats=True) == {
        "id": 4,
        "nickname": "Alexey_Morozov",
        "position": "Администратор",
        "adminLevel": "3",
        "appointedAt": "23.09.2026",
        "points": 1280,
        "telegramUsername": "old_username",
        "stats": [
            {"key": "выговоры", "label": "Выговоры", "value": "0/3"},
            {"key": "неактивы", "label": "Неактивы", "value": "1"},
        ],
    }
    assert serialize_product(product) == {
        "id": "day_off",
        "name": "Выходной",
        "description": "Один день без нормы",
        "price": 600,
        "stock": None,
    }


def test_leadership_permissions_come_from_settings_allowlist():
    payload = build_bootstrap_payload(
        administrator(position="Заместитель главного администратора"),
        telegram_user(),
        settings_with_roles(),
    )

    assert payload["data"]["user"]["isLeadership"] is True
    assert payload["data"]["permissions"] == {
        "canViewLeadership": True,
        "canCheckOthers": True,
        "canBroadcast": True,
        "canChangePosition": False,
    }


def test_only_chief_administrator_can_change_positions():
    payload = build_bootstrap_payload(
        administrator(position="Главный Администратор"),
        telegram_user(),
        settings_with_roles(),
    )

    assert payload["data"]["permissions"]["canChangePosition"] is True
