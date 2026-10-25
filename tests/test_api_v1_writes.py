import hashlib
import hmac
import json
from urllib.parse import urlencode

import pytest
from aiohttp.test_utils import TestClient, TestServer

from app.api.v1 import register_v1_routes
from app.config import Settings
from app.db import Database
from app.models import Administrator, Product


TOKEN = "123456789:test-token"


def signed_user(now: int, user_id: int) -> str:
    values = {"auth_date": str(now), "user": json.dumps({"id": user_id, "first_name": "Admin"}, separators=(",", ":"))}
    check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


class Directory:
    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        if telegram_id == 303:
            return Administrator(4, 303, "Chief", "Главный Администратор", "6", "2024-01-01", 100, {})
        if telegram_id == 101:
            return Administrator(2, 101, "Junior", "Младший модератор", "1", "2025-01-01", 50, {})
        return None

    async def list_products(self, force_refresh=False):
        return [Product("vip", "VIP", "Reward", 7, 5, True)]


@pytest.mark.asyncio
async def test_safe_write_routes_are_idempotent_authorized_and_outboxed(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_new_auth=False,
        enable_new_wallet=True,
        enable_new_google_sync=True,
        enable_owner_dashboard=False,
        administration_roles="Главный Администратор",
        staff_positions="Младший модератор,Модератор,Главный Администратор",
    )
    db = Database(str(tmp_path / "writes.sqlite3"))
    await db.init()
    async with db.connect() as connection:
        await connection.execute("INSERT INTO wallets(telegram_user_id,balance_points) VALUES(101,50)")
        await connection.commit()
    rejected_report_id = await db.create_report(202, "Other", 1, 1, 1)
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, Directory(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    junior = {"Authorization": f"TMA {signed_user(now, 101)}", "Idempotency-Key": "report-op-0001"}
    chief = {"Authorization": f"TMA {signed_user(now, 303)}", "Idempotency-Key": "role-op-000001"}
    try:
        report_body = {"admins_online": 3, "helpers_online": 2, "leaders_online": 1}
        created = await client.post("/api/v1/reports", headers=junior, json=report_body)
        replay = await client.post("/api/v1/reports", headers=junior, json=report_body)
        assert created.status == 201
        assert replay.status == 200
        assert (await created.json())["data"]["id"] == (await replay.json())["data"]["id"]
        cooldown = await client.post(
            "/api/v1/reports",
            headers={**junior, "Idempotency-Key": "report-op-0002"},
            json=report_body,
        )
        assert cooldown.status == 429
        assert (await cooldown.json())["error"]["code"] == "REPORT_COOLDOWN"

        purchase_headers = {**junior, "Idempotency-Key": "purchase-op-01"}
        purchase = await client.post("/api/v1/store/purchases", headers=purchase_headers, json={"product_id": "vip"})
        purchase_replay = await client.post("/api/v1/store/purchases", headers=purchase_headers, json={"product_id": "vip"})
        assert purchase.status == 201
        assert purchase_replay.status == 200
        assert (await purchase.json())["data"]["balance"] == 43
        assert (await purchase_replay.json())["data"]["balance"] == 43

        report_id = (await created.json())["data"]["id"]
        approved = await client.post(
            f"/api/v1/reports/{report_id}/approve",
            headers={**chief, "Idempotency-Key": "approve-op-0001"},
            json={"reason": "Report verified"},
        )
        approved_replay = await client.post(
            f"/api/v1/reports/{report_id}/approve",
            headers={**chief, "Idempotency-Key": "approve-op-0001"},
            json={"reason": "Report verified"},
        )
        assert approved.status == 200
        assert (await approved.json())["data"]["balance"] == 44
        assert (await approved_replay.json())["data"]["replayed"] is True
        rejected = await client.post(
            f"/api/v1/reports/{rejected_report_id}/reject",
            headers={**chief, "Idempotency-Key": "reject-op-00001"},
            json={"reason": "Insufficient evidence"},
        )
        assert rejected.status == 200

        denied = await client.patch(
            "/api/v1/admins/303/role",
            headers={**junior, "Idempotency-Key": "role-op-denied1"},
            json={"role_id": "moderator", "reason": "Unauthorized attempt"},
        )
        assert denied.status == 403
        assigned = await client.patch(
            "/api/v1/admins/101/role",
            headers=chief,
            json={"role_id": "moderator", "reason": "Verified promotion"},
        )
        assert assigned.status == 202

        async with db.connect() as connection:
            cursor = await connection.execute("SELECT event_type,status FROM outbox_events ORDER BY id")
            events = [(row["event_type"], row["status"]) for row in await cursor.fetchall()]
        assert events == [
            ("report.created", "pending"),
            ("purchase.created", "pending"),
            ("report.approved", "pending"),
            ("role.change_requested", "pending"),
        ]
    finally:
        await client.close()
