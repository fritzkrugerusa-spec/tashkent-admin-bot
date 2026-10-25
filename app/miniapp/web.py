import asyncio
import json
import logging
import re
import time
from collections import defaultdict, deque
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl
from datetime import datetime
from html import escape

from aiohttp import web

from ..config import Settings
from ..keyboards import fulfill_purchase_button, grant_button
from .api import _is_chief_administrator, api_error, build_bootstrap_payload
from .auth import MiniAppAuthError, validate_init_data


logger = logging.getLogger(__name__)
STATIC_ROOT = Path(__file__).with_name("static")
MAX_BOOTSTRAP_BODY_BYTES = 2048
MINIAPP_CSP = (
    "default-src 'self'; "
    "script-src 'self' https://telegram.org; "
    "style-src 'self'; img-src 'self' data: https:; connect-src 'self'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors https://web.telegram.org https://*.telegram.org"
)


class BootstrapRateLimiter:
    def __init__(
        self,
        limit: int = 20,
        window_seconds: int = 60,
        *,
        clock: Callable[[], int | float] = time.monotonic,
    ) -> None:
        self.limit = max(1, limit)
        self.window_seconds = max(1, window_seconds)
        self.clock = clock
        self._requests: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_key: str) -> bool:
        now = float(self.clock())
        requests = self._requests[client_key]
        cutoff = now - self.window_seconds
        while requests and requests[0] <= cutoff:
            requests.popleft()
        if len(requests) >= self.limit:
            return False
        requests.append(now)
        return True


def _authorization_payload(request: web.Request) -> str:
    scheme, separator, payload = request.headers.get("Authorization", "").partition(" ")
    if not separator or scheme.casefold() != "tma" or not payload.strip():
        raise MiniAppAuthError("missing_authorization_header")
    return payload.strip()


def _safe_auth_diagnostics(raw_init_data: str) -> dict[str, int | bool]:
    try:
        fields = {key for key, _value in parse_qsl(raw_init_data, keep_blank_values=True)}
    except ValueError:
        fields = set()
    return {
        "payload_bytes": len(raw_init_data.encode("utf-8")),
        "has_auth_date": "auth_date" in fields,
        "has_user": "user" in fields,
        "has_hash": "hash" in fields,
        "has_signature": "signature" in fields,
    }


async def _read_empty_json(request: web.Request) -> bool:
    body = await _read_json_object(request)
    return body is not None and not body


async def _read_json_object(request: web.Request) -> dict[str, Any] | None:
    try:
        if request.content_type != "application/json":
            return None
        if request.content_length is not None and request.content_length > MAX_BOOTSTRAP_BODY_BYTES:
            return None
        raw_body = await request.content.read(MAX_BOOTSTRAP_BODY_BYTES + 1)
        if len(raw_body) > MAX_BOOTSTRAP_BODY_BYTES:
            return None
        body = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return body if isinstance(body, dict) else None


