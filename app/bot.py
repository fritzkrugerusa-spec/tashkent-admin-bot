import asyncio
from contextlib import suppress
import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, web
from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import MenuButtonWebApp, Message, TelegramObject, WebAppInfo

from .config import Settings
from .api.v1 import register_v1_routes
from .db import Database
from .handlers import access, administration, broadcasts, reports, staff, statistics, store
from .miniapp.web import setup_miniapp_routes
from .services.sheets import SheetsService
from .workers.outbox import OutboxWorker
from .core.telemetry import BotTelemetry, TelemetryMiddleware


logger = logging.getLogger(__name__)
DEFAULT_KEEP_ALIVE_INTERVAL = 600
MIN_KEEP_ALIVE_INTERVAL = 60
MAX_KEEP_ALIVE_INTERVAL = 3600


class DeleteIncomingMessagesMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        # Удаляем сообщения пользователей только в личном чате с ботом.
        # Сообщения в группах и темах бот не трогает.
        is_start_command = (
            isinstance(event, Message)
            and bool(event.text)
            and event.text.split(maxsplit=1)[0].split("@", 1)[0].lower() == "/start"
        )

        if (
            isinstance(event, Message)
            and event.chat.type == ChatType.PRIVATE
            and not is_start_command
        ):
            try:
                await event.delete()

                logger.info(
                    "Сообщение пользователя удалено: chat_id=%s message_id=%s",
                    event.chat.id,
                    event.message_id,
                )
            except TelegramAPIError as error:
                logger.error(
                    "Telegram не разрешил удалить сообщение: %s",
                    error,
                )
            except Exception:
                logger.exception(
                    "Неожиданная ошибка при удалении сообщения"
                )

        return await handler(event, data)


def build_health_url(external_url: str | None) -> str | None:
    """Возвращает безопасный HTTPS URL health-check или отключает self-ping."""
    base_url = (external_url or "").strip().rstrip("/")
    if not base_url:
        return None

    parsed = urlsplit(base_url)
    if (
        parsed.scheme.lower() != "https"
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        return None

    return f"{base_url}/health"


def parse_keep_alive_interval(raw_value: str | None) -> int:
    try:
        interval = int(raw_value or DEFAULT_KEEP_ALIVE_INTERVAL)
    except ValueError:
        interval = DEFAULT_KEEP_ALIVE_INTERVAL
    return max(MIN_KEEP_ALIVE_INTERVAL, min(interval, MAX_KEEP_ALIVE_INTERVAL))


def resolve_bind_host(raw_host: str | None, *, is_render: bool) -> str:
    configured = (raw_host or "").strip()
    if configured:
        return configured
    return "0.0.0.0" if is_render else "127.0.0.1"


async def health_check(_request: web.Request) -> web.Response:
    return web.Response(text="OK", content_type="text/plain")


async def home(_request: web.Request) -> web.Response:
    return web.Response(
        text="BLACK RUSSIA Admin Bot is running",
        content_type="text/plain",
    )


async def keep_alive_loop(url: str, interval: int) -> None:
    timeout = ClientTimeout(total=15)
    async with ClientSession(timeout=timeout) as session:
        while True:
            await asyncio.sleep(interval)
            try:
                async with session.get(url, allow_redirects=False) as response:
                    if 200 <= response.status < 400:
                        logger.info("Render HTTPS health-check успешен: status=%s", response.status)
                    else:
                        logger.warning("Render HTTPS health-check вернул status=%s", response.status)
            except asyncio.CancelledError:
                raise
            except ClientError as error:
                logger.warning("Ошибка Render HTTPS health-check: %s", error)
            except Exception:
                logger.exception("Неожиданная ошибка Render HTTPS health-check")


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        force=True,
    )

    logger.info("Запущен файл: %s", Path(__file__).resolve())

    settings = Settings()

    db = Database(settings.database_path)
    await db.init()

    sheets = SheetsService(
        credentials_file=settings.google_service_account_file,
        spreadsheet_id=settings.google_spreadsheet_id,
        admin_tab=settings.admin_worksheet,
        store_tab=settings.store_worksheet,
    )

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    if settings.mini_app_is_configured:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="ADMIN BOT",
                web_app=WebAppInfo(url=settings.mini_app_public_url),
            )
        )
        logger.info("Кнопка запуска Mini App установлена в профиле бота")

    dispatcher = Dispatcher(
        settings=settings,
        db=db,
        sheets=sheets,
    )

    bot_telemetry = BotTelemetry()
    dispatcher.update.outer_middleware(TelemetryMiddleware(bot_telemetry))

    dispatcher.message.outer_middleware(
        DeleteIncomingMessagesMiddleware()
    )

    logger.info("Удаление пользовательских сообщений подключено")

    dispatcher.include_routers(
        access.router,
        broadcasts.router,
        staff.router,
        statistics.router,
        administration.router,
        reports.router,
        store.router,
    )

    web_app = web.Application()
    web_app.router.add_get("/", home)
    web_app.router.add_get("/health", health_check)
    setup_miniapp_routes(web_app, settings, sheets, db=db, bot=bot)
    register_v1_routes(web_app, settings, sheets, db=db, bot=bot, bot_telemetry=bot_telemetry)
    if settings.mini_app_enabled and not settings.mini_app_is_configured:
        logger.warning("Mini App отключён: MINI_APP_URL должен быть безопасным HTTPS URL")

    runner = web.AppRunner(web_app)
    await runner.setup()
    port = int(os.environ.get("PORT", "10000"))
    bind_host = resolve_bind_host(
        os.environ.get("HOST"),
        is_render=bool(os.environ.get("RENDER")),
    )
    site = web.TCPSite(runner, host=bind_host, port=port)
    await site.start()
    logger.info("HTTP health-сервер запущен на %s:%s", bind_host, port)

    external_url = os.environ.get("KEEP_ALIVE_URL") or os.environ.get("RENDER_EXTERNAL_URL")
    health_url = build_health_url(external_url)
    keep_alive_task: asyncio.Task[None] | None = None
    outbox_task: asyncio.Task[None] | None = None
    if health_url is not None:
        interval = parse_keep_alive_interval(os.environ.get("KEEP_ALIVE_INTERVAL_SECONDS"))
        keep_alive_task = asyncio.create_task(
            keep_alive_loop(health_url, interval),
            name="render-https-keep-alive",
        )
        logger.info("Render HTTPS health-check включён: интервал=%s сек.", interval)
    elif external_url:
        logger.warning("Self-ping отключён: KEEP_ALIVE_URL должен быть корректным HTTPS URL")
    else:
        logger.info("Self-ping отключён: внешний URL Render не обнаружен")

    if settings.enable_outbox_worker:
        outbox_task = asyncio.create_task(
            OutboxWorker(db, sheets, bot, settings).run(),
            name="durable-outbox-worker",
        )
        logger.info("Durable outbox worker запущен")

    try:
        logger.info("Бот запускается")
        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        if keep_alive_task is not None:
            keep_alive_task.cancel()
            with suppress(asyncio.CancelledError):
                await keep_alive_task
        if outbox_task is not None:
            outbox_task.cancel()
            with suppress(asyncio.CancelledError):
                await outbox_task
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
