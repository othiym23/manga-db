// The shopping app's boot, views and language toggle (spec client/shopping-pwa;
// design D8, D9, D12). Cached data renders before auth resolves (D12); the
// views are switched by toggling `hidden`, with no hash or pushState (D8).
import {
  AddError,
  chooseAddPublisher,
  chosenStatus,
  knownAdds,
  needsOwner,
  renderAdds,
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
  imageKey,
  imagesOf,
  pruneImages,
  snapshot,
} from "./cache.js";
import {
  addBoardIsbn,
  addBoardOther,
  addLocalStore,
  boardCopyTimes,
  boardIsbns,
  boardLineKeys,
  boardMemberPlan,
  boardMemoryRead,
  boardOthers,
  chooseBoardStore,
  clearClash,
  closePlanForm,
  confirmCount,
  discountEveryLine,
  dropLocalStores,
  IN_CART,
  labelOf,
  localStores,
  NEW_PLAN,
  NEW_STORE,
  openPlanForm,
  placeBoardLines,
  showPlanStores,
  prefillBoard,
  purchaseSummary,
  readBoard,
  recordPurchase,
  refreshBoard,
  removeBoardIsbn,
  renderBoard,
  resetBoard,
  restoreBoard,
  restoreLocalCart,
  savePlan,
  showBoardNotice,
  storeZone,
  tidyAllMoney,
  tidyMoney,
  toggleCart,
} from "./cart.js";
import { applyLabels, currentLang, setLang, t } from "./i18n.js";
import { all, get, put } from "./idb.js";
import {
  compareDoujinshi,
  doujinshiRowsFor,
  emptyFilter,
  mergeStores,
  PRESETS,
  renderFilter,
  renderList as listNodes,
  resolveFilter,
  rowsFor,
  sectionOf,
  storeLabel,
  storeValue,
} from "./lists.js";
import { clashKind, fillLabel, formatMoney, instantToWallTime } from "./receipt.js";
import {
  boardCopy,
  isbnFacts,
  ownedIsbns,
  refreshResult,
  resultCopy,
  scanInto,
  startCamera,
  stopCamera,
  submitTyped,
} from "./scan.js";
import { fold, renderCircles, renderResults, searchCircles, searchTitles } from "./search.js";
import {
  attentionList,
  COPY_SOURCES,
  dismissAttention,
  pendingCount,
  pendingPurchases,
  syncNow,
} from "./sync.js";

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
  showPlanStores();
  renderMessage();
  renderImages();
  renderStorage();
}

// The footer's storage line (D15 item 6): persisted() and the estimate's
// usage, in MB (one decimal under 10). Hidden when the API is missing.
let storageShown = null; // {persisted, usage}, or null

const formatMB = (bytes) => {
  const mb = bytes / 1024 / 1024;
  return `${mb < 10 ? mb.toFixed(1) : Math.round(mb)} MB`;
};

