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
  loaded = [];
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

// The labels, edition names, release dates and fold summaries under the
// view, and its status line, in the language now chosen.
export function relabelCandidates() {
  const view = $("#view-triage");
  applyLabels(view);
  for (const el of view.querySelectorAll("[data-edition]")) {
    el.textContent = editionLabel(el.dataset.edition);
  }
  for (const el of view.querySelectorAll("[data-release]")) {
    el.textContent = releaseLabel(el.dataset.release, new Date(), currentLang());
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
  const rows = data.filter((row) => !decided.has(row["個別資料_id"]));
  await readSort();
  if (token !== loadToken) return undefined;
  // A press on a card's button in progress: the draw is owed until it ends,
  // so its click lands on the button it began on (press.js; #453). A
  // decision tapped or a clear made meanwhile makes it stale (decide()).
  if (listPress.pressing()) {
    await listPress.owe(() => {
      if (token === loadToken) show(rows);
    });
    return "ok";
  }
  show(rows);
  return "ok";
}

function show(rows) {
  loaded = rows;
  draw(rows);
}

// The cards' press guard (triage-robustness D1, shared with 買い物リスト).
const listPress = pressGuard($("#triage-list"));

// Draws `rows` into 候補 in the chosen order.
function draw(rows) {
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
}

// The 著作 folded since 新刊 was last shown: one stays folded, however few
// are left, until 新刊 is next shown (ruling, fix round 1), so a sync's
// redraw never unfolds a row under the owner's finger.
const folded = new Set();

// The rows last loaded, which a sort choice redraws without a request.
let loaded = [];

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
  summary.append(body);
  details.append(summary);
  foldRows.set(details, [...fold.rows]);
  summarize(details);
  addImages(summary, fold.rows[0]);
  details.addEventListener("toggle", () => {
    if (details.open) drawFoldCards(details);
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
      el.textContent = releaseLabel(value, new Date(), currentLang());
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
  addImages(card, row);
  applyLabels(card);
  cardRows.set(card, row);
  return card;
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
async function decide(card, decision) {
  const row = cardRows.get(card);
  if (!row) return;
  if (decision === "dismiss" && !window.confirm(confirmText(row))) return;
  const buttons = card.querySelectorAll("button");
  for (const button of buttons) button.disabled = true; // a second tap queues nothing
  const id = row["個別資料_id"];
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
  const fold = card.closest("details.fold");
  const group = card.closest("section.group");
  card.remove();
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
  await send();
}

// Wires the cards' buttons; app.js calls it once, with its sync.
export function initTriage({ send: sync }) {
  send = sync;
  initSort();
  $("#triage-list").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    const card = button?.closest("article.candidate");
    if (card) decide(card, button.dataset.action);
  });
}
