# Поэтапный план модернизации

## Gates

Каждый этап требует targeted tests и полного regression suite. При критическом падении следующий этап не начинается.

1. **Аудит и baseline** — документы, characterization tests, compatibility matrix, test environment.
2. **Security foundation** — request IDs, common errors, exact RBAC adapter, global headers, bounded rate-limit interface.
3. **Durable financial state** — additive wallet/purchase/event/outbox schema and migration dry-run; legacy Sheets writes remain behind adapter until verified.
4. **REST API v1 contract** — OpenAPI-compatible aiohttp routes only for real existing business logic, with legacy adapters preserved.
5. **Telegram auth/session and RBAC** — short sessions, revocation, CSRF for cookie paths, owner server configuration and audit events.
6. **Owner Control Panel** — `/owner` shell and protected read-only owner endpoints first; dangerous actions dry-run by default.
7. **Sheets/outbox/reconciliation** — retry only for idempotent operations, integrity checks and explicit manual conflict states.
8. **Mini App and observability** — migrate incrementally behind feature flags, browser/runtime checks, safe metrics.
9. **Release gates** — secret scan, SAST/dependency checks where available, migration dry-run, rollback verification, archive. No production deploy.

## Feature flags

New paths default off: `ENABLE_REST_API_V1`, `ENABLE_NEW_AUTH`, `ENABLE_NEW_WALLET`, `ENABLE_OWNER_DASHBOARD`, `ENABLE_ADVANCED_MONITORING`, `ENABLE_NEW_GOOGLE_SYNC`. Unimplemented migration paths require a tested adapter before their flags are added or enabled.

## Non-goals

No production Render deploy, no production Sheets writes, no destructive migration, no deletion of legacy handlers/routes, and no claim of verified backup without access to the actual production backup.
