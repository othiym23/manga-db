// The shopping app's boot, views and language toggle (spec client/shopping-pwa;
// design D8, D9, D12). Cached data renders before auth resolves (D12); the
// views are switched by toggling `hidden`, with no hash or pushState (D8).
import {
  AddError,
  addSection,
  chooseAddPublisher,
  chooseSeparateWork,
  chosenStatus,
  knownAdds,
  knownVariants,
  linkVariant,
  listedVariants,
  openSettle,
  ownerCount,
  renderAddRows,
  renderAdds,
  renderVariants,
  retryAdd,
  saveAdd,
  setAddStatus,
  statusChoice,
  withdrawAdd,
} from "./adds.js";
import {
  assuranceView,
  db,
  signIn,
  signOut,
  storedSession,
  verifyCode,
} from "./auth.js";
import {
  cacheImages,
  doujinshiCovers,
  forgetPhotos,
  hasRoom,
  imageKey,
  imagesOf,
  keepKeys,
  OWNED_IMAGE_BYTES,
  ownedImagesOf,
  photoKeys,
  pruneImages,
  snapshot,
} from "./cache.js";
import {
  addBoardIsbn,
  addBoardJan,
  addBoardOther,
  addLocalStore,
  addPlanFee,
  boardCopyTimes,
  boardIsbns,
  boardLineKeys,
  boardMemberPlan,
  boardKeptRead,
  boardMemoryRead,
  boardOthers,
  chooseBoardStore,
  clearClash,
  closePlanForm,
  confirmCount,
  discountEveryLine,
  forgetReceipt,
  dropLocalStores,
  IN_CART,
  labelOf,
  localStores,
  NEW_PLAN,
  NEW_STORE,
  openPlanForm,
  keepSheetFieldShown,
  pickBoardTime,
  placeBoardLines,
  showPlanFeeStatus,
  showPlanLapsed,
  showBoardWhen,
  showPlanStores,
  prefillBoard,
  purchaseSummary,
  readBoard,
  recordPurchase,
  keepReceiptAgain,
  receiptBeingEntered,
  refreshBoard,
  removeBoardIsbn,
  renderBoard,
  resetBoard,
  restoreBoard,
  restoreLocalCart,
  savePlan,
  showBoardNotice,
  tidyAllMoney,
  tidyMoney,
  toggleCart,
} from "./cart.js";
import { initEditor, openEditor, refreshEditor } from "./edit.js";
import { isAdult, refusalField } from "./entry.js";
import { initEntryForm, openBoughtSheet, openEntryForm, unmarkBought } from "./entry-form.js";
import { applyLabels, changeText, currentLang, setLang, t } from "./i18n.js";
import { all, del, get, keys, put } from "./idb.js";
import {
  compareDoujinshi,
  doujinshiRowsFor,
  emptyFilter,
  forgetReveals,
  mergeStores,
  PRESETS,
  renderFilter,
  renderList as listNodes,
  resolveFilter,
  revealCover,
  rowsFor,
  sectionOf,
  setDoujinshiImages,
  storeValue,
} from "./lists.js";
import { pressGuard } from "./press.js";
import { clashKind, fillLabel } from "./receipt.js";
import {
  boardCopy,
  endTextRead,
  isbnFacts,
  lookUpText,
  MAGAZINE_CODE,
  ownedIsbns,
  placeMagazine,
  readBarcodes,
  readText,
  refreshResult,
  scanInto,
  startCamera,
  stopCamera,
  submitTyped,
} from "./scan.js";
import {
  findCopy,
  lineText,
  purchaseStore,
  receiptNodes,
  renderPurchases,
  statusLabel,
} from "./purchases.js";
import { fold, renderCircles, renderResults, searchCircles, searchTitles } from "./search.js";
import {
  attentionList,
  dismissAttention,
  enqueue,
  pendingCount,
  pendingPurchases,
  retryDelay,
  syncNow,
} from "./sync.js";
import {
  advanceChoice,
  clearCandidates,
  initTriage,
  isSplit,
  keepListPlace,
  lastLoadOffline,
  listPlace,
  loadCandidates,
  markDrawn,
  relabelCandidates,
  setCheckItems,
  showCandidatesLoading,
  showCandidatesOffline,
  triageShown,
} from "./triage.js";

const $ = (selector) => document.querySelector(selector);

// What #message shows: a label key (re-rendered on a language toggle), {text}
// for text that comes from elsewhere, or null.
let shownMessage = null;
// The entry form's notice ({key, title}: the photo lost, doujinshi-photo-fixes
// D2), shown after any message until the form next opens, so no other message
// replaces it (review M3).
let formNotice = null;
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
  const main = shownMessage?.key ? t(shownMessage.key) : (shownMessage?.text ?? "");
  // A function, so a "$&" or "$'" in the title isn't read as a pattern (M2).
  const notice = formNotice ? t(formNotice.key).replace("{title}", () => formNotice.title) : "";
  el.textContent = [main, notice].filter(Boolean).join(" ");
  el.hidden = !shownMessage && !formNotice;
}

function relabel() {
  applyLabels();
  showPlanStores();
  showPlanFeeStatus();
  showPlanLapsed();
  showBoardWhen();
  renderMessage();
  renderImages();
  renderStorage();
  renderTitle();
  renderPill();
}

// The menu's storage line (D15 item 6; shop-native-chrome D3): persisted() and the estimate's
// usage, in MB (one decimal under 10). Hidden when the API is missing.
let storageShown = null; // {persisted, usage}, or null
// Whether the last owned pass found too little room (triage-layout D9).
let coversNoRoom = false;

const formatMB = (bytes) => {
  const mb = bytes / 1024 / 1024;
  return `${mb < 10 ? mb.toFixed(1) : Math.round(mb)} MB`;
};

function renderStorage() {
  const line = $("#storage");
  line.hidden = !storageShown;
  if (!storageShown) return;
  line.classList.toggle("warn", !storageShown.persisted || coversNoRoom);
  line.textContent =
    t(storageShown.persisted ? "storagePersistent" : "storageTransient").replace(
      "{used}",
      formatMB(storageShown.usage),
    ) + (coversNoRoom ? ` · ${t("covers.noRoom")}` : "");
}

async function refreshStorage() {
  try {
    const persisted = await navigator.storage.persisted();
    const { usage } = await navigator.storage.estimate();
    storageShown = { persisted: !!persisted, usage: usage ?? 0 };
  } catch {
    storageShown = null; // API missing or refused
  }
  renderStorage();
}

// Views ------------------------------------------------------------------

// The repeat sync while an add waits (scheduleRepeat, shop-adds-polish D6).
let repeatTimer = null;
// The retry after an offline pass (scheduleRetry, offline-retry D1, D2):
// `retryStep` is the index, in sync.js's RETRY_DELAYS_MS, of the delay last
// set; a pass the retry runs that ends offline sets the one after it.
let retryTimer = null;
let retryStep = 0;

// The scan button (Gate 4 changes): shown on the app view, except on the
// scan view, which it would cover and which it opens, and on 新刊,
// where there is nothing to scan (unified-app D4).
let appView = false;
let panelShown = "list";
// The last view shown is kept in prefs (unified-app D14). Nothing is written
// until boot() has read it: the module's own first showPanel("list") would
// otherwise overwrite it. `pendingPanel` is boot's choice for the first panel,
// shown by route() when no cached list showed it first.
let viewRestored = false;
let pendingPanel = null;
// Kept in localStorage, written as it is shown: an IndexedDB write waits
// behind any other (WebKit runs one readwrite transaction at a time), and
// one still waiting when the app closes is lost (triage-robustness D4).
// Before this change it was the prefs row "view": boot reads that only while
// localStorage has none, and deletes it once read (rememberedView).
const VIEW_KEY = "shop.view";
// Hidden too while a text field has focus (shop-native-chrome D5): an input
// that takes typing, or a textarea. A select, a checkbox or a date opens a
// picker, not the keyboard. The field itself is kept: WebKit fires no
// focusout when a focused field is removed (a 会計 line taken out of the
// cart), so it counts only while it is still in the page and focused.
let typingField = null;
const TYPED =
  "textarea, input:not([type=checkbox], [type=radio], [type=button], [type=submit], [type=reset], [type=range], [type=color], [type=file], [type=hidden], [type=image], [type=date], [type=time], [type=datetime-local], [type=month], [type=week])";
function showScanButton() {
  const typing = typingField?.isConnected && document.activeElement === typingField;
  $("#scan-fab").hidden =
    !appView ||
    typing ||
    panelShown === "scan" ||
    panelShown === "triage" ||
    panelShown === "doujinshi"; // over 「送信」 (doujinshi-entry D13)
}
document.addEventListener("focusin", (event) => {
  const field = event.target;
  typingField = field instanceof Element && field.matches(TYPED) ? field : null;
  showScanButton();
});
document.addEventListener("focusout", () => {
  typingField = null;
  showScanButton();
});

// The header names the view shown (shop-native-chrome D1), 新刊 with its
// count (triage.js fills #title-count), and 「漫画女神」 on the sign-in views.
const VIEW_TITLES = {
  list: "menuList",
  search: "search",
  checkout: "checkout",
  purchases: "purchases",
  triage: "menuTriage",
  scan: "scan",
  doujinshi: "addDoujinshi",
};
function renderTitle() {
  const inApp = !$("#app").hidden;
  $("#view-title").textContent = t(inApp ? VIEW_TITLES[panelShown] : "appName");
  $("#title-count").hidden = !inApp || panelShown !== "triage";
}

// The status pill (shop-native-chrome D2): one state, the first that holds,
// or none: writes refused (要確認 N), offline (with the waiting count),
// storage run out in the last image run (容量不足), or writes and adds
// waiting past WAITING_PILL_MS (送信待ち N), so a normal send never shows
// it. Tapping it opens the menu, which has the detail.
const WAITING_PILL_MS = 2000;
let offline = false;
let refusedCount = 0;
let waitingCount = 0;
let waitingLong = false;
let waitingTimer = null;

function setOffline(value) {
  offline = value;
  renderPill();
}

function setWaiting(count) {
  waitingCount = count;
  if (count === 0) {
    clearTimeout(waitingTimer);
    waitingTimer = null;
    waitingLong = false;
  } else if (waitingTimer === null && !waitingLong) {
    waitingTimer = setTimeout(() => {
      waitingTimer = null;
      waitingLong = true;
      renderPill();
    }, WAITING_PILL_MS);
  }
}

function pillState() {
  if ($("#app").hidden) return null;
  if (refusedCount > 0) {
    return ["attention", t("pill.attention").replace("{n}", refusedCount)];
  }
  if (offline) {
    const text = t("pill.offline");
    return ["offline", waitingCount > 0 ? `${text} · ${waitingCount}` : text];
  }
  if (imagesShown?.key === "imagesFull") return ["storage", t("pill.storageFull")];
  if (waitingCount > 0 && waitingLong) {
    return ["waiting", t("pill.waiting").replace("{n}", waitingCount)];
  }
  return null;
}

// #pill-status announces each change of the pill's text (and its going),
// written only when it changes, so a redraw is not announced again.
function renderPill() {
  const pill = $("#status-pill");
  const state = pillState();
  pill.hidden = !state;
  const announce = $("#pill-status");
  const text = state ? state[1] : "";
  if (announce.textContent !== text) announce.textContent = text;
  if (!state) {
    delete pill.dataset.state;
    return;
  }
  pill.dataset.state = state[0];
  pill.querySelector(".capsule").textContent = state[1];
}

// The top level: "signin", "otp", "otp-missing" (no factor) or "app".
function showView(view, message = "") {
  rendered = true;
  const app = view === "app";
  if (!app) stopTimers();
  if (!app) $("#list").replaceChildren(); // no titles behind a form
  if (!app) clearCandidates();
  // A modal sheet left open would keep the sign-in form inert.
  if (!app && $("#plan-sheet").open) closePlanForm();
  $("#signin").hidden = view !== "signin";
  $("#otp").hidden = view !== "otp";
  $("#app").hidden = !app;
  // A form keeps body's column even when 新刊 was the last panel (D1).
  document.documentElement.dataset.panel = app ? panelShown : view;
  appView = app;
  showScanButton();
  $("#signout").hidden = view === "signin";
  // The menu's views and 同期 are the app's; on the sign-in forms it holds
  // only the language entries (shop-purchase-list D8).
  for (const el of document.querySelectorAll("#menu [data-menu], #menu-sync")) {
    el.hidden = !app;
  }
  closeMenu();
  if (!app) offline = false;
  if (!app) setImages(null);
  renderTitle();
  renderPill();
  setMessage(message);
}

