import pytest

from app.db import Database


@pytest.mark.asyncio
async def test_database_initializes_without_double_start(tmp_path):
    db = Database(str(tmp_path / "bot.sqlite3"))
    await db.init()
    report_id = await db.create_report(123, "Test_Admin", 1, 2, 3)
    assert report_id == 1
    assert await db.grant_points(report_id, 1, 999, "Leader") is True

    cooldown_report, retry_after = await db.create_report_with_cooldown(123, "Test_Admin", 1, 2, 3)
    assert cooldown_report is None
    assert 1 <= retry_after <= 1800
    other_report, retry_after = await db.create_report_with_cooldown(456, "Other_Admin", 1, 2, 3)
    assert other_report is not None
    assert retry_after == 0
    assert await db.grant_points(report_id, 1, 999, "Leader") is False
    await db.cancel_point_grant(report_id)
    assert await db.grant_points(report_id, 1, 999, "Leader") is True

    assert await db.record_purchase(123, "vip", 5, "operation-1") is True
    assert await db.record_purchase(123, "vip", 5, "operation-1") is False
    purchase = await db.get_purchase_by_operation_key("operation-1")
    assert purchase["status"] == "pending"
    assert (await db.fulfill_purchase(purchase["id"], "Leader"))["status"] == "fulfilled"
    assert await db.fulfill_purchase(purchase["id"], "Leader") is None
    await db.cancel_purchase("operation-1")
    assert (await db.get_purchase_by_operation_key("operation-1"))["status"] == "fulfilled"
    assert await db.record_purchase(123, "vip", 5, "operation-1") is False


@pytest.mark.asyncio
async def test_broadcast_is_idempotent_and_tracks_recipients(tmp_path):
    db = Database(str(tmp_path / "bot.sqlite3"))
    await db.init()

    broadcast_id = await db.create_broadcast("broadcast-1", 900, "Leader", "Сбор в 20:00")
    assert broadcast_id == 1
    assert await db.create_broadcast("broadcast-1", 900, "Leader", "Повтор") is None

    inserted = await db.add_broadcast_recipients(
        broadcast_id,
        [(101, "First_Admin"), (101, "Duplicate"), (202, "Second_Admin")],
    )
    assert inserted == 2
    assert await db.claim_broadcast(broadcast_id) is True
    assert await db.claim_broadcast(broadcast_id) is False

    await db.set_broadcast_recipient_status(broadcast_id, 101, "sent")
    await db.set_broadcast_recipient_status(broadcast_id, 202, "failed", "bot blocked")
    summary = await db.complete_broadcast(broadcast_id)
    assert summary["recipient_count"] == 2
    assert summary["success_count"] == 1
    assert summary["failed_count"] == 1

    assert await db.acknowledge_broadcast(broadcast_id, 101) is True
    assert await db.acknowledge_broadcast(broadcast_id, 101) is False
    assert await db.acknowledge_broadcast(broadcast_id, 999) is False


@pytest.mark.asyncio
async def test_staff_action_operation_key_prevents_duplicate_change(tmp_path):
    db = Database(str(tmp_path / "bot.sqlite3"))
    await db.init()

    action_id = await db.create_staff_action(
        operation_key="staff-1",
        target_user_id=101,
        target_nickname="Admin_Test",
        old_position="Хелпер",
        new_position="Администратор",
        reason="Выполнение нормативов",
        actor_user_id=900,
        actor_nickname="Leader",
    )
    assert action_id == 1
    assert await db.create_staff_action(
        operation_key="staff-1",
        target_user_id=101,
        target_nickname="Admin_Test",
        old_position="Хелпер",
        new_position="Администратор",
        reason="Повтор",
        actor_user_id=900,
        actor_nickname="Leader",
    ) is None

    await db.finish_staff_action(action_id, "success", notification_status="failed", error_text="bot blocked")
    action = await db.get_staff_action(action_id)
    assert action["status"] == "success"
    assert action["notification_status"] == "failed"


@pytest.mark.asyncio
async def test_notifications_are_private_and_can_be_marked_read(tmp_path):
    db = Database(str(tmp_path / "bot.sqlite3"))
    await db.init()

    notification_id = await db.create_notification(
        101,
        "broadcast",
        "Вызов администрации",
        "Сбор в 20:00",
        entity_type="broadcast",
        entity_id=7,
    )
    await db.create_notification(202, "purchase", "Покупка", "Заявка принята")

    rows = await db.list_notifications(101)
    assert [row["id"] for row in rows] == [notification_id]
    assert rows[0]["read_at"] is None
    assert await db.mark_notification_read(notification_id, 202) is None

    updated = await db.mark_notification_read(notification_id, 101)
    assert updated["entity_type"] == "broadcast"
    assert updated["entity_id"] == 7
    assert (await db.list_notifications(101))[0]["read_at"] is not None
