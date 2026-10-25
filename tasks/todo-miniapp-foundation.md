# Tasks: `miniapp-foundation`

Источник требований: `SPEC-miniapp-foundation.md`  
Технический план: `tasks/plan-miniapp-foundation.md`

Каждая поведенческая задача выполняется по циклу RED → GREEN → REFACTOR. Существующие `tasks/plan.md` и `tasks/todo.md` не изменяются.

## Implementation status — 2026-10-17

Foundation реализован и проверен локально: 58 тестов, `compileall`, `pip check`, JavaScript syntax check и браузерные размеры 320/390/768/1024/1440 прошли. Feature flag остаётся выключенным. Единственная внешняя проверка после деплоя — реальный запуск из Telegram для обеих ролей и обеих тем.

## Task 1: Безопасная конфигурация Mini App

**Description:** Добавить выключенные по умолчанию параметры Mini App и проверку HTTPS URL и времени жизни Telegram-авторизации.

**Acceptance criteria:**

- [ ] `MINI_APP_ENABLED` по умолчанию выключен.
- [ ] Включённое приложение принимает только допустимый HTTPS URL; локальные тесты могут явно использовать loopback HTTP.
- [ ] `MINI_APP_AUTH_MAX_AGE_SECONDS` ограничен диапазоном 60–3600 секунд.

**Verification:**

- [ ] RED/GREEN: `.\.venv\Scripts\python.exe -m pytest tests\test_config.py -q -p no:cacheprovider`
- [ ] Проверить, что существующий `.env` без новых переменных продолжает загружаться.

**Dependencies:** None  
**Files likely touched:** `app/config.py`, `tests/test_config.py`, `.env.example`  
**Estimated scope:** Medium (3 files)

## Task 2: Проверка подписи Telegram initData

**Description:** Реализовать независимый от HTTP чистый валидатор HMAC, `auth_date` и JSON пользователя.

**Acceptance criteria:**

- [ ] Корректно подписанный payload возвращает положительный Telegram ID и безопасные поля пользователя.
- [ ] Подмена поля/хеша, просрочка, отсутствие пользователя и некорректный JSON отклоняются одинаковой доменной ошибкой.
- [ ] Сравнение подписи выполняется constant-time; raw payload и bot token не логируются.

**Verification:**

- [ ] RED/GREEN: `.\.venv\Scripts\python.exe -m pytest tests\test_miniapp_auth.py -q -p no:cacheprovider`

**Dependencies:** Task 1  
**Files likely touched:** `app/miniapp/__init__.py`, `app/miniapp/auth.py`, `tests/test_miniapp_auth.py`  
**Estimated scope:** Medium (3 files)

## Task 3: Контракты профиля и разрешений

**Description:** Преобразовать `Administrator` в allowlisted JSON и вычислять права обычной администрации и руководства без передачи сырых строк таблицы.

**Acceptance criteria:**

- [ ] Ответ содержит только поля из утверждённого bootstrap-контракта.
- [ ] Руководство определяется актуальным allowlist должностей из Settings.
- [ ] Недоступные показатели имеют `null`, а не демонстрационные значения.

**Verification:**

- [ ] RED/GREEN: `.\.venv\Scripts\python.exe -m pytest tests\test_miniapp_api.py -q -p no:cacheprovider`

**Dependencies:** Tasks 1–2  
**Files likely touched:** `app/miniapp/api.py`, `tests/test_miniapp_api.py`  
**Estimated scope:** Small (2 files)

## Checkpoint A: Authentication boundary

- [ ] Tasks 1–3 focused tests pass.
- [ ] Full existing pytest suite passes.
- [ ] Diff contains no tokens, raw initData or service-account data.

## Task 4: Защищённый bootstrap endpoint

**Description:** Добавить `POST /api/miniapp/bootstrap`, который проверяет Telegram, повторно сверяет активного администратора в Sheets и возвращает единый JSON-контракт.

**Acceptance criteria:**

- [ ] Endpoint возвращает документированные `200`, `400`, `401`, `403` и `503` без внутренних деталей.
- [ ] Пользователь вне состава не получает никаких данных администрации.
- [ ] `/health` продолжает отвечать `200 OK`.

