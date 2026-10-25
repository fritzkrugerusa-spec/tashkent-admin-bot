# Развёртывание ADMIN BOT на Render

## 1. Что не входит в архив

В архив намеренно не добавлены `.env`, `service-account.json`, `bot.sqlite3`, `.venv` и `.git`. Они содержат секреты, локальные данные или лишние файлы.

Никому не отправляйте токен бота и содержимое `service-account.json`.

## 2. Загрузка кода в GitHub

Render не разворачивает обычный ZIP напрямую. Распакуйте архив, создайте пустой приватный репозиторий GitHub и выполните из папки проекта:

```powershell
git init
git add .
git commit -m "Release v0.4.0 Mini App"
git branch -M main
git remote add origin https://github.com/ВАШ_ЛОГИН/ВАШ_РЕПОЗИТОРИЙ.git
git push -u origin main
```

Если репозиторий уже подключён к Render, замените в нём файлы новой версией и выполните:

```powershell
git add .
git commit -m "Update ADMIN BOT to v0.4.0"
git push
```

## 3. Создание или обновление Web Service

В Render откройте **New → Web Service**, подключите репозиторий и укажите:

- Runtime: `Python`
- Python Version: `3.12.14` (также закреплена в `.python-version` и `render.yaml`)
- Build Command: `python -m pip install --requirement requirements.lock`
- Start Command: `python -m app.bot`
- Health Check Path: `/health`
- Plan: `Free` для тестирования или платный тариф для стабильной работы

В проекте есть `render.yaml`, поэтому можно также выбрать **New → Blueprint** и подключить репозиторий. Секретные значения всё равно нужно заполнить вручную.

## 4. Переменные окружения Render

Откройте **Service → Environment** и добавьте:

```env
PYTHON_VERSION=3.12.14
BOT_TOKEN=токен_из_BotFather
GOOGLE_SERVICE_ACCOUNT_FILE=/etc/secrets/service-account.json
GOOGLE_SPREADSHEET_ID=id_таблицы_между_d_и_edit_в_ссылке
ADMIN_WORKSHEET=Администрация
STORE_WORKSHEET=Магазин
REPORT_CHAT_ID=-100xxxxxxxxxx
REPORT_THREAD_ID=идентификатор_темы_отчётов
PURCHASE_THREAD_ID=идентификатор_темы_покупок
REPORT_POINTS=1
DATABASE_PATH=bot.sqlite3
ADMINISTRATION_ROLES=Главный Администратор,Основной зам. главного администратора,Заместитель главного администратора
STAFF_POSITIONS=Младший администратор,Администратор,Старший администратор,Заместитель главного администратора,Основной зам. главного администратора,Главный Администратор
MINI_APP_ENABLED=true
MINI_APP_URL=https://sso-bot-admin62-2.onrender.com/app
MINI_APP_AUTH_MAX_AGE_SECONDS=600
KEEP_ALIVE_INTERVAL_SECONDS=600
ENABLE_REST_API_V1=true
ENABLE_NEW_AUTH=true
API_SESSION_TTL_SECONDS=900
ENABLE_OWNER_DASHBOARD=true
OWNER_TELEGRAM_IDS=ваш_Telegram_ID
OWNER_TOTP_SECRETS_JSON={"ваш_Telegram_ID":"BASE32_SECRET_ИЗ_МЕНЕДЖЕРА_СЕКРЕТОВ"}
OWNER_SESSION_TTL_SECONDS=900
ENABLE_OUTBOX_WORKER=true
ENABLE_NEW_WALLET=false
ENABLE_NEW_GOOGLE_SYNC=false
```

Если имя сервиса изменится, обязательно замените `MINI_APP_URL` на настоящий адрес сервиса с окончанием `/app`.

`PORT` добавлять не нужно: Render создаёт его автоматически.

Если в логе по-прежнему видны Python `3.14.x` или Build Command `python -m pip install .`, Render собирает старую конфигурацию. Сначала убедитесь, что сервис использует последний commit из нужной ветки. Команда `pip install .` также поддерживается: `pyproject.toml` явно включает только пакет `app` и не пытается упаковать каталог SQL-миграций как Python-пакет.

## 5. Ключ Google как Secret File

В **Service → Environment → Secret Files** нажмите **Add Secret File**:

- Filename: `service-account.json`
- Contents: полное содержимое вашего локального `service-account.json`

После сохранения файл будет доступен приложению по пути `/etc/secrets/service-account.json`.

Убедитесь, что Google-таблица открыта для email из поля `client_email` этого service account с правом редактора.

## 6. Запуск деплоя

Не запускайте этот раздел без отдельного разрешения владельца. До cutover выполните dry-run сверку Sheets/кошельков, сохраните проверенный backup и обеспечьте постоянный диск или внешнюю БД. `ENABLE_NEW_WALLET` и `ENABLE_NEW_GOOGLE_SYNC` разрешено включать только после нулевого результата сверки и подтверждённого rollback.

Откройте **Manual Deploy → Deploy latest commit**. В логах должны появиться строки:

```text
HTTP health-сервер запущен на 0.0.0.0:...
Бот запускается
Start polling
```

Проверьте:

- `https://sso-bot-admin62-2.onrender.com/health` возвращает `OK`;
- `https://sso-bot-admin62-2.onrender.com/app` открывает интерфейс;
- `/start` в Telegram показывает inline-кнопку `ADMIN BOT`;
- отчёт отправляется, повторная отправка блокируется на 30 минут;
- покупка, уведомления, вызов и панель руководства работают.

## 7. Кнопка «Открыть приложение» в профиле бота

Откройте официальный `@BotFather` и выполните:

1. `/mybots`
2. Выберите `@TASHKENTmanager_bot`.
3. **Bot Settings**.
4. **Configure Mini App**.
5. **Enable Mini App**.
6. Передайте URL: `https://sso-bot-admin62-2.onrender.com/app`.
7. Если BotFather попросит short name, укажите `admin`.

После этого в профиле бота появится системная кнопка открытия Main Mini App. Это отдельная настройка Telegram: код бота не может включить её через Bot API.

## 8. Команда бота

В `@BotFather`:

1. `/setcommands`
2. Выберите бота.
3. Отправьте:

```text
start - Открыть ADMIN BOT
```

Для `/start` приложение уже показывает кнопку с текстом `ADMIN BOT`.

## 9. Важное ограничение бесплатного Render

Free Web Service засыпает после 15 минут без входящих запросов, имеет 750 бесплатных часов в месяц и не предоставляет постоянный диск. SQLite-файл может быть потерян при перезапуске, новом деплое или засыпании сервиса. Для надёжного хранения уведомлений, заявок и кулдауна нужен платный диск либо перенос базы в PostgreSQL.

Внешний монитор можно направить на `/health` каждые 5–10 минут, однако это не превращает бесплатный тариф в гарантированный production-хостинг.

## 10. Откат

В Render откройте **Deploys**, выберите предыдущий успешный деплой и нажмите **Rollback**. Если проблема только в Mini App, временно задайте `MINI_APP_ENABLED=false` и выполните новый деплой.
