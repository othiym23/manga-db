// The cart and the 会計 board (spec client/shopping-pwa: Putting a copy in
// the cart, Checkout records the purchase; design D4, D5; receipt-details
// design D9, D12, D13).
// 「カゴに入れる」 queues a compare-and-set from the status the card showed to
// `in cart`, and saves that status in the `cart` store (個別資料 id → status);
// 「カゴの中 ✓」 and the board's 「カゴから外す」 queue the way back.
// 「購入を記録」 queues one record_purchase. All go through the outbox, so they
// work offline, and a recorded purchase is never lost to a failed request.
// A row is any snapshot row with 個別資料_id and status: a book copy from
// shop_copy, or a 同人誌 copy from doujinshi_purchase_list. When a copy went
// into the cart is kept beside it, under "copy:<id>" as {key, copy,
// added_at} (D29), so the board lists every line in the order put on it.
// 「＋ スキャンして追加」 puts an ISBN-only line on the board: kept in the
// `cart` store under its line key "isbn:<ISBN>:<uuid>" as {key, isbn,
// added_at}, and recorded with the purchase (record_purchase takes a copy of a
// known ISBN, makes one, or queues an add). One ISBN may be on several lines:
// two copies on one receipt. A magazine issue's line is kept the same way
// under "jan:<code>:<uuid>" as {key, jan, label, added_at}, and recorded as
// {"jan": code} (shop-magazines D10, D11): nothing is written for it until
// the purchase is recorded. 「＋ その他の明細」 puts an uncatalogued line
// (a bag, goods, a magazine, a 同人誌 with no record) on the board, kept the
// same way under "other:<uuid>" as {key, other: true, added_at}; its kind,
// label, code and quantity are typed on the board, as prices are.
// 「新しい店…」 (design D16, receipt-details D9) adds a store kept on the
// device, in prefs `newStores` as [{id: "new:<uuid>", english_name,
// japanese_name, store_location, country}]; a purchase there carries its
// names, branch and country, and record_purchase creates the 小売店 (or finds
// it). Once the snapshot has the row, the menus show the row instead
// (lists.js mergeStores) and the device's entry is dropped.
// The board is in the receipt's currency, yen or dollars (D13): the store's
// (dollars in the United States) unless the owner switched it, and its time
// is read on the store's clock (receipt.js). The purchase is made under one
// discount plan (a discount_program) or none, the store's one program unless
// the owner chose; each line's discount is an amount (discount-plan D3, D4).
import { coverNode } from "./cover.js";
import { db, REQUEST_TIMEOUT_MS, timed } from "./auth.js";
import { refreshSources, snapshot } from "./cache.js";
import { applyLabels, boardWhenText, t } from "./i18n.js";
import { all, del, get, put, tx } from "./idb.js";
import {
  addImage,
  compareRows,
  issueCode,
  rowImages,
  sameStore,
  sortStores,
  storeKey,
  storeLabel,
  storeValue,
  titleNodes,
  titleWithVolume,
} from "./lists.js";
import {
  boardTotal,
  cleanReceiptNumber,
  currencySign,
  deviceZone,
  memberPlanFor,
  discountFor,
  feeChanges,
  fillLabel,
  formatMoney,
  instantToWallTime,
  nextPeriod,
  parseMoney,
  periodProblem,
  periodsOf,
  periodStatus,
  rateFromTax,
  splitStoreName,
  storePlan,
  storeZone,
  taxFromTotal,
  wallTimeToInstant,
} from "./receipt.js";
import { addLocalCopy, copyLineKey, enqueue, setLocalStatus, withRetry } from "./sync.js";

export const IN_CART = "in cart";

// Review Focus 2: a copy put in the cart elsewhere (Studio, another device,
// before a reinstall) has no saved status here, and returns to `want`.
const UNKNOWN_EARLIER = "want";

// How the attention list and the board name a copy.
export function labelOf(row) {
  return [row["著作の優先タイトル"] ?? row.title, row["巻次"]]
    .filter((part) => part != null && part !== "")
    .join(" ");
}

// Copies with a toggle being queued: a second tap waits for the first.
const busy = new Set();

// Toggles a copy from the status it showed into the cart, or back out.
// Resolves with the status queued, or null when a toggle was already running.
export async function toggleCart(row) {
  const id = row["個別資料_id"];
  if (busy.has(id)) return null;
  busy.add(id);
  try {
    const from = row.status;
    const into = from !== IN_CART;
    const to = into ? IN_CART : ((await get("cart", id)) ?? UNKNOWN_EARLIER);
    await enqueue("status", { id, from, to, label: labelOf(row) }, (t) => {
      // A pending copy from a scan result is in no snapshot (D17, #278).
      if (row.unlisted) addLocalCopy(t, { ...row, status: to });
      else setLocalStatus(t, id, to);
      const cart = t.objectStore("cart");
      const timeKey = copyLineKey(id);
      if (into) {
        cart.put(from, id);
        cart.put({ key: timeKey, copy: id, added_at: new Date().toISOString() }, timeKey);
      } else {
        cart.delete(id);
        cart.delete(timeKey);
      }
    });
    return to;
  } finally {
    busy.delete(id);
  }
}

// Stores and their clocks (design D16; receipt-details D9, D10) -------------

// The board's store menu's last entry, which opens the new-store fields.
export const NEW_STORE = "new";
const NEW_STORES = "newStores";

// A store's zone, and the device's (receipt.js, so the purchase list's rows
// can use them in bun: shop-purchase-list D5).
export { deviceZone, storeZone };

// The currency a store's receipts are in (D13): dollars in the United States.
export const storeCurrency = (store) => (store?.country === "us" ? "usd" : "jpy");

// A store kept on this device. One kept by the app before receipt-details
// has a one-line title, split as the migration split the 小売店 rows (D9).
const keptStore = (store) =>
  store.english_name === undefined
    ? {
        id: store.id,
        ...splitStoreName(store.title),
        store_location: store.store_location ?? null,
        country: "jp",
      }
    : store;

// The stores kept on this device.
export async function localStores() {
  return ((await get("prefs", NEW_STORES)) ?? []).map(keptStore);
}

// Adds a store kept on the device, unless one is listed under that English
// name and branch already: a 小売店 row (`rows`, from the snapshot) or an
// earlier added store. `fields` are {english_name, japanese_name,
// store_location, country}. Resolves with the store's id, or null for a blank
// English name.
export async function addLocalStore(fields, rows = []) {
  const key = storeKey(fields.english_name, fields.store_location);
  if (key.english_name === "") return null;
  const row = rows.find((r) => sameStore(r, key));
  if (row) return row.id;
  const japanese = String(fields.japanese_name ?? "").trim();
  const store = {
    ...key,
    japanese_name: japanese === "" ? null : japanese,
    country: fields.country ?? "jp",
  };
  let id = null;
  await tx(["prefs"], "readwrite", (t) => {
    const prefs = t.objectStore("prefs");
    const request = prefs.get(NEW_STORES);
    request.onsuccess = () => {
      const local = (request.result ?? []).map(keptStore);
      const found = local.find((s) => sameStore(s, key));
      if (found) {
        id = found.id;
        return;
      }
      id = `new:${crypto.randomUUID()}`;
      prefs.put([...local, { id, ...store }], NEW_STORES);
    };
  });
  return id;
}

// Drops the device's stores whose 小売店 row has arrived (`ids`, a Set).
export function dropLocalStores(ids) {
  return tx(["prefs"], "readwrite", (t) => {
    const prefs = t.objectStore("prefs");
    const request = prefs.get(NEW_STORES);
    request.onsuccess = () => {
      const local = request.result ?? [];
      const left = local.filter((store) => !ids.has(store.id));
      if (left.length !== local.length) prefs.put(left, NEW_STORES);
    };
  });
}

// What the board remembers per store, on this device (D13): the last tax
// rate used in dollars. Read once per page. (The discount plan comes from
// the server's programs, not from here: discount-plan D4.)
const MEMORY = "boardMemory";
let memory = { rates: {} };
const memoryRead = get("prefs", MEMORY).then(
  (saved) => {
    if (saved) memory = { rates: saved.rates ?? {} };
  },
  () => {},
);

export const boardMemoryRead = () => memoryRead;

// Keeps a recorded board's dollar tax rate for its store, when the owner
// typed it: a calculated rate is not remembered (D23). A convenience: a
// failed write is ignored, so a purchase already queued always goes on to
// reset the board.
export async function rememberBoard(board, store) {
  if (!store) return;
  if (board.currency === "usd" && board.taxes.length > 0 && !board.taxes[0].rate_calculated) {
    memory.rates[store] = String(board.taxes[0].rate);
  }
  try {
    await put("prefs", memory, MEMORY);
  } catch {
    // kept in memory for this page only
  }
}

// The 会計 board -------------------------------------------------------------

// The board's lines kept in the `cart` store that pass `keep`, in the order
// added.
async function boardEntries(keep) {
  const byAdded = (a, b) =>
    a.added_at < b.added_at ? -1 : a.added_at > b.added_at ? 1 : a.key < b.key ? -1 : 1;
  return (await all("cart"))
    .filter((entry) => typeof entry?.key === "string" && keep(entry))
    .sort(byAdded);
}

// The board's ISBN-only lines, {key, isbn, added_at}, and magazine-code
// lines, {key, jan, label, added_at}, in the order added.
export const boardIsbns = () =>
  boardEntries((entry) => typeof entry.isbn === "string" || typeof entry.jan === "string");

