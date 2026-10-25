from datetime import datetime
from html import escape
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from ..config import Settings
from ..db import Database
from ..formatting import parse_non_negative_int
from ..keyboards import BTN_REPORT, grant_button, report_cancel_keyboard
from ..services.sheets import SheetsService
from .common import current_leader, finish_flow, require_admin, show_result

router = Router()
logger = logging.getLogger(__name__)


class ReportForm(StatesGroup):
    admins = State()
    helpers = State()
    leaders = State()


@router.message(Command("cancel"))
async def cancel_report(message: Message, state: FSMContext) -> None:
    await finish_flow(state)
    await show_result(
        message,
        state,
        "✖️ <b>Заполнение отчёта отменено</b>\n\n"
        "Вы можете начать заново в любое время через основное меню.",
    )


@router.message(F.text.in_({BTN_REPORT, "Сообщить о ситуации на сервере"}))
async def start_report(message: Message, state: FSMContext, sheets: SheetsService) -> None:
    if await require_admin(message, sheets):
        await finish_flow(state)
        await state.set_state(ReportForm.admins)
        await show_result(
            message,
            state,
            "📡 <b>Отчёт о ситуации на сервере</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Шаг <b>1 из 3</b>\n\n"
            "Введите количество <b>администраторов</b>, которые сейчас находятся в игре.\n\n"
            "Отправьте только число, например: <code>12</code>",
            report_cancel_keyboard(),
        )


@router.message(ReportForm.admins)
async def report_admins(message: Message, state: FSMContext) -> None:
    parsed = parse_non_negative_int(message.text or "")
    if parsed is None:
        await show_result(message, state, "⚠️ <b>Не удалось распознать число</b>\n\nВведите количество администраторов целым числом от 0 до 10 000.", report_cancel_keyboard())
        return
    await state.update_data(admins=parsed)
    await state.set_state(ReportForm.helpers)
    await show_result(
        message,
        state,
        "📡 <b>Отчёт о ситуации на сервере</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Шаг <b>2 из 3</b>\n\n"
        f"Администраторов онлайн: <b>{parsed}</b>\n\n"
        "Теперь введите количество <b>хелперов</b> онлайн.",
        report_cancel_keyboard(),
    )


@router.message(ReportForm.helpers)
async def report_helpers(message: Message, state: FSMContext) -> None:
    parsed = parse_non_negative_int(message.text or "")
    if parsed is None:
        await show_result(message, state, "⚠️ <b>Не удалось распознать число</b>\n\nВведите количество хелперов целым числом от 0 до 10 000.", report_cancel_keyboard())
        return
    data = await state.get_data()
    await state.update_data(helpers=parsed)
    await state.set_state(ReportForm.leaders)
    await show_result(
        message,
        state,
        "📡 <b>Отчёт о ситуации на сервере</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Шаг <b>3 из 3</b>\n\n"
        f"Администраторов онлайн: <b>{data['admins']}</b>\n"
        f"Хелперов онлайн: <b>{parsed}</b>\n\n"
        "Осталось указать количество <b>лидеров</b> онлайн.",
        report_cancel_keyboard(),
    )


