import hashlib
import hmac
import json
from urllib.parse import urlencode

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from app.config import Settings
from app.miniapp.web import BootstrapRateLimiter, setup_miniapp_routes
from app.models import Administrator
from app.models import Product


BOT_TOKEN = "123456789:test-token"


def settings(*, enabled=True):
    return Settings.model_construct(
        bot_token=BOT_TOKEN,
        administration_roles="Главный Администратор,Заместитель главного администратора",
        mini_app_enabled=enabled,
        mini_app_url="https://example.com/app" if enabled else "",
        mini_app_auth_max_age_seconds=600,
        report_chat_id=-100123,
        report_thread_id=10,
        purchase_thread_id=11,
        report_points=1,
        staff_positions="Администратор,Старший администратор",
    )


def admin():
    return Administrator(
        2, 6200000062, "Alexey_Morozov", "Администратор", "3",
        "23.09.2026", 1280, {}, is_active=True,
    )


def leader_admin():
    return Administrator(
        2, 6200000062, "Ilya_Sokolov", "Главный Администратор", "6",
        "01.01.2026", 2100, {}, is_active=True,
    )


def signed_init_data(now):
    values = {
        "auth_date": str(now),
        "user": json.dumps(
            {"id": 6200000062, "first_name": "Алексей", "username": "alex"},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    }
    check_string = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


class FakeSheets:
    def __init__(self, result=None, error=None, products=None):
        self.result = result
        self.error = error
        self.products = products or []

    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        if self.error:
            raise self.error
        if self.result and self.result.telegram_id == telegram_id:
            return self.result
        return None

    async def list_admins(self, force_refresh=False):
        if self.error:
            raise self.error
        return [self.result] if self.result else []

    async def list_products(self, force_refresh=False):
        if self.error:
            raise self.error
        return self.products

    async def spend_points(self, telegram_id, amount):
        if not self.result or self.result.telegram_id != telegram_id or self.result.points < amount:
            return None
        self.result = Administrator(
            self.result.row_number, self.result.telegram_id, self.result.nickname,
            self.result.position, self.result.admin_level, self.result.appointed_at,
            self.result.points - amount, self.result.stats,
            self.result.telegram_username, self.result.is_active,
        )
        return self.result.points

    async def add_points(self, admin, amount):
        return admin.points + amount

    async def find_by_row_number(self, row_number, force_refresh=False):
        return self.result if self.result and self.result.row_number == row_number else None

    async def update_position(self, row_number, nickname, expected_position, new_position):
        if not self.result or self.result.row_number != row_number or self.result.position != expected_position:
            return None
        current = self.result
        self.result = Administrator(
            current.row_number, current.telegram_id, current.nickname, new_position,
            current.admin_level, current.appointed_at, current.points, current.stats,
            current.telegram_username, current.is_active,
        )
        return self.result


class FakeDb:
    def __init__(self):
        self.notifications = []

    async def create_report(self, user_id, nickname, admins, helpers, leaders):
        self.report = (user_id, nickname, admins, helpers, leaders)
        return 41

    async def create_report_with_cooldown(self, user_id, nickname, admins, helpers, leaders, cooldown_seconds=1800):
        return await self.create_report(user_id, nickname, admins, helpers, leaders), 0

    async def set_report_message(self, report_id, message_id):
        self.report_message = (report_id, message_id)

    async def record_purchase(self, user_id, product_id, price, operation_key):
        self.purchase = {"id": 71, "telegram_user_id": user_id, "product_id": product_id, "price_points": price}
        return True

    async def get_purchase_by_operation_key(self, operation_key):
        return getattr(self, "purchase", None)

    async def cancel_purchase(self, operation_key):
        self.cancelled_purchase = operation_key

    async def create_broadcast(self, operation_key, user_id, nickname, text):
        return 51

    async def add_broadcast_recipients(self, broadcast_id, recipients):
        self.recipients = recipients
        return len(recipients)

    async def claim_broadcast(self, broadcast_id):
        return True

    async def set_broadcast_recipient_status(self, *args):
        pass

    async def complete_broadcast(self, broadcast_id):
        return {"recipient_count": len(self.recipients), "success_count": len(self.recipients), "failed_count": 0, "skipped_count": 0}

    async def create_staff_action(self, **kwargs):
        self.staff_action = kwargs
        return 61

    async def finish_staff_action(self, action_id, status, **kwargs):
        self.staff_action_result = (action_id, status, kwargs)

    async def create_notification(self, user_id, kind, title, message, **kwargs):
        self.notifications.append((user_id, kind, title, message, kwargs))
        return len(self.notifications)

    async def create_notifications(self, recipients, kind, title, message, **kwargs):
        for user_id, _nickname in recipients:
            await self.create_notification(user_id, kind, title, message, **kwargs)
        return len(recipients)

    async def list_notifications(self, user_id, limit=50):
        return []

    async def mark_notification_read(self, notification_id, user_id):
        return None


class ReadOnlyDb(FakeDb):
    async def record_purchase(self, user_id, product_id, price, operation_key):
        raise RuntimeError("attempt to write a readonly database")

    async def create_broadcast(self, operation_key, user_id, nickname, text):
        raise RuntimeError("attempt to write a readonly database")

    async def create_staff_action(self, **kwargs):
        raise RuntimeError("attempt to write a readonly database")


class SentMessage:
    message_id = 77


class FakeBot:
    def __init__(self):
        self.messages = []

    async def send_message(self, *args, **kwargs):
        self.messages.append((args, kwargs))
        return SentMessage()


class BrokenProfileSheets:
    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        return object()


async def health(_request):
    return web.Response(text="OK")


async def client_for(*, sheets, enabled=True, now=1_800_000_000, rate_limit=20, db=None, bot=None):
    application = web.Application()
    application.router.add_get("/health", health)
    setup_miniapp_routes(
        application,
        settings(enabled=enabled),
        sheets,
        clock=lambda: now,
        rate_limiter=BootstrapRateLimiter(rate_limit, 60, clock=lambda: now),
        db=db,
        bot=bot,
    )
    client = TestClient(TestServer(application))
    await client.start_server()
    return client


async def test_report_endpoint_sends_existing_report_format_to_configured_topic():
    db = FakeDb()
    bot = FakeBot()
    client = await client_for(sheets=FakeSheets(admin()), db=db, bot=bot)
    try:
        response = await client.post(
            "/api/miniapp/reports",
            json={"adminsOnline": 8, "helpersOnline": 3, "leadersOnline": 2},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 201
        assert (await response.json())["data"]["reportId"] == 41
        assert db.report[2:] == (8, 3, 2)
        assert bot.messages[0][1]["message_thread_id"] == 10
    finally:
        await client.close()


async def test_report_endpoint_enforces_thirty_minute_cooldown():
    class CooldownDb(FakeDb):
        async def create_report_with_cooldown(self, *args, **kwargs):
            return None, 901

    bot = FakeBot()
    client = await client_for(sheets=FakeSheets(admin()), db=CooldownDb(), bot=bot)
    try:
        response = await client.post(
            "/api/miniapp/reports",
            json={"adminsOnline": 8, "helpersOnline": 3, "leadersOnline": 2},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 429
        assert (await response.json())["error"] == {
            "code": "REPORT_COOLDOWN",
            "message": "Следующий отчёт можно отправить через 16 мин.",
        }
        assert bot.messages == []
    finally:
        await client.close()


async def test_purchase_endpoint_spends_points_and_notifies_purchase_topic():
    db = FakeDb()
    bot = FakeBot()
    product = Product("day_off", "Выходной", "Один день", 600, None, True)
    client = await client_for(sheets=FakeSheets(admin(), products=[product]), db=db, bot=bot)
    try:
        response = await client.post(
            "/api/miniapp/purchases",
            json={"productId": "day_off", "operationKey": "purchase-12345678"},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 201
        assert (await response.json())["data"]["balance"] == 680
        assert bot.messages[0][1]["message_thread_id"] == 11
    finally:
        await client.close()


async def test_purchase_database_failure_returns_safe_service_error_without_spending_points():
    sheets = FakeSheets(admin(), products=[Product("day_off", "Выходной", "Один день", 600, None, True)])
    client = await client_for(sheets=sheets, db=ReadOnlyDb(), bot=FakeBot())
    try:
        response = await client.post(
            "/api/miniapp/purchases",
            json={"productId": "day_off", "operationKey": "purchase-12345678"},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 503
        assert (await response.json())["error"]["code"] == "DATA_WRITE_FAILED"
        assert sheets.result.points == 1280
    finally:
        await client.close()


async def test_leadership_can_broadcast_from_mini_app():
    db = FakeDb()
    bot = FakeBot()
    sheets = FakeSheets(leader_admin())
    client = await client_for(sheets=sheets, db=db, bot=bot)
    try:
        response = await client.post(
            "/api/miniapp/leadership/broadcasts",
            json={"message": "Общий сбор администрации", "operationKey": "broadcast-12345678"},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 201
        assert (await response.json())["data"]["successCount"] == 1
        assert len(bot.messages) == 0
        assert db.notifications[0][1] == "broadcast"
    finally:
        await client.close()


async def test_broadcast_database_failure_returns_safe_service_error():
    client = await client_for(sheets=FakeSheets(leader_admin()), db=ReadOnlyDb(), bot=FakeBot())
    try:
        response = await client.post(
            "/api/miniapp/leadership/broadcasts",
            json={"message": "Общий сбор администрации", "operationKey": "broadcast-12345678"},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 503
        assert (await response.json())["error"]["code"] == "DATA_WRITE_FAILED"
    finally:
        await client.close()


async def test_broadcast_notification_can_be_acknowledged_in_mini_app():
    class NotificationDb(FakeDb):
        async def mark_notification_read(self, notification_id, user_id):
            if notification_id != 9 or user_id != 6200000062:
                return None
            return {"entity_type": "broadcast", "entity_id": 51}

        async def acknowledge_broadcast(self, broadcast_id, user_id):
            return broadcast_id == 51 and user_id == 6200000062

    client = await client_for(sheets=FakeSheets(admin()), db=NotificationDb(), bot=FakeBot())
    try:
        response = await client.post(
            "/api/miniapp/notifications/9/read",
            json={},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 200
        assert (await response.json())["data"]["acknowledged"] is True
    finally:
        await client.close()


async def test_regular_admin_cannot_use_leadership_actions():
    client = await client_for(sheets=FakeSheets(admin()), db=FakeDb(), bot=FakeBot())
    try:
        response = await client.post(
            "/api/miniapp/leadership/broadcasts",
            json={"message": "Общий сбор администрации", "operationKey": "broadcast-12345678"},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 403
        assert (await response.json())["error"]["code"] == "LEADERSHIP_REQUIRED"
    finally:
        await client.close()


async def test_chief_can_change_position_from_mini_app():
    target = Administrator(7, 777, "Target_Admin", "Администратор", "3", "01.02.2026", 10, {})
    sheets = FakeSheets(leader_admin())
    async def list_admins(force_refresh=False):
        return [sheets.result, target]
    async def find_by_row_number(row_number, force_refresh=False):
        return target if row_number == 7 else None
    async def update_position(row_number, nickname, expected_position, new_position):
        return Administrator(7, 777, "Target_Admin", new_position, "3", "01.02.2026", 10, {})
    sheets.list_admins = list_admins
    sheets.find_by_row_number = find_by_row_number
    sheets.update_position = update_position
    db = FakeDb()
    bot = FakeBot()
    client = await client_for(sheets=sheets, db=db, bot=bot)
    try:
        response = await client.post(
            "/api/miniapp/leadership/positions",
            json={"staffId": 7, "newPosition": "Старший администратор", "reason": "Повышение по итогам недели", "operationKey": "position-12345678"},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 200
        assert (await response.json())["data"]["newPosition"] == "Старший администратор"
        assert db.staff_action_result[1] == "success"
    finally:
        await client.close()


async def test_position_database_failure_does_not_change_google_sheet():
    target = Administrator(7, 777, "Target_Admin", "Администратор", "3", "01.02.2026", 10, {})
    sheets = FakeSheets(leader_admin())
    sheets.find_by_row_number = lambda *args, **kwargs: None

    async def find_by_row_number(row_number, force_refresh=False):
        return target if row_number == 7 else None

    update_called = False

    async def update_position(*args, **kwargs):
        nonlocal update_called
        update_called = True

    sheets.find_by_row_number = find_by_row_number
    sheets.update_position = update_position
    client = await client_for(sheets=sheets, db=ReadOnlyDb(), bot=FakeBot())
    try:
        response = await client.post(
            "/api/miniapp/leadership/positions",
            json={"staffId": 7, "newPosition": "Старший администратор", "reason": "Повышение по итогам недели", "operationKey": "position-12345678"},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 503
        assert (await response.json())["error"]["code"] == "DATA_WRITE_FAILED"
        assert update_called is False
    finally:
        await client.close()


async def test_bootstrap_returns_approved_profile_for_active_admin():
    product = Product("day_off", "Выходной", "Один день", 600, None, True)
    client = await client_for(sheets=FakeSheets(admin(), products=[product]))
    try:
        response = await client.post(
            "/api/miniapp/bootstrap",
            json={},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 200
        body = await response.json()
        assert body["data"]["user"]["displayName"] == "Alexey_Morozov"
        assert body["data"]["user"]["telegramId"] == 6200000062
        assert body["data"]["statistics"]["nickname"] == "Alexey_Morozov"
        assert body["data"]["staff"][0]["nickname"] == "Alexey_Morozov"
        assert body["data"]["products"][0]["id"] == "day_off"
        assert "summary" not in body["data"]
    finally:
        await client.close()


async def test_bootstrap_rejects_missing_or_invalid_telegram_auth():
    client = await client_for(sheets=FakeSheets(admin()))
    try:
        response = await client.post("/api/miniapp/bootstrap", json={})

        assert response.status == 401
        assert await response.json() == {
            "error": {
                "code": "INVALID_TELEGRAM_AUTH",
                "message": "Не удалось подтвердить авторизацию Telegram.",
            }
        }
    finally:
        await client.close()


async def test_auth_failure_logs_only_safe_diagnostics(caplog):
    client = await client_for(sheets=FakeSheets(admin()))
    payload = "auth_date=1800000000&user=%7B%7D&signature=present"
    try:
        with caplog.at_level("WARNING", logger="app.miniapp.web"):
            response = await client.post(
                "/api/miniapp/bootstrap",
                json={},
                headers={"Authorization": f"tma {payload}"},
            )

        assert response.status == 401
        log_text = caplog.text
        assert "reason=missing_or_invalid_hash" in log_text
        assert "has_auth_date=True" in log_text
        assert "has_user=True" in log_text
        assert "has_hash=False" in log_text
        assert "has_signature=True" in log_text
        assert payload not in log_text
    finally:
        await client.close()


async def test_bootstrap_rejects_non_empty_or_malformed_json_body():
    client = await client_for(sheets=FakeSheets(admin()))
    headers = {"Authorization": f"tma {signed_init_data(1_800_000_000)}"}
    try:
        response = await client.post(
            "/api/miniapp/bootstrap",
            data="not-json",
            headers={**headers, "Content-Type": "application/json"},
        )

        assert response.status == 400
        assert (await response.json())["error"]["code"] == "INVALID_REQUEST"

        wrong_content_type = await client.post(
            "/api/miniapp/bootstrap",
            data="{}",
            headers={**headers, "Content-Type": "text/plain"},
        )
        assert wrong_content_type.status == 400
    finally:
        await client.close()


async def test_bootstrap_denies_authenticated_user_outside_staff():
    client = await client_for(sheets=FakeSheets())
    try:
        response = await client.post(
            "/api/miniapp/bootstrap",
            json={},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 403
        assert (await response.json())["error"]["code"] == "ACCESS_DENIED"
    finally:
        await client.close()


async def test_bootstrap_reports_sheet_outage_without_internal_details():
    client = await client_for(sheets=FakeSheets(error=RuntimeError("private path")))
    try:
        response = await client.post(
            "/api/miniapp/bootstrap",
            json={},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 503
        body = await response.json()
        assert body["error"]["code"] == "DATA_SOURCE_UNAVAILABLE"
        assert "private path" not in json.dumps(body)
    finally:
        await client.close()


async def test_bootstrap_returns_structured_generic_500_for_unexpected_failure():
    client = await client_for(sheets=BrokenProfileSheets())
    try:
        response = await client.post(
            "/api/miniapp/bootstrap",
            json={},
            headers={"Authorization": f"tma {signed_init_data(1_800_000_000)}"},
        )

        assert response.status == 500
        assert await response.json() == {
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "Не удалось обработать запрос. Попробуйте позже.",
            }
        }
    finally:
        await client.close()


async def test_disabled_feature_registers_no_miniapp_routes_and_keeps_health():
    client = await client_for(sheets=FakeSheets(admin()), enabled=False)
    try:
        assert (await client.get("/app")).status == 404
        assert (await client.post("/api/miniapp/bootstrap", json={})).status == 404
        assert (await client.get("/health")).status == 200
    finally:
        await client.close()


async def test_miniapp_api_has_security_and_private_cache_headers():
    client = await client_for(sheets=FakeSheets(admin()))
    try:
        response = await client.post("/api/miniapp/bootstrap", json={})

        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert response.headers["Cache-Control"] == "no-store"
        csp = response.headers["Content-Security-Policy"]
        assert "default-src 'self'" in csp
        assert "https://telegram.org" in csp
        assert "frame-ancestors" in csp
    finally:
        await client.close()


async def test_bootstrap_rate_limit_returns_structured_429_without_affecting_health():
    client = await client_for(sheets=FakeSheets(admin()), rate_limit=1)
    try:
        first = await client.post("/api/miniapp/bootstrap", json={})
        second = await client.post("/api/miniapp/bootstrap", json={})
        health_response = await client.get("/health")

        assert first.status == 401
        assert second.status == 429
        assert (await second.json())["error"]["code"] == "RATE_LIMITED"
        assert health_response.status == 200
    finally:
        await client.close()


async def test_enabled_app_serves_semantic_shell_and_local_assets():
    client = await client_for(sheets=FakeSheets(admin()))
    try:
        page = await client.get("/app")
        html = await page.text()
        css = await client.get("/app/assets/app.css")
        javascript = await client.get("/app/assets/app.js")
        javascript_v2 = await client.get("/app/assets/app-v2.js")
        icons = await client.get("/app/assets/icons.svg")

        assert page.status == 200
        assert html.count("<h1") == 1
        assert 'aria-live="polite"' in html
        assert "https://telegram.org/js/telegram-web-app.js" in html
        assert css.status == javascript_v2.status == icons.status == 200
        assert javascript.status == 404
        assert "app-v2.js" in html
        assert "Раздел будет перенесён" not in await javascript_v2.text()
        assert "fonts.googleapis.com" not in html
    finally:
        await client.close()


async def test_static_route_does_not_expose_files_outside_allowlist():
    client = await client_for(sheets=FakeSheets(admin()))
    try:
        response = await client.get("/app/assets/../auth.py")

        assert response.status == 404
    finally:
        await client.close()