**Verification:**

- [ ] RED/GREEN: `.\.venv\Scripts\python.exe -m pytest tests\test_miniapp_web.py -q -p no:cacheprovider`

**Dependencies:** Tasks 2–3  
**Files likely touched:** `app/miniapp/web.py`, `app/miniapp/api.py`, `app/bot.py`, `tests/test_miniapp_web.py`  
**Estimated scope:** Medium (4 files)

## Task 5: Security headers и ограничение запросов

**Description:** Ограничить размер тела и частоту bootstrap-запросов, добавить CSP и безопасные заголовки для `/app` и `/api/miniapp/*`.

**Acceptance criteria:**

- [ ] Лимит возвращает структурированный `429` и не затрагивает `/health`.
- [ ] CSP разрешает только локальные ресурсы и официальный Telegram SDK.
- [ ] Ответы запрещают MIME sniffing, утечку referrer и кэширование приватных API-данных.

**Verification:**

- [ ] RED/GREEN: `.\.venv\Scripts\python.exe -m pytest tests\test_miniapp_web.py -q -p no:cacheprovider`

**Dependencies:** Task 4  
**Files likely touched:** `app/miniapp/web.py`, `tests/test_miniapp_web.py`  
**Estimated scope:** Small (2 files)

## Checkpoint B: Protected API slice

- [ ] Authenticated administrator receives only their own allowlisted profile.
- [ ] Forged, expired, outsider and rate-limited requests fail as specified.
- [ ] Full pytest and compileall pass.

## Task 6: Семантическая оболочка приложения

**Description:** Создать статический `/app` с Telegram SDK, safe-area, базовой структурой экранов и локальным SVG-спрайтом.

**Acceptance criteria:**

- [ ] `/app` доступен только при включённом feature flag.
- [ ] HTML имеет один `h1`, landmarks, status region и доступные кнопки.
- [ ] Никакие внешние шрифты, иконки или CDN кроме официального Telegram SDK не используются.

**Verification:**

- [ ] Интеграционный тест подтверждает раздачу shell/assets и отсутствие directory traversal.
- [ ] HTML проходит ручную проверку структуры и labels.

**Dependencies:** Tasks 4–5  
**Files likely touched:** `app/miniapp/static/index.html`, `app/miniapp/static/icons.svg`, `app/miniapp/web.py`, `tests/test_miniapp_web.py`  
**Estimated scope:** Medium (4 files)

## Task 7: Дизайн-токены и адаптивный каркас

**Description:** Перенести из макетов палитру, типографику, верхнюю/нижнюю навигацию, карточки, состояния и Telegram light/dark variables.

**Acceptance criteria:**

- [ ] Тёмная и светлая темы следуют предоставленным макетам.
- [ ] Viewport 320–1440 px не имеет горизонтального overflow.
- [ ] Touch targets ≥44 px, видимый focus и `prefers-reduced-motion` поддержаны.

**Verification:**

- [ ] Ручная проверка 320, 390, 768, 1024 и 1440 px.
- [ ] Проверка contrast/focus и отсутствия layout shift оболочки.

**Dependencies:** Task 6  
**Files likely touched:** `app/miniapp/static/app.css`, `app/miniapp/static/index.html`  
**Estimated scope:** Small (2 files)

## Task 8: Bootstrap-клиент и состояния доступа

**Description:** Подключить Telegram SDK к API и реализовать загрузку, отказ в доступе, offline/error и повторную проверку без небезопасного HTML.

**Acceptance criteria:**

- [ ] Raw `initData` передаётся только в Authorization header и не сохраняется в storage.
- [ ] Загрузка, отказ, ошибка источника данных и retry соответствуют макетам/спецификации.
- [ ] Пользовательские строки вставляются через `textContent`, не `innerHTML`.

**Verification:**

- [ ] Браузерные сценарии с mock `200/401/403/503/network error` показывают правильные состояния.
- [ ] Console не содержит ошибок или raw initData.

