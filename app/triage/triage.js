// The triage page (spec client/triage-page; design D3, D4, D6).
// No build step: supabase-js is the vendored UMD bundle (window.supabase), and
// config.js, which is not in git, exports the anon key (design D2).
import { anonKey } from "./config.js";
import { amazonImg, amazonMark } from "../shop/cover.js";

const $ = (selector) => document.querySelector(selector);

// An uncaught error or rejected promise would leave the page stuck on its last
// message; show it instead (textContent only).
function showFailure(reason) {
  const message = $("#message");
  message.textContent = String(reason?.message ?? reason);
  message.hidden = false;
  shown.message = null; // raw text: nothing to re-render on a language toggle
}
// Once a view has rendered, ignore browser noise (Safari's "ResizeObserver
// loop ..." and events with no error object, such as resource errors).
let rendered = false;
// What #message and #notice show: a label key (re-rendered on a language
// toggle) or {text} for text that comes from elsewhere, such as a server error.
const shown = { message: null, notice: null };
window.addEventListener("error", (event) => {
  if (rendered) {
    if (!event.error) return;
    if (String(event.message).startsWith("ResizeObserver loop")) return;
  }
  showFailure(event.error ?? event.message);
});
window.addEventListener("unhandledrejection", (event) => showFailure(event.reason));

const db = window.supabase.createClient(window.location.origin, anonKey);

// D6: every label, in both languages. The data labels are glossary terms.
const LABELS = {
  ja: {
    heading: "新刊候補",
    reload: "再読み込み",
    lang: "EN",
    signin: "サインイン",
    signout: "サインアウト",
    email: "メールアドレス",
    password: "パスワード",
    code: "確認コード",
    verify: "確認",
    codeFormat: "6桁の数字を入力してください",
    title: "書名",
    edition: "版",
    volume: "巻次",
    release: "発売日",
    publisher: "出版社",
    isbn: "ISBN",
    amazonTag: "Amazon",
    want: "買いたい",
    queued: "後で",
    research: "調べる",
    dismiss: "見送り",
    empty: "候補はありません",
    loading: "読み込み中…",
    handled: "他で処理済み",
    hasRecords: "購入記録があるため見送りできません",
    offline: "オフラインです。接続したら ⟳ で読み込み直します",
    noFactor:
      "確認コードの設定がありません。scripts/deploy/owner_mfa.py で登録してください。",
    confirmDismiss: (title, volume) =>
      `「${title}」${volume ? ` ${volume}` : ""}を見送りますか？`,
  },
  en: {
    heading: "New candidates",
    reload: "Reload",
    lang: "日本語",
    signin: "Sign in",
    signout: "Sign out",
    email: "Email",
    password: "Password",
    code: "Verification code",
    verify: "Verify",
    codeFormat: "Enter the 6-digit code",
    title: "Title",
    edition: "Edition",
    volume: "Volume",
    release: "Release date",
    publisher: "Publisher",
    isbn: "ISBN",
    amazonTag: "Amazon",
    want: "Want",
    queued: "Later",
    research: "Research",
    dismiss: "Dismiss",
    empty: "No candidates",
    loading: "Loading…",
    handled: "Already handled elsewhere",
    hasRecords: "Has purchase records; can't dismiss",
    offline: "You're offline. Reconnect, then tap ⟳ to reload.",
    noFactor:
      "This account has no verification-code factor. Enrol one with scripts/deploy/owner_mfa.py.",
    confirmDismiss: (title, volume) =>
      `Dismiss “${title}”${volume ? ` ${volume}` : ""}?`,
  },
};

// D6: edition_type values (the enum in manga.sql) are Japanese already; English
// gets a label map, with the raw value as the fallback in both languages.
const EDITIONS = {
  en: {
    雑誌: "Magazine",
    合本: "Omnibus",
    アンソロジー: "Anthology",
    完全版: "Complete edition",
    単行本: "Tankōbon",
    文庫版: "Bunko edition",
    愛蔵版: "Collector's edition",
    ワイド版: "Wide edition",
    コピー本: "Copy book",
    新装版: "New edition",
    "2-in-1": "2-in-1",
    小冊子: "Booklet",
  },
};

const LANG_KEY = "triage.lang";
const MAX_RETRIES = 3; // ADR-007: clients retry SQLSTATE 40001

let lang = localStorage.getItem(LANG_KEY) === "en" ? "en" : "ja";
let loadToken = 0;
const inFlight = new Set(); // 個別資料 ids with an action running

const t = (key) => LABELS[lang][key];
const editionLabel = (value) => EDITIONS[lang]?.[value] ?? value;

function applyLabels(root = document) {
  if (root === document) {
    document.documentElement.lang = lang;
    document.title = t("heading");
    $("#lang").textContent = t("lang");
    for (const slot of ["message", "notice"]) renderSlot(slot);
  }
  for (const el of root.querySelectorAll("[data-i18n]")) {
    el.textContent = t(el.dataset.i18n);
  }
  for (const el of root.querySelectorAll("[data-error-key]")) {
    el.textContent = t(el.dataset.errorKey);
  }
  for (const el of root.querySelectorAll("[data-i18n-label]")) {
    el.setAttribute("aria-label", t(el.dataset.i18nLabel));
  }
  for (const el of root.querySelectorAll("[data-edition]")) {
    el.textContent = editionLabel(el.dataset.edition);
  }
}