// The board's uncatalogued lines, {key, other, added_at}, in the order added.
export const boardOthers = () => boardEntries((entry) => entry.other === true);

// When each copy went into the cart on this device (D29): line key
// ("copy:<id>") → added_at. A copy carted elsewhere, or before D29, has none.
export async function boardCopyTimes() {
  const entries = await boardEntries((entry) => entry.copy != null);
  return new Map(entries.map((entry) => [entry.key, entry.added_at]));
}

// Lines put back by 「ボードに戻す」 (`keys`, line keys in the receipt's line
// order) go after what is on the board, in that order (D29): each gets a
// time a millisecond after the one before, from now. A copy line's time is
// written whether toggleCart carted it just now or it was in the cart
// already.
export function placeBoardLines(keys) {
  const base = Date.now();
  return tx(["cart"], "readwrite", (t) => {
    const cart = t.objectStore("cart");
    keys.forEach((key, index) => {
      const added_at = new Date(base + index).toISOString();
      const copy = /^copy:([0-9]+)$/.exec(key);
      if (copy) {
        cart.put({ key, copy: Number(copy[1]), added_at }, key);
        return;
      }
      const request = cart.get(key);
      request.onsuccess = () => {
        if (request.result) cart.put({ ...request.result, added_at }, key);
      };
    });
  });
}

// Adds an ISBN-only line, even when the ISBN is on the board already.
// Resolves with its line key: a new one, or `key` (an existing line under it
// is kept, so adding it again adds nothing).
export async function addBoardIsbn(isbn, key = `isbn:${isbn}:${crypto.randomUUID()}`) {
  if (await get("cart", key)) return key;
  await put("cart", { key, isbn, added_at: new Date().toISOString() }, key);
  return key;
}

// Adds a magazine issue's line by its 491 code (shop-magazines D10), `label`
// its `{magazine} {年月次}`, under `key` as addBoardIsbn does.
export async function addBoardJan(jan, label, key = `jan:${jan}:${crypto.randomUUID()}`) {
  if (await get("cart", key)) return key;
  await put("cart", { key, jan, label, added_at: new Date().toISOString() }, key);
  return key;
}

// How many copies of an ISBN or magazine code this purchase holds already:
// its lines plus the copies of it `in cart` in the snapshot (the board lists
// those as copy lines). A further copy asks first when this is above zero
// (D13).
export async function confirmCount(code) {
  const plain = (isbn) => String(isbn ?? "").replace(/-/g, "");
  const inCart = (await snapshot("shop_copy")).filter(
    (row) => row.status === IN_CART && (plain(row.isbn) === code || row["書籍JANコード"] === code),
  ).length;
  const lines = await boardIsbns();
  return inCart + lines.filter((line) => line.isbn === code || line.jan === code).length;
}

// Adds an uncatalogued line (「＋ その他の明細」), under `key` when given.
// `prefill` ({kind, label, code}) fills its fields when it is drawn: a 491
// code the board can't place is a `magazine` line with its code and label
// (shop-magazines D11).
export async function addBoardOther(key = `other:${crypto.randomUUID()}`, prefill = null) {
  if (await get("cart", key)) return key;
  const entry = { key, other: true, added_at: new Date().toISOString() };
  await put("cart", prefill ? { ...entry, prefill } : entry, key);
  return key;
}

// Copies a refused purchase had marked `purchased` on this device go back to
// `in cart` in the snapshot (the server never took the purchase).
export function restoreLocalCart(ids) {
  if (ids.length === 0) return Promise.resolve();
  return tx(["snapshot"], "readwrite", (t) => {
    for (const id of ids) setLocalStatus(t, id, IN_CART);
  });
}

export function removeBoardIsbn(key) {
  return del("cart", key);
}

// A board line's key: its copy, or its ISBN-only or uncatalogued line's own.
const lineKey = (li) => li.dataset.lineKey ?? copyLineKey(li.dataset.copyId);

// The line keys of the ISBN-only and uncatalogued lines on the board, for
// recordPurchase.
export function boardLineKeys() {
  return [...document.querySelectorAll("#board-lines li[data-line-key]")].map(
    (li) => li.dataset.lineKey,
  );
}

// The notice under the lines, or none (key null). `n` is the copy this line
// makes of its ISBN: 「（2冊目）」.
export function showBoardNotice(key, n = 0) {
  const notice = document.getElementById("board-notice");
  notice.hidden = !key;
  if (key) {
    notice.dataset.noticeKey = key;
    notice.dataset.n = String(n);
  } else {
    delete notice.dataset.noticeKey;
  }
  renderNotice();
}

function renderNotice() {
  const notice = document.getElementById("board-notice");
  const key = notice.dataset.noticeKey;
  notice.textContent = key ? t(key).replace("{n}", notice.dataset.n) : "";
}

// 「複本」 on a line whose ISBN the snapshot shows owned, or that is a further
// line of an ISBN already on the board: a hint only, with no dialog (D13).
// An uncatalogued line has no body, so no mark: it is skipped (D28; reading
// its mark threw, and the rest of the board was left undrawn).
function markDuplicates(lines, owned) {
  const seen = new Set();
  for (const li of lines) {
    if (li.dataset.other) continue;
    const isbn = li.querySelector(".isbn")?.textContent ?? "";
    const further = isbn !== "" && seen.has(isbn);
    if (isbn !== "") seen.add(isbn);
    li.querySelector("p.mark").hidden = !(further || owned.has(isbn)); // 複本, not the 結合商標
  }
}

// An ISBN-only line's title and 巻次 when the snapshot knows the ISBN, and
// シリーズ新刊 or 新規 (D27); hidden when there is none. A magazine issue's
// line likewise by its code, or the label it was put on with (an issue not
// catalogued yet, D11). Written on every draw, so a refreshed snapshot shows
// on lines already drawn.
function describeIsbnLines(lines, facts) {
  for (const li of lines) {
    const code = li.dataset.isbn ?? li.dataset.jan;
    if (code === undefined) continue;
    const { title: known = null, parts = null, label = null } = facts.get(code) ?? {};
    const title = known ?? (li.dataset.label || null);
    const titleLine = li.querySelector(".title");
    // The 巻次 kept with the title's end (ui-audit-rules D3).
    if (known && parts) titleLine.replaceChildren(...titleNodes(...parts));
    else titleLine.textContent = title ?? "";
    titleLine.hidden = !title;
    const kind = li.querySelector(".kind");
    kind.hidden = !label;
    if (label) {
      kind.dataset.i18n = label;
    } else {
      delete kind.dataset.i18n;
      kind.textContent = "";
    }
  }
}

const boardForm = () => document.getElementById("board");

// The chosen store's option, whose dataset holds its country and zone
// (renderBoard), or null.
function chosenStore() {
  const option = boardForm().store.selectedOptions[0];
  return option && option.value !== "" && option.value !== NEW_STORE ? option.dataset : null;
}

const boardZone = () => chosenStore()?.zone ?? deviceZone();

// The board's currency, as its switch shows.
export const boardCurrency = () => boardForm().currency.value;

const two = (n) => String(n).padStart(2, "0");

// An instant as the datetime-local value the board shows: `zone`'s wall time,
// to the second (two purchases at a store in one minute stay apart).
const boardTime = (instant, zone) =>
  `${instantToWallTime(instant, zone)}:${two(instant.getUTCSeconds())}`;

const touched = (el) => Boolean(el.dataset.touched);

// The discount programs the plan menu offers (renderBoard): the
// discount_program, discount_program_rate, discount_program_store and
// discount_program_member_number rows, and the discount_program_fee rows
// (plan-fees D6).
let plans = { programs: [], rates: [], stores: [], members: [], fees: [] };

// A program's member-number row, or undefined (purchase-transaction-number
// D5).
const planMember = (id) =>
  (plans.members ?? []).find((m) => String(m.discount_program_id) === String(id));

// The program whose member number the board's receipt number is, as
// {name, member_number}, or null: asked before recording (D9).
export function boardMemberPlan(board) {
  const row = memberPlanFor(
    board?.store_transaction_id,
    board?.discount_program_id,
    plans.members ?? [],
  );
  if (!row) return null;
  const program = plans.programs.find((p) => String(p.id) === String(row.discount_program_id));
  return { name: program?.name ?? "", member_number: row.member_number };
}

// A program's rate as the percentage field shows it, or "" with none.
const planRate = (id) => {
  const row = plans.rates.find((r) => String(r.discount_program_id) === String(id));
  return row ? String(Number(row.rate)) : "";
};

// 「会員期限切れ（2027/12/18まで）」 under the plan when its periods ended
// before the purchase date, which is the date the board shows (the store's
// clock; plan-fees D4). Nothing for a plan with no periods or a date before
// its first; the plan stays chosen. Written again when the language changes.
export function showPlanLapsed() {
  const note = document.getElementById("board-lapsed");
  const form = boardForm();
  const periods = /^[0-9]+$/.test(form.plan.value) ? periodsOf(plans.fees, form.plan.value) : [];
  const { lapsedAfter } = periodStatus(periods, form.purchased_at.value.slice(0, 10));
  note.hidden = !lapsedAfter;
  note.textContent = lapsedAfter ? fillLabel(t("planFeeLapsed"), "date", slashDate(lapsedAfter)) : "";
}

