import base64
import hashlib
import hmac
import json
import struct
from http.cookies import SimpleCookie
from urllib.parse import parse_qsl, urlencode

import pytest
from aiohttp.test_utils import TestClient, TestServer

from app.api.v1 import register_v1_routes
from app.config import Settings
from app.db import Database
from app.models import Administrator

TOKEN = "123456789:test-token"
OWNER_ID = 6200000062
TOTP_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
TOTP_SETTINGS = json.dumps({str(OWNER_ID): TOTP_SECRET})


def totp_code(now: int, secret: str = TOTP_SECRET) -> str:
    key = base64.b32decode(secret)
    counter = now // 30
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{number:06d}"


def signed_data(now: int, user_id: int = OWNER_ID, query_id: str | None = None) -> str:
    values = {"auth_date": str(now), "user": json.dumps({"id": user_id, "first_name": "Owner"}, separators=(",", ":"))}
    if query_id:
        values["query_id"] = query_id
    check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


class ActiveOwner:
    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        return Administrator(2, OWNER_ID, "OwnerNick", "Chief", "6", "01.01.2026", 0, {}) if telegram_id == OWNER_ID else None


class UnavailableSheets:
    async def find_by_telegram_id(self, telegram_id, force_refresh=False):
        raise RuntimeError("simulated Google Sheets outage")

    def diagnostics(self):
        return {"status": "DEGRADED", "errors_total": 1, "last_error_type": "RuntimeError"}


