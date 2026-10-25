from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
)


BTN_STATS = "Моя статистика"
BTN_REPORT = "Сообщить о ситуации"
BTN_ADMIN_LIST = "Список администрации"
BTN_STORE = "Магазин"
BTN_REVIEW = "🔎 Проверить статистику"
BTN_BROADCAST = "Вызов администрации"
BTN_CHANGE_POSITION = "Изменить должность"
BTN_OPEN_APP = "ADMIN BOT"
BTN_OPEN_OWNER = "👑 ПАНЕЛЬ ВЛАДЕЛЬЦА"

def mini_app_launch_keyboard(
    mini_app_url: str,
    *,
    owner_url: str | None = None,
) -> InlineKeyboardMarkup:
    """Launch via InlineKeyboardButton so Telegram supplies signed initData."""
    rows = [[
        InlineKeyboardButton(
            text=BTN_OPEN_APP,
            web_app=WebAppInfo(url=mini_app_url),
        )
    ]]
    if owner_url:
        rows.append([
            InlineKeyboardButton(
                text=BTN_OPEN_OWNER,
                web_app=WebAppInfo(url=owner_url),
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def grant_button(report_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⭐ Выдать баллы", callback_data=f"grant:{report_id}")]])


def fulfill_purchase_button(purchase_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Товар выдан", callback_data=f"purchase:fulfill:{purchase_id}")
    ]])


def admin_picker(admins: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"👤 {name}", callback_data=f"review:{nickname}")]
            for name, nickname in admins
        ]
    )


def product_picker(products: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"{name}", callback_data=f"product:{product_id}")]
            for product_id, name in products
        ]
    )


def report_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Отменить заполнение", callback_data="report:cancel")
    ]])


def product_actions(product_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Подтвердить покупку", callback_data=f"buy:{product_id}")],
        [InlineKeyboardButton(text="Вернуться в магазин", callback_data="store:back")],
    ])


def broadcast_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Отменить", callback_data="broadcast:cancel")
    ]])


def broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отправить", callback_data="broadcast:confirm")],
        [InlineKeyboardButton(text="Отменить", callback_data="broadcast:cancel")],
    ])


def broadcast_ack_keyboard(broadcast_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Я ознакомился", callback_data=f"broadcast:ack:{broadcast_id}")
    ]])


def broadcast_results_keyboard(broadcast_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Подтвердили", callback_data=f"broadcast:list:{broadcast_id}:ack"),
            InlineKeyboardButton(text="⏳ Ожидают", callback_data=f"broadcast:list:{broadcast_id}:pending"),
        ]
    ])


def broadcast_results_back_keyboard(broadcast_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅️ К результату", callback_data=f"broadcast:summary:{broadcast_id}")
    ]])


def staff_picker(
    admins: list[tuple[int, str, str]],
    page: int,
    total_pages: int,
) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"👤 {nickname} · {position}", callback_data=f"staff:select:{row_number}")]
        for row_number, nickname, position in admins
    ]
    navigation = []
    if page > 0:
        navigation.append(InlineKeyboardButton(text="⬅️", callback_data=f"staff:page:{page - 1}"))
    if page + 1 < total_pages:
        navigation.append(InlineKeyboardButton(text="➡️", callback_data=f"staff:page:{page + 1}"))
    if navigation:
        rows.append(navigation)
    rows.append([InlineKeyboardButton(text="✖️ Отменить", callback_data="staff:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def staff_positions_keyboard(positions: tuple[str, ...]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"📈 {position}", callback_data=f"staff:position:{index}")]
        for index, position in enumerate(positions)
    ]
    rows.append([InlineKeyboardButton(text="✖️ Отменить", callback_data="staff:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def staff_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить", callback_data="staff:confirm")],
        [InlineKeyboardButton(text="✖️ Отменить", callback_data="staff:cancel")],
    ])


def staff_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✖️ Отменить", callback_data="staff:cancel")
    ]])
