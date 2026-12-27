// 新刊, a view of the app (unified-app D2, D3; ported from
// app/triage/triage.js). The list is read live from discovery_candidates each
// time the view is shown and after each sync that reaches the server, and is
// never stored: offline, the view says so and lists nothing. The app owns the
// session, the labels, the retries and the triggers (D2). A decision on a card
// goes through the outbox, as a cart toggle does (D3).
import { db, leftAfterAuthError, REQUEST_TIMEOUT_MS, timed } from "./auth.js";
import { coverOf, imageSrc, markOf, snapshot } from "./cache.js";
import { foldGroup, orderCandidates, releaseLabel, volumeRange } from "./candidates.js";
import { labelOf } from "./cart.js";
import { amazonImg, amazonMark } from "./cover.js";
import { addCreators } from "./creators.js";
import { applyLabels, currentLang, t } from "./i18n.js";
import { all, get, put } from "./idb.js";
import { seriesHeading, titleWithVolume } from "./lists.js";
import { pressGuard } from "./press.js";
import { applyDecision, enqueue, withRetry } from "./sync.js";

const $ = (selector) => document.querySelector(selector);

// The window width at which 新刊 splits into a list pane and a detail pane
// (ipad-triage-split D7); shop.css's `@media (min-width: 1100px)` holds the
// same width, and the two must agree.
export const SPLIT_QUERY = "(min-width: 1100px)";
const split = matchMedia(SPLIT_QUERY);
// Whether the window is split now, read afresh: a MediaQueryList's cached
// `matches` can lag a resize until the next frame (Chromium's did, a key
// pressed just after the window narrowed to 1024 px deciding as if split),
// so only the change listener reads `split` itself (#504). app.js reads it
// too.
export const isSplit = () => matchMedia(SPLIT_QUERY).matches;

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

// A server's error from the last load, dropped when 新刊 is shown anew or
// cleared: the next load's pane then says 「読み込み中…」 until its answer,
// not the old error (#497).
function clearLoadError() {
  if (statusShown?.text) setStatus(null);
}

function emptyList() {
  loaded = [];
  candidatesListed = false;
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
  // The pane empties with the list, leaving no live buttons on a candidate
  // no longer listed (ipad-triage-split, Review Focus 3); the choice is
  // resolved again once the list is drawn anew.
  drawn.candidates = false;
  resolved = false;
  clearLoadError();
  $("#triage-detail .detail-body").replaceChildren();
  paneKey = null;
  drawPane({ force: true });
}

// Off the app view (no session yet): nothing listed, and loading said.
export function showCandidatesLoading() {
  clearCandidates();
  setStatus({ key: "loading" });
}

export function showCandidatesOffline() {
  clearCandidates();
  loadFailedOffline = true;
  setStatus({ key: "triage.offline" });
  markDrawn("candidates"); // an offline ending, for the choice
}

// The labels, edition names, release dates and fold summaries under the
// view, and its status line, in the language now chosen.
export function relabelCandidates() {
  const view = $("#view-triage");
  applyLabels(view);
  for (const el of view.querySelectorAll("[data-edition]")) {
    el.textContent = editionLabel(el.dataset.edition);
  }
  for (const el of view.querySelectorAll("[data-release]")) {
    el.textContent = releaseLabel(el.dataset.release, currentLang());
  }
  for (const fold of view.querySelectorAll("details.fold")) summarize(fold);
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
export async function loadCandidates({ shown = false } = {}) {
  const token = (loadToken += 1);
  // 新刊 shown anew: the folds start again from the rows (ruling, fix round 1).
  if (shown) folded.clear();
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
      markDrawn("candidates");
      return "offline";
    }
    setStatus({ text: String(error.message ?? error) });
    markDrawn("candidates");
    return "error";
  }
  // Read after the answer, so a decision made while it was on its way counts.
  const decided = new Set(
    (await all("outbox"))
      // A pending copy decided in the card editor is a decision too
      // (shop-card-edit D6).
      .filter((entry) => entry.kind === "triage" || entry.kind === "pending_status")
      .map((entry) => entry.payload.copy_id),
  );
  for (const id of deciding) decided.add(id); // a decision on its way to the outbox
  if (token !== loadToken) return undefined;
  loadFailedOffline = false;
  setStatus(null);
  const rows = data.filter((row) => !decided.has(row["個別資料_id"]));
  await readSort();
  if (token !== loadToken) return undefined;
  // A press on a card's button in progress: the draw is owed until it ends,
  // so its click lands on the button it began on (press.js; #453). A
  // decision tapped or a clear made meanwhile makes it stale (decide()).
  if (listPress.pressing()) {
    await listPress.owe(() => {
      if (token !== loadToken) return;
      show(rows);
      markDrawn("candidates");
    });
    return "ok";
  }
  show(rows);
  markDrawn("candidates");
  return "ok";
}