// The board's defaults for its store, for each field the owner has not set
// (D13): the store's currency; prices excluding tax in dollars; a tax rate of
// 10 in yen, and the store's last rate in dollars; bought at home in dollars
// and in luggage in yen (D24); the one program covering the store as the plan
// (discount-plan D4), and the plan's rate as the percentage (D2); and now on
// the store's clock.
function applyStoreDefaults() {
  const form = boardForm();
  const store = chosenStore();
  const value = form.store.value;
  if (!touched(form.currency)) form.currency.value = store?.currency ?? "jpy";
  const currency = form.currency.value;
  if (!touched(form.prices_exclude_tax)) form.prices_exclude_tax.checked = currency === "usd";
  if (!touched(form.tax_rate)) {
    form.tax_rate.value = currency === "usd" ? (memory.rates[value] ?? "") : "10";
    delete form.tax_rate.dataset.calculated;
  }
  if (!touched(form.brought_home)) form.brought_home.checked = currency === "usd";
  if (!touched(form.plan) && form.plan.value !== NEW_PLAN) {
    const plan = String(storePlan(value, plans.stores) ?? "");
    form.plan.value = [...form.plan.options].some((o) => o.value === plan) ? plan : "";
  }
  const percent = form.querySelector("#discount-all input[name=discount_all_percent]");
  if (!touched(percent)) percent.value = planRate(form.plan.value);
  // Shown only while a saved plan is chosen, its place kept without one, so
  // the plan menu keeps its width (shop-checkout-polish D3).
  document.getElementById("edit-plan").classList.toggle("unset", !/^[0-9]+$/.test(form.plan.value));
  // The plan's member number under the plan, so it is told from the
  // receipt's (purchase-transaction-number D6).
  const member = planMember(form.plan.value);
  document.getElementById("board-member").hidden = !member;
  document.querySelector("#board-member .number").textContent = member?.member_number ?? "";
  if (!touched(form.purchased_at)) form.purchased_at.value = boardTime(new Date(), boardZone());
  showPlanLapsed();
  // A store that changes the currency re-reads the money typed, as the
  // switch does, so ¥1,430 shows as $1,430.00 rather than passing unseen.
  const before = form.dataset.currency;
  form.dataset.currency = currency;
  if (before !== undefined && before !== currency) tidyAllMoney();
  const sign = currencySign(currency);
  for (const input of form.querySelectorAll("input.money")) input.placeholder = sign;
  document.getElementById("tax-label").dataset.i18n = form.prices_exclude_tax.checked
    ? "tax"
    : "taxIncluded";
  applyLabels(document.getElementById("board-totals"));
}

// The tax and rate the board can work out (D23). The tax, while the owner
// hasn't typed in it, is the total less the lines' net when the prices
// exclude tax. The rate is calculated from the tax when it is blank and
// untouched after the store's defaults, or holds a calculated rate (also
// one the owner emptied: app.js marks it on leaving the field); it is
// marked 計算値. A tax that has no rate and none to calculate is not
// recorded, and the note says so.
function applyTaxFigures() {
  const form = boardForm();
  const currency = boardCurrency();
  const lines = [...form.querySelectorAll("#board-lines li")].map((li) => readLine(li, currency));
  const readable = lines.every((line) => line.invalid.length === 0);
  const amount = (input) => {
    const value = parseMoney(input.value, currency);
    return Number.isNaN(value) ? null : value;
  };
  const pricesExcludeTax = form.prices_exclude_tax.checked;
  if (!touched(form.tax)) {
    const tax = readable ? taxFromTotal(lines, amount(form.total), pricesExcludeTax, currency) : null;
    const text = tax === null ? "" : formatMoney(tax, currency);
    if (form.tax.value !== text) form.tax.value = text;
  }
  const rate = form.tax_rate;
  if (rate.dataset.calculated || (!touched(rate) && rate.value.trim() === "")) {
    const value = readable ? rateFromTax(lines, amount(form.tax), pricesExcludeTax, currency) : null;
    rate.value = value === null ? "" : String(value);
    if (value !== null) rate.dataset.calculated = "1";
  }
  const note = document.getElementById("rate-note");
  const key =
    rate.dataset.calculated && rate.value !== ""
      ? "rateCalculated"
      : amount(form.tax) !== null && rate.value.trim() === ""
        ? "rateMissing"
        : null;
  note.hidden = key === null;
  if (key !== null && note.dataset.i18n !== key) {
    note.dataset.i18n = key;
    note.textContent = t(key);
  }
}

// Fills the store from the store filter, and the store's defaults, unless the
// owner has set them on the board since it was last reset.
export function prefillBoard(filter) {
  const form = boardForm();
  if (!touched(form.store)) form.store.value = filter.store ?? "";
  refreshBoard();
}

// After a purchase is recorded: every field blank, store, currency and time
// prefilled. `keepStore` (「会計をクリア」, D28): the store and plan stay as
// chosen, the owner's choice still the owner's. prefillBoard's refreshBoard
// keeps the blank board, so nothing of the receipt is left (till-safety D4).
export function resetBoard(filter, { keepStore = false } = {}) {
  const form = boardForm();
  showBoardNotice(null);
  for (const input of [form.total, form.tax]) input.value = "";
  form.tax_free.checked = false;
  const percent = form.querySelector("#discount-all input[name=discount_all_percent]");
  for (const el of [
    ...(keepStore ? [] : [form.store, form.plan]),
    form.purchased_at,
    form.currency,
    form.tax,
    form.tax_rate,
    form.prices_exclude_tax,
    form.brought_home,
    percent,
  ]) {
    delete el.dataset.touched;
  }
  delete form.tax_rate.dataset.calculated;
  // The receipt's number is never prefilled or remembered (D3).
  form.store_transaction_id.value = "";
  clashed = null;
  keepHeld = false;
  prefillBoard(filter);
}

// A refused purchase put back on the board (「ボードに戻す」): its store,
// time, currency, plan, totals and tax are set as the owner's own, and its
// lines' fields (line key → {price, discount, kind, label, code, quantity})
// fill their blank fields when the board is next drawn. restoredStore is a
// store id, or a new store's {english_name, store_location}, found among the
// menu's stores when the board is next drawn; restoredPlan is the plan's
// value ("" for none), chosen when the menu is next drawn.
let restoredStore = null;
let restoredPlan = null;
const restoredFields = new Map();

// The receipt being entered, kept on this device (till-safety D2 to D4): the
// prefs record `board`, {fields, lines}. `fields` maps each board-wide field's
// name to {value, touched, calculated}; `lines` maps each line's key to its
// typed fields, by data-field. refreshBoard writes it, but only once the
// record read at launch has been applied by the first renderBoard (D3), so a
// draw at launch can't overwrite the receipt with a blank board. Read once
// per page, as boardMemory is.
const KEPT = "board";
// The fields that are the owner's once touched (app.js setsBoard): a touched
// one is restored as the owner's, and an untouched one is left to
// applyStoreDefaults and applyTaxFigures, which calculate it again.
const TOUCHABLE = [
  "store",
  "purchased_at",
  "currency",
  "plan",
  "discount_all_percent",
  "tax",
  "tax_rate",
  "prices_exclude_tax",
  "brought_home",
];
// The fields that are always the owner's, restored as they were.
const TYPED = ["total", "store_transaction_id", "tax_free"];
let keptBoard = null;
let keptApplied = false;
// The read failed: the record may still hold a receipt, so a board with
// nothing typed on it isn't written over it.
let keptUnread = false;
// Set while a receipt is being recorded or cleared, until resetBoard: the
// board still shows it, and must not write it back (till-safety D4).
let keepHeld = false;
// The JSON last written, so an unchanged board isn't written again.
let lastKept = null;
const keptKeys = new Set(); // lines restored from the record, not yet drawn
const keptRead = get("prefs", KEPT).then(
  (saved) => {
    keptBoard = saved ?? null;
  },
  () => {
    keptUnread = true;
  },
);

// Awaited before the first renderBoard, as boardMemoryRead is.
export const boardKeptRead = () => keptRead;

const boardField = (name) => boardForm().elements.namedItem(name);

// Whether a record holds a field of the receipt the owner set, other than
// the store and the plan, which 「会計をクリア」 keeps.
const ownerSet = (record) =>
  Object.entries(record?.fields ?? {}).some(([name, field]) =>
    name === "store" || name === "plan"
      ? false
      : TOUCHABLE.includes(name)
        ? field?.touched === true
        : field?.value !== "" && field?.value !== false && field?.value != null,
  );

// Whether a receipt is being entered (D5): the kept board holds a line, or a
// field the owner set (ownerSet). As read at launch.
export async function receiptBeingEntered() {
  await keptRead;
  if (!keptBoard) return false;
  return Object.keys(keptBoard.lines ?? {}).length > 0 || ownerSet(keptBoard);
}

// Writes the record, unless it is the one last written.
function writeKept(record) {
  const json = JSON.stringify(record);
  if (json === lastKept) return;
  lastKept = json;
  put("prefs", record, KEPT).catch(() => {
    lastKept = null; // the next change writes again
  });
}

// The receipt is forgotten as it is recorded (in recordPurchase's
// transaction) or cleared, before the awaits that follow: until resetBoard,
// the board still shows it, and keepBoard writes nothing (D4). A clear keeps
// the store and the plan, as resetBoard's keepStore does.
export function forgetReceipt({ keepStore = false } = {}) {
  keepHeld = true;
  lastKept = null;
  if (!keepStore) return;
  const fields = {};
  for (const name of ["store", "plan"]) {
    const el = boardField(name);
    let value = el.value;
    if (value === NEW_STORE || value === NEW_PLAN) value = el.dataset.before ?? "";
    fields[name] = { value, touched: touched(el), calculated: false };
  }
  writeKept({ fields, lines: {} });
}

