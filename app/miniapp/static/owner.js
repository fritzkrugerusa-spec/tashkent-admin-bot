const statusNode = document.querySelector("[data-status]");
const viewNode = document.querySelector("[data-view]");
const navNode = document.querySelector("[data-navigation]");
const headingNode = document.querySelector("[data-heading]");
const updatedNode = document.querySelector("[data-last-updated]");
const loginButton = document.querySelector("[data-login]");
const logoutButton = document.querySelector("[data-logout]");
const refreshButton = document.querySelector("[data-refresh]");
const mfaPrompt = document.querySelector("[data-mfa-prompt]");
const mfaInput = document.querySelector("[data-totp]");

const sections = [
  ["overview", "Обзор", "◫"],
  ["bot", "Bot Analytics", "⌘"],
  ["api", "API Monitoring", "⌁"],
  ["security", "Security Center", "◇"],
  ["database", "Database", "▤"],
  ["sheets", "Google Sheets", "▦"],
  ["wallet", "Balance Integrity", "◈"],
  ["alerts", "Alerts", "♧"],
  ["audit", "Audit Logs", "≡"],
  ["settings", "Settings", "⚙"],
];

const state = { active: "overview", overview: null, bot: null, metrics: null, database: null, sheets: null, wallet: null, alerts: null, system: null, security: [], sessions: [], audit: [], busy: false };

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = String(content);
  return node;
}

function card(title, value, detail, tone = "neutral") {
  const node = element("article", `metric-card ${tone}`);
  node.append(element("span", "metric-label", title), element("strong", "metric-value", value), element("span", "metric-detail", detail));
  return node;
}

function pill(label, available) {
  const node = element("span", `pill ${available ? "is-up" : "is-unknown"}`);
  node.append(element("span", "status-dot"), document.createTextNode(label));
  return node;
}

async function postOwnerAction(path, payload) {
  const csrf = document.cookie.split("; ").find((value) => value.startsWith("owner_csrf="))?.slice("owner_csrf=".length) ?? "";
  const response = await fetch(path, {
    method: "POST", credentials: "same-origin", cache: "no-store",
    headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": decodeURIComponent(csrf) },
    body: JSON.stringify(payload),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error?.message || "Защищённое действие не выполнено.");
  return body.data;
}

function actionControl(description, buttonLabel, action) {
  const panel = element("section", "panel-card action-panel");
  const input = element("input", "mfa-input");
  input.type = "text";
  input.inputMode = "numeric";
  input.autocomplete = "one-time-code";
  input.maxLength = 6;
  input.pattern = "[0-9]{6}";
  input.setAttribute("aria-label", "Новый шестизначный код MFA для защищённого действия");
  const button = element("button", "", buttonLabel);
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await action(input.value.trim());
      input.value = "";
      statusNode.textContent = "Защищённое действие выполнено и записано в аудит.";
      await loadDashboard();
    } catch (error) {
      statusNode.textContent = error instanceof Error ? error.message : "Защищённое действие не выполнено.";
    } finally {
      button.disabled = false;
    }
  });
  panel.append(element("p", "data-note", description), input, button);
  return panel;
}

function buildNavigation() {
  navNode.replaceChildren();
  for (const [id, title, icon] of sections) {
    const button = element("button", `nav-item${id === state.active ? " active" : ""}`);
    button.type = "button";
    button.dataset.section = id;
    button.setAttribute("aria-current", id === state.active ? "page" : "false");
    button.append(element("span", "nav-icon", icon), element("span", "nav-label", title));
    button.addEventListener("click", () => {
      state.active = id;
      render();
    });
    navNode.append(button);
  }
}