// Inside the app: the list, or one of the menu's views, or the scan view
// (the scan button; Gate 4 changes). The 会計 board takes the
// store filter's 小売店 and the time as it opens; the scan view starts the
// camera, and leaving it stops the camera at once, so the light goes out
// (shop-adds-polish D10, #332).
function showPanel(name) {
  closeMenu();
  hideUndoBar(); // its card is no longer in view (undo-bar D7)
  if (name === "checkout") prefillBoard(filter);
  endTextRead(); // the scan view opens on barcodes (shop-read-printed-isbn D4)
  if (name !== "scan") stopCamera();
  for (const panel of document.querySelectorAll("[data-view-panel]")) {
    panel.hidden = panel.dataset.viewPanel !== name;
  }
  // A cover shown clear blurs again in another view (owner, Gate 4).
  if (name !== panelShown) forgetReveals();
  panelShown = name;
  // For shop.css: the split at 1100 px is 新刊's alone (ipad-triage-split D1).
  document.documentElement.dataset.panel = name;
  if (viewRestored) {
    try {
      localStorage.setItem(VIEW_KEY, name === "triage" || name === "checkout" ? name : "list");
    } catch {
      // No storage (a private window): the next launch opens on the list,
      // or on what the old prefs row still says.
    }
  }
  showScanButton();
  renderTitle();
  for (const entry of document.querySelectorAll("#menu [data-menu]")) {
    if (entry.dataset.menu === name) entry.setAttribute("aria-current", "page");
    else entry.removeAttribute("aria-current");
  }
  // Once the panel is shown: scan.js drops a stream that arrives off it.
  if (name === "scan") startCamera();
  if (name === "search") renderSearch();
  // 新刊 is read live each time it is shown (unified-app D3); before the
  // session is known it only says it is loading.
  if (name === "triage") {
    triageShown(); // the split's choice waits for both parts (ipad-triage-split D3)
    renderOwnerLists();
    if (appView) loadCandidates({ shown: true });
    else showCandidatesLoading();
  }
  // The purchases view lists the refused purchases itself (D9).
  $("#attention").hidden =
    name === "purchases" || $("#attention ul").children.length === 0;
  if (name === "purchases") renderPurchases($("#purchase-list"));
}

// The header menu (shop-purchase-list D8): the WAI-ARIA disclosure pattern,
// a button with aria-expanded and aria-controls, not role="menu". Opening
// focuses the first entry shown. It closes when an entry is chosen, on
// Escape (focus back to the button), on a tap or a Tab outside it, and on
// any showPanel or showView. Focus leaving for nowhere (a tap on a button
// Safari does not focus) is not "outside": the tap's click still lands.
function openMenu() {
  $("#menu").hidden = false;
  $("#menu-button").setAttribute("aria-expanded", "true");
  $("#status-pill").setAttribute("aria-expanded", "true");
  [...$("#menu").querySelectorAll("button")].find((b) => !b.hidden)?.focus();
}

function closeMenu() {
  $("#menu").hidden = true;
  $("#menu-button").setAttribute("aria-expanded", "false");
  $("#status-pill").setAttribute("aria-expanded", "false");
}

$("#menu-button").addEventListener("click", () => {
  if ($("#menu").hidden) openMenu();
  else closeMenu();
});
// The header's height as --header-height, for what sits under it: the
// menu's height (shop-native-chrome, design Risks: the bar wraps at 320 px
// in English, so it is measured, not a constant).
new ResizeObserver(([entry]) => {
  const height = entry.target.getBoundingClientRect().height;
  document.documentElement.style.setProperty("--header-height", `${height}px`);
}).observe(document.querySelector("header"), { box: "border-box" });
// 候補's heading's height as --section-head-height, for the group headings
// that stick under it (triage-layout D5, Risks).
new ResizeObserver(([entry]) => {
  const height = entry.target.getBoundingClientRect().height;
  document.documentElement.style.setProperty("--section-head-height", `${height}px`);
}).observe(document.querySelector("#triage-candidates > .section-head"), { box: "border-box" });

$("#status-pill").addEventListener("click", () => {
  if ($("#menu").hidden) openMenu();
});
$("#menu").addEventListener("click", (event) => {
  const entry = event.target.closest("button");
  if (!entry) return;
  if (entry.dataset.menu) showPanel(entry.dataset.menu);
  if (entry.dataset.lang) chooseLang(entry.dataset.lang);
  closeMenu(); // sign-out runs its own listener
  // The entry was removed from view with the menu, so focus would drop to
  // <body>: it goes to the shown view's heading, else its first control.
  const shown = document.querySelector("[data-view-panel]:not([hidden])");
  const heading = shown?.querySelector("h2:not([hidden])");
  if (heading) heading.tabIndex = -1;
  (heading ?? shown?.querySelector("button, input, select, a[href]"))?.focus();
});
$("#menu-wrap").addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || $("#menu").hidden) return;
  closeMenu();
  $("#menu-button").focus();
});
$("#menu-wrap").addEventListener("focusout", (event) => {
  const to = event.relatedTarget;
  if (to && !$("#menu-wrap").contains(to)) closeMenu();
});
document.addEventListener("click", (event) => {
  if ($("#menu").hidden) return;
  if ($("#menu-wrap").contains(event.target) || $("#status-pill").contains(event.target)) {
    return;
  }
  closeMenu();
});

$("#scan-fab").addEventListener("click", () => {
  scanInto(null); // the scan button looks volumes up, as スキャン did
  showPanel("scan");
  // The button hides on the scan view: focus goes to the view's heading,
  // not <body> (review M7). Not the ISBN field: on a phone that would open
  // the keyboard over the camera.
  const heading = $("#view-scan h2");
  heading.tabIndex = -1;
  heading.focus();
});

// The list: the chosen preset over the snapshot, under the store filter
// (lists.js). Both are kept in prefs on this device and never sent.
let preset = "want";
let filter = emptyFilter();

// A redraw replaces every card, so while a press on the list is in progress
// a redraw is owed instead, and runs once the press ends (press.js;
// cart-tap-race D1–D3). The press is checked where a redraw writes, after its
// reads, since a press may begin while they run; and only the latest redraw
// writes. Callers await the owed redraw's count as they would their own.
const listPress = pressGuard($("#list"));
let drawing = 0; // the latest redraw's number
let latestDraw = null; // and its promise

// What lists.js draws 同人誌 covers from (shop-doujinshi-covers D2, D4, D5),
// read afresh before each draw: the main covers, the photos waiting in the
// outbox and in 要確認, and the 成人指定. A photo no longer waiting gives up
// its object URL.
async function loadDoujinshiImages() {
  const [covers, ratings, outbox, attention] = await Promise.all([
    snapshot("同人誌_書影"),
    snapshot("成人指定"),
    all("outbox"),
    all("attention"),
  ]);
  const photos = photoKeys([...outbox, ...attention]);
  forgetPhotos(new Set(photos.values()));
  setDoujinshiImages({
    covers: doujinshiCovers(covers),
    photos,
    adult: (name) => isAdult(name, ratings),
  });
}

function renderList() {
  if (listPress.pressing()) return listPress.owe(renderList);
  drawing += 1;
  latestDraw = drawList(drawing);
  return latestDraw;
}

async function drawList(draw) {
  await loadDoujinshiImages();
  const [
    copies,
    storeRows,
    sections,
    terms,
    publishers,
    series,
    doujinshi,
    circles,
    programs,
    programRates,
    programStores,
    programMembers,
    programFees,
  ] = await Promise.all(
      [
        "shop_copy",
        "小売店",
        "小売店_売場",
        "統制語",
        "出版社",
        "シリーズ",
        "doujinshi_purchase_list",
        "サークル",
        "discount_program",
        "discount_program_rate",
        "discount_program_store",
        "discount_program_member_number",
        "discount_program_fee",
      ].map(snapshot),
    );
  // The 小売店 rows and the stores added on this device (D16). One whose row
  // has arrived gives way to it, here and in a saved filter.
  const { stores, replaced } = mergeStores(storeRows, await localStores());
  if (replaced.size > 0) {
    await dropLocalStores(new Set(replaced.keys()));
    if (replaced.has(filter.store)) {
      filter = { ...filter, store: replaced.get(filter.store) };
      await put("prefs", filter, "filter");
    }
  }
  // Only the latest redraw writes, and none while a press is in progress.
  if (draw !== drawing) return latestDraw;
  if (listPress.pressing()) return listPress.owe(renderList);
  filter = resolveFilter(filter, stores, sections);
  const inPreset = rowsFor(preset, copies, emptyFilter());
  renderFilter(filter, { rows: inPreset, stores, sections, terms, publishers, series });
  const rows = rowsFor(preset, copies, filter);
  const books = doujinshiRowsFor(preset, doujinshi, circles);
  // A focused card button keeps focus across the redraw, on the same button
  // of the same copy's new card (undo-bar D5: the returned card's
  // 「購入済みにする」 stays focused through the sync's redraw).
  const focused = document.activeElement?.closest?.("#list article.card button[class]");
  const refocus = focused && {
    id: focused.closest("article.card").dataset.copyId,
    cls: focused.classList[0],
  };
  $("#list").replaceChildren(listNodes(preset, rows, books));
  if (refocus) {
    $(`#list article.card[data-copy-id="${refocus.id}"] button.${refocus.cls}`)?.focus({
      preventScroll: true,
    });
  }
  $("#empty").hidden = rows.length + books.length > 0;
  $("#add-doujinshi").hidden = preset !== "market";
  const doujinshiInMarketOrder = [...doujinshi].sort(compareDoujinshi(circles));
  await boardMemoryRead();
  await boardKeptRead(); // the receipt kept across a reload (till-safety D3)
  const isbnLines = await boardIsbns();
  renderBoard(copies, stores, filter, isbnLines, doujinshiInMarketOrder, replaced, {
    others: await boardOthers(),
    plans: {
      programs,
      rates: programRates,
      stores: programStores,
      members: programMembers,
      fees: programFees,
    },
    owned: await ownedIsbns(),
    facts: await isbnFacts(isbnLines.map((line) => line.isbn ?? line.jan)),
    times: await boardCopyTimes(),
  });
  // Set with the list, so aria-pressed means the preset's list is shown.
  for (const button of document.querySelectorAll("#presets button")) {
    button.setAttribute("aria-pressed", String(button.dataset.preset === preset));
  }
  // The redraw may remove a focused field (a 会計 line out of the cart)
  // without a focusout: the scan button is shown again (D5).
  showScanButton();
  return rows.length + books.length;
}

async function setFilter(next) {
  filter = next;
  await put("prefs", filter, "filter");
  await renderList();
}

$("#presets").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-preset]");
  if (!button) return;
  // A cover shown clear blurs again under another preset (owner, Gate 4).
  if (button.dataset.preset !== preset) forgetReveals();
  preset = button.dataset.preset;
  await put("prefs", preset, "preset");
  await renderList();
});

$("#store").addEventListener("change", (event) => {
  const store = storeValue(event.target.value);
  setFilter({ ...filter, store, section: null });
});

$("#section").addEventListener("change", async (event) => {
  const id = Number(event.target.value);
  const row = (await snapshot("小売店_売場")).find((section) => section.id === id);
  setFilter({ ...filter, section: row ? sectionOf(row) : null });
});

$("#free").addEventListener("click", (event) => {
  const chip = event.target.closest("button.chip");
  if (!chip) return;
  const { kind } = chip.closest("[data-kind]").dataset;
  const id = Number(chip.dataset.id);
  const chosen = filter.free[kind];
  const free = {
    ...filter.free,
    [kind]: chosen.includes(id) ? chosen.filter((x) => x !== id) : [...chosen, id],
  };
  setFilter({ ...filter, free });
});

$("#clear-filter").addEventListener("click", () => setFilter(emptyFilter()));

// 「カゴに入れる」 or 「カゴの中 ✓」: queued from the status the card shows
// (cart.js), drawn at once from the local change, then sent. Delegated from
// #app, so a card in a scan or search result works as the list's does (#268),
// and the list and the results are redrawn together.
$("#app").addEventListener("click", async (event) => {
  const button = event.target.closest("article.card button.cart");
  if (!button) return;
  const card = button.closest("article.card");
  const row = await findCopy(Number(card.dataset.copyId));
  if (!row) return;
  button.disabled = true;
  let queued;
  try {
    queued = await toggleCart({ ...row, status: card.dataset.status });
  } catch (error) {
    button.disabled = false; // not queued (a quota error, say): tap again
    throw error;
  }
  if (queued === null) return;
  await renderList();
  await refreshResult();
  if (!$("#view-search").hidden) await renderSearch();
  await sync();
});

// The card editor (edit.js; shop-card-edit D4, D4a): a tap on a card, or on
// 検索's 同人誌 row, marked as opening it (lists.js editable), that isn't on
// its cover or mark (the full-size view keeps those), a control or a link.
// A redraw that moves another card under the finger opens nothing (#457):
// the copy under `pointerdown` is remembered, and a click on another copy is
// ignored; a click with no press before it (assistive technology) opens.
const EDIT_OPENER = 'article.card[aria-haspopup="dialog"], li[data-edit-copy][aria-haspopup="dialog"]';
const NOT_EDIT = "img, button, a, input, label, select, textarea, summary, [role=button]";
let pressedCopy; // undefined: no press since the last click; null: not on a card

