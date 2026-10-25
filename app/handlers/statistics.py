from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from ..config import Settings
from ..formatting import format_statistics
from ..keyboards import BTN_REVIEW, BTN_STATS, admin_picker
from ..services.sheets import SheetsService
from .common import current_leader, finish_flow, require_admin, show_result

router = Router()


@router.message(F.text.in_({BTN_STATS, "Моя статистика"}))
async def my_statistics(message: Message, state: FSMContext, sheets: SheetsService) -> None:
    admin = await require_admin(message, sheets)
    if admin:
        await finish_flow(state)
        await show_result(message, state, format_statistics(admin))


@router.message(F.text.in_({BTN_REVIEW, "Проверить стат. адм."}))
async def review_statistics(message: Message, state: FSMContext, sheets: SheetsService, settings: Settings) -> None:
    admin = await current_leader(message.from_user.id, sheets, settings, force_refresh=True)
    if not admin:
        return
    await finish_flow(state)
    admins = await sheets.list_admins()
    buttons = [(item.nickname, item.nickname) for item in admins if item.is_active]
    await show_result(
        message,
        state,
        "🔎 <b>Проверка статистики</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Выберите администратора из списка ниже. Его актуальная статистика будет загружена из Google Таблицы.",
        admin_picker(buttons),
    )


@router.callback_query(F.data.startswith("review:"))
async def reviewed_statistics(callback, sheets: SheetsService, settings: Settings) -> None:
    actor = await current_leader(callback.from_user.id, sheets, settings, force_refresh=True)
    if not actor:
        await callback.answer("🔒 Этот раздел доступен только руководству.", show_alert=True)
        return
    nickname = callback.data.split(":", 1)[1]
    target = await sheets.find_by_nickname(nickname)
    if not target:
        await callback.answer("Администратор не найден или больше не активен.", show_alert=True)
        return
    await callback.message.edit_text(format_statistics(target), parse_mode="HTML")
    await callback.answer()