function renderOverview() {
  const data = state.overview;
  const grid = element("div", "metrics-grid");
  const db = data?.database;
  grid.append(
    card("DATABASE", db?.status === "AVAILABLE" ? "Connected" : "Unavailable", "SQLite health probe", db?.status === "AVAILABLE" ? "good" : "neutral"),
    card("REPORTS", db?.reports ?? "DATA UNAVAILABLE", "Всего записей в локальной БД"),
    card("PURCHASES", db?.purchases ?? "DATA UNAVAILABLE", "Всего операций в локальной БД"),
    card("API REQUESTS / HOUR", state.metrics?.sampled_requests ?? "DATA UNAVAILABLE", "Текущий процесс · bounded sample"),
  );
  const services = element("section", "panel-card");
  services.append(element("div", "panel-heading", "Состояние источников"));
  const serviceGrid = element("div", "service-grid");
  for (const [label, status] of [["Telegram Bot", data?.bot?.status], ["Mini App", data?.mini_app?.status], ["Google Sheets", data?.sheets?.status], ["Render metrics", data?.render?.status], ["Wallet reconciliation", data?.wallet_integrity?.status]]) {
    const row = element("div", "service-row");
    row.append(element("span", "", label), pill(status === "AVAILABLE" ? "AVAILABLE" : "DATA UNAVAILABLE", status === "AVAILABLE"));
    serviceGrid.append(row);
  }
  services.append(serviceGrid);
  const note = element("p", "data-note", "Показываются только измеренные данные этой среды. Показатели бота, Sheets, Render, активных пользователей и сверки балансов не подключены и не подменяются нулями.");
  viewNode.append(grid, services, note);
}

function renderApi() {
  const metrics = state.metrics;
  const grid = element("div", "metrics-grid");
  grid.append(
    card("REQUESTS / HOUR", metrics?.sampled_requests ?? "DATA UNAVAILABLE", "Ограниченная выборка процесса"),
    card("AVG LATENCY", metrics?.average_latency_ms == null ? "DATA UNAVAILABLE" : `${metrics.average_latency_ms} ms`, "Средняя обработка API"),
    card("P95 LATENCY", metrics?.p95_latency_ms == null ? "DATA UNAVAILABLE" : `${metrics.p95_latency_ms} ms`, "Приблизительный percentile"),
    card("4xx RESPONSES", metrics?.status_groups?.["4xx"] ?? "DATA UNAVAILABLE", "Ошибочные клиентские запросы"),
  );
  const panel = element("section", "panel-card");
  panel.append(element("div", "panel-heading", "Статус-группы за последний час"));
  if (metrics?.status_groups && Object.keys(metrics.status_groups).length) {
    for (const [code, count] of Object.entries(metrics.status_groups)) {
      const row = element("div", "service-row");
      row.append(element("span", "", code), element("strong", "", count));
      panel.append(row);
    }
  } else panel.append(element("p", "data-note", "Пока нет измеренных запросов."));
  panel.append(element("p", "data-note", metrics?.scope ?? "Метрики пока недоступны."));
  viewNode.append(grid, panel);
}

function renderDatabase() {
  const data = state.database;
  const grid = element("div", "metrics-grid");
  grid.append(
    card("DATABASE", data?.status ?? "DATA UNAVAILABLE", "Health probe", data?.status === "AVAILABLE" ? "good" : "neutral"),
    card("PROBE LATENCY", data?.probe_latency_ms == null ? "DATA UNAVAILABLE" : `${data.probe_latency_ms} ms`, "Локальный запрос агрегатов"),
    card("MIGRATIONS", data?.migration_status ?? "DATA UNAVAILABLE", "Версия схемы не ведётся"),
    card("BACKUP / RESTORE", data?.backup_status ?? "DATA UNAVAILABLE", "Проверенная копия не зарегистрирована"),
  );
  const panel = element("section", "panel-card");
  panel.append(element("div", "panel-heading", "Счётчики локальной базы"));
  const counts = data?.counts;
  if (counts) {
    for (const [name, count] of Object.entries(counts)) {
      const row = element("div", "service-row");
      row.append(element("span", "", name), element("strong", "", count));
      panel.append(row);
    }
  } else panel.append(element("p", "data-note", "Нет данных от health probe."));
  viewNode.append(grid, panel);
}

