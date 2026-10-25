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
const menuButton = document.querySelector("[data-mobile-menu]");
const drawerBackdrop = document.querySelector("[data-drawer-backdrop]");
const mainNode = document.querySelector("#owner-main");
const iconSprite = "/owner/assets/owner-icons.svg";
const numberFormat = new Intl.NumberFormat("ru-RU");
const dateTimeFormat = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });
const timeFormat = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });

const sections = [
  ["overview", "Обзор", "overview"],
  ["bot", "Bot Analytics", "bot"],
  ["api", "API Monitoring", "api"],
  ["security", "Security Center", "security"],
  ["database", "Database", "database"],
  ["sheets", "Google Sheets", "sheets"],
  ["wallet", "Balance Integrity", "wallet"],
  ["alerts", "Alerts", "alerts"],
  ["audit", "Audit Logs", "audit"],
  ["settings", "Settings", "settings"],
];

const state = {
  active: sections.some(([id]) => id === location.hash.slice(1)) ? location.hash.slice(1) : "overview",
  overview: null, bot: null, metrics: null, database: null, sheets: null,
  wallet: null, alerts: null, system: null, security: [], sessions: [], audit: [], busy: false,
};

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = String(content);
  return node;
}

function svgIcon(name, className = "icon") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  svg.classList.add(...className.split(" ").filter(Boolean));
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", `${iconSprite}#${name}`);
  svg.append(use);
  return svg;
}

function formatValue(value) {
  return typeof value === "number" ? numberFormat.format(value) : value ?? "DATA UNAVAILABLE";
}

function formatDate(value) {
  if (!value) return "DATA UNAVAILABLE";
  const numeric = Number(value);
  const date = Number.isFinite(numeric) ? new Date(numeric * 1000) : new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : dateTimeFormat.format(date);
}

function parseTimestamp(value) {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? new Date(numeric * 1000) : new Date(value);
}

function setStatus(message, isError = false) {
  statusNode.textContent = message;
  statusNode.setAttribute("role", isError ? "alert" : "status");
}

function sectionIntro(title, description) {
  const wrapper = element("header", "section-intro");
  const copy = element("div");
  copy.append(element("h2", "", title), element("p", "", description));
  wrapper.append(copy);
  return wrapper;
}

function card(title, value, detail, tone = "neutral") {
  const node = element("article", `metric-card ${tone}`);
  node.append(
    element("span", "metric-label", title),
    element("strong", "metric-value", formatValue(value)),
    element("span", "metric-detail", detail),
  );
  return node;
}

function panel(title, caption) {
  const node = element("section", "panel-card");
  node.append(element("h3", "", title));
  if (caption) node.append(element("p", "panel-caption", caption));
  return node;
}

function pill(label, available) {
  const node = element("span", `pill ${available ? "is-up" : "is-unknown"}`);
  const dot = element("span", "status-dot");
  dot.setAttribute("aria-hidden", "true");
  node.append(dot, document.createTextNode(label));
  return node;
}

function dataList(entries) {
  const list = element("dl", "data-list");
  for (const [label, value] of entries) {
    const row = element("div", "data-row");
    row.append(element("dt", "", label), element("dd", "", formatValue(value)));
    list.append(row);
  }
  return list;
}

function chartCard(title, caption) {
  const node = element("section", "chart-card");
  node.append(element("h3", "", title), element("p", "chart-caption", caption));
  return node;
}

function emptyState(message) {
  return element("div", "empty-state", message);
}

