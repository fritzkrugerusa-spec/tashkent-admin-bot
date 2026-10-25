import hashlib
import hmac
import json
from urllib.parse import urlencode

import pytest
from aiohttp.test_utils import TestClient, TestServer

from app.api.v1 import OPENAPI, register_v1_routes
from app.config import Settings
from app.db import Database
from app.models import Administrator


def test_v1_openapi_registry_contains_real_read_paths_and_owner_path():
    assert "/api/v1/users/me" in OPENAPI["paths"]
    assert "/api/v1/store/products" in OPENAPI["paths"]
    assert "/api/v1/owner/overview" in OPENAPI["paths"]
    assert "/api/v1/reports" in OPENAPI["paths"]
    assert "/api/v1/statistics/activity" in OPENAPI["paths"]


TOKEN = "123456789:test-token"


def _signed_user(now, user_id):
    values = {"auth_date": str(now), "user": json.dumps({"id": user_id, "first_name": "Admin"}, separators=(",", ":"))}
    check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


class Directory:
    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        rows = {
            101: Administrator(2, 101, "Junior", "Младший модератор", "1", "2025-01-01", 0, {}),
            202: Administrator(3, 202, "Other", "Младший модератор", "1", "2025-01-01", 0, {}),
            303: Administrator(4, 303, "Chief", "Главный Администратор", "6", "2024-01-01", 100, {"warnings": "2"}),
        }
        return rows.get(telegram_id)


@pytest.mark.asyncio
async def test_reports_are_paginated_and_isolated_by_owner(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=False,
        administration_roles="Главный Администратор",
        leadership_roles="Главный Администратор",
    )
    db = Database(str(tmp_path / "api-reports.sqlite3"))
    await db.init()
    own_id = await db.create_report(101, "Junior", 3, 2, 1)
    foreign_id = await db.create_report(202, "Other", 2, 1, 1)
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, Directory(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    headers = {"Authorization": f"TMA {_signed_user(now, 101)}"}
    try:
        listing = await client.get("/api/v1/reports?page=1&page_size=1", headers=headers)
        assert listing.status == 200
        payload = await listing.json()
        assert payload["pagination"]["total_items"] == 1
        assert payload["data"][0]["id"] == own_id
        assert (await client.get(f"/api/v1/reports/{foreign_id}", headers=headers)).status == 404
        assert (await client.get(f"/api/v1/reports/{own_id}", headers=headers)).status == 200
        assert (await client.get("/api/v1/admins", headers=headers)).status == 403
        assert (await client.get("/api/v1/reports?page=0", headers=headers)).status == 422
        missing = await client.get("/api/v1/not-registered", headers={"X-Request-ID": "audit.test-17"})
        assert missing.status == 404
        assert missing.headers["X-Request-ID"] == "audit.test-17"
        assert (await missing.json())["error"]["code"] == "NOT_FOUND"
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_unread_count_is_not_truncated_and_read_all_is_owner_scoped(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=False,
        administration_roles="Младший модератор",
        leadership_roles="Главный Администратор",
    )
    db = Database(str(tmp_path / "api-notifications.sqlite3"))
    await db.init()
    async with db.connect() as connection:
        await connection.executemany(
            "INSERT INTO notifications(telegram_user_id,kind,title,message_text) VALUES(101,'test','Title','Message')",
            [() for _ in range(105)],
        )
        await connection.commit()
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, Directory(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    headers = {"Authorization": f"TMA {_signed_user(now, 101)}"}
    try:
        unread = await client.get("/api/v1/notifications/unread-count", headers=headers)
        assert (await unread.json())["data"]["count"] == 105
        first_page = await client.get("/api/v1/notifications?page=2&page_size=25", headers=headers)
        first_page_body = await first_page.json()
        assert len(first_page_body["data"]) == 25
        assert first_page_body["pagination"]["total_items"] == 105
        marked = await client.post("/api/v1/notifications/read-all", headers=headers)
        assert (await marked.json())["data"]["updated"] == 105
        assert (await (await client.get("/api/v1/notifications/unread-count", headers=headers)).json())["data"]["count"] == 0
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_admin_statistics_roles_and_role_history_use_real_sources(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=False,
        administration_roles="Главный Администратор",
        leadership_roles="Главный Администратор",
        staff_positions="Младший модератор,Модератор,Главный Администратор",
    )
    db = Database(str(tmp_path / "api-roles.sqlite3"))
    await db.init()
    action_id = await db.create_staff_action(
        operation_key="role-history-test",
        target_user_id=101,
        target_nickname="Junior",
        old_position="Младший модератор",
        new_position="Модератор",
        reason="Verified promotion",
        actor_user_id=303,
        actor_nickname="Chief",
    )
    await db.finish_staff_action(action_id, "success")
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, Directory(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    headers = {"Authorization": f"TMA {_signed_user(now, 303)}"}
    try:
        statistics = await client.get("/api/v1/admins/101/statistics", headers=headers)
        assert statistics.status == 200
        assert (await statistics.json())["data"]["telegram_id"] == 101

        history = await client.get("/api/v1/admins/101/history", headers=headers)
        assert history.status == 200
        assert (await history.json())["data"][0]["new_role"] == "Модератор"

        roles = await client.get("/api/v1/roles", headers=headers)
        role_data = (await roles.json())["data"]
        assert any(item["id"] == "junior_moderator" for item in role_data)
        chief = next(item for item in role_data if item["id"] == "chief_admin")
        detail = await client.get(f"/api/v1/roles/{chief['id']}", headers=headers)
        assert detail.status == 200

        role_history = await client.get("/api/v1/roles/history", headers=headers)
        assert role_history.status == 200
        assert (await role_history.json())["data"][0]["actor_id"] == 303
    finally:
        await client.close()
