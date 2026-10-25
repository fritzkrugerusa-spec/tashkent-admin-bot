import pytest
import asyncio
import sqlite3
from pathlib import Path

from app.db import Database


def test_additive_financial_migration_applies_to_empty_sqlite_database():
    migration = Path(__file__).parents[1] / "migrations" / "001_additive_financial_security.sql"
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(migration.read_text(encoding="utf-8"))
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"purchase_events", "wallets", "wallet_transactions", "idempotency_keys", "outbox_events", "owner_sessions", "audit_events", "consumed_auth_payloads", "consumed_owner_totp_steps"} <= tables
    finally:
        connection.close()


@pytest.mark.asyncio
async def test_failed_purchase_is_retained_with_reconciliation_state(tmp_path):
    db = Database(str(tmp_path / "bot.sqlite3"))
    await db.init()

    assert await db.record_purchase(123, "vip", 5, "operation-1") is True
    await db.fail_purchase("operation-1", "sheets_timeout")

    purchase = await db.get_purchase_by_operation_key("operation-1")
    assert purchase["status"] == "requires_reconciliation"
    events = await db.purchase_events("operation-1")
    assert events[-1]["event_type"] == "failed"


@pytest.mark.asyncio
async def test_failed_operation_can_be_retried_without_deleting_history(tmp_path):
    db = Database(str(tmp_path / "bot.sqlite3"))
    await db.init()

    assert await db.record_purchase(123, "vip", 5, "operation-1") is True
    await db.fail_purchase("operation-1", "temporary_failure")
    assert await db.record_purchase(123, "vip", 5, "operation-1") is True

    assert (await db.get_purchase_by_operation_key("operation-1"))["status"] == "pending"
    assert len(await db.purchase_events("operation-1")) == 3


@pytest.mark.asyncio
async def test_wallet_purchase_is_atomic_and_prevents_concurrent_double_spend(tmp_path):
    db = Database(str(tmp_path / "wallet.sqlite3"))
    await db.init()
    async with db.connect() as connection:
        await connection.execute(
            "INSERT INTO wallets(telegram_user_id,balance_points) VALUES(?,?)",
            (123, 10),
        )
        await connection.commit()

    outcomes = await asyncio.gather(
        db.purchase_with_wallet(123, "vip-a", 10, "wallet-op-a"),
        db.purchase_with_wallet(123, "vip-b", 10, "wallet-op-b"),
    )

    assert sum(bool(item["created"]) for item in outcomes) == 1
    assert sum(item["status"] == "insufficient_points" for item in outcomes) == 1
    async with db.connect() as connection:
        row = await (await connection.execute(
            "SELECT balance_points FROM wallets WHERE telegram_user_id=?", (123,)
        )).fetchone()
        transactions = await (await connection.execute(
            "SELECT COUNT(*) AS count FROM wallet_transactions WHERE telegram_user_id=?", (123,)
        )).fetchone()
    assert row["balance_points"] == 0
    assert transactions["count"] == 1


@pytest.mark.asyncio
async def test_wallet_purchase_replay_is_idempotent_and_payload_mismatch_conflicts(tmp_path):
    db = Database(str(tmp_path / "wallet-idempotency.sqlite3"))
    await db.init()
    async with db.connect() as connection:
        await connection.execute("INSERT INTO wallets(telegram_user_id,balance_points) VALUES(?,?)", (123, 20))
        await connection.commit()

    first = await db.purchase_with_wallet(123, "vip", 7, "wallet-op-1")
    replay = await db.purchase_with_wallet(123, "vip", 7, "wallet-op-1")
    conflict = await db.purchase_with_wallet(123, "other", 7, "wallet-op-1")

    assert first["created"] is True
    assert replay["replayed"] is True
    assert replay["balance"] == 13
    assert conflict["status"] == "idempotency_conflict"
