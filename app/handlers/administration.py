from aiogram import F, Router
from aiogram.fsm.context import FSMContext

from ..formatting import format_administration_list
from ..keyboards import BTN_ADMIN_LIST
from ..services.sheets import SheetsService
from .common import finish_flow, require_admin, show_result

router = Router()


@router.message(F.text.in_({BTN_ADMIN_LIST, "Список администрации"}))
async def administration_list(message, state: FSMContext, sheets: SheetsService) -> None:
    admin = await require_admin(message, sheets)
    if not admin:
        return
    await finish_flow(state)
    admins = [item for item in await sheets.list_admins() if item.is_active]
    await show_result(message, state, format_administration_list(admins))
