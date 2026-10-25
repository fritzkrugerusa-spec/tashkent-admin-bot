from contextlib import suppress

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardRemove

from ..config import Settings
from ..keyboards import (
    BTN_ADMIN_LIST,
    BTN_BROADCAST,
    BTN_CHANGE_POSITION,
    BTN_REPORT,
    BTN_REVIEW,
    BTN_STATS,
    BTN_STORE,
    mini_app_launch_keyboard,
)

router = Router()


@router.message(CommandStart())
async def start(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    keyboard_cleanup = await message.answer(
        "Открываем панель…",
        reply_markup=ReplyKeyboardRemove(),
    )
    with suppress(TelegramAPIError):
        await keyboard_cleanup.delete()
    if settings.mini_app_is_configured:
        await message.answer(
            "<b>Панель администрации сервера TASHKENT</b>\n\n"
            "Нажмите кнопку ниже. Доступ к данным приложение проверит автоматически.",
            reply_markup=mini_app_launch_keyboard(settings.mini_app_public_url),
            parse_mode="HTML",
        )
        return
    await message.answer("Приложение временно недоступно. Попробуйте позже.")


@router.message(F.text.startswith("/"))
async def command_fallback(message: Message, state: FSMContext, settings: Settings) -> None:
    await start(message, state, settings)


@router.message(F.text.in_({
    BTN_STATS,
    BTN_REPORT,
    BTN_ADMIN_LIST,
    BTN_STORE,
    BTN_REVIEW,
    BTN_BROADCAST,
    BTN_CHANGE_POSITION,
    "Сообщить о ситуации на сервере",
}))
async def legacy_button_fallback(message: Message, state: FSMContext, settings: Settings) -> None:
    await start(message, state, settings)
