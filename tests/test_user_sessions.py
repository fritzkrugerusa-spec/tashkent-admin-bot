import hashlib
import hmac
import json
from urllib.parse import urlencode

import pytest
from aiohttp.test_utils import TestClient, TestServer

from app.api.v1 import register_v1_routes
from app.config import Settings
from app.db import Database
from app.models import Administrator


TOKEN = "123456789:test-token"


def signed_user(now: int, user_id: int = 101) -> str:
    values = {
        "auth_date": str(now),
        "user": json.dumps({"id": user_id, "first_name": "Admin"}, separators=(",", ":")),
    }
    check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


class Directory:
    active = True

    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        if telegram_id != 101 or not self.active:
            return None
        return Administrator(2, 101, "Junior", "Младший модератор", "1", "2025-01-01", 10, {})


@pytest.mark.asyncio
async def test_regular_user_session_is_rotatable_revocable_and_rechecks_membership(tmp_path):
    now = [1_800_000_000]
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_new_auth=True,
        api_session_ttl_seconds=900,
        enable_owner_dashboard=False,
        owner_telegram_ids="",
        administration_roles="Главный Администратор",
    )
    directory = Directory()
    db = Database(str(tmp_path / "user-sessions.sqlite3"))
    await db.init()
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, directory, db=db, clock=lambda: now[0])
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        login = await client.post(
            "/api/v1/auth/telegram",
            json={"initData": signed_user(now[0])},
        )
        assert login.status == 200
        cookies = login.cookies
        token = cookies["api_session"].value
        csrf = cookies["api_csrf"].value
        assert cookies["api_session"]["secure"]
        assert cookies["api_session"]["httponly"]
        cookie_header = f"api_session={token}; api_csrf={csrf}"

        replayed_login = await client.post(
            "/api/v1/auth/telegram",
            json={"initData": signed_user(now[0])},
        )
        assert replayed_login.status == 409
        assert (await replayed_login.json())["error"]["code"] == "AUTH_REPLAY_REJECTED"

        current = await client.get("/api/v1/auth/me", headers={"Cookie": cookie_header})
        assert current.status == 200
        assert (await current.json())["data"]["telegram_id"] == 101

        csrf_blocked_write = await client.post(
            "/api/v1/reports",
            headers={"Cookie": cookie_header, "Idempotency-Key": "csrf-report-001"},
            json={"admins_online": 1, "helpers_online": 1, "leaders_online": 1},
        )
        assert csrf_blocked_write.status == 403
        assert (await csrf_blocked_write.json())["error"]["code"] == "CSRF_REJECTED"

        rejected_refresh = await client.post("/api/v1/auth/refresh", headers={"Cookie": cookie_header})
        assert rejected_refresh.status == 403
        refreshed = await client.post(
            "/api/v1/auth/refresh",
            headers={"Cookie": cookie_header, "X-CSRF-Token": csrf},
        )
        assert refreshed.status == 200
        new_token = refreshed.cookies["api_session"].value
        new_csrf = refreshed.cookies["api_csrf"].value
        assert new_token != token
        assert (await client.get("/api/v1/users/me", headers={"Cookie": cookie_header})).status == 401

        new_cookie = f"api_session={new_token}; api_csrf={new_csrf}"
        directory.active = False
        assert (await client.get("/api/v1/users/me", headers={"Cookie": new_cookie})).status == 403
        directory.active = True

        logout = await client.post(
            "/api/v1/auth/logout",
            headers={"Cookie": new_cookie, "X-CSRF-Token": new_csrf},
        )
        assert logout.status == 204
        assert (await client.get("/api/v1/users/me", headers={"Cookie": new_cookie})).status == 401
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_legacy_tma_auth_remains_available_when_new_auth_is_disabled(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_new_auth=False,
        enable_owner_dashboard=False,
        administration_roles="Главный Администратор",
    )
    db = Database(str(tmp_path / "legacy-auth.sqlite3"))
    await db.init()
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, Directory(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        response = await client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"TMA {signed_user(now)}"},
        )
        assert response.status == 200
    finally:
        await client.close()
