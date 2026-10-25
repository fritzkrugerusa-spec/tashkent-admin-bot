# Spec: `miniapp-foundation`

## Status

Approved on 2026-10-17. This spec implements the first module from `CAPABILITY_MAP-mini-app.md` and uses the supplied Figma screens as the visual source of truth.

## Assumptions

1. The Mini App is served by the existing `aiohttp` process at `/app`; the JSON API lives under `/api/miniapp`.
2. The existing Telegram message interface remains fully operational as a fallback.
3. The supplied dark and light designs are authoritative for spacing, hierarchy, copy and component states. The implementation may adapt only where Telegram safe areas, accessibility or real data require it.
4. The employee's game nickname from Google Sheets is the primary identity. A validated Telegram display name may be shown secondarily but is not stored.
5. Values not currently available in Google Sheets (for example live online duration, reports queue and weekly percentages) are returned as `null` and hidden or replaced by an honest unavailable state. Demo values are never shown in production.
6. The feature remains disabled by default with `MINI_APP_ENABLED=false` until all release checks pass.

## Objective

Create a secure, mobile-first Telegram Mini App foundation without removing any bot functionality. The first increment must provide:

- a bot button that opens the Mini App when enabled;
- the supplied access-check loading screen;
- server-side Telegram authentication;
- denial for users who are not active administrators;
- role-aware administrator and leadership home screens;
- dark/light Telegram theme support;
- a stable API contract for the remaining modules.

The module does **not** yet implement report submission, purchases, broadcasts or position changes. Those remain in the existing bot until their own modules are delivered.

## Threat Model

### Trust boundaries

- Browser → API: `initData`, headers and all request bodies are untrusted.
- Telegram → browser: `initDataUnsafe` is presentation-only and never authorizes access.
- Google Sheets → application: cell values are external data and must be length-limited and encoded before rendering.
- Client-side routes and role flags are cosmetic; every protected API request repeats server-side authorization.

### Assets

- bot token and service-account credentials;
- administrator identity and statistics;
- leadership-only actions;
- admin-point balance and future purchase/report operations.

### Required controls

- Verify Telegram `initData` with HMAC-SHA-256 using the bot token and constant `WebAppData`.
- Reject missing/invalid signatures and `auth_date` older than 10 minutes.
- Resolve access by validated Telegram user ID against the latest active Google Sheets record.
- Never return the bot token, service-account data or raw spreadsheet rows.
- Use same-origin API calls; no wildcard CORS.
- Apply request-body limits, a conservative per-client bootstrap rate limit and generic production errors.
- Add CSP and other response headers. CSP permits only the local app and Telegram's official Web App script. `X-Frame-Options` is intentionally not used because Telegram Web can host a Mini App in a webview/frame; `frame-ancestors` is defined explicitly in CSP instead.

## Tech Stack

- Python 3.12+
- `aiogram` 3.x for the bot
- `aiohttp` 3.x for the web server and API
- existing `gspread`, `aiosqlite` and Pydantic settings
- semantic HTML, CSS and browser JavaScript modules; no Node.js runtime and no new frontend framework
- official `https://telegram.org/js/telegram-web-app.js`

## API Contract

### `POST /api/miniapp/bootstrap`

Header:

```text
Authorization: tma <raw Telegram.WebApp.initData>
Content-Type: application/json
```

Request body:

```json
{}
```

Successful response, `200`:

```json
{
  "data": {
    "user": {
      "telegramId": 6200000062,
      "displayName": "Jacksomn_Hugos",
      "telegramName": "Алексей",
      "position": "Администратор",
      "adminLevel": "3",
      "points": 1280,
      "isLeadership": false
    },
    "permissions": {
      "canViewLeadership": false,
      "canCheckOthers": false,
      "canBroadcast": false,
      "canChangePosition": false
    },
    "summary": {
      "onlineDuration": null,
      "reportsCount": null,
      "normPercent": null
    },
    "server": {
      "number": 62,
      "dataUpdatedAt": null
    }
  }
}
```

Errors use one shape:

```json
{
  "error": {
    "code": "ACCESS_DENIED",
    "message": "Доступ разрешён только действующей администрации."
  }
}
```

Status mapping:

- `400 INVALID_REQUEST` — malformed request;
- `401 INVALID_TELEGRAM_AUTH` — missing, expired or invalid Telegram signature;
- `403 ACCESS_DENIED` — authenticated Telegram user is not an active administrator;
- `429 RATE_LIMITED` — too many bootstrap attempts;
- `503 DATA_SOURCE_UNAVAILABLE` — Google Sheets temporarily unavailable;
- `500 INTERNAL_ERROR` — generic error without internal details.

The contract is additive: later modules may add optional fields but must not remove or change existing field types.

## UI Contract

### Screens in this module

1. **Loading / access check** — matches `Загрузка · Проверка доступа.png`.
2. **No access** — matches `Нет доступа · Пользователь вне состава.png`; shows a validated Telegram username or numeric ID and a retry action.
3. **Administrator home, dark** — matches `Главная · Администратор.png`.
4. **Administrator home, light** — matches `Главная · Администратор · Светлая тема.png`.
5. **Leadership home** — matches `Главная · Руководство.png`.

### Navigation

- Fixed bottom navigation: Home, Statistics, Report, Staff, Store.
- In this module, Home is functional. Other destinations are present only while the entire Mini App feature flag remains disabled in production; each becomes functional in its owning module before public release.
- Leadership entry is rendered only when the server returns `canViewLeadership=true`.
- Client-side visibility is never treated as authorization.

### Visual rules