**Dependencies:** Tasks 6–7  
**Files likely touched:** `app/miniapp/static/app.js`, `app/miniapp/static/index.html`, `app/miniapp/static/app.css`  
**Estimated scope:** Medium (3 files)

## Task 9: Главная администратора и руководства

**Description:** Отрисовать два role-aware варианта главной по макетам, используя только реальные/nullable данные bootstrap.

**Acceptance criteria:**

- [ ] Обычная администрация не видит entry point руководства.
- [ ] Руководство видит панель только при серверном разрешении.
- [ ] Баланс, должность и уровень берутся из API; отсутствующие метрики честно скрываются или помечаются недоступными.

**Verification:**

- [ ] Визуальная проверка тёмной/светлой темы на 390 × 844.
- [ ] Проверка regular/leadership/null-metrics fixtures.

**Dependencies:** Task 8  
**Files likely touched:** `app/miniapp/static/app.js`, `app/miniapp/static/index.html`, `app/miniapp/static/app.css`  
**Estimated scope:** Medium (3 files)

## Checkpoint C: Supplied foundation screens

- [ ] Loading, denied, admin home and leadership home совпадают с макетами по структуре и состояниям.
- [ ] Keyboard/focus, dark/light, reduced motion и target widths проверены.
- [ ] Feature всё ещё выключен по умолчанию.

## Task 10: Кнопка открытия Mini App в боте

**Description:** Добавить Web App кнопку авторизованному пользователю без удаления reply keyboard и прежних сценариев.

**Acceptance criteria:**

- [ ] Кнопка отображается только при включённой валидной HTTPS-конфигурации.
- [ ] `/start`, обычное меню и меню руководства сохраняют все текущие кнопки.
- [ ] Неверная конфигурация не останавливает polling и не показывает сломанную кнопку.

**Verification:**

- [ ] RED/GREEN: `.\.venv\Scripts\python.exe -m pytest tests\test_keyboards.py tests\test_config.py -q -p no:cacheprovider`
- [ ] Ручной smoke-test `/start` для администратора и руководителя.

**Dependencies:** Tasks 4, 6, 9  
**Files likely touched:** `app/keyboards.py`, `app/handlers/access.py`, `app/bot.py`, `tests/test_keyboards.py`  
**Estimated scope:** Medium (4 files)

## Task 11: Документация и disabled-first деплой

**Description:** Документировать Render/BotFather, переменные окружения, включение/откат и границы первого модуля.

**Acceptance criteria:**

- [ ] README объясняет настройку URL, BotFather/menu button, запуск и rollback.
- [ ] `.env.example` содержит только placeholders и безопасные defaults.
- [ ] CHANGELOG отделяет реализованный foundation от ещё не перенесённых функций.

**Verification:**

- [ ] Проверить команды README на локальном окружении.
- [ ] Проверить diff на секреты.

**Dependencies:** Task 10  
**Files likely touched:** `.env.example`, `README.md`, `CHANGELOG.md`  
**Estimated scope:** Medium (3 files)

## Task 12: Итоговый release gate

**Description:** Выполнить полную автоматическую и ручную проверку перед предложением включить Mini App.

**Acceptance criteria:**

- [ ] Все критерии `SPEC-miniapp-foundation.md` выполнены.
- [ ] Все старые и новые тесты проходят без skip новых сценариев.
- [ ] Реальный Telegram smoke-test подтверждает подпись, темы и обе роли.

**Verification:**

- [ ] `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider`
- [ ] `.\.venv\Scripts\python.exe -m compileall -q app tests`
- [ ] `.\.venv\Scripts\python.exe -m pip check`
- [ ] Browser console/network/security headers проверены.

**Dependencies:** Tasks 1–11  
**Files likely touched:** tests only if a release-gate defect needs a regression test  
**Estimated scope:** Small

## Checkpoint Complete

- [ ] Foundation работает end-to-end, но остаётся выключенным до явного решения владельца.
- [ ] Откат проверен через `MINI_APP_ENABLED=false`.
- [ ] Существующий Telegram-бот не потерял ни одной функции.
- [ ] Следующий модуль — `admin-self-service` — начинается только после принятия foundation.
