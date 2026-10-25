# История изменений

## 2.0 candidate — 2026-10-26

- Owner Control Center полностью переоформлен в минималистичную адаптивную панель: собственный SVG-спрайт, desktop/sidebar и mobile/drawer навигация, safe-area, reduced-motion и touch-targets.
- В Overview, API, Bot, Database, Google Sheets и Balance Integrity добавлены доступные SVG-графики с табличными альтернативами; графики используют только реальные агрегаты защищённых Owner API.
- Owner API metrics теперь возвращает 12 пятиминутных интервалов запросов и ошибок за последний час без идентификаторов пользователей и PII.
- В ответе на `/start` для Telegram ID из `OWNER_TELEGRAM_IDS` добавлена отдельная Web App-кнопка `👑 ПАНЕЛЬ ВЛАДЕЛЬЦА`; обычным пользователям она не показывается.
- На Render HTTP-сервер по умолчанию слушает `0.0.0.0`, даже если существующий сервис не импортировал `HOST` из Blueprint.
- Исправлена сборка `python -m pip install .`: setuptools теперь явно обнаруживает только `app*`, а каталог `migrations` исключён из Python distribution.
- Static-файлы Mini App и Owner Control Panel включены в wheel как package data.
- Render runtime закреплён на Python 3.12.14; основной build продолжает использовать воспроизводимый `requirements.lock`.
- Добавлены regression-тесты packaging/Render-конфигурации и обязательная проверка этих файлов при создании release-архива.

## 2.0 candidate — 2026-10-25

- Expanded protected Owner Control Center with responsive navigation, source-aware status cards and bounded API/database telemetry.
- Rejected replay of previously exchanged Telegram initData in Owner login.
- Expanded additive REST v1 read coverage for reports, administrators, statistics, products, purchases, wallet transactions and notifications, with ownership checks and pagination where supported.
- Fixed unread notification count truncation and added current-user-only mark-all-read.
- Added common request-ID error formatting for unmatched REST v1 routes.
- Added capped, local Owner audit/security event views and active-session visibility without exposing session token hashes.
- Required TOTP MFA for Owner login with server-side per-owner secrets and atomic single-use payload/time-step claims.
- Production release remains blocked pending MFA, durable audit, full API/business workflows, external backup/restore verification, scans and owner approvals.

## 0.4.0 — 2026-10-17

### Добавлено

- Выключенная по умолчанию основа Telegram Mini App на `/app` в том же Render Web Service.
- Экраны проверки доступа, отказа, ошибки и role-aware главной в тёмной и светлой темах.
- Кнопка `🚀 Открыть приложение` без удаления существующего меню бота.
- Защищённый `POST /api/miniapp/bootstrap` с единым JSON-контрактом.

### Безопасность

- Подпись Telegram `initData` проверяется на сервере через HMAC-SHA-256, включая срок действия `auth_date`.
- Доступ повторно сверяется по активному `Телеграм ID` из Google Sheets.
- Добавлены ограничение размера тела, rate limit, CSP, `nosniff`, запрет referrer и кэширования приватных API-ответов.
- Небезопасный Mini App URL не останавливает обычный Telegram-бот.

### Пока остаётся в интерфейсе бота

- Полная статистика, отправка отчётов, состав, магазин, вызовы и кадровые действия будут перенесены отдельными модулями.

## 0.3.0 — 2026-10-11

### Добавлено

- Две функции в существующем меню руководства: вызов администрации и изменение должности.
- Предпросмотр массовой рассылки, снимок получателей, обработка RetryAfter и журнал результата по каждому сотруднику.
- Кнопка «Я ознакомился» и списки подтвердивших/ожидающих.
- Поиск сотрудников, постраничный список, причина и подтверждение изменения должности.
- История рассылок и кадровых операций в совместимых таблицах SQLite.

### Безопасность

- Права руководства повторно проверяются по актуальным данным Google Sheets в каждом защищённом обработчике.
- Повторные callback не создают дубликаты рассылок и кадровых операций.
- Запрещено изменение собственной должности и назначение значения вне `STAFF_POSITIONS`.
- Устаревшая карточка сотрудника не перезаписывает более свежую должность.

### Исправлено

- `purchase_thread_id` добавлен в конфигурацию и пример `.env`.
- Статистика снова соответствует существующим тестам оформления баллов и выговоров.

## 0.2.0 — 2026-10-10

### Добавлено

- Профессиональное оформление приветствия, статистики, отчётов, списка администрации и магазина.
- Эмодзи и единые названия кнопок основной клавиатуры.
- Пошаговое заполнение отчёта в одном редактируемом сообщении.
- Кнопка отмены заполнения отчёта и возврат из карточки товара в магазин.
- Кэш администрации на 15 секунд и товаров на 60 секунд.

### Исправлено

- Основные разделы больше не создают новое сообщение при каждом нажатии.
- Старые названия кнопок продолжают обрабатываться после обновления.
- При ошибке Google Sheets начисление или покупка откатываются в SQLite и могут быть повторены.

### Производительность

- Раньше каждое защищённое нажатие полностью перечитывало Google Таблицу и заново создавало клиент авторизации.
- Теперь подключение переиспользуется, а повторные нажатия в пределах TTL обслуживаются из памяти без нового чтения таблицы.
# 2.0 candidate — 2026-10-25

- Expanded protected Owner Control Center with responsive navigation, source-aware status cards and bounded API/database telemetry.
- Rejected replay of previously exchanged Telegram initData in Owner login.
- Expanded additive REST v1 read coverage for reports, administrators, statistics, products, purchases, wallet transactions and notifications, with ownership checks and pagination where supported.
- Fixed unread notification count truncation and added current-user-only mark-all-read.
- Added common request-ID error formatting for unmatched REST v1 routes.
- Production release remains blocked pending MFA, durable audit, full API/business workflows, external backup/restore verification, scans and owner approvals.

