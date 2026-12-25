// The outbox: writes queued on the device and replayed in order when the API
// answers (spec client/shopping-pwa: Offline write queue; design D5, D9).
// Each entry is {op_id, kind, payload, created_at, attempts, last_error}; it
// leaves the outbox only after its own success, or for `attention` when the
// API refuses it for a reason a retry can't fix. Nothing here ever clears the
// outbox or `attention` wholesale, so sign-out and reloads keep them.
import { authHeaders, db, leftAfterAuthError, REQUEST_TIMEOUT_MS, timed } from "./auth.js";
import { refreshSnapshot } from "./cache.js";
import { coverPath, uploadedAlready } from "./entry.js";
import { all, get, tx } from "./idb.js";
import { translateQueuedPurchase } from "./receipt.js";

const MAX_RETRIES = 3; // ADR-007: clients retry SQLSTATE 40001
const PROBE_TIMEOUT_MS = 5000;

// After a pass that ended offline, app.js tries again after each delay in
// turn, then waits for the usual triggers (offline-retry D2, #425).
export const RETRY_DELAYS_MS = [2_000, 5_000, 15_000, 30_000];

// The delay before retry `step` (0 first), or null when none is left.
export function retryDelay(step) {
  return RETRY_DELAYS_MS[step] ?? null;
}

// The snapshot sources holding copies by 個別資料_id, whose status a queued
// write changes locally: books, and wanted 同人誌.
export const COPY_SOURCES = ["shop_copy", "doujinshi_purchase_list"];

// The sources a copy's メモ is edited in (shop-card-edit D4b): COPY_SOURCES,
// and pending books, whose rows carry `notes` too.
const NOTE_SOURCES = [...COPY_SOURCES, "shop_pending_copy"];

// A メモ as stored: all-blank text is null (shop-card-edit D7).
export const noteValue = (text) => (text == null || text.trim() === "" ? null : text);

// A copy's board line key, which is also the `cart` store key of when the
// copy went into the cart, {key, copy, added_at} (receipt-details D29),
// kept beside the earlier status under the copy's id.
export const copyLineKey = (id) => `copy:${id}`;

// D4, as triage: SQLSTATE 40001 is retried up to three times.
export async function withRetry(request) {
  let result = await request();
  for (let retry = 1; retry <= MAX_RETRIES; retry += 1) {
    if (result.error?.code !== "40001") break;
    await new Promise((resolve) => setTimeout(resolve, 100 * retry));
    result = await request();
  }
  return result;
}

// What a failed request means for its queued write (design D9's table):
//   stop      no answer (postgrest-js reports status 0), a timeout or a
//             server-side failure: keep it, and stop the pass;
//   auth      401/403: keep it, check the session, stop the pass;
//   retry     40001 still failing after withRetry: keep it, stop the pass;
//   replayed  23505 on purchase_op_pkey: the purchase is already recorded
//             under this op id (D4), so the write is done; likewise
//             candidate_decision_pkey, a decision already applied under
//             this op id (unified-app D10); and doujinshi_entry_pkey, a
//             同人誌 entry recorded under this op id (doujinshi-entry D4);
//   attention a data error, which no retry fixes: SQLSTATE class 22 or 23
//             (such as 23505 on 購入_natural_key, Review Focus 1), P0001,
//             55000 (record_purchase: a copy no longer buyable, D4; an add
//             in no state the owner's action applies to), or P0002 (an
//             action on an add the server never had, because its insert was
//             refused: settle-kept-adds D12).
// Anything else keeps the write and stops: 404 and PostgREST's own PGRST
// codes (a function or table missing from a stale schema cache, or a client
// ahead of `deploy:migrate`) say nothing about the data.
const DATA_ERROR = /^(22|23)[0-9A-Z]{3}$|^P0001$|^55000$|^P0002$/;

export function classifyError(error, status) {
  if (error instanceof TypeError || error?.name === "AbortError" || status === 0) {
    return "stop";
  }
  if (status === 401 || status === 403) return "auth";
  const code = error?.code ?? "";
  if (code === "40001") return "retry";
  if (code === "23505") {
    const text = `${error.message ?? ""} ${error.details ?? ""}`;
    if (
      text.includes("purchase_op_pkey") ||
      text.includes("candidate_decision_pkey") ||
      text.includes("doujinshi_entry_pkey")
    ) {
      return "replayed";
    }
  }
  return DATA_ERROR.test(code) ? "attention" : "stop";
}

// Replay order: created_at, then op id.
function byReplayOrder(a, b) {
  if (a.created_at !== b.created_at) return a.created_at < b.created_at ? -1 : 1;
  if (a.op_id !== b.op_id) return a.op_id < b.op_id ? -1 : 1;
  return 0;
}

// A queued or refused entry as the app now reads it: a purchase queued by the
// app before receipt-details is translated to record_purchase's new shape
// here, where entries leave their store, so the pending list, 「ボードに戻す」
// and the replay all see one shape (receipt-details D13, pre-flight C8). The
// stored entry keeps its old shape until its first attempt: a pass that keeps
// it (stop, auth, or 40001 past its retries) writes it back in the new shape.
function inNewShape(entry) {
  return entry.kind === "purchase"
    ? { ...entry, payload: translateQueuedPurchase(entry.payload) }
    : entry;
}

async function queued() {
  return (await all("outbox")).map(inNewShape).sort(byReplayOrder);
}

// Tells app.js the outbox or `attention` changed, so it redraws the counts.
function changed() {
  document.dispatchEvent(new CustomEvent("shop:queue"));
}

// created_at strictly increases within the page, so two writes in one
// millisecond still replay in the order written.
let lastCreated = 0;
function nextCreatedAt() {
  lastCreated = Math.max(Date.now(), lastCreated + 1);
  return new Date(lastCreated).toISOString();
}

// Changes waiting on a snapshot read, by transaction and source name.
const waitingChanges = new WeakMap();

// Changes the snapshot source `name` inside transaction `t` (which must
// include "snapshot"): change(entry) edits the entry, {rows, fetched_at}, in
// place and says whether it changed anything. An absent source is given as
// {rows: [], fetched_at: null}, and put only if a change filled it. Calls
// made while the source's read is outstanding join that read's one put, in
// the order made: each call reading and putting on its own would let the
// last put overwrite the others' changes (two copies bought together; a
// queued 買いたい and a cart toggle re-applied in one overlay: unified-app
// D11).
function changeSource(t, name, change) {
  if (!waitingChanges.has(t)) waitingChanges.set(t, new Map());
  const waiting = waitingChanges.get(t);
  if (waiting.has(name)) {
    waiting.get(name).push(change);
    return;
  }
  const changes = [change];
  waiting.set(name, changes);
  const store = t.objectStore("snapshot");
  const request = store.get(name);
  request.onsuccess = () => {
    waiting.delete(name);
    const entry = request.result ?? { rows: [], fetched_at: null };
    let changed = false;
    for (const apply of changes) changed = apply(entry) || changed;
    if (changed) store.put(entry, name);
  };
}

