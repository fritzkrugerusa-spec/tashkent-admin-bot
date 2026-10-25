# Implementation Plan: `miniapp-foundation`

## Overview

Первый модуль добавляет к существующему aiogram-боту выключенный по умолчанию Telegram Mini App. Один процесс `aiohttp` продолжает обслуживать `/health`, раздаёт приложение по `/app` и предоставляет защищённый bootstrap API. Существующие команды, клавиатуры, отчёты, магазин и функции руководства не заменяются до завершения соответствующих следующих модулей.

Визуальным источником истины являются предоставленные макеты: загрузка, отказ в доступе, главная администратора в двух темах и главная руководства.

## Architecture Decisions

- **Один Render-сервис.** Бот, health endpoint, Mini App и API работают в одном asyncio-процессе. Это исключает CORS и отдельный деплой frontend.
- **Feature flag.** `MINI_APP_ENABLED=false` является безопасным значением по умолчанию. При выключенном флаге кнопка не показывается, а `/app` и `/api/miniapp/*` не раскрывают приложение.
- **Контракт раньше UI.** Сначала реализуются проверка Telegram `initData`, типизированный bootstrap-ответ и ошибки; затем интерфейс подключается к зафиксированному контракту.
- **Авторизация на каждый запрос.** Клиент не получает постоянный токен и не хранит авторизацию в `localStorage`. Каждый защищённый запрос передаёт свежий raw `initData` в `Authorization: tma ...`.
- **Google Sheets остаётся источником прав.** После проверки Telegram-подписи сервер ищет активного администратора по Telegram ID и вычисляет разрешения из актуальной должности.
- **Same-origin и строгий CSP.** Статика и API имеют общий origin. Разрешаются только локальные ресурсы и официальный Telegram Web App script.
- **Frontend без сборщика.** Семантический HTML, CSS tokens и небольшой JavaScript ES module соответствуют текущему Python-only деплою и снижают риск зависимостей.
- **Честные данные.** Отсутствующие онлайн-метрики возвращаются как `null`; UI показывает нейтральное состояние вместо демонстрационных цифр.
- **Прогрессивный перенос.** Нижняя навигация проектируется сразу, но до публичного включения Mini App каждый пункт должен быть реализован своим модулем. В первом модуле проверяется только домашний поток.

## Dependency Graph

```text
Settings validation
        │
        ├── Telegram initData verifier ── permission mapper
        │              │                       │
        │              └──────── bootstrap API ┘
        │                           │
        ├── secure web middleware ──┤
        │                           │
        └── static app shell ── API client ── role-aware home UI
                                            │
                              bot WebApp button + menu entry
                                            │
                                browser and regression gate
```

## Implementation Sequence

### Phase 1 — Configuration and authentication proof

1. Extend `Settings` with disabled-by-default Mini App options and strict HTTPS/age validation.
2. Implement a pure Telegram `initData` verifier with HMAC comparison, bounded `auth_date`, validated user JSON and generic domain errors.
3. Add unit tests for valid, forged, expired, incomplete and malformed payloads.

**Checkpoint A**

- Focused auth tests pass.
- No token or raw `initData` appears in logs or errors.
- Existing settings tests remain green.

### Phase 2 — Protected bootstrap vertical slice

4. Add Mini App response/error contracts and permission mapping for regular administration and leadership.
5. Add `/api/miniapp/bootstrap` with body limits, same-origin behavior, authorization, active-admin lookup and conservative rate limiting.
6. Add security middleware and headers for Mini App/API responses while preserving `/health`.
7. Add integration tests covering `200`, `400`, `401`, `403`, `429`, `503` and the allowlisted response shape.

**Checkpoint B**

- A valid signed administrator receives only their own allowlisted profile.
- A valid outsider and forged request receive no administration data.
- `/health` and all prior tests still pass.

### Phase 3 — Application shell and supplied designs