function renderBarChart(title, values) {
  const entries = values.filter(([, value]) => Number.isFinite(Number(value)));
  const cardNode = chartCard(title, "Фактические агрегаты текущей среды");
  if (!entries.length) {
    cardNode.append(emptyState("Для графика пока нет измеренных данных."));
    return cardNode;
  }
  const width = 620;
  const rowHeight = 46;
  const height = Math.max(130, entries.length * rowHeight + 28);
  const max = Math.max(1, ...entries.map(([, value]) => Number(value)));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("chart-svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", title);
  entries.forEach(([label, rawValue], index) => {
    const value = Number(rawValue);
    const y = 18 + index * rowHeight;
    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", "0"); text.setAttribute("y", String(y + 12)); text.setAttribute("class", "chart-label");
    text.textContent = label;
    const track = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    track.setAttribute("x", "150"); track.setAttribute("y", String(y)); track.setAttribute("width", "390"); track.setAttribute("height", "14"); track.setAttribute("rx", "7"); track.setAttribute("fill", "#302e29");
    const bar = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    bar.setAttribute("x", "150"); bar.setAttribute("y", String(y)); bar.setAttribute("width", String((value / max) * 390)); bar.setAttribute("height", "14"); bar.setAttribute("rx", "7"); bar.setAttribute("class", index === entries.length - 1 ? "chart-bar-green" : "chart-bar");
    const valueText = document.createElementNS("http://www.w3.org/2000/svg", "text");
    valueText.setAttribute("x", "610"); valueText.setAttribute("y", String(y + 12)); valueText.setAttribute("text-anchor", "end"); valueText.setAttribute("class", "chart-value");
    valueText.textContent = numberFormat.format(value);
    svg.append(text, track, bar, valueText);
  });
  const wrap = element("div", "chart-wrap");
  wrap.append(svg);
  cardNode.append(wrap, accessibleChartTable(entries));
  return cardNode;
}

function accessibleChartTable(entries) {
  const table = element("table", "chart-table");
  const caption = element("caption", "visually-hidden", "Табличное представление графика");
  const head = element("thead");
  const headRow = element("tr");
  const metricHead = element("th", "", "Метрика"); metricHead.scope = "col";
  const valueHead = element("th", "", "Значение"); valueHead.scope = "col";
  headRow.append(metricHead, valueHead); head.append(headRow);
  const body = element("tbody");
  for (const [label, value] of entries) {
    const row = element("tr");
    row.append(element("td", "", label), element("td", "", formatValue(value)));
    body.append(row);
  }
  table.append(caption, head, body);
  return table;
}

function renderTimeSeriesChart(series = []) {
  const cardNode = chartCard("API traffic · последние 60 минут", "Реальные 5-минутные интервалы из памяти текущего процесса");
  if (!series.length) {
    cardNode.append(emptyState("Временной ряд ещё не сформирован."));
    return cardNode;
  }
  const width = 760, height = 280, left = 34, right = 16, top = 20, bottom = 42;
  const plotWidth = width - left - right, plotHeight = height - top - bottom;
  const max = Math.max(1, ...series.flatMap((item) => [Number(item.requests) || 0, Number(item.errors) || 0]));
  const x = (index) => left + (index / Math.max(1, series.length - 1)) * plotWidth;
  const y = (value) => top + plotHeight - (Number(value) / max) * plotHeight;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("chart-svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Запросы и ошибки API за последние 60 минут");
  for (let step = 0; step <= 4; step += 1) {
    const value = Math.round((max * step) / 4);
    const gridY = y(value);
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", String(left)); line.setAttribute("x2", String(width - right)); line.setAttribute("y1", String(gridY)); line.setAttribute("y2", String(gridY)); line.setAttribute("class", "chart-grid-line");
    const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
    label.setAttribute("x", String(left - 8)); label.setAttribute("y", String(gridY + 3)); label.setAttribute("text-anchor", "end"); label.setAttribute("class", "chart-axis-label"); label.textContent = String(value);
    svg.append(line, label);
  }
  const makePath = (key, className) => {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", series.map((item, index) => `${index ? "L" : "M"}${x(index)} ${y(item[key] || 0)}`).join(" "));
    path.setAttribute("class", className);
    return path;
  };
  svg.append(makePath("requests", "chart-line"), makePath("errors", "chart-line chart-line-errors"));
  series.forEach((item, index) => {
    if (index % 2 === 0 || index === series.length - 1) {
      const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      label.setAttribute("x", String(x(index))); label.setAttribute("y", String(height - 14)); label.setAttribute("text-anchor", "middle"); label.setAttribute("class", "chart-axis-label");
      label.textContent = timeFormat.format(parseTimestamp(item.started_at));
      svg.append(label);
    }
  });
  const wrap = element("div", "chart-wrap"); wrap.append(svg);
  const legend = element("div", "chart-legend");
  for (const [label, className] of [["Запросы", "legend-swatch"], ["Ошибки", "legend-swatch error"]]) {
    const item = element("span", "legend-item"); item.append(element("span", className), document.createTextNode(label)); legend.append(item);
  }
  const totals = [["Запросы", series.reduce((sum, item) => sum + Number(item.requests || 0), 0)], ["Ошибки", series.reduce((sum, item) => sum + Number(item.errors || 0), 0)]];
  cardNode.append(wrap, legend, accessibleChartTable(totals));
  return cardNode;
}