// Sets a copy's status in the snapshot, inside transaction `t` (which must
// include "snapshot"). With `insert`, a shop_copy lacking the copy gains
// {...insert, status} (a decided candidate no snapshot held: unified-app
// D11a); a copy already there just takes the status (one the worker released
// after the list was read: D11).
export function setLocalStatus(t, id, status, { insert = null } = {}) {
  for (const name of COPY_SOURCES) {
    changeSource(t, name, (entry) => {
      let found = false;
      let changed = false;
      for (const row of entry.rows) {
        if (row["個別資料_id"] !== id) continue;
        found = true;
        if (row.status !== status) {
          row.status = status;
          changed = true;
        }
      }
      if (!found && insert && name === "shop_copy") {
        entry.rows.push({ ...insert, status });
        changed = true;
      }
      return changed;
    });
  }
}

// Sets a copy's メモ in the snapshot, inside transaction `t` (over
// "snapshot"), in every source the editor reads it from (shop-card-edit D4b,
// D7); blank text is null. The `note` kind's local apply and REAPPLY.note.
export function setLocalNote(t, id, notes) {
  const value = noteValue(notes);
  for (const name of NOTE_SOURCES) {
    changeSource(t, name, (entry) => {
      let changed = false;
      for (const row of entry.rows) {
        if (row["個別資料_id"] !== id || row.notes === value) continue;
        row.notes = value;
        changed = true;
      }
      return changed;
    });
  }
}

// Sets a 同人誌's 成人指定 (a name) on every row of it in the snapshot,
// inside transaction `t` (over "snapshot"); in 同人誌_一覧 it is no longer
// unchecked, as the server's clear_unchecked_rating trigger makes it
// (shop-card-edit D8). Views compute "adult" from the name, so a redraw
// re-blurs. `informal`, the rating's label (成人指定.informal_name), is
// kept in step on every row when given, so the sheet shows the new label
// before the next refresh. The `rating` kind's local apply and
// REAPPLY.rating (which takes it from the entry's meta.informal).
export function setLocalRating(t, doujinshiId, name, informal) {
  for (const source of ["doujinshi_purchase_list", "同人誌_一覧"]) {
    const list = source === "同人誌_一覧";
    changeSource(t, source, (entry) => {
      let changed = false;
      for (const row of entry.rows) {
        if (row["同人誌_id"] !== doujinshiId) continue;
        if (row["成人指定"] !== name) {
          row["成人指定"] = name;
          changed = true;
        }
        if (informal !== undefined && row.informal_name !== informal) {
          row.informal_name = informal;
          changed = true;
        }
        if (list && row["成人指定_未確認"] !== false) {
          row["成人指定_未確認"] = false;
          changed = true;
        }
      }
      return changed;
    });
  }
}

// Removes a copy from the device's shop_pending_copy, inside transaction `t`
// (which must include "snapshot"), joined as setLocalStatus's changes are.
export function dropLocalPending(t, id) {
  changeSource(t, "shop_pending_copy", (entry) => {
    const rows = entry.rows.filter((row) => row["個別資料_id"] !== id);
    if (rows.length === entry.rows.length) return false;
    entry.rows = rows;
    return true;
  });
}

// shop_copy's columns that a discovery_candidates row carries (D11a).
const CANDIDATE_COLUMNS = [
  "個別資料_id",
  "体現形_id",
  "著作の優先タイトル",
  "edition_type",
  "巻次",
  "出版社",
  "isbn",
];

// Every other shop_copy column, null on a row built from a candidate.
const SHOP_COPY_COLUMNS = [
  "notes",
  "版表示",
  "language",
  "著作_id",
  "シリーズ_id",
  "シリーズ",
  "シリーズ内番号",
  "出版社_id",
  "出版者",
  "キャリア種別",
  "成年コミック",
  "work_reading",
  "series_reading",
  "cover_path",
  "mark_path",
  "mark_mime",
  "書籍JANコード",
];

// A shop_copy row for a candidate no snapshot holds (unified-app D11a): the
// candidate's own columns, `status`, no terms or シリーズ, and null for the
// rest. The next refresh replaces it with the server's row.
export function copyRowFromCandidate(candidate, status) {
  const row = Object.fromEntries(SHOP_COPY_COLUMNS.map((column) => [column, null]));
  for (const column of CANDIDATE_COLUMNS) row[column] = candidate?.[column] ?? null;
  return { ...row, status, term_ids: [], series_ids: [] };
}

// A decision on a candidate, applied to the snapshot inside transaction `t`
// (over "snapshot"): the copy leaves shop_pending_copy, and a kept one (want,
// queued or research) is put in shop_copy at that status, built from the
// entry's meta.row when no snapshot has it (unified-app D11). enqueue's
// applyLocal, and REAPPLY.triage on each fresh snapshot while it is queued.
export function applyDecision(t, { copy_id, decision }, entry) {
  dropLocalPending(t, copy_id);
  if (decision === "dismiss") return;
  const candidate = entry?.meta?.row;
  setLocalStatus(t, copy_id, decision, {
    insert: candidate ? copyRowFromCandidate(candidate, decision) : null,
  });
}

// The editor's 新刊 decision on a pending copy (shop-card-edit D6), applied
// as applyDecision is, with two differences. meta.row is the copy's own row,
// and shop_pending_copy keeps shop_copy's columns, so the inserted row keeps
// its シリーズ, terms and メモ (copyRowFromCandidate alone nulls them, and the
// book would drop out of series and term filters until the decision is
// sent). And a 同人誌 (a row with 同人誌_id) is never inserted: shop_copy
// holds only books, and setLocalStatus already sets its status in
// doujinshi_purchase_list. The local apply, and REAPPLY.pending_status.
export function applyPendingStatus(t, { copy_id, to }, entry) {
  dropLocalPending(t, copy_id);
  if (to === "dismiss") return;
  const row = entry?.meta?.row;
  const book = row && row["同人誌_id"] == null;
  setLocalStatus(t, copy_id, to, {
    insert: book ? { ...copyRowFromCandidate(row, to), ...row } : null,
  });
}