function editOpener(target) {
  if (!(target instanceof Element) || target.closest(NOT_EDIT)) return null;
  const opener = target.closest(EDIT_OPENER);
  return opener && !opener.closest("#view-triage") ? opener : null;
}

const openerCopy = (opener) => Number(opener.dataset.editCopy ?? opener.dataset.copyId);

$("#app").addEventListener("pointerdown", (event) => {
  const opener = editOpener(event.target);
  pressedCopy = opener ? openerCopy(opener) : null;
});
// A press the browser takes back (a touch that became a scroll) sends no
// click: forget it, or the next click with no press (VoiceOver) on another
// card would be ignored once.
$("#app").addEventListener("pointercancel", () => {
  pressedCopy = undefined;
});
$("#app").addEventListener("click", (event) => {
  const pressed = pressedCopy;
  pressedCopy = undefined;
  const opener = editOpener(event.target);
  if (!opener) return;
  const id = openerCopy(opener);
  if (pressed !== undefined && pressed !== id) return;
  openEditor(id, { from: opener });
});
$("#app").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" && event.key !== " ") return;
  const opener = event.target instanceof Element && event.target.matches(EDIT_OPENER)
    ? event.target
    : null;
  if (!opener || opener.closest("#view-triage")) return;
  event.preventDefault();
  openEditor(openerCopy(opener), { from: opener });
});
initEditor({
  refresh: async () => {
    await renderList();
    await refreshResult();
    if (!$("#view-search").hidden) await renderSearch();
  },
  send: () => sync(),
  // After 保存: the undo bar, with what changed or where the copy went
  // (D9, D10). Its undo is null for a 新刊 decision, which has none.
  saved: ({ title, label, labelKey, undo }) =>
    showUndoBar({
      title,
      label,
      labelKey,
      button: undo ? { key: "undo", className: "undo" } : null,
      undo,
    }),
});

// The 会計 board. The store, time, currency, tax rate and 「価格は税抜」,
// once set by the owner, are kept until the purchase is recorded (choosing
// 「新しい店…」 sets nothing until the store is added); a money field is
// tidied as ¥1,430 or $87.93 when left, and all of them when the currency is
// switched.
const setsBoard = (el) =>
  el.matches("select, input[type=datetime-local], [data-touch]") &&
  !el.closest("#plan-form") &&
  !(el.id === "board-store" && el.value === NEW_STORE) &&
  !(el.id === "board-plan" && el.value === NEW_PLAN);

// The tax rate (D23): a rate typed is the owner's, so it loses the 計算値
// mark; one emptied asks for the calculated rate, once the field is left
// (never mid-typing).
$("#board").addEventListener("input", (event) => {
  if (setsBoard(event.target)) event.target.dataset.touched = "1";
  if (event.target.name === "tax_rate") delete event.target.dataset.calculated;
  refreshBoard();
});
$("#board").addEventListener("change", (event) => {
  if (event.target.matches("input.money")) tidyMoney(event.target);
  if (setsBoard(event.target)) event.target.dataset.touched = "1";
  if (event.target.name === "tax_rate" && event.target.value.trim() === "") {
    event.target.dataset.calculated = "1";
  }
  // Another store has no purchase at the refused time (#307).
  if (event.target.id === "board-store" && setsBoard(event.target)) clearClash();
  if (event.target.id === "board-currency") tidyAllMoney();
  refreshBoard();
});

// 「新しい店…」 (design D16, receipt-details D9): choosing it opens the
// fields for the English name, Japanese name, branch and country; 「追加」
// keeps the store on this device and chooses it on the board, and
// 「キャンセル」 puts back the store chosen before, as it was (#244).
$("#board-store").addEventListener("change", (event) => {
  const adding = event.target.value === NEW_STORE;
  $("#new-store").hidden = !adding;
  if (adding) $("#new-store input[name=new_store_english]").focus();
  else event.target.dataset.before = event.target.value;
});

async function addStoreFromBoard() {
  const field = (name) => $(`#new-store [name=${name}]`);
  const english = field("new_store_english");
  const id = await addLocalStore(
    {
      english_name: english.value,
      japanese_name: field("new_store_japanese").value,
      store_location: field("new_store_location").value,
      country: field("new_store_country").value,
    },
    await snapshot("小売店"),
  );
  english.setAttribute("aria-invalid", String(id === null));
  if (id === null) {
    english.focus();
    return;
  }
  for (const name of ["new_store_english", "new_store_japanese", "new_store_location"]) {
    field(name).value = "";
  }
  field("new_store_country").value = "jp";
  $("#new-store").hidden = true;
  chooseBoardStore(id);
  await renderList();
}

$("#add-store").addEventListener("click", addStoreFromBoard);
$("#new-store").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.isComposing) return;
  if (event.target.tagName !== "INPUT") return; // キャンセル's Enter is its own
  event.preventDefault(); // not the board's submit
  addStoreFromBoard();
});
$("#cancel-store").addEventListener("click", () => {
  const select = $("#board-store");
  $("#new-store").hidden = true;
  select.value = select.dataset.before ?? "";
  refreshBoard();
});

// The plan menu (discount-plan D4, D5): 「新しいプラン…」 opens the plan form
// empty, and 「編集」 with the chosen plan; 「保存」 saves it online, and
// 「キャンセル」 puts back the plan chosen before. Choosing another plan
// closes the form.
$("#board-plan").addEventListener("change", (event) => {
  const menu = event.target;
  if (menu.value === NEW_PLAN) {
    openPlanForm(null);
    return;
  }
  menu.dataset.before = menu.value;
  if ($("#plan-sheet").open) closePlanForm();
});
$("#edit-plan").addEventListener("click", () => openPlanForm($("#board-plan").value));
// The sheet's dismiss gesture and Escape are 「キャンセル」 (shop-checkout-polish
// D6): the board keeps what was typed on it.
$("#plan-sheet").addEventListener("cancel", (event) => {
  event.preventDefault();
  closePlanForm();
});
// A tap outside the sheet (on its backdrop: the dialog itself is the
// target, its fieldset filling it) is 「キャンセル」 too: iOS gives a dialog
// no dismiss gesture of its own (D6).
$("#plan-sheet").addEventListener("click", (event) => {
  if (event.target === event.currentTarget) closePlanForm();
});
// The focused field kept above the keyboard (cart.js keepSheetFieldShown).
$("#plan-sheet").addEventListener("focusin", () => requestAnimationFrame(keepSheetFieldShown));
$("#plan-stores").addEventListener("toggle", () => requestAnimationFrame(keepSheetFieldShown));
// 「日時」: a click on the input over the text opens the picker (D2).
$("#board-time").addEventListener("click", pickBoardTime);

let savingPlan = false;
async function savePlanFromBoard() {
  if (savingPlan) return;
  savingPlan = true;
  try {
    const saved = await savePlan();
    // A period changed on another device: the tables were read again, and
    // the form stays open with the refusal for the owner to reopen.
    if (saved === "stale") await renderList();
    if (saved !== true) return;
    closePlanForm();
    await renderList();
  } finally {
    savingPlan = false;
  }
}

$("#plan-stores").addEventListener("change", showPlanStores);
$("#add-plan-fee").addEventListener("click", addPlanFee);
$("#save-plan").addEventListener("click", savePlanFromBoard);
$("#cancel-plan").addEventListener("click", () => closePlanForm());
$("#plan-form").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.isComposing) return;
  if (event.target.tagName !== "INPUT" || event.target.type === "checkbox") return;
  event.preventDefault(); // not the board's submit
  savePlanFromBoard();
});

// 「＋ その他の明細」: an uncatalogued line (a bag, goods, a magazine, a
// 同人誌 with no record), its label to be typed. The new line is focused
// after its redraw only if the owner hasn't moved on meanwhile (till-safety
// D1, #441): a pointerdown or focusin elsewhere is a tap on another field
// (or on the field that has the focus, which fires no focusin), and an input
// is typing in the field that kept the focus (Safari doesn't focus a tapped
// button).
$("#add-other").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  let moved = false;
  const watch = (seen) => {
    if (!button.contains(seen.target)) moved = true;
  };
  const events = ["pointerdown", "focusin", "input"];
  for (const type of events) document.addEventListener(type, watch, true);
  let key;
  try {
    key = await addBoardOther();
    await renderList();
  } finally {
    for (const type of events) document.removeEventListener(type, watch, true);
  }
  if (moved) return;
  document
    .querySelector(`#board-lines li[data-line-key="${key}"] [data-field="label"]`)
    ?.focus();
});

// 「割引を全明細に」 (D13).
$("#apply-discount").addEventListener("click", () => discountEveryLine());

// 「＋ スキャンして追加」: the next scanned or typed ISBN goes on the board,
// and the board is shown again. A listed copy of it not yet in the cart is
// put in the cart, as its card's 「カゴに入れる」 would (D26); otherwise it
// becomes an ISBN-only line, its price blank. A further copy of an ISBN (a
// line of it on the board, or a copy of it in the cart) asks first, with
// `confirmAnotherCopy`; cancel adds nothing. The board marks a line 複本 for
// an owned volume, with no dialog (D13). A magazine's 491 code is classified
// from the snapshot (shop-magazines D11): one issue placed, catalogued or
// creatable, is taken as an ISBN is (its listed copy, else a `jan` line);
// anything else is an uncatalogued `magazine` line with the code and, when
// the code names them, the magazine and 年月次 as its label. Nothing asks
// which issue a shared code is.
$("#scan-to-board").addEventListener("click", () => {
  scanInto(async (isbn) => {
    const magazine = MAGAZINE_CODE.test(isbn) ? await placeMagazine(isbn) : null;
    if (magazine && !magazine.placed) {
      await addBoardOther(undefined, { kind: "magazine", code: isbn, label: magazine.label });
      await renderList();
      showPanel("checkout");
      showBoardNotice(null);
      return;
    }
    const held = await confirmCount(isbn);
    if (held > 0 && !window.confirm(t("confirmAnotherCopy").replace("{n}", held))) {
      showPanel("checkout");
      return;
    }
    const copy = await boardCopy(isbn, magazine?.id);
    if (copy) await toggleCart(copy);
    else if (magazine) await addBoardJan(isbn, magazine.label);
    else await addBoardIsbn(isbn);
    await renderList();
    showPanel("checkout");
    showBoardNotice(null);
    if (copy) await sync();
  });
  resetIsbnField();
  showPanel("scan");
});

// A magazine issue's line from its lookup result (shop-magazines D11), as
// the board's own scan takes it: a line by its code when the code places
// exactly one issue; else an uncatalogued magazine line with its code, which
// record_purchase takes, never a line it would refuse as not_placeable.
// `label` is the issue the result named.
async function addBoardIssue(code, label) {
  const magazine = await placeMagazine(code);
  if (magazine.placed) await addBoardJan(code, label || magazine.label);
  else await addBoardOther(undefined, { kind: "magazine", code, label: label || magazine.label });
}

// 「カゴに入れる」 on an owned volume's or issue's lookup result: one dialog,
// whatever else it would ask, then an ISBN line, or a magazine issue's line
// (addBoardIssue), and the board (D13).
document.addEventListener("shop:cart-owned", async (event) => {
  const { code, label } = event.detail;
  const issue = MAGAZINE_CODE.test(code);
  const held = await confirmCount(code);
  const ask =
    t(issue ? "confirmCartOwnedIssue" : "confirmCartOwned") +
    (held > 0 ? `\n${t("confirmAnotherCopy").replace("{n}", held)}` : "");
  if (!window.confirm(ask)) return;
  if (issue) await addBoardIssue(code, label ?? "");
  else await addBoardIsbn(code);
  await renderList();
  showPanel("checkout");
  showBoardNotice(null);
});

// 「カゴに入れる」 on an uncatalogued issue's result (shop-magazines D10): a
// line for it on the board (addBoardIssue), created in the database only
// when the purchase is recorded. A further copy of it asks first (D13).
document.addEventListener("shop:cart-issue", async (event) => {
  const { code, label } = event.detail;
  const held = await confirmCount(code);
  if (held > 0 && !window.confirm(t("confirmAnotherCopy").replace("{n}", held))) return;
  await addBoardIssue(code, label);
  await renderList();
  showPanel("checkout");
  showBoardNotice(null);
});

// 「欲しい」 on an uncatalogued issue's result (shop-magazines D10): queued
// as `issue_want`, {code}, and sent; `label` ({magazine} {年月次}) names it
// in 要確認 if the server refuses. The copy appears from the next snapshot.
document.addEventListener("shop:want-issue", async (event) => {
  const { code, label } = event.detail;
  await enqueue("issue_want", { code }, () => {}, { label });
  await sync();
});

// The ISBN field (design D17, #279): it starts as 9784 (most of what the
// owner types is a Japanese ISBN), the caret after it, and is back at 9784
// after each ISBN taken; a refused code stays to be fixed. × empties it, for
// a 979 ISBN or a magazine code.
const ISBN_START = "9784";
// Where text is about to be inserted into the untouched field (its caret,
// nothing selected), from beforeinput; null otherwise.
let insertAt = null;

