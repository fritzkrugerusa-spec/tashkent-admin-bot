import pytest

from app.config import Settings
from app.db import Database
from app.models import Administrator
from app.workers.outbox import OutboxWorker


class Sheets:
    def __init__(self):
        self.admin = Administrator(2, 101, "Junior", "Младший модератор", "1", "2025-01-01", 50, {})

    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        return self.admin if telegram_id == 101 else None

    async def update_position(self, row_number, nickname, expected_position, new_position):
        assert (row_number, nickname, expected_position) == (2, "Junior", "Младший модератор")
        self.admin = Administrator(2, 101, "Junior", new_position, "1", "2025-01-01", 50, {})
        return self.admin

    async def sync_points(self, telegram_id, expected_points, target_points):
        if telegram_id != self.admin.telegram_id or self.admin.points not in {expected_points, target_points}:
            return None
        self.admin = Administrator(2, 101, "Junior", self.admin.position, "1", "2025-01-01", target_points, {})
        return True


class Bot:
    def __init__(self):
        self.messages = []

    async def send_message(self, chat_id, text, **kwargs):
        self.messages.append((chat_id, text, kwargs))
        return type("Sent", (), {"message_id": 77})()


@pytest.mark.asyncio
async def test_outbox_worker_delivers_report_and_role_once(tmp_path):
    db = Database(str(tmp_path / "outbox.sqlite3"))
    await db.init()
    report = await db.create_report_outboxed(101, "Junior", 3, 2, 1, "report-worker-1")
    action = await db.create_staff_action_outboxed(
        operation_key="role-worker-001",
        target_user_id=101,
        target_nickname="Junior",
        old_position="Младший модератор",
        new_position="Модератор",
        reason="Verified promotion",
        actor_user_id=303,
        actor_nickname="Chief",
        target_row_number=2,
    )
    sheets = Sheets()
    bot = Bot()
    settings = Settings.model_construct(
        report_chat_id=-1001,
        report_thread_id=10,
        purchase_thread_id=11,
        enable_new_google_sync=True,
    )
    worker = OutboxWorker(db, sheets, bot, settings, clock=lambda: 1_800_000_000)

    assert await worker.process_once() == 2
    assert await worker.process_once() == 0
    assert len(bot.messages) == 1
    assert sheets.admin.position == "Модератор"
    assert (await db.get_report(int(report["id"])))["telegram_message_id"] == 77
    assert (await db.get_staff_action(int(action["id"])))["status"] == "success"
    async with db.connect() as connection:
        cursor = await connection.execute("SELECT status,attempts FROM outbox_events ORDER BY id")
        assert [(row["status"], row["attempts"]) for row in await cursor.fetchall()] == [
            ("delivered", 1),
            ("delivered", 1),
        ]


@pytest.mark.asyncio
async def test_wallet_reconciliation_is_read_only_and_reports_conflicts(tmp_path):
    db = Database(str(tmp_path / "reconcile.sqlite3"))
    await db.init()
    async with db.connect() as connection:
        await connection.executemany(
            "INSERT INTO wallets(telegram_user_id,balance_points) VALUES(?,?)",
            [(101, 40), (202, 7)],
        )
        await connection.commit()

    result = await db.wallet_reconciliation({101: 50, 303: 9})

    assert result["status"] == "CONFLICTS"
    assert result["conflicts"] == [{"telegram_id": 101, "database": 40, "sheets": 50, "difference": -10}]
    assert result["database_only"] == [202]
    assert result["sheets_only"] == [303]
    assert result["mutations"] == 0
    assert int((await db.get_wallet(101))["balance_points"]) == 40


@pytest.mark.asyncio
async def test_report_approval_sync_is_idempotent_absolute_compare_and_set(tmp_path):
    db = Database(str(tmp_path / "approval-outbox.sqlite3"))
    await db.init()
    report_id = await db.create_report(101, "Junior", 1, 1, 1)
    async with db.connect() as connection:
        await connection.execute("INSERT INTO wallets(telegram_user_id,balance_points) VALUES(101,50)")
        await connection.commit()
    decision = await db.decide_report(
        report_id,
        decision="approved",
        reason="Verified report",
        operation_key="approval-worker-1",
        actor_user_id=303,
        actor_nickname="Chief",
        points=1,
    )
    sheets = Sheets()
    settings = Settings.model_construct(enable_new_google_sync=True)
    worker = OutboxWorker(db, sheets, Bot(), settings, clock=lambda: 1_800_000_000)

    assert decision["balance"] == 51
    assert await worker.process_once() == 1
    assert sheets.admin.points == 51
    assert await worker.process_once() == 0