// A 同人誌 entry's local rows (doujinshi-entry D15), applied to the snapshot
// inside transaction `t` (over "snapshot"): entry.meta.rows, built once by
// entry.js localRows when the entry was queued, so every re-apply adds the
// same rows. Each row is added only when its id is absent, so a new circle
// two entries share is added once. enqueue's applyLocal, and
// REAPPLY.doujinshi on each fresh snapshot while the entry is queued.
export function applyEntry(t, _payload, entry) {
  const rows = entry?.meta?.rows;
  if (!rows) return;
  const add = (name, row, key) =>
    changeSource(t, name, (source) => {
      if (source.rows.some((r) => r[key] === row[key])) return false;
      source.rows.push(row);
      return true;
    });
  add("同人誌_一覧", rows.list, "同人誌_id");
  if (rows.wanted) add("doujinshi_purchase_list", rows.wanted, "個別資料_id");
  for (const circle of rows.circles ?? []) add("サークル", circle, "id");
}

// The owned set, as the schema's is_owned() defines it (search.js's).
const OWNED = new Set(["purchased", "shelved", "boxed", "stored", "superseded"]);

// doujinshi_purchase_list's columns taken from a 同人誌_一覧 row.
const WANTED_COLUMNS = [
  "同人誌_id",
  "title",
  "典拠形アクセス・ポイント",
  "サークル_id",
  "サークル",
  "即売会_回次_id",
  "即売会",
  "回次",
  "成人指定",
  "informal_name",
];

// 「買いたいに戻す」 applied to the snapshot inside transaction `t` (over
// "snapshot"; undo-bought D3): the copy is `want` in 同人誌_一覧 (所蔵
// recomputed from its copies) and in doujinshi_purchase_list, whose row is
// built from the 同人誌_一覧 row, as applyEntry's are, when a refresh has
// dropped it (purchased copies leave it), so its card returns to the market
// at once. The doujinshi_purchase_list change is made once 同人誌_一覧 has
// been read, so the row it builds from is in hand. enqueue's applyLocal,
// and REAPPLY.unbought on each fresh snapshot while it is queued.
export function applyUnbought(t, { id }) {
  changeSource(t, "同人誌_一覧", (list) => {
    let found = null;
    let changed = false;
    for (const row of list.rows) {
      const i = (row["個別資料_id"] ?? []).indexOf(id);
      if (i < 0) continue;
      found = row;
      if (row.item_statuses[i] !== "want") {
        row.item_statuses = row.item_statuses.with(i, "want");
        changed = true;
      }
      const held = row.item_statuses.some((status) => OWNED.has(status));
      if (row["所蔵"] !== held) {
        row["所蔵"] = held;
        changed = true;
      }
    }
    changeSource(t, "doujinshi_purchase_list", (wanted) => {
      const rows = wanted.rows.filter((row) => row["個別資料_id"] === id);
      if (rows.length === 0) {
        if (!found) return false;
        const shared = Object.fromEntries(WANTED_COLUMNS.map((c) => [c, found[c] ?? null]));
        wanted.rows.push({ 個別資料_id: id, status: "want", notes: null, ...shared });
        return true;
      }
      let moved = false;
      for (const row of rows) {
        if (row.status === "want") continue;
        row.status = "want";
        moved = true;
      }
      return moved;
    });
    return changed;
  });
}

// Adds a copy that no snapshot holds (a pending copy put in the cart from a
// scan result: design D17, #278) to the device's shop_copy, so the list and
// the 会計 board show it until the next refresh brings the real row.
export function addLocalCopy(t, row) {
  const store = t.objectStore("snapshot");
  const request = store.get("shop_copy");
  request.onsuccess = () => {
    const entry = request.result ?? { rows: [], fetched_at: null };
    const id = row["個別資料_id"];
    if (entry.rows.some((r) => r["個別資料_id"] === id)) return;
    const copy = { ...row };
    delete copy.unlisted;
    entry.rows.push(copy);
    store.put(entry, "shop_copy");
  };
}

// The stores every enqueue's transaction spans (prefs: till-safety D4).
const ENQUEUE_STORES = ["outbox", "snapshot", "cart", "adds", "prefs"];

// Queues several writes and applies them locally, in one transaction over
// ENQUEUE_STORES plus `stores` (a 同人誌 entry and its cover photo: "photos",
// doujinshi-entry D20). Each item is {kind, payload, meta?, op_id?}; its
// created_at follows the one before it (nextCreatedAt), so they replay in the
// order given. An item may bring its op id, which a later item's payload can
// then name (a cover names its entry's); else one is made. `meta`, when
// given, is kept on the entry for display only and never sent.
// applyLocal(t, entries) gets the transaction and the queued entries (op ids
// included). Returns the op ids, in order.
export async function enqueueAll(items, applyLocal = () => {}, stores = []) {
  const entries = items.map(({ kind, payload, meta, op_id }) => ({
    op_id: op_id ?? crypto.randomUUID(),
    kind,
    payload,
    created_at: nextCreatedAt(),
    attempts: 0,
    last_error: null,
    ...(meta === undefined ? {} : { meta }),
  }));
  await tx([...new Set([...ENQUEUE_STORES, ...stores])], "readwrite", (t) => {
    const outbox = t.objectStore("outbox");
    for (const entry of entries) outbox.add(entry);
    applyLocal(t, entries);
  });
  changed();
  return entries.map((entry) => entry.op_id);
}

// Queues one write and applies it locally (enqueueAll of one): applyLocal(t,
// entry) gets the transaction and the queued entry. For a purchase, the op
// id is record_purchase's op_id; for an add, shop_add's. Returns the op id.
export async function enqueue(kind, payload, applyLocal = () => {}, meta = undefined) {
  const [opId] = await enqueueAll([{ kind, payload, meta }], (t, [entry]) => applyLocal(t, entry));
  return opId;
}

const timedRequest = (build) => () => timed(build, REQUEST_TIMEOUT_MS);

// Replays -------------------------------------------------------------------
//
// Each returns {outcome: "done"} or {outcome: a classifyError class, status,
// reason}. A reason is {code, message, details, hint} for a refusal
// (details, the error's DETAIL, names a purchase's refused line:
// shop-magazines D11; hint, the error's HINT, tells a decision's refusals
// apart: unified-app D13), or {from, to, actual} for a cart write whose copy
// changed elsewhere.

const DONE = { outcome: "done" };

function failure(error, status) {
  return {
    outcome: classifyError(error, status),
    status,
    reason: {
      code: error?.code ?? null,
      message: String(error?.message ?? error),
      details: error?.details ?? null,
      hint: error?.hint ?? null,
    },
  };
}