function caretToEnd(field) {
  const end = field.value.length;
  field.setSelectionRange(end, end);
}

function resetIsbnField() {
  const field = $("#isbn-input");
  field.value = ISBN_START;
  if (document.activeElement === field) caretToEnd(field);
}

$("#isbn-input").addEventListener("focus", (event) => {
  const field = event.currentTarget;
  if (field.value !== ISBN_START) return;
  caretToEnd(field);
  // iOS places the caret where the field was tapped, after focus. A
  // selection made meanwhile (select-all, to replace the text) is kept.
  setTimeout(() => {
    const collapsed = field.selectionStart === field.selectionEnd;
    if (field.value === ISBN_START && collapsed) caretToEnd(field);
  });
});

// A paste, or Live Text's insertion, into the untouched field: more than
// one character inserted at its caret replaces its 9784, so the 9784 is
// never glued to the text (shop-read-printed-isbn D3; Live Text inserts
// into a number-pad field too, design "Device findings" (c)). A key
// typed, or text put over a selection, is left as it is.
// An IME's marked text, not yet chosen (keyCode 229: older WebKit's IME
// keys); neither field acts on it.
const composing = (event) => event.isComposing || event.keyCode === 229;

$("#isbn-input").addEventListener("beforeinput", (event) => {
  const field = event.currentTarget;
  const untouched = field.value === ISBN_START;
  const caret = field.selectionStart === field.selectionEnd;
  // Only an insertion (a paste, Live Text, dropped text), never an undo or a
  // composition (review, Minors 3, 4).
  const insertion = event.inputType?.startsWith("insert") && !composing(event);
  insertAt = untouched && caret && insertion ? field.selectionStart : null;
});
$("#isbn-input").addEventListener("input", (event) => {
  const field = event.currentTarget;
  const at = insertAt;
  insertAt = null;
  if (composing(event)) return;
  const added = field.value.length - ISBN_START.length;
  if (at === null || added <= 1) return;
  field.value = field.value.slice(at, at + added);
  caretToEnd(field);
});

$("#isbn-clear").addEventListener("click", () => {
  const field = $("#isbn-input");
  field.value = "";
  field.focus();
});

// A typed ISBN, in any form isbn_normalize takes (scan.js).
$("#isbn-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (submitTyped(event.currentTarget.isbn.value)) resetIsbnField();
});

// 「文字で読む」 (shop-read-printed-isbn D4): the camera is given up for
// iOS Live Text (AutoFill → Scan Text), and the text field is emptied and
// focused within the tap, so the keyboard opens. Text that arrives at once
// (more than one character in one input: Live Text or a paste) is looked
// up straight away; typing key by key waits for 照会, so a half-typed
// number never looks up a wrong ISBN-10.
let textLength = 0;

function readyTextField() {
  readText();
  const field = $("#text-input");
  field.value = "";
  textLength = 0;
  field.focus();
}

$("#read-text").addEventListener("click", readyTextField);
$("#text-retry").addEventListener("click", readyTextField);
$("#text-back").addEventListener("click", () => {
  readBarcodes();
  // The tapped button hides: focus goes to the view's heading.
  const heading = $("#view-scan h2");
  heading.tabIndex = -1;
  heading.focus();
});
// Looks the field's text up; on a read (an ISBN taken, or a choice shown)
// the field lets go of the keyboard, which would cover the result. With no
// ISBN found it keeps focus, for another try.
function lookUpField(field) {
  const taken = lookUpText(field.value);
  if (taken || $("#scan-choice")) field.blur();
}

// A composition is looked up once it ends, by how much it added.
function textArrived(field) {
  const grew = field.value.length - textLength;
  textLength = field.value.length;
  if (grew > 1) lookUpField(field);
}

$("#text-input").addEventListener("input", (event) => {
  if (!composing(event)) textArrived(event.currentTarget);
});
$("#text-input").addEventListener("compositionend", (event) => {
  textArrived(event.currentTarget);
});
$("#text-form").addEventListener("submit", (event) => {
  event.preventDefault();
  lookUpField($("#text-input"));
});

// 「カゴから外す」: the copy goes back to the status it had (cart.js); an
// ISBN-only line just leaves the board.
$("#board-lines").addEventListener("click", async (event) => {
  const button = event.target.closest("button.remove");
  if (!button) return;
  const { lineKey } = button.closest("li").dataset;
  if (lineKey) {
    await removeBoardIsbn(lineKey);
    showBoardNotice(null);
    await renderList();
    return;
  }
  const row = await findCopy(Number(button.closest("li").dataset.copyId));
  if (!row) return;
  button.disabled = true;
  let queued;
  try {
    queued = await toggleCart({ ...row, status: IN_CART });
  } catch (error) {
    button.disabled = false;
    throw error;
  }
  if (queued === null) return;
  await renderList();
  await sync();
});

// 「会計をクリア」 (D28): once confirmed, every line leaves the board (a copy
// back to the status it had, as with 「カゴから外す」; an ISBN-only or
// uncatalogued line from the device) and the board resets as after a
// recording, keeping the store and plan. No purchase is sent.
let clearing = false;
$("#clear-board").addEventListener("click", async () => {
  if (clearing || !window.confirm(t("confirmClearBoard"))) return;
  clearing = true;
  let queued = false;
  // Forgotten before the first await, so a reload meanwhile doesn't bring
  // the cleared receipt back (till-safety D4).
  forgetReceipt({ keepStore: true });
  try {
    for (const li of [...document.querySelectorAll("#board-lines li")]) {
      const { lineKey, copyId } = li.dataset;
      if (lineKey) {
        await removeBoardIsbn(lineKey);
        continue;
      }
      const row = await findCopy(Number(copyId));
      if (row && (await toggleCart({ ...row, status: IN_CART })) !== null) queued = true;
    }
    hideRecorded();
    await renderList();
    resetBoard(filter, { keepStore: true });
  } catch (error) {
    // A line that failed (a quota error, say): the board shows what is
    // left, so the lines already cleared don't linger, and is kept again.
    keepReceiptAgain();
    await renderList();
    throw error;
  } finally {
    clearing = false;
  }
  if (queued) await sync();
});

// 「購入を記録」: queued even when online (a failed request never loses the
// receipt), drawn at once from the local change, then sent. The button is
// disabled before the first await, so a double tap records once.
let recording = false;
$("#board").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const board = readBoard();
  const lineKeys = boardLineKeys();
  if (!board || recording) return;
  recording = true;
  form.querySelector("button[type=submit]").disabled = true;
  let queued = false;
  let redrawn = false;
  try {
    // A receipt number that is the plan's member number: asked first, and
    // 「番号を直す」 returns to the field with nothing queued. Asked after
    // `recording` is set, so a second tap meanwhile records nothing
    // (purchase-transaction-number D9).
    const member = boardMemberPlan(board);
    if (member && (await askMemberNumber(member.name)) !== "record") {
      form.store_transaction_id.focus();
      form.store_transaction_id.select();
      return;
    }
    // Before the board resets; a summary that can't be read must not stop
    // the purchase from being queued.
    let summary = null;
    try {
      summary = purchaseSummary(board);
    } catch {
      // recorded without its details
    }
    const opId = await recordPurchase(board, lineKeys);
    queued = true;
    awaitingRecord.set(opId, summary);
    showRecorded(t("purchaseQueued"));
    await renderList(); // the recorded lines leave the board
    redrawn = true;
  } finally {
    // Once queued, the board resets even if the redraw failed, which also
    // lets it be kept again (till-safety D4), and the purchase is still sent
    // (not awaited: the handler goes on to reject). Not queued (a quota
    // error, say): the board is as it was, kept again by recordPurchase.
    if (queued) {
      resetBoard(filter);
      if (!redrawn) sync();
    }
    recording = false;
    refreshBoard();
  }
  await sync();
});

// 「会員番号ではありませんか？」 (purchase-transaction-number D9): resolves
// "record" for 「このまま記録」, else "fix" (「番号を直す」, or Escape).
function askMemberNumber(planName) {
  const dialog = $("#member-check");
  applyLabels(dialog);
  $("#member-check-plan").textContent = fillLabel(t("memberCheckPlan"), "plan", planName);
  dialog.returnValue = "";
  return new Promise((resolve) => {
    dialog.addEventListener(
      "close",
      () => resolve(dialog.returnValue === "record" ? "record" : "fix"),
      { once: true },
    );
    dialog.showModal();
  });
}

// The confirmation under 「購入を記録」 (D25): 送信待ちに入れました once
// queued, then 記録しました：<store> <M/D HH:mm> · <total> once a sync pass
// finds the purchase sent. role="status": its text is written only when it
// changes, so each state is announced once. Hidden RECORDED_MS after it was
// last written. `awaitingRecord` (op_id → summary) is this page's purchases
// not yet seen accepted; a reload forgets them.
const RECORDED_MS = 6000;
const awaitingRecord = new Map();
let recordedTimer = 0;

function hideRecorded() {
  const line = $("#board-recorded");
  clearTimeout(recordedTimer);
  line.hidden = true;
  line.textContent = "";
}

function showRecorded(text) {
  const line = $("#board-recorded");
  if (line.textContent !== text) line.textContent = text;
  line.hidden = false;
  clearTimeout(recordedTimer);
  recordedTimer = setTimeout(() => {
    line.hidden = true;
    line.textContent = "";
  }, RECORDED_MS);
}

// The undo bar (undo-bar D1–D7): after 「購入済みにする」 on a market card,
// 「購入済みにしました」 and 「買いたいに戻す」 for UNDO_MS, the time held while
// the bar has focus or a finger on it and restarted in full after. One bar:
// a second use replaces the first, and its status is cleared, then written
// on the next frame, so it is announced again (D3). The title is for
// VoiceOver only (D5). Focus is never moved to it.
//
// A use is {title, label, labelKey?, button?: {key, className}, undo()}:
// the status's text (labelKey, when it is one label, so a language switch
// redraws it), and the button, which runs `undo` once the bar is hidden.
// The card editor's 保存 shows what changed and 「元に戻す」, or for a 新刊
// decision only the announcement, with no button (shop-card-edit D9, D10).
const UNDO_MS = 8000;
let undoUse = null;
let undoTimer = 0;
let undoHeld = { focus: false, pointer: false };

function startUndoTimer() {
  clearTimeout(undoTimer);
  if (undoHeld.focus || undoHeld.pointer) return;
  undoTimer = setTimeout(hideUndoBar, UNDO_MS);
}

function hideUndoBar() {
  clearTimeout(undoTimer);
  undoUse = null;
  undoHeld = { focus: false, pointer: false };
  const bar = $("#undo-bar");
  bar.hidden = true;
  bar.querySelector("[role=status]").replaceChildren();
}

function showUndoBar(use) {
  const bar = $("#undo-bar");
  const status = bar.querySelector("[role=status]");
  const button = bar.querySelector("button");
  undoUse = use;
  status.replaceChildren();
  button.hidden = !use.button;
  if (use.button) {
    button.className = use.button.className;
    button.dataset.i18n = use.button.key;
    button.textContent = t(use.button.key);
  }
  bar.hidden = false;
  requestAnimationFrame(() => {
    if (undoUse !== use) return;
    const done = document.createElement("span");
    done.className = "done";
    if (use.labelKey) done.dataset.i18n = use.labelKey;
    done.textContent = use.labelKey ? t(use.labelKey) : use.label;
    const title = document.createElement("span");
    title.className = "visually-hidden";
    title.textContent = `${t("colon")}${use.title ?? ""}`;
    status.replaceChildren(done, title);
  });
  startUndoTimer();
}

// Undo-bought's use (undo-bar D5): 「買いたいに戻す」 puts the copy back,
// online or offline; then focus goes to the returned card's 「購入済みにする」,
// else to the list, not lost with the hidden button.
const boughtUse = (row) => ({
  title: row.title,
  labelKey: "undoBar.done",
  button: { key: "unmarkBought", className: "unbought" },
  undo: async () => {
    await unmarkBought(row);
    await latestDraw;
    const back = $(`#list article.card[data-copy-id="${row.個別資料_id}"] button.bought`);
    if (back) back.focus();
    else {
      $("#list").tabIndex = -1;
      $("#list").focus();
    }
  },
});

const undoBar = $("#undo-bar");
undoBar.addEventListener("focusin", () => {
  undoHeld.focus = true;
  clearTimeout(undoTimer);
});
undoBar.addEventListener("focusout", (event) => {
  if (undoBar.contains(event.relatedTarget)) return;
  undoHeld.focus = false;
  if (undoUse) startUndoTimer();
});
undoBar.addEventListener("pointerdown", () => {
  undoHeld.pointer = true;
  clearTimeout(undoTimer);
});
for (const type of ["pointerup", "pointercancel"]) {
  undoBar.addEventListener(type, () => {
    undoHeld.pointer = false;
    if (undoUse) startUndoTimer();
  });
}