function renderStorage() {
  const line = $("#storage");
  line.hidden = !storageShown;
  if (!storageShown) return;
  line.classList.toggle("warn", !storageShown.persisted);
  line.textContent = t(
    storageShown.persisted ? "storagePersistent" : "storageTransient",
  ).replace("{used}", formatMB(storageShown.usage));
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

// The top level: "signin", "otp", "otp-missing" (no factor) or "app".
function showView(view, message = "") {
  rendered = true;
  const app = view === "app";
  if (!app) stopRepeat();
  if (!app) $("#list").replaceChildren(); // no titles behind a form
  $("#signin").hidden = view !== "signin";
  $("#otp").hidden = view !== "otp";
  $("#app").hidden = !app;
  $("#bar").hidden = !app;
  $("#signout").hidden = view === "signin";
  // The menu's views are the app's; on the sign-in forms it holds only the
  // language toggle (shop-purchase-list D8).
  for (const el of document.querySelectorAll("#menu [data-menu], #menu [data-menu-rule]")) {
    el.hidden = !app;
  }
  closeMenu();
  if (!app) $("#offline").hidden = true;
  if (!app) setImages(null);
  setMessage(message);
}

// Inside the app: the list, or one of the bottom bar's views. Tapping the
// shown view's button again goes back to the list. The 会計 board takes the
// store filter's 小売店 and the time as it opens; the scan view starts the
// camera, and leaving it stops the camera at once, so the light goes out
// (shop-adds-polish D10, #332).
function showPanel(name) {
  closeMenu();
  if (name === "checkout") prefillBoard(filter);
  if (name !== "scan") stopCamera();
  for (const panel of document.querySelectorAll("[data-view-panel]")) {
    panel.hidden = panel.dataset.viewPanel !== name;
  }
  for (const button of document.querySelectorAll("#bar button[data-view]")) {
    button.setAttribute("aria-pressed", String(button.dataset.view === name));
  }
  for (const entry of document.querySelectorAll("#menu [data-menu]")) {
    if (entry.dataset.menu === name) entry.setAttribute("aria-current", "page");
    else entry.removeAttribute("aria-current");
  }
  // Once the panel is shown: scan.js drops a stream that arrives off it.
  if (name === "scan") startCamera();
  if (name === "search") renderSearch();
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
  [...$("#menu").querySelectorAll("button")].find((b) => !b.hidden)?.focus();
}

function closeMenu() {
  $("#menu").hidden = true;
  $("#menu-button").setAttribute("aria-expanded", "false");
}

$("#menu-button").addEventListener("click", () => {
  if ($("#menu").hidden) openMenu();
  else closeMenu();
});
$("#menu").addEventListener("click", (event) => {
  const entry = event.target.closest("button");
  if (!entry) return;
  if (entry.dataset.menu) showPanel(entry.dataset.menu);
  closeMenu(); // the language toggle and sign-out run their own listeners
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
  if (!$("#menu").hidden && !$("#menu-wrap").contains(event.target)) closeMenu();
});

$("#bar").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-view]");
  if (!button) return;
  const pressed = button.getAttribute("aria-pressed") === "true";
  scanInto(null); // the bar's スキャン looks volumes up
  showPanel(pressed ? "list" : button.dataset.view);
});

// The list: the chosen preset over the snapshot, under the store filter
// (lists.js). Both are kept in prefs on this device and never sent.
let preset = "want";
let filter = emptyFilter();

async function renderList() {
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
  filter = resolveFilter(filter, stores, sections);
  const inPreset = rowsFor(preset, copies, emptyFilter());
  renderFilter(filter, { rows: inPreset, stores, sections, terms, publishers, series });
  const rows = rowsFor(preset, copies, filter);
  const books = doujinshiRowsFor(preset, doujinshi, circles);
  $("#list").replaceChildren(listNodes(preset, rows, books));
  $("#empty").hidden = rows.length + books.length > 0;
  const doujinshiInMarketOrder = [...doujinshi].sort(compareDoujinshi(circles));
  await boardMemoryRead();
  const isbnLines = await boardIsbns();
  renderBoard(copies, stores, filter, isbnLines, doujinshiInMarketOrder, replaced, {
    others: await boardOthers(),
    plans: {
      programs,
      rates: programRates,
      stores: programStores,
      members: programMembers,
    },
    owned: await ownedIsbns(),
    facts: await isbnFacts(isbnLines.map((line) => line.isbn)),
    times: await boardCopyTimes(),
  });
  // Set with the list, so aria-pressed means the preset's list is shown.
  for (const button of document.querySelectorAll("#presets button")) {
    button.setAttribute("aria-pressed", String(button.dataset.preset === preset));
  }
  return rows.length + books.length;
}

// A copy by 個別資料_id from the snapshot sources that hold copies (a book in
// shop_copy, or a wanted 同人誌), or undefined.
async function findCopy(id) {
  for (const name of COPY_SOURCES) {
    const row = (await snapshot(name)).find((r) => r["個別資料_id"] === id);
    if (row) return row;
  }
  // A pending copy, on no list (D17, #278): from the snapshot (a title search
  // result, or an offline scan), else from an online scan's isbn_lookup.
  const pending = (await snapshot("shop_pending_copy")).find((r) => r["個別資料_id"] === id);
  if (pending) return { ...pending, unlisted: true };
  return resultCopy(id);
}

async function setFilter(next) {
  filter = next;
  await put("prefs", filter, "filter");
  await renderList();
}

$("#presets").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-preset]");
  if (!button) return;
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
  if (!$("#plan-form").hidden) closePlanForm();
});
$("#edit-plan").addEventListener("click", () => openPlanForm($("#board-plan").value));

