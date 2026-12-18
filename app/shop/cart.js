// The cart and the 会計 board (spec client/shopping-pwa: Putting a copy in
// the cart, Checkout records the purchase; design D4, D5).
// 「カゴに入れる」 queues a compare-and-set from the status the card showed to
// `in cart`, and saves that status in the `cart` store (個別資料 id → status);
// 「カゴの中 ✓」 and the board's 「カゴから外す」 queue the way back.
// 「購入を記録」 queues one record_purchase. All go through the outbox, so they
// work offline, and a recorded purchase is never lost to a failed request.
// A row is any snapshot row with 個別資料_id and status: a book copy from
// shop_copy, or a 同人誌 copy from doujinshi_purchase_list.
// 「＋ スキャンして追加」 puts an ISBN-only line on the board: kept in the
// `cart` store under its line key "isbn:<ISBN>:<uuid>" as {key, isbn,
// added_at}, and recorded with the purchase (record_purchase takes a copy of a
// known ISBN, makes one, or queues an add). One ISBN may be on several lines:
// two copies on one receipt.
// 「新しい店…」 (design D16) adds a store kept on the device, in prefs
// `newStores` as [{id: "new:<uuid>", title, store_location}]; a purchase
// there carries its name and branch, and record_purchase creates the 小売店
// (or finds it). Once the snapshot has the row, the menus show the row instead
// (lists.js mergeStores) and the device's entry is dropped.
import { applyLabels, t } from "./i18n.js";
import { all, del, get, put, tx } from "./idb.js";
import { compareRows, sameStore, sortStores, storeKey, storeLabel, storeValue } from "./lists.js";
import { addLocalCopy, enqueue, setLocalStatus } from "./sync.js";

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
      if (into) cart.put(from, id);
      else cart.delete(id);
    });
    return to;
  } finally {
    busy.delete(id);
  }
}

// Stores added at checkout (design D16) -------------------------------------

// The board's store menu's last entry, which opens the new-store fields.
export const NEW_STORE = "new";
const NEW_STORES = "newStores";

export async function localStores() {
  return (await get("prefs", NEW_STORES)) ?? [];
}