// The bar's button: the shown use's undo, once the bar is hidden.
undoBar.querySelector("button").addEventListener("click", async () => {
  const use = undoUse;
  if (!use?.undo) return;
  hideUndoBar();
  await use.undo();
});

// After a sync pass: a purchase gone from the queue and not refused was
// recorded, and says so if the board is open; a refused one is left to the
// attention list.
async function confirmRecorded() {
  if (awaitingRecord.size === 0) return;
  const waiting = new Set((await all("outbox")).map((entry) => entry.op_id));
  const refused = new Set((await attentionList()).map((entry) => entry.op_id));
  let last; // undefined: none accepted; null: one with no summary
  for (const [opId, summary] of awaitingRecord) {
    if (waiting.has(opId) && !refused.has(opId)) continue;
    awaitingRecord.delete(opId);
    if (!refused.has(opId)) last = summary;
  }
  if (last === undefined || $("#view-checkout").hidden) return;
  showRecorded(last === null ? t("purchaseRecordedShort") : `${t("purchaseRecorded")}${last}`);
}

// A cover or mark, tapped (on the list or a result's card, a 検索 or circle
// row, a 会計 line): shown full size until the next tap.
// In the split a tap on a 新刊 row chooses it instead (ipad-triage-split D2),
// and the detail pane's cover and mark show full size.
// A blurred 同人誌 cover is shown clear by its first tap, not full size; once
// clear, a tap shows it full size (shop-doujinshi-covers D5).
const FULL_SIZE = [
  "article.card img",
  "#triage-detail .candidate-detail img",
  "#search-results li > img",
  "#search-results li > .cover-box > img.cover",
  "#search-results li > .cover-blur img",
  "#circle-results li > img",
  "#circle-results li > .cover-blur img",
  "#board-lines .body > img",
  "#board-lines .body > .cover-blur img",
].join(", ");
$("#app").addEventListener("click", (event) => {
  const blur = event.target.closest("button.cover-blur");
  if (blur?.getAttribute("aria-pressed") === "false") {
    revealCover(blur.dataset.doujinshiId);
    return;
  }
  const img = blur ? blur.querySelector("img") : event.target.closest(FULL_SIZE);
  if (!img || (isSplit() && img.closest("#triage-list-pane"))) return;
  // A waiting photo is drawn from a thumbnail; full size shows the photo
  // (shop-doujinshi-covers review M4).
  $("#full img").src = img.dataset.fullSrc || img.src;
  $("#full img").alt = img.alt;
  $("#full").showModal();
});
$("#full").addEventListener("click", () => $("#full").close());

// The image line (#259), in the menu's 同期 section, with the bar along the
// header's lower edge while downloading (shop-native-chrome D4), as {key,
// saved, total}, or null when hidden: imagesSaving while downloading, with
// the bar; imagesSaved for
// IMAGES_DONE_MS, then hidden; imagesFull (storage ran out) or imagesPartial
// (some downloads failed) until the next refresh; nothing when nothing
// needed saving.
const IMAGES_DONE_MS = 4000;
let imagesShown = null;
let imagesTimer = null;

function setImages(state) {
  clearTimeout(imagesTimer);
  imagesShown = state;
  if (state?.key === "imagesSaved") {
    imagesTimer = setTimeout(() => setImages(null), IMAGES_DONE_MS);
  }
  renderImages();
}

function renderImages() {
  const line = $("#images");
  const bar = $("#image-bar");
  const state = imagesShown;
  // A run that outlives sign-out stays out of the sign-in view.
  line.hidden = !state || $("#app").hidden;
  bar.hidden = line.hidden || state.key !== "imagesSaving";
  renderPill(); // 容量不足
  if (line.hidden) return;
  line.textContent = t(state.key)
    .replace("{saved}", state.saved)
    .replace("{total}", state.total);
  bar.setAttribute("aria-valuemax", String(state.total));
  bar.setAttribute("aria-valuenow", String(state.saved));
  bar.firstElementChild.style.width = `${state.total ? (100 * state.saved) / state.total : 0}%`;
}

// Caches the covers and marks of every listed copy (the presets together
// cover all of shop_copy), drops the ones no longer listed, and redraws the
// list when any were added. One run at a time: a sync during a run leaves
// it to finish (the next sync picks up anything newly listed).
let imagesRun = null;

function refreshImages() {
  imagesRun ??= saveImages().finally(() => {
    imagesRun = null;
    // Runs finished, on the image line: a signal for the stack tests that a
    // whole run, owned pass included, is over.
    const line = $("#images");
    line.dataset.runs = String(Number(line.dataset.runs ?? 0) + 1);
  });
  return imagesRun;
}

async function saveImages() {
  const [copies, holdings, covers] = await Promise.all(
    ["shop_copy", "isbn_holding", "同人誌_書影"].map(snapshot),
  );
  // Every 同人誌's main cover too (shop-doujinshi-covers D3).
  const images = imagesOf(copies, covers);
  const { added, saved, total, full } = await cacheImages(images, (progress) =>
    setImages({ key: "imagesSaving", ...progress }),
  );
  if (full) setImages({ key: "imagesFull", saved, total });
  else if (saved < total) setImages({ key: "imagesPartial", saved, total });
  else if (added > 0) setImages({ key: "imagesSaved", saved, total });
  else setImages(null); // nothing needed saving
  if (!full && (await get("prefs", COVERS_SAVING)) === true) await saveOwned(holdings);
  // Kept: what a list copy or an owned holding names (D9), never the list's alone.
  await pruneImages(keepKeys(holdings, copies, covers));
  refreshStorage();
  if (added > 0) await renderList();
}

// The owned pass (triage-layout D9), once the owner has chosen 表紙を保存:
// the owned covers and the marks not yet stored, one at a time, unless the
// estimate leaves too little room, which the storage line then says.
const COVERS_SAVING = "coversSaving";

async function saveOwned(holdings) {
  const have = new Set(await keys("images"));
  const owned = ownedImagesOf(holdings).filter((image) => !have.has(imageKey(image)));
  let estimate = null;
  try {
    estimate = await navigator.storage.estimate();
  } catch {
    estimate = null; // no estimate: nothing to check against
  }
  coversNoRoom = owned.length > 0 && !hasRoom(estimate, owned.length, OWNED_IMAGE_BYTES);
  if (coversNoRoom || owned.length === 0) return;
  // On the image line as the list's are (fix round 1): counting up, then
  // saved, or how many are left for the next sync, so the owner sees when
  // the fill is done and Wi-Fi can be left.
  const { added, saved, total, full } = await cacheImages(
    owned,
    (progress) => setImages({ key: "imagesSaving", ...progress }),
    { lanes: 1 },
  );
  coversNoRoom = full;
  if (full) setImages({ key: "imagesFull", saved, total });
  else if (saved < total) setImages({ key: "imagesPartial", saved, total });
  else if (added > 0) setImages({ key: "imagesSaved", saved, total });
}

// 「表紙を保存」 (D9): remembered on the device, so each later sync fills in
// what is missing; persistent storage asked for before the first fill.
$("#save-covers").addEventListener("click", async () => {
  await put("prefs", true, COVERS_SAVING);
  // Asked before the fill starts, not awaited: a browser may leave the
  // question unanswered (WebKit headless does), and a refusal changes
  // nothing here; the storage line says 永続でない.
  Promise.resolve(navigator.storage?.persist?.())
    .catch(() => {})
    .finally(refreshStorage);
  // A run already going read the choice before it was made: the fill
  // follows it.
  await imagesRun?.catch(() => {});
  await refreshImages();
});

// Title search and adds ---------------------------------------------------

// The search for which the add form's title was last filled in: a redraw
// for the same search keeps what the owner typed there.
let prefilledFor = null;
let searchRuns = 0;

// circle_or_title_lookup, online: at most one call per folded query, sent
// LOOKUP_DELAY_MS after the last keystroke (never mid-IME composition), for
// a query of LOOKUP_MIN characters or more. `lookedUp` keeps the last answer,
// so redraws for the same query (renderQueue's, say) reuse it.
const LOOKUP_DELAY_MS = 400;
const LOOKUP_MIN = 2;
let lookedUp = null; // {needle, rows}
let lookupTimer = null;
let lookingUp = null; // the needle of the call in flight

const searchNeedle = () => fold($("#search-input").value).trim();

function scheduleLookup(needle) {
  clearTimeout(lookupTimer);
  lookupTimer = setTimeout(async () => {
    if (needle !== searchNeedle() || lookingUp === needle) return;
    lookingUp = needle;
    const rows = await lookupDoujinshi(needle);
    lookingUp = null;
    if (!rows) return; // offline or refused: the cached rows stand
    lookedUp = { needle, rows };
    if (needle === searchNeedle()) renderSearch({ lookup: false });
  }, LOOKUP_DELAY_MS);
}

// The matches for the search box (search.js): titles, then circles with
// their placements and 同人誌; with neither, the add form with the searched
// title. The adds themselves are listed in 新刊 (renderOwnerLists;
// unified-app D19); the title matches include them. Circles are drawn from
// the cache; once circle_or_title_lookup has answered for this query, each
// circle its rows cover is drawn with the server's 同人誌 instead.
// `lookup: false` (a keystroke mid-composition) never schedules a call.
async function renderSearch({ lookup = true } = {}) {
  const run = ++searchRuns;
  const query = $("#search-input").value;
  await loadDoujinshiImages();
  const [copies, pending, holdings, books, wanted, circles, placements, standIns, adds] =
    await Promise.all([
      snapshot("shop_copy"),
      snapshot("shop_pending_copy"),
      snapshot("isbn_holding"),
      snapshot("同人誌_一覧"),
      snapshot("doujinshi_purchase_list"),
      snapshot("サークル"),
      snapshot("サークル_即売会_回次"),
      snapshot("stand_in_circle"),
      knownAdds(),
    ]);
  if (run !== searchRuns) return; // a later search is drawing
  const matches = searchTitles(query, { copies, pending, holdings, books, wanted, adds });
  $("#search-results").replaceChildren(...renderResults(matches));
  const found = searchCircles(query, circles, standIns);
  const needle = fold(query).trim();
  const fresh = lookedUp?.needle === needle ? lookedUp.rows : null;
  $("#circle-results").replaceChildren(
    ...renderCircles(found, { books, fresh, wanted, placements }),
  );
  if (
    lookup &&
    !fresh &&
    found.length > 0 &&
    [...needle].length >= LOOKUP_MIN &&
    !offline
  ) {
    scheduleLookup(needle);
  }
  const form = $("#add-form");
  const offer = query.trim() !== "" && matches.length === 0 && found.length === 0;
  if (offer && prefilledFor !== query) {
    form.elements.title.value = query.trim();
    prefilledFor = query;
  }
  if (!offer) prefilledFor = null;
  form.hidden = !offer;
}

// 新刊's first two sections, above the candidates (unified-app D19;
// triage-layout D1 to D3): 要確認, the unlinked 出版社 names and the kept
// adds waiting on the owner, as cards; then 追加した資料, the other adds
// addSection lists, as rows labelled from the isbn_holding snapshot. Each
// heading counts what its section shows; an empty section is hidden. Drawn
// from the device's adds and snapshot, so they show with no network.
async function renderOwnerLists() {
  const [adds, variants, holdings] = await Promise.all([
    knownAdds(),
    knownVariants(),
    snapshot("isbn_holding"),
  ]);
  const now = new Date();
  const listed = listedVariants(adds, variants);
  const kept = adds.filter((add) => addSection(add, now) === "check");
  const rows = adds.filter((add) => addSection(add, now) === "adds");
  const titles = new Map(holdings.filter((row) => row.isbn).map((row) => [row.isbn, labelOf(row)]));
  // The split's list pane keeps its place as 要確認 grows or shrinks (#498).
  const place = listPlace();
  $("#variants").replaceChildren(...renderVariants(listed));
  $("#variants").hidden = listed.length === 0;
  $("#kept").replaceChildren(...renderAdds(kept, now));
  $("#kept").hidden = kept.length === 0;
  const checking = listed.length + kept.length;
  $("#triage-check .count").textContent = String(checking);
  $("#triage-check").hidden = checking === 0;
  $("#adds ul").replaceChildren(...renderAddRows(rows, titles));
  $("#adds .count").textContent = String(rows.length);
  $("#adds").hidden = rows.length === 0;
  // The split's pane draws a chosen 要確認 item's card afresh from these
  // (ipad-triage-split D4); its choice follows the redraw (D3).
  setCheckItems(
    new Map([
      ...listed.map((variant) => [`name:${variant.id}`, () => renderVariants([variant])[0]]),
      ...kept.map((add) => [`add:${add.op_id}`, () => renderAdds([add], now)[0]]),
    ]),
  );
  keepListPlace(place);
  markDrawn("check");
}

// 追加した資料's open state, kept on this device (triage-layout D3).
$("#adds").addEventListener("toggle", () => {
  put("prefs", $("#adds").open, "addsOpen").catch(() => {});
});

