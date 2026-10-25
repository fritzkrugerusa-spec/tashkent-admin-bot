import asyncio
from html import escape
import logging
import secrets

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ..config import Settings
from ..db import Database
from ..keyboards import (
    BTN_BROADCAST,
    broadcast_ack_keyboard,
    broadcast_cancel_keyboard,
    broadcast_confirm_keyboard,
    broadcast_results_keyboard,
    broadcast_results_back_keyboard,
)
from ..models import Administrator
from ..services.sheets import SheetsService
from .common import current_leader, finish_flow, require_leadership, show_result

router = Router()
logger = logging.getLogger(__name__)

MIN_MESSAGE_LENGTH = 5
MAX_MESSAGE_LENGTH = 3000
SEND_DELAY_SECONDS = 0.05


class BroadcastForm(StatesGroup):
    message = State()
    confirmation = State()


def select_broadcast_recipients(admins: list[Administrator]) -> list[tuple[int, str]]:
    recipients: dict[int, str] = {}
    for admin in admins:
        if admin.is_active and admin.telegram_id is not None and admin.telegram_id > 0:
            recipients.setdefault(admin.telegram_id, admin.nickname)
    return list(recipients.items())


def recipient_message(text: str, sender_nickname: str) -> str:
    return (
        "🛡 <b>Администрация BLACK RUSSIA</b>\n"
        "<b>СЕРВЕР 92</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "📣 <b>Вызов администрации</b>\n\n"
        "Вы получили сообщение от руководства сервера.\n\n"
        f"<b>Сообщение:</b>\n{escape(text)}\n\n"
        f"Отправитель: <code>{escape(sender_nickname)}</code>\n\n"
        "Нажмите кнопку ниже, чтобы подтвердить ознакомление."
    )


def broadcast_summary_text(summary, acknowledged_count: int) -> str:
    return (
        "📊 <b>Результат вызова</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Получателей: <b>{summary['recipient_count']}</b>\n"
        f"Отправлено успешно: <b>{summary['success_count']}</b>\n"
        f"Ошибки отправки: <b>{summary['failed_count']}</b>\n"
        f"Пропущено: <b>{summary['skipped_count']}</b>\n"
        f"Подтвердили: <b>{acknowledged_count}</b>"
    )


async def send_with_retry(bot, telegram_id: int, text: str, reply_markup) -> tuple[bool, str | None]:
    for attempt in range(2):
        try:
            await bot.send_message(
                chat_id=telegram_id,
                text=text,
                reply_markup=reply_markup,
                parse_mode="HTML",
            )
            return True, None
        except TelegramRetryAfter as error:
            if attempt == 0:
                await asyncio.sleep(min(max(float(error.retry_after), 0.0), 30.0))
                continue
            return False, f"RetryAfter: {error.retry_after}"
        except TelegramAPIError as error:
            return False, str(error)[:300]
        except Exception as error:
            logger.exception("Unexpected broadcast delivery error", extra={"telegram_user_id": telegram_id})
            return False, type(error).__name__
    return False, "unknown delivery error"


