from __future__ import annotations

from pathlib import Path

from aiohttp import web

from app.api.v1 import OWNER_PAGE


STATIC = Path(__file__).resolve().parents[1] / "app" / "miniapp" / "static"


async def app_page(_request: web.Request) -> web.Response:
    return web.FileResponse(STATIC / "index.html")


async def owner_page(_request: web.Request) -> web.Response:
    return web.Response(text=OWNER_PAGE, content_type="text/html")


async def asset(request: web.Request) -> web.Response:
    name = request.match_info["name"]
    if name not in {"app.css", "app-v2.js", "icons.svg", "owner.css", "owner.js"}:
        raise web.HTTPNotFound()
    return web.FileResponse(STATIC / name, headers={"Cache-Control": "no-store"})


async def bootstrap(_request: web.Request) -> web.Response:
    return web.json_response({"data": {
        "user": {"telegramId": 101, "displayName": "Preview_Admin", "telegramName": "Тестовый Администратор", "position": "Главный Администратор", "adminLevel": "6", "points": 1250, "isLeadership": True, "avatarUrl": ""},
        "permissions": {"canViewLeadership": True, "canCheckOthers": True, "canBroadcast": True, "canChangePosition": True},
        "statistics": {"id": 2, "nickname": "Preview_Admin", "position": "Главный Администратор", "adminLevel": "6", "appointedAt": "01.10.2026", "points": 1250, "telegramUsername": "preview", "stats": [{"key": "reports", "label": "Отчёты", "value": "12"}]},
        "staff": [{"id": 3, "nickname": "Junior_Admin", "position": "Младший модератор", "adminLevel": "1", "appointedAt": "10.10.2026", "points": 340, "telegramUsername": "junior", "stats": []}],
        "products": [{"id": "vip", "name": "VIP-награда", "description": "Тестовая карточка товара", "price": 600, "stock": 5}],
        "staffPositions": ["Младший модератор", "Модератор", "Главный Администратор"],
        "notifications": [], "unreadNotificationCount": 0,
        "server": {"number": 92, "dataUpdatedAt": None},
    }})


async def owner_api(request: web.Request) -> web.Response:
    path = request.path
    if path.endswith("/auth/me"):
        return web.json_response({"data": {"telegram_id": 92, "expires_at": 2_000_000_000}})
    if path.endswith("/overview"):
        return web.json_response({"data": {"database": {"status": "AVAILABLE", "reports": 42}, "sheets": {"status": "AVAILABLE"}, "bot": {"status": "AVAILABLE"}, "mini_app": {"status": "AVAILABLE"}, "render": {"status": "AVAILABLE"}, "wallet_integrity": {"status": "HEALTHY"}, "alerts": {"status": "AVAILABLE"}, "owner": {"status": "AUTHENTICATED"}}})
    if path.endswith("/bot/statistics"):
        return web.json_response({"data": {"status": "AVAILABLE", "updates_total": 120, "commands_total": 34, "handler_errors_total": 0, "active_users": 19, "average_processing_ms": 8.2}})
    if path.endswith("/api/metrics"):
        return web.json_response({"data": {"sampled_requests": 320, "requests_per_minute": 5.3, "average_latency_ms": 12.1, "p95_latency_ms": 31.0, "p99_latency_ms": 45.0, "status_groups": {"2xx": 318, "4xx": 2}, "routes": {}}})
    if path.endswith("/database/status"):
        return web.json_response({"data": {"status": "AVAILABLE", "probe_latency_ms": 1.2, "counts": {"reports": 42, "purchases": 8}}})
    if path.endswith("/sheets/status"):
        return web.json_response({"data": {"status": "AVAILABLE", "requests_total": 51, "errors_total": 0, "average_latency_ms": 82}})
    if path.endswith("/wallet/integrity"):
        return web.json_response({"data": {"status": "HEALTHY", "purchases": {"total": 8, "fulfilled": 7, "pending": 1, "failed": 0}, "wallets": {"count": 19, "balance_points_total": 8400}, "outbox": {"pending": 1, "failed": 0}, "ledger_mismatches": 0}})
    if path.endswith("/alerts"):
        return web.json_response({"data": {"status": "CLEAR", "items": []}})
    if path.endswith(("/security/events", "/security/sessions", "/audit")):
        return web.json_response({"data": [], "pagination": {"page": 1, "page_size": 50, "total_items": 0, "total_pages": 0}})
    if path.endswith("/system/status"):
        return web.json_response({"data": {"status": "AVAILABLE", "process_uptime_seconds": 3600, "features": {"rest_api_v1": True, "owner_dashboard": True, "new_auth": True, "outbox_worker": True}, "render": {"status": "AVAILABLE", "region": "preview"}}})
    raise web.HTTPNotFound()


def create_app() -> web.Application:
    application = web.Application()
    application.router.add_get("/app", app_page)
    application.router.add_get("/app/assets/{name}", asset)
    application.router.add_post("/api/miniapp/bootstrap", bootstrap)
    application.router.add_get("/owner", owner_page)
    application.router.add_get("/owner/assets/{name}", asset)
    application.router.add_get("/api/v1/{tail:.*}", owner_api)
    return application


if __name__ == "__main__":
    web.run_app(create_app(), host="127.0.0.1", port=8765)
