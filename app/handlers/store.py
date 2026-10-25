from html import escape
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from ..db import Database
from ..config import Settings
from ..formatting import format_product, format_store
from ..keyboards import BTN_STORE, product_actions, product_picker
from ..services.sheets import SheetsService
from .common import current_leader, finish_flow, require_admin, show_result

router = Router()
logger = logging.getLogger(__name__)


def available_products(products):
    return [product for product in products if product.is_active and (product.stock is None or product.stock > 0)]


@router.message(F.text.in_({BTN_STORE, "Магазин"}))
async def store(message: Message, state: FSMContext, sheets: SheetsService) -> None:
    admin = await require_admin(message, sheets)
    if not admin:
        return
    await finish_flow(state)
    products = available_products(await sheets.list_products())
    if not products:
        await show_result(
            message,
            state,
            "<b>Магазин администрации</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"⭐ Ваш баланс: <b>{admin.points}</b> админ-баллов\n\n"
            "Сейчас доступных товаров нет. Загляните немного позже.",
        )
        return
    buttons = [(product.product_id, f"{product.name} — {product.price_points} б.") for product in products]
    await show_result(message, state, format_store(admin, products), product_picker(buttons))


@router.callback_query(F.data.startswith("product:"))
async def product_info(callback, sheets: SheetsService) -> None:
    admin = await sheets.find_by_telegram_id(callback.from_user.id)
    if not admin:
        await callback.answer("🔒 Доступ к магазину закрыт.", show_alert=True)
        return
    product_id = callback.data.split(":", 1)[1]
    products = await sheets.list_products()
    product = next((item for item in products if item.product_id == product_id and item.is_active), None)
    if not product:
        await callback.answer("Этот товар больше недоступен.", show_alert=True)
        return
    if admin.points < product.price_points:
        await callback.answer(
            f"Не хватает {product.price_points - admin.points} админ-балл(а).",
            show_alert=True,
        )
        return
    await callback.message.edit_text(
        format_product(product, admin.points),
        reply_markup=product_actions(product.product_id),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "store:back")
async def back_to_store(callback, sheets: SheetsService) -> None:
    admin = await sheets.find_by_telegram_id(callback.from_user.id)
    if not admin:
        await callback.answer("🔒 Доступ к магазину закрыт.", show_alert=True)
        return
    products = available_products(await sheets.list_products())
    buttons = [(product.product_id, f"{product.name} — {product.price_points} б.") for product in products]
    await callback.message.edit_text(
        format_store(admin, products),
        reply_markup=product_picker(buttons) if products else None,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("buy:"))
