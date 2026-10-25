from __future__ import annotations

import asyncio
from html import escape
import json
import logging
import time
from typing import Any, Callable

from ..keyboards import fulfill_purchase_button, grant_button


logger = logging.getLogger(__name__)


class OutboxWorker:
    """Deliver committed side effects with bounded, idempotency-aware retries."""

    def __init__(self, db: Any, sheets: Any, bot: Any, settings: Any, *, clock: Callable[[], int | float] = time.time):
        self.db = db
        self.sheets = sheets
        self.bot = bot
        self.settings = settings
        self.clock = clock
        self.processed_total = 0
        self.failed_total = 0
        self.last_success_at: int | None = None
        self.last_error: str | None = None

    async def process_once(self, *, limit: int = 20) -> int:
        rows = await self.db.claim_outbox_batch(int(self.clock()), limit=limit)
        for row in rows:
            event_id = int(row["id"])
            try:
                payload = json.loads(row["payload_json"])
                if not isinstance(payload, dict):
                    raise ValueError("invalid outbox payload")
                await self._deliver(str(row["event_type"]), payload)
                await self.db.complete_outbox_event(event_id)
                self.processed_total += 1
                self.last_success_at = int(self.clock())
            except Exception as error:
                self.failed_total += 1
                self.last_error = type(error).__name__
                logger.exception("Outbox delivery failed: event_id=%s event_type=%s", event_id, row["event_type"])
                await self.db.retry_outbox_event(event_id, type(error).__name__, int(self.clock()), int(row["attempts"]))
        return len(rows)

    async def run(self, *, poll_seconds: float = 2.0) -> None:
        while True:
            try:
                processed = await self.process_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Outbox polling failed")
                processed = 0
            await asyncio.sleep(0 if processed else max(0.25, min(float(poll_seconds), 60.0)))

    def diagnostics(self) -> dict[str, Any]:
        return {
            "status": "ATTENTION_REQUIRED" if self.last_error else "RUNNING",
            "processed_total": self.processed_total,
            "failed_total": self.failed_total,
            "last_success_at": self.last_success_at,
            "last_error_type": self.last_error,
        }

    async def _deliver(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == "report.created":
            await self._deliver_report(payload)
            return
        if event_type == "purchase.created":
            await self._deliver_purchase(payload)
            return
        if event_type == "role.change_requested":
            await self._deliver_role_change(payload)
            return
        if event_type == "report.approved":
            await self._deliver_report_approval(payload)
            return
        raise ValueError("unsupported outbox event")

    async def _deliver_report(self, payload: dict[str, Any]) -> None:
        report_id = int(payload["report_id"])
        report = await self.db.get_report(report_id)
        if report is None:
            raise LookupError("report missing")
        if report["telegram_message_id"] is not None:
            return
        text = (
            "📡 <b>Отчёт о ситуации на сервере №92</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"👤 Отправил: <code>{escape(str(report['nickname']))}</code>\n"
            f"Администраторов онлайн: <b>{int(report['admins_online'])}</b>\n"
            f"Хелперов онлайн: <b>{int(report['helpers_online'])}</b>\n"
            f"Лидеров онлайн: <b>{int(report['leaders_online'])}</b>\n\n"
            "<i>Ожидает проверки руководством.</i>"
        )
        sent = await self.bot.send_message(
            self.settings.report_chat_id,
            text,
            message_thread_id=self.settings.report_thread_id,
            reply_markup=grant_button(report_id),
            parse_mode="HTML",
        )
        await self.db.set_report_message(report_id, int(sent.message_id))

    async def _deliver_purchase(self, payload: dict[str, Any]) -> None:
        purchase_id = int(payload["purchase_id"])
        user_id = int(payload["user_id"])
        purchase = await self.db.get_purchase(purchase_id, user_id)
        if purchase is None:
            raise LookupError("purchase missing")
        products = await self.sheets.list_products(force_refresh=True)
        product = next((item for item in products if item.product_id == purchase["product_id"]), None)
        product_name = product.name if product is not None else str(purchase["product_id"])
        text = (
            "<b>Новая защищённая покупка</b>\n\n"
            f"Telegram ID: <code>{user_id}</code>\n"
            f"Товар: <b>{escape(product_name)}</b>\n"
            f"Стоимость: <b>{int(purchase['price_points'])}</b> админ-баллов\n\n"
            "<b>Руководству:</b> выдайте товар администратору."
        )
        await self.bot.send_message(
            self.settings.report_chat_id,
            text,
            message_thread_id=self.settings.purchase_thread_id,
            reply_markup=fulfill_purchase_button(purchase_id),
            parse_mode="HTML",
        )

    async def _deliver_role_change(self, payload: dict[str, Any]) -> None:
        if not self.settings.enable_new_google_sync:
            raise RuntimeError("role sync disabled")
        action_id = int(payload["action_id"])
        target_id = int(payload["target_user_id"])
        current = await self.sheets.find_by_telegram_id(target_id, force_refresh=True)
        if current is None:
            await self.db.finish_staff_action(action_id, "requires_reconciliation", error_text="target missing")
            raise LookupError("role target missing")
        new_position = str(payload["new_position"])
        if current.position == new_position:
            await self.db.finish_staff_action(action_id, "success", notification_status="already_applied")
            return
        if current.position != str(payload["old_position"]):
            await self.db.finish_staff_action(action_id, "requires_reconciliation", error_text="stale role data")
            raise RuntimeError("stale role data")
        updated = await self.sheets.update_position(
            int(payload["target_row_number"]),
            str(payload["target_nickname"]),
            str(payload["old_position"]),
            new_position,
        )
        if updated is None:
            await self.db.finish_staff_action(action_id, "requires_reconciliation", error_text="compare-and-set failed")
            raise RuntimeError("role compare-and-set failed")
        await self.db.create_notification(
            target_id,
            "position",
            "Должность изменена",
            f"{payload['old_position']} → {new_position}.",
            entity_type="staff_action",
            entity_id=action_id,
        )
        await self.db.finish_staff_action(action_id, "success", notification_status="created")

    async def _deliver_report_approval(self, payload: dict[str, Any]) -> None:
        if not self.settings.enable_new_google_sync:
            raise RuntimeError("points sync disabled")
        synced = await self.sheets.sync_points(
            int(payload["user_id"]),
            int(payload["expected_points"]),
            int(payload["target_points"]),
        )
        if synced is not True:
            raise RuntimeError("points reconciliation required")
