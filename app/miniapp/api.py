from typing import Any

from aiohttp import web

from ..config import Settings
from ..core.security import is_chief_role
from ..formatting import stat_display_label
from ..models import Administrator, Product
from .auth import TelegramWebAppUser


CHIEF_ADMINISTRATOR_ROLE = "главный администратор"
MAX_PROFILE_TEXT_LENGTH = 128
SERVER_NUMBER = 92


def _profile_text(value: str) -> str:
    return str(value).strip()[:MAX_PROFILE_TEXT_LENGTH]


def _is_chief_administrator(position: str) -> bool:
    return is_chief_role(position)


def serialize_admin(admin: Administrator, *, include_stats: bool) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": admin.row_number,
        "nickname": _profile_text(admin.nickname),
        "position": _profile_text(admin.position),
        "adminLevel": _profile_text(admin.admin_level),
        "appointedAt": _profile_text(admin.appointed_at),
        "points": admin.points,
        "telegramUsername": _profile_text(admin.telegram_username).lstrip("@"),
    }
    if include_stats:
        result["stats"] = [
            {
                "key": _profile_text(key),
                "label": _profile_text(stat_display_label(key)),
                "value": _profile_text(value),
            }
            for key, value in admin.stats.items()
            if str(value).strip()
        ]
    return result


def serialize_product(product: Product) -> dict[str, Any]:
    return {
        "id": _profile_text(product.product_id),
        "name": _profile_text(product.name),
        "description": str(product.description).strip()[:1000],
        "price": product.price_points,
        "stock": product.stock,
    }


def serialize_notification(notification) -> dict[str, Any]:
    return {
        "id": int(notification["id"]),
        "kind": _profile_text(notification["kind"]),
        "title": _profile_text(notification["title"]),
        "message": str(notification["message_text"]).strip()[:3000],
        "entityType": notification["entity_type"],
        "entityId": notification["entity_id"],
        "createdAt": notification["created_at"],
        "isRead": notification["read_at"] is not None,
    }


def build_bootstrap_payload(
    admin: Administrator,
    telegram_user: TelegramWebAppUser,
    settings: Settings,
    *,
    admins: list[Administrator] | None = None,
    products: list[Product] | None = None,
    notifications: list[Any] | None = None,
) -> dict[str, Any]:
    leadership_roles = {role.casefold() for role in settings.leadership_roles}
    normalized_position = admin.position.strip().casefold()
    is_chief = _is_chief_administrator(admin.position)
    is_leadership = normalized_position in leadership_roles or is_chief
    telegram_name = " ".join(
        part for part in (telegram_user.first_name, telegram_user.last_name) if part
    ).strip()

    return {
        "data": {
            "user": {
                "telegramId": telegram_user.id,
                "displayName": _profile_text(admin.nickname),
                "telegramName": telegram_name,
                "position": _profile_text(admin.position),
                "adminLevel": _profile_text(admin.admin_level),
                "points": admin.points,
                "isLeadership": is_leadership,
                "avatarUrl": telegram_user.photo_url,
            },
            "permissions": {
                "canViewLeadership": is_leadership,
                "canCheckOthers": is_leadership,
                "canBroadcast": is_leadership,
                "canChangePosition": is_chief,
            },
            "statistics": serialize_admin(admin, include_stats=True),
            "staff": [
                serialize_admin(item, include_stats=is_leadership)
                for item in (admins or [])
                if item.is_active
            ],
            "products": [
                serialize_product(product)
                for product in (products or [])
                if product.is_active and (product.stock is None or product.stock > 0)
            ],
            "staffPositions": list(settings.allowed_staff_positions)
            if is_chief
            else [],
            "notifications": [serialize_notification(item) for item in (notifications or [])],
            "unreadNotificationCount": sum(1 for item in (notifications or []) if item["read_at"] is None),
            "server": {"number": SERVER_NUMBER, "dataUpdatedAt": None},
        }
    }


def api_error(code: str, message: str, *, status: int) -> web.Response:
    return web.json_response(
        {"error": {"code": code, "message": message}},
        status=status,
    )