// D5: compare-and-set. Zero rows back means the copy is no longer `from`: if
// it is already `to`, an earlier send got through (a replay); otherwise the
// copy changed elsewhere, and the write needs attention. A `bought` write
// (「購入済みにする」, doujinshi-entry D12) sets its purchase_date with the
// status, in the same compare-and-set.
async function replayStatus({ payload: { id, from, to, purchase_date } }) {
  const change = purchase_date ? { status: to, purchase_date } : { status: to };
  const { data, error, status } = await withRetry(
    timedRequest((signal) =>
      db
        .from("個別資料")
        .update(change)
        .eq("id", id)
        .eq("status", from)
        .select("id,status")
        .abortSignal(signal),
    ),
  );
  if (error) return failure(error, status);
  if (data.length > 0) return DONE;
  const reread = await withRetry(
    timedRequest((signal) =>
      db.from("個別資料").select("status").eq("id", id).retry(false).abortSignal(signal),
    ),
  );
  if (reread.error) return failure(reread.error, reread.status);
  const actual = reread.data[0]?.status ?? null;
  if (actual === to) return DONE;
  return { outcome: "attention", reason: { from, to, actual } };
}

// A compare-and-set of one column (shop-card-edit D7, D8), as replayStatus
// does status: `column` of row `id` in `table` becomes `to` where it is still
// `from` (null compared with IS NULL, as PostgREST has no IS NOT DISTINCT
// FROM). Zero rows back: done if a reread finds `to` (an earlier send got
// through), else attention with {from, to, actual}. A row the reread can't
// find needs attention even when `to` is null.
async function replayColumn(table, column, id, from, to) {
  const { data, error, status } = await withRetry(
    timedRequest((signal) => {
      const update = db
        .from(table)
        .update({ [column]: to })
        .eq("id", id);
      const where = from === null ? update.is(column, null) : update.eq(column, from);
      return where.select(`id,${column}`).abortSignal(signal);
    }),
  );
  if (error) return failure(error, status);
  if (data.length > 0) return DONE;
  const reread = await withRetry(
    timedRequest((signal) =>
      db.from(table).select(column).eq("id", id).retry(false).abortSignal(signal),
    ),
  );
  if (reread.error) return failure(reread.error, reread.status);
  const row = reread.data[0];
  if (row && row[column] === to) return DONE;
  return { outcome: "attention", reason: { from, to, actual: row?.[column] ?? null } };
}

// メモ (shop-card-edit D7): {id, from, to}, blank as null.
async function replayNote({ payload: { id, from, to } }) {
  return replayColumn("個別資料", "notes", id, noteValue(from), noteValue(to));
}

// 成人指定 (shop-card-edit D8): {doujinshi_id, from, to}, 成人指定 names.
async function replayRating({ payload: { doujinshi_id, from, to } }) {
  return replayColumn("同人誌", "成人指定", doujinshi_id, from, to);
}

// A pending copy's status from the card editor (shop-card-edit D6): the
// phone can't tell offline whether discovery found it, so the 新刊 decision
// is tried first (idempotent by op_id). Refused as 「is not a discovery
// candidate」 (a copy loaded from Airtable, or a 同人誌), it is the status
// compare-and-set from `pending`; 「no longer pending」 goes to attention,
// as `triage` does. The refusals are told apart by their message: both are
// 55000.
async function replayPendingStatus({ op_id, payload: { copy_id, to } }) {
  const { error, status } = await withRetry(
    timedRequest((signal) =>
      db.rpc("decide_candidate", { op_id, copy_id, decision: to }).abortSignal(signal),
    ),
  );
  if (!error) return DONE;
  const message = String(error?.message ?? "");
  if (message.includes("is not a discovery candidate")) {
    return replayStatus({ payload: { id: copy_id, from: "pending", to } });
  }
  const result = failure(error, status);
  return message.includes("no longer pending") ? { ...result, outcome: "attention" } : result;
}

// D4: record_purchase is idempotent by op_id; payload is its other arguments.
async function replayPurchase({ op_id, payload }) {
  const { error, status } = await withRetry(
    timedRequest((signal) => db.rpc("record_purchase", { ...payload, op_id }).abortSignal(signal)),
  );
  return error ? failure(error, status) : DONE;
}

// D3: an insert idempotent by op_id. A replay of an add the server already
// has is ignored (ON CONFLICT DO NOTHING), so it succeeds as the first did.
// An entry queued before copy_status existed has none, and sends none (the
// column's default, want, applies).
async function replayAdd({ op_id, payload: { isbn, title, note, copy_status } }) {
  const { error, status } = await withRetry(
    timedRequest((signal) =>
      db
        .from("shop_add")
        .upsert(
          { op_id, isbn, title, note, ...(copy_status ? { copy_status } : {}) },
          { onConflict: "op_id", ignoreDuplicates: true },
        )
        .abortSignal(signal),
    ),
  );
  return error ? failure(error, status) : DONE;
}

// set_add_status is idempotent: setting the status the add has changes
// nothing. A refusal (55000: the add's copy is bought, added or withdrawn)
// goes to attention.
async function replayAddStatus({ payload: { add_op_id, status } }) {
  const { error, status: http } = await withRetry(
    timedRequest((signal) =>
      db.rpc("set_add_status", { add_op_id, status }).abortSignal(signal),
    ),
  );
  return error ? failure(error, http) : DONE;
}

// The owner's actions on a kept add (settle-kept-adds D12): retry_add,
// choose_add_publisher and withdraw_add; and kept-add-actions D12's
// make_add_from_book, choose_add_separate_work, file_add_under_run,
// link_publisher_variant and create_publisher_for_variant; and
// kept-add-new-work D5's choose_add_new_work. Each is
// idempotent (a repeat writes nothing; D15), sent with the payload as its
// arguments. A refusal (55000: the add is no longer kept, or is bought;
// 22023: an action or 出版社 it doesn't offer; 23505: the ISBN is on a
// 体現形 already; P0002: no such add or variant) goes to attention.
const replayRpc = (fn) => async ({ payload }) => {
  const { error, status } = await withRetry(
    timedRequest((signal) => db.rpc(fn, payload).abortSignal(signal)),
  );
  return error ? failure(error, status) : DONE;
};

// A decision on a discovery candidate (unified-app D10): decide_candidate is
// idempotent by op_id, so a replay of an applied decision returns replayed:
// true and writes nothing. Its refusals (55000 HINT handled_elsewhere, with
// the copy's status as DETAIL; P0002 HINT handled_elsewhere, a copy
// dismissed elsewhere; 55000 HINT has_records; 22023) go to attention.
async function replayTriage({ op_id, payload: { copy_id, decision } }) {
  const { error, status } = await withRetry(
    timedRequest((signal) =>
      db.rpc("decide_candidate", { op_id, copy_id, decision }).abortSignal(signal),
    ),
  );
  return error ? failure(error, status) : DONE;
}