// A record or clear that failed: the board is kept again.
export function keepReceiptAgain() {
  keepHeld = false;
}

// The board as it is now, kept (D2). A store or plan whose 「新しい…」 form
// is open is kept as the one chosen before it (the forms are not kept).
function keepBoard() {
  if (!keptApplied || keepHeld) return;
  const fields = {};
  for (const name of [...TOUCHABLE, ...TYPED]) {
    const el = boardField(name);
    let value = el.type === "checkbox" ? el.checked : el.value;
    if ((name === "store" && value === NEW_STORE) || (name === "plan" && value === NEW_PLAN)) {
      value = el.dataset.before ?? "";
    }
    fields[name] = { value, touched: touched(el), calculated: Boolean(el.dataset.calculated) };
  }
  const lines = {};
  for (const li of boardForm().querySelectorAll("#board-lines li")) {
    lines[lineKey(li)] = Object.fromEntries([...fieldsOf(li)].map((el) => [el.dataset.field, el.value]));
  }
  const record = { fields, lines };
  if (keptUnread) {
    const typed = Object.values(lines).some((line) =>
      ["price", "discount", "label", "code"].some((name) => (line[name] ?? "") !== ""),
    );
    if (!typed && !ownerSet(record)) return;
    keptUnread = false;
  }
  writeKept(record);
}

// The kept record put back, once per page, by the first renderBoard (D3):
// through restoredStore, restoredPlan and restoredFields, as 「ボードに戻す」
// does. Returns whether anything was restored.
function applyKept() {
  keptApplied = true;
  if (!keptBoard) return false;
  const { fields = {}, lines = {} } = keptBoard;
  for (const name of TOUCHABLE) {
    const saved = fields[name];
    if (saved?.touched !== true) continue;
    const el = boardField(name);
    if (name === "store") restoredStore = String(saved.value ?? "");
    else if (name === "plan") {
      restoredPlan = String(saved.value ?? "");
      el.dataset.before = restoredPlan;
    } else if (el.type === "checkbox") el.checked = saved.value === true;
    else el.value = String(saved.value ?? "");
    el.dataset.touched = "1";
    if (saved.calculated) el.dataset.calculated = "1";
  }
  for (const name of TYPED) {
    const saved = fields[name];
    if (saved === undefined) continue;
    const el = boardField(name);
    if (el.type === "checkbox") el.checked = saved.value === true;
    else el.value = String(saved.value ?? "");
  }
  for (const [key, values] of Object.entries(lines)) {
    if (restoredFields.has(key)) continue;
    restoredFields.set(key, values);
    keptKeys.add(key);
  }
  return true;
}

// A time and number refused because a purchase at the board's store, that
// time and that number (none matching none) is already recorded (23505 on
// 購入_natural_key, #307): {time, in whole seconds since the epoch, number,
// cleaned or null}, or null. The board holds both invalid until the owner
// changes the time, the number or the store, or the board is reset, so
// 「購入を記録」 can't send the same clash again (purchase-transaction-number
// D8).
let clashed = null;

export function clearClash() {
  clashed = null;
}

// The board's store, set as the owner's own choice: a store just added.
export function chooseBoardStore(id) {
  clashed = null;
  restoredStore = String(id);
  boardForm().store.dataset.touched = "1";
}

// `payload` is in record_purchase's shape (sync.js translates an old one);
// `zone` is its store's, for its time. `clash`: it was refused for its store,
// time and number (#307), so that time and number are held invalid.
export function restoreBoard(
  payload,
  fields,
  zone,
  { clash = false, unrecordedTax = null } = {},
) {
  const form = boardForm();
  const { currency } = payload;
  const money = (value) => (value == null ? "" : formatMoney(value, currency));
  restoredStore =
    payload["小売店_id"] != null
      ? String(payload["小売店_id"])
      : storeKey(payload.new_store_english_name, payload.new_store_location);
  form.store.dataset.touched = "1";
  const when = new Date(payload.purchased_at);
  clashed = null;
  form.store_transaction_id.value = payload.store_transaction_id ?? "";
  if (!Number.isNaN(when.getTime())) {
    form.purchased_at.value = boardTime(when, zone);
    form.purchased_at.dataset.touched = "1";
    if (clash) {
      clashed = {
        time: Math.floor(when.getTime() / 1000),
        number: cleanReceiptNumber(payload.store_transaction_id),
      };
    }
  }
  form.currency.value = currency;
  form.total.value = money(payload.total);
  const tax = payload.taxes?.[0];
  form.tax.value = money(tax?.tax);
  if (tax) {
    form.tax.dataset.touched = "1";
    form.tax_rate.value = String(tax.rate);
    if (tax.rate_calculated) form.tax_rate.dataset.calculated = "1";
    else delete form.tax_rate.dataset.calculated;
  } else if (unrecordedTax != null) {
    // A tax typed with no rate, kept in the entry's meta (D23): back with
    // its rate blank, as it was sent.
    form.tax.value = money(unrecordedTax);
    form.tax.dataset.touched = "1";
    form.tax_rate.value = "";
    delete form.tax_rate.dataset.calculated;
  }
  form.prices_exclude_tax.checked = Boolean(payload.prices_exclude_tax);
  form.tax_free.checked = Boolean(payload.tax_free);
  // As the server would record it: a payload from before D24 has no
  // brought_home, which is in luggage.
  form.brought_home.checked = payload.brought_home === true;
  form.brought_home.dataset.touched = "1";
  restoredPlan = String(payload.discount_program_id ?? "");
  form.plan.dataset.before = restoredPlan; // 「新しいプラン…」 then キャンセル returns here
  for (const el of [form.currency, form.tax_rate, form.prices_exclude_tax, form.plan]) {
    el.dataset.touched = "1";
  }
  for (const [key, line] of fields) {
    const discount = line.discounts?.[0];
    restoredFields.set(key, {
      price: money(line.price),
      discount: money(discount?.amount),
      ...(line.uncatalogued
        ? {
            kind: line.uncatalogued.kind,
            label: line.uncatalogued.label,
            code: line.uncatalogued.code ?? "",
            quantity: String(line.uncatalogued.quantity ?? 1),
          }
        : {}),
    });
  }
}

// A line's typed fields, by data-field.
const fieldsOf = (li) => li.querySelectorAll("[data-field]");

// Board lines in the order put on the board (D29): those with no time kept
// first, in their given order, then the rest by time, oldest first; lines of
// one time keep their given order. Each is {at, ...}, `at` an ISO time or null.
function byPlaced(a, b) {
  if (a.at === b.at) return 0;
  if (a.at === null) return -1;
  if (b.at === null) return 1;
  return a.at < b.at ? -1 : 1;
}

// A board line's cover and 結合商標, chosen and drawn as a list card's
// (lists.js renderCard; shop-checkout-polish D4): the stored 書影, else
// Amazon's image, from the device's cache, and the mark last. An image not
// cached yet is added by a later draw (the list is drawn again once images
// are saved). An ISBN-only line (`isbn`) whose cached cover is missing shows
// Amazon's, fetched online (coverNode's div.cover), until a cached one
// replaces it, so it never has two. A 同人誌's line (a
// doujinshi_purchase_list row) draws its cover as its card does, blurred when
// adult, and no mark (shop-doujinshi-covers D8).
async function lineImages(li, row, isbn = null) {
  if (!row || li.dataset.drawing) return;
  const body = li.querySelector(".body");
  const fetched = () => body.querySelector(":scope > div.cover");
  const needCover = !body.querySelector(
    ":scope > img.cover, :scope > .cover-box, :scope > .cover-blur",
  );
  const needMark = !body.querySelector(":scope > img.mark");
  if (!needCover && !needMark) return;
  const doujinshi = row["同人誌_id"] != null;
  const { cover, mark, adult, doujinshiId } = rowImages(doujinshi ? "doujinshi" : "copy", row);
  li.dataset.drawing = "1";
  try {
    if (needCover) {
      // A 同人誌's cover online until saved, as on its card (D4).
      const options = { adult, doujinshiId, network: doujinshi };
      const drew = await addImage(body, cover, "cover", options);
      if (drew) fetched()?.remove();
      else if (isbn && !fetched()) body.prepend(coverNode(isbn));
    }
    if (needMark) await addImage(body, mark, "mark");
  } finally {
    delete li.dataset.drawing;
  }
}

