from __future__ import annotations

import base64
import hmac
import json
import hashlib
import logging
import os
import re
import secrets
import struct
import time
import uuid
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

from aiohttp import web

from ..config import Settings
from ..core.security import is_chief_role, normalize_role, permissions_for_role
from ..core.rate_limit import BoundedRateLimiter
from ..miniapp.api import serialize_notification, serialize_product
from ..miniapp.auth import MiniAppAuthError, TelegramWebAppUser, validate_init_data

logger = logging.getLogger(__name__)
REQUEST_ID_KEY = web.RequestKey("request_id", str)
OWNER_ID_KEY = web.RequestKey("owner_id", int)
OWNER_STATIC_ROOT = Path(__file__).resolve().parents[1] / "miniapp" / "static"
OWNER_PAGE = """<!doctype html>
<html lang=\"ru\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">
  <meta name=\"color-scheme\" content=\"dark\">
  <meta name=\"theme-color\" content=\"#141412\">
  <title>TASHKENT ADMIN — Owner Control Center</title>
  <link rel=\"stylesheet\" href=\"/owner/assets/owner.css\">
  <script src=\"https://telegram.org/js/telegram-web-app.js\" defer></script>
  <script type=\"module\" src=\"/owner/assets/owner.js\"></script>
</head>
<body>
  <a class=\"skip-link\" href=\"#owner-main\">Перейти к содержимому</a>
  <div class=\"owner-shell\">
    <button class=\"drawer-backdrop\" type=\"button\" data-drawer-backdrop aria-label=\"Закрыть меню\" hidden></button>
    <aside class=\"sidebar\" data-sidebar aria-label=\"Навигация владельца\">
      <a class=\"brand\" href=\"#overview\" aria-label=\"TASHKENT ADMIN — обзор\">
        <span class=\"brand-mark\" aria-hidden=\"true\"><svg><use href=\"/owner/assets/owner-icons.svg#shield\"></use></svg></span>
        <span>TASHKENT ADMIN<small>OWNER CONTROL CENTER</small></span>
      </a>
      <nav aria-label=\"Разделы панели\" data-navigation></nav>
      <div class=\"side-footer\"><span class=\"status-dot\" aria-hidden=\"true\"></span> Защищённая сессия</div>
    </aside>
    <main class=\"workspace\" id=\"owner-main\" tabindex=\"-1\">
      <header class=\"topbar\">
        <button class=\"icon-button mobile-menu\" type=\"button\" data-mobile-menu aria-label=\"Открыть меню\" aria-expanded=\"false\">
          <svg aria-hidden=\"true\"><use href=\"/owner/assets/owner-icons.svg#menu\"></use></svg>
        </button>
        <div class=\"heading-group\"><p class=\"eyebrow\">CONTROL CENTER</p><h1 data-heading>Обзор системы</h1></div>
        <div class=\"top-actions\">
          <span data-last-updated>Данные ещё не загружены</span>
          <button class=\"secondary-button\" type=\"button\" data-refresh hidden>
            <svg aria-hidden=\"true\"><use href=\"/owner/assets/owner-icons.svg#refresh\"></use></svg><span>Обновить</span>
          </button>
          <button class=\"primary-button\" type=\"button\" data-login>
            <svg aria-hidden=\"true\"><use href=\"/owner/assets/owner-icons.svg#login\"></use></svg><span>Войти</span>
          </button>
          <button class=\"secondary-button\" type=\"button\" data-logout hidden>
            <svg aria-hidden=\"true\"><use href=\"/owner/assets/owner-icons.svg#logout\"></use></svg><span>Выйти</span>
          </button>
        </div>
      </header>
      <p data-status class=\"notice\" role=\"status\" aria-live=\"polite\">Панель доступна только владельцу. Подтвердите вход.</p>
      <section class=\"auth-panel\" data-mfa-prompt aria-labelledby=\"mfa-title\">
        <div class=\"auth-icon\" aria-hidden=\"true\"><svg><use href=\"/owner/assets/owner-icons.svg#shield\"></use></svg></div>
        <div class=\"auth-copy\"><h2 id=\"mfa-title\">Защищённый вход</h2><p id=\"mfa-help\">Введите текущий 6-значный код из приложения-аутентификатора.</p></div>
        <label class=\"mfa-field\" for=\"owner-totp\"><span>Одноразовый код MFA</span><input class=\"mfa-input\" id=\"owner-totp\" name=\"owner-totp\" data-totp type=\"text\" inputmode=\"numeric\" autocomplete=\"one-time-code\" pattern=\"[0-9]{6}\" maxlength=\"6\" spellcheck=\"false\" aria-describedby=\"mfa-help\"></label>
      </section>
      <div class=\"dashboard-view\" data-view hidden aria-live=\"polite\"></div>
    </main>
  </div>
</body>
</html>"""