// A 同人誌 entered in the app (doujinshi-entry D2, D4): record_doujinshi is
// idempotent by op_id, so a replay of a recorded entry returns replayed:
// true and writes nothing. Its refusals (22023, DETAIL the field's path)
// go to attention, where app.js names the field (entry.js refusalField).
async function replayDoujinshi({ op_id, payload }) {
  const { error, status } = await withRetry(
    timedRequest((signal) =>
      db.rpc("record_doujinshi", { op_id, entry: payload }).abortSignal(signal),
    ),
  );
  return error ? failure(error, status) : DONE;
}

// A 同人誌 copy's failure to be put back (undo-bought D3, D4): a 55000 with
// HINT changed_elsewhere is read as a compare-and-set that missed, {from:
// purchased, to: want, actual: the status the DETAIL names}, so app.js shows
// the changed-elsewhere line; HINT on_purchase is kept for its own label.
export function unboughtFailure(error, status) {
  const result = failure(error, status);
  if (result.outcome !== "attention" || error?.code !== "55000") return result;
  if (error.hint !== "changed_elsewhere") return result;
  return {
    ...result,
    reason: { ...result.reason, from: "purchased", to: "want", actual: error.details ?? null },
  };
}

// 「買いたいに戻す」 (undo-bought D4): unmark_doujinshi_bought writes nothing
// for a copy already put back, so a replay is harmless.
async function replayUnbought({ payload: { id } }) {
  const { error, status } = await withRetry(
    timedRequest((signal) =>
      db.rpc("unmark_doujinshi_bought", { copy_id: id }).abortSignal(signal),
    ),
  );
  return error ? unboughtFailure(error, status) : DONE;
}

// A 同人誌's cover photo (doujinshi-entry D18, D20): uploaded to its bucket
// once the entry is recorded, then attached with attach_doujinshi_cover.
export const COVER_BUCKET = "doujinshi_cover_image";

// A cover is 250-450 KB: the 15 s request timeout would need about 240 kbit/s
// upstream, and a timeout stops the pass at the cover, holding back every
// later write. So the upload gets a longer one of its own.
export const COVER_UPLOAD_TIMEOUT_MS = 60_000;

// A cover whose entry was refused waits in attention with it, keeping its
// photo; app.js labels it from the code.
const ENTRY_REFUSED = {
  code: "entryRefused",
  message: "its entry was refused",
  details: null,
  hint: null,
};

// A cover whose photo is gone from the device can't be uploaded.
const PHOTO_MISSING = {
  code: "photoMissing",
  message: "the photo is not on the device",
  details: null,
  hint: null,
};

// Uploads the photo's bytes to `path` with upsert off, as the signed-in owner:
// {status, body} (the body as text), or timed's {error, status: 0} when no
// answer came. A plain fetch, so the reply read is the one captured live
// (tests/deploy/fixtures/storage_duplicate.json), not a client's rewrap.
export function uploadCover(path, photo) {
  return timed(async (signal) => {
    const url = `${window.location.origin}/storage/v1/object/${COVER_BUCKET}/${path}`;
    const response = await fetch(url, {
      method: "POST",
      headers: {
        ...(await authHeaders()),
        "Content-Type": photo.type,
        "x-upsert": "false",
      },
      body: photo.bytes,
      signal,
    });
    return { status: response.status, body: await response.text() };
  }, COVER_UPLOAD_TIMEOUT_MS);
}

// What an upload's reply means for the cover: null once the object is there
// (stored now, or already: the path holds its own digest), else a replay
// result. Storage answers some refusals with HTTP 400 and the real status in
// the body's statusCode (as its duplicate), so that one is read first: 401
// and 403 are auth, 429 and 5xx (or no answer) stop, any other refusal needs
// attention. A 403 is auth even with Storage's row-level security message:
// the cover bucket's only policy condition is aal2, so signing in again cures
// it (tests/deploy/fixtures/storage_refused.json; doujinshi-photo-fixes D3).
export function uploadOutcome({ status, body, error }) {
  if (error) return failure(error, 0);
  if ((status >= 200 && status < 300) || uploadedAlready(status, body)) return null;
  let parsed = null;
  try {
    parsed = JSON.parse(body);
  } catch {
    parsed = null;
  }
  const code = Number(parsed?.statusCode ?? status) || status;
  const reason = {
    code: String(parsed?.statusCode ?? status),
    message: String(parsed?.message ?? parsed?.error ?? body ?? ""),
    details: null,
    hint: null,
  };
  if (code === 401 || code === 403) return { outcome: "auth", status: code, reason };
  if (code === 429 || code >= 500) return { outcome: "stop", status, reason };
  return { outcome: "attention", status, reason };
}

// D20: 1. the entry's 同人誌, read by its op id. No row: an entry refused (in
// attention), or gone from the device without being recorded, can't be
// recorded later, so the cover goes to attention and keeps its photo; an entry
// still queued (which replay order never leaves behind) stops the pass.
// 2. the upload, to coverPath with upsert off. 3. attach_doujinshi_cover,
// idempotent by path, so a replay writes nothing. settle then deletes the
// photo. A failure once the 同人誌 is known carries its id (同人誌_id), which
// the pass keeps on the cover's write, so the waiting photo is still drawn
// as the server row's cover (shop-doujinshi-covers D4).
async function replayCover({ payload: { entry_op_id, photo_key, mime, sha256 } }) {
  const found = await withRetry(
    timedRequest((signal) =>
      db
        .from("doujinshi_entry")
        .select("同人誌_id")
        .eq("op_id", entry_op_id)
        .abortSignal(signal),
    ),
  );
  if (found.error) return failure(found.error, found.status);
  const bookId = found.data[0]?.["同人誌_id"];
  if (bookId == null) {
    const waiting = (await all("outbox")).some((entry) => entry.op_id === entry_op_id);
    if (!waiting || (await get("attention", entry_op_id))) {
      return { outcome: "attention", reason: ENTRY_REFUSED };
    }
    return { outcome: "stop", status: null, reason: { message: "its entry is not recorded yet" } };
  }
  const photo = await get("photos", photo_key);
  if (!photo) {
    return { outcome: "attention", reason: PHOTO_MISSING };
  }
  const path = coverPath(bookId, sha256, mime);
  const refused = uploadOutcome(await uploadCover(path, { type: mime, bytes: photo.bytes }));
  if (refused) return { ...refused, 同人誌_id: bookId };
  const { error, status } = await withRetry(
    timedRequest((signal) =>
      db
        .rpc("attach_doujinshi_cover", { image_path: path, image_mime: mime, entry_op_id })
        .abortSignal(signal),
    ),
  );
  return error ? { ...failure(error, status), 同人誌_id: bookId } : DONE;
}

