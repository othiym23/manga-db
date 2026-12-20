// The purchase list's rows, in order (spec client/shopping-pwa: Recorded
// purchases are listed on their own view; change shop-purchase-list, design
// D5, D7). Pure: it imports only receipt.js, so bun can test it without a DOM
// (tests/app/test_shop_purchases.py); purchases.js draws the rows.
import { instantToWallTime, storeZone, translateQueuedPurchase, wallTimeToInstant } from "./receipt.js";

// The groups, top to bottom: refused (要確認), queued in the outbox
// (送信待ち), sent but not yet in the snapshot (同期待ち, D4), recorded.
const GROUPS = ["refused", "queued", "sent", "recorded"];

const MINOR = { jpy: 1, usd: 100 };

// A sum of amounts in `currency`, added in minor units so cents don't drift.
function sum(amounts, currency) {
  const minor = MINOR[currency] ?? 1;
  return amounts.reduce((acc, amount) => acc + Math.round(Number(amount) * minor), 0) / minor;
}

const nonZero = (amount) => (amount == null || Number(amount) === 0 ? null : Number(amount));

// A queued, sent or refused entry's row, from its payload (record_purchase's
// shape; one queued by an earlier app is translated first). Its status comes
// from brought_home, when the payload has it.
function entryRow(kind, item, stores) {
  const payload = translateQueuedPurchase(item.payload) ?? {};
  const storeId = payload["小売店_id"];
  const store =
    storeId == null
      ? { country: payload.new_store_country ?? "jp" }
      : stores.find((s) => s.id === storeId);
  const zone = storeZone(store);
  const at = new Date(payload.purchased_at);
  const valid = !Number.isNaN(at.getTime());
  const { currency } = payload;
  const lines = payload.lines ?? [];
  return {
    kind,
    key: `op:${item.op_id}`,
    id: null,
    opId: item.op_id,
    storeId: storeId ?? null,
    zone,
    instant: valid ? at.getTime() : null,
    wall: valid ? instantToWallTime(at, zone) : null,
    currency,
    total: payload.total ?? null,
    tax: nonZero(sum((payload.taxes ?? []).map((t) => t.tax), currency)),
    discounts: nonZero(
      sum(
        lines.flatMap((line) => (line.discounts ?? []).map((d) => d.amount)),
        currency,
      ),
    ),
    status:
      payload.brought_home === true
        ? "brought home"
        : payload.brought_home === false
          ? "in luggage"
          : null,
    differs: false,
    item: { ...item, payload },
    lines,
  };
}

// A recorded purchase's row, from purchase_summary, with its lines from
// shop_purchase_line. Its instant is its local time read on its store's
// clock, so a US and a Japanese purchase on one day are in true order.
function recordedRow(row, lines, stores) {
  const storeId = row["小売店_id"];
  const zone = storeZone(stores.find((s) => s.id === storeId));
  const local = row.local_purchased_at;
  const at = local == null ? null : wallTimeToInstant(local, zone);
  const valid = at !== null && !Number.isNaN(at.getTime());
  return {
    kind: "recorded",
    key: `p:${row.id}`,
    id: row.id,
    opId: null,
    storeId,
    zone,
    instant: valid ? at.getTime() : null,
    wall: local == null ? null : String(local).slice(0, 16),
    currency: row.currency,
    total: row.total ?? null,
    tax: nonZero(row.tax),
    discounts: nonZero(row.discounts),
    status: row.status ?? null,
    differs: row.total_differs === true,
    row,
    lines,
  };
}

// Newest first; no time last; ties by id (or op id), descending.
function newestFirst(a, b) {
  if (a.instant !== b.instant) {
    if (a.instant === null) return 1;
    if (b.instant === null) return -1;
    return b.instant - a.instant;
  }
  if (a.id !== null && b.id !== null) return b.id - a.id;
  return String(b.opId ?? "").localeCompare(String(a.opId ?? ""));
}

// The list's rows, top to bottom: `refused` (attention items), `queued`
// (outbox entries), `sent` (the prefs' sentPurchases), each of kind
// purchase, then `recorded` (purchase_summary rows), each group newest
// first. `lines` are shop_purchase_line rows; `stores` the 小売店 rows. No
// rows at all is the empty state.
export function purchaseRows({
  recorded = [],
  lines = [],
  queued = [],
  sent = [],
  refused = [],
  stores = [],
} = {}) {
  const byPurchase = new Map();
  for (const line of lines) {
    const id = line["購入_id"];
    if (!byPurchase.has(id)) byPurchase.set(id, []);
    byPurchase.get(id).push(line);
  }
  for (const list of byPurchase.values()) list.sort((a, b) => a.line_number - b.line_number);
  const purchase = (item) => item.kind === "purchase";
  const rows = {
    refused: refused.filter(purchase).map((item) => entryRow("refused", item, stores)),
    queued: queued.filter(purchase).map((item) => entryRow("queued", item, stores)),
    sent: sent.filter(purchase).map((item) => entryRow("sent", item, stores)),
    recorded: recorded.map((row) => recordedRow(row, byPurchase.get(row.id) ?? [], stores)),
  };
  return GROUPS.flatMap((group) => rows[group].sort(newestFirst));
}