let savingPlan = false;
async function savePlanFromBoard() {
  if (savingPlan) return;
  savingPlan = true;
  try {
    if (!(await savePlan())) return;
    closePlanForm();
    await renderList();
  } finally {
    savingPlan = false;
  }
}

$("#plan-stores").addEventListener("change", showPlanStores);
$("#save-plan").addEventListener("click", savePlanFromBoard);
$("#cancel-plan").addEventListener("click", () => closePlanForm());
$("#plan-form").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.isComposing) return;
  if (event.target.tagName !== "INPUT" || event.target.type === "checkbox") return;
  event.preventDefault(); // not the board's submit
  savePlanFromBoard();
});

// 「＋ その他の明細」: an uncatalogued line (a bag, goods, a magazine, a
// 同人誌 with no record), its label to be typed.
$("#add-other").addEventListener("click", async () => {
  const key = await addBoardOther();
  await renderList();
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
// an owned volume, with no dialog (D13).
$("#scan-to-board").addEventListener("click", () => {
  scanInto(async (isbn) => {
    const held = await confirmCount(isbn);
    if (held > 0 && !window.confirm(t("confirmAnotherCopy").replace("{n}", held))) {
      showPanel("checkout");
      return;
    }
    const copy = await boardCopy(isbn);
    if (copy) await toggleCart(copy);
    else await addBoardIsbn(isbn);
    await renderList();
    showPanel("checkout");
    showBoardNotice(null);
    if (copy) await sync();
  });
  resetIsbnField();
  showPanel("scan");
});

// 「カゴに入れる」 on an owned volume's lookup result: one dialog, whatever
// else it would ask, then an ISBN line and the board (D13).
document.addEventListener("shop:cart-owned", async (event) => {
  const { isbn } = event.detail;
  const held = await confirmCount(isbn);
  const ask =
    t("confirmCartOwned") +
    (held > 0 ? `\n${t("confirmAnotherCopy").replace("{n}", held)}` : "");
  if (!window.confirm(ask)) return;
  await addBoardIsbn(isbn);
  await renderList();
  showPanel("checkout");
  showBoardNotice(null);
});

// The ISBN field (design D17, #279): it starts as 9784 (most of what the
// owner types is a Japanese ISBN), the caret after it, and is back at 9784
// after each ISBN taken; a refused code stays to be fixed. × empties it, for
// a 979 ISBN or a magazine code.
const ISBN_START = "9784";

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
    // left, so the lines already cleared don't linger.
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
    awaitingRecord.set(opId, summary);
    showRecorded(t("purchaseQueued"));
    await renderList(); // the recorded lines leave the board
    resetBoard(filter);
  } finally {
    // Not queued (a quota error, say): the board is as it was.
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

// A cover or mark, tapped (on the list or a result's card): shown full size
// until the next tap.
$("#app").addEventListener("click", (event) => {
  const img = event.target.closest("article.card img");
  if (!img) return;
  $("#full img").src = img.src;
  $("#full img").alt = img.alt;
  $("#full").showModal();
});
$("#full").addEventListener("click", () => $("#full").close());

// The header's image line (#259), as {key, saved, total}, or null when
// hidden: imagesSaving while downloading, with the bar; imagesSaved for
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
  const state = imagesShown;
  // A run that outlives sign-out stays out of the sign-in view.
  line.hidden = !state || $("#app").hidden;
  if (line.hidden) return;
  line.querySelector("span").textContent = t(state.key)
    .replace("{saved}", state.saved)
    .replace("{total}", state.total);
  const bar = line.querySelector("progress");
  bar.hidden = state.key !== "imagesSaving";
  bar.max = state.total;
  bar.value = state.saved;
}

// Caches the covers and marks of every listed copy (the presets together
// cover all of shop_copy), drops the ones no longer listed, and redraws the
// list when any were added. One run at a time: a sync during a run leaves
// it to finish (the next sync picks up anything newly listed).
let imagesRun = null;

function refreshImages() {
  imagesRun ??= saveImages().finally(() => {
    imagesRun = null;
  });
  return imagesRun;
}

async function saveImages() {
  const images = imagesOf(await snapshot("shop_copy"));
  const { added, saved, total, full } = await cacheImages(images, (progress) =>
    setImages({ key: "imagesSaving", ...progress }),
  );
  if (full) setImages({ key: "imagesFull", saved, total });
  else if (saved < total) setImages({ key: "imagesPartial", saved, total });
  else if (added > 0) setImages({ key: "imagesSaved", saved, total });
  else setImages(null); // nothing needed saving
  await pruneImages(images.map(imageKey));
  refreshStorage();
  if (added > 0) await renderList();
}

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
// title; then the adds and their outcomes (adds.js). Circles are drawn from
// the cache; once circle_or_title_lookup has answered for this query, each
// circle its rows cover is drawn with the server's 同人誌 instead.
// `lookup: false` (a keystroke mid-composition) never schedules a call.
async function renderSearch({ lookup = true } = {}) {
  const run = ++searchRuns;
  const query = $("#search-input").value;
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
    $("#offline").hidden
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
  $("#adds ul").replaceChildren(...renderAdds(adds));
  $("#adds").hidden = adds.length === 0;
}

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

// A button pressed on a listed add (adds.js renders them): a status, set on
// the device and sent unless it is the one the add has; or the owner's
// action on a kept add (settle-kept-adds D11), queued and sent: 再照会, a
// 出版社, or 取り下げる once confirmed (withdrawn is final).
$("#adds").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  const li = button?.closest("li[data-op-id]");
  if (!li) return;
  const label = li.querySelector(".title")?.textContent || li.dataset.isbn;
  const opId = li.dataset.opId;
  if (button.dataset.status) {
    if (button.dataset.status !== li.dataset.copyStatus) {
      setAddStatus(opId, button.dataset.status, label, sync);
    }
  } else if (button.classList.contains("retry")) {
    retryAdd(opId, label, sync);
  } else if (button.classList.contains("publisher")) {
    chooseAddPublisher(opId, Number(button.dataset.publisherId), label, sync);
  } else if (button.classList.contains("withdraw")) {
    if (window.confirm(`${label}\n${t("confirmWithdraw")}`)) withdrawAdd(opId, label, sync);
  }
});