// The board's lines are the copies `in cart` (`copies`), the 同人誌 copies
// `in cart` (`doujinshi`), the ISBN-only lines (`isbnLines`, from boardIsbns)
// and the uncatalogued lines (`others`, from boardOthers), all in one order:
// the order each was put on the board, oldest at the top (D29), so the board
// reads as the receipt prints. A copy's time is in `times` (boardCopyTimes);
// copies with none (carted elsewhere, or before D29) go first, the books in
// the used-bookstore preset's shelf order, then the 同人誌 in market order.
// Fields typed so far are kept across a redraw, and the same lines are
// left in place, so a sync finishing mid-entry keeps the focus. `stores` are
// the menu's stores (lists.js mergeStores); `replaced` maps a device's store
// that gave way to its 小売店 row, so a board set to it keeps the store;
// `plans` are the discount programs, {programs, rates, stores}: the
// discount_program, discount_program_rate and discount_program_store rows.
// `facts` (scan.js isbnFacts) give each ISBN-only line its title and label
// (D27).
export function renderBoard(
  copies,
  stores,
  filter,
  isbnLines = [],
  doujinshi = [],
  replaced = new Map(),
  {
    others = [],
    plans: programs = plans,
    owned = new Set(),
    facts = new Map(),
    times = new Map(),
  } = {},
) {
  const form = boardForm();
  const restoring = !keptApplied && applyKept();
  const list = document.getElementById("board-lines");
  const shown = [...list.children];
  const typed = new Map(
    shown.map((li) => [lineKey(li), new Map([...fieldsOf(li)].map((el) => [el.dataset.field, el.value]))]),
  );
  const template = document.getElementById("board-line").content.firstElementChild;
  const rows = [
    ...copies.filter((row) => row.status === IN_CART).sort(compareRows("used")),
    ...doujinshi.filter((row) => row.status === IN_CART),
  ];
  const byId = new Map(rows.map((row) => [String(row["個別資料_id"]), row]));
  // A copy with the ISBN whose 書影 or 結合商標 the device has, for an
  // ISBN-only line (D4).
  const stored = (isbn) =>
    copies.find(
      (row) => String(row.isbn ?? "").replace(/-/g, "") === isbn && (row.cover_path || row.mark_path),
    );
  const copyLine = (row) => {
    const li = template.cloneNode(true);
    li.dataset.copyId = row["個別資料_id"];
    // The 巻次 kept with the title's end (ui-audit-rules D3); the text is
    // labelOf's, which checkout reads back.
    const title = row["著作の優先タイトル"] ?? row.title;
    const volume = row["巻次"];
    if (title && volume) {
      li.querySelector(".title").replaceChildren(...titleWithVolume(title, volume));
      li.dataset.volume = volume; // for the receipt's meta (recordPurchase)
    } else li.querySelector(".title").textContent = labelOf(row);
    const isbn = li.querySelector(".isbn");
    if (row.isbn) {
      isbn.textContent = row.isbn.replace(/-/g, "");
    } else if (issueCode(row)) {
      isbn.textContent = issueCode(row); // a magazine issue: no cover
    } else isbn.remove();
    li.querySelector(".other").remove();
    return li;
  };
  // An ISBN-only line: its cover, then its title, ISBN and label, which
  // describeIsbnLines writes on every draw (D27). The cover is the stored
  // 書影 of a copy with the ISBN when the device has one (lineImages, which
  // adds Amazon's itself if none is cached), else Amazon's, fetched online
  // here (shop-checkout-polish D4).
  // A magazine issue's line (shop-magazines D11) is drawn as one, by its
  // code, with no cover.
  const isbnLine = ({ key, isbn, jan, label }) => {
    const li = template.cloneNode(true);
    li.dataset.lineKey = key;
    if (jan !== undefined) {
      li.dataset.jan = jan;
      li.dataset.label = label ?? "";
    } else {
      li.dataset.isbn = isbn;
      // Amazon's cover, fetched only when the device has no row for the ISBN
      // (#525): with one, lineImages draws the cached image, or falls back
      // to coverNode itself when none is cached.
      if (!stored(isbn)) li.querySelector(".body").prepend(coverNode(isbn));
    }
    li.querySelector(".isbn").textContent = jan ?? isbn;
    li.querySelector(".other").remove();
    return li;
  };
  const otherLine = ({ key, prefill }) => {
    const li = template.cloneNode(true);
    li.dataset.lineKey = key;
    li.dataset.other = "1";
    li.querySelector(".body").remove();
    for (const name of ["kind", "label", "code"]) {
      if (prefill?.[name] != null) li.querySelector(`[data-field="${name}"]`).value = prefill[name];
    }
    return li;
  };
  const placed = [
    ...rows.map((row) => {
      const key = copyLineKey(row["個別資料_id"]);
      return { key, at: times.get(key) ?? null, make: () => copyLine(row) };
    }),
    ...isbnLines.map((line) => ({ key: line.key, at: line.added_at ?? null, make: () => isbnLine(line) })),
    ...others.map((line) => ({ key: line.key, at: line.added_at ?? null, make: () => otherLine(line) })),
  ].sort(byPlaced);
  const same =
    placed.length === shown.length && placed.every(({ key }, i) => key === lineKey(shown[i]));
  const lines = same
    ? shown
    : placed.map(({ make }) => make()).map((li) => {
        const values = typed.get(lineKey(li));
        if (values) {
          for (const el of fieldsOf(li)) {
            if (values.has(el.dataset.field)) el.value = values.get(el.dataset.field);
          }
        }
        return li;
      });
  if (!same) list.replaceChildren(...lines);
  for (const li of lines) {
    const key = lineKey(li);
    const restored = restoredFields.get(key);
    if (!restored) continue;
    for (const el of fieldsOf(li)) {
      const value = restored[el.dataset.field];
      if (value === undefined) continue;
      const blank = el.tagName === "SELECT" || el.value === "" || el.dataset.field === "quantity";
      if (blank) el.value = value;
    }
    restoredFields.delete(key);
  }
  // Kept fields of a line no longer on the board are dropped (D3).
  for (const key of keptKeys) restoredFields.delete(key);
  keptKeys.clear();
  markDuplicates(lines, owned);
  describeIsbnLines(lines, facts);
  for (const li of lines) {
    if (li.dataset.copyId) lineImages(li, byId.get(li.dataset.copyId));
    else if (li.dataset.isbn) {
      const row = stored(li.dataset.isbn);
      if (row) lineImages(li, row, li.dataset.isbn);
    }
  }
  applyLabels(list);
  renderNotice();
  document.getElementById("board-empty").hidden = lines.length > 0;

  const select = form.store;
  const kept = touched(select) || select.value === NEW_STORE;
  let chosen = restoredStore ?? (kept ? select.value : String(filter.store ?? ""));
  restoredStore = null;
  if (typeof chosen === "object") {
    const match = stores.find((store) => sameStore(store, chosen));
    chosen = match ? String(match.id) : "";
  }
  chosen = String(replaced.get(storeValue(chosen)) ?? chosen);
  const sorted = sortStores(stores);
  const option = (value, text) => {
    const el = document.createElement("option");
    el.value = value;
    el.textContent = text;
    return el;
  };
  const storeOption = (store) => {
    const el = option(store.id, storeLabel(store));
    el.dataset.zone = storeZone(store);
    el.dataset.currency = storeCurrency(store);
    if (typeof store.id === "string") {
      el.dataset.newEnglishName = store.english_name;
      el.dataset.newJapaneseName = store.japanese_name ?? "";
      el.dataset.newLocation = store.store_location ?? "";
      el.dataset.newCountry = store.country ?? "jp";
    }
    return el;
  };
  select.replaceChildren(
    option("", t("chooseStore")),
    ...sorted.map(storeOption),
    option(NEW_STORE, t("newStore")),
  );
  select.value =
    chosen === NEW_STORE || sorted.some((store) => String(store.id) === chosen) ? chosen : "";
  if (select.value !== NEW_STORE) select.dataset.before = select.value;
  renderPlans(programs, option);
  refreshBoard();
  // Restored money is tidied, as leaving its field would, once the store's
  // currency is set.
  if (restoring) {
    tidyAllMoney();
    refreshBoard();
  }
}

// The plan menu (discount-plan D4): none, then each program by name, with its
// rate when it has one. A plan the owner chose (or a refused receipt's) is
// kept while it is listed; else applyStoreDefaults sets the store's.
function renderPlans(programs, option) {
  plans = programs;
  const menu = boardForm().plan;
  const kept = restoredPlan ?? menu.value;
  restoredPlan = null;
  const sorted = [...plans.programs].sort((a, b) => a.name.localeCompare(b.name));
  menu.replaceChildren(
    option("", t("noPlan")),
    ...sorted.map((program) => {
      const rate = planRate(program.id);
      return option(program.id, rate === "" ? program.name : `${program.name} (${rate}%)`);
    }),
    option(NEW_PLAN, t("newPlan")),
  );
  menu.value = [...menu.options].some((o) => o.value === kept) ? kept : "";
}

// A board line read: {line, invalid}, `line` in record_purchase's shape (its
// copy, ISBN or uncatalogued item, price, and discount), and `invalid` the
// fields that can't be recorded as typed.
function readLine(li, currency) {
  const field = (name) => li.querySelector(`[data-field="${name}"]`);
  const invalid = [];
  const money = (name) => {
    const value = parseMoney(field(name).value, currency);
    if (Number.isNaN(value)) invalid.push(field(name));
    return Number.isNaN(value) ? null : value;
  };
  const price = money("price");
  const amount = money("discount");
  let line;
  if (li.dataset.jan) line = { jan: li.dataset.jan, price };
  else if (li.dataset.isbn) line = { isbn: li.dataset.isbn, price };
  else if (li.dataset.copyId) line = { 個別資料_id: Number(li.dataset.copyId), price };
  else {
    const label = field("label").value.trim();
    const code = field("code").value.normalize("NFKC").trim();
    const quantityText = field("quantity").value.normalize("NFKC").trim();
    const quantity = quantityText === "" ? 1 : Number(quantityText);
    if (label === "") invalid.push(field("label"));
    if (code !== "" && !/^[0-9]+$/.test(code)) invalid.push(field("code"));
    if (!Number.isInteger(quantity) || quantity < 1) invalid.push(field("quantity"));
    line = {
      uncatalogued: { kind: field("kind").value, label, code: code === "" ? null : code, quantity },
      price,
    };
  }
  if (amount) {
    // A discount is an amount taken off a price; what it was given under is
    // the purchase's plan (discount-plan D3).
    if (price === null || amount > price) invalid.push(field("discount"));
    line.discounts = [{ amount }];
  }
  return { line, invalid, price, discount: amount };
}

