import aiosqlite
from contextlib import asynccontextmanager
import hashlib
import json


class Database:
    def __init__(self, path: str):
        self.path = path

    @asynccontextmanager
    async def connect(self):
        """Open SQLite before configuring connection-specific properties."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA foreign_keys = ON")
            yield db

    async def init(self) -> None:
        async with self.connect() as db:
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_user_id INTEGER NOT NULL,
                    nickname TEXT NOT NULL,
                    admins_online INTEGER NOT NULL,
                    helpers_online INTEGER NOT NULL,
                    leaders_online INTEGER NOT NULL,
                    telegram_message_id INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS point_grants (
                    report_id INTEGER PRIMARY KEY REFERENCES reports(id),
                    points INTEGER NOT NULL,
                    granted_by_user_id INTEGER NOT NULL,
                    granted_by_nickname TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS report_decisions (
                    report_id INTEGER PRIMARY KEY REFERENCES reports(id),
                    decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
                    reason TEXT NOT NULL,
                    operation_key TEXT NOT NULL UNIQUE,
                    actor_user_id INTEGER NOT NULL,
                    actor_nickname TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS purchases (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_user_id INTEGER NOT NULL,
                    product_id TEXT NOT NULL,
                    price_points INTEGER NOT NULL,
                    operation_key TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(telegram_user_id, product_id, operation_key)
                );
                CREATE TABLE IF NOT EXISTS purchase_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    operation_key TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    detail TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_purchase_events_operation
                    ON purchase_events(operation_key, id);
                CREATE TABLE IF NOT EXISTS wallets (
                    telegram_user_id INTEGER PRIMARY KEY,
                    balance_points INTEGER NOT NULL CHECK(balance_points >= 0),
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS wallet_transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_user_id INTEGER NOT NULL,
                    operation_key TEXT NOT NULL UNIQUE,
                    amount_points INTEGER NOT NULL CHECK(amount_points <> 0),
                    transaction_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS idempotency_keys (
                    scope TEXT NOT NULL,
                    operation_key TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(scope, operation_key)
                );
                CREATE TABLE IF NOT EXISTS outbox_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_key TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    delivered_at TEXT
                );
                CREATE TABLE IF NOT EXISTS owner_sessions (
                    token_hash TEXT PRIMARY KEY,
                    csrf_hash TEXT NOT NULL,
                    telegram_user_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    revoked_at INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_owner_sessions_user
                    ON owner_sessions(telegram_user_id, expires_at);
                CREATE TABLE IF NOT EXISTS api_sessions (
                    token_hash TEXT PRIMARY KEY,
                    csrf_hash TEXT NOT NULL,
                    telegram_user_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    revoked_at INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_api_sessions_user
                    ON api_sessions(telegram_user_id, expires_at);
                CREATE TABLE IF NOT EXISTS consumed_auth_payloads (
                    payload_hash TEXT PRIMARY KEY,
                    expires_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_consumed_auth_payloads_expiry
                    ON consumed_auth_payloads(expires_at);
                CREATE TABLE IF NOT EXISTS consumed_owner_totp_steps (
                    telegram_user_id INTEGER NOT NULL,
                    time_step INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    PRIMARY KEY(telegram_user_id,time_step)
                );
                CREATE INDEX IF NOT EXISTS idx_consumed_owner_totp_expiry
                    ON consumed_owner_totp_steps(expires_at);
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    actor_id INTEGER,
                    target_id TEXT,
                    request_id TEXT NOT NULL,
                    result TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_audit_events_created
                    ON audit_events(id DESC);
                CREATE INDEX IF NOT EXISTS idx_audit_events_type
                    ON audit_events(event_type, id DESC);
                CREATE TABLE IF NOT EXISTS broadcasts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    operation_key TEXT NOT NULL UNIQUE,
                    author_user_id INTEGER NOT NULL,
                    author_nickname TEXT NOT NULL,
                    message_text TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'prepared',
                    recipient_count INTEGER NOT NULL DEFAULT 0,
                    success_count INTEGER NOT NULL DEFAULT 0,
                    failed_count INTEGER NOT NULL DEFAULT 0,
                    skipped_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS broadcast_recipients (
                    broadcast_id INTEGER NOT NULL REFERENCES broadcasts(id) ON DELETE CASCADE,
                    telegram_user_id INTEGER NOT NULL,
                    nickname TEXT NOT NULL,
                    delivery_status TEXT NOT NULL DEFAULT 'pending',
                    error_text TEXT,
                    sent_at TEXT,
                    acknowledged_at TEXT,
                    PRIMARY KEY (broadcast_id, telegram_user_id)
                );
                CREATE INDEX IF NOT EXISTS idx_broadcast_recipients_status
                    ON broadcast_recipients(broadcast_id, delivery_status);
                CREATE TABLE IF NOT EXISTS staff_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    operation_key TEXT NOT NULL UNIQUE,
                    target_user_id INTEGER,
                    target_nickname TEXT NOT NULL,
                    old_position TEXT NOT NULL,
                    new_position TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    actor_user_id INTEGER NOT NULL,
                    actor_nickname TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    notification_status TEXT NOT NULL DEFAULT 'pending',
                    error_text TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    completed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_staff_actions_target
                    ON staff_actions(target_nickname, created_at);
                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_user_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    message_text TEXT NOT NULL,
                    entity_type TEXT,
                    entity_id INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    read_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_notifications_user_created
                    ON notifications(telegram_user_id, created_at DESC, id DESC);
                """
            )
            purchase_columns = {
                row[1] for row in await (await db.execute("PRAGMA table_info(purchases)")).fetchall()
            }
            if "status" not in purchase_columns:
                await db.execute("ALTER TABLE purchases ADD COLUMN status TEXT NOT NULL DEFAULT 'pending'")
            if "fulfilled_by_nickname" not in purchase_columns:
                await db.execute("ALTER TABLE purchases ADD COLUMN fulfilled_by_nickname TEXT")
            if "fulfilled_at" not in purchase_columns:
                await db.execute("ALTER TABLE purchases ADD COLUMN fulfilled_at TEXT")
            report_columns = {
                row[1] for row in await (await db.execute("PRAGMA table_info(reports)")).fetchall()
            }
            if "operation_key" not in report_columns:
                await db.execute("ALTER TABLE reports ADD COLUMN operation_key TEXT")
            await db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_reports_operation_key "
                "ON reports(operation_key) WHERE operation_key IS NOT NULL"
            )
            outbox_columns = {
                row[1] for row in await (await db.execute("PRAGMA table_info(outbox_events)")).fetchall()
            }
            if "available_at" not in outbox_columns:
                await db.execute("ALTER TABLE outbox_events ADD COLUMN available_at INTEGER NOT NULL DEFAULT 0")
            if "last_error" not in outbox_columns:
                await db.execute("ALTER TABLE outbox_events ADD COLUMN last_error TEXT")
            await db.commit()

    async def create_report(self, user_id: int, nickname: str, admins: int, helpers: int, leaders: int) -> int:
        async with self.connect() as db:
            cursor = await db.execute(
                "INSERT INTO reports(telegram_user_id,nickname,admins_online,helpers_online,leaders_online) VALUES(?,?,?,?,?)",
                (user_id, nickname, admins, helpers, leaders),
            )
            await db.commit()
            return int(cursor.lastrowid)

    async def create_report_with_cooldown(
        self,
        user_id: int,
        nickname: str,
        admins: int,
        helpers: int,
        leaders: int,
        cooldown_seconds: int = 1800,
    ) -> tuple[int | None, int]:
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT CAST(strftime('%s','now') - strftime('%s',created_at) AS INTEGER) AS age "
                "FROM reports WHERE telegram_user_id=? ORDER BY id DESC LIMIT 1",
                (user_id,),
            )
            last_report = await cursor.fetchone()
            age = int(last_report["age"] or 0) if last_report is not None else cooldown_seconds
            if age < cooldown_seconds:
                await db.rollback()
                return None, cooldown_seconds - max(age, 0)
            cursor = await db.execute(
                "INSERT INTO reports(telegram_user_id,nickname,admins_online,helpers_online,leaders_online) VALUES(?,?,?,?,?)",
                (user_id, nickname, admins, helpers, leaders),
            )
            await db.commit()
            return int(cursor.lastrowid), 0

    async def create_report_outboxed(
        self,
        user_id: int,
        nickname: str,
        admins: int,
        helpers: int,
        leaders: int,
        operation_key: str,
    ) -> dict[str, int | bool | str]:
        """Create one report and its delivery event in the same transaction."""
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT id,telegram_user_id,admins_online,helpers_online,leaders_online FROM reports WHERE operation_key=?",
                (operation_key,),
            )
            existing = await cursor.fetchone()
            if existing is not None:
                same_request = (
                    int(existing["telegram_user_id"]) == user_id
                    and int(existing["admins_online"]) == admins
                    and int(existing["helpers_online"]) == helpers
                    and int(existing["leaders_online"]) == leaders
                )
                await db.commit()
                return {
                    "id": int(existing["id"]),
                    "created": False,
                    "status": "pending" if same_request else "idempotency_conflict",
                }
            cursor = await db.execute(
                "SELECT CAST(strftime('%s','now') - strftime('%s',created_at) AS INTEGER) AS age "
                "FROM reports WHERE telegram_user_id=? ORDER BY id DESC LIMIT 1",
                (user_id,),
            )
            latest = await cursor.fetchone()
            if latest is not None and int(latest["age"] or 0) < 1800:
                age = max(0, int(latest["age"] or 0))
                await db.rollback()
                return {"id": 0, "created": False, "status": "cooldown", "retry_after": 1800 - age}
            cursor = await db.execute(
                "INSERT INTO reports(telegram_user_id,nickname,admins_online,helpers_online,leaders_online,operation_key) "
                "VALUES(?,?,?,?,?,?)",
                (user_id, nickname, admins, helpers, leaders, operation_key),
            )
            report_id = int(cursor.lastrowid)
            payload = json.dumps(
                {"report_id": report_id, "user_id": user_id},
                separators=(",", ":"),
            )
            await db.execute(
                "INSERT INTO outbox_events(event_key,event_type,payload_json) VALUES(?,?,?)",
                (f"report:{operation_key}", "report.created", payload),
            )
            await db.commit()
            return {"id": report_id, "created": True, "status": "pending"}

    async def claim_auth_payload(self, payload_hash: str, now: int, expires_at: int) -> bool:
        """Consume one validated Telegram initData signature exactly once."""
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            await db.execute("DELETE FROM consumed_auth_payloads WHERE expires_at<=?", (now,))
            cursor = await db.execute(
                "INSERT OR IGNORE INTO consumed_auth_payloads(payload_hash,expires_at) VALUES(?,?)",
                (payload_hash, expires_at),
            )
            if cursor.rowcount != 1:
                await db.rollback()
                return False
            await db.commit()
            return True

    async def set_report_message(self, report_id: int, message_id: int) -> None:
        async with self.connect() as db:
            await db.execute("UPDATE reports SET telegram_message_id=? WHERE id=?", (message_id, report_id))
            await db.commit()

    async def get_report(self, report_id: int):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT r.*, COALESCE(d.decision,CASE WHEN g.report_id IS NULL THEN 'pending' ELSE 'approved' END) AS status "
                "FROM reports r LEFT JOIN point_grants g ON g.report_id=r.id "
                "LEFT JOIN report_decisions d ON d.report_id=r.id WHERE r.id=?",
                (report_id,),
            )
            return await cursor.fetchone()

    async def list_reports(self, *, telegram_user_id: int | None = None, limit: int = 50, offset: int = 0):
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, min(int(offset), 1_000_000))
        async with self.connect() as db:
            if telegram_user_id is None:
                cursor = await db.execute(
                    "SELECT r.*, COALESCE(d.decision,CASE WHEN g.report_id IS NULL THEN 'pending' ELSE 'approved' END) AS status "
                    "FROM reports r LEFT JOIN point_grants g ON g.report_id=r.id LEFT JOIN report_decisions d ON d.report_id=r.id "
                    "ORDER BY r.id DESC LIMIT ? OFFSET ?",
                    (safe_limit, safe_offset),
                )
            else:
                cursor = await db.execute(
                    "SELECT r.*, COALESCE(d.decision,CASE WHEN g.report_id IS NULL THEN 'pending' ELSE 'approved' END) AS status "
                    "FROM reports r LEFT JOIN point_grants g ON g.report_id=r.id LEFT JOIN report_decisions d ON d.report_id=r.id "
                    "WHERE r.telegram_user_id=? ORDER BY r.id DESC LIMIT ? OFFSET ?",
                    (telegram_user_id, safe_limit, safe_offset),
                )
            return await cursor.fetchall()

    async def count_reports(self, telegram_user_id: int | None = None) -> int:
        async with self.connect() as db:
            if telegram_user_id is None:
                cursor = await db.execute("SELECT COUNT(*) AS count FROM reports")
            else:
                cursor = await db.execute("SELECT COUNT(*) AS count FROM reports WHERE telegram_user_id=?", (telegram_user_id,))
            return int((await cursor.fetchone())["count"])

    async def report_activity(self, days: int = 30):
        safe_days = max(1, min(int(days), 90))
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT date(created_at) AS day, COUNT(*) AS reports "
                "FROM reports WHERE created_at>=date('now', ?) GROUP BY date(created_at) ORDER BY day",
                (f"-{safe_days} days",),
            )
            return await cursor.fetchall()

    async def grant_points(self, report_id: int, points: int, user_id: int, nickname: str) -> bool:
        async with self.connect() as db:
            try:
                await db.execute(
                    "INSERT INTO point_grants(report_id,points,granted_by_user_id,granted_by_nickname) VALUES(?,?,?,?)",
                    (report_id, points, user_id, nickname),
                )
            except aiosqlite.IntegrityError:
                return False
            await db.commit()
            return True

    async def decide_report(
        self,
        report_id: int,
        *,
        decision: str,
        reason: str,
        operation_key: str,
        actor_user_id: int,
        actor_nickname: str,
        points: int,
    ) -> dict[str, int | bool | str | None]:
        if decision not in {"approved", "rejected"}:
            return {"status": "invalid_request", "created": False, "balance": None}
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT report_id FROM report_decisions WHERE operation_key=?",
                (operation_key,),
            )
            operation_owner = await cursor.fetchone()
            if operation_owner is not None and int(operation_owner["report_id"]) != report_id:
                await db.rollback()
                return {"status": "decision_conflict", "created": False, "balance": None}
            cursor = await db.execute(
                "SELECT decision,operation_key FROM report_decisions WHERE report_id=?",
                (report_id,),
            )
            existing = await cursor.fetchone()
            if existing is not None:
                await db.commit()
                same = existing["decision"] == decision and existing["operation_key"] == operation_key
                return {"status": str(existing["decision"]) if same else "decision_conflict", "created": False, "balance": None}
            cursor = await db.execute("SELECT telegram_user_id FROM reports WHERE id=?", (report_id,))
            report = await cursor.fetchone()
            if report is None:
                await db.rollback()
                return {"status": "not_found", "created": False, "balance": None}
            target_user_id = int(report["telegram_user_id"])
            new_balance: int | None = None
            old_balance: int | None = None
            if decision == "approved":
                cursor = await db.execute("SELECT balance_points FROM wallets WHERE telegram_user_id=?", (target_user_id,))
                wallet = await cursor.fetchone()
                if wallet is None:
                    await db.rollback()
                    return {"status": "wallet_not_initialized", "created": False, "balance": None}
                old_balance = int(wallet["balance_points"])
                new_balance = old_balance + points
                await db.execute(
                    "UPDATE wallets SET balance_points=?,updated_at=CURRENT_TIMESTAMP WHERE telegram_user_id=?",
                    (new_balance, target_user_id),
                )
                await db.execute(
                    "INSERT INTO wallet_transactions(telegram_user_id,operation_key,amount_points,transaction_type,status) VALUES(?,?,?,?,?)",
                    (target_user_id, f"report:{operation_key}", points, "report_reward", "completed"),
                )
                await db.execute(
                    "INSERT INTO point_grants(report_id,points,granted_by_user_id,granted_by_nickname) VALUES(?,?,?,?)",
                    (report_id, points, actor_user_id, actor_nickname),
                )
                payload = json.dumps(
                    {"report_id": report_id, "user_id": target_user_id, "expected_points": old_balance, "target_points": new_balance},
                    separators=(",", ":"),
                )
                await db.execute(
                    "INSERT INTO outbox_events(event_key,event_type,payload_json) VALUES(?,?,?)",
                    (f"report-decision:{operation_key}", "report.approved", payload),
                )
            await db.execute(
                "INSERT INTO report_decisions(report_id,decision,reason,operation_key,actor_user_id,actor_nickname) VALUES(?,?,?,?,?,?)",
                (report_id, decision, reason, operation_key, actor_user_id, actor_nickname),
            )
            await db.execute(
                "INSERT INTO notifications(telegram_user_id,kind,title,message_text,entity_type,entity_id) VALUES(?,?,?,?,?,?)",
                (target_user_id, "report", "Отчёт проверен", f"Статус отчёта: {decision}.", "report", report_id),
            )
            await db.commit()
            return {"status": decision, "created": True, "balance": new_balance}

    async def cancel_point_grant(self, report_id: int) -> None:
        async with self.connect() as db:
            await db.execute("DELETE FROM point_grants WHERE report_id=?", (report_id,))
            await db.commit()

    async def record_purchase(self, user_id: int, product_id: str, price: int, operation_key: str) -> bool:
        async with self.connect() as db:
            try:
                await db.execute(
                    "INSERT INTO purchases(telegram_user_id,product_id,price_points,operation_key,status) VALUES(?,?,?,?, 'pending')",
                    (user_id, product_id, price, operation_key),
                )
            except aiosqlite.IntegrityError:
                cursor = await db.execute(
                    "SELECT status FROM purchases WHERE operation_key=?", (operation_key,)
                )
                existing = await cursor.fetchone()
                if existing is None or existing["status"] != "requires_reconciliation":
                    return False
                cursor = await db.execute(
                    "SELECT telegram_user_id,product_id,price_points FROM purchases WHERE operation_key=?",
                    (operation_key,),
                )
                existing_purchase = await cursor.fetchone()
                if existing_purchase is None or (
                    int(existing_purchase["telegram_user_id"]) != user_id
                    or existing_purchase["product_id"] != product_id
                    or int(existing_purchase["price_points"]) != price
                ):
                    return False
                await db.execute(
                    "UPDATE purchases SET status='pending' WHERE operation_key=?",
                    (operation_key,),
                )
                await db.execute(
                    "INSERT INTO purchase_events(operation_key,event_type,detail) VALUES(?,?,?)",
                    (operation_key, "retry", "operation retried after reconciliation state"),
                )
                await db.commit()
                return True
            await db.execute(
                "INSERT INTO purchase_events(operation_key,event_type,detail) VALUES(?,?,?)",
                (operation_key, "created", "purchase created"),
            )
            await db.commit()
            return True

    async def cancel_purchase(self, operation_key: str) -> None:
        await self.fail_purchase(operation_key, "legacy_cancel")

    async def fail_purchase(self, operation_key: str, detail: str) -> None:
        safe_detail = str(detail).strip()[:500]
        async with self.connect() as db:
            cursor = await db.execute(
                "UPDATE purchases SET status='requires_reconciliation' WHERE operation_key=? AND status='pending'",
                (operation_key,),
            )
            if cursor.rowcount == 1:
                await db.execute(
                    "INSERT INTO purchase_events(operation_key,event_type,detail) VALUES(?,?,?)",
                    (operation_key, "failed", safe_detail),
                )
            await db.commit()

    async def purchase_events(self, operation_key: str):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT * FROM purchase_events WHERE operation_key=? ORDER BY id",
                (operation_key,),
            )
            return await cursor.fetchall()

    async def purchase_with_wallet(
        self,
        user_id: int,
        product_id: str,
        price_points: int,
        operation_key: str,
    ) -> dict[str, int | bool | str | None]:
        """Debit a local wallet and create purchase/outbox records atomically."""
        if user_id <= 0 or not product_id or not operation_key or price_points <= 0:
            return {"created": False, "replayed": False, "status": "invalid_request", "balance": None, "purchase_id": None}
        request_hash = hashlib.sha256(
            f"{user_id}\0{product_id}\0{price_points}".encode("utf-8")
        ).hexdigest()
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT telegram_user_id,product_id,price_points,status,id FROM purchases WHERE operation_key=?",
                (operation_key,),
            )
            existing = await cursor.fetchone()
            cursor = await db.execute(
                "SELECT balance_points FROM wallets WHERE telegram_user_id=?", (user_id,)
            )
            wallet = await cursor.fetchone()
            balance = int(wallet["balance_points"]) if wallet else None
            if existing is not None:
                if (
                    int(existing["telegram_user_id"]) != user_id
                    or existing["product_id"] != product_id
                    or int(existing["price_points"]) != price_points
                ):
                    await db.rollback()
                    return {"created": False, "replayed": False, "status": "idempotency_conflict", "balance": balance, "purchase_id": None}
                await db.commit()
                return {"created": False, "replayed": True, "status": str(existing["status"]), "balance": balance, "purchase_id": int(existing["id"])}
            if balance is None:
                await db.rollback()
                return {"created": False, "replayed": False, "status": "wallet_not_initialized", "balance": None, "purchase_id": None}
            if balance < price_points:
                await db.rollback()
                return {"created": False, "replayed": False, "status": "insufficient_points", "balance": balance, "purchase_id": None}
            cursor = await db.execute(
                "UPDATE wallets SET balance_points=balance_points-?,updated_at=CURRENT_TIMESTAMP "
                "WHERE telegram_user_id=? AND balance_points>=?",
                (price_points, user_id, price_points),
            )
            if cursor.rowcount != 1:
                await db.rollback()
                return {"created": False, "replayed": False, "status": "insufficient_points", "balance": balance, "purchase_id": None}
            cursor = await db.execute(
                "INSERT INTO purchases(telegram_user_id,product_id,price_points,operation_key,status) VALUES(?,?,?,?, 'pending')",
                (user_id, product_id, price_points, operation_key),
            )
            purchase_id = int(cursor.lastrowid)
            await db.execute(
                "INSERT INTO wallet_transactions(telegram_user_id,operation_key,amount_points,transaction_type,status) VALUES(?,?,?,?,?)",
                (user_id, operation_key, -price_points, "purchase", "completed"),
            )
            await db.execute(
                "INSERT INTO idempotency_keys(scope,operation_key,request_hash,status) VALUES(?,?,?,?)",
                ("wallet.purchase", operation_key, request_hash, "completed"),
            )
            payload = json.dumps({"purchase_id": purchase_id, "user_id": user_id, "product_id": product_id}, separators=(",", ":"))
            await db.execute(
                "INSERT INTO outbox_events(event_key,event_type,payload_json) VALUES(?,?,?)",
                (f"purchase:{operation_key}", "purchase.created", payload),
            )
            await db.execute(
                "INSERT INTO purchase_events(operation_key,event_type,detail) VALUES(?,?,?)",
                (operation_key, "created", "wallet purchase committed"),
            )
            await db.commit()
            return {"created": True, "replayed": False, "status": "pending", "balance": balance - price_points, "purchase_id": purchase_id}

    async def get_wallet(self, telegram_user_id: int):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT telegram_user_id,balance_points,updated_at FROM wallets WHERE telegram_user_id=?",
                (telegram_user_id,),
            )
            return await cursor.fetchone()

    async def list_wallet_transactions(self, telegram_user_id: int, limit: int = 50, offset: int = 0):
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, min(int(offset), 1_000_000))
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT id,amount_points,transaction_type,status,created_at FROM wallet_transactions "
                "WHERE telegram_user_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
                (telegram_user_id, safe_limit, safe_offset),
            )
            return await cursor.fetchall()

    async def count_wallet_transactions(self, telegram_user_id: int) -> int:
        async with self.connect() as db:
            cursor = await db.execute("SELECT COUNT(*) AS count FROM wallet_transactions WHERE telegram_user_id=?", (telegram_user_id,))
            return int((await cursor.fetchone())["count"])

    async def get_wallet_transaction(self, transaction_id: int, telegram_user_id: int):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT * FROM wallet_transactions WHERE id=? AND telegram_user_id=?",
                (transaction_id, telegram_user_id),
            )
            return await cursor.fetchone()

    async def list_purchases(self, telegram_user_id: int, *, limit: int = 50, offset: int = 0):
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, min(int(offset), 1_000_000))
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT id,telegram_user_id,product_id,price_points,operation_key,status,created_at,fulfilled_at "
                "FROM purchases WHERE telegram_user_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
                (telegram_user_id, safe_limit, safe_offset),
            )
            return await cursor.fetchall()

    async def get_purchase(self, purchase_id: int, telegram_user_id: int):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT id,telegram_user_id,product_id,price_points,operation_key,status,created_at,fulfilled_at "
                "FROM purchases WHERE id=? AND telegram_user_id=?",
                (purchase_id, telegram_user_id),
            )
            return await cursor.fetchone()

    async def count_purchases(self, telegram_user_id: int) -> int:
        async with self.connect() as db:
            cursor = await db.execute("SELECT COUNT(*) AS count FROM purchases WHERE telegram_user_id=?", (telegram_user_id,))
            return int((await cursor.fetchone())["count"])

    async def list_broadcasts(self, *, limit: int = 50, offset: int = 0):
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, min(int(offset), 1_000_000))
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT id,author_user_id,author_nickname,message_text,status,recipient_count,success_count,failed_count,skipped_count,created_at,completed_at "
                "FROM broadcasts ORDER BY id DESC LIMIT ? OFFSET ?",
                (safe_limit, safe_offset),
            )
            return await cursor.fetchall()

    async def get_purchase_by_operation_key(self, operation_key: str):
        async with self.connect() as db:
            cursor = await db.execute("SELECT * FROM purchases WHERE operation_key=?", (operation_key,))
            return await cursor.fetchone()

    async def fulfill_purchase(self, purchase_id: int, leader_nickname: str):
        async with self.connect() as db:
            cursor = await db.execute(
                "UPDATE purchases SET status='fulfilled',fulfilled_by_nickname=?,fulfilled_at=CURRENT_TIMESTAMP "
                "WHERE id=? AND status='pending'",
                (leader_nickname, purchase_id),
            )
            await db.commit()
            if cursor.rowcount != 1:
                return None
            await db.execute(
                "INSERT INTO purchase_events(operation_key,event_type,detail) "
                "SELECT operation_key,'fulfilled',? FROM purchases WHERE id=?",
                (leader_nickname[:128], purchase_id),
            )
            await db.commit()
            cursor = await db.execute("SELECT * FROM purchases WHERE id=?", (purchase_id,))
            return await cursor.fetchone()

    async def create_broadcast(
        self,
        operation_key: str,
        author_user_id: int,
        author_nickname: str,
        message_text: str,
    ) -> int | None:
        async with self.connect() as db:
            try:
                cursor = await db.execute(
                    "INSERT INTO broadcasts(operation_key,author_user_id,author_nickname,message_text) VALUES(?,?,?,?)",
                    (operation_key, author_user_id, author_nickname, message_text),
                )
            except aiosqlite.IntegrityError:
                return None
            await db.commit()
            return int(cursor.lastrowid)

    async def add_broadcast_recipients(
        self,
        broadcast_id: int,
        recipients: list[tuple[int, str]],
    ) -> int:
        unique_recipients = {telegram_id: nickname for telegram_id, nickname in recipients if telegram_id > 0}
        async with self.connect() as db:
            before = db.total_changes
            await db.executemany(
                "INSERT OR IGNORE INTO broadcast_recipients(broadcast_id,telegram_user_id,nickname) VALUES(?,?,?)",
                [(broadcast_id, telegram_id, nickname) for telegram_id, nickname in unique_recipients.items()],
            )
            inserted = db.total_changes - before
            await db.execute(
                "UPDATE broadcasts SET recipient_count=(SELECT COUNT(*) FROM broadcast_recipients WHERE broadcast_id=?) WHERE id=?",
                (broadcast_id, broadcast_id),
            )
            await db.commit()
            return inserted

    async def claim_broadcast(self, broadcast_id: int) -> bool:
        async with self.connect() as db:
            cursor = await db.execute(
                "UPDATE broadcasts SET status='sending' WHERE id=? AND status='prepared'",
                (broadcast_id,),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def set_broadcast_recipient_status(
        self,
        broadcast_id: int,
        telegram_user_id: int,
        status: str,
        error_text: str | None = None,
    ) -> None:
        async with self.connect() as db:
            if status == "sent":
                await db.execute(
                    "UPDATE broadcast_recipients SET delivery_status=?,error_text=?,sent_at=CURRENT_TIMESTAMP "
                    "WHERE broadcast_id=? AND telegram_user_id=?",
                    (status, error_text, broadcast_id, telegram_user_id),
                )
            else:
                await db.execute(
                    "UPDATE broadcast_recipients SET delivery_status=?,error_text=? "
                    "WHERE broadcast_id=? AND telegram_user_id=?",
                    (status, error_text, broadcast_id, telegram_user_id),
                )
            await db.commit()

    async def list_broadcast_recipients(self, broadcast_id: int, status: str | None = None):
        async with self.connect() as db:
            if status is None:
                cursor = await db.execute(
                    "SELECT * FROM broadcast_recipients WHERE broadcast_id=? ORDER BY nickname COLLATE NOCASE",
                    (broadcast_id,),
                )
            else:
                cursor = await db.execute(
                    "SELECT * FROM broadcast_recipients WHERE broadcast_id=? AND delivery_status=? "
                    "ORDER BY nickname COLLATE NOCASE",
                    (broadcast_id, status),
                )
            return await cursor.fetchall()

    async def complete_broadcast(self, broadcast_id: int):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT "
                "COUNT(*) AS recipient_count, "
                "SUM(CASE WHEN delivery_status='sent' THEN 1 ELSE 0 END) AS success_count, "
                "SUM(CASE WHEN delivery_status='failed' THEN 1 ELSE 0 END) AS failed_count, "
                "SUM(CASE WHEN delivery_status='skipped' THEN 1 ELSE 0 END) AS skipped_count "
                "FROM broadcast_recipients WHERE broadcast_id=?",
                (broadcast_id,),
            )
            counts = await cursor.fetchone()
            await db.execute(
                "UPDATE broadcasts SET status='completed',recipient_count=?,success_count=?,failed_count=?,"
                "skipped_count=?,completed_at=CURRENT_TIMESTAMP WHERE id=?",
                (
                    counts["recipient_count"] or 0,
                    counts["success_count"] or 0,
                    counts["failed_count"] or 0,
                    counts["skipped_count"] or 0,
                    broadcast_id,
                ),
            )
            await db.commit()
            cursor = await db.execute("SELECT * FROM broadcasts WHERE id=?", (broadcast_id,))
            return await cursor.fetchone()

    async def get_broadcast(self, broadcast_id: int):
        async with self.connect() as db:
            cursor = await db.execute("SELECT * FROM broadcasts WHERE id=?", (broadcast_id,))
            return await cursor.fetchone()

    async def acknowledge_broadcast(self, broadcast_id: int, telegram_user_id: int) -> bool:
        async with self.connect() as db:
            cursor = await db.execute(
                "UPDATE broadcast_recipients SET acknowledged_at=CURRENT_TIMESTAMP "
                "WHERE broadcast_id=? AND telegram_user_id=? AND delivery_status='sent' AND acknowledged_at IS NULL",
                (broadcast_id, telegram_user_id),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def create_staff_action(
        self,
        *,
        operation_key: str,
        target_user_id: int | None,
        target_nickname: str,
        old_position: str,
        new_position: str,
        reason: str,
        actor_user_id: int,
        actor_nickname: str,
    ) -> int | None:
        async with self.connect() as db:
            try:
                cursor = await db.execute(
                    "INSERT INTO staff_actions(operation_key,target_user_id,target_nickname,old_position,new_position,"
                    "reason,actor_user_id,actor_nickname) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        operation_key,
                        target_user_id,
                        target_nickname,
                        old_position,
                        new_position,
                        reason,
                        actor_user_id,
                        actor_nickname,
                    ),
                )
            except aiosqlite.IntegrityError:
                return None
            await db.commit()
            return int(cursor.lastrowid)

    async def create_staff_action_outboxed(
        self,
        *,
        operation_key: str,
        target_user_id: int,
        target_nickname: str,
        old_position: str,
        new_position: str,
        reason: str,
        actor_user_id: int,
        actor_nickname: str,
        target_row_number: int,
    ) -> dict[str, int | bool | str]:
        """Persist a role-change request and its external-sync event atomically."""
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT id,target_user_id,new_position,reason,status FROM staff_actions WHERE operation_key=?",
                (operation_key,),
            )
            existing = await cursor.fetchone()
            if existing is not None:
                same_request = (
                    int(existing["target_user_id"] or 0) == target_user_id
                    and existing["new_position"] == new_position
                    and existing["reason"] == reason
                )
                await db.commit()
                return {
                    "id": int(existing["id"]),
                    "created": False,
                    "status": str(existing["status"]) if same_request else "idempotency_conflict",
                }
            cursor = await db.execute(
                "INSERT INTO staff_actions(operation_key,target_user_id,target_nickname,old_position,new_position,"
                "reason,actor_user_id,actor_nickname) VALUES(?,?,?,?,?,?,?,?)",
                (operation_key, target_user_id, target_nickname, old_position, new_position, reason, actor_user_id, actor_nickname),
            )
            action_id = int(cursor.lastrowid)
            payload = json.dumps(
                {
                    "action_id": action_id,
                    "target_user_id": target_user_id,
                    "target_row_number": target_row_number,
                    "target_nickname": target_nickname,
                    "old_position": old_position,
                    "new_position": new_position,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )
            await db.execute(
                "INSERT INTO outbox_events(event_key,event_type,payload_json) VALUES(?,?,?)",
                (f"role:{operation_key}", "role.change_requested", payload),
            )
            await db.commit()
            return {"id": action_id, "created": True, "status": "pending"}

    async def finish_staff_action(
        self,
        action_id: int,
        status: str,
        *,
        notification_status: str = "pending",
        error_text: str | None = None,
    ) -> None:
        async with self.connect() as db:
            await db.execute(
                "UPDATE staff_actions SET status=?,notification_status=?,error_text=?,completed_at=CURRENT_TIMESTAMP "
                "WHERE id=?",
                (status, notification_status, error_text, action_id),
            )
            await db.commit()

    async def get_staff_action(self, action_id: int):
        async with self.connect() as db:
            cursor = await db.execute("SELECT * FROM staff_actions WHERE id=?", (action_id,))
            return await cursor.fetchone()

    async def list_staff_actions(self, *, target_user_id: int | None = None, limit: int = 50, offset: int = 0):
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, min(int(offset), 1_000_000))
        async with self.connect() as db:
            if target_user_id is None:
                cursor = await db.execute(
                    "SELECT * FROM staff_actions ORDER BY id DESC LIMIT ? OFFSET ?",
                    (safe_limit, safe_offset),
                )
            else:
                cursor = await db.execute(
                    "SELECT * FROM staff_actions WHERE target_user_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
                    (target_user_id, safe_limit, safe_offset),
                )
            return await cursor.fetchall()

    async def create_notification(
        self,
        telegram_user_id: int,
        kind: str,
        title: str,
        message: str,
        *,
        entity_type: str | None = None,
        entity_id: int | None = None,
    ) -> int:
        async with self.connect() as db:
            cursor = await db.execute(
                "INSERT INTO notifications(telegram_user_id,kind,title,message_text,entity_type,entity_id) "
                "VALUES(?,?,?,?,?,?)",
                (telegram_user_id, kind, title, message, entity_type, entity_id),
            )
            await db.commit()
            return int(cursor.lastrowid)

    async def create_notifications(
        self,
        recipients: list[tuple[int, str]],
        kind: str,
        title: str,
        message: str,
        *,
        entity_type: str | None = None,
        entity_id: int | None = None,
    ) -> int:
        unique_ids = {telegram_id for telegram_id, _nickname in recipients if telegram_id > 0}
        async with self.connect() as db:
            await db.executemany(
                "INSERT INTO notifications(telegram_user_id,kind,title,message_text,entity_type,entity_id) "
                "VALUES(?,?,?,?,?,?)",
                [
                    (telegram_id, kind, title, message, entity_type, entity_id)
                    for telegram_id in unique_ids
                ],
            )
            await db.commit()
            return len(unique_ids)

    async def list_notifications(self, telegram_user_id: int, limit: int = 50, offset: int = 0):
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, min(int(offset), 1_000_000))
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT * FROM notifications WHERE telegram_user_id=? "
                "ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (telegram_user_id, safe_limit, safe_offset),
            )
            return await cursor.fetchall()

    async def count_notifications(self, telegram_user_id: int) -> int:
        async with self.connect() as db:
            cursor = await db.execute("SELECT COUNT(*) AS count FROM notifications WHERE telegram_user_id=?", (telegram_user_id,))
            return int((await cursor.fetchone())["count"])

    async def count_unread_notifications(self, telegram_user_id: int) -> int:
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT COUNT(*) AS count FROM notifications WHERE telegram_user_id=? AND read_at IS NULL",
                (telegram_user_id,),
            )
            return int((await cursor.fetchone())["count"])

    async def mark_all_notifications_read(self, telegram_user_id: int) -> int:
        async with self.connect() as db:
            cursor = await db.execute(
                "UPDATE notifications SET read_at=COALESCE(read_at,CURRENT_TIMESTAMP) "
                "WHERE telegram_user_id=? AND read_at IS NULL",
                (telegram_user_id,),
            )
            await db.commit()
            return int(cursor.rowcount)

    async def mark_notification_read(self, notification_id: int, telegram_user_id: int):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT * FROM notifications WHERE id=? AND telegram_user_id=?",
                (notification_id, telegram_user_id),
            )
            notification = await cursor.fetchone()
            if notification is None:
                return None
            await db.execute(
                "UPDATE notifications SET read_at=COALESCE(read_at,CURRENT_TIMESTAMP) "
                "WHERE id=? AND telegram_user_id=?",
                (notification_id, telegram_user_id),
            )
            await db.commit()
            cursor = await db.execute("SELECT * FROM notifications WHERE id=?", (notification_id,))
            return await cursor.fetchone()

    async def dashboard_summary(self) -> dict[str, int]:
        """Return only local aggregate counts; never expose raw rows to the owner API."""
        async with self.connect() as db:
            reports = int((await (await db.execute("SELECT COUNT(*) AS count FROM reports")).fetchone())["count"])
            purchases = int((await (await db.execute("SELECT COUNT(*) AS count FROM purchases")).fetchone())["count"])
            broadcasts = int((await (await db.execute("SELECT COUNT(*) AS count FROM broadcasts")).fetchone())["count"])
            notifications = int((await (await db.execute("SELECT COUNT(*) AS count FROM notifications")).fetchone())["count"])
            return {"reports": reports, "purchases": purchases, "broadcasts": broadcasts, "notifications": notifications}

    async def owner_financial_integrity(self) -> dict:
        """Return local-ledger aggregates without reading or changing external balances."""
        async with self.connect() as db:
            purchase_counts = {name: 0 for name in ("pending", "fulfilled", "failed", "requires_reconciliation")}
            cursor = await db.execute("SELECT status,COUNT(*) AS count FROM purchases GROUP BY status")
            for row in await cursor.fetchall():
                purchase_counts[str(row["status"])] = int(row["count"])
            cursor = await db.execute("SELECT COUNT(*) AS count FROM purchases")
            purchase_total = int((await cursor.fetchone())["count"])
            cursor = await db.execute(
                "SELECT COUNT(*) AS count FROM purchases p JOIN wallet_transactions t ON t.operation_key=p.operation_key "
                "WHERE t.telegram_user_id<>p.telegram_user_id OR t.amount_points<>-p.price_points"
            )
            ledger_mismatches = int((await cursor.fetchone())["count"])
            cursor = await db.execute(
                "SELECT COUNT(*) AS wallet_count,COALESCE(SUM(balance_points),0) AS balance_total FROM wallets"
            )
            wallet_row = await cursor.fetchone()
            cursor = await db.execute(
                "SELECT SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending,"
                "SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS failed FROM outbox_events"
            )
            outbox_row = await cursor.fetchone()
        attention = (
            purchase_counts.get("pending", 0)
            + purchase_counts.get("requires_reconciliation", 0)
            + ledger_mismatches
            + int(outbox_row["failed"] or 0)
        )
        return {
            "status": "ATTENTION_REQUIRED" if attention else "HEALTHY",
            "scope": "local SQLite ledger only; Google Sheets balances are not compared",
            "purchases": {"total": purchase_total, **purchase_counts},
            "wallets": {"count": int(wallet_row["wallet_count"]), "balance_points_total": int(wallet_row["balance_total"])},
            "outbox": {"pending": int(outbox_row["pending"] or 0), "failed": int(outbox_row["failed"] or 0)},
            "ledger_mismatches": ledger_mismatches,
        }

    async def wallet_reconciliation(self, sheet_balances: dict[int, int]) -> dict:
        """Compare authoritative local wallets with a read-only Sheets snapshot."""
        async with self.connect() as db:
            cursor = await db.execute("SELECT telegram_user_id,balance_points FROM wallets ORDER BY telegram_user_id")
            local = {int(row["telegram_user_id"]): int(row["balance_points"]) for row in await cursor.fetchall()}
        shared = sorted(local.keys() & sheet_balances.keys())
        conflicts = [
            {"telegram_id": user_id, "database": local[user_id], "sheets": int(sheet_balances[user_id]), "difference": local[user_id] - int(sheet_balances[user_id])}
            for user_id in shared
            if local[user_id] != int(sheet_balances[user_id])
        ]
        return {
            "status": "CONFLICTS" if conflicts else "MATCHED",
            "compared": len(shared),
            "conflicts": conflicts,
            "database_only": sorted(local.keys() - sheet_balances.keys()),
            "sheets_only": sorted(sheet_balances.keys() - local.keys()),
            "mutations": 0,
        }

    async def claim_outbox_batch(self, now: int, *, limit: int = 20):
        safe_limit = max(1, min(int(limit), 100))
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT id,event_key,event_type,payload_json,attempts FROM outbox_events "
                "WHERE status IN ('pending','retry') AND available_at<=? AND attempts<5 ORDER BY id LIMIT ?",
                (now, safe_limit),
            )
            rows = await cursor.fetchall()
            if rows:
                await db.executemany(
                    "UPDATE outbox_events SET status='processing',attempts=attempts+1 "
                    "WHERE id=? AND status IN ('pending','retry')",
                    [(int(row["id"]),) for row in rows],
                )
            await db.commit()
            return rows

    async def complete_outbox_event(self, event_id: int) -> None:
        async with self.connect() as db:
            await db.execute(
                "UPDATE outbox_events SET status='delivered',delivered_at=CURRENT_TIMESTAMP,last_error=NULL WHERE id=? AND status='processing'",
                (event_id,),
            )
            await db.commit()

    async def retry_outbox_event(self, event_id: int, error: str, now: int, attempts: int) -> None:
        terminal = attempts + 1 >= 5
        delay = min(300, 2 ** min(attempts + 1, 8) + event_id % 3)
        async with self.connect() as db:
            await db.execute(
                "UPDATE outbox_events SET status=?,available_at=?,last_error=? WHERE id=? AND status='processing'",
                ("failed" if terminal else "retry", now + delay, str(error).strip()[:500], event_id),
            )
            await db.commit()

    async def create_owner_session(self, token_hash: str, csrf_hash: str, user_id: int, now: int, expires_at: int) -> None:
        async with self.connect() as db:
            await db.execute(
                "DELETE FROM owner_sessions WHERE expires_at<? OR revoked_at<?",
                (now, now - 86_400),
            )
            await db.execute(
                "INSERT INTO owner_sessions(token_hash,csrf_hash,telegram_user_id,created_at,expires_at) VALUES(?,?,?,?,?)",
                (token_hash, csrf_hash, user_id, now, expires_at),
            )
            await db.commit()

    async def create_api_session(self, token_hash: str, csrf_hash: str, user_id: int, now: int, expires_at: int) -> None:
        async with self.connect() as db:
            await db.execute(
                "DELETE FROM api_sessions WHERE expires_at<? OR revoked_at<?",
                (now, now - 86_400),
            )
            await db.execute(
                "INSERT INTO api_sessions(token_hash,csrf_hash,telegram_user_id,created_at,expires_at) VALUES(?,?,?,?,?)",
                (token_hash, csrf_hash, user_id, now, expires_at),
            )
            await db.commit()

    async def get_api_session(self, token_hash: str, now: int):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT * FROM api_sessions WHERE token_hash=? AND revoked_at IS NULL AND expires_at>?",
                (token_hash, now),
            )
            return await cursor.fetchone()

    async def revoke_api_session(self, token_hash: str, now: int) -> bool:
        async with self.connect() as db:
            cursor = await db.execute(
                "UPDATE api_sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL",
                (now, token_hash),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def claim_owner_auth(self, payload_hash: str, user_id: int, time_step: int, now: int, expires_at: int) -> str:
        """Atomically claim a validated initData signature and one TOTP time-step."""
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            await db.execute("DELETE FROM consumed_auth_payloads WHERE expires_at<=?", (now,))
            await db.execute("DELETE FROM consumed_owner_totp_steps WHERE expires_at<=?", (now,))
            cursor = await db.execute("SELECT 1 FROM consumed_auth_payloads WHERE payload_hash=?", (payload_hash,))
            if await cursor.fetchone() is not None:
                await db.rollback()
                return "payload_replay"
            cursor = await db.execute(
                "SELECT 1 FROM consumed_owner_totp_steps WHERE telegram_user_id=? AND time_step=?",
                (user_id, time_step),
            )
            if await cursor.fetchone() is not None:
                await db.rollback()
                return "totp_replay"
            await db.execute("INSERT INTO consumed_auth_payloads(payload_hash,expires_at) VALUES(?,?)", (payload_hash, expires_at))
            await db.execute(
                "INSERT INTO consumed_owner_totp_steps(telegram_user_id,time_step,expires_at) VALUES(?,?,?)",
                (user_id, time_step, expires_at),
            )
            await db.commit()
            return "claimed"

    async def claim_owner_step_up(self, user_id: int, time_step: int, now: int, expires_at: int) -> bool:
        """Claim one MFA time-step atomically for a privileged owner action."""
        async with self.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            await db.execute("DELETE FROM consumed_owner_totp_steps WHERE expires_at<=?", (now,))
            cursor = await db.execute(
                "INSERT OR IGNORE INTO consumed_owner_totp_steps(telegram_user_id,time_step,expires_at) VALUES(?,?,?)",
                (user_id, time_step, expires_at),
            )
            if cursor.rowcount != 1:
                await db.rollback()
                return False
            await db.commit()
            return True

    async def record_audit_event(
        self,
        event_type: str,
        *,
        request_id: str,
        result: str,
        actor_id: int | None = None,
        target_id: str | None = None,
        severity: str = "INFO",
        metadata: dict | None = None,
    ) -> int:
        safe_metadata = json.dumps(metadata or {}, ensure_ascii=False, separators=(",", ":"))[:2000]
        async with self.connect() as db:
            cursor = await db.execute(
                "INSERT INTO audit_events(event_type,severity,actor_id,target_id,request_id,result,metadata_json) "
                "VALUES(?,?,?,?,?,?,?)",
                (str(event_type)[:96], str(severity)[:16], actor_id, str(target_id)[:128] if target_id is not None else None, str(request_id)[:96], str(result)[:64], safe_metadata),
            )
            event_id = int(cursor.lastrowid)
            await db.execute(
                "DELETE FROM audit_events WHERE id NOT IN (SELECT id FROM audit_events ORDER BY id DESC LIMIT 10000)"
            )
            await db.commit()
            return event_id

    async def list_audit_events(self, *, limit: int = 50, offset: int = 0, security_only: bool = False):
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, min(int(offset), 1_000_000))
        async with self.connect() as db:
            if security_only:
                cursor = await db.execute(
                    "SELECT id,event_type,severity,actor_id,target_id,request_id,result,metadata_json,created_at "
                    "FROM audit_events WHERE severity IN ('WARNING','CRITICAL') ORDER BY id DESC LIMIT ? OFFSET ?",
                    (safe_limit, safe_offset),
                )
            else:
                cursor = await db.execute(
                    "SELECT id,event_type,severity,actor_id,target_id,request_id,result,metadata_json,created_at "
                    "FROM audit_events ORDER BY id DESC LIMIT ? OFFSET ?",
                    (safe_limit, safe_offset),
                )
            return await cursor.fetchall()

    async def get_owner_session(self, token_hash: str, now: int):
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT * FROM owner_sessions WHERE token_hash=? AND revoked_at IS NULL AND expires_at>?",
                (token_hash, now),
            )
            return await cursor.fetchone()

    async def list_owner_sessions(self, now: int, *, limit: int = 50, offset: int = 0):
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, min(int(offset), 1_000_000))
        async with self.connect() as db:
            cursor = await db.execute(
                "SELECT telegram_user_id,created_at,expires_at FROM owner_sessions "
                "WHERE revoked_at IS NULL AND expires_at>? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (now, safe_limit, safe_offset),
            )
            return await cursor.fetchall()

    async def revoke_owner_session(self, token_hash: str, now: int) -> bool:
        async with self.connect() as db:
            cursor = await db.execute(
                "UPDATE owner_sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL",
                (now, token_hash),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def revoke_other_owner_sessions(self, user_id: int, current_token_hash: str, now: int) -> int:
        async with self.connect() as db:
            cursor = await db.execute(
                "UPDATE owner_sessions SET revoked_at=? WHERE telegram_user_id=? AND token_hash<>? "
                "AND revoked_at IS NULL AND expires_at>?",
                (now, user_id, current_token_hash, now),
            )
            await db.commit()
            return int(cursor.rowcount)