function buildNavigation() {
  navNode.replaceChildren();
  for (const [id, title, icon] of sections) {
    const link = element("a", `nav-item${id === state.active ? " active" : ""}`);
    link.href = `#${id}`;
    link.dataset.section = id;
    if (id === state.active) link.setAttribute("aria-current", "page");
    link.append(svgIcon(icon, "nav-icon"), element("span", "nav-label", title));
    link.addEventListener("click", () => closeDrawer());
    navNode.append(link);
  }
}

function renderOverview() {
  const data = state.overview;
  const db = data?.database;
  const grid = element("div", "metrics-grid");
  grid.append(
    card("DATABASE", db?.status === "AVAILABLE" ? "Connected" : "Unavailable", "SQLite health probe", db?.status === "AVAILABLE" ? "good" : "danger"),
    card("REPORTS", db?.reports, "Всего записей в локальной БД"),
    card("PURCHASES", db?.purchases, "Всего операций в локальной БД"),
    card("API REQUESTS", state.metrics?.sampled_requests, "Ограниченная часовая выборка"),
  );
  const servicePanel = panel("Состояние источников", "Только измеренные статусы — без фиктивных значений");
  const entries = [["Telegram Bot", data?.bot?.status], ["Mini App", data?.mini_app?.status], ["Google Sheets", data?.sheets?.status], ["Render metrics", data?.render?.status], ["Wallet reconciliation", data?.wallet_integrity?.status]];
  const list = element("div", "data-list");
  for (const [label, value] of entries) {
    const row = element("div", "data-row");
    row.append(element("span", "row-label", label), pill(value === "AVAILABLE" ? "AVAILABLE" : "DATA UNAVAILABLE", value === "AVAILABLE"));
    list.append(row);
  }
  servicePanel.append(list);
  const charts = element("div", "chart-grid chart-grid-wide");
  charts.append(renderTimeSeriesChart(state.metrics?.time_series), renderBarChart("Состав локальной базы", [["Отчёты", db?.reports], ["Покупки", db?.purchases], ["Транзакции", db?.wallet_transactions], ["Outbox", db?.outbox_jobs]]));
  viewNode.append(sectionIntro("Операционная картина", "Состояние ключевых компонентов, реальные запросы API и локальные данные."), grid, charts, servicePanel);
}

function renderApi() {
  const metrics = state.metrics;
  const grid = element("div", "metrics-grid");
  grid.append(
    card("REQUESTS / HOUR", metrics?.sampled_requests, "Ограниченная выборка процесса"),
    card("AVG LATENCY", metrics?.average_latency_ms == null ? null : `${metrics.average_latency_ms} ms`, "Средняя обработка API"),
    card("P95 LATENCY", metrics?.p95_latency_ms == null ? null : `${metrics.p95_latency_ms} ms`, "95-й процентиль"),
    card("4xx RESPONSES", metrics?.status_groups?.["4xx"], "Клиентские ошибки", Number(metrics?.status_groups?.["4xx"]) > 0 ? "warn" : "good"),
  );
  const charts = element("div", "chart-grid chart-grid-wide");
  charts.append(renderTimeSeriesChart(metrics?.time_series), renderBarChart("Группы HTTP-ответов", Object.entries(metrics?.status_groups ?? {})));
  viewNode.append(sectionIntro("API Monitoring", metrics?.scope ?? "Телеметрия защищённого REST API."), grid, charts);
}