function show(rows) {
  loaded = rows;
  candidatesListed = true;
  draw(rows);
}

// The cards' press guard (triage-robustness D1, shared with 買い物リスト).
const listPress = pressGuard($("#triage-list"));

// The pane's press guard (design D5): a pane draw that would land during a
// press on it is owed until the press ends; a forced one stays forced.
const panePress = pressGuard($("#triage-detail"));
let paneOwedForce = false;

// Draws `rows` into 候補 in the chosen order.
function draw(rows) {
  // The chosen row's place in the list pane, put back after (design D3:
  // Safari has no scroll anchoring).
  const anchor = anchorOf();
  // A fold the owner has open stays open across the redraw a decision's sync
  // brings, its cards drawn at once, so the page keeps its height and its
  // scroll (ruling: the list must not close or jump under the owner's
  // finger, D6).
  const open = new Set(
    [...$("#triage-list").querySelectorAll("details.fold[open]")].map((fold) => foldKey(fold)),
  );
  $("#triage-list").replaceChildren(...orderCandidates(rows, sort).map(renderGroup));
  applyLabels($("#triage-list"));
  for (const fold of $("#triage-list").querySelectorAll("details.fold")) {
    folded.add(Number(fold.dataset.workId));
    if (open.has(foldKey(fold))) {
      drawFoldCards(fold);
      fold.open = true;
    }
  }
  updateCount();
  markChosen();
  keepListPlace(anchor);
}

// The 著作 folded since 新刊 was last shown: one stays folded, however few
// are left, until 新刊 is next shown (ruling, fix round 1), so a sync's
// redraw never unfolds a row under the owner's finger.
const folded = new Set();

// The rows last loaded, which a sort choice redraws without a request.
let loaded = [];
// Whether the last load drew the candidates; not after an offline or error
// ending, or a clear, while a chosen candidate is held (ipad-triage-split D3).
let candidatesListed = false;

// The order 候補 is drawn in (triage-layout D5, D7), kept in `prefs` as
// triageSort: newest first and 百合を先に until the owner chooses (owner,
// 2026-12-20). `yuriIds` are the 統制語 labelled 百合 in the snapshot, as
// 絞り込み reads them.
const SORT_KEY = "triageSort";
const sort = { newest: true, yuriFirst: true, yuriIds: new Set() };

async function readSort() {
  const [saved, terms] = await Promise.all([get("prefs", SORT_KEY), snapshot("統制語")]);
  sort.newest = saved?.newest ?? true;
  sort.yuriFirst = saved?.yuriFirst ?? true;
  sort.yuriIds = new Set(terms.filter((term) => term.label === "百合").map((term) => term.id));
  showSort();
}

// The menu's checks: the chosen order and 百合を先に, as aria-pressed (✓).
function showSort() {
  const menu = $("#sort-menu");
  menu.querySelector('[data-sort="newest"]').setAttribute("aria-pressed", String(sort.newest));
  menu.querySelector('[data-sort="oldest"]').setAttribute("aria-pressed", String(!sort.newest));
  menu.querySelector('[data-sort="yuri"]').setAttribute("aria-pressed", String(sort.yuriFirst));
}

function openSort() {
  $("#sort-menu").hidden = false;
  $("#sort-button").setAttribute("aria-expanded", "true");
  $("#sort-menu button").focus();
}

function closeSort() {
  $("#sort-menu").hidden = true;
  $("#sort-button").setAttribute("aria-expanded", "false");
}

// A choice in the sort menu: saved on the device, the list redrawn from the
// rows already loaded, the menu closed with focus back on its button.
async function chooseSort(choice) {
  if (choice === "yuri") sort.yuriFirst = !sort.yuriFirst;
  else sort.newest = choice === "newest";
  showSort();
  closeSort();
  $("#sort-button").focus();
  draw(loaded);
  reconcileChoice();
  await put("prefs", { newest: sort.newest, yuriFirst: sort.yuriFirst }, SORT_KEY);
}

