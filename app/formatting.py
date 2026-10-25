from html import escape

from .models import Administrator, Product


STAT_LABELS = {
    "completed_norms": "Выполнено нормативов",
    "reprimands": "Выговоры",
    "inactives": "Неактивы",
    "warnings": "Предупреждения",
    "meetings": "Посещение собраний",
    "количество выполенных норм": "Выполнено нормативов",
    "количество выполненных норм": "Выполнено нормативов",
    "выговоры": "Выговоры",
    "неактивы": "Неактивы",
    "предупрежение": "Предупреждения",
    "предупреждения": "Предупреждения",
    "присуствеие на сообрание": "Посещение собраний",
    "присутствие на собрание": "Посещение собраний",
}


def stat_display_label(key: str) -> str:
    normalized = str(key).strip().casefold()
    return STAT_LABELS.get(normalized, f"• {str(key).strip().capitalize()}")


def format_welcome(admin: Administrator) -> str:
    return (
        f"👋 <b>Добро пожаловать, {escape(admin.nickname)}!</b>\n\n"
        f"Должность: <b>{escape(admin.position)}</b>\n"
        f"Уровень прав: <b>{escape(admin.admin_level)}</b>\n"
        f"Баланс: <b>{admin.points}</b> админ-баллов\n\n"
        "Здесь собраны ваша статистика, отчёты и магазин наград. "
        "Выберите нужный раздел на клавиатуре ниже."
    )


def format_statistics(admin: Administrator) -> str:
    lines = [
        "📊 <b>Статистика администратора</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"Игровой ник: <code>{escape(admin.nickname)}</code>",
        f"Должность: <b>{escape(admin.position)}</b>",
        f"Уровень прав: <b>{escape(admin.admin_level)}</b>",
        f"Дата назначения: <b>{escape(admin.appointed_at or 'не указана')}</b>",
        f"Админ-баллы: <b>{admin.points}</b>",
    ]
    stat_lines = []
    for label, value in admin.stats.items():
        if value.strip():
            display_label = stat_display_label(label)
            stat_lines.append(f"{escape(display_label)}: <b>{escape(value)}</b>")
    if stat_lines:
        lines.extend(["", "📈 <b>Рабочие показатели</b>", *stat_lines])
    lines.extend(["", "<i>Данные синхронизированы с таблицей администрации.</i>"])
    return "\n".join(lines)


def format_administration_list(admins: list[Administrator]) -> str:
    lines = [
        "👥 <b>Состав администрации</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"Всего активных: <b>{len(admins)}</b>",
        "",
    ]
    for index, admin in enumerate(admins, 1):
        username = admin.telegram_username.lstrip("@")
        contact = f"@{escape(username)}" if username else "<i>контакт не указан</i>"
        lines.append(f"<b>{index}.</b> <code>{escape(admin.nickname)}</code>")
        lines.append(f"   {escape(admin.position)} · {contact}")
    return "\n".join(lines)


def format_store(admin: Administrator, products: list[Product]) -> str:
    return (
        "🛍 <b>Магазин администрации</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Ваш баланс: <b>{admin.points}</b> админ-баллов\n"
        f"Доступно товаров: <b>{len(products)}</b>\n\n"
        "Выберите товар, чтобы посмотреть описание и подтвердить покупку."
    )


def format_product(product: Product, balance: int) -> str:
    stock = "без ограничений" if product.stock is None else str(product.stock)
    return (
        f"🎁 <b>{escape(product.name)}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"{escape(product.description or 'Описание не указано.')}\n\n"
        f"Цена: <b>{product.price_points}</b> админ-баллов\n"
        f"Остаток: <b>{stock}</b>\n"
        f"Ваш баланс: <b>{balance}</b>\n\n"
        "Подтвердите покупку или вернитесь в каталог."
    )


def parse_non_negative_int(value: str, maximum: int = 10000) -> int | None:
    value = value.strip()
    if not value.isdigit():
        return None
    parsed = int(value)
    return parsed if parsed <= maximum else None