function renderBot() {
  const data = state.bot;
  const grid = element("div", "metrics-grid");
  grid.append(card("STATUS", data?.status, "Runtime telemetry", data?.status === "AVAILABLE" ? "good" : "warn"), card("UPDATES", data?.updates_total, "Обработанные updates"), card("COMMANDS", data?.commands_total, "Команды"), card("HANDLER ERRORS", data?.handler_errors_total, "Ошибки обработчиков", Number(data?.handler_errors_total) > 0 ? "danger" : "good"));
  viewNode.append(sectionIntro("Bot Analytics", "Измеренные счётчики процесса Telegram-бота."), grid, renderBarChart("События Telegram-бота", [["Updates", data?.updates_total], ["Commands", data?.commands_total], ["Errors", data?.handler_errors_total]]));
}

function renderDatabase() {
  const data = state.database;
  const grid = element("div", "metrics-grid");
  grid.append(card("DATABASE", data?.status, "Health probe", data?.status === "AVAILABLE" ? "good" : "danger"), card("PROBE LATENCY", data?.probe_latency_ms == null ? null : `${data.probe_latency_ms} ms`, "Локальный запрос агрегатов"), card("MIGRATIONS", data?.migration_status, "Статус схемы"), card("BACKUP / RESTORE", data?.backup_status, "Последняя подтверждённая проверка"));
  viewNode.append(sectionIntro("Database", "Целостность и фактические счётчики локального хранилища."), grid, renderBarChart("Таблицы и очереди", Object.entries(data?.counts ?? {})));
}

function renderSheets() {
  const data = state.sheets;
  const grid = element("div", "metrics-grid");
  grid.append(card("STATUS", data?.status, "Последний измеренный результат", data?.status === "AVAILABLE" ? "good" : "warn"), card("REQUESTS", data?.requests_total, "Внешние чтения процесса"), card("ERRORS", data?.errors_total, "Ошибки процесса", Number(data?.errors_total) > 0 ? "danger" : "good"), card("LATENCY", data?.last_latency_ms == null ? null : `${data.last_latency_ms} ms`, "Последняя операция"));
  const info = panel("Integration telemetry", "Секреты и содержимое таблиц не раскрываются");
  info.append(dataList([["Last success", formatDate(data?.last_success_at)], ["Last error", formatDate(data?.last_error_at)], ["Error type", data?.last_error_type], ["Quota", data?.quota], ["Pending operations", data?.pending_operations], ["Conflicts", data?.conflicts]]));
  const charts = element("div", "chart-grid");
  charts.append(renderBarChart("Запросы и ошибки", [["Requests", data?.requests_total], ["Errors", data?.errors_total]]), info);
  viewNode.append(sectionIntro("Google Sheets", "Наблюдаемость синхронизации без показа чувствительных данных."), grid, charts);
}

async function postOwnerAction(path, payload) {
  const csrf = document.cookie.split("; ").find((value) => value.startsWith("owner_csrf="))?.slice("owner_csrf=".length) ?? "";
  const response = await fetch(path, { method: "POST", credentials: "same-origin", cache: "no-store", headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": decodeURIComponent(csrf) }, body: JSON.stringify(payload) });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error?.message || "Защищённое действие не выполнено.");
  return body.data;
}

function actionControl(description, buttonLabel, action) {
  const node = element("section", "panel-card action-panel");
  const copy = element("div"); copy.append(element("h3", "", "Подтверждение MFA"), element("p", "", description));
  const input = element("input", "mfa-input");
  input.type = "text"; input.inputMode = "numeric"; input.autocomplete = "one-time-code"; input.maxLength = 6; input.pattern = "[0-9]{6}"; input.spellcheck = false; input.setAttribute("aria-label", "Новый шестизначный код MFA для защищённого действия");
  const button = element("button", "button-primary", buttonLabel); button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try { await action(input.value.trim()); input.value = ""; setStatus("Защищённое действие выполнено и записано в аудит."); await loadDashboard(); }
    catch (error) { setStatus(error instanceof Error ? error.message : "Защищённое действие не выполнено.", true); }
    finally { button.disabled = false; }
  });
  node.append(copy, input, button);
  return node;
}