@router.message(F.text == BTN_BROADCAST)
async def start_broadcast(
    message: Message,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    if await require_leadership(message, sheets, settings) is None:
        return
    await finish_flow(state)
    await state.set_state(BroadcastForm.message)
    await show_result(
        message,
        state,
        "📣 <b>Вызов администрации</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Напишите сообщение, которое получит весь активный состав.\n\n"
        f"Допустимая длина: от {MIN_MESSAGE_LENGTH} до {MAX_MESSAGE_LENGTH} символов.",
        broadcast_cancel_keyboard(),
    )


@router.message(BroadcastForm.message)
async def capture_broadcast_message(
    message: Message,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    leader = await require_leadership(message, sheets, settings)
    if leader is None:
        await state.clear()
        return
    text = (message.text or "").strip()
    if not MIN_MESSAGE_LENGTH <= len(text) <= MAX_MESSAGE_LENGTH:
        await show_result(
            message,
            state,
            f"⚠️ <b>Некорректная длина</b>\n\nВведите от {MIN_MESSAGE_LENGTH} до {MAX_MESSAGE_LENGTH} символов.",
            broadcast_cancel_keyboard(),
        )
        return
    recipients = select_broadcast_recipients(await sheets.list_admins(force_refresh=True))
    if not recipients:
        await show_result(message, state, "Активные админы с Telegram ID не найдены.")
        await state.clear()
        return
    await state.update_data(
        broadcast_text=text,
        recipients=recipients,
        broadcast_nonce=secrets.token_hex(8),
    )
    await state.set_state(BroadcastForm.confirmation)
    await show_result(
        message,
        state,
        "📋 <b>Предварительный просмотр</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"<b>Сообщение:</b>\n{escape(text)}\n\n"
        f"Получателей: <b>{len(recipients)}</b>\n"
        f"Отправитель: <code>{escape(leader.nickname)}</code>",
        broadcast_confirm_keyboard(),
    )


@router.callback_query(F.data == "broadcast:cancel")
async def cancel_broadcast(
    callback: CallbackQuery,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    if await current_leader(callback.from_user.id, sheets, settings, force_refresh=True) is None:
        await callback.answer("🔒 Доступ разрешён только руководству.", show_alert=True)
        return
    await finish_flow(state)
    await callback.message.edit_text(
        "✖️ <b>Вызов администрации отменён</b>",
        parse_mode="HTML",
    )
    await callback.answer("Рассылка отменена")


@router.callback_query(F.data == "broadcast:confirm")
async def confirm_broadcast(
    callback: CallbackQuery,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
    db: Database,
) -> None:
    leader = await current_leader(callback.from_user.id, sheets, settings, force_refresh=True)
    if leader is None:
        await callback.answer("🔒 Доступ разрешён только руководству.", show_alert=True)
        return
    data = await state.get_data()
    text = str(data.get("broadcast_text") or "").strip()
    raw_recipients = data.get("recipients") or []
    recipients = [(int(item[0]), str(item[1])) for item in raw_recipients if len(item) == 2]
    if not text or not recipients:
        await callback.answer("Сценарий устарел. Начните рассылку заново.", show_alert=True)
        return
    nonce = str(data.get("broadcast_nonce") or "")
    if not nonce:
        await callback.answer("Сценарий устарел. Начните рассылку заново.", show_alert=True)
        return
    operation_key = f"broadcast:{callback.from_user.id}:{nonce}"
    broadcast_id = await db.create_broadcast(
        operation_key,
        callback.from_user.id,
        leader.nickname,
        text,
    )
    if broadcast_id is None:
        await callback.answer("Эта рассылка уже была запущена.", show_alert=True)
        return
    await db.add_broadcast_recipients(broadcast_id, recipients)
    if not await db.claim_broadcast(broadcast_id):
        await callback.answer("Эта рассылка уже обрабатывается.", show_alert=True)
        return
    await callback.answer("Рассылка запущена")
    await callback.message.edit_text(
        f"📨 <b>Выполняется рассылка №{broadcast_id}</b>\n\nПолучателей: <b>{len(recipients)}</b>",
        parse_mode="HTML",
    )
    outgoing_text = recipient_message(text, leader.nickname)
    for index, (telegram_id, nickname) in enumerate(recipients):
        success, error_text = await send_with_retry(
            callback.bot,
            telegram_id,
            outgoing_text,
            broadcast_ack_keyboard(broadcast_id),
        )
        await db.set_broadcast_recipient_status(
            broadcast_id,
            telegram_id,
            "sent" if success else "failed",
            error_text,
        )
        logger.info(
            "Broadcast delivery",
            extra={
                "broadcast_id": broadcast_id,
                "telegram_user_id": telegram_id,
                "nickname": nickname,
                "success": success,
            },
        )
        if index + 1 < len(recipients):
            await asyncio.sleep(SEND_DELAY_SECONDS)
    summary = await db.complete_broadcast(broadcast_id)
    await finish_flow(state)
    await callback.message.edit_text(
        broadcast_summary_text(summary, 0),
        reply_markup=broadcast_results_keyboard(broadcast_id),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("broadcast:ack:"))
async def acknowledge_broadcast(callback: CallbackQuery, db: Database) -> None:
    try:
        broadcast_id = int(callback.data.rsplit(":", 1)[1])
    except (TypeError, ValueError):
        await callback.answer("Некорректный номер вызова.", show_alert=True)
        return
    acknowledged = await db.acknowledge_broadcast(broadcast_id, callback.from_user.id)
    if acknowledged:
        await callback.answer("✅ Ознакомление подтверждено")
        if callback.message is not None:
            try:
                await callback.message.delete()
            except TelegramAPIError as error:
                logger.warning(
                    "Не удалось удалить подтверждённый вызов: broadcast_id=%s telegram_user_id=%s error=%s",
                    broadcast_id,
                    callback.from_user.id,
                    error,
                )
    else:
        await callback.answer("Подтверждение уже учтено или вызов вам не отправлялся.", show_alert=True)


@router.callback_query(F.data.startswith("broadcast:list:"))
async def show_broadcast_list(
    callback: CallbackQuery,
    sheets: SheetsService,
    settings: Settings,
    db: Database,
) -> None:
    if await current_leader(callback.from_user.id, sheets, settings, force_refresh=True) is None:
        await callback.answer("🔒 Доступ разрешён только руководству.", show_alert=True)
        return
    try:
        _, _, raw_id, list_kind = callback.data.split(":", 3)
        broadcast_id = int(raw_id)
    except (TypeError, ValueError):
        await callback.answer("Некорректный запрос.", show_alert=True)
        return
    rows = await db.list_broadcast_recipients(broadcast_id)
    if list_kind == "ack":
        selected = [row for row in rows if row["acknowledged_at"]]
        title = "✅ Подтвердили ознакомление"
    elif list_kind == "pending":
        selected = [row for row in rows if row["delivery_status"] == "sent" and not row["acknowledged_at"]]
        title = "⏳ Ожидают подтверждения"
    else:
        await callback.answer("Неизвестный список.", show_alert=True)
        return
    names = "\n".join(f"• <code>{escape(row['nickname'])}</code>" for row in selected[:80])
    suffix = "\n…список сокращён" if len(selected) > 80 else ""
    await callback.message.edit_text(
        f"<b>{title}</b>\n\n{names or '<i>Список пуст.</i>'}{suffix}",
        reply_markup=broadcast_results_back_keyboard(broadcast_id),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("broadcast:summary:"))
async def show_broadcast_summary(
    callback: CallbackQuery,
    sheets: SheetsService,
    settings: Settings,
    db: Database,
) -> None:
    if await current_leader(callback.from_user.id, sheets, settings, force_refresh=True) is None:
        await callback.answer("🔒 Доступ разрешён только руководству.", show_alert=True)
        return
    try:
        broadcast_id = int(callback.data.rsplit(":", 1)[1])
    except (TypeError, ValueError):
        await callback.answer("Некорректный номер вызова.", show_alert=True)
        return
    summary = await db.get_broadcast(broadcast_id)
    if summary is None:
        await callback.answer("Вызов не найден.", show_alert=True)
        return
    rows = await db.list_broadcast_recipients(broadcast_id)
    acknowledged_count = sum(1 for row in rows if row["acknowledged_at"])
    await callback.message.edit_text(
        broadcast_summary_text(summary, acknowledged_count),
        reply_markup=broadcast_results_keyboard(broadcast_id),
        parse_mode="HTML",
    )
    await callback.answer()