// A kind with no replay here stays queued and is skipped: it never holds up
// the others. Exported for the unit tests (tests/app/test_shop_edit.py).
export const REPLAY = {
  status: replayStatus,
  purchase: replayPurchase,
  add: replayAdd,
  add_status: replayAddStatus,
  add_retry: replayRpc("retry_add"),
  add_publisher: replayRpc("choose_add_publisher"),
  add_withdraw: replayRpc("withdraw_add"),
  add_make: replayRpc("make_add_from_book"),
  add_separate: replayRpc("choose_add_separate_work"),
  add_new: replayRpc("choose_add_new_work"),
  add_run: replayRpc("file_add_under_run"),
  variant_link: replayRpc("link_publisher_variant"),
  variant_create: replayRpc("create_publisher_for_variant"),
  // 「欲しい」 on an uncatalogued magazine issue (shop-magazines D10):
  // want_magazine_issue is idempotent on the issue, so a replay writes
  // nothing more; a 22023 refusal (an unknown magazine, one numbered by 通巻,
  // a code another issue holds) goes to attention.
  issue_want: replayRpc("want_magazine_issue"),
  triage: replayTriage,
  doujinshi: replayDoujinshi,
  // 「購入済みにする」 (doujinshi-entry D12): a status write with its date.
  bought: replayStatus,
  unbought: replayUnbought,
  doujinshi_cover: replayCover,
  // The card editor (shop-card-edit D6–D8).
  note: replayNote,
  rating: replayRating,
  pending_status: replayPendingStatus,
};

// Re-applies a still-queued write to a freshly fetched snapshot, given the
// transaction, the entry's payload and the entry (for its meta).
export const REAPPLY = {
  status: (t, { id, to }) => setLocalStatus(t, id, to),
  purchase: (t, { lines }) => {
    for (const line of lines ?? []) {
      if (line["個別資料_id"] != null) setLocalStatus(t, line["個別資料_id"], "purchased");
    }
  },
  triage: applyDecision,
  // No SETTLED.doujinshi: a refused entry is dismissed by the owner.
  doujinshi: applyEntry,
  bought: (t, { id, to }) => setLocalStatus(t, id, to),
  unbought: applyUnbought,
  note: (t, { id, to }) => setLocalNote(t, id, to),
  rating: (t, { doujinshi_id, to }, entry) =>
    setLocalRating(t, doujinshi_id, to, entry?.meta?.informal),
  // As a kept 新刊 decision (shop-card-edit D6).
  pending_status: applyPendingStatus,
};

// Whether the server has the add `opId` and it is no longer kept.
function addLeftKept(opId, rows) {
  return (rows.shop_add_state ?? []).some((row) => row.op_id === opId && row.state !== "kept");
}

// Whether the variant `id` is linked: absent from shop_publisher_variant,
// which lists only the unlinked (kept-add-actions D12).
function variantLinked(id, rows) {
  return !(rows.shop_publisher_variant ?? []).some((row) => row.id === id);
}

// Whether the fresh snapshot (name → rows, as the server has it) shows that
// a write needing attention took effect another way: a copy now at the
// write's target status, or an add the server has under its op id (in any
// state: a refused insert leaves no row, so a row means it got in). A
// purchase can't be
// told: the snapshot holds neither 購入 nor purchase_op, and bought copies
// leave shop_copy whoever bought them, so purchases are only dismissed.
export const SETTLED = {
  status: ({ id, to }, rows) =>
    COPY_SOURCES.some((name) =>
      (rows[name] ?? []).some((row) => row["個別資料_id"] === id && row.status === to),
    ),
  // A `purchased` 同人誌 copy leaves doujinshi_purchase_list, so 同人誌_一覧's
  // copy statuses are read as well (doujinshi-entry D12).
  bought: ({ id, to }, rows) =>
    SETTLED.status({ id, to }, rows) ||
    (rows["同人誌_一覧"] ?? []).some((row) =>
      (row["個別資料_id"] ?? []).some((copy, i) => copy === id && row.item_statuses?.[i] === to),
    ),
  // Put back to 買いたい (undo-bought D3): the copy is `want` on the server.
  unbought: ({ id }, rows) => SETTLED.bought({ id, to: "want" }, rows),
  add: (_payload, rows, opId) => (rows.shop_add_state ?? []).some((row) => row.op_id === opId),
  add_status: ({ add_op_id, status }, rows) =>
    (rows.shop_add_state ?? []).some(
      (row) => row.op_id === add_op_id && row.copy_status === status,
    ),
  add_retry: ({ add_op_id }, rows) => addLeftKept(add_op_id, rows),
  add_publisher: ({ add_op_id }, rows) => addLeftKept(add_op_id, rows),
  add_withdraw: ({ add_op_id }, rows) =>
    (rows.shop_add_state ?? []).some(
      (row) => row.op_id === add_op_id && row.state === "withdrawn",
    ),
  add_make: ({ add_op_id }, rows) =>
    (rows.shop_add_state ?? []).some((row) => row.op_id === add_op_id && row.state === "added"),
  add_separate: ({ add_op_id }, rows) => addLeftKept(add_op_id, rows),
  add_new: ({ add_op_id }, rows) => addLeftKept(add_op_id, rows),
  add_run: ({ add_op_id }, rows) => addLeftKept(add_op_id, rows),
  variant_link: ({ variant_id }, rows) => variantLinked(variant_id, rows),
  variant_create: ({ variant_id }, rows) => variantLinked(variant_id, rows),
  // A kept decision is settled when the copy is at it elsewhere (unified-app
  // D11). A dismissal never is: a copy missing from every source can't be
  // told from one that was bought, so the owner clears it.
  triage: ({ copy_id, decision }, rows) =>
    decision !== "dismiss" &&
    COPY_SOURCES.some((name) =>
      (rows[name] ?? []).some((row) => row["個別資料_id"] === copy_id && row.status === decision),
    ),
  // The card editor (shop-card-edit D6–D8): the copy's メモ, or the 同人誌's
  // 成人指定 (and no longer unchecked), is `to` on the server; a pending
  // copy's status write is settled as `status` is.
  note: ({ id, to }, rows) =>
    NOTE_SOURCES.some((name) =>
      (rows[name] ?? []).some(
        (row) => row["個別資料_id"] === id && noteValue(row.notes) === noteValue(to),
      ),
    ),
  rating: ({ doujinshi_id, to }, rows) => {
    const of = (name) => (rows[name] ?? []).filter((row) => row["同人誌_id"] === doujinshi_id);
    const found = [...of("doujinshi_purchase_list"), ...of("同人誌_一覧")];
    return (
      found.length > 0 &&
      found.every((row) => row["成人指定"] === to && row["成人指定_未確認"] !== true)
    );
  },
  pending_status: ({ copy_id, to }, rows) => SETTLED.status({ id: copy_id, to }, rows),
};

