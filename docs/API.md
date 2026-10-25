# REST API v1

The v1 adapter is additive and disabled unless `ENABLE_REST_API_V1=true`. With `ENABLE_NEW_AUTH=true`, an active administrator exchanges one fresh, single-use Telegram initData payload for a short-lived opaque server session. Legacy `Authorization: TMA <Telegram initData>` remains accepted. Cookie-authenticated writes require CSRF and every request rechecks active Sheets membership. Owner login uses a separate TOTP-protected session and server-side owner allowlist. Client-provided roles, prices, rewards and balances are never trusted.

Implemented routes:

- Auth/system: `POST /api/v1/auth/telegram`, `GET /api/v1/auth/me`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /health/live`, `GET /health/ready`, `GET /api/v1/system/version`, `GET /api/v1/openapi.json`.
- Users/admins: `GET /api/v1/users/me`, `/statistics`; `GET /api/v1/admins`, `/{telegram_id}`, `/statistics`, `/history`; `PATCH /api/v1/admins/{telegram_id}/role`.
- Roles: `GET /api/v1/roles`, `/{role_id}`, `/history`.
- Reports: `GET|POST /api/v1/reports`, `GET /api/v1/reports/{report_id}`, `POST /approve`, `POST /reject`.
- Statistics: `GET /api/v1/statistics/{overview,administrators,reports,activity}`.
- Store/wallet: `GET /api/v1/store/products`, `/{product_id}`; `GET|POST /api/v1/store/purchases`, `GET /{purchase_id}`; `GET /api/v1/wallet`, `/transactions`, `/transactions/{transaction_id}`.
- Notifications: `GET /api/v1/notifications`, `/unread-count`; `PATCH /{notification_id}/read`; `POST /read-all`.
- Owner: all ten GET sections plus `POST /sessions/revoke`, `/reconciliation/run`, `/alerts/acknowledge`, and `GET /owner`.

Errors use `{"error":{"code":"...","message":"...","request_id":"..."}}`. Write routes require `Idempotency-Key` (`[A-Za-z0-9:_-]{8,128}`), strict JSON allowlists and action-specific rate limits. Report creation retains the 30-minute cooldown. Report decisions are single-use and rewards are server-defined. Purchases and report rewards update the non-negative local wallet transactionally and create outbox events in the same SQLite commit. Role and point synchronization use compare-and-set workers; stale external state is retried or flagged for reconciliation rather than overwritten.

Owner login requires `OWNER_TELEGRAM_IDS`, valid Telegram initData, per-owner Base32 TOTP in `OWNER_TOTP_SECRETS_JSON`, and `ENABLE_OWNER_DASHBOARD=true`. Signature hashes and TOTP steps are atomically single-use. Owner mutations require CSRF, rate limiting, a fresh one-time TOTP step and audit. The reconciliation action reads real Sheets balances and compares them with SQLite without writing.

Legacy `/api/miniapp/*` routes remain registered with their existing shapes. `ENABLE_NEW_WALLET` and `ENABLE_NEW_GOOGLE_SYNC` remain false in Render until production reconciliation, backup and rollback gates pass.

Intentionally absent because no authoritative business contract exists: generic profile/admin PATCH, wallet adjustment APIs, and v1 leadership broadcast wrappers. Existing Mini App leadership routes remain the compatibility path. OpenAPI describes paths and responses but is not yet a complete generated field-level schema.