function renderWallet() {
  const data = state.wallet, purchases = data?.purchases;
  const grid = element("div", "metrics-grid");
  grid.append(card("INTEGRITY", data?.status, "Локальный SQLite ledger", data?.status === "AVAILABLE" ? "good" : "warn"), card("PENDING", purchases?.pending, "Покупки ожидают обработки"), card("RECONCILIATION", purchases?.requires_reconciliation, "Требуют ручной сверки", Number(purchases?.requires_reconciliation) > 0 ? "warn" : "good"), card("MISMATCHES", data?.ledger_mismatches, "Покупка ↔ транзакция", Number(data?.ledger_mismatches) > 0 ? "danger" : "good"));
  const chart = renderBarChart("Состояния покупок", [["Total", purchases?.total], ["Pending", purchases?.pending], ["Fulfilled", purchases?.fulfilled], ["Failed", purchases?.failed], ["Reconciliation", purchases?.requires_reconciliation]]);
  const info = panel("Финансовые агрегаты", data?.scope);
  info.append(dataList([["Wallets", data?.wallets?.count], ["Balance points total", data?.wallets?.balance_points_total], ["Outbox pending", data?.outbox?.pending], ["Outbox failed", data?.outbox?.failed]]));
  const charts = element("div", "chart-grid"); charts.append(chart, info);
  viewNode.append(sectionIntro("Balance Integrity", "Read-only сверка покупок, транзакций и фоновой очереди."), grid, charts, actionControl("Сверка выполняется только в dry-run и не меняет балансы.", "Запустить dry-run", (totpCode) => postOwnerAction("/api/v1/owner/reconciliation/run", { mode: "dry_run", totpCode })));
}

function renderAlerts() {
  const data = state.alerts;
  const node = panel(`Operational alerts · ${data?.status ?? "DATA UNAVAILABLE"}`, data?.scope);
  if (!data?.items?.length) node.append(emptyState("Активных локальных предупреждений нет."));
  const list = element("div", "event-list");
  for (const alert of data?.items ?? []) {
    const item = element("article", "event-item");
    const head = element("div", "event-head"); head.append(element("strong", "event-title", alert.code), pill(String(alert.severity), alert.severity !== "CRITICAL"));
    item.append(head, element("div", "event-detail", `Количество: ${formatValue(alert.count)} · источник: ${alert.source}`)); list.append(item);
  }
  node.append(list);
  viewNode.append(sectionIntro("Alerts", "Операционные сигналы, выведенные из доступной телеметрии."), node);
  const firstCode = data?.items?.[0]?.code;
  if (firstCode) viewNode.append(actionControl(`Подтвердить предупреждение ${firstCode}; событие будет сохранено в аудит.`, "Подтвердить alert", (totpCode) => postOwnerAction("/api/v1/owner/alerts/acknowledge", { code: firstCode, totpCode })));
}

function renderEventList(title, events, emptyMessage) {
  const node = panel(title, "Секреты и идентификаторы сессий не раскрываются");
  if (!events?.length) node.append(emptyState(emptyMessage));
  const list = element("div", "event-list");
  for (const event of events ?? []) {
    const item = element("article", "event-item");
    const head = element("div", "event-head"); head.append(element("strong", "event-title", event.type), pill(String(event.severity), event.severity !== "CRITICAL"));
    item.append(head, element("div", "event-detail", `Результат: ${event.result} · actor: ${event.actor_id ?? "не определён"} · request: ${event.request_id}`), element("time", "event-meta", formatDate(event.created_at)));
    list.append(item);
  }
  node.append(list); viewNode.append(node);
}