@pytest.mark.asyncio
async def test_owner_cookie_session_requires_csrf_and_can_be_revoked(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=True,
        owner_telegram_ids=str(OWNER_ID),
        owner_totp_secrets_json=TOTP_SETTINGS,
        owner_session_ttl_seconds=900,
        leadership_roles="Chief",
    )
    db = Database(str(tmp_path / "owner.sqlite3"))
    await db.init()
    assert await db.record_purchase(OWNER_ID, "day_off", 10, "owner-monitoring-pending")
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, UnavailableSheets(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        page = await client.get("/owner")
        assert page.status == 200
        page_text = await page.text()
        assert "data-navigation" in page_text
        assert 'href="#owner-main"' in page_text
        assert "data-mobile-menu" in page_text
        assert 'name="theme-color"' in page_text
        assert page_text.count('autocomplete="one-time-code"') == 1
        owner_js = await client.get("/owner/assets/owner.js")
        assert owner_js.status == 200
        owner_js_text = await owner_js.text()
        assert "loadDashboard" in owner_js_text
        assert 'querySelector("[data-totp]")' in owner_js_text
        assert "totpCode" in owner_js_text
        assert "postOwnerAction" in owner_js_text
        assert "renderTimeSeriesChart" in owner_js_text
        assert "createElementNS" in owner_js_text
        assert "◫" not in owner_js_text
        for path in (
            "/api/v1/owner/bot/statistics",
            "/api/v1/owner/sheets/status",
            "/api/v1/owner/wallet/integrity",
            "/api/v1/owner/alerts",
            "/api/v1/owner/system/status",
        ):
            assert path in owner_js_text
        owner_css = await client.get("/owner/assets/owner.css")
        assert owner_css.status == 200
        owner_css_text = await owner_css.text()
        assert "@media (max-width: 720px)" in owner_css_text
        assert "env(safe-area-inset-bottom)" in owner_css_text
        assert "prefers-reduced-motion: reduce" in owner_css_text
        assert "linear-gradient" not in owner_css_text
        owner_icons = await client.get("/owner/assets/owner-icons.svg")
        assert owner_icons.status == 200
        owner_icons_text = await owner_icons.text()
        assert 'symbol id="overview"' in owner_icons_text
        assert 'symbol id="menu"' in owner_icons_text
        denied_asset = await client.get("/owner/assets/../../app.py")
        assert denied_asset.status == 404
        unauthorized_overview = await client.get("/api/v1/owner/overview")
        assert unauthorized_overview.status == 401
        login = await client.post("/api/v1/auth/telegram", json={"initData": signed_data(now), "totpCode": totp_code(now)})
        assert login.status == 200
        assert "HttpOnly" in login.headers["Set-Cookie"]
        cookies = SimpleCookie()
        for header in login.headers.getall("Set-Cookie"):
            cookies.load(header)
        csrf = cookies["owner_csrf"].value
        session = cookies["owner_session"].value
        assert cookies["owner_session"]["secure"]
        assert cookies["owner_session"]["samesite"] == "Strict"
        cookie_header = f"owner_session={session}; owner_csrf={csrf}"

        sessions = await client.get("/api/v1/owner/security/sessions", headers={"Cookie": cookie_header})
        assert sessions.status == 200
        session_data = (await sessions.json())["data"]
        assert len(session_data) == 1
        assert "token_hash" not in session_data[0]

        overview = await client.get("/api/v1/owner/overview", headers={"Cookie": cookie_header})
        assert overview.status == 200
        overview_data = (await overview.json())["data"]
        assert overview_data["bot"]["status"] == "DATA_UNAVAILABLE"
        assert overview_data["sheets"]["status"] == "DEGRADED"
        metrics = await client.get("/api/v1/owner/api/metrics", headers={"Cookie": cookie_header})
        assert metrics.status == 200
        metrics_data = (await metrics.json())["data"]
        assert metrics_data["sampled_requests"] >= 1
        assert "telegram_id" not in metrics_data
        assert len(metrics_data["time_series"]) == 12
        assert all({"started_at", "requests", "errors"} <= item.keys() for item in metrics_data["time_series"])
        assert sum(item["requests"] for item in metrics_data["time_series"]) >= 1
        assert sum(item["errors"] for item in metrics_data["time_series"]) >= 1
        assert all(
            right["started_at"] - left["started_at"] == 300
            for left, right in zip(metrics_data["time_series"], metrics_data["time_series"][1:])
        )
        database = await client.get("/api/v1/owner/database/status", headers={"Cookie": cookie_header})
        assert database.status == 200
        assert (await database.json())["data"]["status"] == "AVAILABLE"

        bot_statistics = await client.get("/api/v1/owner/bot/statistics", headers={"Cookie": cookie_header})
        assert bot_statistics.status == 200
        assert (await bot_statistics.json())["data"]["status"] == "DATA_UNAVAILABLE"

        sheets_status = await client.get("/api/v1/owner/sheets/status", headers={"Cookie": cookie_header})
        assert sheets_status.status == 200
        assert (await sheets_status.json())["data"]["status"] == "DEGRADED"

        wallet_integrity = await client.get("/api/v1/owner/wallet/integrity", headers={"Cookie": cookie_header})
        assert wallet_integrity.status == 200
        wallet_data = (await wallet_integrity.json())["data"]
        assert wallet_data["status"] == "ATTENTION_REQUIRED"
        assert wallet_data["purchases"]["pending"] == 1

        alerts = await client.get("/api/v1/owner/alerts", headers={"Cookie": cookie_header})
        assert alerts.status == 200
        alert_data = (await alerts.json())["data"]
        assert any(item["code"] == "PENDING_PURCHASES" for item in alert_data["items"])

        system_status = await client.get("/api/v1/owner/system/status", headers={"Cookie": cookie_header})
        assert system_status.status == 200
        system_data = (await system_status.json())["data"]
        assert system_data["status"] == "AVAILABLE"
        assert system_data["features"]["rest_api_v1"] is True

        denied = await client.post("/api/v1/auth/logout", headers={"Cookie": cookie_header})
        assert denied.status == 403
        logout = await client.post("/api/v1/auth/logout", headers={"Cookie": cookie_header, "X-CSRF-Token": csrf})
        assert logout.status == 204
        revoked = await client.get("/api/v1/owner/overview", headers={"Cookie": cookie_header})
        assert revoked.status == 401
        assert (await client.get("/api/v1/owner/api/metrics", headers={"Cookie": cookie_header})).status == 401
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_owner_login_rejects_non_owner_and_oversized_chunked_body(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=True,
        owner_telegram_ids=str(OWNER_ID),
        owner_totp_secrets_json=TOTP_SETTINGS,
        owner_session_ttl_seconds=900,
        leadership_roles="Chief",
    )
    db = Database(str(tmp_path / "owner-deny.sqlite3"))
    await db.init()
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, ActiveOwner(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        denied = await client.post("/api/v1/auth/telegram", json={"initData": signed_data(now, OWNER_ID + 1)})
        assert denied.status == 403
        huge = await client.post("/api/v1/auth/telegram", data=(bytearray(b"x" * 12_001)), headers={"Content-Type": "application/json", "Transfer-Encoding": "chunked"})
        assert huge.status == 400
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_owner_login_rejects_replayed_telegram_init_data(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=True,
        owner_telegram_ids=str(OWNER_ID),
        owner_totp_secrets_json=TOTP_SETTINGS,
        owner_session_ttl_seconds=900,
        leadership_roles="Chief",
    )
    db = Database(str(tmp_path / "owner-replay.sqlite3"))
    await db.init()
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, ActiveOwner(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        payload = signed_data(now)
        first = await client.post("/api/v1/auth/telegram", json={"initData": payload, "totpCode": totp_code(now)})
        reordered_payload = urlencode(list(reversed(parse_qsl(payload, keep_blank_values=True))))
        second = await client.post("/api/v1/auth/telegram", json={"initData": reordered_payload, "totpCode": totp_code(now)})
        assert first.status == 200
        assert second.status == 409
        assert (await second.json())["error"]["code"] == "AUTH_REPLAY_REJECTED"
        cookies = SimpleCookie()
        for header in first.headers.getall("Set-Cookie"):
            cookies.load(header)
        cookie_header = f"owner_session={cookies['owner_session'].value}; owner_csrf={cookies['owner_csrf'].value}"
        events = await client.get("/api/v1/owner/security/events", headers={"Cookie": cookie_header})
        assert events.status == 200
        assert any(item["type"] == "owner.login.replay" for item in (await events.json())["data"])
        audit = await client.get("/api/v1/owner/audit", headers={"Cookie": cookie_header})
        audit_events = (await audit.json())["data"]
        assert any(item["type"] == "owner.login" for item in audit_events)
        assert any(item["type"] == "owner.api.read" for item in audit_events)
        async with db.connect() as connection:
            cursor = await connection.execute("SELECT COUNT(*) AS count FROM owner_sessions")
            assert (await cursor.fetchone())["count"] == 1
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_owner_login_requires_totp_and_rejects_reused_totp_step(tmp_path):
    now = 1_800_000_000
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=True,
        owner_telegram_ids=str(OWNER_ID),
        owner_totp_secrets_json=TOTP_SETTINGS,
        owner_session_ttl_seconds=900,
        administration_roles="Chief",
        leadership_roles="Chief",
    )
    db = Database(str(tmp_path / "owner-mfa.sqlite3"))
    await db.init()
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, ActiveOwner(), db=db, clock=lambda: now)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        init_data = signed_data(now)
        missing = await client.post("/api/v1/auth/telegram", json={"initData": init_data})
        assert missing.status == 401
        assert (await missing.json())["error"]["code"] == "MFA_REQUIRED"

        code = totp_code(now)
        login = await client.post("/api/v1/auth/telegram", json={"initData": init_data, "totpCode": code})
        assert login.status == 200
        new_signed_payload = signed_data(now, query_id="distinct-signed-payload")
        replayed_code = await client.post("/api/v1/auth/telegram", json={"initData": new_signed_payload, "totpCode": code})
        assert replayed_code.status == 409
        assert (await replayed_code.json())["error"]["code"] == "MFA_REPLAY_REJECTED"
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_refresh_rotates_owner_session_and_expired_session_is_rejected(tmp_path):
    now = [1_800_000_000]
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=True,
        owner_telegram_ids=str(OWNER_ID),
        owner_totp_secrets_json=TOTP_SETTINGS,
        owner_session_ttl_seconds=60,
        leadership_roles="Chief",
    )
    db = Database(str(tmp_path / "owner-refresh.sqlite3"))
    await db.init()
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, ActiveOwner(), db=db, clock=lambda: now[0])
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        login = await client.post("/api/v1/auth/telegram", json={"initData": signed_data(now[0]), "totpCode": totp_code(now[0])})
        old_cookies = SimpleCookie()
        for header in login.headers.getall("Set-Cookie"):
            old_cookies.load(header)
        old_csrf = old_cookies["owner_csrf"].value
        old_token = old_cookies["owner_session"].value
        old_cookie_header = f"owner_session={old_token}; owner_csrf={old_csrf}"

        refreshed = await client.post("/api/v1/auth/refresh", headers={"Cookie": old_cookie_header, "X-CSRF-Token": old_csrf})
        assert refreshed.status == 200
        assert old_token not in refreshed.headers["Set-Cookie"]
        assert (await client.get("/api/v1/owner/overview", headers={"Cookie": old_cookie_header})).status == 401

        new_cookies = SimpleCookie()
        for header in refreshed.headers.getall("Set-Cookie"):
            new_cookies.load(header)
        now[0] += 61
        new_cookie_header = f"owner_session={new_cookies['owner_session'].value}; owner_csrf={new_cookies['owner_csrf'].value}"
        assert (await client.get("/api/v1/owner/overview", headers={"Cookie": new_cookie_header})).status == 401
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_owner_mutations_require_csrf_step_up_and_remain_non_destructive(tmp_path):
    now = [1_800_000_000]
    settings = Settings.model_construct(
        bot_token=TOKEN,
        mini_app_auth_max_age_seconds=600,
        enable_rest_api_v1=True,
        enable_owner_dashboard=True,
        owner_telegram_ids=str(OWNER_ID),
        owner_totp_secrets_json=TOTP_SETTINGS,
        owner_session_ttl_seconds=900,
        leadership_roles="Chief",
    )
    db = Database(str(tmp_path / "owner-mutations.sqlite3"))
    await db.init()
    app = __import__("aiohttp").web.Application()
    register_v1_routes(app, settings, UnavailableSheets(), db=db, clock=lambda: now[0])
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        login = await client.post("/api/v1/auth/telegram", json={"initData": signed_data(now[0]), "totpCode": totp_code(now[0])})
        cookies = SimpleCookie()
        for header in login.headers.getall("Set-Cookie"):
            cookies.load(header)
        csrf = cookies["owner_csrf"].value
        current_token = cookies["owner_session"].value
        cookie_header = f"owner_session={current_token}; owner_csrf={csrf}"
        second_token = "s" * 64
        await db.create_owner_session(hashlib.sha256(second_token.encode()).hexdigest(), hashlib.sha256(b"other-csrf").hexdigest(), OWNER_ID, now[0], now[0] + 900)

        no_csrf = await client.post("/api/v1/owner/sessions/revoke", headers={"Cookie": cookie_header}, json={"scope": "others", "totpCode": totp_code(now[0] + 30)})
        assert no_csrf.status == 403

        now[0] += 30
        revoked = await client.post("/api/v1/owner/sessions/revoke", headers={"Cookie": cookie_header, "X-CSRF-Token": csrf}, json={"scope": "others", "totpCode": totp_code(now[0])})
        assert revoked.status == 200
        assert (await revoked.json())["data"]["revoked"] == 1
        assert await db.get_owner_session(hashlib.sha256(second_token.encode()).hexdigest(), now[0]) is None

        now[0] += 30
        reconciliation = await client.post("/api/v1/owner/reconciliation/run", headers={"Cookie": cookie_header, "X-CSRF-Token": csrf}, json={"mode": "dry_run", "totpCode": totp_code(now[0])})
        assert reconciliation.status == 503
        assert (await reconciliation.json())["error"]["code"] == "SERVICE_UNAVAILABLE"

        now[0] += 30
        acknowledged = await client.post("/api/v1/owner/alerts/acknowledge", headers={"Cookie": cookie_header, "X-CSRF-Token": csrf}, json={"code": "PENDING_PURCHASES", "totpCode": totp_code(now[0])})
        assert acknowledged.status == 200
        assert (await acknowledged.json())["data"]["acknowledged"] == "PENDING_PURCHASES"
    finally:
        await client.close()