function renderBot() {
  const data = state.bot;
  const grid = element("div", "metrics-grid");
  grid.append(
    card("STATUS", data?.status ?? "DATA UNAVAILABLE", "Счётчики событий бота"),
    card("UPDATES", data?.updates_total ?? "DATA UNAVAILABLE", "Обработанные updates"),
    card("COMMANDS", data?.commands_total ?? "DATA UNAVAILABLE", "Команды"),
    card("HANDLER ERRORS", data?.handler_errors_total ?? "DATA UNAVAILABLE", "Ошибки обработчиков"),
  );
  const note = element("p", "data-note", data?.reason ?? "Телеметрия бота не подключена.");
  viewNode.append(grid, note);
}

function renderSheets() {
  const data = state.sheets;
  const grid = element("div", "metrics-grid");
  grid.append(
    card("STATUS", data?.status ?? "DATA UNAVAILABLE", "Последний измеренный результат"),
    card("REQUESTS", data?.requests_total ?? "DATA UNAVAILABLE", "Внешние чтения процесса"),
    card("ERRORS", data?.errors_total ?? "DATA UNAVAILABLE", "Ошибки процесса"),
    card("LATENCY", data?.last_latency_ms == null ? "DATA UNAVAILABLE" : `${data.last_latency_ms} ms`, "Последняя операция"),
  );
  const panel = element("section", "panel-card");
  panel.append(element("div", "panel-heading", "Google Sheets telemetry"));
  for (const [label, value] of [["Last success", data?.last_success_at], ["Last error", data?.last_error_at], ["Error type", data?.last_error_type], ["Quota", data?.quota], ["Pending operations", data?.pending_operations], ["Conflicts", data?.conflicts]]) {
    const row = element("div", "service-row");
    row.append(element("span", "", label), element("strong", "", value ?? "DATA UNAVAILABLE"));
    panel.append(row);
  }
  viewNode.append(grid, panel);
}

function renderWallet() {
  const data = state.wallet;
  const purchases = data?.purchases;
  const grid = element("div", "metrics-grid");
  grid.append(
    card("INTEGRITY", data?.status ?? "DATA UNAVAILABLE", "Локальный SQLite ledger"),
    card("PENDING", purchases?.pending ?? "DATA UNAVAILABLE", "Покупки ожидают обработки"),
    card("RECONCILIATION", purchases?.requires_reconciliation ?? "DATA UNAVAILABLE", "Требуют ручной сверки"),
    card("MISMATCHES", data?.ledger_mismatches ?? "DATA UNAVAILABLE", "Покупка ↔ транзакция"),
  );
  const panel = element("section", "panel-card");
  panel.append(element("div", "panel-heading", "Локальные финансовые агрегаты"));
  for (const [label, value] of [["Purchases total", purchases?.total], ["Fulfilled", purchases?.fulfilled], ["Failed", purchases?.failed], ["Wallets", data?.wallets?.count], ["Balance points total", data?.wallets?.balance_points_total], ["Outbox pending", data?.outbox?.pending], ["Outbox failed", data?.outbox?.failed]]) {
    const row = element("div", "service-row");
    row.append(element("span", "", label), element("strong", "", value ?? "DATA UNAVAILABLE"));
    panel.append(row);
  }
  panel.append(element("p", "data-note", data?.scope ?? "Данные сверки недоступны."));
  const action = actionControl("Сверка выполняется только в dry-run и не меняет балансы.", "Run dry-run reconciliation", (totpCode) => postOwnerAction("/api/v1/owner/reconciliation/run", { mode: "dry_run", totpCode }));
  viewNode.append(grid, panel, action);
}

function renderAlerts() {
  const data = state.alerts;
  const panel = element("section", "panel-card");
  panel.append(element("div", "panel-heading", `Operational alerts · ${data?.status ?? "DATA UNAVAILABLE"}`));
  if (!data?.items?.length) panel.append(element("p", "data-note", "Активных локальных предупреждений нет."));
  for (const alert of data?.items ?? []) {
    const row = element("article", "event-row");
    const top = element("div", "event-top");
    top.append(element("strong", "", alert.code), element("span", `event-severity severity-${String(alert.severity).toLowerCase()}`, alert.severity));
    row.append(top, element("p", "", `Количество: ${alert.count} · источник: ${alert.source}`));
    panel.append(row);
  }
  panel.append(element("p", "data-note", data?.scope ?? "Источники предупреждений недоступны."));
  viewNode.append(panel);
  const firstCode = data?.items?.[0]?.code;
  if (firstCode) viewNode.append(actionControl(`Подтвердить первое активное предупреждение: ${firstCode}. Событие сохраняется в аудит.`, "Acknowledge alert", (totpCode) => postOwnerAction("/api/v1/owner/alerts/acknowledge", { code: firstCode, totpCode })));
}

