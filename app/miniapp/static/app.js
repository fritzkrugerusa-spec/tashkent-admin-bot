const telegram = window.Telegram?.WebApp;
const store = { profile: null, permissions: null, summary: null, server: null };
const screens = [...document.querySelectorAll("[data-screen]")];
const navigation = document.querySelector(".bottom-nav");
const pageTitle = document.querySelector("[data-page-title]");
const roleLabel = document.querySelector("[data-role-label]");

function setText(selector, value) {
  const element = document.querySelector(selector);
  if (element) element.textContent = value ?? "";
}

function showScreen(name) {
  for (const screen of screens) screen.hidden = screen.dataset.screen !== name;
  navigation.hidden = name !== "home";
}

function telegramIdentityLabel() {
  const user = telegram?.initDataUnsafe?.user;
  if (!user) return "Не определён";
  return user.username ? `@${user.username}` : `ID ${user.id}`;
}

function formatDate() {
  return new Intl.DateTimeFormat("ru-RU", {
    day: "numeric", month: "long", weekday: "long",
  }).format(new Date());
}

function greeting(name) {
  const hour = new Date().getHours();
  const phrase = hour < 6 ? "доброй ночи" : hour < 12 ? "доброе утро" : hour < 18 ? "добрый день" : "добрый вечер";
  return `${name}, ${phrase}`;
}

function metricCard(label, value) {
  const card = document.createElement("article");
  card.className = "metric";
  const caption = document.createElement("span");
  caption.textContent = label;
  const amount = document.createElement("strong");
  amount.textContent = value ?? "—";
  const detail = document.createElement("small");
  detail.textContent = value == null ? "Нет данных" : "Актуальные данные";
  card.append(caption, amount, detail);
  return card;
}

function renderHome(data) {
  store.profile = data.user;
  store.permissions = data.permissions;
  store.summary = data.summary;
  store.server = data.server;
  const shortName = data.user.telegramName.split(" ")[0] || data.user.displayName;
  setText("[data-current-date]", formatDate());
  setText("[data-greeting]", greeting(shortName));
  setText("[data-display-name]", data.user.displayName);
  setText("[data-position]", `${data.user.position} · ур. ${data.user.adminLevel}`);
  setText("[data-avatar]", data.user.displayName.slice(0, 2).toUpperCase());
  setText("[data-points]", `${new Intl.NumberFormat("ru-RU").format(data.user.points)} АБ`);
  pageTitle.textContent = "Главная";

  document.querySelector("[data-metrics]").replaceChildren(
    metricCard("Онлайн", data.summary.onlineDuration),
    metricCard("Репорты", data.summary.reportsCount),
    metricCard("Норма", data.summary.normPercent),
  );

  const leadership = Boolean(data.permissions.canViewLeadership);
  document.querySelector("[data-leadership-action]").hidden = !leadership;
  roleLabel.textContent = leadership ? "РУКОВОДСТВО" : `СЕРВЕР ${data.server.number}`;
  roleLabel.classList.toggle("leadership", leadership);
  setText("[data-summary-title]", leadership ? "Сервер под контролем" : "Сегодня");
  showScreen("home");
}

function renderDenied() {
  setText("[data-denied-user]", telegramIdentityLabel());
  pageTitle.textContent = "Доступ не выдан";
  showScreen("denied");
}

function renderError(message) {
  setText("[data-error-message]", message);
  pageTitle.textContent = "Ошибка загрузки";
  showScreen("error");
}

async function bootstrap() {
  showScreen("loading");
  try {
    const response = await fetch("/api/miniapp/bootstrap", {
      method: "POST",
      headers: {
        "Authorization": `tma ${telegram?.initData ?? ""}`,
        "Content-Type": "application/json",
      },
      body: "{}",
      cache: "no-store",
    });
    const result = await response.json();
    if (response.ok) return renderHome(result.data);
    if (response.status === 403) return renderDenied();
    renderError(result.error?.message || "Сервис временно недоступен. Попробуйте ещё раз.");
  } catch (_error) {
    renderError("Нет связи с сервером. Проверьте интернет и повторите попытку.");
  }
}

for (const retry of document.querySelectorAll("[data-retry]")) retry.addEventListener("click", bootstrap);
document.querySelector("[data-close]")?.addEventListener("click", () => telegram?.close());
document.querySelector("[data-contact]")?.addEventListener("click", () => {
  telegram?.showAlert?.("Обратитесь к руководству сервера 92 и сообщите свой Telegram ID.");
});
for (const action of document.querySelectorAll("[data-action]")) {
  action.addEventListener("click", () => telegram?.showAlert?.("Раздел будет перенесён в следующем обновлении. Пока используйте кнопки бота."));
}

telegram?.ready();
telegram?.expand();
if (telegram?.isVersionAtLeast?.("6.1")) {
  telegram.setHeaderColor("bg_color");
  telegram.setBackgroundColor("bg_color");
}
bootstrap();
