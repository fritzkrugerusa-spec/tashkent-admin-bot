from html import escape
import logging
from math import ceil
import secrets

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ..config import Settings
from ..db import Database
from ..keyboards import (
    BTN_CHANGE_POSITION,
    staff_cancel_keyboard,
    staff_confirm_keyboard,
    staff_picker,
    staff_positions_keyboard,
)
from ..models import Administrator
from ..services.sheets import SheetsService
from .common import current_leader, finish_flow, require_leadership, show_result

router = Router()
logger = logging.getLogger(__name__)

PAGE_SIZE = 10
MIN_REASON_LENGTH = 3
MAX_REASON_LENGTH = 500


class StaffForm(StatesGroup):
    search = State()
    position = State()
    reason = State()
    confirmation = State()


def filter_staff(admins: list[Administrator], query: str = "") -> list[Administrator]:
    needle = query.casefold().strip()
    active = [admin for admin in admins if admin.is_active]
    if needle:
        active = [admin for admin in active if needle in admin.nickname.casefold()]
    return sorted(active, key=lambda admin: admin.nickname.casefold())


def page_staff(admins: list[Administrator], page: int) -> tuple[list[Administrator], int, int]:
    total_pages = max(1, ceil(len(admins) / PAGE_SIZE))
    safe_page = min(max(page, 0), total_pages - 1)
    start = safe_page * PAGE_SIZE
    return admins[start:start + PAGE_SIZE], safe_page, total_pages


async def render_staff_page(
    target_message,
    admins: list[Administrator],
    page: int,
    *,
    edit: bool,
) -> None:
    page_items, safe_page, total_pages = page_staff(admins, page)
    buttons = [(item.row_number, item.nickname, item.position) for item in page_items]
    text = (
        "👥 <b>Изменение должности</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Выберите сотрудника или отправьте его никнейм сообщением.\n\n"
        f"Страница: <b>{safe_page + 1}/{total_pages}</b> · Сотрудников: <b>{len(admins)}</b>"
    )
    markup = staff_picker(buttons, safe_page, total_pages)
    if edit:
        await target_message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await target_message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.message(F.text == BTN_CHANGE_POSITION)