// Copies each local add's outcome from the server's row for its op id
// (shop_add_state: state queued, added or kept, with the reason): a row
// there also means the add was sent, even if its answer never came back.
function mirrorAdds(t, rows) {
  const byOp = new Map((rows.shop_add_state ?? []).map((row) => [row.op_id, row]));
  const store = t.objectStore("adds");
  const local = store.getAll();
  local.onsuccess = () => {
    for (const add of local.result) {
      const row = byOp.get(add.op_id);
      if (!row) continue;
      const next = {
        ...add,
        sent: true,
        copy_status: row.copy_status ?? add.copy_status ?? "want",
        state: row.state,
        reason: row.reason ?? null,
        detail: row.detail ?? null,
      };
      if (JSON.stringify(next) !== JSON.stringify(add)) store.put(next);
    }
  };
}

// The prefs key holding the purchases sent but not yet in the snapshot, as
// op id → outbox entry (shop-purchase-list D4).
export const SENT_PURCHASES = "sentPurchases";

// Runs inside refreshSnapshot's transaction, after the fresh rows are put:
// clears the attention items they settle, mirrors the adds' outcomes, then
// re-applies the still-queued writes, so no render sees the server's rows
// without the device's writes. The sent purchases are cleared: a pass sends
// before it fetches, so the fresh rows hold every one (shop-purchase-list
// D4).
const OVERLAY = {
  stores: ["outbox", "attention", "adds", "prefs"],
  apply(t, rows) {
    t.objectStore("prefs").delete(SENT_PURCHASES);
    mirrorAdds(t, rows);
    const attention = t.objectStore("attention");
    const refused = attention.getAll();
    refused.onsuccess = () => {
      for (const item of refused.result) {
        if (SETTLED[item.kind]?.(item.payload, rows, item.op_id)) attention.delete(item.op_id);
      }
    };
    const outbox = t.objectStore("outbox").getAll();
    outbox.onsuccess = () => {
      for (const entry of outbox.result.sort(byReplayOrder)) {
        REAPPLY[entry.kind]?.(t, entry.payload, entry);
      }
    };
  },
};

// Sets fields of the local add `opId`, inside transaction `t` (over "adds").
function updateAdd(t, opId, fields) {
  const store = t.objectStore("adds");
  const request = store.get(opId);
  request.onsuccess = () => {
    if (request.result) store.put({ ...request.result, ...fields });
  };
}

// A replayed write is done: it leaves the outbox, and an add is marked sent
// in the same transaction (never before the server accepted it). A purchase
// is kept under prefs' SENT_PURCHASES until the snapshot holds it, so the
// purchase list shows it once, 「同期待ち」, in between (shop-purchase-list
// D4). A cover's photo leaves the device with it (doujinshi-entry D20).
function settle(entry) {
  return tx(["outbox", "adds", "prefs", "photos"], "readwrite", (t) => {
    t.objectStore("outbox").delete(entry.op_id);
    if (entry.kind === "add") updateAdd(t, entry.op_id, { sent: true });
    if (entry.kind === "doujinshi_cover") t.objectStore("photos").delete(entry.payload.photo_key);
    if (entry.kind === "purchase") {
      const prefs = t.objectStore("prefs");
      const request = prefs.get(SENT_PURCHASES);
      request.onsuccess = () => {
        prefs.put({ ...request.result, [entry.op_id]: entry }, SENT_PURCHASES);
      };
    }
  });
}

// Puts a write that wasn't sent back in the outbox with `fields`, only if its
// row is still there: one dismissed meanwhile (a cover, with its entry) stays
// gone (doujinshi-photo-fixes review I1, #513).
function requeue(entry, fields) {
  return tx(["outbox"], "readwrite", (t) => {
    const outbox = t.objectStore("outbox");
    const row = outbox.get(entry.op_id);
    row.onsuccess = () => {
      if (row.result) outbox.put({ ...entry, ...fields });
    };
  });
}

// Moves a refused write to `attention`. A cart write's saved earlier status
// goes with it: the copy never went in the cart. A refused add is marked so
// in the adds list; it is held in `attention` until dismissed.
// A cover whose outbox row is gone was dismissed with its entry while it was
// being replayed: it isn't put back, and its photo goes (doujinshi-photo-fixes
// D4, #513).
function toAttention(entry, reason) {
  return tx(["outbox", "attention", "cart", "adds", "photos"], "readwrite", (t) => {
    const outbox = t.objectStore("outbox");
    if (entry.kind === "doujinshi_cover") {
      const row = outbox.get(entry.op_id);
      row.onsuccess = () => {
        if (row.result) {
          outbox.delete(entry.op_id);
          t.objectStore("attention").put(refusedItem(entry, reason));
        } else {
          t.objectStore("photos").delete(entry.payload.photo_key);
        }
      };
      return;
    }
    outbox.delete(entry.op_id);
    t.objectStore("attention").put(refusedItem(entry, reason));
    if (entry.kind === "status" && entry.payload.to === "in cart") {
      t.objectStore("cart").delete(entry.payload.id);
      t.objectStore("cart").delete(copyLineKey(entry.payload.id));
    }
    if (entry.kind === "add") updateAdd(t, entry.op_id, { state: "refused" });
  });
}

function refusedItem(entry, reason) {
  return { ...entry, reason, refused_at: new Date().toISOString() };
}

// The owner's dismissal of an attention item (app.js confirms a purchase
// first: its receipt is held only there). A dismissed add leaves the adds
// list too: the server never had it. A dismissed cover's photo is deleted,
// and a dismissed 同人誌 entry takes its cover with it, in attention or still
// queued, and the cover's photo (doujinshi-entry D20).
export async function dismissAttention(opId) {
  await tx(["attention", "adds", "outbox", "photos"], "readwrite", (t) => {
    const attention = t.objectStore("attention");
    const photos = t.objectStore("photos");
    const request = attention.get(opId);
    request.onsuccess = () => {
      const item = request.result;
      if (item?.kind === "add") t.objectStore("adds").delete(opId);
      if (item?.kind === "doujinshi_cover") photos.delete(item.payload.photo_key);
      if (item?.kind === "doujinshi") {
        const isCover = (entry) =>
          entry.kind === "doujinshi_cover" && entry.payload?.entry_op_id === opId;
        for (const name of ["attention", "outbox"]) {
          const store = t.objectStore(name);
          const covers = store.getAll();
          covers.onsuccess = () => {
            for (const cover of covers.result.filter(isCover)) {
              store.delete(cover.op_id);
              photos.delete(cover.payload.photo_key);
            }
          };
        }
      }
      attention.delete(opId);
    };
  });
  changed();
}