// The sort menu opens and closes as ☰ does (D7): its button toggles it; a
// choice, Escape (focus back to the button), a tap outside and Tab out
// close it.
function initSort() {
  $("#sort-button").addEventListener("click", () => {
    if ($("#sort-menu").hidden) openSort();
    else closeSort();
  });
  $("#sort-menu").addEventListener("click", (event) => {
    const choice = event.target.closest("button[data-sort]")?.dataset.sort;
    if (choice) chooseSort(choice).catch((error) => console.error(error));
  });
  $("#sort-wrap").addEventListener("keydown", (event) => {
    if ($("#sort-menu").hidden) return;
    if (event.key === "Escape") {
      closeSort();
      $("#sort-button").focus();
      return;
    }
    // The arrow keys move between the items, as in a menu; Enter or Space
    // chooses the focused one (it is a button).
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    const items = [...$("#sort-menu").querySelectorAll("button")];
    const at = items.indexOf(document.activeElement);
    const step = event.key === "ArrowDown" ? 1 : -1;
    items[(at + step + items.length) % items.length].focus();
    event.preventDefault();
  });
  document.addEventListener("click", (event) => {
    if (!$("#sort-menu").hidden && !$("#sort-wrap").contains(event.target)) closeSort();
  });
  // Tab out of the menu closes it, as ☰ does; focus leaving for nowhere (a
  // tap Safari doesn't focus) is not "out": that tap's click still lands.
  $("#sort-wrap").addEventListener("focusout", (event) => {
    const to = event.relatedTarget;
    if (to && !$("#sort-wrap").contains(to)) closeSort();
  });
}

// One group of 候補 (triage-layout D5, D6): a section headed 「出版社 ›
// シリーズ」 (lists.js seriesHeading, an h2 that sticks under 候補's
// heading), holding a card per candidate and a fold per 著作 with 3 or more.
function renderGroup(group) {
  const section = document.createElement("section");
  section.className = "group";
  section.dataset.key = group.key;
  section.append(seriesHeading(group.rows[0]));
  for (const item of foldGroup(group.rows, folded)) {
    section.append(item.kind === "card" ? renderCard(item.row) : renderFold(item));
  }
  return section;
}

// A fold's identity across redraws: its group and its 著作.
const foldKey = (fold) => `${fold.closest("section.group")?.dataset.key}|${fold.dataset.workId}`;

// Each fold's candidate rows still undecided.
const foldRows = new WeakMap();

// A 著作's candidates folded into one row (D6): a details whose summary
// holds the first one's cover, the title, the 巻次 range, the count and the
// mark; its cards are drawn the first time it opens, so a closed fold asks
// for one cover.
function renderFold(fold) {
  const details = document.createElement("details");
  details.className = "fold";
  details.dataset.workId = String(fold.workId);
  const summary = document.createElement("summary");
  summary.className = "card";
  const body = document.createElement("div");
  body.className = "body";
  const title = document.createElement("p");
  title.className = "title";
  title.textContent = fold.rows[0]["著作の優先タイトル"] ?? "";
  const range = document.createElement("p");
  range.className = "fold-range";
  const count = document.createElement("p");
  count.className = "fold-count";
  body.append(title, range, count);
  addCreators(body, fold.rows[0]); // one 著作's, so the first one's
  summary.append(body);
  details.append(summary);
  foldRows.set(details, [...fold.rows]);
  summarize(details);
  addImages(summary, fold.rows[0]);
  details.addEventListener("toggle", () => {
    if (details.open) drawFoldCards(details);
    // A tap on its summary in the split chooses its first card (design D3);
    // any other opening or closing moves the choice's index.
    if (details.dataset.chooseFirst) {
      delete details.dataset.chooseFirst;
      const first = foldRows.get(details)?.[0];
      if (details.open && first) {
        choose(`copy:${first["個別資料_id"]}`, { scroll: false });
        chosenByOwner();
      }
    } else if (resolved) reconcileChoice();
  });
  return details;
}

// A fold's cards, drawn once: on its first opening, or at once when a redraw
// restores it open.
function drawFoldCards(details) {
  if (details.dataset.drawn) return;
  details.dataset.drawn = "true";
  details.append(...foldRows.get(details).map(renderCard));
  relabelEditions(details);
}

// A fold's summary from its rows still undecided: 「{first}–{last}巻」 and
// 「{n}冊」.
function summarize(details) {
  const rows = foldRows.get(details) ?? [];
  const { first, last } = volumeRange(rows);
  details.querySelector(".fold-range").textContent = t("fold.range")
    .replace("{first}", () => first ?? "")
    .replace("{last}", () => last ?? "");
  details.querySelector(".fold-count").textContent = t("fold.count").replace(
    "{n}",
    () => String(rows.length),
  );
}