function renderSettings() {
  const data = state.system;
  const panel = element("section", "panel-card");
  panel.append(element("div", "panel-heading", "Состояние функций текущего процесса"));
  for (const [name, enabled] of Object.entries(data?.features ?? {})) {
    const row = element("div", "service-row");
    row.append(element("span", "", name), pill(enabled ? "ENABLED" : "DISABLED", enabled));
    panel.append(row);
  }
  panel.append(element("p", "data-note", `Uptime: ${data?.process_uptime_seconds ?? "DATA UNAVAILABLE"} sec · Render: ${data?.render?.status ?? "DATA UNAVAILABLE"}`));
  viewNode.append(panel);
}

function renderEventList(events, emptyMessage) {
  const panel = element("section", "panel-card");
  const list = element("div", "event-list");
  if (!events?.length) {
    list.append(element("p", "data-note", emptyMessage));
  } else {
    for (const event of events) {
      const row = element("article", "event-row");
      const top = element("div", "event-top");
      top.append(element("strong", "", event.type), element("span", `event-severity severity-${String(event.severity).toLowerCase()}`, event.severity));
      const details = element("p", "", `Результат: ${event.result} · actor: ${event.actor_id ?? "не определён"} · request: ${event.request_id}`);
      const time = element("time", "", event.created_at);
      row.append(top, details, time);
      list.append(row);
    }
  }
  panel.append(list);
  viewNode.append(panel);
}

function renderSessions(sessions) {
  const panel = element("section", "panel-card");
  panel.append(element("div", "panel-heading", "Активные Owner-сессии"));
  if (!sessions.length) panel.append(element("p", "data-note", "Активных сессий нет."));
  for (const session of sessions) {
    const row = element("div", "service-row");
    const created = new Date(Number(session.created_at) * 1000).toLocaleString("ru-RU");
    const expires = new Date(Number(session.expires_at) * 1000).toLocaleString("ru-RU");
    row.append(element("span", "", `Telegram ID ${session.telegram_id} · создана ${created}`), element("strong", "", `до ${expires}`));
    panel.append(row);
  }
  panel.append(element("p", "data-note", "Токены и их хеши не раскрываются; отзыв требует CSRF и нового кода MFA."));
  const action = actionControl("Отзывает все другие активные Owner-сессии, сохраняя текущую.", "Revoke other sessions", (totpCode) => postOwnerAction("/api/v1/owner/sessions/revoke", { scope: "others", totpCode }));
  viewNode.append(panel, action);
}

function renderUnavailable(title) {
  const panel = element("section", "empty-state");
  panel.append(element("span", "empty-mark", "—"), element("h2", "", "Источник пока не подключён"), element("p", "", `${title}: DATA UNAVAILABLE. Панель не создаёт фиктивные показатели и не инициирует изменяющие операции.`));
  viewNode.append(panel);
}

function render() {
  const section = sections.find(([id]) => id === state.active) ?? sections[0];
  headingNode.textContent = section[1];
  buildNavigation();
  viewNode.replaceChildren();
  if (state.active === "overview") renderOverview();
  else if (state.active === "bot") renderBot();
  else if (state.active === "api") renderApi();
  else if (state.active === "database") renderDatabase();
  else if (state.active === "sheets") renderSheets();
  else if (state.active === "wallet") renderWallet();
  else if (state.active === "alerts") renderAlerts();
  else if (state.active === "security") {
    renderSessions(state.sessions);
    renderEventList(state.security, "Событий безопасности пока нет.");
  }
  else if (state.active === "audit") renderEventList(state.audit, "Аудит-событий пока нет.");
  else if (state.active === "settings") renderSettings();
  else renderUnavailable(section[1]);
}