async def start_position_change(
    message: Message,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    if await require_leadership(message, sheets, settings) is None:
        return
    await finish_flow(state)
    if not settings.allowed_staff_positions:
        await show_result(
            message,
            state,
            "<b>Список должностей не настроен</b>\n\n"
            "Добавьте точные названия в <code>STAFF_POSITIONS</code> файла <code>.env</code>.",
        )
        return
    admins = filter_staff(await sheets.list_admins(force_refresh=True))
    if not admins:
        await show_result(message, state, "Активные сотрудники не найдены.")
        return
    await state.set_state(StaffForm.search)
    await state.update_data(staff_page=0, staff_query="")
    page_items, page, total_pages = page_staff(admins, 0)
    await show_result(
        message,
        state,
        "👥 <b>Изменение должности</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Выберите сотрудника или отправьте его никнейм сообщением.\n\n"
        f"Страница: <b>{page + 1}/{total_pages}</b> · Сотрудников: <b>{len(admins)}</b>",
        staff_picker([(a.row_number, a.nickname, a.position) for a in page_items], page, total_pages),
    )


@router.callback_query(F.data.startswith("staff:page:"))
async def change_staff_page(
    callback: CallbackQuery,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    if await current_leader(callback.from_user.id, sheets, settings, force_refresh=True) is None:
        await callback.answer("🔒 Доступ разрешён только руководству.", show_alert=True)
        return
    try:
        page = int(callback.data.rsplit(":", 1)[1])
    except (TypeError, ValueError):
        await callback.answer("Некорректная страница.", show_alert=True)
        return
    data = await state.get_data()
    query = str(data.get("staff_query") or "")
    admins = filter_staff(await sheets.list_admins(force_refresh=True), query)
    await state.set_state(StaffForm.search)
    await state.update_data(staff_page=page)
    await render_staff_page(callback.message, admins, page, edit=True)
    await callback.answer()


@router.message(StaffForm.search)
async def search_staff(
    message: Message,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    if await require_leadership(message, sheets, settings) is None:
        await state.clear()
        return
    query = (message.text or "").strip()
    if not query or len(query) > 64:
        await show_result(message, state, "Введите никнейм длиной до 64 символов.", staff_cancel_keyboard())
        return
    matches = filter_staff(await sheets.list_admins(force_refresh=True), query)
    if not matches:
        await show_result(
            message,
            state,
            f"По запросу <code>{escape(query)}</code> сотрудники не найдены.",
            staff_cancel_keyboard(),
        )
        return
    page_items, page, total_pages = page_staff(matches, 0)
    await state.update_data(staff_query=query, staff_page=0)
    await show_result(
        message,
        state,
        f"🔎 <b>Результаты поиска:</b> <code>{escape(query)}</code>\n\nВыберите сотрудника.",
        staff_picker([(a.row_number, a.nickname, a.position) for a in page_items], page, total_pages),
    )


@router.callback_query(F.data.startswith("staff:select:"))
async def select_staff_member(
    callback: CallbackQuery,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    leader = await current_leader(callback.from_user.id, sheets, settings, force_refresh=True)
    if leader is None:
        await callback.answer("🔒 Доступ разрешён только руководству.", show_alert=True)
        return
    try:
        row_number = int(callback.data.rsplit(":", 1)[1])
    except (TypeError, ValueError):
        await callback.answer("Некорректный сотрудник.", show_alert=True)
        return
    target = await sheets.find_by_row_number(row_number, force_refresh=True)
    if target is None:
        await callback.answer("Сотрудник не найден или больше не активен.", show_alert=True)
        return
    if target.telegram_id is not None and target.telegram_id == callback.from_user.id:
        await callback.answer("Нельзя изменить собственную должность.", show_alert=True)
        return
    await state.update_data(
        target_row=target.row_number,
        target_user_id=target.telegram_id,
        target_nickname=target.nickname,
        old_position=target.position,
    )
    await state.set_state(StaffForm.position)
    telegram_id = str(target.telegram_id) if target.telegram_id is not None else "не указан"
    await callback.message.edit_text(
        f"👤 <b>{escape(target.nickname)}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Текущая должность: <b>{escape(target.position)}</b>\n"
        f"Telegram ID: <code>{telegram_id}</code>\n\n"
        "Выберите новую должность:",
        reply_markup=staff_positions_keyboard(settings.allowed_staff_positions),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("staff:position:"))
async def select_new_position(
    callback: CallbackQuery,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    if await current_leader(callback.from_user.id, sheets, settings, force_refresh=True) is None:
        await callback.answer("🔒 Доступ разрешён только руководству.", show_alert=True)
        return
    try:
        position_index = int(callback.data.rsplit(":", 1)[1])
        new_position = settings.allowed_staff_positions[position_index]
    except (TypeError, ValueError, IndexError):
        await callback.answer("Эта должность не разрешена.", show_alert=True)
        return
    data = await state.get_data()
    if not data.get("target_nickname"):
        await callback.answer("Сценарий устарел. Начните заново.", show_alert=True)
        return
    if new_position == data.get("old_position"):
        await callback.answer("У сотрудника уже установлена эта должность.", show_alert=True)
        return
    await state.update_data(new_position=new_position)
    await state.set_state(StaffForm.reason)
    await callback.message.edit_text(
        "📝 <b>Причина изменения</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Сотрудник: <code>{escape(str(data['target_nickname']))}</code>\n"
        f"Новая должность: <b>{escape(new_position)}</b>\n\n"
        f"Введите причину длиной от {MIN_REASON_LENGTH} до {MAX_REASON_LENGTH} символов.",
        reply_markup=staff_cancel_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(StaffForm.reason)
async def capture_position_reason(
    message: Message,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    leader = await require_leadership(message, sheets, settings)
    if leader is None:
        await state.clear()
        return
    reason = (message.text or "").strip()
    if not MIN_REASON_LENGTH <= len(reason) <= MAX_REASON_LENGTH:
        await show_result(
            message,
            state,
            f"Причина должна содержать от {MIN_REASON_LENGTH} до {MAX_REASON_LENGTH} символов.",
            staff_cancel_keyboard(),
        )
        return
    data = await state.get_data()
    if not all(data.get(key) for key in ("target_nickname", "old_position", "new_position")):
        await state.clear()
        await show_result(message, state, "Сценарий устарел. Начните изменение должности заново.")
        return
    await state.update_data(reason=reason, staff_nonce=secrets.token_hex(8))
    await state.set_state(StaffForm.confirmation)
    await show_result(
        message,
        state,
        "📋 <b>Подтверждение изменения</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Сотрудник: <code>{escape(str(data['target_nickname']))}</code>\n"
        f"Было: <b>{escape(str(data['old_position']))}</b>\n"
        f"Станет: <b>{escape(str(data['new_position']))}</b>\n"
        f"Причина: {escape(reason)}\n"
        f"Руководитель: <code>{escape(leader.nickname)}</code>",
        staff_confirm_keyboard(),
    )


@router.callback_query(F.data == "staff:cancel")
async def cancel_position_change(
    callback: CallbackQuery,
    state: FSMContext,
    sheets: SheetsService,
    settings: Settings,
) -> None:
    if await current_leader(callback.from_user.id, sheets, settings, force_refresh=True) is None:
        await callback.answer("🔒 Доступ разрешён только руководству.", show_alert=True)
        return
    await finish_flow(state)
    await callback.message.edit_text("<b>Изменение должности отменено</b>", parse_mode="HTML")
    await callback.answer("Операция отменена")


@router.callback_query(F.data == "staff:confirm")
async def confirm_position_change(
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
    try:
        row_number = int(data["target_row"])
        target_nickname = str(data["target_nickname"])
        old_position = str(data["old_position"])
        new_position = str(data["new_position"])
        reason = str(data["reason"])
    except (KeyError, TypeError, ValueError):
        await callback.answer("Сценарий устарел. Начните заново.", show_alert=True)
        return
    if new_position not in settings.allowed_staff_positions:
        await callback.answer("Эта должность больше не разрешена.", show_alert=True)
        return
    target = await sheets.find_by_row_number(row_number, force_refresh=True)
    if target is None or target.nickname.casefold() != target_nickname.casefold():
        await callback.answer("Сотрудник больше не найден в актуальном составе.", show_alert=True)
        return
    if target.telegram_id is not None and target.telegram_id == callback.from_user.id:
        await callback.answer("Нельзя изменить собственную должность.", show_alert=True)
        return
    if target.position != old_position:
        await callback.answer("Должность уже изменилась. Откройте карточку заново.", show_alert=True)
        return
    nonce = str(data.get("staff_nonce") or "")
    if not nonce:
        await callback.answer("Сценарий устарел. Начните заново.", show_alert=True)
        return
    operation_key = f"staff:{callback.from_user.id}:{row_number}:{nonce}"
    action_id = await db.create_staff_action(
        operation_key=operation_key,
        target_user_id=target.telegram_id,
        target_nickname=target.nickname,
        old_position=old_position,
        new_position=new_position,
        reason=reason,
        actor_user_id=callback.from_user.id,
        actor_nickname=leader.nickname,
    )
    if action_id is None:
        await callback.answer("Это изменение уже было обработано.", show_alert=True)
        return
    try:
        updated = await sheets.update_position(
            row_number,
            target.nickname,
            old_position,
            new_position,
        )
    except Exception as error:
        logger.exception("Failed to update staff position", extra={"staff_action_id": action_id})
        await db.finish_staff_action(action_id, "failed", error_text=type(error).__name__)
        await callback.answer("Google Таблица временно недоступна. Изменение не выполнено.", show_alert=True)
        return
    if updated is None:
        await db.finish_staff_action(action_id, "failed", error_text="stale staff data")
        await callback.answer("Данные сотрудника изменились. Откройте карточку заново.", show_alert=True)
        return
    notification_status = "not_available"
    notification_error = None
    if updated.telegram_id is not None and updated.telegram_id > 0:
        try:
            await callback.bot.send_message(
                updated.telegram_id,
                "📈 <b>Изменение должности</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Ваша должность на сервере 92 BLACK RUSSIA была изменена.\n\n"
                f"Предыдущая должность: <b>{escape(old_position)}</b>\n"
                f"Новая должность: <b>{escape(new_position)}</b>\n"
                f"Причина: {escape(reason)}\n"
                f"Решение принял: <code>{escape(leader.nickname)}</code>",
                parse_mode="HTML",
            )
            notification_status = "sent"
        except Exception as error:
            notification_status = "failed"
            notification_error = type(error).__name__
            logger.exception("Failed to notify employee", extra={"staff_action_id": action_id})
    await db.finish_staff_action(
        action_id,
        "success",
        notification_status=notification_status,
        error_text=notification_error,
    )
    await finish_flow(state)
    notification_note = (
        "Сотрудник уведомлён в Telegram."
        if notification_status == "sent"
        else "Должность изменена, но личное уведомление доставить не удалось."
    )
    await callback.message.edit_text(
        "✅ <b>Должность успешно изменена</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Сотрудник: <code>{escape(updated.nickname)}</code>\n"
        f"Было: <b>{escape(old_position)}</b>\n"
        f"Стало: <b>{escape(new_position)}</b>\n"
        f"Причина: {escape(reason)}\n\n"
        f"{notification_note}",
        parse_mode="HTML",
    )
    await callback.answer("Изменение сохранено", show_alert=True)
