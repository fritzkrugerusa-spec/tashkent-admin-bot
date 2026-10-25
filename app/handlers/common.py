from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Message

from ..config import Settings
from ..models import Administrator
from ..services.sheets import SheetsService


async def current_admin(message: Message, sheets: SheetsService) -> Administrator | None:
    return await sheets.find_by_telegram_id(message.from_user.id)


async def require_admin(message: Message, sheets: SheetsService) -> Administrator | None:
    admin = await current_admin(message, sheets)
    if not admin:
        await message.answer(
            "🔒 <b>Доступ закрыт</b>\n\n"
            "Ваш Telegram ID не найден среди действующей администрации. "
            "Если это ошибка, обратитесь к руководству и проверьте колонку «Телеграм ID» в таблице.\n\n"
            f"Ваш Telegram ID: <code>{message.from_user.id}</code>",
            parse_mode="HTML",
        )
        return None
    return admin


async def current_leader(
    telegram_id: int,
    sheets: SheetsService,
    settings: Settings,
    *,
    force_refresh: bool = True,
) -> Administrator | None:
    admin = await sheets.find_by_telegram_id(telegram_id, force_refresh=force_refresh)
    if admin is None or admin.position not in settings.leadership_roles:
        return None
    return admin


async def require_leadership(
    message: Message,
    sheets: SheetsService,
    settings: Settings,
) -> Administrator | None:
    leader = await current_leader(message.from_user.id, sheets, settings)
    if leader is None:
        await message.answer(
            "🔒 <b>Доступ закрыт</b>\n\n"
            "Эта функция доступна только действующему руководству сервера 92.",
            parse_mode="HTML",
        )
    return leader


async def show_result(message: Message, state: FSMContext, text: str, reply_markup=None) -> None:
    data = await state.get_data()
    result_message_id = data.get("result_message_id")
    if result_message_id:
        try:
            await message.bot.edit_message_text(text, chat_id=message.chat.id, message_id=result_message_id, parse_mode="HTML", reply_markup=reply_markup)
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
    result = await message.answer(text, parse_mode="HTML", reply_markup=reply_markup)
    await state.update_data(result_message_id=result.message_id)


async def finish_flow(state: FSMContext) -> None:
    data = await state.get_data()
    result_message_id = data.get("result_message_id")
    await state.clear()
    if result_message_id:
        await state.update_data(result_message_id=result_message_id)