- Mobile reference viewport: 390 × 844; also support 320, 768, 1024 and 1440 px widths.
- Follow Telegram safe-area insets and viewport height.
- Use design tokens for Telegram background, text and button colors with the supplied graphite/red/gold fallback palette.
- Use system fonts; weights and density follow the supplied mockups.
- Interactive targets are at least 44 × 44 px.
- Focus is visible; reduced-motion preference disables non-essential transitions.
- Loading, empty, denied, offline and generic-error states contain human-readable text and a recovery action.
- Do not render user-controlled strings with `innerHTML`.

## Bot Integration

- Add a Web App button labelled `🚀 Открыть приложение` to the authorized welcome flow when `MINI_APP_ENABLED=true` and `MINI_APP_URL` is valid HTTPS.
- Keep all existing reply-keyboard buttons and handlers unchanged.
- Optionally configure the bot menu button at startup only when the feature is enabled.
- If Mini App configuration is absent or invalid, log a non-secret warning and continue normal polling without exposing a broken button.

## Configuration

New environment variables:

```env
MINI_APP_ENABLED=false
MINI_APP_URL=https://sso-bot-admin62-2.onrender.com/app
MINI_APP_AUTH_MAX_AGE_SECONDS=600
```

Validation:

- URL must use HTTPS outside local tests;
- max auth age is bounded between 60 and 3600 seconds;
- feature defaults to disabled.

## Commands

```powershell
# Focused tests
.\.venv\Scripts\python.exe -m pytest tests\test_miniapp_auth.py tests\test_miniapp_web.py -q -p no:cacheprovider

# Full regression suite
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider

# Syntax validation
.\.venv\Scripts\python.exe -m compileall -q app tests

# Dependency consistency
.\.venv\Scripts\python.exe -m pip check

# Local run
.\.venv\Scripts\python.exe -m app.bot
```

## Project Structure

```text
app/
  miniapp/
    __init__.py       # module exports
    auth.py           # Telegram initData verification
    api.py            # bootstrap endpoint and response contracts
    web.py            # routes, static serving and security headers
    static/
      index.html      # semantic application shell
      app.css         # responsive tokens and supplied visual design
      app.js          # Telegram bridge, state and rendering
      icons.svg       # local icon sprite
tests/
  test_miniapp_auth.py
  test_miniapp_web.py
```

## Code Style

Python handlers return predictable envelopes and never expose exceptions:

```python
def api_error(code: str, message: str, *, status: int) -> web.Response:
    return web.json_response(
        {"error": {"code": code, "message": message}},
        status=status,
    )
```

Frontend rendering uses DOM text APIs:

```javascript
const name = document.querySelector("[data-user-name]");
name.textContent = profile.displayName;
```

- Python: existing project conventions, type hints and small functions.
- JavaScript: ES modules, `camelCase`, no global application state outside one explicit store object.
- CSS: semantic custom properties, mobile-first media queries and no inline style attributes.

## Testing Strategy

### Unit tests

- valid Telegram signature is accepted;
- changed parameter, changed hash, missing user and expired `auth_date` are rejected;
- user JSON is parsed with numeric positive Telegram ID and bounded strings;
- configuration rejects unsafe URLs and unsafe age limits;
- capability mapping distinguishes regular administration and leadership.

### HTTP integration tests

- `/app` serves the shell only when enabled;
- bootstrap returns `401`, `403`, `429`, `503` and `200` with the documented shape;
- protected responses include CSP, no-sniff, referrer and cache-control headers;
- no response contains bot token, service-account path or raw `initData`;
- existing `/health` remains operational.

### Browser verification

- verify supplied dark and light home screens at 390 × 844;
- verify 320, 768, 1024 and 1440 px layouts;
- verify keyboard focus, loading, denial, offline and retry states;
- verify zero console errors and no horizontal overflow.

## Boundaries

### Always

- Preserve every existing bot route and reply-keyboard workflow.
- Authenticate and authorize on the server for every protected endpoint.
- Encode external data and return only allowlisted fields.
- Add tests before implementation and run the full regression suite.
- Keep the incomplete Mini App disabled in production.

### Ask first

- Change the Google Sheets columns.
- Store Telegram profile data beyond the request lifetime.
- Add screenshot/file uploads or external object storage.
- Add a new frontend framework, analytics service or third-party CDN.
- Enable Mini App publicly or change BotFather settings.

### Never

- Commit secrets or real `.env` files.
- Authorize using `initDataUnsafe`, query parameters or a client-supplied Telegram ID.
- Log raw `initData`, bot token or service-account contents.
- Invent production statistics to match demo screens.
- Remove the existing Telegram bot interface during migration.

## Success Criteria

- A valid active administrator opens `/app` from the bot and reaches the correct role-aware home screen.
- A forged, expired or absent Telegram payload cannot access profile data.
- A valid Telegram user outside the active administration sees the supplied denial state and receives no administrator data.
- Dark and light implementations visually follow the supplied designs and remain usable at all target widths.
- Unsupported metrics are clearly absent/unavailable rather than populated with demo values.
- Existing bot features and `/health` pass regression tests unchanged.
- The feature is safe to deploy disabled and can be rolled back by setting `MINI_APP_ENABLED=false`.

## Deferred to Later Module Specs

- The report mockup adds screenshot upload and different fields from the existing admin/helper/leader count report. The `reports-and-store` spec must preserve the old counts and separately define secure upload storage before adding attachments.
- Online duration, report queue, weekly norm charts and live status require an explicit data source; they will not be inferred from unrelated spreadsheet columns.
- Position change restricted to only the Chief Administrator, purchase history, report review states and call absence reasons are defined in their owning modules.

## Open Questions

No blocking question for the foundation. Later modules require explicit approval for screenshot storage and any new Google Sheets columns.