async function fetchData(path) {
  const response = await fetch(path, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" } });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error?.message || "Не удалось загрузить данные.");
  return body.data;
}

async function loadDashboard() {
  if (state.busy) return;
  state.busy = true;
  statusNode.textContent = "Загрузка защищённых данных…";
  refreshButton.disabled = true;
  try {
    const [overview, bot, metrics, database, sheets, wallet, alerts, system, security, sessions, audit] = await Promise.all([
      fetchData("/api/v1/owner/overview"),
      fetchData("/api/v1/owner/bot/statistics"),
      fetchData("/api/v1/owner/api/metrics"),
      fetchData("/api/v1/owner/database/status"),
      fetchData("/api/v1/owner/sheets/status"),
      fetchData("/api/v1/owner/wallet/integrity"),
      fetchData("/api/v1/owner/alerts"),
      fetchData("/api/v1/owner/system/status"),
      fetchData("/api/v1/owner/security/events?page=1&page_size=50"),
      fetchData("/api/v1/owner/security/sessions?page=1&page_size=50"),
      fetchData("/api/v1/owner/audit?page=1&page_size=50"),
    ]);
    state.overview = overview;
    state.bot = bot;
    state.metrics = metrics;
    state.database = database;
    state.sheets = sheets;
    state.wallet = wallet;
    state.alerts = alerts;
    state.system = system;
    state.security = security;
    state.sessions = sessions;
    state.audit = audit;
    viewNode.hidden = false;
    loginButton.hidden = true;
    mfaPrompt.hidden = true;
    logoutButton.hidden = false;
    refreshButton.hidden = false;
    statusNode.textContent = "Сессия владельца активна. Все данные получены через защищённый API.";
    updatedNode.textContent = `Обновлено: ${new Date().toLocaleTimeString("ru-RU")}`;
    render();
  } catch (error) {
    statusNode.textContent = error instanceof Error ? error.message : "Не удалось обновить панель.";
  } finally {
    state.busy = false;
    refreshButton.disabled = false;
  }
}

loginButton.addEventListener("click", async () => {
  const initData = window.Telegram?.WebApp?.initData;
  if (!initData) {
    statusNode.textContent = "Откройте панель в Telegram Mini App, чтобы подтвердить личность.";
    return;
  }
  loginButton.disabled = true;
  statusNode.textContent = "Проверка подписи Telegram…";
  try {
    const response = await fetch("/api/v1/auth/telegram", {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ initData, totpCode: mfaInput.value.trim() }),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || "Вход не выполнен.");
    await loadDashboard();
  } catch (error) {
    statusNode.textContent = error instanceof Error ? error.message : "Вход не выполнен.";
  } finally {
    mfaInput.value = "";
    loginButton.disabled = false;
  }
});

logoutButton.addEventListener("click", async () => {
  logoutButton.disabled = true;
  const csrf = document.cookie.split("; ").find((value) => value.startsWith("owner_csrf="))?.slice("owner_csrf=".length) ?? "";
  try {
    const response = await fetch("/api/v1/auth/logout", {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: { "X-CSRF-Token": decodeURIComponent(csrf) },
    });
    if (!response.ok) throw new Error("Не удалось завершить сессию. Повторите вход или обновите страницу.");
    state.overview = null;
    state.bot = null;
    state.metrics = null;
    state.database = null;
    state.sheets = null;
    state.wallet = null;
    state.alerts = null;
    state.system = null;
    state.security = [];
    state.sessions = [];
    state.audit = [];
    viewNode.hidden = true;
    logoutButton.hidden = true;
    refreshButton.hidden = true;
    loginButton.hidden = false;
    mfaPrompt.hidden = false;
    statusNode.textContent = "Сессия завершена.";
    updatedNode.textContent = "Данные ещё не загружены";
  } catch (error) {
    statusNode.textContent = error instanceof Error ? error.message : "Не удалось завершить сессию.";
  } finally {
    logoutButton.disabled = false;
  }
});

refreshButton.addEventListener("click", loadDashboard);
window.Telegram?.WebApp?.ready();
fetchData("/api/v1/auth/me").then(loadDashboard).catch(() => {});