function renderSlot(slot) {
  const spec = shown[slot];
  if (spec?.key) $(`#${slot}`).textContent = t(spec.key);
}

// Views ------------------------------------------------------------------

function showView(view, message = "") {
  rendered = true;
  if (view !== "list") $("#list").replaceChildren(); // no titles behind a form
  $("#signin").hidden = view !== "signin";
  $("#otp").hidden = view !== "otp";
  $("#list").hidden = view !== "list";
  $("#reload").hidden = view !== "list";
  $("#signout").hidden = view === "signin";
  if (view !== "list") {
    $("#empty").hidden = true;
    $("#count").textContent = "";
  }
  setMessage(message);
}

// `message` is a label key, {text}, or empty.
function setMessage(message) {
  shown.message = !message ? null : typeof message === "string" ? { key: message } : message;
  $("#message").textContent = shown.message?.key
    ? t(shown.message.key)
    : (shown.message?.text ?? "");
  $("#message").hidden = !shown.message;
}

function notify(key) {
  const notice = $("#notice");
  shown.notice = { key };
  notice.textContent = t(key);
  notice.hidden = false;
  clearTimeout(notify.timer);
  notify.timer = setTimeout(() => {
    notice.hidden = true;
  }, 4000);
}

// D3: the view follows the session's assurance level, read afresh each time.
async function assuranceView() {
  const { data, error } = await db.auth.mfa.getAuthenticatorAssuranceLevel();
  if (error || !data.currentLevel) return "signin";
  if (data.currentLevel === "aal2") return "list";
  if (data.nextLevel === "aal2") return "otp";
  return "nofactor";
}

async function route() {
  const view = await assuranceView();
  if (view === "nofactor") {
    showView("otp-missing", "noFactor");
  } else if (view === "list") {
    showView("list");
    await loadList();
  } else {
    showView(view);
    if (view === "otp") $("#otp input[name=code]").focus();
  }
}

// After a 401 or 403, re-read the assurance level (Review Focus 4). Returns
// true when the session is no longer at aal2 and the page has left the list.
async function leftAfterAuthError(status) {
  if (status !== 401 && status !== 403) return false;
  const view = await assuranceView();
  if (view === "list") return false;
  await route();
  return true;
}

// D4: SQLSTATE 40001 is retried up to three times; other errors are not.
async function withRetry(request) {
  let result = await request();
  for (let retry = 1; retry <= MAX_RETRIES; retry += 1) {
    if (result.error?.code !== "40001") break;
    await new Promise((resolve) => setTimeout(resolve, 100 * retry));
    result = await request();
  }
  return result;
}

// The list -----------------------------------------------------------------

// A network failure: the browser says it is offline, or fetch rejected with a
// TypeError (supabase-js hands that back as an error whose message starts
// "TypeError", e.g. Safari's "TypeError: Load failed").
function isOffline(error) {
  return (
    navigator.onLine === false ||
    error instanceof TypeError ||
    /^TypeError\b/.test(String(error?.message ?? ""))
  );
}

// Set when the last candidate load failed for being offline; the `online`
// event then reloads (no cache or outbox: offline triage is out of scope).
let loadFailedOffline = false;

async function loadList() {
  const token = (loadToken += 1);
  const { data, error, status } = await withRetry(() =>
    db
      .from("discovery_candidates")
      .select("*")
      .order("created_at", { ascending: false }),
  );
  if (token !== loadToken) return; // a newer load has started
  if (error) {
    if (await leftAfterAuthError(status)) return;
    loadFailedOffline = isOffline(error);
    showView("list", loadFailedOffline ? "offline" : { text: error.message });
    return;
  }
  loadFailedOffline = false;
  const list = $("#list");
  // A card whose action is still running stays as it is, disabled: rendering
  // it afresh would re-enable its buttons for a second tap.
  const kept = new Map(
    [...list.querySelectorAll("article.candidate")]
      .filter((card) => inFlight.has(Number(card.dataset.copyId)))
      .map((card) => [Number(card.dataset.copyId), card]),
  );
  list.replaceChildren(
    ...data.map((row) => kept.get(row["個別資料_id"]) ?? renderCard(row)),
  );
  updateCount();
}

// Amazon's cover for a 978 ISBN in the card's box, with the tag under it
// (pwa-amazon-covers D7). Online only, nothing saved. A 979 or missing ISBN
// has no address, so its card loses the box; a placeholder or failed load
// leaves the box empty, and the tag stays hidden until a real image shows.
function addCover(card, isbn) {
  const box = card.querySelector(".cover-box");
  const img = amazonImg(isbn);
  if (!img) {
    box.remove();
    return;
  }
  const tag = box.querySelector(".amazon-tag");
  tag.replaceChildren(amazonMark("../shop/amazon-mark.png", t("amazonTag")));
  tag.hidden = true;
  img.addEventListener("load", () => {
    tag.hidden = img.hidden; // amazonImg's own listener has run by now
  });
  box.prepend(img);
}