// The reachability probe: never navigator.onLine (research §2).
function probe() {
  return timed((signal) => db.rpc("transaction_isolation").abortSignal(signal), PROBE_TIMEOUT_MS);
}

// What a pass ends in, for app.js:
//   ok       replayed what it could, and refreshed the snapshot;
//   offline  no answer: the queue is kept;
//   auth     the session is no longer at aal2 (auth.js sent `shop:auth`);
//   refused  401/403 while still at aal2: the queue is kept; see `error`;
//   busy     another page's pass held the lock past LOCK_WAIT_MS.
async function settleAuth(status, reason) {
  return (await leftAfterAuthError(status))
    ? { state: "auth" }
    : { state: "refused", error: reason };
}

async function pass() {
  const probed = await probe();
  if (probed.error) {
    const verdict = classifyError(probed.error, probed.status);
    if (verdict === "auth") return { sent: 0, ...(await settleAuth(probed.status, probed.error)) };
    return { sent: 0, state: "offline" };
  }

  let sent = 0;
  const tried = new Set();
  for (;;) {
    // Read afresh each time, so writes queued during the pass are sent too.
    const entry = (await queued()).find((e) => !tried.has(e.op_id) && REPLAY[e.kind]);
    if (!entry) break;
    tried.add(entry.op_id);
    const result = await REPLAY[entry.kind](entry);
    // A cover's 同人誌, read before its upload failed, kept on its write
    // (shop-doujinshi-covers D4).
    const learned =
      result.同人誌_id == null ? {} : { meta: { ...entry.meta, 同人誌_id: result.同人誌_id } };
    if (result.outcome === "done" || result.outcome === "replayed") {
      await settle(entry);
      sent += 1;
      changed();
      continue;
    }
    if (result.outcome === "attention") {
      await toAttention({ ...entry, ...learned }, result.reason);
      changed();
      continue;
    }
    // stop, auth, or 40001 past its retries: keep it, and keep the order.
    await requeue(entry, {
      attempts: entry.attempts + 1,
      last_error: result.reason.message,
      ...learned,
    });
    if (result.outcome === "auth") return { sent, ...(await settleAuth(result.status, result.reason)) };
    if (result.outcome === "stop") return { sent, state: "offline" };
    break; // retry: the network answers, so the snapshot still refreshes
  }

  try {
    await refreshSnapshot(OVERLAY);
  } catch (error) {
    const verdict = classifyError(error, error?.status);
    if (verdict === "stop") return { sent, state: "offline" };
    if (verdict === "auth") return { sent, ...(await settleAuth(error.status, error)) };
    throw error;
  }
  changed(); // the overlay may have cleared attention items
  return { sent, state: "ok" };
}

async function withCount(result) {
  return { ...result, left: (await all("outbox")).length };
}

// One pass at a time across tabs (Web Locks). A pass that finds another
// page's pass holding the lock waits for it to end, then runs: one skipped
// was never retried, so a write queued meanwhile waited for the next trigger,
// and a page launched as another closed showed its empty cache (#314). The
// wait is bounded, so a lock never let go ends the call "busy" rather than
// holding up every later sync in this page; once granted, a pass runs to its
// end.
const LOCK_WAIT_MS = 30_000;

async function lockedPass() {
  if (!navigator.locks?.request) return pass();
  const signal = AbortSignal.timeout(LOCK_WAIT_MS);
  // The signal reads aborted LOCK_WAIT_MS after it was made, held or not: only
  // a wait that never got the lock timed out, never a long pass that then
  // failed (#391).
  let held = false;
  try {
    return await navigator.locks.request("shop-sync", { signal }, () => {
      held = true;
      return pass();
    });
  } catch (error) {
    // WebKit rejects with the signal's reason; an engine that rejects with a
    // fresh AbortError or TimeoutError has timed out all the same (#391).
    const timedOut =
      error === signal.reason || ["AbortError", "TimeoutError"].includes(error?.name);
    if (!held && signal.aborted && timedOut) return { sent: 0, state: "busy" };
    throw error;
  }
}

// One pass at a time in this page (the module-level fallback): a call made
// while a pass runs gets the next pass, which starts once this one ends, so a
// write queued meanwhile is never left for a later trigger. Calls made during
// one pass share that next pass. Resolves with {sent, left, state} (and
// `error` when refused).
let current = null;
let next = null;

export function syncNow() {
  if (!current) {
    current = lockedPass()
      .then(withCount)
      .finally(() => {
        current = null;
      });
    return current;
  }
  next ??= current
    .catch(() => {})
    .then(() => {
      next = null;
      return syncNow();
    });
  return next;
}

// 「買いたいに戻す」 on a copy whose 「購入済みにする」 write is still in the
// outbox (undo-bought D5): with the sync lock free, the write is deleted and
// the copy given back the status it was marked from, in one transaction, and
// nothing is sent; true then. With the lock held (a pass under way may be
// sending it), no such write, or no Web Locks, false: the caller queues
// `unbought`, which the outbox sends after the `bought` write. The lock is
// held across the read and the delete, so no pass reads the entry meanwhile.
export async function dropWaitingBought(id) {
  if (!navigator.locks?.request) return false;
  const isMark = (entry) => entry.kind === "bought" && entry.payload?.id === id;
  if (!(await all("outbox")).some(isMark)) return false;
  const dropped = await navigator.locks.request("shop-sync", { ifAvailable: true }, async (lock) => {
    if (!lock) return false;
    let found = false;
    await tx(["outbox", "snapshot"], "readwrite", (t) => {
      const outbox = t.objectStore("outbox");
      const request = outbox.getAll();
      request.onsuccess = () => {
        const entry = request.result.filter(isMark).sort(byReplayOrder).at(-1);
        if (!entry) return;
        found = true;
        outbox.delete(entry.op_id);
        setLocalStatus(t, id, entry.payload.from);
      };
    });
    return found;
  });
  if (dropped) changed();
  return dropped;
}

// Writes and adds still on the device. A cover photo waiting to upload is a
// write (kind doujinshi_cover), so it counts with them (doujinshi-entry D20).
export async function pendingCount() {
  const entries = await all("outbox");
  const adds = entries.filter((entry) => entry.kind === "add").length;
  return { writes: entries.length - adds, adds };
}

// Writes refused for a reason a retry can't fix, oldest first:
// {op_id, kind, payload, created_at, reason, refused_at}.
export async function attentionList() {
  return (await all("attention")).map(inNewShape).sort(byReplayOrder);
}

// The purchases waiting to be sent, in replay order.
export async function pendingPurchases() {
  return (await queued()).filter((entry) => entry.kind === "purchase");
}
