// The purchase list's drawing (spec client/shopping-pwa: Recorded purchases
// are listed on their own view, A purchase's lines are shown on tap; change
// shop-purchase-list, design D5, D6, D7), and the receipt that
// #pending-purchases, #attention and the list's queued rows share. Text is
// written with textContent only: no row's data is parsed as HTML.
import { snapshot } from "./cache.js";
import { labelOf, storeZone } from "./cart.js";
import { applyLabels, currentLang, t } from "./i18n.js";
import { tx } from "./idb.js";
import { labelNodes, storeLabel, titleNodes } from "./lists.js";
import { purchaseRows } from "./purchase-rows.js";
import { formatMoney, instantToWallTime } from "./receipt.js";
import { placeMagazine, resultCopy } from "./scan.js";
import { COPY_SOURCES, SENT_PURCHASES } from "./sync.js";

// A copy by 個別資料_id from the snapshot sources that hold copies (a book in
// shop_copy, or a wanted 同人誌), or undefined.
export async function findCopy(id) {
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

// A status as the glossary names it (status.*), or — when unknown.
export const statusLabel = (status) => (status == null ? "—" : t(`status.${status}`));

// One line of a purchase as 「title ¥price」, in the purchase's currency:
// the copy's name from the entry's meta, else the snapshot, else its id; an
// ISBN-only line's ISBN; a magazine issue's line's magazine and 号, from
// the meta, else from the snapshot when it places the code (placeMagazine),
// else its code; an uncatalogued line's label. A discount follows, as
// 「割引 −$1.40」 (the plan is named once, on the purchase: discount-plan D3).
export async function lineText(item, line) {
  const { name, rest } = await lineParts(item, line);
  return `${name} ${rest}`;
}

// lineText's line as nodes: a copy's 巻次 kept with its title's end
// (ui-audit-rules D3).
async function lineNodes(item, line) {
  const { name, volume, rest } = await lineParts(item, line);
  return [...labelNodes(`${name}`, volume), ` ${rest}`];
}

// lineText's parts: the line's name, its copy's 巻次 when known, and the
// price and discounts.
async function lineParts(item, line) {
  const { currency } = item.payload;
  let volume = null;
  const id = line["個別資料_id"];
  const other = line.uncatalogued;
  let name =
    line.isbn ?? line.jan ?? (other ? `「${other.label}」×${other.quantity ?? 1}` : undefined);
  if (line.jan != null) {
    let issue = item.meta?.issues?.[line.jan];
    if (!issue) {
      const place = await placeMagazine(line.jan);
      if (place.placed) issue = place.label;
    }
    if (issue) name = issue;
  }
  if (id != null) {
    const row = await findCopy(id);
    name = item.meta?.titles?.[id] || (row ? labelOf(row) : `#${id}`);
    volume = item.meta?.volumes?.[id] ?? row?.["巻次"] ?? null;
  }
  const price = line.price == null ? t("noPrice") : formatMoney(line.price, currency);
  const off = (line.discounts ?? []).map(
    (d) => ` ${t("discount")} −${formatMoney(d.amount, currency)}`,
  );
  return { name, volume, rest: `${price}${off.join("")}` };
}

// A purchase's store, as {label, zone}: its 小売店 row, or the new store it
// names (receipt-details D9, D10).
export async function purchaseStore(payload) {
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
export async function receiptNodes(item) {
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
    li.replaceChildren(...(await lineNodes(item, line)));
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

// The list --------------------------------------------------------------

const element = (tag, className, text) => {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
};

const money = (amount, currency) => formatMoney(Number(amount), currency);

// YYYY-MM-DDTHH:MM on the store's clock, as 2026/12/3 14:05.
function wallText(wall) {
  const [date, time] = wall.split("T");
  const [year, month, day] = date.split("-").map(Number);
  return `${year}/${month}/${day} ${time}`;
}

// The rows open now, by key, so a redraw (a sync, the language) keeps them
// open.
const openKeys = new Set();

// What each row's element was drawn from (its summary's markup and its
// data), so a redraw keeps an element whose row has not changed (Gate 4
// item 2).
const drawnFrom = new WeakMap();

// A row's <summary>, laid out alike on every row (Gate 4 changes): the
// store; then a line with the time on its clock and the printed total
// (「未入力」 when none); then a line with the tax and the discounts when not
// zero, the mark of a queued, sent or refused row, and the status (D7); and
// ⚠ when the printed total differs from the lines' (D6). A value left out
// leaves no element, so no gap.
async function summaryNode(row, stores) {
  const summary = document.createElement("summary");
  let store;
  if (row.kind === "recorded") {
    const found = stores.find((s) => s.id === row.storeId);
    store = found ? storeLabel(found) : `#${row.storeId}`;
  } else {
    store = row.item.meta?.store || (await purchaseStore(row.item.payload)).label;
  }
  // The store, with a queued, sent or refused row's mark at its right, so
  // the line below keeps to one line (review M6).
  const head = element("span", "summary-line head");
  head.append(element("span", "store", store));
  if (row.kind !== "recorded") {
    head.append(element("span", "mark", t(`purchaseMark.${row.kind}`)));
  }
  summary.append(head);
  const first = element("span", "summary-line first");
  if (row.wall) {
    const when = element("time", "when", wallText(row.wall));
    if (row.instant !== null) when.dateTime = new Date(row.instant).toISOString();
    first.append(when);
  }
  first.append(
    element(
      "span",
      "total",
      row.total == null ? t("noTotal") : money(row.total, row.currency),
    ),
  );
  summary.append(first);
  const second = element("span", "summary-line second");
  // The tax and the discount may give way with an ellipsis (the status
  // never does), so each carries its full text in a title.
  const shrinkable = (cls, text) => {
    const span = element("span", cls, text);
    span.title = text;
    return span;
  };
  if (row.tax !== null) {
    second.append(shrinkable("tax", `${t("tax")} ${money(row.tax, row.currency)}`));
  }
  if (row.discounts !== null) {
    second.append(
      shrinkable("discounts", `${t("discount")} −${money(row.discounts, row.currency)}`),
    );
  }
  if (row.status !== null) {
    second.append(element("span", "status", t(`purchaseStatus.${row.status}`)));
  }
  if (second.childElementCount > 0) summary.append(second);
  if (row.differs) summary.append(element("span", "differs", `⚠ ${t("totalDiffers")}`));
  return summary;
}

// A line's title when none is known yet (Gate 4): not its ISBN again.
const NO_TITLE = "-";

// One line of a recorded purchase (shop_purchase_line): its title with 巻次
// (an uncatalogued line's label and 「×n」; 「-」 when not known), its
// publisher on a muted line,
// its price (「未入力」 when none) and discount, and for a copy its ISBN and
// its status when recorded (when captured) and now.
function lineNode(line, currency) {
  const li = element("li", "purchase-line");
  let title;
  if (line.kind === "copy") {
    const name = line.title ?? NO_TITLE;
    title = line["巻次"] ? `${name} ${line["巻次"]}` : name;
  } else if (line.kind === "add") {
    title = line.title ?? NO_TITLE;
  } else {
    title = `${line.title ?? NO_TITLE} ×${line.quantity ?? 1}`;
  }
  const titleLine = element("p", "title", title);
  // The 巻次 kept with the title's end (ui-audit-rules D3).
  if (line.kind === "copy" && line.title && line["巻次"]) {
    titleLine.replaceChildren(...titleNodes(line.title, line["巻次"]));
  }
  li.append(titleLine);
  if (line["出版社"]) li.append(element("p", "publisher", line["出版社"]));
  const price = element("p", "amounts");
  price.append(
    element("span", "price", line.price == null ? t("noPrice") : money(line.price, currency)),
  );
  if (Number(line.discount) > 0) {
    price.append(
      " ",
      element("span", "discount", `${t("discount")} −${money(line.discount, currency)}`),
    );
  }
  li.append(price);
  if (line.isbn) li.append(element("p", "isbn", `${t("isbn")} ${line.isbn}`));
  // The status at recording and the status now, one muted line with no
  // labels (「買いたい → 購入済み」), or the status now alone when none was
  // captured at recording (shop-checkout-polish D7).
  if (line.kind === "copy" && line.status != null) {
    const now = statusLabel(line.status);
    const text = line.prior_status == null ? now : `${statusLabel(line.prior_status)} → ${now}`;
    li.append(element("p", "statuses", text));
  }
  return li;
}

// A recorded purchase's detail: its lines in receipt order, then the printed
// total, the derived one when they differ, the tax (「消費税」, as on the row:
// Gate 4), and the settled amount when set (D6).
function recordedDetail(row) {
  const { currency } = row;
  const summary = row.row;
  const lines = element("ul", "purchase-lines");
  lines.append(...row.lines.map((line) => lineNode(line, currency)));
  const totals = element("div", "purchase-totals");
  const total = summary.total == null ? t("unpriced") : money(summary.total, currency);
  totals.append(element("p", null, `${t("receiptTotal")} ${total}`));
  if (row.differs && summary.derived_total != null) {
    totals.append(
      element("p", null, `${t("derivedTotal")} ${money(summary.derived_total, currency)}`),
    );
  }
  if (row.tax !== null) {
    totals.append(element("p", null, `${t("tax")} ${money(row.tax, currency)}`));
  }
  if (summary.settled_amount != null) {
    const settled = money(summary.settled_amount, summary.settled_currency ?? currency);
    totals.append(element("p", null, `${t("settledAmount")} ${settled}`));
  }
  return [lines, totals];
}

// One purchase: an <li> holding a <details>, whose detail is drawn on its
// first opening, once.
async function rowNode(row, stores) {
  const li = element("li", `purchase ${row.kind}`);
  li.dataset.key = row.key;
  if (row.opId) li.dataset.opId = row.opId;
  const details = document.createElement("details");
  const summary = await summaryNode(row, stores);
  details.append(summary);
  // A queued, sent or refused row's receipt is drawn now, since it names
  // copies and the plan from the snapshot: a redraw after they change
  // redraws the row (review M5).
  const receipt = row.kind === "recorded" ? null : await receiptNodes(row.item);
  // The key that decides whether a redraw keeps the element: the language
  // (a summary can read the same in both, its detail not: review I1), the
  // summary, the row's data, and the receipt's text. An outbox entry's
  // payload and meta only: its attempts and last error change on every
  // failed pass, and show nothing here (review M4).
  drawnFrom.set(
    li,
    currentLang() +
      summary.outerHTML +
      JSON.stringify([
        row.row ?? null,
        row.lines,
        row.item?.payload ?? null,
        row.item?.meta ?? null,
        receipt?.textContent ?? null,
      ]),
  );
  let drawn = false;
  details.addEventListener("toggle", async () => {
    if (!details.open) {
      openKeys.delete(row.key);
      return;
    }
    openKeys.add(row.key);
    if (drawn) return;
    drawn = true;
    const body = element("div", "purchase-detail");
    if (row.kind === "recorded") body.append(...recordedDetail(row));
    else body.append(receipt);
    details.append(body);
  });
  li.append(details); // opened, or not, by renderPurchases
  // A refused row's two buttons, as #attention has them; app.js handles
  // them by delegation on the row's data-op-id (D9).
  if (row.kind === "refused") {
    const actions = element("div", "purchase-actions");
    for (const [className, key] of [
      ["back", "backToBoard"],
      ["dismiss", "dismiss"],
    ]) {
      const button = element("button", className);
      button.type = "button";
      button.dataset.i18n = key;
      actions.append(button);
    }
    applyLabels(actions);
    li.append(actions);
  }
  return li;
}

// The list's inputs, read in one transaction so a draw never sees the
// stores half before and half after a refresh (D4): the snapshot's recorded
// purchases, their lines and the stores; the outbox (queued); the sent
// purchases not yet in the snapshot; and the attention items (refused).
async function purchaseInputs() {
  const requests = {};
  await tx(["snapshot", "outbox", "attention", "prefs"], "readonly", (t) => {
    const snap = t.objectStore("snapshot");
    requests.recorded = snap.get("purchase_summary");
    requests.lines = snap.get("shop_purchase_line");
    requests.stores = snap.get("小売店");
    requests.queued = t.objectStore("outbox").getAll();
    requests.refused = t.objectStore("attention").getAll();
    requests.sent = t.objectStore("prefs").get(SENT_PURCHASES);
  });
  const rows = (request) => request.result?.rows ?? [];
  return {
    recorded: rows(requests.recorded),
    lines: rows(requests.lines),
    stores: rows(requests.stores),
    queued: requests.queued.result,
    refused: requests.refused.result,
    sent: Object.values(requests.sent.result ?? {}),
  };
}

// Draws are numbered: one that finishes after a later one began is
// dropped, so a slow, stale draw never overwrites a newer list.
let latestDraw = 0;

// Draws the list into `list`: refused, queued, sent and recorded purchases,
// each group newest first (D5), or the empty state.
export async function renderPurchases(list) {
  const draw = ++latestDraw;
  const inputs = await purchaseInputs();
  const rows = purchaseRows(inputs);
  let nodes;
  if (rows.length === 0) {
    const empty = element("li", "purchases-empty", t("noPurchases"));
    empty.dataset.i18n = "noPurchases";
    nodes = [empty];
  } else {
    nodes = await Promise.all(rows.map((row) => rowNode(row, inputs.stores)));
  }
  if (draw !== latestDraw) return;
  // A sync redraws the list twice or more, every 30 s while an add waits
  // (Gate 4 item 2). An element whose row has not changed is kept, so a tap
  // that spans the redraw lands on the element it began on, and an open row
  // keeps its lines. A changed row's new element opens as its old one is
  // open now: a tap's toggle event may not have run yet.
  const shown = new Map();
  for (const li of list.children) if (li.dataset.key) shown.set(li.dataset.key, li);
  nodes = nodes.map((node) => {
    const old = shown.get(node.dataset.key);
    if (old && drawnFrom.get(old) === drawnFrom.get(node)) return old;
    const details = node.querySelector(":scope > details");
    if (details) {
      const was = old?.querySelector(":scope > details");
      details.open = was ? was.open : openKeys.has(node.dataset.key);
    }
    return node;
  });
  // In place: the elements no longer listed (gone, or replaced) go first,
  // so the kept ones after them are not moved; then only what is out of
  // place moves (review M3).
  const keep = new Set(nodes);
  for (const li of [...list.children]) if (!keep.has(li)) li.remove();
  nodes.forEach((node, i) => {
    if (list.children[i] !== node) list.insertBefore(node, list.children[i] ?? null);
  });
}