async def buy_product(
    callback,
    sheets: SheetsService,
    db: Database,
    settings: Settings,
) -> None:
    admin = await sheets.find_by_telegram_id(callback.from_user.id)

    if not admin:
        await callback.answer(
            "🔒 Доступ к магазину закрыт.",
            show_alert=True,
        )
        return

    product_id = callback.data.split(":", 1)[1]

    product = next(
        (
            item
            for item in await sheets.list_products()
            if item.product_id == product_id and item.is_active
        ),
        None,
    )

    if not product:
        await callback.answer(
            "Этот товар больше недоступен.",
            show_alert=True,
        )
        return

    if admin.points < product.price_points:
        missing_points = product.price_points - admin.points

        await callback.answer(
            f"Не хватает {missing_points} админ-балл(а).",
            show_alert=True,
        )
        return

    operation_key = (
        f"buy:{callback.from_user.id}:"
        f"{product.product_id}:{callback.message.message_id}"
    )

    purchase_recorded = await db.record_purchase(
        admin.telegram_id or callback.from_user.id,
        product.product_id,
        product.price_points,
        operation_key,
    )

    if not purchase_recorded:
        await callback.answer(
            "Эта покупка уже была обработана.",
            show_alert=True,
        )
        return

    try:
        new_balance = await sheets.spend_points(
            callback.from_user.id,
            product.price_points,
        )
    except Exception:
        await db.cancel_purchase(operation_key)

        logger.exception(
            "Не удалось списать баллы из Google Таблицы",
            extra={
                "telegram_user_id": callback.from_user.id,
                "product_id": product.product_id,
            },
        )

        await callback.answer(
            "Google Таблица временно недоступна. "
            "Баллы не списаны — попробуйте позже.",
            show_alert=True,
        )
        return

    if new_balance is None:
        await db.cancel_purchase(operation_key)

        await callback.answer(
            "Недостаточно баллов или администратор больше не активен. "
            "Откройте магазин заново.",
            show_alert=True,
        )
        return

    if callback.from_user.username:
        telegram_username = f"@{callback.from_user.username}"
    else:
        telegram_username = "не указан"

    purchase_report = (
        "🛒 <b>Новая покупка в магазине</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Администратор: <b>{escape(admin.nickname)}</b>\n"
        f"Должность: <b>{escape(admin.position)}</b>\n"
        f"Telegram: <b>{escape(telegram_username)}</b>\n"
        f"Telegram ID: <code>{callback.from_user.id}</code>\n\n"
        f"Товар: <b>{escape(product.name)}</b>\n"
        f"ID товара: <code>{escape(product.product_id)}</code>\n"
        f"Стоимость: <b>{product.price_points}</b> админ-баллов\n"
        f"Остаток баллов: <b>{new_balance}</b>\n\n"
        "📌 <b>Руководству:</b> выдайте товар администратору."
    )

    try:
        await callback.bot.send_message(
            chat_id=settings.report_chat_id,
            message_thread_id=settings.purchase_thread_id,
            text=purchase_report,
            parse_mode="HTML",
        )
    except Exception:
        logger.exception(
            "Не удалось отправить отчёт о покупке",
            extra={
                "telegram_user_id": callback.from_user.id,
                "product_id": product.product_id,
                "purchase_thread_id": settings.purchase_thread_id,
            },
        )

        # Возвращаем баллы, если заявка руководству не отправилась.
        try:
            await sheets.add_points(admin, product.price_points)
            await db.cancel_purchase(operation_key)
        except Exception:
            logger.exception(
                "Не удалось автоматически вернуть баллы"
            )

            await callback.answer(
                "Заявка не отправлена и автоматический возврат "
                "баллов не выполнен. Обратитесь к руководству.",
                show_alert=True,
            )
            return

        await callback.answer(
            "Заявка руководству не отправлена. "
            "Покупка отменена, баллы возвращены.",
            show_alert=True,
        )
        return

    await callback.message.edit_text(
        "✅ <b>Покупка успешно оформлена</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Товар: <b>{escape(product.name)}</b>\n"
        f"Списано: <b>{product.price_points}</b> админ-баллов\n"
        f"Новый баланс: <b>{new_balance}</b>\n\n"
        "📨 Заявка автоматически отправлена руководству.\n"
        "Ожидайте выдачи товара.",
        parse_mode="HTML",
    )

    await callback.answer(
        "Покупка оформлена",
        show_alert=True,
    )


@router.callback_query(F.data.startswith("purchase:fulfill:"))
async def fulfill_purchase(callback, sheets: SheetsService, db: Database, settings: Settings) -> None:
    leader = await current_leader(callback.from_user.id, sheets, settings, force_refresh=True)
    if leader is None:
        await callback.answer("Подтвердить выдачу может только руководство.", show_alert=True)
        return
    try:
        purchase_id = int(callback.data.rsplit(":", 1)[1])
    except (TypeError, ValueError):
        await callback.answer("Некорректный номер покупки.", show_alert=True)
        return
    purchase = await db.fulfill_purchase(purchase_id, leader.nickname)
    if purchase is None:
        await callback.answer("Покупка уже обработана или не найдена.", show_alert=True)
        return
    products = await sheets.list_products()
    product = next((item for item in products if item.product_id == purchase["product_id"]), None)
    product_name = product.name if product else purchase["product_id"]
    await db.create_notification(
        int(purchase["telegram_user_id"]),
        "purchase_fulfilled",
        "Товар выдан",
        f"Покупка «{product_name}» выполнена. Подтвердил: {leader.nickname}.",
        entity_type="purchase",
        entity_id=purchase_id,
    )
    source_text = callback.message.html_text or escape(callback.message.text or "")
    await callback.message.edit_text(
        f"{source_text}\n\n✅ <b>Товар выдан</b>\nПодтвердил: <code>{escape(leader.nickname)}</code>",
        parse_mode="HTML",
    )
    await callback.answer("Выдача подтверждена", show_alert=True)