// circle_or_title_lookup's rows for the folded query (the client's own
// NFKC, lower case and trim, which the server's btrim would not match for a
// full-width space), or null when it can't be read (offline, or refused).
async function lookupDoujinshi(needle) {
  try {
    const { data, error } = await db
      .rpc("circle_or_title_lookup", { query: needle })
      .retry(false)
      .abortSignal(AbortSignal.timeout(5000));
    return error ? null : data;
  } catch {
    return null;
  }
}

$("#search-form").addEventListener("input", (event) =>
  renderSearch({ lookup: !event.isComposing }),
);
// WebKit may send the composition's last input before compositionend.
$("#search-form").addEventListener("compositionend", () => renderSearch());
$("#search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  renderSearch();
});

// The status choice sits before 「追加」 on the add form.
const addFormStatus = statusChoice();
$("#add-form").insertBefore(addFormStatus, $("#add-form button[type=submit]"));

// A 出版社 name's link, from a kept add's card or the list of unlinked names
// (kept-add-actions D12): the suggested 出版社 in one tap, or the picker,
// which can also create one. The variant's printed name labels the write.
// Linked from the split's pane, by either path, the choice moves on once
// the link (or the 出版社 made for it) is queued (ipad-triage-split, design
// question 4).
function onVariantButton(button, name) {
  const variantId = Number(button.dataset.variantId);
  const key = paneItemKey(button);
  const advance = () => {
    if (key) advanceChoice(key);
  };
  if (button.classList.contains("link-variant")) {
    // A failure to queue stays unhandled, so #message shows it; a server
    // refusal comes through the attention list.
    linkVariant(variantId, Number(button.dataset.publisherId), name, sync).then(advance);
    return true;
  }
  if (button.classList.contains("pick")) {
    openSettle(
      $("#settle-add"),
      { mode: "link", variantId, variantName: name, label: name, onQueued: advance },
      sync,
    ).catch((error) => console.error(error));
    return true;
  }
  return false;
}

// The choice key of the 要確認 item in the split's pane that `el` is in
// (ipad-triage-split D3), else null: an action from the list or one column
// moves no choice.
function paneItemKey(el) {
  const li = el.closest("#triage-detail .check-item > li");
  if (!li) return null;
  return li.dataset.opId ? `add:${li.dataset.opId}` : `name:${li.dataset.variantId}`;
}

// A button pressed on a listed add (adds.js renders them): a status, set on
// the device and sent unless it is the one the add has; or the owner's
// action on a kept add (settle-kept-adds D11, kept-add-actions D12), queued
// and sent: 再照会, a 出版社, 取り下げる once confirmed (withdrawn is
// final), 別の著作, the variant's link; or the settle form, for
// 本から作成 (given the add's record and offers, for 「新しい著作」;
// kept-add-new-work D5), 版に追加 and 「出版社を選ぶ」. In 要確認 or
// 追加した資料 (triage-layout D1).
$("#view-triage").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  const li = button?.closest("li[data-op-id]");
  if (!li) return;
  const label = li.querySelector(".title")?.textContent || li.dataset.isbn;
  const opId = li.dataset.opId;
  const settle = (request) =>
    openSettle($("#settle-add"), { addOpId: opId, label, ...request }, sync).catch((error) =>
      console.error(error),
    );
  if (button.dataset.status) {
    if (button.dataset.status !== li.dataset.copyStatus) {
      setAddStatus(opId, button.dataset.status, label, sync);
    }
  } else if (button.dataset.variantId) {
    onVariantButton(button, li.dataset.variantName ?? label);
  } else if (button.classList.contains("retry")) {
    retryAdd(opId, label, sync);
  } else if (button.classList.contains("publisher")) {
    chooseAddPublisher(opId, Number(button.dataset.publisherId), label, sync);
  } else if (button.classList.contains("withdraw")) {
    if (window.confirm(`${label}\n${t("confirmWithdraw")}`)) {
      // Withdrawn from the split's pane, the choice moves on once it is
      // queued (ipad-triage-split, design question 4). A failure to queue
      // stays unhandled, so #message shows it; a server refusal comes
      // through the attention list.
      const key = paneItemKey(li);
      withdrawAdd(opId, label, sync).then(() => {
        if (key) advanceChoice(key);
      });
    }
  } else if (button.classList.contains("make")) {
    knownAdds()
      .then((known) => {
        const add = known.find((a) => a.op_id === opId);
        settle({ mode: "make", found: add?.found ?? null, offers: add?.offers ?? [] });
      })
      .catch((error) => console.error(error));
  } else if (button.classList.contains("separate")) {
    if (window.confirm(`${label}\n${t("confirmSeparate")}`)) chooseSeparateWork(opId, label, sync);
  } else if (button.classList.contains("run")) {
    settle({ mode: "run", editionType: button.dataset.editionType });
  }
});

$("#view-triage").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-variant-id]");
  const li = button?.closest("li[data-variant-id]");
  if (li) onVariantButton(button, li.querySelector(".variant-name")?.textContent ?? "");
});

// The kept-adds count opens 新刊 at 要確認 (unified-app D19; triage-layout
// D1).
$("#kept-adds-count").addEventListener("click", async () => {
  showPanel("triage");
  await renderOwnerLists();
  $("#triage-check").scrollIntoView();
});

// 「追加」 on the add form: saved on the device, then sent at once.
$("#add-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  whileBusy(form, async () => {
    formError(form, "");
    const { isbn, title, note } = form.elements;
    try {
      await saveAdd(
        {
          isbn: isbn.value,
          title: title.value,
          note: note.value,
          copy_status: chosenStatus(addFormStatus),
        },
        sync,
      );
    } catch (error) {
      if (!(error instanceof AddError)) throw error;
      formError(form, { key: error.key });
      return;
    }
    form.reset();
    addFormStatus.querySelector('[data-status="want"]').click();
    prefilledFor = null;
    await renderSearch();
  });
});

// 「追加」 on an untracked scan result (scan.js): saved and sent, then the
// ISBN is looked up again, so the result shows it waiting to be added.
document.addEventListener("shop:add", async (event) => {
  const { isbn, copy_status } = event.detail;
  const button = $("#scan-result button.add");
  if (button) button.disabled = true; // before the first await: one add a tap
  try {
    await saveAdd({ isbn, copy_status }, sync);
  } catch (error) {
    if (button) button.disabled = false;
    throw error;
  }
  submitTyped(isbn);
});

// Routing ----------------------------------------------------------------

// Shows boot's or a hash's pending panel; true when it showed one.
function showPendingPanel() {
  const name = pendingPanel;
  pendingPanel = null;
  if (!name || name === panelShown) return false;
  showPanel(name);
  return true;
}

async function route() {
  const view = await assuranceView();
  if (view === "nofactor") {
    showView("otp-missing", "noFactor");
  } else if (view === "app") {
    showView("app");
    // 新刊 shown before the app view was up (a cached launch, D12, or
    // signing in again on it) only said 「読み込み中…」: it loads now, not
    // when a sync ends ok, which one waiting on the lock may not (#415;
    // triage-robustness D3). A pending panel shown here loads itself.
    if (!showPendingPanel() && panelShown === "triage") {
      loadCandidates({ shown: true }).catch((error) =>
        setMessage({ text: String(error?.message ?? error) }),
      );
    }
    await renderList();
    await renderQueue();
    await sync();
  } else if (view === "offline") {
    // No network, and the stored session was at aal2: the cache, as it is.
    // The queue waits for a retry, `online` or 同期 to be sent.
    showView("app");
    showPendingPanel();
    await renderList();
    await renderQueue();
    setOffline(true);
    if (panelShown === "triage") showCandidatesOffline();
    scheduleRetry(0);
  } else {
    showView(view);
    if (view === "otp") $("#otp input[name=code]").focus();
  }
}

// Sends the queue, then refreshes the snapshot (sync.js). No answer means
// offline: the cached list stays, and the status pill says so. A pass refused at
// aal2 shows its reason; one that left aal2 is routed by `shop:auth`.
// `feedback`: the owner asked (a pull or 同期), so #pull shows 同期中… and
// then how it ended (shop-adds-polish D15); the app's own syncs show nothing.
// A pass that ends `ok` stores its time, which the menu's 同期 section shows.
// `retry`: the retry timer's own pass, which goes on to the next delay.
async function sync({ feedback = false, retry = false } = {}) {
  if (!feedback) return syncPass(() => {}, retry);
  // The strip gets one verdict whatever happens: a redraw that throws after
  // the pass must not leave it open (and pulls off) for good.
  let said = false;
  showSyncFeedback();
  try {
    await syncPass((key) => {
      said = true;
      endSyncFeedback(key);
    });
  } finally {
    if (!said) endSyncFeedback("syncFailed");
  }
}

// The passes running, on #app's data-passes: a signal for the stack tests
// that a pass's redraws, 新刊's reload and its image run are over, which come
// after the sync lock is let go (triage-robustness D5), as #images'
// data-runs is for image runs.
let passes = 0;

function countPass(step) {
  passes += step;
  $("#app").dataset.passes = String(passes);
}

async function syncPass(verdict, retry = false) {
  countPass(1);
  try {
    await runPass(verdict, retry);
  } finally {
    countPass(-1);
  }
}

async function runPass(verdict, retry) {
  let result;
  try {
    result = await syncNow();
  } catch (error) {
    // The repeat re-arms on every exit: a pass that threw still left the add
    // waiting (shop-adds-polish D6).
    setMessage({ text: String(error?.message ?? error) });
    verdict("syncFailed");
    await scheduleNext(false, retry);
    return;
  }
  // A pass that sent writes has a snapshot newer than the circles' last
  // lookup, which still shows each copy as it was: drop that answer, so
  // circle browsing draws from the snapshot and asks again (a 同人誌 marked
  // bought or put back stayed as it was before; undo-bought D1).
  if (result.state === "ok" && result.sent > 0) lookedUp = null;
  if (result.state === "ok") {
    // A failed write of the time must not stop the repeat below.
    try {
      await put("prefs", Date.now(), LAST_SYNC);
    } catch {
      // The row keeps the last time it could store.
    }
  }
  await renderQueue();
  // A failed read here must not stop the repeat below (shop-adds-polish D6).
  try {
    await confirmRecorded();
  } catch {
    // The confirmation waits for the next pass.
  }
  // A pass that found another page's pass holding the lock (busy) while
  // オフライン shows has learnt nothing: the retries go on (D3).
  const stillOffline =
    result.state === "offline" || (result.state === "busy" && offline);
  await scheduleNext(stillOffline, retry);
  // busy: another page's pass held the lock past LOCK_WAIT_MS (sync.js);
  // auth: the app leaves for sign-in. Either way the strip just closes.
  if (result.state === "busy" || result.state === "auth") {
    verdict(null);
    return;
  }
  if (result.state === "refused") {
    setOffline(false); // the server answered
    setMessage({ text: String(result.error?.message ?? result.error) });
    verdict("syncFailed");
    return;
  }
  setOffline(result.state === "offline");
  await renderList();
  await refreshEditor(); // the open editor's copy, against the new rows (D11)
  // 新刊 follows the server after each pass that reached it, so also when
  // the network comes back (unified-app D3).
  if (panelShown === "triage" && appView) {
    if (result.state === "ok") await loadCandidates();
    else if (result.state === "offline" && lastLoadOffline()) showCandidatesOffline();
  }
  verdict(result.state === "ok" ? "synced" : "syncOffline");
  if (result.state === "ok") await refreshImages();
}

// The last sync that reached the server (D15): its time in `prefs`, shown in
// the menu's 同期 section as hh:mm, with M/D before it when not today (and the year
// when not this year), so offline the menu still says when it last synced.
const LAST_SYNC = "lastSync";
const pad2 = (n) => String(n).padStart(2, "0");

function syncTimeText(ms, now = new Date()) {
  const at = new Date(ms);
  const time = `${pad2(at.getHours())}:${pad2(at.getMinutes())}`;
  if (at.toDateString() === now.toDateString()) return time;
  const year = at.getFullYear() === now.getFullYear() ? "" : `${at.getFullYear()}/`;
  return `${year}${at.getMonth() + 1}/${at.getDate()} ${time}`;
}

async function renderLastSync() {
  const ms = await get("prefs", LAST_SYNC);
  const row = $("#last-sync");
  row.hidden = typeof ms !== "number";
  if (row.hidden) return;
  const time = $("#last-sync-time");
  time.dateTime = new Date(ms).toISOString();
  // role="status": write only a new time, so the 30 s repeat isn't announced.
  const text = syncTimeText(ms);
  if (time.textContent !== text) time.textContent = text;
}

// Why decide_candidate refused a decision, from its HINT (unified-app D13),
// or null for a refusal shown as the generic text.
function triageRefusal(reason) {
  if (reason?.hint === "handled_elsewhere") {
    if (reason.code === "55000") {
      return t("triage.handledNow").replace("{status}", statusLabel(reason.details));
    }
    if (reason.code === "P0002") return t("triage.handledDismissed");
  }
  if (reason?.hint === "has_records") return t("triage.hasRecords");
  return null;
}