OPENAPI: dict[str, Any] = {
    "openapi": "3.0.3",
    "info": {"title": "Tashkent Admin Manager API", "version": "1.0.0"},
    "paths": {
        "/api/v1/auth/telegram": {"post": {"responses": {"200": {"description": "Session created"}, "401": {"description": "Unauthorized"}, "403": {"description": "Forbidden"}, "429": {"description": "Rate limited"}}}},
        "/api/v1/auth/me": {"get": {"responses": {"200": {"description": "Current session"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/auth/refresh": {"post": {"responses": {"200": {"description": "Session rotated"}, "401": {"description": "Unauthorized"}, "403": {"description": "CSRF rejected"}}}},
        "/api/v1/auth/logout": {"post": {"responses": {"204": {"description": "Session revoked"}, "401": {"description": "Unauthorized"}, "403": {"description": "CSRF rejected"}}}},
        "/api/v1/system/version": {"get": {"responses": {"200": {"description": "Version"}}}},
        "/api/v1/users/me": {"get": {"responses": {"200": {"description": "Current user"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/users/me/statistics": {"get": {"responses": {"200": {"description": "Current user's report statistics"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/admins": {"get": {"responses": {"200": {"description": "Administrator directory"}, "401": {"description": "Unauthorized"}, "403": {"description": "Forbidden"}}}},
        "/api/v1/admins/{telegram_id}": {"get": {"responses": {"200": {"description": "Administrator details"}, "404": {"description": "Not found"}}}},
        "/api/v1/admins/{telegram_id}/statistics": {"get": {"responses": {"200": {"description": "Administrator source statistics"}, "404": {"description": "Not found"}}}},
        "/api/v1/admins/{telegram_id}/history": {"get": {"responses": {"200": {"description": "Paginated role change history"}, "403": {"description": "Forbidden"}}}},
        "/api/v1/roles": {"get": {"responses": {"200": {"description": "Configured role registry"}}}},
        "/api/v1/roles/{role_id}": {"get": {"responses": {"200": {"description": "Configured role details"}, "404": {"description": "Not found"}}}},
        "/api/v1/roles/history": {"get": {"responses": {"200": {"description": "Paginated role assignment audit"}, "403": {"description": "Forbidden"}}}},
        "/api/v1/reports": {"get": {"responses": {"200": {"description": "Paginated reports"}, "401": {"description": "Unauthorized"}}}, "post": {"responses": {"201": {"description": "Report accepted"}, "409": {"description": "Idempotency conflict"}, "422": {"description": "Validation failed"}}}},
        "/api/v1/reports/{report_id}": {"get": {"responses": {"200": {"description": "Report"}, "404": {"description": "Not found"}}}},
        "/api/v1/reports/{report_id}/approve": {"post": {"responses": {"200": {"description": "Report approved"}, "403": {"description": "Forbidden"}, "409": {"description": "Decision conflict"}}}},
        "/api/v1/reports/{report_id}/reject": {"post": {"responses": {"200": {"description": "Report rejected"}, "403": {"description": "Forbidden"}, "409": {"description": "Decision conflict"}}}},
        "/api/v1/statistics/overview": {"get": {"responses": {"200": {"description": "Available aggregate statistics"}}}},
        "/api/v1/statistics/administrators": {"get": {"responses": {"200": {"description": "Administrator aggregate statistics"}}}},
        "/api/v1/statistics/reports": {"get": {"responses": {"200": {"description": "Report statistics"}}}},
        "/api/v1/statistics/activity": {"get": {"responses": {"200": {"description": "Daily report activity"}}}},
        "/api/v1/store/products": {"get": {"responses": {"200": {"description": "Products"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/store/products/{product_id}": {"get": {"responses": {"200": {"description": "Product"}, "404": {"description": "Not found"}}}},
        "/api/v1/store/purchases": {"get": {"responses": {"200": {"description": "Current user's purchases"}}}, "post": {"responses": {"201": {"description": "Purchase committed"}, "409": {"description": "Insufficient balance or idempotency conflict"}, "503": {"description": "Wallet cutover disabled"}}}},
        "/api/v1/admins/{telegram_id}/role": {"patch": {"responses": {"202": {"description": "Role change queued"}, "403": {"description": "Forbidden"}, "409": {"description": "Self change or idempotency conflict"}}}},
        "/api/v1/store/purchases/{purchase_id}": {"get": {"responses": {"200": {"description": "Purchase"}, "404": {"description": "Not found"}}}},
        "/api/v1/notifications": {"get": {"responses": {"200": {"description": "Notifications"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/notifications/unread-count": {"get": {"responses": {"200": {"description": "Unread count"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/notifications/read-all": {"post": {"responses": {"200": {"description": "Notifications marked read"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/notifications/{id}/read": {"patch": {"responses": {"204": {"description": "Marked read"}, "401": {"description": "Unauthorized"}, "404": {"description": "Not found"}}}},
        "/api/v1/owner/overview": {"get": {"responses": {"200": {"description": "Owner overview"}, "401": {"description": "Unauthorized"}, "403": {"description": "Forbidden"}}}},
        "/api/v1/owner/bot/statistics": {"get": {"responses": {"200": {"description": "Measured bot runtime statistics or explicit unavailable fields"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/owner/api/metrics": {"get": {"responses": {"200": {"description": "Bounded in-process HTTP aggregates"}, "401": {"description": "Unauthorized"}, "403": {"description": "Forbidden"}}}},
        "/api/v1/owner/database/status": {"get": {"responses": {"200": {"description": "Database probe and local aggregate counts"}, "401": {"description": "Unauthorized"}, "403": {"description": "Forbidden"}, "503": {"description": "Database unavailable"}}}},
        "/api/v1/owner/security/events": {"get": {"responses": {"200": {"description": "Recent warning and critical security events"}, "401": {"description": "Unauthorized"}, "403": {"description": "Forbidden"}}}},
        "/api/v1/owner/security/sessions": {"get": {"responses": {"200": {"description": "Active sessions without secret identifiers"}, "401": {"description": "Unauthorized"}, "403": {"description": "Forbidden"}}}},
        "/api/v1/owner/sheets/status": {"get": {"responses": {"200": {"description": "Non-secret Google Sheets integration diagnostics"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/owner/wallet/integrity": {"get": {"responses": {"200": {"description": "Read-only local financial integrity aggregates"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/owner/alerts": {"get": {"responses": {"200": {"description": "Derived read-only operational alerts"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/owner/audit": {"get": {"responses": {"200": {"description": "Recent owner audit events"}, "401": {"description": "Unauthorized"}, "403": {"description": "Forbidden"}}}},
        "/api/v1/owner/system/status": {"get": {"responses": {"200": {"description": "Current-process and feature status"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/owner/sessions/revoke": {"post": {"responses": {"200": {"description": "Other owner sessions revoked"}, "401": {"description": "MFA rejected"}, "403": {"description": "CSRF rejected"}}}},
        "/api/v1/owner/reconciliation/run": {"post": {"responses": {"200": {"description": "Read-only reconciliation dry-run"}, "409": {"description": "Mutating mode rejected"}}}},
        "/api/v1/owner/alerts/acknowledge": {"post": {"responses": {"200": {"description": "Alert acknowledgement audited"}, "422": {"description": "Unsupported alert code"}}}},
        "/api/v1/wallet": {"get": {"responses": {"200": {"description": "Wallet"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/wallet/transactions": {"get": {"responses": {"200": {"description": "Wallet transactions"}, "401": {"description": "Unauthorized"}}}},
        "/api/v1/wallet/transactions/{transaction_id}": {"get": {"responses": {"200": {"description": "Wallet transaction"}, "404": {"description": "Not found"}}}},
    },
}


def _request_id(request: web.Request) -> str:
    return request[REQUEST_ID_KEY]


def _error(request: web.Request, code: str, message: str, status: int) -> web.Response:
    return web.json_response(
        {"error": {"code": code, "message": message, "request_id": _request_id(request)}},
        status=status,
    )


def _owner_ids(settings: Settings) -> frozenset[int]:
    return settings.owner_ids


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _owner_totp_step(settings: Settings, user_id: int, supplied_code: Any, now: int) -> int | None:
    if not isinstance(supplied_code, str) or not re.fullmatch(r"[0-9]{6}", supplied_code):
        return None
    try:
        secret_map = json.loads(settings.owner_totp_secrets_json)
        encoded = secret_map.get(str(user_id)) if isinstance(secret_map, dict) else None
        if not isinstance(encoded, str) or not re.fullmatch(r"[A-Z2-7]{26,128}", encoded.upper()):
            return None
        secret = base64.b32decode(encoded.upper() + "=" * (-len(encoded) % 8), casefold=False)
        if len(secret) < 16:
            return None
    except (AttributeError, ValueError, TypeError, json.JSONDecodeError):
        return None
    current_step = now // 30
    for step in (current_step, current_step - 1, current_step + 1):
        digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        number = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
        if hmac.compare_digest(f"{number:06d}", supplied_code):
            return step
    return None


def _page_params(request: web.Request) -> tuple[int, int] | None:
    try:
        page = int(request.query.get("page", "1"))
        page_size = int(request.query.get("page_size", "50"))
    except ValueError:
        return None
    if page < 1 or page > 100_000 or page_size < 1 or page_size > 100:
        return None
    return page, page_size


def _report_json(row: Any) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "telegram_id": int(row["telegram_user_id"]),
        "nickname": str(row["nickname"]),
        "admins_online": int(row["admins_online"]),
        "helpers_online": int(row["helpers_online"]),
        "leaders_online": int(row["leaders_online"]),
        "created_at": row["created_at"],
        "status": row["status"] if "status" in row.keys() else "pending",
    }


def _role_id(display_name: str) -> str:
    normalized = normalize_role(display_name)
    known = {
        "младший модератор": "junior_moderator",
        "модератор": "moderator",
        "старший модератор": "senior_moderator",
        "куратор": "curator",
        "заместитель главного администратора": "deputy",
    }
    if is_chief_role(display_name):
        return "chief_admin"
    return known.get(normalized, f"legacy_{hashlib.sha256(normalized.encode('utf-8')).hexdigest()[:12]}")


def _staff_action_json(row: Any) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "target_id": row["target_user_id"],
        "target_nickname": row["target_nickname"],
        "old_role": row["old_position"],
        "new_role": row["new_position"],
        "reason": row["reason"],
        "actor_id": int(row["actor_user_id"]),
        "actor_nickname": row["actor_nickname"],
        "status": row["status"],
        "created_at": row["created_at"],
        "completed_at": row["completed_at"],
    }


def register_v1_routes(
    application: web.Application,
    settings: Settings,
    sheets: Any,
    *,
    db: Any,
    bot: Any = None,
    bot_telemetry: Any = None,
    clock: Callable[[], int | float] = time.time,
) -> None:
    if not settings.enable_rest_api_v1:
        return

    request_samples: deque[tuple[float, float, str, int]] = deque(maxlen=10_000)
    process_started_at = float(clock())
    audit_limiter = BoundedRateLimiter(10, 60, max_clients=10_000, clock=lambda: float(clock()))

    @web.middleware
    async def request_context(request: web.Request, handler: Any) -> web.StreamResponse:
        request_start = float(clock())
        candidate = request.headers.get("X-Request-ID", "")[:96]
        request[REQUEST_ID_KEY] = candidate if re.fullmatch(r"[A-Za-z0-9._:-]{1,96}", candidate) else str(uuid.uuid4())
        try:
            response = await handler(request)
        except web.HTTPException as error:
            if request.path.startswith("/api/v1/"):
                code = {400: "INVALID_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "REQUEST_TOO_LARGE", 429: "RATE_LIMITED"}.get(error.status, "HTTP_ERROR")
                response = _error(request, code, "Запрос не может быть обработан.", error.status)
            else:
                raise
        except Exception:
            logger.exception("Unhandled v1 request failure", extra={"request_id": _request_id(request)})
            response = _error(request, "INTERNAL_ERROR", "Не удалось обработать запрос.", 500)
        response.headers["X-Request-ID"] = _request_id(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        if request.secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.path.startswith("/api/v1/"):
            route = request.match_info.route
            resource = getattr(route, "resource", None)
            route_name = getattr(resource, "canonical", None) or getattr(route, "name", None) or "unmatched"
            # Keep only route templates, never query strings, identities or payloads.
            label = str(route_name)[:100]
            request_samples.append((float(clock()), max(0.0, float(clock()) - request_start), label, response.status))
            if request.path.startswith("/api/v1/owner/"):
                if response.status in {401, 403} and audit_limiter.allow(f"ip:{request.remote or 'unknown'}"):
                    await record_audit(request, "owner.access.denied", result=str(response.status), severity="WARNING", target_id=f"{request.method} {label}")
                elif request.method == "GET" and 200 <= response.status < 300:
                    await record_audit(request, "owner.api.read", result="success", actor_id=request.get(OWNER_ID_KEY), target_id=f"GET {label}")
        return response

    application.middlewares.append(request_context)
    auth_limiter = BoundedRateLimiter(5, 60, max_clients=10_000, clock=lambda: float(clock()))
    owner_action_limiter = BoundedRateLimiter(10, 60, max_clients=1_000, clock=lambda: float(clock()))
    write_limiter = BoundedRateLimiter(20, 60, max_clients=10_000, clock=lambda: float(clock()))

    async def read_json(request: web.Request, *, max_bytes: int = 8_000) -> dict[str, Any] | None:
        if request.content_type != "application/json" or (request.content_length is not None and request.content_length > max_bytes):
            return None
        try:
            raw = await request.content.read(max_bytes + 1)
            if len(raw) > max_bytes:
                return None
            body = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        return body if isinstance(body, dict) else None

    def operation_key(request: web.Request) -> str | None:
        value = request.headers.get("Idempotency-Key", "").strip()
        return value if re.fullmatch(r"[A-Za-z0-9:_-]{8,128}", value) else None

    def allow_write(request: web.Request, user_id: int) -> web.Response | None:
        if write_limiter.allow(f"{user_id}:{request.method}:{request.path}"):
            return None
        response = _error(request, "RATE_LIMITED", "Слишком много операций. Повторите позже.", 429)
        response.headers["Retry-After"] = "60"
        return response

    async def record_audit(request: web.Request, event_type: str, *, result: str, actor_id: int | None = None, severity: str = "INFO", target_id: str | None = None) -> None:
        try:
            await db.record_audit_event(
                event_type,
                request_id=_request_id(request),
                result=result,
                actor_id=actor_id,
                severity=severity,
                target_id=target_id,
            )
        except Exception:
            logger.exception("Could not persist security audit event", extra={"request_id": _request_id(request)})

    async def authenticate(request: web.Request):
        session_token = request.cookies.get("api_session", "") if settings.enable_new_auth else ""
        if session_token:
            if len(session_token) < 40 or len(session_token) > 128:
                return None, _error(request, "UNAUTHORIZED", "Сессия завершена.", 401)
            row = await db.get_api_session(_digest(session_token), int(clock()))
            if row is None:
                return None, _error(request, "UNAUTHORIZED", "Сессия завершена.", 401)
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                csrf_cookie = request.cookies.get("api_csrf", "")
                csrf_header = request.headers.get("X-CSRF-Token", "")
                if not csrf_cookie or not secrets.compare_digest(csrf_cookie, csrf_header) or not secrets.compare_digest(_digest(csrf_cookie), row["csrf_hash"]):
                    return None, _error(request, "CSRF_REJECTED", "Проверка запроса не пройдена.", 403)
            user_id = int(row["telegram_user_id"])
            try:
                admin = await sheets.find_by_telegram_id(user_id, force_refresh=True)
            except Exception:
                logger.exception("v1 session identity lookup failed", extra={"request_id": _request_id(request)})
                return None, _error(request, "SERVICE_UNAVAILABLE", "Источник данных временно недоступен.", 503)
            if admin is None:
                return None, _error(request, "FORBIDDEN", "Доступ разрешён только действующей администрации.", 403)
            user = TelegramWebAppUser(user_id, "", "", "", "")
            return (user, admin), None
        authorization = request.headers.get("Authorization", "")
        scheme, separator, payload = authorization.partition(" ")
        if not separator or scheme.casefold() != "tma" or not payload.strip():
            return None, _error(request, "UNAUTHORIZED", "Требуется авторизация Telegram.", 401)
        try:
            user = validate_init_data(
                payload.strip(),
                bot_token=settings.bot_token,
                max_age_seconds=settings.mini_app_auth_max_age_seconds,
                now=int(clock()),
            )
            admin = await sheets.find_by_telegram_id(user.id, force_refresh=True)
        except MiniAppAuthError:
            return None, _error(request, "UNAUTHORIZED", "Авторизация Telegram недействительна.", 401)
        except Exception:
            logger.exception("v1 identity lookup failed", extra={"request_id": _request_id(request)})
            return None, _error(request, "SERVICE_UNAVAILABLE", "Источник данных временно недоступен.", 503)
        if admin is None:
            return None, _error(request, "FORBIDDEN", "Доступ разрешён только действующей администрации.", 403)
        return (user, admin), None

    def set_owner_cookies(response: web.Response, token: str, csrf: str) -> None:
        response.set_cookie("owner_session", token, max_age=settings.owner_session_ttl_seconds, httponly=True, secure=True, samesite="Strict", path="/")
        response.set_cookie("owner_csrf", csrf, max_age=settings.owner_session_ttl_seconds, httponly=False, secure=True, samesite="Strict", path="/api/v1")

    def set_api_cookies(response: web.Response, token: str, csrf: str) -> None:
        response.set_cookie("api_session", token, max_age=settings.api_session_ttl_seconds, httponly=True, secure=True, samesite="Strict", path="/")
        response.set_cookie("api_csrf", csrf, max_age=settings.api_session_ttl_seconds, httponly=False, secure=True, samesite="Strict", path="/api/v1")

    async def api_session(request: web.Request, *, require_csrf: bool = False):
        if not settings.enable_new_auth:
            return None, _error(request, "NOT_FOUND", "Session authentication is disabled.", 404)
        token = request.cookies.get("api_session", "")
        if len(token) < 40 or len(token) > 128:
            return None, _error(request, "UNAUTHORIZED", "Требуется пользовательская сессия.", 401)
        row = await db.get_api_session(_digest(token), int(clock()))
        if row is None:
            return None, _error(request, "UNAUTHORIZED", "Сессия завершена.", 401)
        if require_csrf:
            csrf_cookie = request.cookies.get("api_csrf", "")
            csrf_header = request.headers.get("X-CSRF-Token", "")
            if not csrf_cookie or not secrets.compare_digest(csrf_cookie, csrf_header) or not secrets.compare_digest(_digest(csrf_cookie), row["csrf_hash"]):
                return None, _error(request, "CSRF_REJECTED", "Проверка запроса не пройдена.", 403)
        return (int(row["telegram_user_id"]), row, token), None

    async def owner_session(request: web.Request, *, require_csrf: bool = False):
        if not settings.enable_owner_dashboard:
            return None, _error(request, "NOT_FOUND", "Owner panel is disabled.", 404)
        token = request.cookies.get("owner_session", "")
        if len(token) < 40 or len(token) > 128:
            return None, _error(request, "UNAUTHORIZED", "Требуется сессия владельца.", 401)
        row = await db.get_owner_session(_digest(token), int(clock()))
        if row is None or int(row["telegram_user_id"]) not in _owner_ids(settings):
            return None, _error(request, "UNAUTHORIZED", "Сессия владельца завершена.", 401)
        request[OWNER_ID_KEY] = int(row["telegram_user_id"])
        if require_csrf:
            csrf_cookie = request.cookies.get("owner_csrf", "")
            csrf_header = request.headers.get("X-CSRF-Token", "")
            if not csrf_cookie or not secrets.compare_digest(csrf_cookie, csrf_header) or not secrets.compare_digest(_digest(csrf_cookie), row["csrf_hash"]):
                return None, _error(request, "CSRF_REJECTED", "Проверка запроса не пройдена.", 403)
        return (int(row["telegram_user_id"]), None, row, token), None

    async def authorize_owner_action(request: web.Request):
        session, error = await owner_session(request, require_csrf=True)
        if error is not None:
            return None, None, error
        user_id = session[0]
        if not owner_action_limiter.allow(f"owner:{user_id}"):
            response = _error(request, "RATE_LIMITED", "Слишком много защищённых действий. Повторите позже.", 429)
            response.headers["Retry-After"] = "60"
            return None, None, response
        if request.content_type != "application/json" or (request.content_length is not None and request.content_length > 2_000):
            return None, None, _error(request, "INVALID_REQUEST", "Некорректный запрос.", 400)
        try:
            raw_body = await request.content.read(2_001)
            body = json.loads(raw_body.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None, None, _error(request, "INVALID_REQUEST", "Некорректный запрос.", 400)
        if len(raw_body) > 2_000 or not isinstance(body, dict):
            return None, None, _error(request, "INVALID_REQUEST", "Некорректный запрос.", 400)
        now = int(clock())
        step = _owner_totp_step(settings, user_id, body.get("totpCode"), now)
        if step is None:
            await record_audit(request, "owner.step_up.failed", result="invalid", actor_id=user_id, severity="WARNING")
            return None, None, _error(request, "MFA_REQUIRED", "Требуется новый код второго фактора.", 401)
        if not await db.claim_owner_step_up(user_id, step, now, now + 90):
            await record_audit(request, "owner.step_up.replay", result="rejected", actor_id=user_id, severity="WARNING")
            return None, None, _error(request, "MFA_REPLAY_REJECTED", "Этот код второго фактора уже использован.", 409)
        return session, body, None

    async def create_owner_auth_session(request: web.Request) -> web.Response:
        if not auth_limiter.allow(f"ip:{request.remote or 'unknown'}"):
            response = _error(request, "RATE_LIMITED", "Слишком много попыток входа. Повторите позже.", 429)
            response.headers["Retry-After"] = "60"
            return response
        if request.content_type != "application/json" or (request.content_length is not None and request.content_length > 12_000):
            return _error(request, "INVALID_REQUEST", "Некорректный запрос авторизации.", 400)
        try:
            raw_body = await request.content.read(12_001)
            if len(raw_body) > 12_000:
                return _error(request, "INVALID_REQUEST", "Некорректный запрос авторизации.", 400)
            body = json.loads(raw_body.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _error(request, "INVALID_REQUEST", "Некорректный запрос авторизации.", 400)
        init_data = body.get("initData") if isinstance(body, dict) else None
        if not isinstance(init_data, str) or not init_data or len(init_data.encode("utf-8")) > 8192:
            return _error(request, "UNAUTHORIZED", "Данные Telegram отсутствуют или слишком велики.", 401)
        try:
            user = validate_init_data(init_data, bot_token=settings.bot_token, max_age_seconds=settings.mini_app_auth_max_age_seconds, now=int(clock()))
        except MiniAppAuthError:
            await record_audit(request, "owner.login.failed", result="invalid_init_data", severity="WARNING")
            return _error(request, "UNAUTHORIZED", "Авторизация Telegram недействительна.", 401)
        if user.id not in _owner_ids(settings):
            if not settings.enable_new_auth:
                await record_audit(request, "session.login.denied", result="feature_disabled", actor_id=user.id, severity="WARNING")
                return _error(request, "OWNER_REQUIRED", "Требуются полномочия владельца.", 403)
            try:
                admin = await sheets.find_by_telegram_id(user.id, force_refresh=True)
            except Exception:
                logger.exception("v1 login identity lookup failed", extra={"request_id": _request_id(request)})
                return _error(request, "SERVICE_UNAVAILABLE", "Источник данных временно недоступен.", 503)
            if admin is None:
                await record_audit(request, "session.login.denied", result="staff_membership", actor_id=user.id, severity="WARNING")
                return _error(request, "FORBIDDEN", "Доступ разрешён только действующей администрации.", 403)
            signed_hash = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))["hash"]
            now = int(clock())
            if not await db.claim_auth_payload(_digest(signed_hash), now, now + settings.mini_app_auth_max_age_seconds):
                await record_audit(request, "session.login.replay", result="rejected", actor_id=user.id, severity="WARNING")
                return _error(request, "AUTH_REPLAY_REJECTED", "Эти данные Telegram уже использованы. Откройте Mini App заново.", 409)
            token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
            await db.create_api_session(_digest(token), _digest(csrf), user.id, now, now + settings.api_session_ttl_seconds)
            await record_audit(request, "session.login", result="success", actor_id=user.id)
            response = web.json_response({"data": {"expires_in": settings.api_session_ttl_seconds}})
            set_api_cookies(response, token, csrf)
            return response
        if not settings.enable_owner_dashboard:
            return _error(request, "NOT_FOUND", "Owner panel is disabled.", 404)
        token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
        now = int(clock())
        totp_step = _owner_totp_step(settings, user.id, body.get("totpCode"), now)
        if totp_step is None:
            await record_audit(request, "owner.login.mfa_failed", result="invalid_or_unconfigured", actor_id=user.id, severity="WARNING")
            return _error(request, "MFA_REQUIRED", "Требуется действующий код второго фактора.", 401)
        signed_hash = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))["hash"]
        payload_hash = _digest(signed_hash)
        claim = await db.claim_owner_auth(payload_hash, user.id, totp_step, now, now + settings.mini_app_auth_max_age_seconds)
        if claim == "payload_replay":
            await record_audit(request, "owner.login.replay", result="rejected", actor_id=user.id, severity="WARNING")
            return _error(request, "AUTH_REPLAY_REJECTED", "Эти данные Telegram уже использованы. Откройте Mini App заново.", 409)
        if claim == "totp_replay":
            await record_audit(request, "owner.login.mfa_replay", result="rejected", actor_id=user.id, severity="WARNING")
            return _error(request, "MFA_REPLAY_REJECTED", "Этот код второго фактора уже использован.", 409)
        await db.create_owner_session(_digest(token), _digest(csrf), user.id, now, now + settings.owner_session_ttl_seconds)
        await record_audit(request, "owner.login", result="success", actor_id=user.id)
        response = web.json_response({"data": {"expires_in": settings.owner_session_ttl_seconds}})
        set_owner_cookies(response, token, csrf)
        return response

    async def refresh_owner_session(request: web.Request) -> web.Response:
        if request.cookies.get("api_session"):
            session, error = await api_session(request, require_csrf=True)
            if error is not None:
                return error
            user_id, _row, old_token = session
            await db.revoke_api_session(_digest(old_token), int(clock()))
            token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
            now = int(clock())
            await db.create_api_session(_digest(token), _digest(csrf), user_id, now, now + settings.api_session_ttl_seconds)
            await record_audit(request, "session.rotate", result="success", actor_id=user_id)
            response = web.json_response({"data": {"expires_in": settings.api_session_ttl_seconds}})
            set_api_cookies(response, token, csrf)
            return response
        session, error = await owner_session(request, require_csrf=True)
        if error is not None:
            return error
        user_id, _admin, _row, old_token = session
        await db.revoke_owner_session(_digest(old_token), int(clock()))
        token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
        now = int(clock())
        await db.create_owner_session(_digest(token), _digest(csrf), user_id, now, now + settings.owner_session_ttl_seconds)
        await record_audit(request, "owner.session.rotate", result="success", actor_id=user_id)
        response = web.json_response({"data": {"expires_in": settings.owner_session_ttl_seconds}})
        set_owner_cookies(response, token, csrf)
        return response

    async def logout_owner_session(request: web.Request) -> web.Response:
        if request.cookies.get("api_session"):
            session, error = await api_session(request, require_csrf=True)
            if error is not None:
                return error
            await db.revoke_api_session(_digest(session[2]), int(clock()))
            await record_audit(request, "session.logout", result="success", actor_id=session[0])
            response = web.Response(status=204)
            response.del_cookie("api_session", path="/")
            response.del_cookie("api_csrf", path="/api/v1")
            return response
        session, error = await owner_session(request, require_csrf=True)
        if error is not None:
            return error
        await db.revoke_owner_session(_digest(session[3]), int(clock()))
        await record_audit(request, "owner.logout", result="success", actor_id=session[0])
        response = web.Response(status=204)
        response.del_cookie("owner_session", path="/")
        response.del_cookie("owner_csrf", path="/api/v1")
        return response

    async def version(_request: web.Request) -> web.Response:
        return web.json_response({"data": {"name": "tashkent-admin-manager", "version": "1.0.0", "api": "v1"}})

    async def openapi(_request: web.Request) -> web.Response:
        return web.json_response(OPENAPI)

    async def live(_request: web.Request) -> web.Response:
        return web.json_response({"data": {"status": "live"}})

    async def ready(_request: web.Request) -> web.Response:
        if db is None:
            return web.json_response({"data": {"status": "unavailable"}}, status=503)
        try:
            await db.dashboard_summary()
        except Exception:
            return web.json_response({"data": {"status": "unavailable"}}, status=503)
        return web.json_response({"data": {"status": "ready"}})

    async def current_user(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, admin = identity
        permissions = permissions_for_role(admin.position, settings.leadership_roles)
        return web.json_response({"data": {"telegram_id": user.id, "nickname": admin.nickname, "position": admin.position, "points": admin.points, "permissions": sorted(permission.value for permission in permissions)}})

    async def current_user_statistics(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        return web.json_response({"data": {"reports": await db.count_reports(user.id)}})

    async def create_report(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, admin = identity
        limited = allow_write(request, user.id)
        if limited is not None:
            return limited
        key = operation_key(request)
        body = await read_json(request)
        if key is None or body is None or set(body) - {"admins_online", "helpers_online", "leaders_online"}:
            return _error(request, "VALIDATION_ERROR", "Передайте допустимый Idempotency-Key и поля отчёта.", 422)
        values = [body.get(name) for name in ("admins_online", "helpers_online", "leaders_online")]
        if any(isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10_000 for value in values):
            return _error(request, "VALIDATION_ERROR", "Количество должно быть целым числом от 0 до 10 000.", 422)
        result = await db.create_report_outboxed(user.id, admin.nickname, *values, key)
        if result["status"] == "idempotency_conflict":
            return _error(request, "IDEMPOTENCY_CONFLICT", "Ключ уже использован для другого запроса.", 409)
        if result["status"] == "cooldown":
            response = _error(request, "REPORT_COOLDOWN", "Следующий отчёт можно отправить позже.", 429)
            response.headers["Retry-After"] = str(result["retry_after"])
            return response
        await record_audit(request, "report.create", result="queued" if result["created"] else "replayed", actor_id=user.id, target_id=str(result["id"]))
        status = 201 if result["created"] else 200
        return web.json_response({"data": {"id": result["id"], "status": result["status"], "replayed": not result["created"]}}, status=status)

    async def create_purchase(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, admin = identity
        if not settings.enable_new_wallet:
            return _error(request, "WALLET_NOT_READY", "Новый кошелёк ещё не включён.", 503)
        limited = allow_write(request, user.id)
        if limited is not None:
            return limited
        key = operation_key(request)
        body = await read_json(request)
        if key is None or body is None or set(body) != {"product_id"}:
            return _error(request, "VALIDATION_ERROR", "Передайте product_id и допустимый Idempotency-Key.", 422)
        product_id = body.get("product_id")
        if not isinstance(product_id, str) or not re.fullmatch(r"[A-Za-z0-9:_-]{1,128}", product_id):
            return _error(request, "VALIDATION_ERROR", "Некорректный product_id.", 422)
        try:
            products = await sheets.list_products(force_refresh=True)
        except Exception:
            return _error(request, "SERVICE_UNAVAILABLE", "Каталог временно недоступен.", 503)
        product = next((item for item in products if item.product_id == product_id and item.is_active and (item.stock is None or item.stock > 0)), None)
        if product is None:
            return _error(request, "PRODUCT_UNAVAILABLE", "Товар недоступен.", 404)
        result = await db.purchase_with_wallet(user.id, product.product_id, product.price_points, key)
        status_name = str(result["status"])
        if status_name == "idempotency_conflict":
            return _error(request, "IDEMPOTENCY_CONFLICT", "Ключ уже использован для другой покупки.", 409)
        if status_name == "insufficient_points":
            return _error(request, "INSUFFICIENT_POINTS", "Недостаточно баллов.", 409)
        if status_name == "wallet_not_initialized":
            return _error(request, "WALLET_NOT_INITIALIZED", "Баланс ещё не перенесён в защищённый кошелёк.", 503)
        await record_audit(request, "purchase.create", result="committed" if result["created"] else "replayed", actor_id=user.id, target_id=str(result["purchase_id"]))
        status = 201 if result["created"] else 200
        return web.json_response({"data": {"id": result["purchase_id"], "product_id": product.product_id, "price": product.price_points, "balance": result["balance"], "status": status_name, "replayed": bool(result["replayed"])}}, status=status)

    async def decide_report(request: web.Request, decision: str) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, admin = identity
        permission_names = {permission.value for permission in permissions_for_role(admin.position, settings.leadership_roles)}
        if "reports.approve" not in permission_names:
            return _error(request, "FORBIDDEN", "Недостаточно прав для проверки отчётов.", 403)
        if not settings.enable_new_wallet or not settings.enable_new_google_sync:
            return _error(request, "REPORT_WORKFLOW_NOT_READY", "Защищённый контур начислений ещё не включён.", 503)
        limited = allow_write(request, user.id)
        if limited is not None:
            return limited
        key = operation_key(request)
        body = await read_json(request)
        if key is None or body is None or set(body) != {"reason"}:
            return _error(request, "VALIDATION_ERROR", "Передайте reason и допустимый Idempotency-Key.", 422)
        reason = body.get("reason")
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            return _error(request, "VALIDATION_ERROR", "Причина должна содержать от 5 до 500 символов.", 422)
        try:
            report_id = int(request.match_info["report_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный идентификатор отчёта.", 422)
        result = await db.decide_report(
            report_id,
            decision=decision,
            reason=reason.strip(),
            operation_key=key,
            actor_user_id=user.id,
            actor_nickname=admin.nickname,
            points=settings.report_points,
        )
        status_name = str(result["status"])
        if status_name == "not_found":
            return _error(request, "NOT_FOUND", "Отчёт не найден.", 404)
        if status_name == "wallet_not_initialized":
            return _error(request, "WALLET_NOT_INITIALIZED", "Кошелёк автора отчёта не инициализирован.", 503)
        if status_name == "decision_conflict":
            return _error(request, "REPORT_ALREADY_DECIDED", "Отчёт уже обработан другим решением.", 409)
        await record_audit(request, f"report.{decision}", result="committed" if result["created"] else "replayed", actor_id=user.id, target_id=str(report_id))
        return web.json_response({"data": {"id": report_id, "status": status_name, "balance": result["balance"], "replayed": not result["created"]}}, status=200)

    async def approve_report(request: web.Request) -> web.Response:
        return await decide_report(request, "approved")

    async def reject_report(request: web.Request) -> web.Response:
        return await decide_report(request, "rejected")

    async def assign_role(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, admin = identity
        permission_names = {permission.value for permission in permissions_for_role(admin.position, settings.leadership_roles)}
        if "roles.assign" not in permission_names:
            return _error(request, "FORBIDDEN", "Недостаточно прав для изменения роли.", 403)
        if not settings.enable_new_google_sync:
            return _error(request, "ROLE_SYNC_NOT_READY", "Безопасная синхронизация ролей ещё не включена.", 503)
        limited = allow_write(request, user.id)
        if limited is not None:
            return limited
        try:
            target_id = int(request.match_info["telegram_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный Telegram ID.", 422)
        if target_id == user.id:
            return _error(request, "SELF_CHANGE_FORBIDDEN", "Нельзя изменить собственную роль.", 409)
        key = operation_key(request)
        body = await read_json(request)
        if key is None or body is None or set(body) != {"role_id", "reason"}:
            return _error(request, "VALIDATION_ERROR", "Передайте role_id, reason и допустимый Idempotency-Key.", 422)
        role_id, reason = body.get("role_id"), body.get("reason")
        role_map = {_role_id(position): position for position in settings.allowed_staff_positions}
        if not isinstance(role_id, str) or role_id not in role_map or not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            return _error(request, "VALIDATION_ERROR", "Роль или причина недопустимы.", 422)
        target = await sheets.find_by_telegram_id(target_id, force_refresh=True)
        if target is None:
            return _error(request, "NOT_FOUND", "Сотрудник не найден.", 404)
        new_position = role_map[role_id]
        result = await db.create_staff_action_outboxed(
            operation_key=key,
            target_user_id=target.telegram_id,
            target_nickname=target.nickname,
            old_position=target.position,
            new_position=new_position,
            reason=reason.strip(),
            actor_user_id=user.id,
            actor_nickname=admin.nickname,
            target_row_number=target.row_number,
        )
        if result["status"] == "idempotency_conflict":
            return _error(request, "IDEMPOTENCY_CONFLICT", "Ключ уже использован для другого изменения.", 409)
        await record_audit(request, "role.change.requested", result="queued" if result["created"] else "replayed", actor_id=user.id, target_id=str(target_id))
        return web.json_response({"data": {"action_id": result["id"], "status": result["status"], "replayed": not result["created"]}}, status=202 if result["created"] else 200)

    async def administrators(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        _user, admin = identity
        permissions = permissions_for_role(admin.position, settings.leadership_roles)
        if "staff.read" not in {permission.value for permission in permissions}:
            return _error(request, "FORBIDDEN", "Недостаточно прав для просмотра списка администрации.", 403)
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        try:
            items = await sheets.list_admins(force_refresh=True)
        except Exception:
            logger.exception("v1 administrators lookup failed", extra={"request_id": _request_id(request)})
            return _error(request, "SERVICE_UNAVAILABLE", "Список администрации временно недоступен.", 503)
        items = [item for item in items if item.is_active]
        start = (page_number - 1) * page_size
        selected = items[start:start + page_size]
        return web.json_response({"data": [{"telegram_id": item.telegram_id, "nickname": item.nickname, "position": item.position, "admin_level": item.admin_level, "points": item.points} for item in selected], "pagination": {"page": page_number, "page_size": page_size, "total_items": len(items), "total_pages": (len(items) + page_size - 1) // page_size}})

    async def administrator_detail(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        _user, viewer = identity
        permissions = permissions_for_role(viewer.position, settings.leadership_roles)
        try:
            target_id = int(request.match_info["telegram_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный Telegram ID.", 422)
        if target_id != _user.id and "staff.read" not in {permission.value for permission in permissions}:
            return _error(request, "FORBIDDEN", "Недостаточно прав для просмотра чужого профиля.", 403)
        try:
            target = await sheets.find_by_telegram_id(target_id, force_refresh=True)
        except Exception:
            logger.exception("v1 administrator detail lookup failed", extra={"request_id": _request_id(request)})
            return _error(request, "SERVICE_UNAVAILABLE", "Профиль временно недоступен.", 503)
        if target is None:
            return _error(request, "NOT_FOUND", "Администратор не найден.", 404)
        return web.json_response({"data": {"telegram_id": target.telegram_id, "nickname": target.nickname, "position": target.position, "admin_level": target.admin_level, "appointed_at": target.appointed_at, "points": target.points, "statistics": target.stats}})

    async def administrator_statistics(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, viewer = identity
        try:
            target_id = int(request.match_info["telegram_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный Telegram ID.", 422)
        permissions = {item.value for item in permissions_for_role(viewer.position, settings.leadership_roles)}
        if target_id != user.id and "staff.read" not in permissions:
            return _error(request, "FORBIDDEN", "Недостаточно прав.", 403)
        try:
            target = await sheets.find_by_telegram_id(target_id, force_refresh=True)
        except Exception:
            return _error(request, "SERVICE_UNAVAILABLE", "Статистика временно недоступна.", 503)
        if target is None:
            return _error(request, "NOT_FOUND", "Администратор не найден.", 404)
        return web.json_response({"data": {
            "telegram_id": target_id,
            "source_statistics": target.stats,
            "reports": await db.count_reports(target_id),
            "purchases": await db.count_purchases(target_id),
        }})

    async def administrator_history(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, viewer = identity
        try:
            target_id = int(request.match_info["telegram_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный Telegram ID.", 422)
        permissions = {item.value for item in permissions_for_role(viewer.position, settings.leadership_roles)}
        if target_id != user.id and "staff.read" not in permissions:
            return _error(request, "FORBIDDEN", "Недостаточно прав.", 403)
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        rows = await db.list_staff_actions(target_user_id=target_id, limit=page_size, offset=(page_number - 1) * page_size)
        return web.json_response({"data": [_staff_action_json(row) for row in rows], "pagination": {"page": page_number, "page_size": page_size}})

    def configured_roles() -> list[dict[str, Any]]:
        values = str(getattr(settings, "staff_positions", "")).split(",") + str(getattr(settings, "administration_roles", "")).split(",")
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw in values:
            name = raw.strip()
            normalized = normalize_role(name)
            if not name or normalized in seen:
                continue
            seen.add(normalized)
            result.append({
                "id": _role_id(name),
                "name": name,
                "permissions": sorted(item.value for item in permissions_for_role(name, settings.leadership_roles)),
            })
        return result

    async def roles(request: web.Request) -> web.Response:
        _identity, error = await authenticate(request)
        if error is not None:
            return error
        return web.json_response({"data": configured_roles()})

    async def role_detail(request: web.Request) -> web.Response:
        _identity, error = await authenticate(request)
        if error is not None:
            return error
        role = next((item for item in configured_roles() if item["id"] == request.match_info["role_id"]), None)
        if role is None:
            return _error(request, "NOT_FOUND", "Роль не найдена.", 404)
        return web.json_response({"data": role})

    async def roles_history(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        _user, viewer = identity
        permissions = {item.value for item in permissions_for_role(viewer.position, settings.leadership_roles)}
        if not ({"staff.read", "roles.assign"} & permissions):
            return _error(request, "FORBIDDEN", "Недостаточно прав.", 403)
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        rows = await db.list_staff_actions(limit=page_size, offset=(page_number - 1) * page_size)
        return web.json_response({"data": [_staff_action_json(row) for row in rows], "pagination": {"page": page_number, "page_size": page_size}})

    async def reports(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, admin = identity
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        permissions = permissions_for_role(admin.position, settings.leadership_roles)
        can_read_all = "reports.read" in {permission.value for permission in permissions}
        owner_id = None if can_read_all else user.id
        offset = (page_number - 1) * page_size
        rows = await db.list_reports(telegram_user_id=owner_id, limit=page_size, offset=offset)
        count = await db.count_reports(owner_id)
        return web.json_response({"data": [_report_json(row) for row in rows], "pagination": {"page": page_number, "page_size": page_size, "total_items": count, "total_pages": (count + page_size - 1) // page_size}})

    async def report_detail(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, admin = identity
        try:
            report_id = int(request.match_info["report_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный идентификатор отчёта.", 422)
        row = await db.get_report(report_id)
        if row is None:
            return _error(request, "NOT_FOUND", "Отчёт не найден.", 404)
        permissions = permissions_for_role(admin.position, settings.leadership_roles)
        if int(row["telegram_user_id"]) != user.id and "reports.read" not in {permission.value for permission in permissions}:
            return _error(request, "NOT_FOUND", "Отчёт не найден.", 404)
        rows = await db.list_reports(telegram_user_id=int(row["telegram_user_id"]), limit=100, offset=0)
        selected = next((item for item in rows if int(item["id"]) == report_id), None)
        return web.json_response({"data": _report_json(selected or row)})

    async def statistics_overview(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        _user, admin = identity
        permissions = permissions_for_role(admin.position, settings.leadership_roles)
        if "staff.read" not in {permission.value for permission in permissions}:
            return _error(request, "FORBIDDEN", "Недостаточно прав для общей статистики.", 403)
        try:
            admins = await sheets.list_admins(force_refresh=True)
        except Exception:
            logger.exception("v1 statistics lookup failed", extra={"request_id": _request_id(request)})
            return _error(request, "SERVICE_UNAVAILABLE", "Статистика временно недоступна.", 503)
        counts = await db.dashboard_summary()
        return web.json_response({"data": {"active_administrators": sum(1 for item in admins if item.is_active), "reports": counts["reports"], "purchases": counts["purchases"], "broadcasts": counts["broadcasts"]}})

    async def statistics_administrators(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        _user, admin = identity
        permissions = permissions_for_role(admin.position, settings.leadership_roles)
        if "staff.read" not in {permission.value for permission in permissions}:
            return _error(request, "FORBIDDEN", "Недостаточно прав.", 403)
        try:
            admins = await sheets.list_admins(force_refresh=True)
        except Exception:
            return _error(request, "SERVICE_UNAVAILABLE", "Статистика администрации недоступна.", 503)
        active = [item for item in admins if item.is_active]
        return web.json_response({"data": {"active_count": len(active), "points_total": sum(max(0, int(item.points)) for item in active)}})

    async def statistics_reports(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        _user, admin = identity
        permissions = permissions_for_role(admin.position, settings.leadership_roles)
        all_reports = "reports.read" in {permission.value for permission in permissions}
        count = await db.count_reports(None if all_reports else identity[0].id)
        return web.json_response({"data": {"total": count, "scope": "all" if all_reports else "own"}})

    async def statistics_activity(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        _user, admin = identity
        if "reports.read" not in {permission.value for permission in permissions_for_role(admin.position, settings.leadership_roles)}:
            return _error(request, "FORBIDDEN", "Недостаточно прав.", 403)
        try:
            days = int(request.query.get("days", "30"))
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный период.", 422)
        if days < 1 or days > 90:
            return _error(request, "VALIDATION_ERROR", "Период должен быть от 1 до 90 дней.", 422)
        rows = await db.report_activity(days)
        return web.json_response({"data": {"period_days": days, "daily_reports": [{"date": row["day"], "count": int(row["reports"])} for row in rows]}})

    async def products(request: web.Request) -> web.Response:
        _identity, error = await authenticate(request)
        if error is not None:
            return error
        try:
            values = await sheets.list_products()
        except Exception:
            logger.exception("v1 products lookup failed", extra={"request_id": _request_id(request)})
            return _error(request, "SERVICE_UNAVAILABLE", "Магазин временно недоступен.", 503)
        return web.json_response({"data": [serialize_product(product) for product in values if product.is_active and (product.stock is None or product.stock > 0)]})

    async def product_detail(request: web.Request) -> web.Response:
        _identity, error = await authenticate(request)
        if error is not None:
            return error
        try:
            values = await sheets.list_products()
        except Exception:
            logger.exception("v1 product detail lookup failed", extra={"request_id": _request_id(request)})
            return _error(request, "SERVICE_UNAVAILABLE", "Магазин временно недоступен.", 503)
        product_id = request.match_info["product_id"]
        product = next((item for item in values if item.product_id == product_id and item.is_active and (item.stock is None or item.stock > 0)), None)
        if product is None:
            return _error(request, "NOT_FOUND", "Товар не найден.", 404)
        return web.json_response({"data": serialize_product(product)})

    async def user_purchases(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        rows = await db.list_purchases(user.id, limit=page_size, offset=(page_number - 1) * page_size)
        total = await db.count_purchases(user.id)
        return web.json_response({"data": [dict(row) for row in rows], "pagination": {"page": page_number, "page_size": page_size, "total_items": total, "total_pages": (total + page_size - 1) // page_size}})

    async def user_purchase_detail(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        try:
            purchase_id = int(request.match_info["purchase_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный идентификатор покупки.", 422)
        row = await db.get_purchase(purchase_id, user.id)
        if row is None:
            return _error(request, "NOT_FOUND", "Покупка не найдена.", 404)
        return web.json_response({"data": dict(row)})

    async def notifications(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        values = await db.list_notifications(user.id, limit=page_size, offset=(page_number - 1) * page_size)
        total = await db.count_notifications(user.id)
        return web.json_response({"data": [serialize_notification(item) for item in values], "pagination": {"page": page_number, "page_size": page_size, "total_items": total, "total_pages": (total + page_size - 1) // page_size}})

    async def wallet(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        result = await db.get_wallet(user.id)
        if result is None:
            return web.json_response({"data": {"status": "NOT_INITIALIZED", "balance": None}})
        return web.json_response({"data": {"status": "ACTIVE", "balance": int(result["balance_points"])}})

    async def wallet_transactions(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        rows = await db.list_wallet_transactions(user.id, limit=page_size, offset=(page_number - 1) * page_size)
        total = await db.count_wallet_transactions(user.id)
        return web.json_response({"data": [{"id": int(row["id"]), "amount": int(row["amount_points"]), "type": row["transaction_type"], "status": row["status"], "created_at": row["created_at"]} for row in rows], "pagination": {"page": page_number, "page_size": page_size, "total_items": total, "total_pages": (total + page_size - 1) // page_size}})

    async def wallet_transaction_detail(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        try:
            transaction_id = int(request.match_info["transaction_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный идентификатор операции.", 422)
        row = await db.get_wallet_transaction(transaction_id, user.id)
        if row is None:
            return _error(request, "NOT_FOUND", "Операция не найдена.", 404)
        return web.json_response({"data": {"id": int(row["id"]), "amount": int(row["amount_points"]), "type": row["transaction_type"], "status": row["status"], "created_at": row["created_at"]}})

    async def unread_count(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        return web.json_response({"data": {"count": await db.count_unread_notifications(user.id)}})

    async def mark_all_read(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        return web.json_response({"data": {"updated": await db.mark_all_notifications_read(user.id)}})

    async def mark_read(request: web.Request) -> web.Response:
        identity, error = await authenticate(request)
        if error is not None:
            return error
        user, _admin = identity
        try:
            notification_id = int(request.match_info["notification_id"])
        except ValueError:
            return _error(request, "VALIDATION_ERROR", "Некорректный идентификатор.", 422)
        value = await db.mark_notification_read(notification_id, user.id)
        if value is None:
            return _error(request, "NOT_FOUND", "Уведомление не найдено.", 404)
        return web.Response(status=204, headers={"X-Request-ID": _request_id(request)})

    def read_sheets_diagnostics(request: web.Request) -> dict[str, Any]:
        diagnostics = getattr(sheets, "diagnostics", None)
        if diagnostics is None:
            return {"status": "DATA_UNAVAILABLE", "reason": "Integration telemetry is not available."}
        try:
            value = diagnostics()
            return value if isinstance(value, dict) else {"status": "DATA_UNAVAILABLE", "reason": "Integration telemetry has an invalid shape."}
        except Exception:
            logger.exception("Sheets diagnostics failed", extra={"request_id": _request_id(request)})
            return {"status": "DATA_UNAVAILABLE", "reason": "Integration telemetry could not be read."}

    async def owner_overview(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        summary = await db.dashboard_summary()
        financial = await db.owner_financial_integrity()
        return web.json_response({"data": {
            "database": {"status": "AVAILABLE", **summary},
            "sheets": {"status": read_sheets_diagnostics(request).get("status", "DATA_UNAVAILABLE")},
            "bot": {"status": "AVAILABLE" if bot_telemetry is not None else "DATA_UNAVAILABLE"},
            "mini_app": {"status": "AVAILABLE"},
            "render": render_diagnostics(),
            "wallet_integrity": {"status": financial["status"]},
            "alerts": {"status": "AVAILABLE"},
            "owner": {"status": "AUTHENTICATED"},
        }})

    async def owner_bot_statistics(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        if bot_telemetry is None:
            return web.json_response({"data": {"status": "DATA_UNAVAILABLE", "adapter_attached": bot is not None, "reason": "Bot telemetry adapter is not attached."}})
        return web.json_response({"data": {**bot_telemetry.snapshot(), "adapter_attached": bot is not None}})

    def render_diagnostics() -> dict[str, Any]:
        service_name = os.environ.get("RENDER_SERVICE_NAME", "").strip()
        return {
            "status": "AVAILABLE" if service_name else "NOT_RENDER",
            "service_name": service_name or None,
            "service_type": os.environ.get("RENDER_SERVICE_TYPE") or None,
            "region": os.environ.get("RENDER_REGION") or None,
            "instance_id": os.environ.get("RENDER_INSTANCE_ID") or None,
            "git_commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:40] or None,
            "deployment_id": os.environ.get("RENDER_DEPLOY_ID") or None,
            "scope": "non-secret environment metadata; Render API metrics are not configured",
        }

    async def owner_sheets_status(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        return web.json_response({"data": read_sheets_diagnostics(request)})

    async def owner_wallet_integrity(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        return web.json_response({"data": await db.owner_financial_integrity()})

    async def owner_alerts(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        financial = await db.owner_financial_integrity()
        items: list[dict[str, Any]] = []
        pending = int(financial["purchases"]["pending"])
        if pending:
            items.append({"code": "PENDING_PURCHASES", "severity": "WARNING", "count": pending, "source": "local_database"})
        reconciliation = int(financial["purchases"]["requires_reconciliation"])
        if reconciliation:
            items.append({"code": "RECONCILIATION_REQUIRED", "severity": "CRITICAL", "count": reconciliation, "source": "local_database"})
        mismatches = int(financial["ledger_mismatches"])
        if mismatches:
            items.append({"code": "LEDGER_MISMATCH", "severity": "CRITICAL", "count": mismatches, "source": "local_database"})
        failed_outbox = int(financial["outbox"]["failed"])
        if failed_outbox:
            items.append({"code": "OUTBOX_FAILURES", "severity": "CRITICAL", "count": failed_outbox, "source": "local_database"})
        return web.json_response({"data": {"status": "ATTENTION_REQUIRED" if items else "CLEAR", "items": items, "scope": "derived from local SQLite state; external alerts are unavailable"}})

    async def owner_system_status(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        return web.json_response({"data": {
            "status": "AVAILABLE",
            "process_uptime_seconds": max(0, int(float(clock()) - process_started_at)),
            "features": {
                "rest_api_v1": bool(settings.enable_rest_api_v1),
                "owner_dashboard": bool(settings.enable_owner_dashboard),
                "new_auth": bool(getattr(settings, "enable_new_auth", False)),
                "new_wallet": bool(getattr(settings, "enable_new_wallet", False)),
                "advanced_monitoring": bool(getattr(settings, "enable_advanced_monitoring", False)),
                "new_google_sync": bool(getattr(settings, "enable_new_google_sync", False)),
                "outbox_worker": bool(getattr(settings, "enable_outbox_worker", False)),
            },
            "render": render_diagnostics(),
            "scope": "current application process",
        }})

    async def owner_revoke_sessions(request: web.Request) -> web.Response:
        session, body, error = await authorize_owner_action(request)
        if error is not None:
            return error
        if body.get("scope") != "others":
            return _error(request, "VALIDATION_ERROR", "Поддерживается только отзыв других сессий.", 422)
        user_id, _admin, _row, token = session
        revoked = await db.revoke_other_owner_sessions(user_id, _digest(token), int(clock()))
        await record_audit(request, "owner.sessions.revoke", result="success", actor_id=user_id, target_id="others")
        return web.json_response({"data": {"revoked": revoked, "scope": "others"}})

    async def owner_reconciliation_run(request: web.Request) -> web.Response:
        session, body, error = await authorize_owner_action(request)
        if error is not None:
            return error
        if body.get("mode") != "dry_run":
            return _error(request, "MUTATING_RECONCILIATION_DISABLED", "Доступна только безопасная сверка без изменений.", 409)
        try:
            admins = await sheets.list_admins(force_refresh=True)
        except Exception:
            await record_audit(request, "owner.reconciliation.dry_run", result="sheets_unavailable", actor_id=session[0], severity="WARNING", target_id="sheets-vs-wallets")
            return _error(request, "SERVICE_UNAVAILABLE", "Google Sheets недоступен для сверки.", 503)
        sheet_balances = {
            int(admin.telegram_id): int(admin.points)
            for admin in admins
            if admin.is_active and admin.telegram_id is not None and int(admin.telegram_id) > 0
        }
        result = await db.wallet_reconciliation(sheet_balances)
        await record_audit(request, "owner.reconciliation.dry_run", result=str(result["status"]).casefold(), actor_id=session[0], target_id="sheets-vs-wallets")
        return web.json_response({"data": {"dry_run": True, "result": result}})

    async def owner_acknowledge_alert(request: web.Request) -> web.Response:
        session, body, error = await authorize_owner_action(request)
        if error is not None:
            return error
        code = body.get("code")
        allowed = {"PENDING_PURCHASES", "RECONCILIATION_REQUIRED", "LEDGER_MISMATCH", "OUTBOX_FAILURES"}
        if code not in allowed:
            return _error(request, "VALIDATION_ERROR", "Неизвестный код предупреждения.", 422)
        await record_audit(request, "owner.alert.acknowledge", result="success", actor_id=session[0], target_id=code)
        return web.json_response({"data": {"acknowledged": code, "effect": "audit_recorded"}})

    async def owner_metrics(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        now = float(clock())
        sample_window = [sample for sample in request_samples if now - sample[0] <= 3600]
        durations = sorted(item[1] for item in sample_window)
        total = len(durations)

        def percentile(value: float) -> float | None:
            if not durations:
                return None
            return round(durations[min(total - 1, int((total - 1) * value))] * 1000, 2)

        by_status: dict[str, int] = {}
        by_code: dict[str, int] = {}
        by_route: dict[str, dict[str, int]] = {}
        for _timestamp, _duration, route, status in sample_window:
            status_group = f"{status // 100}xx"
            by_status[status_group] = by_status.get(status_group, 0) + 1
            by_code[str(status)] = by_code.get(str(status), 0) + 1
            route_counts = by_route.setdefault(route, {})
            route_counts[status_group] = route_counts.get(status_group, 0) + 1
        bucket_seconds = 300
        latest_bucket = int(now // bucket_seconds) * bucket_seconds
        first_bucket = latest_bucket - bucket_seconds * 11
        time_series = [
            {"started_at": first_bucket + bucket_seconds * index, "requests": 0, "errors": 0}
            for index in range(12)
        ]
        for timestamp, _duration, _route, status in sample_window:
            bucket_index = int((timestamp - first_bucket) // bucket_seconds)
            if 0 <= bucket_index < len(time_series):
                time_series[bucket_index]["requests"] += 1
                if status >= 400:
                    time_series[bucket_index]["errors"] += 1
        return web.json_response({"data": {
            "window_seconds": 3600,
            "sampled_requests": total,
            "requests_per_minute": round(total / 60, 2),
            "average_latency_ms": round(sum(durations) / total * 1000, 2) if total else None,
            "p50_latency_ms": percentile(0.50),
            "p95_latency_ms": percentile(0.95),
            "p99_latency_ms": percentile(0.99),
            "status_groups": by_status,
            "status_codes": by_code,
            "routes": by_route,
            "time_series": time_series,
            "process_uptime_seconds": max(0, int(now - process_started_at)),
            "scope": "current process; bounded in-memory sample; resets on restart",
        }})

    async def owner_database_status(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        started = float(clock())
        try:
            summary = await db.dashboard_summary()
        except Exception:
            logger.exception("Owner database health check failed", extra={"request_id": _request_id(request)})
            return _error(request, "SERVICE_UNAVAILABLE", "База данных временно недоступна.", 503)
        return web.json_response({"data": {
            "status": "AVAILABLE",
            "probe_latency_ms": round(max(0.0, float(clock()) - started) * 1000, 2),
            "counts": summary,
            "migration_status": "DATA_UNAVAILABLE",
            "backup_status": "DATA_UNAVAILABLE",
            "connections": "DATA_UNAVAILABLE",
        }})

    async def owner_audit_events(request: web.Request, *, security_only: bool) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        rows = await db.list_audit_events(limit=page_size, offset=(page_number - 1) * page_size, security_only=security_only)
        serialized = []
        for row in rows:
            try:
                metadata = json.loads(row["metadata_json"])
            except (TypeError, json.JSONDecodeError):
                metadata = {}
            serialized.append({
                "id": int(row["id"]),
                "type": row["event_type"],
                "severity": row["severity"],
                "actor_id": row["actor_id"],
                "target_id": row["target_id"],
                "request_id": row["request_id"],
                "result": row["result"],
                "metadata": metadata,
                "created_at": row["created_at"],
            })
        return web.json_response({"data": serialized, "pagination": {"page": page_number, "page_size": page_size}})

    async def owner_security_events(request: web.Request) -> web.Response:
        return await owner_audit_events(request, security_only=True)

    async def owner_security_sessions(request: web.Request) -> web.Response:
        _identity, error = await owner_session(request)
        if error is not None:
            return error
        page = _page_params(request)
        if page is None:
            return _error(request, "VALIDATION_ERROR", "Некорректные параметры пагинации.", 422)
        page_number, page_size = page
        rows = await db.list_owner_sessions(int(clock()), limit=page_size, offset=(page_number - 1) * page_size)
        return web.json_response({"data": [{"telegram_id": int(row["telegram_user_id"]), "created_at": row["created_at"], "expires_at": int(row["expires_at"])} for row in rows], "pagination": {"page": page_number, "page_size": page_size}})

    async def owner_audit(request: web.Request) -> web.Response:
        return await owner_audit_events(request, security_only=False)

    async def owner_shell(request: web.Request) -> web.Response:
        if not settings.enable_owner_dashboard:
            return _error(request, "NOT_FOUND", "Owner panel is disabled.", 404)
        return web.Response(text=OWNER_PAGE, content_type="text/html", headers={"Content-Security-Policy": "default-src 'self'; script-src 'self' https://telegram.org; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org", "Cache-Control": "no-store"})

    async def owner_asset(request: web.Request) -> web.Response:
        asset = request.match_info["asset"]
        if not settings.enable_owner_dashboard or asset not in {"owner.js", "owner.css", "owner-icons.svg"}:
            raise web.HTTPNotFound()
        return web.FileResponse(OWNER_STATIC_ROOT / asset, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    async def owner_me(request: web.Request) -> web.Response:
        if request.cookies.get("api_session"):
            identity, error = await authenticate(request)
            if error is not None:
                return error
            user, admin = identity
            return web.json_response({"data": {"telegram_id": user.id, "nickname": admin.nickname, "position": admin.position}})
        session, error = await owner_session(request)
        if error is not None:
            return error
        user_id, _admin, row, _token = session
        return web.json_response({"data": {"telegram_id": user_id, "expires_at": int(row["expires_at"])}})

    application.router.add_get("/health/live", live)
    application.router.add_get("/health/ready", ready)
    application.router.add_get("/api/v1/system/version", version)
    application.router.add_get("/api/v1/openapi.json", openapi)
    application.router.add_get("/api/v1/users/me", current_user)
    application.router.add_get("/api/v1/users/me/statistics", current_user_statistics)
    application.router.add_get("/api/v1/admins", administrators)
    application.router.add_get("/api/v1/admins/{telegram_id}", administrator_detail)
    application.router.add_get("/api/v1/admins/{telegram_id}/statistics", administrator_statistics)
    application.router.add_get("/api/v1/admins/{telegram_id}/history", administrator_history)
    application.router.add_patch("/api/v1/admins/{telegram_id}/role", assign_role)
    application.router.add_get("/api/v1/roles", roles)
    application.router.add_get("/api/v1/roles/history", roles_history)
    application.router.add_get("/api/v1/roles/{role_id}", role_detail)
    application.router.add_get("/api/v1/reports", reports)
    application.router.add_post("/api/v1/reports", create_report)
    application.router.add_get("/api/v1/reports/{report_id}", report_detail)
    application.router.add_post("/api/v1/reports/{report_id}/approve", approve_report)
    application.router.add_post("/api/v1/reports/{report_id}/reject", reject_report)
    application.router.add_get("/api/v1/statistics/overview", statistics_overview)
    application.router.add_get("/api/v1/statistics/administrators", statistics_administrators)
    application.router.add_get("/api/v1/statistics/reports", statistics_reports)
    application.router.add_get("/api/v1/statistics/activity", statistics_activity)
    application.router.add_get("/api/v1/store/products", products)
    application.router.add_get("/api/v1/store/products/{product_id}", product_detail)
    application.router.add_get("/api/v1/store/purchases", user_purchases)
    application.router.add_post("/api/v1/store/purchases", create_purchase)
    application.router.add_get("/api/v1/store/purchases/{purchase_id}", user_purchase_detail)
    application.router.add_get("/api/v1/wallet", wallet)
    application.router.add_get("/api/v1/wallet/transactions", wallet_transactions)
    application.router.add_get("/api/v1/wallet/transactions/{transaction_id}", wallet_transaction_detail)
    application.router.add_get("/api/v1/notifications", notifications)
    application.router.add_get("/api/v1/notifications/unread-count", unread_count)
    application.router.add_patch("/api/v1/notifications/{notification_id}/read", mark_read)
    application.router.add_post("/api/v1/notifications/read-all", mark_all_read)
    application.router.add_get("/api/v1/owner/overview", owner_overview)
    application.router.add_get("/api/v1/owner/bot/statistics", owner_bot_statistics)
    application.router.add_get("/api/v1/owner/api/metrics", owner_metrics)
    application.router.add_get("/api/v1/owner/database/status", owner_database_status)
    application.router.add_get("/api/v1/owner/security/events", owner_security_events)
    application.router.add_get("/api/v1/owner/security/sessions", owner_security_sessions)
    application.router.add_get("/api/v1/owner/sheets/status", owner_sheets_status)
    application.router.add_get("/api/v1/owner/wallet/integrity", owner_wallet_integrity)
    application.router.add_get("/api/v1/owner/alerts", owner_alerts)
    application.router.add_get("/api/v1/owner/audit", owner_audit)
    application.router.add_get("/api/v1/owner/system/status", owner_system_status)
    application.router.add_post("/api/v1/owner/sessions/revoke", owner_revoke_sessions)
    application.router.add_post("/api/v1/owner/reconciliation/run", owner_reconciliation_run)
    application.router.add_post("/api/v1/owner/alerts/acknowledge", owner_acknowledge_alert)
    application.router.add_post("/api/v1/auth/telegram", create_owner_auth_session)
    application.router.add_post("/api/v1/auth/refresh", refresh_owner_session)
    application.router.add_post("/api/v1/auth/logout", logout_owner_session)
    application.router.add_get("/api/v1/auth/me", owner_me)
    application.router.add_get("/owner", owner_shell)
    application.router.add_get("/owner/assets/{asset}", owner_asset)
