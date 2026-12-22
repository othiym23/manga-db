// 新刊, a view of the app (unified-app D2, D3; ported from
// app/triage/triage.js). The list is read live from discovery_candidates each
// time the view is shown and after each sync that reaches the server, and is
// never stored: offline, the view says so and lists nothing. The app owns the
// session, the labels, the retries and the triggers (D2). A decision on a card
// goes through the outbox, as a cart toggle does (D3).
import { db, leftAfterAuthError, REQUEST_TIMEOUT_MS, timed } from "./auth.js";
import { labelOf } from "./cart.js";
import { amazonImg, amazonMark } from "./cover.js";
import { applyLabels, currentLang, t } from "./i18n.js";
import { all } from "./idb.js";
import { applyDecision, enqueue, withRetry } from "./sync.js";

const $ = (selector) => document.querySelector(selector);

// edition_type values (the enum in manga.sql) are Japanese already; English
// gets a label map, with the raw value as the fallback in both languages.
export const EDITIONS = {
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

const editionLabel = (value) => EDITIONS[currentLang()]?.[value] ?? value;

// What #triage-status shows: a label key (re-rendered on a language change),
// {text} for an error's own message, or null.
let statusShown = null;
// Set when the last load failed for want of a network; a sync that ends
// offline then says so again (app.js).
let loadFailedOffline = false;
// Each load's number: a load that a newer one overtook draws nothing.
let loadToken = 0;

export const lastLoadOffline = () => loadFailedOffline;

function renderStatus() {
  const el = $("#triage-status");
  el.textContent = statusShown?.key ? t(statusShown.key) : (statusShown?.text ?? "");
  el.hidden = !statusShown;
}

function setStatus(status) {
  statusShown = status;
  renderStatus();
}

function emptyList() {
  $("#triage-list").replaceChildren();
  $("#triage-candidates").hidden = true;
  $("#triage-empty").hidden = true;
  $("#triage-count").textContent = "";
  $("#title-count").textContent = "";
}

// Empties the list: no titles behind a form, or after a failed load. A load
// still running then draws nothing: its token is stale (it may have been
// started before a sign-out).
export function clearCandidates() {
  loadToken += 1;
  emptyList();
}

// Off the app view (no session yet): nothing listed, and loading said.
export function showCandidatesLoading() {
  clearCandidates();
  setStatus({ key: "loading" });
}

export function showCandidatesOffline() {
  clearCandidates();
  setStatus({ key: "triage.offline" });
}

// The labels and edition names under the view, and its status line, in the
// language now chosen.
export function relabelCandidates() {
  const view = $("#view-triage");
  applyLabels(view);
  for (const el of view.querySelectorAll("[data-edition]")) {
    el.textContent = editionLabel(el.dataset.edition);
  }
  renderStatus();
}

// No answer at all (F12): fetch rejected (a TypeError), the request timed out
// (AbortError), or postgrest-js reported status 0. Other errors are the
// server's and show their own message.
const noNetwork = (error, status) =>
  error instanceof TypeError || error?.name === "AbortError" || status === 0;

// Reads the candidates, newest first, and draws them, leaving out each copy
// with a decision still in the outbox (D3: a reload must not bring back a
// card already decided). "ok", "offline", "auth" (the session left aal2;
// app.js routes on `shop:auth`) or "error"; nothing when a newer load, or a
// clear, overtook it.
export async function loadCandidates() {
  const token = (loadToken += 1);
  const { data, error, status } = await withRetry(() =>
    timed(
      (signal) =>
        db
          .from("discovery_candidates")
          .select("*")
          .order("created_at", { ascending: false })
          .abortSignal(signal),
      REQUEST_TIMEOUT_MS,
    ),
  );
  if (token !== loadToken) return undefined; // a newer load has started: it draws
  if (error) {
    if (await leftAfterAuthError(status)) return "auth";
    if (token !== loadToken) return undefined;
    loadFailedOffline = noNetwork(error, status);
    emptyList();
    if (loadFailedOffline) {
      setStatus({ key: "triage.offline" });
      return "offline";
    }
    setStatus({ text: String(error.message ?? error) });
    return "error";
  }
  // Read after the answer, so a decision made while it was on its way counts.
  const decided = new Set(
    (await all("outbox"))
      .filter((entry) => entry.kind === "triage")
      .map((entry) => entry.payload.copy_id),
  );
  for (const id of deciding) decided.add(id); // a decision on its way to the outbox
  if (token !== loadToken) return undefined;
  loadFailedOffline = false;
  setStatus(null);
  $("#triage-list").replaceChildren(
    ...data.filter((row) => !decided.has(row["個別資料_id"])).map(renderCard),
  );
  updateCount();
  return "ok";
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
  tag.replaceChildren(amazonMark("amazon-mark.png", t("amazonTag")));
  tag.hidden = true;
  img.addEventListener("load", () => {
    tag.hidden = img.hidden; // amazonImg's own listener has run by now
  });
  box.prepend(img);
}

// Each card's candidate row, for the decision its buttons make.
const cardRows = new WeakMap();

// A candidate's card. Its buttons are drawn here and wired by initTriage.
function renderCard(row) {
  const card = $("#candidate-card").content.firstElementChild.cloneNode(true);
  card.dataset.copyId = row["個別資料_id"];
  for (const dd of card.querySelectorAll("[data-field]")) {
    const value = row[dd.dataset.field];
    if (dd.dataset.field === "edition_type" && value) {
      dd.dataset.edition = value;
      dd.textContent = editionLabel(value);
    } else {
      dd.textContent = value ?? "—";
    }
  }
  addCover(card, row.isbn);
  applyLabels(card);
  cardRows.set(card, row);
  return card;
}

function updateCount() {
  const count = $("#triage-list").querySelectorAll("article.candidate").length;
  $("#triage-count").textContent = `(${count})`;
  $("#title-count").textContent = String(count); // in the bar (shop-native-chrome D1)
  // 候補's heading counts it too; with none, the section goes (triage-layout D1).
  $("#triage-candidates .count").textContent = String(count);
  $("#triage-candidates").hidden = count === 0;
  $("#triage-empty").hidden = count > 0;
}

// The old page's wording, 「{title}」 {volume}を見送りますか？; with no 巻次 the
// volume and the space before it go.
function confirmText(row) {
  const title = row["著作の優先タイトル"] ?? "";
  const volume = row["巻次"];
  // Replacer functions: a "$" in a title is not a replacement pattern.
  const text = t("triage.confirmDismiss").replace("{title}", () => title);
  return volume ? text.replace("{volume}", () => volume) : text.replace(/\s*\{volume\}/, "");
}

// Copies whose decision is being queued: like cart.js's `busy`, so a reload
// in that gap does not bring the card back for a second tap.
const deciding = new Set();

// app.js's sync, given by initTriage.
let send = async () => {};

// A decision (D3): 見送り asks first; then the decision is queued and applied
// to the snapshot at once (D11), the card leaves, and `send` (app.js's sync)
// sends it. meta.label names the copy in 要確認 as the cart names it; meta.row
// builds its shop_copy row when no snapshot has it (D11a). Neither is sent.
async function decide(card, decision) {
  const row = cardRows.get(card);
  if (!row) return;
  if (decision === "dismiss" && !window.confirm(confirmText(row))) return;
  const buttons = card.querySelectorAll("button");
  for (const button of buttons) button.disabled = true; // a second tap queues nothing
  const id = row["個別資料_id"];
  deciding.add(id);
  try {
    await enqueue(
      "triage",
      { copy_id: id, decision },
      (tx, entry) => applyDecision(tx, entry.payload, entry),
      { label: labelOf(row), row },
    );
  } catch (error) {
    for (const button of buttons) button.disabled = false;
    throw error;
  } finally {
    deciding.delete(id);
  }
  // Queued: a load already in flight read the list before this decision, so
  // it draws nothing (it would bring the card back).
  loadToken += 1;
  card.remove();
  updateCount();
  await send();
}

// Wires the cards' buttons; app.js calls it once, with its sync.
export function initTriage({ send: sync }) {
  send = sync;
  $("#triage-list").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    const card = button?.closest("article.candidate");
    if (card) decide(card, button.dataset.action);
  });
}