// How the attention list names a write and says why it was refused (a
// decision and a 同人誌 entry by its meta.label; an entry's refusal by the
// form field its DETAIL names, else its message: doujinshi-entry D10).
function attentionText(item) {
  const { payload } = item;
  const name =
    payload?.label ??
    item.meta?.label ??
    (item.kind === "purchase"
      ? t("purchase")
      : item.kind === "add"
        ? (payload?.title ?? payload?.isbn)
        : item.kind);
  const { reason } = item;
  const decision =
    item.kind === "triage" || item.kind === "pending_status" ? triageRefusal(reason) : null;
  if (decision) return `${name}: ${decision}`;
  // A 同人誌 copy on a 購入 can't be put back (undo-bought D3), said from
  // labels rather than the server's English.
  if (item.kind === "unbought" && reason?.hint === "on_purchase") {
    return `${name}: ${t("unbought.onPurchase")}`;
  }
  // A cover photo waiting with its refused entry, or whose photo is gone
  // (doujinshi-entry D20).
  if (item.kind === "doujinshi_cover" && ["entryRefused", "photoMissing"].includes(reason?.code)) {
    return `${name}: ${t(`cover.${reason.code}`)}`;
  }
  const field = item.kind === "doujinshi" ? refusalField(reason?.details) : null;
  if (field) return `${name}: ${t("entry.refused").replace("{field}", t(field))}`;
  // A compare-and-set that found another value: a status, メモ or 成人指定
  // (i18n.js changeText; shop-card-edit D7, D8).
  if (reason?.to !== undefined) {
    const { change, actual } = changeText(item.kind, reason);
    return `${name}: ${t("changedElsewhere")} (${change}; ${t("nowStatus")} ${actual})`;
  }
  // A clash of store, time and number: asks for the number, or says this
  // receipt may be recorded already (purchase-transaction-number D8).
  const clash = item.kind === "purchase" ? clashKind(reason, payload) : null;
  if (clash) return `${name}: ${t(clash)}`;
  return `${name}: ${reason?.message ?? ""}${reason?.code ? ` (${reason.code})` : ""}`;
}

// #pending: the writes waiting to be sent, and #pending-purchases their
// receipts; #unsent-adds: the adds, each count hidden at zero in the menu's
// 同期 section (shop-native-chrome D3), and the status pill from both and
// the refused count (D2); and #attention: the refused ones, each
// with a button to dismiss it, and a refused purchase with its receipt and
// 「ボードに戻す」; #kept-adds: the adds and unlinked 出版社 names waiting on
// the owner (adds.js ownerCount), hidden at none.
// The search view, when shown, is redrawn too: its title matches include
// the adds; 新刊, when shown, has its adds and 出版社 names redrawn (also
// on a language change; unified-app D19); and the purchase list, when shown
// (shop-purchase-list D8).
async function renderQueue() {
  const [{ writes, adds }, refused, pending, known, variants] = await Promise.all([
    pendingCount(),
    attentionList(),
    pendingPurchases(),
    knownAdds(),
    knownVariants(),
  ]);
  $("#pending .count").textContent = String(writes);
  $("#pending").hidden = writes === 0;
  $("#unsent-adds").textContent = String(adds);
  $("#unsent").hidden = adds === 0;
  refusedCount = refused.length;
  setWaiting(writes + adds);
  renderPill();
  await renderLastSync();
  const kept = ownerCount(known, variants);
  $("#kept-adds-count").textContent = String(kept);
  $("#kept-adds").hidden = kept === 0;
  const waiting = [];
  for (const entry of pending) {
    const li = document.createElement("li");
    li.dataset.opId = entry.op_id;
    li.append(await receiptNodes(entry));
    waiting.push(li);
  }
  $("#pending-purchases").replaceChildren(...waiting);
  $("#pending-purchases").hidden = waiting.length === 0;
  const button = (className, key) => {
    const el = document.createElement("button");
    el.type = "button";
    el.className = className;
    el.dataset.i18n = key;
    return el;
  };
  const items = [];
  for (const item of refused) {
    const li = document.createElement("li");
    li.dataset.opId = item.op_id;
    li.dataset.kind = item.kind;
    const text = document.createElement("span");
    text.textContent = attentionText(item);
    li.append(text, " ");
    if (item.kind === "purchase") {
      li.append(await receiptNodes(item), button("back", "backToBoard"));
    }
    li.append(button("dismiss", "dismiss"));
    items.push(li);
  }
  $("#attention ul").replaceChildren(...items);
  applyLabels($("#attention ul"));
  // Hidden on the purchases view, whose 要確認 rows show the same items
  // (shop-purchase-list D9).
  $("#attention").hidden = refused.length === 0 || !$("#view-purchases").hidden;
  if (!$("#view-search").hidden) await renderSearch();
  if (!$("#view-triage").hidden) await renderOwnerLists();
  if (!$("#view-purchases").hidden) await renderPurchases($("#purchase-list"));
}
document.addEventListener("shop:queue", () => renderQueue());

// 「ボードに戻す」: a refused purchase's lines go back on the 会計 board with
// their prices and discounts, and its store, time, currency, totals and tax.
// Never loses a line:
// - a copy still listed goes back in the cart (a status write, when it left
//   it); one shown `purchased` only because of this refused receipt (its
//   refusal came, but the snapshot refresh after it didn't) goes back to `in
//   cart` locally, as the server still has it;
// - an ISBN-only, magazine-code or uncatalogued line becomes one keyed by
//   this receipt and its place, so a second tap adds nothing twice; a
//   magazine-code line the refusal names (DETAIL `not_placeable line=N` or
//   `invalid_code line=N`: the snapshot placed a code the server can't)
//   comes back as an uncatalogued `magazine` line with its code and label
//   (shop-magazines D11);
// - a copy no longer listed, or bought by another queued purchase, or with a
//   toggle already running, can't: the item stays, and the board names each
//   such line. The item goes only when every line went back.
// A purchase refused for its store and time (23505 on 購入_natural_key) comes
// back with that time held invalid and a notice asking for another (#307).
// A receipt being typed on the board (store, time or currency set by the
// owner, a total or tax, a discount, or an uncatalogued line) is replaced only
// after a confirm. The payload is in
// record_purchase's shape: sync.js translates one queued by the earlier app.
async function backToBoard(opId) {
  const item = (await attentionList()).find((entry) => entry.op_id === opId);
  if (item?.kind !== "purchase") return;
  const form = $("#board");
  const typedDiscount = [
    ...form.querySelectorAll('#board-lines [data-field="discount"]'),
  ].some((input) => input.value.trim() !== "");
  const typing =
    form.store.dataset.touched ||
    form.purchased_at.dataset.touched ||
    form.currency.dataset.touched ||
    form.total.value !== "" ||
    form.tax.value !== "" ||
    form.store_transaction_id.value.trim() !== "" ||
    typedDiscount ||
    form.querySelector("#board-lines li[data-other]") !== null;
  if (typing && !window.confirm(t("confirmReplaceBoard"))) return;
  const { payload } = item;
  const otherPurchases = new Set(
    (await all("outbox"))
      .filter((entry) => entry.kind === "purchase")
      .flatMap((entry) => entry.payload.lines ?? [])
      .map((line) => line["個別資料_id"])
      .filter((id) => id != null),
  );
  const fields = [];
  const skipped = [];
  const unmark = [];
  let queued = false;
  const named = /(?:not_placeable|invalid_code) line=([0-9]+)/.exec(item.reason?.details ?? "");
  const refusedLine = named ? Number(named[1]) - 1 : null;
  for (const [index, line] of (payload.lines ?? []).entries()) {
    const id = line["個別資料_id"];
    if (line.jan != null) {
      const { label } = await placeMagazine(line.jan);
      if (index === refusedLine) {
        const uncatalogued = { kind: "magazine", label, code: line.jan, quantity: 1 };
        fields.push([
          await addBoardOther(`other:${opId}:${index}`, uncatalogued),
          { ...line, uncatalogued },
        ]);
      } else {
        fields.push([await addBoardJan(line.jan, label, `jan:${line.jan}:${opId}:${index}`), line]);
      }
      continue;
    }
    if (line.uncatalogued) {
      fields.push([await addBoardOther(`other:${opId}:${index}`), line]);
      continue;
    }
    if (id == null) {
      fields.push([await addBoardIsbn(line.isbn, `isbn:${line.isbn}:${opId}:${index}`), line]);
      continue;
    }
    const row = await findCopy(id);
    if (!row || (row.status === "purchased" && otherPurchases.has(id))) {
      skipped.push(line);
      continue;
    }
    if (row.status === "purchased") {
      unmark.push(id); // set by this refused receipt alone
    } else if (row.status !== IN_CART) {
      if ((await toggleCart(row)) === null) {
        skipped.push(line);
        continue;
      }
      queued = true;
    }
    fields.push([`copy:${id}`, line]);
  }
  await restoreLocalCart(unmark);
  // The lines come back in the receipt's line order, after any already on
  // the board (D29).
  await placeBoardLines(fields.map(([key]) => key));
  // A purchase at a store added on the device: the store is listed again,
  // unless its 小売店 row has arrived (D16).
  if (payload.小売店_id == null && payload.new_store_english_name != null) {
    await addLocalStore(
      {
        english_name: payload.new_store_english_name,
        japanese_name: payload.new_store_japanese_name,
        store_location: payload.new_store_location,
        country: payload.new_store_country ?? "jp",
      },
      await snapshot("小売店"),
    );
  }
  const clash = clashKind(item.reason, payload);
  restoreBoard(payload, fields, (await purchaseStore(payload)).zone, {
    clash: clash !== null,
    unrecordedTax: item.meta?.unrecorded_tax,
  });
  if (skipped.length === 0) await dismissAttention(opId);
  await renderList();
  showPanel("checkout");
  if (skipped.length > 0) {
    const names = await Promise.all(skipped.map((line) => lineText(item, line)));
    showBoardNotice("notReturned", names.join("、"));
  } else {
    showBoardNotice(clash);
  }
  if (queued) await sync();
}

// 「ボードに戻す」 and 「消去」, by delegation on the item's data-op-id: in
// #attention, and on the purchase list's 要確認 rows (shop-purchase-list
// D9). Dismissing a refused purchase asks first: its receipt is held only
// there.
async function onAttentionClick(event) {
  const back = event.target.closest("button.back");
  if (back) {
    back.disabled = true;
    try {
      await backToBoard(back.closest("li").dataset.opId);
    } finally {
      back.disabled = false; // the item stays when a line could not go back
    }
    return;
  }
  const button = event.target.closest("button.dismiss");
  if (!button) return;
  const li = button.closest("li");
  const { opId } = li.dataset;
  const purchase = li.dataset.kind === "purchase" || li.classList.contains("refused");
  if (purchase && !window.confirm(t("confirmDismissPurchase"))) return;
  await dismissAttention(opId);
}
$("#attention").addEventListener("click", onAttentionClick);
$("#purchase-list").addEventListener("click", onAttentionClick);

// Sync triggers besides launch and the cart (design D9): back to the
// foreground, the network back, and 同期. Only while the app view is up.
// While an add the server has waits for the worker (処理待ち), each sync also
// sets one repeat 30 s on (scheduleRepeat, shop-adds-polish D6), and a sync
// that ends offline sets a retry (scheduleRetry, offline-retry D1); hiding
// the page or leaving the app view clears both, and the next sync decides
// again.
const appShown = () => !$("#app").hidden && storedSession();
const pageVisible = () => document.visibilityState === "visible";
document.addEventListener("visibilitychange", () => {
  if (pageVisible()) refreshStorage();
  if (pageVisible() && appShown()) sync();
  if (!pageVisible()) stopTimers();
});
window.addEventListener("online", () => {
  if (appShown()) sync();
});
$("#send").addEventListener("click", () => sync({ feedback: true }));

// Pull down to sync (shop-adds-polish D7, #325): passive touch listeners on
// the document, so iOS's own rubber band stays (no preventDefault). A pull
// starts only at the top of the page, on the app view with the scan view
// hidden (the gesture would fight the camera and the ISBN field), no dialog
// open, and the strip not showing a sync. #pull follows the finger, capped,
// and past PULL_SYNC_PX says to let go; letting go there runs the same sync()
// as 同期, and the strip stays to show it (D15). Touch events, not pointer
// events: iOS sends pointercancel once a native pan starts.
const PULL_SYNC_PX = 64;
const PULL_MAX_PX = 96;
const SYNCED_MS = 1000; // 同期しました, then the strip closes
const SYNC_FAILED_MS = 2000; // a failure stays longer, to be read
let pullFrom = null; // the touch's clientY at the start of a pull
let pulled = 0;
let syncsShown = 0; // syncs the owner started that have not ended
let syncShownTimer = null;

// In 新刊's split (ipad-triage-split D1) the list pane scrolls, not the
// document, so the pull also waits for the pane's top, and starts only from a
// touch inside it: a drag in the detail pane never syncs. The width is read
// afresh (triage.js isSplit, #504).
const listPane = () => (panelShown === "triage" && isSplit() ? $("#triage-list-pane") : null);

