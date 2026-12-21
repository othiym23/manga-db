// 新刊候補, a view of the app (unified-app D2, D3; ported from
// app/triage/triage.js). The list is read live from discovery_candidates each
// time the view is shown and after each sync that reaches the server, and is
// never stored: offline, the view says so and lists nothing. The app owns the
// session, the labels, the retries and the triggers (D2).
import { db, leftAfterAuthError, REQUEST_TIMEOUT_MS, timed } from "./auth.js";
import { amazonImg, amazonMark } from "./cover.js";
import { applyLabels, currentLang, t } from "./i18n.js";
import { withRetry } from "./sync.js";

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

// Empties the list: no titles behind a form, or after a failed load.
export function clearCandidates() {
  $("#triage-list").replaceChildren();
  $("#triage-empty").hidden = true;
  $("#triage-count").textContent = "";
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

// Reads the candidates, newest first, and draws them. "ok", "offline",
// "auth" (the session left aal2; app.js routes on `shop:auth`) or "error";
// nothing when a newer load overtook it.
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
    loadFailedOffline = noNetwork(error, status);
    clearCandidates();
    if (loadFailedOffline) {
      setStatus({ key: "triage.offline" });
      return "offline";
    }
    setStatus({ text: String(error.message ?? error) });
    return "error";
  }
  loadFailedOffline = false;
  setStatus(null);
  $("#triage-list").replaceChildren(...data.map(renderCard));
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

// A candidate's card. Its buttons are drawn here and wired by the decision
// code (unified-app D3).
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
  return card;
}

function updateCount() {
  const count = $("#triage-list").querySelectorAll("article.candidate").length;
  $("#triage-count").textContent = `(${count})`;
  $("#triage-empty").hidden = count > 0;
}
