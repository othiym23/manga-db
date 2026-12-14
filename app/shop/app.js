// The shopping app's boot, views and language toggle (spec client/shopping-pwa;
// design D8, D9, D12). Cached data renders before auth resolves (D12); the
// views are switched by toggling `hidden`, with no hash or pushState (D8).
import {
  assuranceView,
  leftAfterAuthError,
  signIn,
  signOut,
  storedSession,
  verifyCode,
} from "./auth.js";
import { refreshSnapshot, snapshot } from "./cache.js";
import { applyLabels, currentLang, setLang, t } from "./i18n.js";
import { get, put } from "./idb.js";

const $ = (selector) => document.querySelector(selector);

// What #message shows: a label key (re-rendered on a language toggle), {text}
// for text that comes from elsewhere, or null.
let shownMessage = null;
// Once a view has rendered, ignore browser noise (Safari's "ResizeObserver
// loop ..." and events with no error object), as triage does.
let rendered = false;

function showFailure(reason) {
  setMessage({ text: String(reason?.message ?? reason) });
}
window.addEventListener("error", (event) => {
  if (rendered) {
    if (!event.error) return;
    if (String(event.message).startsWith("ResizeObserver loop")) return;
  }
  showFailure(event.error ?? event.message);
});
window.addEventListener("unhandledrejection", (event) => showFailure(event.reason));

// `message` is a label key, {text}, or empty.
function setMessage(message) {
  shownMessage = !message
    ? null
    : typeof message === "string"
      ? { key: message }
      : message;
  renderMessage();
}

function renderMessage() {
  const el = $("#message");
  el.textContent = shownMessage?.key ? t(shownMessage.key) : (shownMessage?.text ?? "");
  el.hidden = !shownMessage;
}

function relabel() {
  applyLabels();
  renderMessage();
}

// Views ------------------------------------------------------------------

// The top level: "signin", "otp", "otp-missing" (no factor) or "app".
function showView(view, message = "") {
  rendered = true;
  const app = view === "app";
  if (!app) $("#list").replaceChildren(); // no titles behind a form
  $("#signin").hidden = view !== "signin";
  $("#otp").hidden = view !== "otp";
  $("#app").hidden = !app;
  $("#bar").hidden = !app;
  $("#signout").hidden = view === "signin";
  if (!app) $("#offline").hidden = true;
  setMessage(message);
}

// Inside the app: the list, or one of the bottom bar's views. Tapping the
// shown view's button again goes back to the list.
function showPanel(name) {
  for (const panel of document.querySelectorAll("[data-view-panel]")) {
    panel.hidden = panel.dataset.viewPanel !== name;
  }
  for (const button of document.querySelectorAll("#bar button[data-view]")) {
    button.setAttribute("aria-pressed", String(button.dataset.view === name));
  }
}

$("#bar").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-view]");
  if (!button) return;
  const pressed = button.getAttribute("aria-pressed") === "true";
  showPanel(pressed ? "list" : button.dataset.view);
});

// The want list, from the snapshot: the copies a preset shows, one card each
// (textContent only). Task 8's lists.js replaces this with the presets, the
// filter layer and shelf order.
async function renderList() {
  const rows = (await snapshot("shop_copy")).filter((row) =>
    ["want", "in cart"].includes(row.status),
  );
  $("#list").replaceChildren(...rows.map(renderCard));
  $("#empty").hidden = rows.length > 0;
  return rows.length;
}

function renderCard(row) {
  const card = $("#card").content.firstElementChild.cloneNode(true);
  card.dataset.copyId = row["個別資料_id"];
  card.dataset.status = row.status;
  for (const dd of card.querySelectorAll("[data-field]")) {
    dd.textContent = row[dd.dataset.field] ?? "—";
  }
  applyLabels(card);
  return card;
}

// Routing ----------------------------------------------------------------

async function route() {
  const view = await assuranceView();
  if (view === "nofactor") {
    showView("otp-missing", "noFactor");
  } else if (view === "app") {
    showView("app");
    await renderList();
    await refresh();
  } else if (view === "offline") {
    // No network, and the stored session was at aal2: the cache, as it is.
    showView("app");
    await renderList();
    $("#offline").hidden = false;
  } else {
    showView(view);
    if (view === "otp") $("#otp input[name=code]").focus();
  }
}

// Refreshes the snapshot. A request that got no response (status 0) means
// offline: the cached list stays, and #offline says so.
async function refresh() {
  try {
    await refreshSnapshot();
  } catch (error) {
    if (error?.status === 0 || error instanceof TypeError) {
      $("#offline").hidden = false;
      return;
    }
    if (await leftAfterAuthError(error?.status)) return;
    setMessage({ text: String(error?.message ?? error) });
    return;
  }
  $("#offline").hidden = true;
  await renderList();
}

// auth.js's leftAfterAuthError: the session dropped below aal2.
document.addEventListener("shop:auth", () => route());

// Forms and controls -----------------------------------------------------

// An error line: a label key ({key}, re-rendered on a language toggle) or raw
// text from the server.
function formError(form, message) {
  const el = form.querySelector(".error");
  if (message?.key) {
    el.dataset.errorKey = message.key;
    el.textContent = t(message.key);
  } else {
    delete el.dataset.errorKey;
    el.textContent = message?.message ?? message ?? "";
  }
}

// Runs a form's request with its submit button disabled, so a double tap sends
// it once. The button is disabled before the first await.
async function whileBusy(form, run) {
  const button = form.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    await run();
  } finally {
    button.disabled = false;
  }
}

$("#signin").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  whileBusy(form, async () => {
    formError(form, "");
    const { error } = await signIn(form.email.value, form.password.value);
    if (error) {
      formError(form, error);
      return;
    }
    form.reset();
    await route();
  });
});

$("#otp").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  whileBusy(form, async () => {
    formError(form, "");
    const { error } = await verifyCode(form.code.value);
    if (error?.key === "noFactor") {
      showView("otp-missing", "noFactor");
      return;
    }
    if (error) {
      formError(form, error);
      return;
    }
    form.reset();
    await route();
  });
});

$("#signout").addEventListener("click", async () => {
  await signOut();
  await route();
});

$("#lang").addEventListener("click", async () => {
  setLang(currentLang() === "ja" ? "en" : "ja");
  relabel();
  await put("prefs", currentLang(), "lang");
});

// Boot -------------------------------------------------------------------

function registerServiceWorker() {
  // Blocked or unsupported (a private window, a test context): the app still
  // works online, and the precache is only an offline convenience.
  navigator.serviceWorker?.register("./sw.js").catch(() => {});
}

async function boot() {
  setLang(await get("prefs", "lang"));
  relabel();
  setMessage("loading");
  registerServiceWorker();
  navigator.storage?.persist?.().catch(() => {});
  // D12: what is cached shows at once; route() then follows the session.
  // With no stored session (signed out) nothing shows before sign-in; the
  // stores themselves are kept, since the outbox may hold unsent writes.
  if (storedSession() && (await renderList()) > 0) {
    $("#app").hidden = false;
    showPanel("list");
  }
  await route();
}

showPanel("list");
boot();