// Reads the board: {board, invalid, lines}. `board` is the record_purchase
// arguments but op_id (the outbox adds it), or null while it lacks a store, a
// time or a line, or holds a field that can't be recorded (`invalid`). A
// store added on this device goes as its names, branch and country, with
// 小売店_id null (D12).
function readAll() {
  const form = boardForm();
  const currency = boardCurrency();
  const store = chosenStore();
  const read = [...form.querySelectorAll("#board-lines li")].map((li) => readLine(li, currency));
  const invalid = read.flatMap((r) => r.invalid);
  const money = (input) => {
    const value = parseMoney(input.value, currency);
    if (Number.isNaN(value)) invalid.push(input);
    return Number.isNaN(value) ? null : value;
  };
  const total = money(form.total);
  const tax = money(form.tax);
  // The rate as typed or calculated (D23). A blank rate never blocks: it is
  // calculated from the tax when it can be, and otherwise the tax is not
  // recorded. A rate typed that can't be read is invalid.
  const rateText = form.tax_rate.value.normalize("NFKC").trim();
  let rate = /^[0-9]{1,2}(\.[0-9]{1,3})?$/.test(rateText) ? Number(rateText) : null;
  let rateCalculated = Boolean(form.tax_rate.dataset.calculated);
  if (rateText !== "" && rate === null) invalid.push(form.tax_rate);
  if (rateText === "" && tax !== null) {
    rate = read.every((r) => r.invalid.length === 0)
      ? rateFromTax(read, tax, form.prices_exclude_tax.checked, currency)
      : null;
    rateCalculated = rate !== null;
  }
  const taxes = tax === null || rate === null ? [] : [{ rate, tax, rate_calculated: rateCalculated }];
  const when = wallTimeToInstant(form.purchased_at.value, boardZone());
  // The receipt's number, cleaned as the server cleans it (D2, D3).
  const number = cleanReceiptNumber(form.store_transaction_id.value);
  if (
    clashed !== null &&
    Math.floor(when.getTime() / 1000) === clashed.time &&
    number === clashed.number
  ) {
    invalid.push(form.purchased_at, form.store_transaction_id);
  }
  // 「新しいプラン…」 is chosen while its form is open: not a plan to record.
  if (form.plan.value === NEW_PLAN) invalid.push(form.plan);
  const pricesExcludeTax = form.prices_exclude_tax.checked;
  const sum = { lines: read, tax: taxes.length > 0 ? tax : null, pricesExcludeTax, currency };
  if (!store || read.length === 0 || Number.isNaN(when.getTime()) || invalid.length > 0) {
    return { board: null, invalid, sum };
  }
  const where =
    store.newEnglishName !== undefined
      ? {
          小売店_id: null,
          new_store_english_name: store.newEnglishName,
          new_store_japanese_name: store.newJapaneseName || null,
          new_store_location: store.newLocation || null,
          new_store_country: store.newCountry,
        }
      : { 小売店_id: Number(form.store.value) };
  const board = {
    ...where,
    purchased_at: when.toISOString(),
    currency,
    lines: read.map((r) => r.line),
    total,
    taxes,
    prices_exclude_tax: pricesExcludeTax,
    tax_free: form.tax_free.checked,
    brought_home: form.brought_home.checked,
    discount_program_id: /^[0-9]+$/.test(form.plan.value) ? Number(form.plan.value) : null,
    // Only when given, so a purchase without one is the same request as
    // before this change (D3).
    ...(number !== null ? { store_transaction_id: number } : {}),
  };
  return { board, invalid, sum };
}

export const readBoard = () => readAll().board;

// Redraws the store's defaults, 明細の合計 (with how many lines are still
// blank), marks fields that can't be read, and enables 「購入を記録」 when the
// board can be recorded.
export function refreshBoard() {
  const form = boardForm();
  applyStoreDefaults();
  applyTaxFigures();
  const { board, invalid, sum } = readAll();
  for (const input of form.querySelectorAll("#board-lines [data-field], #board-totals input")) {
    if (input.type === "checkbox") continue;
    input.setAttribute("aria-invalid", String(invalid.includes(input)));
  }
  for (const input of [form.purchased_at, form.store_transaction_id]) {
    input.setAttribute("aria-invalid", String(invalid.includes(input)));
  }
  showBoardWhen();
  const { currency } = sum;
  const net = boardTotal(sum.lines, null, false, currency);
  const total = boardTotal(sum.lines, sum.tax, sum.pricesExcludeTax, currency);
  const blank = sum.lines.filter((line) => line.price === null).length;
  document.getElementById("lines-sum").textContent =
    formatMoney(total ?? net, currency) +
    (blank > 0 ? ` + ${t("noPrice")} ${blank}` : "") +
    (total === null ? ` + ${t("taxUnentered")}` : "");
  form.querySelector("button[type=submit]").disabled = board === null;
  keepBoard();
}

// 「日時」 as text in the app's language, to the minute, from the hidden
// input's value, and marked as the input is (shop-checkout-polish D2).
// Written again when the language changes.
export function showBoardWhen() {
  const input = boardForm().purchased_at;
  const text = document.getElementById("board-when");
  text.textContent = boardWhenText(input.value);
  text.setAttribute("aria-invalid", input.getAttribute("aria-invalid") ?? "false");
}

// A click on 「日時」 lands on the transparent input over it (D2): on the
// phone that opens the picker itself; with a mouse, showPicker() opens it
// (Safari 16.4 and later), and without it the input keeps the focus, typed
// into by the keyboard.
export function pickBoardTime() {
  if (!matchMedia("(pointer: fine)").matches) return;
  try {
    boardForm().purchased_at.showPicker();
  } catch {
    // No picker: the focused input takes typing.
  }
}

// A money field, once left: shown as ¥1,430 or $87.93 when it can be read.
export function tidyMoney(input) {
  const currency = boardCurrency();
  const value = parseMoney(input.value, currency);
  if (value !== null && !Number.isNaN(value)) input.value = formatMoney(value, currency);
}

// Every money field tidied again: after the currency is switched, a field is
// re-read in the new currency (12.50 turns invalid in yen).
export function tidyAllMoney() {
  for (const input of boardForm().querySelectorAll("input.money")) tidyMoney(input);
}

// 「割引を全明細に」 (D13): each priced line's discount is the price times
// the percentage (prefilled with the plan's rate, discount-plan D2), rounded
// half up to the currency's unit. Each stays editable. Returns false, asking
// for the percentage, when it is missing or not one above 0 and up to 100.
export function discountEveryLine() {
  const form = boardForm();
  const box = document.getElementById("discount-all");
  const percent = box.querySelector("input[name=discount_all_percent]");
  const text = percent.value.normalize("NFKC").replace(/[%\s]/g, "");
  const value = /^[0-9]{1,3}(\.[0-9]{1,3})?$/.test(text) ? Number(text) : NaN;
  const bad = !(value > 0 && value <= 100);
  percent.setAttribute("aria-invalid", String(bad));
  if (bad) {
    percent.focus();
    return false;
  }
  const currency = boardCurrency();
  for (const li of form.querySelectorAll("#board-lines li")) {
    const price = parseMoney(li.querySelector('[data-field="price"]').value, currency);
    if (price === null || Number.isNaN(price)) continue;
    li.querySelector('[data-field="discount"]').value = formatMoney(
      discountFor(price, value, currency),
      currency,
    );
  }
  refreshBoard();
  return true;
}

// The plan form (discount-plan D5) --------------------------------------------

// The tables a plan save writes, read again after it.
const PLAN_SOURCES = [
  "discount_program",
  "discount_program_rate",
  "discount_program_store",
  "discount_program_member_number",
  "discount_program_fee",
];

// The plan menu's last entry, which opens the form empty.
export const NEW_PLAN = "new";

const planForm = () => document.getElementById("plan-form");
const planSheet = () => document.getElementById("plan-sheet");
const planField = (name) => planForm().querySelector(`[name=${name}]`);

// Shows the form's message (an i18n key), or none.
function planMessage(key) {
  const message = document.getElementById("plan-message");
  message.hidden = !key;
  if (key) message.dataset.i18n = key;
  else delete message.dataset.i18n;
  applyLabels(planForm());
}

const planStoreList = () => document.querySelector("#plan-stores .store-list");

// 「対象の店：N店」 on the summary of the store checkboxes, from the boxes
// ticked now; written again when the language changes.
export function showPlanStores() {
  const n = planStoreList().querySelectorAll("input:checked").length;
  const label = n === 0 ? t("planStoresNone") : t(n === 1 ? "planStoresOne" : "planStoresCount").replace("{n}", n);
  document.querySelector("#plan-stores summary").textContent = `${t("planStores")}${t("colon")}${label}`;
}

// The plan's paid periods (plan-fees design D5) ------------------------------
// The form's rows, newest first, each {original_start (null for one added
// here), deleted, editing, period, problem}; `feeOriginal` is the snapshot's
// periods the rows were made from, which feeChanges compares against.
let feeRows = [];
let feeOriginal = [];
let feeProgram = null;