const pullAllowed = () =>
  appShown() &&
  $("#view-scan").hidden &&
  !document.querySelector("dialog[open]") &&
  !$("#pull").dataset.state?.startsWith("sync") &&
  (document.scrollingElement?.scrollTop ?? 0) <= 0 &&
  (listPane()?.scrollTop ?? 0) <= 0;

// #pull is aria-live: its text is written only when its state changes, since
// a rewrite of the same text is announced again.
function pullState(key) {
  const strip = $("#pull");
  if (strip.dataset.state === key) return;
  strip.dataset.state = key;
  strip.textContent = t(key);
}

function showPull(distance) {
  const strip = $("#pull");
  pulled = distance;
  strip.hidden = distance <= 0;
  const ready = distance >= PULL_SYNC_PX;
  strip.classList.toggle("ready", ready);
  if (distance > 0) pullState(ready ? "releaseToSync" : "pullToSync");
  strip.style.height = `${Math.min(distance, PULL_MAX_PX) / 2}px`;
}

function closePull() {
  pulled = 0;
  const strip = $("#pull");
  strip.hidden = true;
  strip.classList.remove("ready");
  strip.style.height = "0px";
  delete strip.dataset.state; // the next pull writes its text afresh
}

// A pull that ends without a sync; a strip showing a sync stays.
function endPull() {
  pullFrom = null;
  if (!$("#pull").dataset.state?.startsWith("sync")) closePull();
}

function showSyncFeedback() {
  syncsShown += 1;
  clearTimeout(syncShownTimer);
  const strip = $("#pull");
  strip.hidden = false;
  strip.classList.remove("ready");
  strip.style.height = `${PULL_SYNC_PX / 2}px`;
  pullState("syncing");
}

// `key`: synced, syncFailed or syncOffline; null closes the strip at once.
// While another sync the owner started is still running, the strip waits.
function endSyncFeedback(key) {
  syncsShown = Math.max(0, syncsShown - 1);
  if (syncsShown > 0) return;
  if (key) pullState(key);
  syncShownTimer = setTimeout(
    closePull,
    key === "synced" ? SYNCED_MS : key ? SYNC_FAILED_MS : 0,
  );
}

document.addEventListener(
  "touchstart",
  (event) => {
    const pane = listPane();
    const inside = !pane || pane.contains(event.target);
    pullFrom =
      event.touches.length === 1 && inside && pullAllowed() ? event.touches[0].clientY : null;
  },
  { passive: true },
);
document.addEventListener(
  "touchmove",
  (event) => {
    if (pullFrom === null) return;
    if (!pullAllowed()) {
      endPull();
      return;
    }
    showPull(Math.max(0, event.touches[0].clientY - pullFrom));
  },
  { passive: true },
);
document.addEventListener(
  "touchend",
  () => {
    const release = pullFrom !== null && pulled >= PULL_SYNC_PX && pullAllowed();
    pullFrom = null;
    if (release) sync({ feedback: true });
    else endPull();
  },
  { passive: true },
);
document.addEventListener("touchcancel", endPull, { passive: true });

const REPEAT_MS = 30_000;

function stopRepeat() {
  clearTimeout(repeatTimer);
  repeatTimer = null;
}

// One timer at most: set when the app is shown and visible and a sent add
// reads queued with no owner action of its own waiting in the outbox (unsent
// adds and queued actions are sent by `online`, the foreground and 同期).
async function scheduleRepeat() {
  stopRepeat();
  if (!appShown() || !pageVisible()) return;
  const waiting = (await knownAdds()).some((add) => add.state === "queued" && !add.action);
  // A retry set meanwhile by an offline pass stands in for the repeat (D3).
  if (!waiting || !appShown() || !pageVisible() || retryTimer) return;
  stopRepeat(); // a sync that finished meanwhile may have set one
  repeatTimer = setTimeout(() => {
    repeatTimer = null;
    if (appShown() && pageVisible()) sync();
  }, REPEAT_MS);
}

// The retry after a sync that ended offline (offline-retry, #425): on a wake,
// iOS's first requests often fail while Tailscale reconnects, and no `online`
// event follows. Its timer and step are set beside the repeat's, above.
function stopRetry() {
  clearTimeout(retryTimer);
  retryTimer = null;
}

function stopTimers() {
  stopRepeat();
  stopRetry();
}

// Sets the retry for `step`; returns whether one was set. While the browser
// says it has no network the retry waits: the timer sends nothing and is set
// again for the same step, and the `online` event syncs when the network is
// back. Only `false` is believed (D2).
function scheduleRetry(step) {
  stopRetry();
  retryStep = step;
  const delay = retryDelay(step);
  if (delay === null || !appShown() || !pageVisible()) return false;
  retryTimer = setTimeout(() => {
    retryTimer = null;
    if (!appShown() || !pageVisible()) return;
    if (navigator.onLine === false) scheduleRetry(step);
    else sync({ retry: true });
  }, delay);
  return true;
}

// One timer at a time (D3): after an offline pass the retry, while a delay
// is left, stands in for the repeat; any other end goes back to the repeat.
// A pass the retry ran goes on to the next delay; any other starts again.
async function scheduleNext(ended, retry) {
  if (ended && scheduleRetry(retry ? retryStep + 1 : 0)) {
    stopRepeat();
    return;
  }
  stopRetry();
  await scheduleRepeat();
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

// Signing out never clears the outbox (it may hold unsent purchases): it
// waits on the device for the next sign-in. With anything queued, ask first.
$("#signout").addEventListener("click", async () => {
  const { writes, adds } = await pendingCount();
  const queued = writes + adds;
  if (queued > 0 && !window.confirm(t("confirmSignOut").replace("{n}", queued))) return;
  await signOut();
  await route();
});

// The menu's 「日本語」 and "English" (owner, Gate 4): the chosen one becomes
// the language; choosing the active one changes nothing.
async function chooseLang(value) {
  if (value === currentLang()) return;
  setLang(value);
  relabel();
  relabelCandidates();
  await put("prefs", currentLang(), "lang");
  // The filter's option labels ("any store") are written by renderFilter.
  if (!$("#app").hidden) {
    await renderList();
    await renderQueue();
  }
}

// Boot -------------------------------------------------------------------

// One version per launch (design D17): a launch loads the cached build
// first, and the new worker it finds (skipWaiting and clients.claim in sw.js)
// takes over a page still running the old files. The page then reloads into
// the new build at once, so the HTML and the scripts are one build. A first
// install (no worker before) changes nothing on screen and isn't reloaded.
// Queued writes, the cart, the board's lines and the receipt being entered
// on the board (till-safety D2) are in IndexedDB, so a reload in the middle
// of a receipt keeps it, and reopens on 会計 (D5). A 「新しい店…」 or plan
// form open at the time is not kept.
let reloading = false;

function registerServiceWorker() {
  const sw = navigator.serviceWorker;
  // Blocked or unsupported (a private window, a test context): the app still
  // works online, and the precache is only an offline convenience.
  if (!sw) return;
  const updating = sw.controller !== null;
  sw.addEventListener("controllerchange", () => {
    if (!updating || reloading) return;
    reloading = true;
    window.location.reload();
  });
  sw.register("./sw.js").catch(() => {});
}

// An iOS home-screen app is often resumed, not launched: with no navigation
// the browser never looks for a new sw.js, so the app looks each time it
// comes back to the foreground (a failed look is retried at the next return).
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible") return;
  navigator.serviceWorker
    ?.getRegistration()
    .then((registration) => registration?.update())
    .catch(() => {});
});

async function boot() {
  setLang(await get("prefs", "lang"));
  const savedPreset = await get("prefs", "preset");
  if (Object.hasOwn(PRESETS, savedPreset ?? "")) preset = savedPreset;
  filter = (await get("prefs", "filter")) ?? emptyFilter();
  $("#adds").open = (await get("prefs", "addsOpen")) === true;
  relabel();
  setMessage("loading");
  registerServiceWorker();
  Promise.resolve(navigator.storage?.persist?.())
    .catch(() => {})
    .finally(refreshStorage);
  // D12: what is cached shows at once; route() then follows the session.
  // With no stored session (signed out) nothing shows before sign-in; the
  // stores themselves are kept, since the outbox may hold unsent writes.
  // D14: the first panel is 新刊 for #triage, or when it was the last
  // view shown; the hash is cleared so a later reload follows the memory.
  // The 会計 board, when it was the last view shown and a receipt is being
  // entered there (till-safety D5); else the list.
  const hashed = location.hash === "#triage";
  if (hashed) clearTriageHash();
  const view = hashed ? "triage" : await rememberedView();
  const first =
    view === "triage"
      ? "triage"
      : view === "checkout" && (await receiptBeingEntered())
        ? "checkout"
        : "list";
  viewRestored = true;
  pendingPanel = first;
  if (storedSession() && (await renderList()) > 0) {
    $("#app").hidden = false;
    pendingPanel = null;
    showPanel(first);
  }
  // A draft of the entry form does not reopen it here: launch keeps the
  // view above, and 「同人誌を登録」 brings the draft back (doujinshi-entry
  // final review I1; part two's camera reload revisits this).
  await route();
}

// The view last shown (D14): localStorage's, else, on a device updated from
// before triage-robustness D4, the old prefs row, which is then moved into
// localStorage and deleted, so it is read once.
async function rememberedView() {
  let view = null;
  try {
    view = localStorage.getItem(VIEW_KEY);
  } catch {
    // No storage: the prefs row, if any, and it stays.
    return get("prefs", "view");
  }
  if (view !== null) return view;
  view = await get("prefs", "view");
  if (view === undefined || view === null) return view;
  try {
    localStorage.setItem(VIEW_KEY, view);
  } catch {
    return view; // not moved: the row stays for the next launch
  }
  // Not awaited: boot needn't wait behind another write for it.
  del("prefs", "view").catch(() => {});
  return view;
}

function clearTriageHash() {
  history.replaceState(null, "", location.pathname + location.search);
}

// #triage while the app runs shows 新刊 (D14).
// Arriving on a sign-in form, it is shown once the owner is in.
window.addEventListener("hashchange", () => {
  if (location.hash !== "#triage") return;
  clearTriageHash();
  if (appView) showPanel("triage");
  else pendingPanel = "triage";
});

// 新刊's decisions are sent as a cart toggle's are (unified-app D3).
initTriage({ send: () => sync() });

// The 同人誌 entry form (doujinshi-entry D13): its own view, opened from the
// market preset; a sent entry shows at once in the list and search, and is
// sent as a cart toggle is.
initEntryForm({
  show: showPanel,
  refresh: () => {
    renderList();
    if (!$("#view-search").hidden) renderSearch();
  },
  send: () => sync(),
  // The form's own notice (doujinshi-photo-fixes D2), kept apart from
  // other messages.
  notice: (notice) => {
    formNotice = notice;
    renderMessage();
  },
});
$("#add-doujinshi").addEventListener("click", () => openEntryForm({ from: "list" }));

// 「購入済みにする」 on a 同人誌's market card (doujinshi-entry D12): the
// date sheet, from the status the card shows.
$("#list").addEventListener("click", async (event) => {
  const button = event.target.closest("article.card button.bought");
  if (!button) return;
  const card = button.closest("article.card");
  const id = Number(card.dataset.copyId);
  const row = (await snapshot("doujinshi_purchase_list")).find((r) => r.個別資料_id === id);
  if (!row) return;
  openBoughtSheet(
    { 個別資料_id: id, status: card.dataset.status, title: row.title },
    // Only while the list is still shown: a view opened before the write
    // was queued keeps the bar off (undo-bar D7).
    { onMarked: (marked) => panelShown === "list" && showUndoBar(boughtUse(marked)) },
  );
});

// 「買いたいに戻す」 on an owned 同人誌, in circle browsing or title search
// (undo-bought D1): no sheet.
function unboughtClicked(event) {
  const button = event.target.closest("button.unbought");
  if (!button) return false;
  unmarkBought({
    個別資料_id: Number(button.dataset.copyId),
    title: button.closest("li").querySelector(".title")?.textContent ?? "",
  });
  return true;
}
$("#search-results").addEventListener("click", unboughtClicked);

// Circle browsing: 「購入済みにする」 on a wanted or pending 同人誌 (D12),
// 「買いたいに戻す」 on an owned one (undo-bought D1), and 「同人誌を登録」
// with the circle chosen (D13), back to the search after.
$("#circle-results").addEventListener("click", (event) => {
  if (unboughtClicked(event)) return;
  const bought = event.target.closest("button.bought");
  if (bought) {
    openBoughtSheet({
      個別資料_id: Number(bought.dataset.copyId),
      status: bought.dataset.status,
      title: bought.closest("li").querySelector(".title")?.textContent ?? "",
    });
    return;
  }
  const add = event.target.closest("button.add-doujinshi");
  if (add) openEntryForm({ circleId: Number(add.dataset.circleId), from: "search" });
});

showPanel("list");
boot();
