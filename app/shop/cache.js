// The snapshot (design D9, D10): the rows the app filters offline, fetched
// whole and kept in IndexedDB's `snapshot` store as name → {rows, fetched_at}.
import { db } from "./auth.js";
import { get, tx } from "./idb.js";

// PostgREST answers at most PGRST_DB_MAX_ROWS (1000, deploy/compose.yaml) rows
// a request, so each source is read in pages on a stable order.
const PAGE = 1000;

// What the app syncs. `order` makes the paging stable; `filter`, where given,
// narrows the query.
export const SNAPSHOT_SOURCES = [
  { name: "shop_copy", select: "*", order: "個別資料_id" },
  { name: "isbn_holding", select: "*", order: "体現形_id" },
  {
    name: "統制語",
    select: "*",
    order: "id",
    filter: (query) => query.in("role", ["対象利用者", "著作の形式"]),
  },
  { name: "出版社", select: "*", order: "id" },
  { name: "シリーズ", select: "*", order: "id" },
  { name: "小売店", select: "*", order: "id" },
  {
    name: "小売店_売場",
    select: "*, 売場_統制語(統制語_id), 売場_シリーズ(シリーズ_id)",
    order: "id",
  },
  { name: "shop_add_state", select: "*", order: "shop_add_id" },
];

// A failed read: status 0 is a network failure (postgrest-js reports a fetch
// that never got a response that way); 401/403 is the session.
export class SnapshotError extends Error {
  constructor(source, error, status) {
    super(`${source}: ${error.message}`);
    this.name = "SnapshotError";
    this.status = status;
    this.code = error.code;
  }
}

async function fetchSource({ name, select, order, filter }) {
  const rows = [];
  for (let from = 0; ; from += PAGE) {
    let query = db.from(name).select(select);
    if (filter) query = filter(query);
    // retry(false): postgrest-js would otherwise retry a failed GET three
    // times over 7 s before reporting it, and offline must show at once.
    const { data, error, status } = await query
      .order(order)
      .range(from, from + PAGE - 1)
      .retry(false);
    if (error) throw new SnapshotError(name, error, status);
    rows.push(...data);
    if (data.length < PAGE) return rows;
  }
}

// Reads every source, then replaces the stored snapshot in one transaction:
// any failure leaves the previous snapshot whole.
export async function refreshSnapshot() {
  const fetched = await Promise.all(SNAPSHOT_SOURCES.map(fetchSource));
  const fetchedAt = new Date().toISOString();
  await tx(["snapshot"], "readwrite", (t) => {
    const store = t.objectStore("snapshot");
    SNAPSHOT_SOURCES.forEach(({ name }, i) => {
      store.put({ rows: fetched[i], fetched_at: fetchedAt }, name);
    });
  });
}

export async function snapshot(name) {
  return (await get("snapshot", name))?.rows ?? [];
}

// When the snapshot was last refreshed (all sources are written together).
export async function fetchedAt() {
  const entry = await get("snapshot", SNAPSHOT_SOURCES[0].name);
  return entry ? new Date(entry.fetched_at) : null;
}