// Adds a store kept on the device, unless one is listed under that name and
// branch already: a 小売店 row (`rows`, from the snapshot) or an earlier
// added store. Resolves with the store's id, or null for a blank name.
export async function addLocalStore(title, location, rows = []) {
  const key = storeKey(title, location);
  if (key.title === "") return null;
  const row = rows.find((r) => sameStore(r, key));
  if (row) return row.id;
  let id = null;
  await tx(["prefs"], "readwrite", (t) => {
    const prefs = t.objectStore("prefs");
    const request = prefs.get(NEW_STORES);
    request.onsuccess = () => {
      const local = request.result ?? [];
      const found = local.find((store) => sameStore(store, key));
      if (found) {
        id = found.id;
        return;
      }
      id = `new:${crypto.randomUUID()}`;
      prefs.put([...local, { id, ...key }], NEW_STORES);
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

// The 会計 board -------------------------------------------------------------

// The board's ISBN-only lines, {key, isbn, added_at}, in the order added.
export async function boardIsbns() {
  const byAdded = (a, b) =>
    a.added_at < b.added_at ? -1 : a.added_at > b.added_at ? 1 : a.key < b.key ? -1 : 1;
  return (await all("cart"))
    .filter((entry) => typeof entry?.isbn === "string" && typeof entry.key === "string")
    .sort(byAdded);
}

// Adds an ISBN-only line, even when the ISBN is on the board already.
// Resolves with its line key: a new one, or `key` (an existing line under it
// is kept, so adding it again adds nothing).
export async function addBoardIsbn(isbn, key = `isbn:${isbn}:${crypto.randomUUID()}`) {
  if (await get("cart", key)) return key;
  await put("cart", { key, isbn, added_at: new Date().toISOString() }, key);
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

// A board line's key: its copy, or its ISBN-only line's own key.
const lineKey = (li) => li.dataset.lineKey ?? `copy:${li.dataset.copyId}`;

// The line keys of the ISBN-only lines on the board, for recordPurchase.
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

// Money as typed: blank is null; full-width digits, ￥/¥ and commas are
// folded by NFKC and dropped. Anything but a whole number of yen, of at most
// 10 digits, is NaN.
export function parseYen(text) {
  const plain = String(text ?? "")
    .normalize("NFKC")
    .replace(/[¥,\s]/g, "");
  if (plain === "") return null;
  // At most 10 digits: record_purchase's prices are numeric(10,0), and a
  // longer one would refuse the whole receipt (22003).
  return /^[0-9]{1,10}$/.test(plain) ? Number(plain) : NaN;
}

export const formatYen = (yen) => `¥${yen.toLocaleString("en-US")}`;

// The sum of the entered line prices (blank lines add nothing), beside the
// receipt total as entered.
export function boardTotals(lines, receipt) {
  const linesSum = lines.reduce((sum, line) => sum + (line.price_jpy ?? 0), 0);
  return { linesSum, receipt };
}

// A time (now by default) in the form a datetime-local input takes, to the
// second, in the device's time zone.
export function localTime(d = new Date()) {
  const two = (n) => String(n).padStart(2, "0");
  return (
    `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}` +
    `T${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}`
  );
}

const boardForm = () => document.getElementById("board");

// Fills the store from the store filter and the time with now, unless the
// owner has set them on the board since it was last reset.
export function prefillBoard(filter) {
  const form = boardForm();
  if (!form.purchased_at.dataset.touched) form.purchased_at.value = localTime();
  if (!form.store.dataset.touched) form.store.value = filter.store ?? "";
  refreshBoard();
}

// After a purchase is recorded: every field blank, store and time prefilled.
export function resetBoard(filter) {
  const form = boardForm();
  showBoardNotice(null);
  form.total.value = "";
  form.tax.value = "";
  delete form.store.dataset.touched;
  delete form.purchased_at.dataset.touched;
  prefillBoard(filter);
}

// A refused purchase put back on the board (「ボードに戻す」): its store,
// time and totals are set as the owner's own, and its prices (line key →
// yen) fill their lines' blank price fields when the board is next drawn.
// restoredStore is a store id, or a new store's {title, store_location},
// found among the menu's stores when the board is next drawn.
let restoredStore = null;
const restoredPrices = new Map();

// The board's store, set as the owner's own choice: a store just added.
export function chooseBoardStore(id) {
  restoredStore = String(id);
  boardForm().store.dataset.touched = "1";
}

export function restoreBoard(
  { 小売店_id, new_store_title, new_store_location, purchased_at, total_jpy, tax_jpy },
  prices,
) {
  const form = boardForm();
  const yen = (value) => (value == null ? "" : formatYen(value));
  restoredStore =
    小売店_id != null ? String(小売店_id) : storeKey(new_store_title, new_store_location);
  form.store.dataset.touched = "1";
  const when = new Date(purchased_at);
  if (!Number.isNaN(when.getTime())) {
    form.purchased_at.value = localTime(when);
    form.purchased_at.dataset.touched = "1";
  }
  form.total.value = yen(total_jpy);
  form.tax.value = yen(tax_jpy);
  for (const [key, price] of prices) {
    if (price != null) restoredPrices.set(key, yen(price));
  }
}

// The board's lines are the copies `in cart`, in the used-bookstore preset's
// shelf order, then the 同人誌 copies `in cart` (`doujinshi`, rows already in
// market order), then the ISBN-only lines (`isbnLines`, from boardIsbns) in
// the order added. Prices typed so far are kept across a redraw, and the same
// lines are left in place, so a sync finishing mid-entry keeps the focus.
// `stores` are the menu's stores (lists.js mergeStores); `replaced` maps a
// device's store that gave way to its 小売店 row, so a board set to it keeps
// the store.
export function renderBoard(
  copies,
  stores,
  filter,
  isbnLines = [],
  doujinshi = [],
  replaced = new Map(),
) {
  const form = boardForm();
  const list = document.getElementById("board-lines");
  const shown = [...list.children];
  const typed = new Map(
    shown.map((li) => [lineKey(li), li.querySelector("input.price").value]),
  );
  const template =
    document.getElementById("board-line").content.firstElementChild;
  const rows = [
    ...copies.filter((row) => row.status === IN_CART).sort(compareRows("used")),
    ...doujinshi.filter((row) => row.status === IN_CART),
  ];
  const keys = [
    ...rows.map((row) => `copy:${row["個別資料_id"]}`),
    ...isbnLines.map((line) => line.key),
  ];
  const same =
    keys.length === shown.length &&
    keys.every((key, i) => key === lineKey(shown[i]));
  const copyLine = (row) => {
    const li = template.cloneNode(true);
    li.dataset.copyId = row["個別資料_id"];
    li.querySelector(".title").textContent = labelOf(row);
    const isbn = li.querySelector(".isbn");
    if (row.isbn) isbn.textContent = row.isbn.replace(/-/g, "");
    else isbn.remove();
    return li;
  };
  const isbnLine = ({ key, isbn }) => {
    const li = template.cloneNode(true);
    li.dataset.lineKey = key;
    li.dataset.isbn = isbn;
    li.querySelector(".title").remove();
    li.querySelector(".isbn").textContent = isbn;
    return li;
  };
  const lines = same
    ? shown
    : [...rows.map(copyLine), ...isbnLines.map(isbnLine)].map((li) => {
        li.querySelector("input.price").value = typed.get(lineKey(li)) ?? "";
        return li;
      });
  if (!same) list.replaceChildren(...lines);
  for (const li of lines) {
    const key = lineKey(li);
    const input = li.querySelector("input.price");
    if (restoredPrices.has(key) && input.value === "") input.value = restoredPrices.get(key);
    restoredPrices.delete(key);
  }
  applyLabels(list);
  renderNotice();
  document.getElementById("board-empty").hidden = lines.length > 0;

  const select = form.store;
  let chosen =
    restoredStore ?? (select.dataset.touched ? select.value : String(filter.store ?? ""));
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
    if (typeof store.id === "string") {
      el.dataset.newTitle = store.title;
      el.dataset.newLocation = store.store_location ?? "";
    }
    return el;
  };
  select.replaceChildren(
    option("", t("chooseStore")),
    ...sorted.map(storeOption),
    option(NEW_STORE, t("newStore")),
  );
  select.value =
    chosen === NEW_STORE || sorted.some((store) => String(store.id) === chosen)
      ? chosen
      : "";
  refreshBoard();
}

// Reads the board: the record_purchase arguments but op_id (the outbox adds
// it), or null while it lacks a store, a time or a line, or holds a money
// field that is not a whole number of yen. A store added on this device goes
// as new_store_title and new_store_location, with 小売店_id null (D16).
export function readBoard() {
  const form = boardForm();
  const lines = [...form.querySelectorAll("#board-lines li")].map((li) => {
    const price_jpy = parseYen(li.querySelector("input.price").value);
    return li.dataset.isbn
      ? { isbn: li.dataset.isbn, price_jpy }
      : { 個別資料_id: Number(li.dataset.copyId), price_jpy };
  });
  const total = parseYen(form.total.value);
  const tax = parseYen(form.tax.value);
  const when = new Date(form.purchased_at.value);
  const money = [...lines.map((line) => line.price_jpy), total, tax];
  if (
    form.store.value === "" ||
    form.store.value === NEW_STORE ||
    lines.length === 0 ||
    Number.isNaN(when.getTime()) ||
    money.some(Number.isNaN)
  ) {
    return null;
  }
  const added = form.store.selectedOptions[0]?.dataset;
  const store =
    added?.newTitle !== undefined
      ? {
          小売店_id: null,
          new_store_title: added.newTitle,
          new_store_location: added.newLocation || null,
        }
      : { 小売店_id: Number(form.store.value) };
  return {
    ...store,
    purchased_at: when.toISOString(),
    lines,
    total_jpy: total,
    tax_jpy: tax,
  };
}

// Redraws 明細の合計 (with how many lines are still blank), marks money
// fields that can't be read, and enables 「購入を記録」 when the board can
// be recorded.
export function refreshBoard() {
  const form = boardForm();
  const prices = [...form.querySelectorAll("#board-lines input.price")];
  for (const input of [...prices, form.total, form.tax]) {
    input.setAttribute(
      "aria-invalid",
      String(Number.isNaN(parseYen(input.value))),
    );
  }
  const values = prices.map((input) => parseYen(input.value));
  const lines = values.map((yen) => ({
    price_jpy: Number.isNaN(yen) ? null : yen,
  }));
  const { linesSum } = boardTotals(lines, null);
  const blank = values.filter((yen) => yen === null).length;
  document.getElementById("lines-sum").textContent =
    formatYen(linesSum) + (blank > 0 ? ` + ${t("unpriced")} ${blank}` : "");
  form.querySelector("button[type=submit]").disabled = readBoard() === null;
}

// A money field, once left: shown as ¥1,430 when it can be read.
export function tidyMoney(input) {
  const yen = parseYen(input.value);
  if (yen !== null && !Number.isNaN(yen)) input.value = formatYen(yen);
}

// Queues the purchase and applies it locally, in one transaction: its copies
// are `purchased` and leave the cart, and its ISBN-only lines (`lineKeys`,
// from boardLineKeys) leave the board. The entry's `meta` keeps the store's
// and copies' names as the board showed them, so a refused receipt can be
// read in the attention list after its copies have left the snapshot.
// Resolves with the op id, which is record_purchase's op_id.
export function recordPurchase(board, lineKeys = []) {
  const ids = board.lines
    .map((line) => line["個別資料_id"])
    .filter((id) => id != null);
  const form = boardForm();
  const titles = Object.fromEntries(
    [...document.querySelectorAll("#board-lines li[data-copy-id]")].map((li) => [
      li.dataset.copyId,
      li.querySelector(".title")?.textContent ?? "",
    ]),
  );
  const meta = { store: form.store.selectedOptions[0]?.textContent ?? "", titles };
  return enqueue("purchase", board, (tr) => {
    const cart = tr.objectStore("cart");
    for (const id of ids) {
      setLocalStatus(tr, id, "purchased");
      cart.delete(id);
    }
    for (const key of lineKeys) cart.delete(key);
  }, meta);
}