@router.message(ReportForm.leaders)
async def report_leaders(message: Message, state: FSMContext, sheets: SheetsService, db: Database, settings: Settings) -> None:
    parsed = parse_non_negative_int(message.text or "")
    if parsed is None:
        await show_result(message, state, "⚠️ <b>Не удалось распознать число</b>\n\nВведите количество лидеров целым числом от 0 до 10 000.", report_cancel_keyboard())
        return
    data = await state.get_data()
    admin = await require_admin(message, sheets)
    if not admin:
        await state.clear()
        return
    report_id, retry_after = await db.create_report_with_cooldown(
        message.from_user.id,
        admin.nickname,
        data["admins"],
        data["helpers"],
        parsed,
        1800,
    )
    if report_id is None:
        await finish_flow(state)
        minutes = max(1, (retry_after + 59) // 60)
        await show_result(message, state, f"⏳ Следующий отчёт можно отправить через <b>{minutes} мин.</b>")
        return
    text = (
        "📡 <b>Отчёт о ситуации на сервере №92</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👤 Отправил: <code>{escape(admin.nickname)}</code>\n"
        f"Администраторов онлайн: <b>{data['admins']}</b>\n"
        f"Хелперов онлайн: <b>{data['helpers']}</b>\n"
        f"Лидеров онлайн: <b>{parsed}</b>\n"
        f"Время отчёта: <b>{datetime.now().astimezone():%d.%m.%Y %H:%M}</b>\n\n"
        "<i>Ожидает проверки руководством.</i>"
    )
    report_message = await message.bot.send_message(
        settings.report_chat_id,
        text,
        message_thread_id=settings.report_thread_id,
        reply_markup=grant_button(report_id),
        parse_mode="HTML",
    )
    await db.set_report_message(report_id, report_message.message_id)
    await finish_flow(state)
    await show_result(
        message,
        state,
        "✅ <b>Отчёт успешно отправлен</b>\n\n"
        "Спасибо! Руководство получило информацию и сможет начислить админ-баллы после проверки.",
    )


@router.callback_query(F.data == "report:cancel")
async def cancel_report_callback(callback, state: FSMContext) -> None:
    await finish_flow(state)
    await callback.message.edit_text(
        "✖️ <b>Заполнение отчёта отменено</b>\n\nВы можете начать заново в любое время через основное меню.",
        parse_mode="HTML",
    )
    await callback.answer("Заполнение отменено")


@router.callback_query(F.data.startswith("grant:"))
async def grant_report_points(callback, sheets: SheetsService, db: Database, settings: Settings) -> None:
    actor = await current_leader(callback.from_user.id, sheets, settings, force_refresh=True)
    if not actor:
        await callback.answer("🔒 Выдавать баллы может только руководство.", show_alert=True)
        return
    try:
        report_id = int(callback.data.split(":", 1)[1])
    except (TypeError, ValueError):
        await callback.answer("Некорректный номер отчёта.", show_alert=True)
        return
    report = await db.get_report(report_id)
    if not report:
        await callback.answer("Отчёт не найден в журнале.", show_alert=True)
        return
    recipient = await sheets.find_by_nickname(report["nickname"])
    if not recipient:
        await callback.answer("Автор отчёта больше не найден в таблице.", show_alert=True)
        return
    if not await db.grant_points(report_id, settings.report_points, actor.telegram_id or callback.from_user.id, actor.nickname):
        await callback.answer("Баллы за этот отчёт уже были выданы.", show_alert=True)
        return
    try:
        await sheets.add_points(recipient, settings.report_points)
    except Exception:
        await db.cancel_point_grant(report_id)
        logger.exception("Failed to synchronize report points with Google Sheets", extra={"report_id": report_id})
        await callback.answer(
            "Google Таблица временно недоступна. Баллы не начислены — попробуйте ещё раз позже.",
            show_alert=True,
        )
        return
    source_text = callback.message.html_text or escape(callback.message.text or "")
    updated = (
        f"{source_text}\n\n"
        "✅ <b>Отчёт проверен</b>\n"
        f"Начислено: <b>{settings.report_points}</b> админ-балл(а)\n"
        f"Решение принял: <code>{escape(actor.nickname)}</code>"
    )
    try:
        await db.create_notification(
            int(report["telegram_user_id"]),
            "report_approved",
            "Баллы за отчёт начислены",
            f"За отчёт №{report_id} начислено {settings.report_points} АБ. Проверил: {actor.nickname}.",
            entity_type="report",
            entity_id=report_id,
        )
    except Exception:
        logger.exception("Не удалось создать уведомление о начислении", extra={"report_id": report_id})
    await callback.message.edit_text(updated, parse_mode="HTML")
    await callback.answer(f"✅ Начислено {settings.report_points} админ-балл(а)", show_alert=True)