function renderSecurity() {
  viewNode.append(sectionIntro("Security Center", "Активные Owner-сессии и последние события безопасности."));
  const sessionsPanel = panel("Активные Owner-сессии", "Токены и их хеши не выводятся");
  if (!state.sessions.length) sessionsPanel.append(emptyState("Активных сессий нет."));
  else sessionsPanel.append(dataList(state.sessions.map((session) => [`Telegram ID ${session.telegram_id} · ${formatDate(session.created_at)}`, `до ${formatDate(session.expires_at)}`])));
  viewNode.append(sessionsPanel, actionControl("Отзывает все другие активные Owner-сессии, сохраняя текущую.", "Отозвать другие сессии", (totpCode) => postOwnerAction("/api/v1/owner/sessions/revoke", { scope: "others", totpCode })));
  renderEventList("События безопасности", state.security, "Событий безопасности пока нет.");
}

function renderSettings() {
  const data = state.system;
  const node = panel("Функции текущего процесса", "Состояние feature flags без возможности изменения конфигурации");
  const list = element("div", "data-list");
  for (const [name, enabled] of Object.entries(data?.features ?? {})) {
    const row = element("div", "data-row"); row.append(element("span", "row-label", name), pill(enabled ? "ENABLED" : "DISABLED", enabled)); list.append(row);
  }
  node.append(list, dataList([["Uptime", data?.process_uptime_seconds == null ? null : `${data.process_uptime_seconds} sec`], ["Render", data?.render?.status]]));
  viewNode.append(sectionIntro("Settings", "Read-only конфигурация и состояние текущего процесса."), node);
}

function showSkeleton() {
  viewNode.hidden = false;
  viewNode.replaceChildren(sectionIntro("Загрузка данных", "Получаем защищённые агрегаты через REST API."));
  const grid = element("div", "metrics-grid");
  for (let index = 0; index < 4; index += 1) grid.append(element("div", "metric-card skeleton"));
  viewNode.append(grid);
}

function render() {
  const section = sections.find(([id]) => id === state.active) ?? sections[0];
  headingNode.textContent = section[1]; buildNavigation(); viewNode.replaceChildren();
  if (state.active === "overview") renderOverview();
  else if (state.active === "bot") renderBot();
  else if (state.active === "api") renderApi();
  else if (state.active === "database") renderDatabase();
  else if (state.active === "sheets") renderSheets();
  else if (state.active === "wallet") renderWallet();
  else if (state.active === "alerts") renderAlerts();
  else if (state.active === "security") renderSecurity();
  else if (state.active === "audit") { viewNode.append(sectionIntro("Audit Logs", "Неизменяемая лента действий владельца.")); renderEventList("Последние события", state.audit, "Аудит-событий пока нет."); }
  else renderSettings();
}

function closeDrawer() { document.body.classList.remove("drawer-open"); menuButton.setAttribute("aria-expanded", "false"); menuButton.setAttribute("aria-label", "Открыть меню"); drawerBackdrop.hidden = true; }
function openDrawer() { document.body.classList.add("drawer-open"); menuButton.setAttribute("aria-expanded", "true"); menuButton.setAttribute("aria-label", "Закрыть меню"); drawerBackdrop.hidden = false; }
function changeSection() {
  const id = location.hash.slice(1);
  if (!sections.some(([sectionId]) => sectionId === id)) return;
  state.active = id; render(); closeDrawer(); mainNode.focus({ preventScroll: true });
}