function relabelEditions(root) {
  for (const el of root.querySelectorAll("[data-edition]")) {
    el.textContent = editionLabel(el.dataset.edition);
  }
}

// The cover and mark of `row` on `node` (a card or a fold's summary): the
// stored 書影, saved or fetched (cache.js imageSrc), else Amazon's for a 978
// ISBN; the mark last. A missing one leaves no element.
function addImages(node, row) {
  const stored = coverOf(row);
  if (!stored) {
    if (node.matches("article")) addCover(node, row.isbn);
    else {
      const img = amazonImg(row.isbn);
      if (img) {
        img.className = "cover";
        node.prepend(img);
      }
    }
  } else {
    node.querySelector(".cover-box")?.remove();
    imageSrc(stored).then((src) => {
      if (!src) return;
      node.prepend(imageNode(src, "cover"));
    });
  }
  imageSrc(markOf(row)).then((src) => {
    if (src) node.append(imageNode(src, "mark"));
  });
}

function imageNode(src, className) {
  const img = document.createElement("img");
  img.className = className;
  img.src = src;
  img.alt = t(className);
  return img;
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

// A candidate's card, as the shop draws one (triage-layout D4): the title
// with its 巻次, the edition only when it is not 単行本, the 出版社 and
// シリーズ, the short release date and the ISBN, with no field labels; the
// cover left and the mark right. Its buttons are wired by initTriage.
function renderCard(row) {
  const card = $("#candidate-card").content.firstElementChild.cloneNode(true);
  card.dataset.copyId = row["個別資料_id"];
  fillFields(card, row);
  addCreators(card, row);
  addImages(card, row);
  applyLabels(card);
  cardRows.set(card, row);
  return card;
}

// The chosen candidate in the detail pane (design D4): the card's fields,
// with 「発売日」 before the date, the hint and the four actions.
function renderDetail(row) {
  const node = $("#candidate-detail").content.firstElementChild.cloneNode(true);
  node.dataset.copyId = row["個別資料_id"];
  fillFields(node, row);
  addCreators(node, row, { all: true });
  // Undated, the line reads 「発売日未定」 alone.
  if (node.querySelector(".release .undated")) node.querySelector(".release .label").remove();
  addImages(node, row);
  applyLabels(node);
  cardRows.set(node, row);
  return node;
}

// A card's or the pane's [data-field]s from `row`: an empty one removed (an
// undated release kept as 「発売日未定」), the edition only when it isn't
// 単行本, and the title kept with its 巻次.
function fillFields(card, row) {
  for (const el of card.querySelectorAll("[data-field]")) {
    const field = el.dataset.field;
    const value = row[field] ?? null;
    if (field === "release_date" && (value === null || value === "")) {
      // Kept, as 「発売日未定」, for the split's row (ipad-triage-split
      // Gate 2 answer 2); shop.css hides it in one column.
      el.classList.add("undated");
      el.removeAttribute("data-field");
      el.dataset.i18n = "triage.noDate";
    } else if (value === null || value === "" || (field === "edition_type" && value === "単行本")) {
      el.remove();
    } else if (field === "edition_type") {
      el.dataset.edition = value;
      el.textContent = editionLabel(value);
    } else if (field === "release_date") {
      el.dataset.release = value;
      el.textContent = releaseLabel(value, currentLang());
    } else {
      el.textContent = value;
    }
  }
  const imprint = card.querySelector(".imprint");
  if (imprint.children.length === 0) imprint.remove();
  const titleLine = card.querySelector(".title");
  const [name, volume] = ["著作の優先タイトル", "巻次"].map((field) =>
    titleLine.querySelector(`[data-field="${field}"]`),
  );
  if (name && volume) {
    const [head, keep] = titleWithVolume(name.textContent, volume);
    name.textContent = head;
    titleLine.replaceChildren(name, keep);
  }
}

// The candidates still shown: the cards outside a fold, and each fold's
// rows still undecided.
function shownCount() {
  const list = $("#triage-list");
  const cards = [...list.querySelectorAll("article.candidate")].filter(
    (card) => !card.closest("details.fold"),
  ).length;
  const folded = [...list.querySelectorAll("details.fold")].reduce(
    (sum, fold) => sum + (foldRows.get(fold)?.length ?? 0),
    0,
  );
  return cards + folded;
}

function updateCount() {
  const count = shownCount();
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
// From the list's card or the pane's (ipad-triage-split D4): both are
// disabled, the list's card leaves (or its closed fold recounts, its cards
// undrawn), and the choice moves to the item now at its index.
async function decide(row, decision) {
  const id = row["個別資料_id"];
  if (deciding.has(id)) return;
  if (decision === "dismiss" && !window.confirm(confirmText(row))) return;
  const card = $("#triage-list-pane").querySelector(`article.candidate[data-copy-id="${id}"]`);
  const pane = $("#triage-detail").querySelector(`article.candidate-detail[data-copy-id="${id}"]`);
  const buttons = [card, pane].flatMap((node) => [...(node?.querySelectorAll("button") ?? [])]);
  for (const button of buttons) button.disabled = true; // a second tap queues nothing
  deciding.add(id);
  // A load already in flight read the list, or the outbox, before this
  // decision, so it draws nothing (it would bring the card back), nor does
  // a draw owed to a press (#453; triage-robustness D2).
  loadToken += 1;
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
  loaded = loaded.filter((r) => r["個別資料_id"] !== id); // a re-sort leaves it out
  const fold = card ? card.closest("details.fold") : foldHolding(`copy:${id}`);
  const group = (card ?? fold)?.closest("section.group");
  card?.remove();
  if (fold) {
    // The fold recounts; it stays folded with two left until the next load
    // (D6), and goes with none.
    const rows = foldRows.get(fold).filter((r) => r["個別資料_id"] !== id);
    foldRows.set(fold, rows);
    if (rows.length === 0) fold.remove();
    else summarize(fold);
  }
  if (group && !group.querySelector("article.candidate, details.fold")) group.remove();
  updateCount();
  // A load in flight, stale now (loadToken), will mark nothing drawn, so
  // the list as it stands counts as drawn: else, decided in one column
  // just after 新刊 was shown, the split's pane would stay on 「読み込み中…」
  // until the next load (#499). That list may be the previous visit's
  // (triageShown keeps it until an answer replaces it), as the column shows
  // it too, and the decision's own sync reloads it; a list never drawn
  // (candidatesListed false) still waits. markDrawn reconciles the choice.
  if (candidatesListed) markDrawn("candidates");
  else reconcileChoice();
  settleChoice();
  await send();
}

// After an action moves the choice (a decision, or a link or a withdrawal
// from the pane), the decision keys and the pane's buttons wait SETTLE_MS
// (ipad-triage-split D6): a bouncing key sends down, up, down with no
// repeat, and a quick second tap lands on the next item's button, drawn in
// the same place; either would decide the next item too. ↑ and ↓ don't
// wait, and an item the owner chooses (a tap on its row, ↑ or ↓) ends the
// wait: it is the one meant. While it lasts the pane is aria-disabled, so
// VoiceOver (and a test's click) knows its buttons do nothing yet.
const SETTLE_MS = 350;
let movedAt = -Infinity;
let settleTimer = null;
function settleChoice() {
  movedAt = Date.now();
  $("#triage-detail").setAttribute("aria-disabled", "true");
  clearTimeout(settleTimer);
  settleTimer = setTimeout(chosenByOwner, SETTLE_MS);
}
function chosenByOwner() {
  movedAt = -Infinity;
  clearTimeout(settleTimer);
  $("#triage-detail").removeAttribute("aria-disabled");
}
const settling = () => Date.now() - movedAt < SETTLE_MS;

// The split's choice (ipad-triage-split D3): one key, `copy:<個別資料_id>`,
// `add:<op_id>` or `name:<variant id>`, with its index in list order, read
// from the DOM when needed. Remembered on the device in localStorage, not
// IndexedDB (#456).
const CHOICE_KEY = "shop.triageChoice";
let chosen = null;
// Which of 新刊's two parts (要確認 and the candidates) have drawn since it
// was shown; the remembered key is held until both have, then resolved.
const drawn = { check: false, candidates: false };
let resolved = false;
// The key the pane shows, so a re-mark doesn't redraw a candidate.
let paneKey = null;
// 要確認's items for the pane: a key → a function drawing a fresh card.
let checkItems = new Map();

export function setCheckItems(map) {
  checkItems = map;
}

// The key of an article.candidate, #kept > li or #variants > li, else null.
function choiceKeyOf(el) {
  if (el.matches("article.candidate")) return `copy:${el.dataset.copyId}`;
  if (el.matches("#kept > li")) return `add:${el.dataset.opId}`;
  if (el.matches("#variants > li")) return `name:${el.dataset.variantId}`;
  return null;
}

// The items that can be chosen, in list order (design D3): #variants' and
// #kept's items, then each card not inside a closed fold and each closed
// fold. From the list pane only (the pane holds a copy of an item).
function choosable() {
  const pane = $("#triage-list-pane");
  const items = [...pane.querySelectorAll("#variants > li, #kept > li")];
  for (const el of pane.querySelectorAll("#triage-list article.candidate, #triage-list details.fold")) {
    if (el.matches("details.fold")) {
      if (!el.open) items.push(el);
    } else if (!el.closest("details.fold:not([open])")) items.push(el);
  }
  return items;
}

// The closed fold holding the candidate `key`, by its rows (its cards may be
// undrawn).
function foldHolding(key) {
  return [...$("#triage-list-pane").querySelectorAll("#triage-list details.fold:not([open])")].find(
    (fold) => (foldRows.get(fold) ?? []).some((row) => `copy:${row["個別資料_id"]}` === key),
  );
}

// The row `key` is drawn as in the list pane: its card or 要確認 item, or
// the summary of the closed fold holding it.
function shownRow(key) {
  const pane = $("#triage-list-pane");
  const el = [...pane.querySelectorAll("#triage-list article.candidate, #variants > li, #kept > li")].find(
    (item) => choiceKeyOf(item) === key,
  );
  const fold = el ? el.closest("details.fold:not([open])") : foldHolding(key);
  return fold ? fold.querySelector("summary") : (el ?? null);
}

function anchorOf() {
  if (!isSplit() || !chosen) return null;
  const row = shownRow(chosen.key);
  return row ? { key: chosen.key, top: paneOffset(row) } : null;
}

// The list pane's place, read before a redraw of 候補 or 要確認 (design D3),
// and put back after it by keepListPlace: the anchored row back where it
// was, so neither a candidate listed above it nor a change in 要確認's
// height moves the list under the owner's finger (#498).
export const listPlace = anchorOf;

export function keepListPlace(anchor) {
  const row = anchor && shownRow(anchor.key);
  if (row) $("#triage-list-pane").scrollTop += paneOffset(row) - anchor.top;
}

// A row's offset from the top of the list pane, as drawn.
const paneOffset = (row) =>
  row.getBoundingClientRect().top - $("#triage-list-pane").getBoundingClientRect().top;

// The chosen row's mark, in the split only: one column stays as on main,
// with no card that VoiceOver calls current.
function markChosen() {
  const pane = $("#triage-list-pane");
  for (const el of pane.querySelectorAll('[aria-current="true"]')) el.removeAttribute("aria-current");
  if (isSplit() && resolved && chosen) shownRow(chosen.key)?.setAttribute("aria-current", "true");
}

function openFold(fold) {
  drawFoldCards(fold);
  fold.open = true;
}

// Chooses the item `key`: marks its row, draws the pane, and remembers it.
// A key in a closed fold takes the fold's place in the order.
function choose(key, { scroll = true } = {}) {
  const items = choosable();
  let at = items.findIndex((el) => choiceKeyOf(el) === key);
  if (at < 0) at = items.indexOf(foldHolding(key));
  if (at < 0) return;
  chosen = { key, index: at };
  try {
    localStorage.setItem(CHOICE_KEY, JSON.stringify(chosen));
  } catch {
    // No storage (a private window): the choice lasts until a reload.
  }
  markChosen();
  drawPane();
  if (scroll && isSplit()) shownRow(key)?.scrollIntoView({ block: "nearest" });
}

// An item landed on: a closed fold opens to its first card (in the split;
// one column stays as it is), else the item itself.
function chooseItem(el, options) {
  if (!el.matches("details.fold")) {
    choose(choiceKeyOf(el), options);
    return;
  }
  const first = foldRows.get(el)?.[0];
  if (!first) return;
  if (isSplit()) openFold(el);
  choose(`copy:${first["個別資料_id"]}`, options);
}

function remembered() {
  try {
    const stored = JSON.parse(localStorage.getItem(CHOICE_KEY) ?? "null");
    return typeof stored?.key === "string" ? stored : null;
  } catch {
    return null;
  }
}

// After a redraw (design D3): the key still listed is marked again; a key in
// a closed fold stays chosen, the fold opened only when `restoring` (the
// first resolve after 新刊 is shown); a key gone gives way to the item at its
// index, clamped. Restoring reads the remembered choice, or item 0.
function reconcileChoice({ restoring = false } = {}) {
  if (!resolved) {
    drawPane();
    return;
  }
  const items = choosable();
  const from = restoring ? remembered() : chosen;
  const key = from?.key ?? null;
  const scroll = { scroll: restoring };
  // The candidates didn't draw (offline, or an error): a chosen candidate is
  // held, unmarked and not saved over, until they do.
  if (key?.startsWith("copy:") && !candidatesListed) {
    chosen = from;
    markChosen();
    drawPane();
    return;
  }
  if (key && items.some((el) => choiceKeyOf(el) === key)) {
    choose(key, scroll);
    return;
  }
  const fold = key && foldHolding(key);
  if (fold) {
    if (restoring && isSplit()) openFold(fold);
    choose(key, scroll);
    return;
  }
  if (items.length === 0) {
    markChosen();
    drawPane();
    return;
  }
  chooseItem(items[Math.min(Math.max(from?.index ?? 0, 0), items.length - 1)], scroll);
}

// A link or a withdrawal queued from the pane (design question 4): the
// choice moves at once, as after a decision, without waiting for 要確認's
// redraw (a linked name stays listed, reading 送信待ち, until a sync accepts
// it): to the item after it, or the one before when it was the last (a
// closed fold opening to its first card). Only while `key`, the item acted
// on, is still the choice: a press that spanned a sync taking it off the
// list already moved the choice on (design D5).
export function advanceChoice(key) {
  if (!resolved || chosen?.key !== key) return;
  const items = choosable();
  const at = items.findIndex((el) => choiceKeyOf(el) === chosen.key);
  if (at < 0) return; // already gone: the redraw's reconcile chose
  const next = items[at + 1] ?? items[at - 1];
  if (!next) return;
  chooseItem(next, { scroll: false });
  settleChoice();
}

// One of 新刊's parts has drawn: once both have since it was shown, the
// remembered choice is restored; after that each draw reconciles.
export function markDrawn(part) {
  drawn[part] = true;
  if (!drawn.check || !drawn.candidates) {
    drawPane();
    return;
  }
  if (resolved) {
    reconcileChoice();
    return;
  }
  resolved = true;
  reconcileChoice({ restoring: true });
}

// 新刊 shown anew (app.js showPanel): both parts are owed again.
export function triageShown() {
  drawn.check = false;
  drawn.candidates = false;
  resolved = false;
  clearLoadError();
  drawPane({ force: true });
}

// The detail pane, drawn only in the split: the chosen candidate, or a
// 要確認 item (always drawn fresh), or what the list says: offline, still
// loading, or nothing listed.
function drawPane({ force = false } = {}) {
  if (!isSplit()) return;
  const key = resolved ? (chosen?.key ?? null) : null;
  if (!force && key !== null && key === paneKey && key.startsWith("copy:")) return;
  // A press on the pane's button in progress: the draw is owed until it
  // ends, so its click lands on the button it began on (design D5).
  if (panePress.pressing()) {
    paneOwedForce ||= force;
    panePress
      .owe(() => {
        const owedForce = paneOwedForce;
        paneOwedForce = false;
        drawPane({ force: owedForce });
      })
      .catch((error) => console.error(error));
    return;
  }
  const body = $("#triage-detail .detail-body");
  const empty = $("#triage-detail .detail-empty");
  let node = null;
  if (key?.startsWith("copy:")) {
    const row = loaded.find((r) => `copy:${r["個別資料_id"]}` === key);
    if (row && shownRow(key)) node = renderDetail(row);
  } else if (key && shownRow(key)) {
    // A 要確認 item (design D4): its card as 要確認 draws it, alone, with no
    // bar; its buttons work through app.js's handlers on #view-triage.
    const card = checkItems.get(key)?.() ?? null;
    if (card) {
      node = document.createElement("ul");
      node.className = "check-item";
      node.append(card);
    }
  }
  paneKey = node ? key : null;
  body.replaceChildren(...(node ? [node] : []));
  empty.hidden = Boolean(node);
  if (node) return;
  const nothing = choosable().length === 0 || (key?.startsWith("copy:") && !candidatesListed);
  // A load that failed with the server's own error: the pane says what the
  // status line says, not that nothing is left (#497).
  if (nothing && statusShown?.text) {
    delete empty.dataset.i18n;
    empty.textContent = statusShown.text;
    return;
  }
  empty.dataset.i18n =
    loadFailedOffline && nothing ? "triage.offline" : resolved ? "triage.empty" : "loading";
  empty.textContent = t(empty.dataset.i18n);
}

// The width crossing 1100 px (design D7): to wide, the pane is drawn and the
// chosen row scrolled into the list pane; to narrow, the chosen card into
// the document's view. No list redraw either way.
split.addEventListener("change", () => {
  if ($("#view-triage").hidden) return;
  markChosen();
  const row = resolved && chosen ? shownRow(chosen.key) : null;
  if (isSplit()) {
    drawPane({ force: true });
    row?.scrollIntoView({ block: "nearest" });
  } else {
    row?.scrollIntoView({ block: "center" });
  }
});

// The keyboard in the split (design D6), read by `event.code` so the
// layout (US or JIS), Caps Lock and the input source don't matter.
const DECISION_KEYS = { KeyW: "want", KeyL: "queued", KeyR: "research", KeyD: "dismiss" };
// The keys that move the choice, and which way: the arrows, and vi's J and K
// (owner, 2026-12-24).
const MOVE_KEYS = { ArrowDown: 1, ArrowUp: -1, KeyJ: 1, KeyK: -1 };

// Whether a key may act: the split shows 新刊; no dialog or menu is open (a
// window.confirm is modal, so no key reaches the page under one); the focus
// is not in a text field, a select or a contenteditable (the settle form's
// fields too, inside its dialog); no modifier is held (⌘, ⌃ and ⌥ are
// iPadOS's and Safari's; Shift is left alone too); and it is a press, not a
// held key's repeat ("Each press SHALL act at most once"); and not an
// IME's composition key.
// The width is read afresh (isSplit).
function keyMayAct(event) {
  if (!isSplit() || $("#view-triage").hidden) return false;
  if (event.isComposing || event.keyCode === 229) return false; // an IME's key
  if (document.querySelector("dialog[open]")) return false;
  if (!$("#menu").hidden || !$("#sort-menu").hidden) return false;
  if (event.target instanceof Element && event.target.closest("input, textarea, select, [contenteditable]"))
    return false;
  if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return false;
  return !event.repeat;
}

// ↓ and ↑, or vi's J and K, move the choice by one in list order (a closed
// fold opens to its first card), scrolling its row into view; W, L, R and D decide the chosen
// candidate as the pane's buttons do (見送り still asks first), not a 要確認
// item, and not one already being decided. A key never clears the choice.
function onKey(event) {
  if (!keyMayAct(event) || !resolved || !chosen) return;
  const step = MOVE_KEYS[event.code];
  if (step) {
    const items = choosable();
    let at = items.findIndex((el) => choiceKeyOf(el) === chosen.key);
    if (at < 0) at = items.indexOf(foldHolding(chosen.key));
    if (at < 0) return;
    const next = items[at + step];
    if (!next) return;
    event.preventDefault(); // the focused pane would scroll otherwise
    chooseItem(next);
    chosenByOwner();
    return;
  }
  const decision = DECISION_KEYS[event.code];
  if (!decision || !chosen.key.startsWith("copy:") || settling()) return;
  const row = loaded.find((r) => `copy:${r["個別資料_id"]}` === chosen.key);
  if (!row || deciding.has(row["個別資料_id"]) || !shownRow(chosen.key)) return;
  decide(row, decision);
}

// Wires the cards' buttons and, in the split, the taps that choose and the
// keys; app.js calls it once, with its sync.
export function initTriage({ send: sync }) {
  send = sync;
  initSort();
  document.addEventListener("keydown", onKey);
  $("#triage-list").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    const row = cardRows.get(button?.closest("article.candidate"));
    if (row) decide(row, button.dataset.action);
  });
  // Just after an action moved the choice, a tap on the pane's buttons is
  // stopped before any handler, app.js's 要確認 ones included.
  $("#triage-detail").addEventListener(
    "click",
    (event) => {
      if (!settling() || !event.target.closest("button")) return;
      event.stopPropagation();
      event.preventDefault();
    },
    true,
  );
  // The pane's actions (design D4): the same decision, from its card.
  $("#triage-detail").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    const row = cardRows.get(button?.closest("article.candidate-detail"));
    if (row) decide(row, button.dataset.action);
  });
  // A tap on a row chooses it, in the split only (design D2); a tap on a
  // closed fold's summary lets it open, then chooses its first card.
  $("#triage-list-pane").addEventListener("click", (event) => {
    if (!isSplit() || event.target.closest("button, a, input, select, textarea")) return;
    const summary = event.target.closest("details.fold > summary");
    if (summary) {
      if (!summary.parentElement.open) summary.parentElement.dataset.chooseFirst = "true";
      return;
    }
    const row = event.target.closest("article.candidate, #variants > li, #kept > li");
    const key = row && choiceKeyOf(row);
    if (!key) return;
    choose(key, { scroll: false });
    chosenByOwner();
  });
}
