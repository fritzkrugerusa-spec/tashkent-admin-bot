const telegram = window.Telegram?.WebApp;
const state = { data: null };
const screens = [...document.querySelectorAll("[data-screen]")];
const navigation = document.querySelector(".bottom-nav");
const pageTitle = document.querySelector("[data-page-title]");
const screenTitles = {
  loading: "Проверка доступа", denied: "Доступ ограничен", error: "Ошибка загрузки",
  home: "Главная", stats: "Моя статистика", report: "Отчёт о ситуации",
  staff: "Состав администрации", store: "Магазин", notifications: "Уведомления",
  leadership: "Панель руководства", success: "Операция выполнена",
};

const setText = (selector, value) => { const node = document.querySelector(selector); if (node) node.textContent = value ?? ""; };
const icon = (name, className = "icon") => {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", className);
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `/app/assets/icons.svg#${name}`);
  svg.append(use);
  return svg;
};

function setBusy(button, busy) {
  if (!button) return;
  button.classList.toggle("is-loading", busy);
  button.disabled = busy;
  button.setAttribute("aria-busy", String(busy));
}

function showScreen(name) {
  const update = () => {
    pageTitle.textContent = screenTitles[name] || "TASHKENT Admin Manager";
    screens.forEach((screen) => { screen.hidden = screen.dataset.screen !== name; });
    navigation.hidden = ["loading", "denied", "error", "success"].includes(name);
    document.querySelectorAll("[data-nav]").forEach((button) => {
      const active = button.dataset.nav === name || (name === "leadership" && button.dataset.nav === "home");
      button.classList.toggle("active", active);
      active ? button.setAttribute("aria-current", "page") : button.removeAttribute("aria-current");
    });
    window.scrollTo(0, 0);
  };
  if (document.startViewTransition && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(update); else update();
  safeHaptic("selection");
}

function operationKey(prefix) {
  const random = crypto.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return `${prefix}-${random}`;
}

async function api(path, body) {
  let response;
  try {
    response = await fetch(path, { method: "POST", headers: { Authorization: `tma ${telegram?.initData ?? ""}`, "Content-Type": "application/json" }, body: JSON.stringify(body), cache: "no-store" });
  } catch (_error) {
    throw new Error("Нет связи с сервером. Проверьте интернет и повторите попытку.");
  }
  const result = await response.json().catch(() => ({ error: { message: "Некорректный ответ сервера." } }));
  if (!response.ok) { const error = new Error(result.error?.message || "Сервер временно не смог выполнить действие."); error.status = response.status; throw error; }
  return result.data;
}

function safeHaptic(kind) {
  try {
    if (kind === "success" || kind === "error") telegram?.HapticFeedback?.notificationOccurred?.(kind);
    else telegram?.HapticFeedback?.selectionChanged?.();
  } catch (_error) { /* Старые Telegram-клиенты могут не поддерживать вибрацию. */ }
}

function renderStats(container, admin) {
  container.replaceChildren();
  const rows = [
    ["Игровой ник", admin.nickname], ["Должность", admin.position], ["Уровень прав", admin.adminLevel || "Не указан"],
    ["Дата назначения", admin.appointedAt || "Не указана"], ["Админ-баллы", `${admin.points} АБ`],
    ...(admin.stats || []).map((item) => [item.label, item.value]),
  ];
  rows.forEach(([label, value]) => { const a = document.createElement("span"); a.textContent = label; const b = document.createElement("strong"); b.textContent = value; container.append(a, b); });
}

function renderHome(data) {
  state.data = data;
  const firstName = data.user.telegramName.split(" ")[0] || data.user.displayName;
  const hour = new Date().getHours();
  const phrase = hour < 6 ? "доброй ночи" : hour < 12 ? "доброе утро" : hour < 18 ? "добрый день" : "добрый вечер";
  setText("[data-current-date]", new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", weekday: "long" }).format(new Date()));
  setText("[data-greeting]", `${firstName}, ${phrase}`); setText("[data-display-name]", data.user.displayName);
  setText("[data-position]", `${data.user.position} · ур. ${data.user.adminLevel}`);
  const profileAvatar = document.querySelector("[data-avatar]"); profileAvatar.replaceChildren();
  if (data.user.avatarUrl) { const image = document.createElement("img"); image.src = data.user.avatarUrl; image.alt = ""; image.referrerPolicy = "no-referrer"; profileAvatar.append(image); } else profileAvatar.textContent = data.user.displayName.slice(0, 2).toUpperCase();
  setText("[data-points]", `${new Intl.NumberFormat("ru-RU").format(data.user.points)} АБ`);
  document.querySelector("[data-leadership-action]").hidden = !data.permissions.canViewLeadership;
  const role = document.querySelector("[data-role-label]"); role.textContent = data.permissions.canViewLeadership ? "РУКОВОДСТВО" : `СЕРВЕР ${data.server.number}`; role.classList.toggle("leadership", data.permissions.canViewLeadership);
  renderStats(document.querySelector("[data-stats-list]"), data.statistics);
  setText("[data-stats-subtitle]", `${data.statistics.nickname} · ${data.statistics.position}`);
  renderStaff(); renderStore(); renderLeadership(); renderNotifications();
  const badge = document.querySelector("[data-notification-badge]");
  badge.textContent = data.unreadNotificationCount > 99 ? "99+" : data.unreadNotificationCount;
  badge.hidden = !data.unreadNotificationCount;
  showScreen("home");
}

function staffRow(admin) {
  const row = document.createElement("article"); row.className = "staff-row";
  const avatar = document.createElement("span"); avatar.className = "avatar"; avatar.textContent = admin.nickname.slice(0, 2).toUpperCase();
  const copy = document.createElement("span"); const name = document.createElement("strong"); name.textContent = admin.nickname;
  const position = document.createElement("small"); position.textContent = `${admin.position}${admin.adminLevel ? ` · ур. ${admin.adminLevel}` : ""}`; copy.append(name, position);
  const contact = document.createElement("span"); contact.className = "staff-contact"; contact.textContent = admin.telegramUsername ? `@${admin.telegramUsername}` : "Контакт не указан";
  row.append(avatar, copy, contact); return row;
}

function renderStaff(query = "") {
  const needle = query.trim().toLocaleLowerCase("ru-RU");
  const admins = state.data.staff.filter((item) => `${item.nickname} ${item.position}`.toLocaleLowerCase("ru-RU").includes(needle));
  setText("[data-staff-count]", `${state.data.staff.length} активных сотрудников`);
  const list = document.querySelector("[data-staff-list]"); list.replaceChildren();
  if (!admins.length) { const empty = document.createElement("p"); empty.className = "empty-state"; empty.textContent = "Сотрудник не найден."; list.append(empty); return; }
  list.append(...admins.map(staffRow));
}

function renderStore() {
  setText("[data-store-balance]", `${new Intl.NumberFormat("ru-RU").format(state.data.user.points)} АБ`);
  const list = document.querySelector("[data-product-list]"); list.replaceChildren();
  if (!state.data.products.length) { const empty = document.createElement("p"); empty.className = "empty-state"; empty.textContent = "Сейчас доступных товаров нет."; list.append(empty); return; }
  state.data.products.forEach((product) => {
    const card = document.createElement("article"); card.className = "product-card";
    const heading = document.createElement("div"); heading.className = "product-heading";
    const title = document.createElement("h3"); title.textContent = product.name; heading.append(icon("gift"), title);
    const description = document.createElement("p"); description.textContent = product.description || "Персональная награда сервера 92.";
    const meta = document.createElement("div"); meta.className = "product-meta"; meta.textContent = `${product.price} АБ · ${product.stock == null ? "без ограничений" : `остаток ${product.stock}`}`;
    const button = document.createElement("button"); button.type = "button"; button.className = "primary-button"; const available = state.data.user.points >= product.price;
    button.disabled = !available; button.textContent = available ? `Купить за ${product.price} АБ` : `Не хватает ${product.price - state.data.user.points} АБ`; button.onclick = () => purchase(product, button);
    card.append(heading, description, meta, button); list.append(card);
  });
}

let confirmResolver = null;
function confirmAction(message) {
  const modal = document.querySelector("[data-confirm-modal]");
  setText("[data-confirm-message]", message); modal.hidden = false;
  return new Promise((resolve) => { confirmResolver = resolve; });
}
function closeConfirm(value) { document.querySelector("[data-confirm-modal]").hidden = true; const resolve = confirmResolver; confirmResolver = null; resolve?.(value); }
let toastTimer;
function showToast(message, type = "info") {
  const toast = document.querySelector("[data-toast]"); clearTimeout(toastTimer); toast.textContent = message; toast.className = `toast visible${type === "error" ? " error" : ""}`; toast.hidden = false;
  toastTimer = setTimeout(() => { toast.classList.remove("visible"); setTimeout(() => { toast.hidden = true; }, 240); }, 4200);
}
const alertError = (error) => { safeHaptic("error"); showToast(error?.message || "Не удалось выполнить действие. Повторите попытку.", "error"); };
function showSuccess(title, message, details = []) {
  setText("[data-success-title]", title); setText("[data-success-message]", message);
  const receipt = document.querySelector("[data-success-details]"); receipt.replaceChildren();
  details.forEach(([label, value]) => { const a = document.createElement("span"); a.textContent = label; const b = document.createElement("strong"); b.textContent = value; receipt.append(a, b); });
  receipt.hidden = details.length === 0; showScreen("success");
}

async function purchase(product, button) {
  if (!(await confirmAction(`Купить «${product.name}» за ${product.price} АБ?`))) return;
  setBusy(button, true);
  try { const result = await api("/api/miniapp/purchases", { productId: product.id, operationKey: operationKey("purchase") }); await bootstrap(false); safeHaptic("success"); showSuccess("Покупка оформлена", "Заявка передана руководству. Статус появится в уведомлениях.", [["Товар", result.productName], ["Списано", `${result.spent} АБ`], ["Новый баланс", `${result.balance} АБ`], ["Статус", "Ожидает выдачи"]]); }
  catch (error) { alertError(error); }
  finally { setBusy(button, false); }
}

function renderLeadership() {
  const data = state.data; const positionTab = document.querySelector("[data-position-tab]"); positionTab.textContent = data.permissions.canChangePosition ? "Должность" : "Должность · 🔒";
  document.querySelector("[data-position-locked]").hidden = data.permissions.canChangePosition;
  document.querySelector("[data-position-form]").hidden = !data.permissions.canChangePosition;
  const picker = document.querySelector("[data-review-picker]"); const search = document.querySelector("[data-review-search]");
  let selectedId = data.staff[0]?.id;
  const paintPicker = () => {
    const needle = search.value.trim().toLocaleLowerCase("ru-RU"); picker.replaceChildren();
    data.staff.filter((admin) => `${admin.nickname} ${admin.position}`.toLocaleLowerCase("ru-RU").includes(needle)).forEach((admin) => {
      const button = document.createElement("button"); button.type = "button"; button.className = `admin-choice${admin.id === selectedId ? " active" : ""}`;
      const avatar = document.createElement("span"); avatar.className = "avatar"; avatar.textContent = admin.nickname.slice(0, 2).toUpperCase();
      const name = document.createElement("span"); name.textContent = admin.nickname; button.append(avatar, name);
      button.onclick = () => { selectedId = admin.id; renderStats(document.querySelector("[data-review-stats]"), admin); paintPicker(); };
      picker.append(button);
    });
  };
  search.oninput = paintPicker; paintPicker();
  renderStats(document.querySelector("[data-review-stats]"), data.staff.find((item) => item.id === selectedId) || data.statistics);
  const staff = document.querySelector("[data-position-staff]"); staff.replaceChildren();
  data.staff.filter((item) => item.id !== data.statistics.id).forEach((admin) => { const option = document.createElement("option"); option.value = admin.id; option.textContent = `${admin.nickname} · ${admin.position}`; staff.append(option); });
  const positions = document.querySelector("[data-position-list]"); positions.replaceChildren();
  data.staffPositions.forEach((position) => { const option = document.createElement("option"); option.value = position; option.textContent = position; positions.append(option); });
}

function notificationIcon(kind) {
  if (kind === "broadcast") return "megaphone";
  if (kind.startsWith("purchase")) return "shopping-bag";
  if (kind === "position") return "user-cog";
  return kind === "report_approved" ? "circle-check" : "clipboard";
}

function renderNotifications() {
  const list = document.querySelector("[data-notification-list]"); list.replaceChildren();
  if (!state.data.notifications.length) { const empty = document.createElement("p"); empty.className = "empty-state"; empty.textContent = "Новых уведомлений пока нет."; list.append(empty); return; }
  state.data.notifications.forEach((item) => {
    const card = document.createElement("article"); card.className = `notification-card${item.isRead ? "" : " unread"}`;
    const mark = document.createElement("span"); mark.className = "notification-icon"; mark.append(icon(notificationIcon(item.kind)));
    const copy = document.createElement("div"); copy.className = "notification-copy";
    const title = document.createElement("strong"); title.textContent = item.title; const message = document.createElement("p"); message.textContent = item.message;
    const time = document.createElement("time"); time.textContent = item.createdAt?.replace("T", " ").slice(0, 16) || "Недавно"; copy.append(title, message, time); card.append(mark, copy);
    if (!item.isRead) { const button = document.createElement("button"); button.type = "button"; button.textContent = item.kind === "broadcast" ? "Ознакомлен" : "Прочитано"; button.onclick = () => readNotification(item, button); card.append(button); }
    list.append(card);
  });
}

async function readNotification(item, button) {
  setBusy(button, true);
  try { await api(`/api/miniapp/notifications/${item.id}/read`, {}); item.isRead = true; state.data.unreadNotificationCount = Math.max(0, state.data.unreadNotificationCount - 1); renderNotifications(); const badge = document.querySelector("[data-notification-badge]"); badge.textContent = state.data.unreadNotificationCount; badge.hidden = !state.data.unreadNotificationCount; safeHaptic("success"); }
  catch (error) { alertError(error); setBusy(button, false); }
}

async function bootstrap(showLoading = true) {
  if (showLoading) showScreen("loading");
  try { renderHome(await api("/api/miniapp/bootstrap", {})); }
  catch (error) { if (error.status === 403) { const user = telegram?.initDataUnsafe?.user; setText("[data-denied-user]", user?.username ? `@${user.username}` : user ? `ID ${user.id}` : "Не определён"); showScreen("denied"); } else { setText("[data-error-message]", error.message); showScreen("error"); } }
}

document.querySelector("[data-report-form]").onsubmit = async (event) => {
  event.preventDefault(); const formElement = event.currentTarget; const button = formElement.querySelector("[type=submit]"); const form = new FormData(formElement); const payload = Object.fromEntries([...form].map(([key, value]) => [key, Number(value)])); setBusy(button, true);
  try { const result = await api("/api/miniapp/reports", payload); formElement.reset(); safeHaptic("success"); showSuccess("Отчёт отправлен", "Руководство получило данные. Следующий отчёт можно отправить через 30 минут.", [["Номер операции", `№${result.reportId}`], ["Статус", "На проверке"], ["Администраторов", String(payload.adminsOnline)], ["Хелперов / лидеров", `${payload.helpersOnline} / ${payload.leadersOnline}`]]); } catch (error) { alertError(error); } finally { setBusy(button, false); }
};
document.querySelector("[data-broadcast-form]").onsubmit = async (event) => {
  event.preventDefault(); const formElement = event.currentTarget; const message = new FormData(formElement).get("message"); if (!(await confirmAction("Отправить вызов всему активному составу?"))) return;
  const button = formElement.querySelector("[type=submit]"); setBusy(button, true);
  try { const result = await api("/api/miniapp/leadership/broadcasts", { message, operationKey: operationKey("broadcast") }); formElement.reset(); safeHaptic("success"); showSuccess("Вызов опубликован", "Сотрудники увидят его в центре уведомлений Mini App — без сообщений в личный чат.", [["Номер вызова", `№${result.broadcastId}`], ["Получателей", String(result.recipientCount)], ["Доставлено", String(result.successCount)], ["Ошибок", String(result.failedCount)]]); } catch (error) { alertError(error); } finally { setBusy(button, false); }
};
document.querySelector("[data-position-form]").onsubmit = async (event) => {
  event.preventDefault(); const payload = Object.fromEntries(new FormData(event.currentTarget)); payload.staffId = Number(payload.staffId); payload.operationKey = operationKey("position"); if (!(await confirmAction("Сохранить новую должность сотрудника?"))) return;
  const button = event.currentTarget.querySelector("[type=submit]"); setBusy(button, true);
  try { const result = await api("/api/miniapp/leadership/positions", payload); await bootstrap(false); safeHaptic("success"); showSuccess("Должность изменена", "Назначение сохранено в Google Таблице и журнале действий.", [["Сотрудник", result.nickname], ["Было", result.oldPosition], ["Стало", result.newPosition], ["Уведомление", "Добавлено в Mini App"]]); } catch (error) { alertError(error); } finally { setBusy(button, false); }
};

document.querySelectorAll("[data-nav]").forEach((button) => button.onclick = () => showScreen(button.dataset.nav));
document.querySelectorAll("[data-back]").forEach((button) => button.onclick = () => showScreen("home"));
document.querySelectorAll("[data-action]").forEach((button) => button.onclick = () => showScreen(button.dataset.action));
document.querySelectorAll("[data-retry]").forEach((button) => button.onclick = () => bootstrap());
document.querySelector("[data-success-home]").onclick = () => showScreen("home");
document.querySelector("[data-staff-search]").oninput = (event) => renderStaff(event.target.value);
document.querySelector("[data-close]").onclick = () => telegram?.close();
document.querySelector("[data-contact]").onclick = () => telegram?.showAlert?.("Обратитесь к руководству сервера 92 и сообщите свой Telegram ID.");
document.querySelector("[data-notifications-open]").onclick = () => showScreen("notifications");
document.querySelector("[data-confirm-cancel]").onclick = () => closeConfirm(false);
document.querySelector("[data-confirm-ok]").onclick = () => closeConfirm(true);
document.querySelector("[data-confirm-modal]").onclick = (event) => { if (event.target === event.currentTarget) closeConfirm(false); };
document.querySelectorAll("[data-management-tab]").forEach((tab) => tab.onclick = () => {
  document.querySelectorAll("[data-management-tab]").forEach((item) => item.classList.toggle("active", item === tab));
  document.querySelectorAll("[data-management-panel]").forEach((panel) => { panel.hidden = panel.dataset.managementPanel !== tab.dataset.managementTab; });
});

telegram?.ready(); telegram?.expand();
if (telegram?.isVersionAtLeast?.("6.1")) { telegram.setHeaderColor("bg_color"); telegram.setBackgroundColor("bg_color"); }
bootstrap();