async function fetchData(path) {
  const response = await fetch(path, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" } });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error?.message || "Не удалось загрузить данные.");
  return body.data;
}

async function loadDashboard() {
  if (state.busy) return;
  state.busy = true; setStatus("Загрузка защищённых данных…"); refreshButton.disabled = true; showSkeleton();
  try {
    const [overview, bot, metrics, database, sheets, wallet, alerts, system, security, sessions, audit] = await Promise.all([
      fetchData("/api/v1/owner/overview"), fetchData("/api/v1/owner/bot/statistics"), fetchData("/api/v1/owner/api/metrics"), fetchData("/api/v1/owner/database/status"), fetchData("/api/v1/owner/sheets/status"), fetchData("/api/v1/owner/wallet/integrity"), fetchData("/api/v1/owner/alerts"), fetchData("/api/v1/owner/system/status"), fetchData("/api/v1/owner/security/events?page=1&page_size=50"), fetchData("/api/v1/owner/security/sessions?page=1&page_size=50"), fetchData("/api/v1/owner/audit?page=1&page_size=50"),
    ]);
    Object.assign(state, { overview, bot, metrics, database, sheets, wallet, alerts, system, security, sessions, audit });
    loginButton.hidden = true; mfaPrompt.hidden = true; logoutButton.hidden = false; refreshButton.hidden = false;
    setStatus("Сессия владельца активна. Данные получены через защищённый REST API.");
    updatedNode.textContent = `Обновлено: ${timeFormat.format(new Date())}`; render();
  } catch (error) {
    viewNode.hidden = true; loginButton.hidden = false; mfaPrompt.hidden = false;
    setStatus(error instanceof Error ? error.message : "Не удалось обновить панель.", true);
  } finally { state.busy = false; refreshButton.disabled = false; }
}

loginButton.addEventListener("click", async () => {
  const initData = window.Telegram?.WebApp?.initData;
  if (!initData) { setStatus("Откройте панель в Telegram Mini App, чтобы подтвердить личность.", true); return; }
  loginButton.disabled = true; setStatus("Проверка подписи Telegram…");
  try {
    const response = await fetch("/api/v1/auth/telegram", { method: "POST", credentials: "same-origin", cache: "no-store", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify({ initData, totpCode: mfaInput.value.trim() }) });
    const body = await response.json(); if (!response.ok) throw new Error(body.error?.message || "Вход не выполнен."); await loadDashboard();
  } catch (error) { setStatus(error instanceof Error ? error.message : "Вход не выполнен.", true); }
  finally { mfaInput.value = ""; loginButton.disabled = false; }
});

logoutButton.addEventListener("click", async () => {
  logoutButton.disabled = true;
  const csrf = document.cookie.split("; ").find((value) => value.startsWith("owner_csrf="))?.slice("owner_csrf=".length) ?? "";
  try {
    const response = await fetch("/api/v1/auth/logout", { method: "POST", credentials: "same-origin", cache: "no-store", headers: { "X-CSRF-Token": decodeURIComponent(csrf) } });
    if (!response.ok) throw new Error("Не удалось завершить сессию. Повторите вход или обновите страницу.");
    Object.assign(state, { overview: null, bot: null, metrics: null, database: null, sheets: null, wallet: null, alerts: null, system: null, security: [], sessions: [], audit: [] });
    viewNode.hidden = true; logoutButton.hidden = true; refreshButton.hidden = true; loginButton.hidden = false; mfaPrompt.hidden = false;
    setStatus("Сессия завершена."); updatedNode.textContent = "Данные ещё не загружены";
  } catch (error) { setStatus(error instanceof Error ? error.message : "Не удалось завершить сессию.", true); }
  finally { logoutButton.disabled = false; }
});

menuButton.addEventListener("click", () => document.body.classList.contains("drawer-open") ? closeDrawer() : openDrawer());
drawerBackdrop.addEventListener("click", closeDrawer);
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeDrawer(); });
window.addEventListener("hashchange", changeSection);
refreshButton.addEventListener("click", loadDashboard);
window.Telegram?.WebApp?.ready();
window.Telegram?.WebApp?.expand();
buildNavigation();
fetchData("/api/v1/auth/me").then(loadDashboard).catch(() => {});