// The kept-adds count opens the search view at the adds.
$("#kept-adds-count").addEventListener("click", async () => {
  showPanel("search");
  await renderSearch();
  $("#adds").scrollIntoView();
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

async function route() {
  const view = await assuranceView();
  if (view === "nofactor") {
    showView("otp-missing", "noFactor");
  } else if (view === "app") {
    showView("app");
    await renderList();
    await renderQueue();
    await sync();
  } else if (view === "offline") {
    // No network, and the stored session was at aal2: the cache, as it is.
    // The queue waits for `online` (or 同期) to be sent.
    showView("app");
    await renderList();
    await renderQueue();
    $("#offline").hidden = false;
  } else {
    showView(view);
    if (view === "otp") $("#otp input[name=code]").focus();
  }
}

// Sends the queue, then refreshes the snapshot (sync.js). No answer means
// offline: the cached list stays, and #offline says so. A pass refused at
// aal2 shows its reason; one that left aal2 is routed by `shop:auth`.
// `feedback`: the owner asked (a pull or 同期), so #pull shows 同期中… and
// then how it ended (shop-adds-polish D15); the app's own syncs show nothing.
// A pass that ends `ok` stores its time, which the outbox row shows.
async function sync({ feedback = false } = {}) {
  if (!feedback) return syncPass(() => {});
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

async function syncPass(verdict) {
  let result;
  try {
    result = await syncNow();
  } catch (error) {
    // The repeat re-arms on every exit: a pass that threw still left the add
    // waiting (shop-adds-polish D6).
    setMessage({ text: String(error?.message ?? error) });
    verdict("syncFailed");
    await scheduleRepeat();
    return;
  }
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
  await scheduleRepeat();
  // busy: another tab's pass, whose end this tab can't see; auth: the app
  // leaves for sign-in. Either way the strip just closes.
  if (result.state === "busy" || result.state === "auth") {
    verdict(null);
    return;
  }
  if (result.state === "refused") {
    setMessage({ text: String(result.error?.message ?? result.error) });
    verdict("syncFailed");
    return;
  }
  $("#offline").hidden = result.state !== "offline";
  await renderList();
  verdict(result.state === "ok" ? "synced" : "syncOffline");
  if (result.state === "ok") await refreshImages();
}

// The last sync that reached the server (D15): its time in `prefs`, shown in
// the outbox row as hh:mm, with M/D before it when not today (and the year
// when not this year), so offline the row still says when it last synced.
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

// A status as the glossary names it (status.*), or — when unknown.
const statusLabel = (status) => (status == null ? "—" : t(`status.${status}`));

// How the attention list names a write and says why it was refused.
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
  if (reason?.to !== undefined) {
    const change = `${statusLabel(reason.from)} → ${statusLabel(reason.to)}`;
    return `${name}: ${t("changedElsewhere")} (${change}; ${t("nowStatus")} ${statusLabel(reason.actual)})`;
  }
  // A clash of store, time and number: asks for the number, or says this
  // receipt may be recorded already (purchase-transaction-number D8).
  const clash = item.kind === "purchase" ? clashKind(reason, payload) : null;
  if (clash) return `${name}: ${t(clash)}`;
  return `${name}: ${reason?.message ?? ""}${reason?.code ? ` (${reason.code})` : ""}`;
}

// One line of a purchase as 「title ¥price」, in the purchase's currency:
// the copy's name from the entry's meta, else the snapshot, else its id; an
// ISBN-only line's ISBN; an uncatalogued line's label. A discount follows, as
// 「割引 −$1.40」 (the plan is named once, on the purchase: discount-plan D3).
async function lineText(item, line) {
  const { currency } = item.payload;
  const id = line["個別資料_id"];
  const other = line.uncatalogued;
  let name = line.isbn ?? (other ? `「${other.label}」×${other.quantity ?? 1}` : undefined);
  if (id != null) {
    const row = await findCopy(id);
    name = item.meta?.titles?.[id] || (row ? labelOf(row) : `#${id}`);
  }
  const price = line.price == null ? t("unpriced") : formatMoney(line.price, currency);
  const off = (line.discounts ?? []).map(
    (d) => ` ${t("discount")} −${formatMoney(d.amount, currency)}`,
  );
  return `${name} ${price}${off.join("")}`;
}

// A purchase's store, as {label, zone}: its 小売店 row, or the new store it
// names (receipt-details D9, D10).
async function purchaseStore(payload) {
  const storeId = payload?.["小売店_id"];
  if (storeId == null) {
    const store = {
      english_name: payload?.new_store_english_name,
      japanese_name: payload?.new_store_japanese_name,
      store_location: payload?.new_store_location,
      country: payload?.new_store_country ?? "jp",
    };
    return { label: storeLabel(store), zone: storeZone(store) };
  }
  const row = (await snapshot("小売店")).find((r) => r.id === storeId);
  return { label: row ? storeLabel(row) : `#${storeId}`, zone: storeZone(row) };
}

// A purchase's receipt, so it can be read and re-entered: the store and time
// (on the store's clock), then each line's title (or ISBN, or label) and
// price, then the receipt total. Names come from the entry's meta (as the
// board showed them), else the snapshot, else the id.
async function receiptNodes(item) {
  const { payload, meta } = item;
  const p = (text) => {
    const el = document.createElement("p");
    el.textContent = text;
    return el;
  };
  const store = await purchaseStore(payload);
  const where = meta?.store || store.label;
  const when = new Date(payload?.purchased_at);
  const time = Number.isNaN(when.getTime())
    ? ""
    : instantToWallTime(when, store.zone).replace("T", " ");
  const lines = document.createElement("ul");
  for (const line of payload?.lines ?? []) {
    const li = document.createElement("li");
    li.className = "receipt-line";
    li.textContent = await lineText(item, line);
    lines.append(li);
  }
  // The purchase's plan, by name, once (discount-plan D3).
  const planId = payload?.discount_program_id;
  const plan =
    planId == null ? null : (await snapshot("discount_program")).find((r) => r.id === planId);
  const box = document.createElement("div");
  box.className = "receipt";
  // The receipt's number, as receipts print it (purchase-transaction-number
  // D3).
  const number = payload?.store_transaction_id;
  const head = `${where} ${time}${number ? ` No. ${number}` : ""}`;
  box.append(p(plan ? `${head} ${t("discountPlan")}: ${plan.name}` : head), lines);
  if (payload?.total != null) {
    box.append(p(`${t("receiptTotal")} ${formatMoney(payload.total, payload.currency)}`));
  }
  return box;
}

// #pending: the writes waiting to be sent, and #pending-purchases their
// receipts; #unsent-adds: the adds; and #attention: the refused ones, each
// with a button to dismiss it, and a refused purchase with its receipt and
// 「ボードに戻す」; #kept-adds: the adds waiting on the owner, hidden at none.
// The search view, when shown, is redrawn too: it lists the adds' states.
async function renderQueue() {
  const [{ writes, adds }, refused, pending, known] = await Promise.all([
    pendingCount(),
    attentionList(),
    pendingPurchases(),
    knownAdds(),
  ]);
  $("#pending .count").textContent = String(writes);
  $("#unsent-adds").textContent = String(adds);
  await renderLastSync();
  const kept = known.filter(needsOwner).length;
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
  $("#attention").hidden = refused.length === 0;
  if (!$("#view-search").hidden) await renderSearch();
}
document.addEventListener("shop:queue", () => renderQueue());

// 「ボードに戻す」: a refused purchase's lines go back on the 会計 board with
// their prices and discounts, and its store, time, currency, totals and tax.
// Never loses a line:
// - a copy still listed goes back in the cart (a status write, when it left
//   it); one shown `purchased` only because of this refused receipt (its
//   refusal came, but the snapshot refresh after it didn't) goes back to `in
//   cart` locally, as the server still has it;
// - an ISBN-only or uncatalogued line becomes one keyed by this receipt and
//   its place, so a second tap adds nothing twice;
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
  for (const [index, line] of (payload.lines ?? []).entries()) {
    const id = line["個別資料_id"];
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

// Dismissing a refused purchase asks first: its receipt is held only there.
$("#attention").addEventListener("click", async (event) => {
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
  const { opId, kind } = button.closest("li").dataset;
  if (kind === "purchase" && !window.confirm(t("confirmDismissPurchase"))) return;
  await dismissAttention(opId);
});

// Sync triggers besides launch and the cart (design D9): back to the
// foreground, the network back, and 同期. Only while the app view is up.
// While an add the server has waits for the worker (処理待ち), each sync also
// sets one repeat 30 s on (scheduleRepeat, shop-adds-polish D6); hiding the
// page or leaving the app view clears it, and the next sync decides again.
const appShown = () => !$("#app").hidden && storedSession();
const pageVisible = () => document.visibilityState === "visible";
document.addEventListener("visibilitychange", () => {
  if (pageVisible()) refreshStorage();
  if (pageVisible() && appShown()) sync();
  if (!pageVisible()) stopRepeat();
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

const pullAllowed = () =>
  appShown() &&
  $("#view-scan").hidden &&
  !document.querySelector("dialog[open]") &&
  !$("#pull").dataset.state?.startsWith("sync") &&
  (document.scrollingElement?.scrollTop ?? 0) <= 0;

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
    pullFrom = event.touches.length === 1 && pullAllowed() ? event.touches[0].clientY : null;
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
  if (!waiting || !appShown() || !pageVisible()) return;
  stopRepeat(); // a sync that finished meanwhile may have set one
  repeatTimer = setTimeout(() => {
    repeatTimer = null;
    if (appShown() && pageVisible()) sync();
  }, REPEAT_MS);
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

$("#lang").addEventListener("click", async () => {
  setLang(currentLang() === "ja" ? "en" : "ja");
  relabel();
  await put("prefs", currentLang(), "lang");
  // The filter's option labels ("any store") are written by renderFilter.
  if (!$("#app").hidden) {
    await renderList();
    await renderQueue();
  }
});

// Boot -------------------------------------------------------------------

// One version per launch (design D17): a launch loads the cached build
// first, and the new worker it finds (skipWaiting and clients.claim in sw.js)
// takes over a page still running the old files. The page then reloads into
// the new build at once, so the HTML and the scripts are one build. A first
// install (no worker before) changes nothing on screen and isn't reloaded.
// Queued writes, the cart and the board's ISBN lines are in IndexedDB; the
// reload comes seconds after a launch or a return, before much is typed.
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
  relabel();
  setMessage("loading");
  registerServiceWorker();
  Promise.resolve(navigator.storage?.persist?.())
    .catch(() => {})
    .finally(refreshStorage);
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