function renderCard(row) {
  const card = $("#card").content.firstElementChild.cloneNode(true);
  card.dataset.copyId = row["個別資料_id"];
  for (const dd of card.querySelectorAll("[data-field]")) {
    const value = row[dd.dataset.field];
    if (dd.dataset.field === "edition_type" && value) {
      dd.dataset.edition = value;
    }
    dd.textContent = value ?? "—";
  }
  addCover(card, row.isbn);
  applyLabels(card);
  card.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (button) act(card, row, button.dataset.action);
  });
  return card;
}

function updateCount() {
  const count = $("#list").querySelectorAll("article.candidate").length;
  $("#count").textContent = `(${count})`;
  $("#empty").hidden = count > 0;
}

function removeCard(card) {
  card.remove();
  updateCount();
}

// The actions ----------------------------------------------------------------

function setStatus(copyId, status) {
  // Only a pending copy changes, so a stale tap can't overwrite a later
  // decision (design D4).
  return db
    .from("個別資料")
    .update({ status })
    .eq("id", copyId)
    .eq("status", "pending")
    .select("id");
}

function dismiss(copyId) {
  return db.rpc("dismiss_discovered", { p_copy_id: copyId });
}

async function act(card, row, action) {
  const copyId = row["個別資料_id"];
  if (
    action === "dismiss" &&
    !window.confirm(t("confirmDismiss")(row["著作の優先タイトル"], row["巻次"]))
  ) {
    return;
  }
  const errorSlot = card.querySelector(".error");
  const buttons = card.querySelectorAll("button");
  setError(errorSlot, "");
  inFlight.add(copyId);
  for (const button of buttons) button.disabled = true;
  try {
    const { data, error, status } = await withRetry(() =>
      action === "dismiss" ? dismiss(copyId) : setStatus(copyId, action),
    );
    if (error) {
      if (await leftAfterAuthError(status)) return;
      if (action === "dismiss" && error.hint === "has_records") {
        setError(errorSlot, { key: "hasRecords" }); // still pending: keep it
        return;
      }
      if (action === "dismiss" && ["P0002", "55000"].includes(error.code)) {
        notify("handled"); // already gone or loaded elsewhere
        removeCard(card);
        return;
      }
      setError(errorSlot, isOffline(error) ? { key: "offline" } : error.message);
      return;
    }
    if (action !== "dismiss" && data.length === 0) notify("handled");
    removeCard(card);
  } catch (error) {
    setError(
      errorSlot,
      isOffline(error) ? { key: "offline" } : String(error?.message ?? error),
    );
  } finally {
    inFlight.delete(copyId);
    for (const button of buttons) button.disabled = false;
  }
}

// Forms and controls ---------------------------------------------------------

// An error line: a label key ({key}, re-rendered on a language toggle) or raw
// text from the server.
function setError(el, message) {
  if (message?.key) {
    el.dataset.errorKey = message.key;
    el.textContent = t(message.key);
  } else {
    delete el.dataset.errorKey;
    el.textContent = message;
  }
}

function formError(form, message) {
  setError(form.querySelector(".error"), message);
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
  whileBusy(form, () => signIn(form));
});

async function signIn(form) {
  formError(form, "");
  const { error } = await db.auth.signInWithPassword({
    email: form.email.value,
    password: form.password.value,
  });
  if (error) {
    formError(form, error.message);
    return;
  }
  form.reset();
  await route();
}

$("#otp").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  whileBusy(form, () => verifyCode(form));
});

async function verifyCode(form) {
  formError(form, "");
  const { data: factors, error: listError } = await db.auth.mfa.listFactors();
  if (listError) {
    formError(form, listError.message);
    return;
  }
  const factor = factors.totp[0]; // listFactors' totp holds verified factors
  if (!factor) {
    showView("otp-missing", "noFactor");
    return;
  }
  const code = form.code.value.normalize("NFKC").replace(/\s+/g, "");
  if (!/^[0-9]{6}$/.test(code)) {
    formError(form, { key: "codeFormat" });
    return;
  }
  const { error } = await db.auth.mfa.challengeAndVerify({
    factorId: factor.id,
    code,
  });
  if (error) {
    formError(form, error.message);
    return;
  }
  form.reset();
  await route();
}

$("#signout").addEventListener("click", async () => {
  await db.auth.signOut();
  $("#list").replaceChildren();
  await route();
});

$("#reload").addEventListener("click", () => route());

$("#lang").addEventListener("click", () => {
  lang = lang === "ja" ? "en" : "ja";
  localStorage.setItem(LANG_KEY, lang);
  applyLabels();
});

// D4: reload whenever the page becomes visible again; no polling.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") route();
});

window.addEventListener("online", () => {
  if (loadFailedOffline) route();
});

applyLabels();
setMessage("loading");
route();