def setup_miniapp_routes(
    application: web.Application,
    settings: Settings,
    sheets: Any,
    *,
    db: Any = None,
    bot: Any = None,
    clock: Callable[[], int | float] = time.time,
    rate_limiter: BootstrapRateLimiter | None = None,
) -> None:
    if not settings.mini_app_is_configured:
        return

    limiter = rate_limiter or BootstrapRateLimiter()

    async def authenticated_admin(request: web.Request):
        raw_init_data = ""
        try:
            raw_init_data = _authorization_payload(request)
            telegram_user = validate_init_data(
                raw_init_data,
                bot_token=settings.bot_token,
                max_age_seconds=settings.mini_app_auth_max_age_seconds,
                now=int(clock()),
            )
        except MiniAppAuthError as error:
            diagnostics = _safe_auth_diagnostics(raw_init_data)
            logger.warning(
                "Mini App auth rejected: reason=%s payload_bytes=%s "
                "has_auth_date=%s has_user=%s has_hash=%s has_signature=%s",
                error.reason,
                diagnostics["payload_bytes"], diagnostics["has_auth_date"],
                diagnostics["has_user"], diagnostics["has_hash"], diagnostics["has_signature"],
            )
            status = 429 if not limiter.allow(f"ip:{request.remote or 'unknown'}") else 401
            code = "RATE_LIMITED" if status == 429 else "INVALID_TELEGRAM_AUTH"
            message = "Слишком много запросов. Подождите немного и повторите." if status == 429 else "Не удалось подтвердить авторизацию Telegram."
            return None, None, api_error(code, message, status=status)
        if not limiter.allow(f"telegram:{telegram_user.id}"):
            return None, None, api_error("RATE_LIMITED", "Слишком много запросов. Подождите немного и повторите.", status=429)
        try:
            admin = await sheets.find_by_telegram_id(telegram_user.id, force_refresh=True)
        except Exception:
            logger.exception("Источник данных Mini App временно недоступен")
            return None, None, api_error("DATA_SOURCE_UNAVAILABLE", "Данные администрации временно недоступны. Попробуйте позже.", status=503)
        if admin is None:
            return telegram_user, None, api_error("ACCESS_DENIED", "Доступ разрешён только действующей администрации.", status=403)
        return telegram_user, admin, None

    @web.middleware
    async def miniapp_security_headers(request: web.Request, handler: Any) -> web.StreamResponse:
        response = await handler(request)
        if request.path == "/app" or request.path.startswith("/app/") or request.path.startswith("/api/miniapp/"):
            response.headers["Content-Security-Policy"] = MINIAPP_CSP
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            if request.path.startswith("/api/miniapp/"):
                response.headers["Cache-Control"] = "no-store"
        return response

    application.middlewares.append(miniapp_security_headers)

    async def bootstrap(request: web.Request) -> web.Response:
        telegram_user, admin, auth_error = await authenticated_admin(request)
        if auth_error is not None:
            return auth_error

        if not await _read_empty_json(request):
            return api_error(
                "INVALID_REQUEST",
                "Запрос имеет неверный формат.",
                status=400,
            )

        try:
            admins, products = await asyncio.gather(
                sheets.list_admins(),
                sheets.list_products(),
            )
            notifications = await db.list_notifications(telegram_user.id) if db is not None else []
            return web.json_response(
                build_bootstrap_payload(
                    admin,
                    telegram_user,
                    settings,
                    admins=admins,
                    products=products,
                    notifications=notifications,
                )
            )
        except Exception:
            logger.exception("Неожиданная ошибка формирования ответа Mini App")
            return api_error(
                "INTERNAL_ERROR",
                "Не удалось обработать запрос. Попробуйте позже.",
                status=500,
            )

    async def create_report(request: web.Request) -> web.Response:
        telegram_user, admin, auth_error = await authenticated_admin(request)
        if auth_error is not None:
            return auth_error
        body = await _read_json_object(request)
        values = [body.get(key) if body else None for key in ("adminsOnline", "helpersOnline", "leadersOnline")]
        if any(isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10000 for value in values):
            return api_error("VALIDATION_ERROR", "Укажите корректные количества от 0 до 10 000.", status=422)
        if db is None or bot is None:
            return api_error("SERVICE_UNAVAILABLE", "Отправка отчётов временно недоступна.", status=503)
        admins_online, helpers_online, leaders_online = values
        try:
            report_id, retry_after = await db.create_report_with_cooldown(
                telegram_user.id,
                admin.nickname,
                admins_online,
                helpers_online,
                leaders_online,
                1800,
            )
            if report_id is None:
                minutes = max(1, (retry_after + 59) // 60)
                return api_error(
                    "REPORT_COOLDOWN",
                    f"Следующий отчёт можно отправить через {minutes} мин.",
                    status=429,
                )
            text = (
                "<b>Отчёт о ситуации на сервере №92</b>\n\n"
                f"Отправил: <code>{escape(admin.nickname)}</code>\n"
                f"Администраторов онлайн: <b>{admins_online}</b>\n"
                f"Хелперов онлайн: <b>{helpers_online}</b>\n"
                f"Лидеров онлайн: <b>{leaders_online}</b>\n"
                f"Время отчёта: <b>{datetime.now().astimezone():%d.%m.%Y %H:%M}</b>\n\n"
                "<i>Ожидает проверки руководством.</i>"
            )
            sent = await bot.send_message(
                settings.report_chat_id, text, message_thread_id=settings.report_thread_id,
                reply_markup=grant_button(report_id), parse_mode="HTML",
            )
            await db.set_report_message(report_id, sent.message_id)
            try:
                await db.create_notification(
                    telegram_user.id,
                    "report",
                    "Отчёт принят",
                    f"Отчёт №{report_id} отправлен руководству и ожидает проверки.",
                    entity_type="report",
                    entity_id=report_id,
                )
            except Exception:
                logger.exception("Не удалось создать уведомление об отчёте: report_id=%s", report_id)
            return web.json_response({"data": {"reportId": report_id, "status": "PENDING_REVIEW"}}, status=201)
        except Exception:
            logger.exception("Не удалось отправить отчёт Mini App")
            return api_error("REPORT_SEND_FAILED", "Не удалось отправить отчёт. Повторите попытку через минуту.", status=503)

    async def create_purchase(request: web.Request) -> web.Response:
        telegram_user, admin, auth_error = await authenticated_admin(request)
        if auth_error is not None:
            return auth_error
        body = await _read_json_object(request)
        product_id = str((body or {}).get("productId") or "").strip()
        operation_key = str((body or {}).get("operationKey") or "").strip()
        if not product_id or len(product_id) > 128 or not re.fullmatch(r"[A-Za-z0-9:_-]{8,128}", operation_key):
            return api_error("VALIDATION_ERROR", "Некорректные данные покупки.", status=422)
        if db is None or bot is None:
            return api_error("SERVICE_UNAVAILABLE", "Магазин временно недоступен.", status=503)
        products = await sheets.list_products(force_refresh=True)
        product = next((item for item in products if item.product_id == product_id and item.is_active and (item.stock is None or item.stock > 0)), None)
        if product is None:
            return api_error("PRODUCT_UNAVAILABLE", "Товар больше недоступен.", status=404)
        if admin.points < product.price_points:
            return api_error("INSUFFICIENT_POINTS", "Недостаточно админ-баллов.", status=409)
        try:
            recorded = await db.record_purchase(
                telegram_user.id,
                product.product_id,
                product.price_points,
                operation_key,
            )
        except Exception:
            logger.exception("Не удалось сохранить покупку Mini App")
            return api_error(
                "DATA_WRITE_FAILED",
                "Не удалось сохранить покупку. Баллы не списаны — повторите позже.",
                status=503,
            )
        if not recorded:
            return api_error("DUPLICATE_OPERATION", "Эта покупка уже была обработана.", status=409)
        purchase = await db.get_purchase_by_operation_key(operation_key)
        if purchase is None:
            await db.cancel_purchase(operation_key)
            return api_error("DATA_WRITE_FAILED", "Не удалось получить номер покупки. Баллы не списаны.", status=503)
        try:
            balance = await sheets.spend_points(telegram_user.id, product.price_points)
            if balance is None:
                await db.cancel_purchase(operation_key)
                return api_error("INSUFFICIENT_POINTS", "Баланс изменился. Обновите магазин.", status=409)
            report = (
                "<b>Новая покупка в магазине</b>\n\n"
                f"Администратор: <b>{escape(admin.nickname)}</b>\n"
                f"Telegram ID: <code>{telegram_user.id}</code>\n\n"
                f"Товар: <b>{escape(product.name)}</b>\n"
                f"Стоимость: <b>{product.price_points}</b> админ-баллов\n"
                f"Остаток баллов: <b>{balance}</b>\n\n"
                "<b>Руководству:</b> выдайте товар администратору."
            )
            await bot.send_message(
                settings.report_chat_id,
                report,
                message_thread_id=settings.purchase_thread_id,
                reply_markup=fulfill_purchase_button(int(purchase["id"])),
                parse_mode="HTML",
            )
            try:
                await db.create_notification(
                    telegram_user.id,
                    "purchase",
                    "Покупка оформлена",
                    f"«{product.name}»: списано {product.price_points} АБ. Заявка ожидает выдачи руководством.",
                    entity_type="purchase",
                )
            except Exception:
                logger.exception("Не удалось создать уведомление о покупке: product_id=%s", product.product_id)
            return web.json_response({"data": {"productId": product.product_id, "productName": product.name, "spent": product.price_points, "balance": balance, "status": "PENDING_FULFILLMENT"}}, status=201)
        except Exception:
            logger.exception("Не удалось оформить покупку Mini App")
            try:
                await sheets.add_points(admin, product.price_points)
                await db.cancel_purchase(operation_key)
            except Exception:
                logger.exception("Не удалось откатить покупку Mini App")
            return api_error("PURCHASE_FAILED", "Покупка не оформлена. Баллы возвращены.", status=503)

    async def create_broadcast(request: web.Request) -> web.Response:
        telegram_user, admin, auth_error = await authenticated_admin(request)
        if auth_error is not None:
            return auth_error
        if admin.position.casefold() not in {role.casefold() for role in settings.leadership_roles}:
            return api_error("LEADERSHIP_REQUIRED", "Раздел доступен только руководству.", status=403)
        body = await _read_json_object(request)
        message = str((body or {}).get("message") or "").strip()
        operation_key = str((body or {}).get("operationKey") or "").strip()
        if not 5 <= len(message) <= 3000 or not re.fullmatch(r"[A-Za-z0-9:_-]{8,128}", operation_key):
            return api_error("VALIDATION_ERROR", "Сообщение должно содержать от 5 до 3000 символов.", status=422)
        if db is None:
            return api_error("SERVICE_UNAVAILABLE", "Рассылка временно недоступна.", status=503)
        admins = await sheets.list_admins(force_refresh=True)
        recipients = list({item.telegram_id: item.nickname for item in admins if item.is_active and item.telegram_id and item.telegram_id > 0}.items())
        if not recipients:
            return api_error("NO_RECIPIENTS", "Активные сотрудники с Telegram ID не найдены.", status=409)
        try:
            broadcast_id = await db.create_broadcast(
                operation_key,
                telegram_user.id,
                admin.nickname,
                message,
            )
        except Exception:
            logger.exception("Не удалось сохранить вызов администрации Mini App")
            return api_error(
                "DATA_WRITE_FAILED",
                "Не удалось подготовить вызов. Повторите попытку через минуту.",
                status=503,
            )
        if broadcast_id is None:
            return api_error("DUPLICATE_OPERATION", "Этот вызов уже был отправлен.", status=409)
        try:
            await db.add_broadcast_recipients(broadcast_id, recipients)
            if not await db.claim_broadcast(broadcast_id):
                return api_error("DUPLICATE_OPERATION", "Этот вызов уже обрабатывается.", status=409)
        except Exception:
            logger.exception("Не удалось подготовить получателей вызова Mini App: broadcast_id=%s", broadcast_id)
            return api_error(
                "DATA_WRITE_FAILED",
                "Не удалось подготовить получателей вызова. Повторите позже.",
                status=503,
            )
        try:
            await db.create_notifications(
                recipients,
                "broadcast",
                "Вызов администрации",
                f"{message}\n\nОтправитель: {admin.nickname}",
                entity_type="broadcast",
                entity_id=broadcast_id,
            )
            for recipient_id, _nickname in recipients:
                await db.set_broadcast_recipient_status(broadcast_id, recipient_id, "sent", None)
        except Exception:
            logger.exception("Не удалось создать уведомления вызова: broadcast_id=%s", broadcast_id)
            return api_error("DATA_WRITE_FAILED", "Не удалось доставить вызов в центр уведомлений.", status=503)
        try:
            summary = await db.complete_broadcast(broadcast_id)
        except Exception:
            logger.exception("Не удалось завершить вызов Mini App: broadcast_id=%s", broadcast_id)
            return api_error(
                "DATA_WRITE_FAILED",
                "Вызов отправлен, но не удалось сохранить итог. Проверьте результаты позже.",
                status=503,
            )
        return web.json_response({"data": {
            "broadcastId": broadcast_id,
            "recipientCount": summary["recipient_count"],
            "successCount": summary["success_count"],
            "failedCount": summary["failed_count"],
            "skippedCount": summary["skipped_count"],
        }}, status=201)

    async def change_position(request: web.Request) -> web.Response:
        telegram_user, admin, auth_error = await authenticated_admin(request)
        if auth_error is not None:
            return auth_error
        if not _is_chief_administrator(admin.position):
            return api_error("CHIEF_REQUIRED", "Изменять должности может только главный администратор.", status=403)
        body = await _read_json_object(request)
        staff_id = (body or {}).get("staffId")
        new_position = str((body or {}).get("newPosition") or "").strip()
        reason = str((body or {}).get("reason") or "").strip()
        operation_key = str((body or {}).get("operationKey") or "").strip()
        if (
            isinstance(staff_id, bool) or not isinstance(staff_id, int) or staff_id < 2
            or new_position not in settings.allowed_staff_positions
            or not 5 <= len(reason) <= 500
            or not re.fullmatch(r"[A-Za-z0-9:_-]{8,128}", operation_key)
        ):
            return api_error("VALIDATION_ERROR", "Проверьте сотрудника, должность и причину.", status=422)
        if db is None or bot is None:
            return api_error("SERVICE_UNAVAILABLE", "Изменение должности временно недоступно.", status=503)
        target = await sheets.find_by_row_number(staff_id, force_refresh=True)
        if target is None:
            return api_error("STAFF_NOT_FOUND", "Сотрудник не найден.", status=404)
        if target.telegram_id == telegram_user.id:
            return api_error("SELF_CHANGE_FORBIDDEN", "Нельзя изменить собственную должность.", status=409)
        try:
            action_id = await db.create_staff_action(
                operation_key=operation_key,
                target_user_id=target.telegram_id,
                target_nickname=target.nickname,
                old_position=target.position,
                new_position=new_position,
                reason=reason,
                actor_user_id=telegram_user.id,
                actor_nickname=admin.nickname,
            )
        except Exception:
            logger.exception("Не удалось сохранить изменение должности Mini App")
            return api_error(
                "DATA_WRITE_FAILED",
                "Не удалось сохранить изменение. Должность не изменена.",
                status=503,
            )
        if action_id is None:
            return api_error("DUPLICATE_OPERATION", "Это изменение уже обработано.", status=409)
        try:
            updated = await sheets.update_position(target.row_number, target.nickname, target.position, new_position)
            if updated is None:
                await db.finish_staff_action(action_id, "failed", error_text="stale staff data")
                return api_error("STALE_DATA", "Данные сотрудника изменились. Обновите состав.", status=409)
            notification_status = "not_available"
            if updated.telegram_id:
                try:
                    await db.create_notification(
                        updated.telegram_id,
                        "position",
                        "Должность изменена",
                        f"{target.position} → {new_position}. Причина: {reason}. Решение: {admin.nickname}.",
                        entity_type="staff_action",
                        entity_id=action_id,
                    )
                    notification_status = "created"
                except Exception:
                    notification_status = "failed"
            await db.finish_staff_action(action_id, "success", notification_status=notification_status)
            return web.json_response({"data": {
                "actionId": action_id,
                "nickname": updated.nickname,
                "oldPosition": target.position,
                "newPosition": updated.position,
                "notificationStatus": notification_status,
            }})
        except Exception as error:
            logger.exception("Не удалось изменить должность через Mini App")
            await db.finish_staff_action(action_id, "failed", error_text=type(error).__name__)
            return api_error("POSITION_CHANGE_FAILED", "Не удалось изменить должность.", status=503)

    async def read_notification(request: web.Request) -> web.Response:
        telegram_user, _admin, auth_error = await authenticated_admin(request)
        if auth_error is not None:
            return auth_error
        try:
            notification_id = int(request.match_info["notification_id"])
        except (TypeError, ValueError):
            return api_error("VALIDATION_ERROR", "Некорректное уведомление.", status=422)
        if db is None:
            return api_error("SERVICE_UNAVAILABLE", "Уведомления временно недоступны.", status=503)
        notification = await db.mark_notification_read(notification_id, telegram_user.id)
        if notification is None:
            return api_error("NOTIFICATION_NOT_FOUND", "Уведомление не найдено.", status=404)
        acknowledged = False
        if notification["entity_type"] == "broadcast" and notification["entity_id"]:
            acknowledged = await db.acknowledge_broadcast(int(notification["entity_id"]), telegram_user.id)
        return web.json_response({"data": {"notificationId": notification_id, "isRead": True, "acknowledged": acknowledged}})

    async def app_shell(_request: web.Request) -> web.FileResponse:
        return web.FileResponse(STATIC_ROOT / "index.html")

    async def static_asset(request: web.Request) -> web.FileResponse:
        asset_name = request.match_info["asset"]
        allowed_assets = {"app.css", "app-v2.js", "icons.svg"}
        if asset_name not in allowed_assets:
            raise web.HTTPNotFound()
        return web.FileResponse(STATIC_ROOT / asset_name)

    application.router.add_get("/app", app_shell)
    application.router.add_get("/app/assets/{asset}", static_asset)
    application.router.add_post("/api/miniapp/bootstrap", bootstrap)
    application.router.add_post("/api/miniapp/reports", create_report)
    application.router.add_post("/api/miniapp/purchases", create_purchase)
    application.router.add_post("/api/miniapp/leadership/broadcasts", create_broadcast)
    application.router.add_post("/api/miniapp/leadership/positions", change_position)
    application.router.add_post("/api/miniapp/notifications/{notification_id}/read", read_notification)
