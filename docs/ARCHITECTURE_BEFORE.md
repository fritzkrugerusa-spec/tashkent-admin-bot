# Архитектура до модернизации

Дата аудита: 2026-10-25. Источник: `tashkent-admin-bot-main.zip`, фактически распакованный в эту рабочую копию. Архив не содержит Git-метаданных и не содержит `references/MASTER_PROMPT.md`; обязательный Master Prompt прочитан из установленного навыка `tashkent-admin-secure-modernizer`.

## Компоненты

- `app/bot.py`: lifecycle aiogram Dispatcher, polling, встроенный aiohttp health/Mini App server.
- `app/handlers/*`: команды, callbacks и FSM для доступа, отчётов, рассылок, статистики, staff и магазина.
- `app/miniapp/web.py`: legacy Mini App routes `/api/miniapp/*`, статические ресурсы `/app/*`, Telegram initData authentication и in-memory rate limiter.
- `app/miniapp/auth.py`: HMAC-SHA256 Telegram Web App initData validation, TTL и user allowlist.
- `app/services/sheets.py`: gspread service account, кеширование и serialised writes через один process-local lock.
- `app/db.py`: SQLite schema/queries for reports, point grants, purchases, broadcasts, staff actions and notifications.
- `app/config.py`: Pydantic settings and Render environment contract.
- `tests/`: pytest/pytest-asyncio tests for current authorization, DB, Sheets adapters, handlers and Mini App.

## Trust boundaries

1. Telegram update/user and Mini App `initData` enter the process.
2. HTTP JSON enters aiohttp handlers.
3. Google Sheets is an external mutable system and current balance source.
4. SQLite is local persistent state; Render filesystem durability is not guaranteed by this archive.
5. Telegram Bot API is an external side effect.

## Current data flow

Telegram callback/Mini App request -> Telegram authentication and Sheets lookup -> handler/service logic -> SQLite journal and/or Sheets mutation -> Telegram notification. There is no shared service layer used by both all bot and REST paths, no outbox, and no distributed transaction.

## Current API surface

- `GET /`, `GET /health`
- `GET /app`, `GET /app/assets/{asset}`
- `POST /api/miniapp/bootstrap`
- `POST /api/miniapp/reports`
- `POST /api/miniapp/purchases`
- `POST /api/miniapp/leadership/broadcasts`
- `POST /api/miniapp/leadership/positions`
- `POST /api/miniapp/notifications/{notification_id}/read`

REST API v1 and owner control panel are not present in the source archive.

## Compatibility baseline

Existing command/callback/FSM names and Google Sheets column mapping are treated as public contracts. New functionality must be additive and must not silently rename roles, columns, Telegram IDs, or legacy routes.