const feeList = () => document.getElementById("plan-fee-list");
const slashDate = (text) => text.replaceAll("-", "/");

// The device's date, YYYY-MM-DD: the form's "today" (D4).
function deviceToday() {
  const now = new Date();
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

// An amount as its field shows it: 25.00 in dollars, 1000 in yen.
const amountText = (amount, currency) =>
  amount == null || Number.isNaN(amount)
    ? ""
    : currency === "usd"
      ? Number(amount).toFixed(2)
      : String(Number(amount));

// 「有効期限 2027/12/18」 or 「会員期限切れ（2027/12/18まで）」 from the
// saved periods and the device's date (D4); none for a plan with no periods,
// or a date before its first. Written again when the language changes.
export function showPlanFeeStatus() {
  const status = document.getElementById("plan-fee-status");
  const { current, lapsedAfter } = periodStatus(feeOriginal, deviceToday());
  const [key, date] = current
    ? ["planFeeValidUntil", current.period_end]
    : lapsedAfter
      ? ["planFeeLapsed", lapsedAfter]
      : [null, null];
  status.hidden = !key;
  status.textContent = key ? fillLabel(t(key), "date", slashDate(date)) : "";
}

function labelled(key, control) {
  const label = document.createElement("label");
  const caption = document.createElement("span");
  caption.dataset.i18n = key;
  label.append(caption, control);
  return label;
}

function feeInput(name, value, type = "text") {
  const input = document.createElement("input");
  input.name = name;
  input.type = type;
  input.autocomplete = "off";
  input.value = value ?? "";
  return input;
}

function feeButton(className, key, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.dataset.i18n = key;
  button.addEventListener("click", onClick);
  return button;
}

// A period's fields (D5): 開始日 and 終了日 as dates, 会費 with the
// currency's sign, 通貨 as the board's menu, メモ.
function feeFields(period) {
  const amount = feeInput("fee_amount", amountText(period.amount, period.currency));
  amount.inputMode = "decimal";
  amount.placeholder = currencySign(period.currency);
  const currency = document.createElement("select");
  currency.name = "fee_currency";
  for (const code of ["jpy", "usd"]) {
    const option = document.createElement("option");
    option.value = code;
    option.dataset.i18n = `currency.${code}`;
    currency.append(option);
  }
  currency.value = period.currency;
  currency.addEventListener("change", () => {
    amount.placeholder = currencySign(currency.value);
  });
  return [
    labelled("planFeeStart", feeInput("fee_start", period.period_start, "date")),
    labelled("planFeeEnd", feeInput("fee_end", period.period_end, "date")),
    labelled("planFeeAmount", amount),
    labelled("currency", currency),
    labelled("planNotes", feeInput("fee_notes", period.notes)),
  ];
}

// The row's values as typed, read into row.period while it is in fields.
function readFeeRow(row) {
  if (!row.editing || !row.el) return;
  const field = (name) => row.el.querySelector(`[name=${name}]`).value;
  const currency = field("fee_currency");
  row.period = {
    period_start: field("fee_start"),
    period_end: field("fee_end"),
    currency,
    amount: parseMoney(field("fee_amount"), currency),
    notes: field("fee_notes"),
  };
}

// A row: its period as 2026/12/19〜2027/12/18　$25.00 and its notes, or in
// fields; 「修正」 and 「削除」 (「削除を取り消す」 once struck); the
// problem beside it.
function feeRowNode(row) {
  const li = document.createElement("li");
  li.className = "plan-fee";
  li.classList.toggle("deleted", row.deleted);
  if (row.editing) li.append(...feeFields(row.period));
  else {
    const { period_start: start, period_end: end, amount, currency, notes } = row.period;
    const line = document.createElement("span");
    line.className = "period";
    line.textContent = `${slashDate(start)}〜${slashDate(end)}　${formatMoney(Number(amount), currency)}`;
    li.append(line);
    if (notes) {
      const memo = document.createElement("span");
      memo.className = "notes";
      memo.textContent = notes;
      li.append(memo);
    }
  }
  const buttons = document.createElement("div");
  buttons.className = "fee-buttons";
  if (!row.editing && !row.deleted) {
    buttons.append(
      feeButton("change", "planFeeChange", () => {
        row.editing = true;
        drawFeeRow(row);
        row.el.querySelector("[name=fee_start]").focus();
      }),
    );
  }
  buttons.append(
    feeButton("delete", row.deleted ? "planFeeUndelete" : "planFeeDelete", () => {
      readFeeRow(row);
      if (row.original_start == null) {
        // One added here and not saved: gone, with nothing to send.
        feeRows = feeRows.filter((r) => r !== row);
        row.el.remove();
        return;
      }
      row.deleted = !row.deleted;
      row.problem = null;
      drawFeeRow(row);
    }),
  );
  const problem = document.createElement("p");
  problem.className = "fee-problem";
  problem.setAttribute("role", "status");
  li.append(buttons, problem);
  row.el = li;
  showFeeProblem(row);
  applyLabels(li);
  return li;
}

function drawFeeRow(row) {
  const before = row.el;
  before.replaceWith(feeRowNode(row));
}

// Marks the row with its problem (an i18n key, or text when the server's
// message has no key), or clears it.
function showFeeProblem(row) {
  const problem = row.el.querySelector(".fee-problem");
  const { key, text } = row.problem ?? {};
  problem.hidden = !row.problem;
  if (key) problem.dataset.i18n = key;
  else delete problem.dataset.i18n;
  problem.textContent = key ? t(key) : (text ?? "");
  for (const input of row.el.querySelectorAll("input, select")) {
    if (row.problem) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  }
}

// Lists program `id`'s periods, newest first (D5); hidden for a new plan,
// which is saved before its first period.
function openPlanFees(id) {
  feeProgram = id ?? null;
  document.getElementById("plan-fees").hidden = feeProgram == null;
  feeOriginal = feeProgram == null ? [] : periodsOf(plans.fees, feeProgram);
  feeRows = feeOriginal.map((p) => ({
    original_start: p.period_start,
    deleted: false,
    editing: false,
    period: { ...p, amount: Number(p.amount) },
    problem: null,
  }));
  feeList().replaceChildren(...feeRows.map(feeRowNode));
  showPlanFeeStatus();
}

// 「次の期間を追加」: a row in fields at the top, one year on from the latest
// period listed, or from today in the board's currency (D3).
export function addPlanFee() {
  for (const row of feeRows) readFeeRow(row);
  const listed = feeRows.filter((r) => !r.deleted && r.period.period_start && r.period.period_end);
  const next = nextPeriod(
    listed.map((r) => r.period),
    deviceToday(),
    boardForm().currency.value,
  );
  const row = { original_start: null, deleted: false, editing: true, period: { ...next, notes: "" }, problem: null };
  feeRows.unshift(row);
  feeList().prepend(feeRowNode(row));
  row.el.querySelector("[name=fee_start]").focus();
}

// The row a fee_changes entry came from: by its original start, or, for an
// add, the add in the same place among the rows added (feeChanges keeps
// their order).
function feeRowOf(entries, index) {
  const entry = entries[index];
  if (!entry) return null;
  if (entry.original_start != null) {
    return feeRows.find((r) => r.original_start === entry.original_start) ?? null;
  }
  const nth = entries.slice(0, index).filter((e) => e.original_start == null).length;
  return feeRows.filter((r) => r.original_start == null && !r.deleted)[nth] ?? null;
}

// Opens the form: empty for a new plan (`id` null), or with program `id`'s
// name, rate and stores. The stores offered are the recorded 小売店, as the
// store menu labels them; a store kept only on the device can't be covered
// until a purchase records it.
export function openPlanForm(id) {
  const box = planForm();
  const program = plans.programs.find((row) => String(row.id) === String(id));
  if (program) box.dataset.programId = String(program.id);
  else delete box.dataset.programId;
  planField("plan_title").value = program?.name ?? "";
  planField("plan_rate").value = program ? planRate(program.id) : "";
  planField("plan_member").value = (program && planMember(program.id)?.member_number) ?? "";
  planField("plan_notes").value = program?.notes ?? "";
  openPlanFees(program?.id);
  const covered = new Set(
    plans.stores
      .filter((row) => String(row.discount_program_id) === String(program?.id))
      .map((row) => String(row["小売店_id"])),
  );
  const recorded = [...boardForm().store.options].filter((o) => /^[0-9]+$/.test(o.value));
  planStoreList().replaceChildren(
    ...recorded.map((o) => {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = o.value;
      box.checked = covered.has(o.value);
      label.append(box, " ", o.textContent);
      return label;
    }),
  );
  showPlanStores();
  for (const name of ["plan_title", "plan_rate"]) planField(name).removeAttribute("aria-invalid");
  planMessage(null);
  // A sheet over the board, which stays in place (shop-checkout-polish D6).
  if (!planSheet().open) {
    planSheet().showModal();
    window.visualViewport?.addEventListener("resize", keepSheetFieldShown);
    window.visualViewport?.addEventListener("scroll", keepSheetFieldShown);
  }
  planField("plan_title").focus();
}

// While the keyboard is up, the sheet fits the visible viewport, and the
// focused field (and the open 対象の店 list) stay above the keyboard (D6):
// on the visual viewport's resize and scroll, a focus in the sheet, and the
// list opened.
export function keepSheetFieldShown() {
  const sheet = planSheet();
  if (!sheet.open) return;
  const view = window.visualViewport;
  if (view) {
    sheet.style.marginTop = `calc(${view.offsetTop}px + 0.5rem)`;
    sheet.style.maxHeight = `calc(${view.height}px - 1rem)`;
  }
  const field = document.activeElement;
  if (!field || !sheet.contains(field)) return;
  const stores = document.getElementById("plan-stores");
  if (stores.open && stores.contains(field)) stores.scrollIntoView({ block: "nearest" });
  field.scrollIntoView({ block: "nearest" });
}

// Closes the form; the plan menu shows the plan chosen before 「新しいプラン…」.
export function closePlanForm() {
  const menu = boardForm().plan;
  const sheet = planSheet();
  if (sheet.open) sheet.close();
  window.visualViewport?.removeEventListener("resize", keepSheetFieldShown);
  window.visualViewport?.removeEventListener("scroll", keepSheetFieldShown);
  sheet.style.marginTop = "";
  sheet.style.maxHeight = "";
  planMessage(null);
  if (menu.value === NEW_PLAN) menu.value = menu.dataset.before ?? "";
  refreshBoard();
}

// Saves the form through save_discount_program, online only (D5), then reads
// the program tables again. Resolves true once saved; otherwise the form
// stays open with what was typed, and says why: a blank name, a rate out of
// range, a name another plan has, a period refused (beside it; plan-fees
// D5), or no network. Resolves "stale" when a period was changed on another
// device: the program tables are read again, for the owner to reopen.
export async function savePlan() {
  const box = planForm();
  const name = planField("plan_title");
  const rate = planField("plan_rate");
  const rateText = rate.value.normalize("NFKC").replace(/[%\s]/g, "");
  const rateValue = /^[0-9]{1,3}(\.[0-9]{1,3})?$/.test(rateText) ? Number(rateText) : NaN;
  const badName = name.value.trim() === "";
  const badRate = rateText !== "" && !(rateValue > 0 && rateValue <= 100);
  name.setAttribute("aria-invalid", String(badName));
  rate.setAttribute("aria-invalid", String(badRate));
  if (badName || badRate) {
    planMessage(badName ? "planNameBlank" : "planRateRange");
    return false;
  }
  // Each period in fields checked on the device first (plan-fees D5).
  let badFee = false;
  for (const row of feeRows) {
    readFeeRow(row);
    const key = row.editing && !row.deleted ? periodProblem(row.period) : null;
    row.problem = key ? { key } : null;
    showFeeProblem(row);
    badFee ||= Boolean(key);
  }
  planMessage(null);
  if (badFee) return false;
  if (!navigator.onLine) {
    planMessage("planOffline");
    return false;
  }
  const args = {
    program_id: box.dataset.programId ? Number(box.dataset.programId) : null,
    name: name.value.trim(),
    rate: rateText === "" ? null : rateValue,
    store_ids: [...planStoreList().querySelectorAll("input:checked")].map((o) => Number(o.value)),
    // The whole plan each time: none, or blank, removes the member number
    // (purchase-transaction-number D6).
    member_number: cleanReceiptNumber(planField("plan_member").value),
    // Always a string: blank removes the notes; the previous app sends none,
    // which leaves them (plan-fees D1).
    notes: planField("plan_notes").value,
  };
  // Only the periods added, deleted or changed here (plan-fees D1).
  const entries =
    feeProgram == null
      ? []
      : feeChanges(
          feeOriginal,
          feeRows.map(({ original_start, deleted, period }) => ({ original_start, deleted, period })),
        );
  if (entries.length > 0) args.fee_changes = entries;
  const { error, status } = await withRetry(() =>
    timed(
      (signal) => db.rpc("save_discount_program", args).abortSignal(signal),
      REQUEST_TIMEOUT_MS,
    ),
  );
  if (error) {
    const noAnswer = status === 0 || error instanceof TypeError || error.name === "AbortError";
    // A refused period, named by the HINT fee_changes[N] (plan-fees D1): an
    // overlap (23P01; without a HINT the constraint refused it, so no row is
    // marked), a period changed on another device (22023), or the row's own
    // problem (23514).
    const hint = /^fee_changes\[([0-9]+)\]$/.exec(error.hint ?? "");
    const row = !noAnswer && hint ? feeRowOf(entries, Number(hint[1])) : null;
    const feeKey =
      error.code === "23P01"
        ? "planFeeOverlap"
        : row && error.code === "22023"
          ? "planFeeGone"
          : row && error.code === "23514"
            ? periodProblem(row.period)
            : null;
    if (!noAnswer && (feeKey || row)) {
      if (row) {
        row.problem = feeKey ? { key: feeKey } : { text: error.message ?? "" };
        showFeeProblem(row);
      } else planMessage(feeKey);
      if (feeKey !== "planFeeGone") return false;
      try {
        await refreshSources(PLAN_SOURCES);
      } catch {
        // The next sync reads them again.
      }
      return "stale";
    }
    const key = noAnswer
      ? "planOffline"
      : error.code === "23505"
        ? "planNameTaken"
        : error.code === "23514"
          ? "planRateRange"
          : null;
    if (key) planMessage(key);
    else {
      const message = document.getElementById("plan-message");
      message.hidden = false;
      delete message.dataset.i18n;
      message.textContent = `${error.message ?? ""}${error.code ? ` (${error.code})` : ""}`;
    }
    if (error.code === "23505") name.setAttribute("aria-invalid", "true");
    return false;
  }
  try {
    await refreshSources(PLAN_SOURCES);
  } catch {
    // Saved: the next sync reads the tables again.
  }
  return true;
}

// The purchase as the confirmation names it (D25): the store as the menu
// shows it, the time on the store's clock as M/D HH:mm, and the receipt
// total, else 明細の合計 when every line has a price (and the tax is entered
// when the prices exclude it), else no total. Read before the board resets.
export function purchaseSummary(board) {
  const form = boardForm();
  const store = form.store.selectedOptions[0]?.textContent.trim() ?? "";
  const wall = instantToWallTime(new Date(board.purchased_at), boardZone());
  const [, month, day, time] = /^[0-9]{4}-([0-9]{2})-([0-9]{2})T([0-9]{2}:[0-9]{2})/.exec(wall);
  let total = board.total;
  if (total == null && board.lines.every((line) => line.price != null)) {
    const lines = board.lines.map((line) => ({
      price: line.price,
      discount: line.discounts?.[0]?.amount ?? null,
    }));
    total = boardTotal(lines, board.taxes[0]?.tax ?? null, board.prices_exclude_tax, board.currency);
  }
  const when = `${Number(month)}/${Number(day)} ${time}`;
  return [store, when, ...(total == null ? [] : ["·", formatMoney(total, board.currency)])].join(
    " ",
  );
}

// Queues the purchase and applies it locally, in one transaction: its copies
// are `purchased` and leave the cart, and its ISBN-only and uncatalogued lines
// (`lineKeys`, from boardLineKeys) leave the board. The entry's `meta` keeps
// the store's, copies' and magazine issues' names as the board showed them,
// so a refused receipt can be read in the attention list after its copies
// have left the snapshot, and a tax typed with no rate (`unrecorded_tax`: not sent, D23),
// so 「ボードに戻す」 can put it back. Resolves with the op id, which is record_purchase's op_id.
export async function recordPurchase(board, lineKeys = []) {
  const ids = board.lines.map((line) => line["個別資料_id"]).filter((id) => id != null);
  const form = boardForm();
  const titles = Object.fromEntries(
    [...document.querySelectorAll("#board-lines li[data-copy-id]")].map((li) => [
      li.dataset.copyId,
      li.querySelector(".title")?.textContent ?? "",
    ]),
  );
  // A magazine issue's line by its code: its magazine and 号, as the board
  // showed them, when it named them (purchases.js lineText).
  const issues = Object.fromEntries(
    [...document.querySelectorAll("#board-lines li[data-jan]")]
      .map((li) => [li.dataset.jan, li.querySelector(".title")?.textContent ?? ""])
      .filter(([, title]) => title !== ""),
  );
  // Each copy's 巻次, so a receipt's line keeps it with the title's end
  // (purchases.js lineText; ui-audit-rules D3).
  const volumes = Object.fromEntries(
    [...document.querySelectorAll("#board-lines li[data-copy-id][data-volume]")].map((li) => [
      li.dataset.copyId,
      li.dataset.volume,
    ]),
  );
  const meta = {
    store: form.store.selectedOptions[0]?.textContent ?? "",
    titles,
    volumes,
    issues,
  };
  const typedTax = parseMoney(form.tax.value, board.currency);
  if (board.taxes.length === 0 && typedTax !== null && !Number.isNaN(typedTax)) {
    meta.unrecorded_tax = typedTax;
  }
  const store = form.store.value;
  forgetReceipt();
  let opId;
  try {
    opId = await enqueue(
    "purchase",
    board,
    (tr) => {
      tr.objectStore("prefs").delete(KEPT); // with the purchase (D4)
      const cart = tr.objectStore("cart");
      for (const id of ids) {
        setLocalStatus(tr, id, "purchased");
        cart.delete(id);
        cart.delete(copyLineKey(id));
      }
      for (const key of lineKeys) cart.delete(key);
    },
    meta,
  );
  } catch (error) {
    keepReceiptAgain(); // not queued: the board is as it was
    throw error;
  }
  try {
    await rememberBoard(board, store);
  } catch {
    // a convenience: the queued purchase still goes on to reset the board
  }
  return opId;
}