8. Add `/app` static serving, semantic HTML shell, Telegram SDK initialization and safe-area handling.
9. Implement design tokens, dark/light themes, responsive layout and reusable visual components from the mockups.
10. Connect the loading, access-denied, regular-home and leadership-home states to bootstrap data without `innerHTML`.
11. Add offline/retry, unavailable-metric and generic-error states; respect reduced motion and keyboard focus.

**Checkpoint C**

- Supplied foundation screens match at 390 × 844 in dark/light modes.
- 320, 768, 1024 and 1440 widths have no overflow.
- No demo metric is presented as live data.
- Browser console is clean and keyboard navigation remains usable.

### Phase 4 — Bot integration and safe deployment

12. Add `WebAppInfo` button to the authorized welcome flow only when configuration is enabled and valid.
13. Optionally set the private-chat menu button at startup while preserving the complete reply keyboard and all handlers.
14. Update `.env.example`, README and CHANGELOG with disabled-first Render/BotFather instructions.
15. Run the full automated suite, syntax/dependency checks, secret scan and a manual Telegram smoke test before changing the feature flag.

**Checkpoint D — Foundation complete**

- The Mini App opens from Telegram and chooses the correct role-aware home screen.
- Existing message-based bot functionality is unchanged.
- Disabling one environment flag removes the Mini App entry and leaves polling healthy.
- Module acceptance criteria from `SPEC-miniapp-foundation.md` are satisfied.

## Verification Strategy

```powershell
# Focused RED/GREEN loops
.\.venv\Scripts\python.exe -m pytest tests\test_miniapp_auth.py -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests\test_miniapp_web.py -q -p no:cacheprovider

# Full regression
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider

# Syntax and dependency consistency
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m pip check
```

Browser verification uses a local test server with synthetic signed test data. Production bot credentials and Google service-account contents are never exposed to the browser harness.

## Parallelization

- After the bootstrap API contract is green, CSS/component implementation and additional API negative tests may proceed independently.
- Telegram auth, API authorization and permission mapping must remain sequential because each depends on the previous security boundary.
- Bot integration must wait until `/app` has a verified usable shell; otherwise users receive a broken entry point.
- Final browser verification and regression are sequential release gates.

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Forged Telegram ID or role | High | Server HMAC verification, fresh `auth_date`, Sheets lookup on every protected request |
| Expired `initData` during a long-open app session | Medium | Clear re-open message; no silent relaxation of max age |
| Google Sheets latency/outage | Medium | Existing short cache, explicit `503`, retry state and no false access denial |
| Render free-instance cold start | Medium | Existing `/health` monitor; loading state tolerates initial delay |
| CSP blocks Telegram SDK | Medium | Contract test for headers plus real Telegram smoke test before enablement |
| Telegram Web safe-area differences | Medium | Official viewport/safe-area variables and tests at target sizes |
| Existing bot regression | High | Additive routes, disabled-first flag and full pytest after every slice |
| Demo-only fields in designs | Medium | Nullable API fields and hidden/unavailable UI states |
| Concurrent bootstrap bursts | Low | Bounded in-memory limiter suitable for current single Render process; reassess before scaling instances |

## Rollback

1. Set `MINI_APP_ENABLED=false` in Render.
2. Redeploy/restart the service.
3. The Web App button and routes become unavailable while the original bot interface continues to work.
4. No database or Google Sheets rollback is required for this foundation module.

## Files Expected to Change

```text
app/config.py
app/bot.py
app/keyboards.py
app/handlers/access.py
app/miniapp/__init__.py
app/miniapp/auth.py
app/miniapp/api.py
app/miniapp/web.py
app/miniapp/static/index.html
app/miniapp/static/app.css
app/miniapp/static/app.js
app/miniapp/static/icons.svg
tests/test_config.py
tests/test_keyboards.py
tests/test_miniapp_auth.py
tests/test_miniapp_web.py
.env.example
README.md
CHANGELOG.md
```

No individual implementation task may touch more than five files; Phase 3 will split this list into vertical tasks after plan approval.

## Open Questions

No blocking technical question. Screenshot uploads, new report fields, live online metrics and additional Google Sheets columns remain outside this module and require their later specs.
