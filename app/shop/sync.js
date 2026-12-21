// The outbox: writes queued on the device and replayed in order when the API
// answers (spec client/shopping-pwa: Offline write queue; design D5, D9).
// Each entry is {op_id, kind, payload, created_at, attempts, last_error}; it
// leaves the outbox only after its own success, or for `attention` when the
// API refuses it for a reason a retry can't fix. Nothing here ever clears the
// outbox or `attention` wholesale, so sign-out and reloads keep them.
import { db, leftAfterAuthError, REQUEST_TIMEOUT_MS, timed } from "./auth.js";
import { refreshSnapshot } from "./cache.js";
import { all, put, tx } from "./idb.js";
import { translateQueuedPurchase } from "./receipt.js";

const MAX_RETRIES = 3; // ADR-007: clients retry SQLSTATE 40001
const PROBE_TIMEOUT_MS = 5000;

// The snapshot sources holding copies by 個別資料_id, whose status a queued
// write changes locally: books, and wanted 同人誌.
export const COPY_SOURCES = ["shop_copy", "doujinshi_purchase_list"];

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
//             under this op id (D4), so the write is done;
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
    if (text.includes("purchase_op_pkey")) return "replayed";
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
const waitingStatus = new WeakMap();

// Sets a copy's status in the snapshot, inside transaction `t` (which must
// include "snapshot"). Calls made while a source's read is outstanding join
// that read's one put: each call reading and putting on its own would let
// the last put overwrite the others' changes (two copies bought together).
export function setLocalStatus(t, id, status) {
  if (!waitingStatus.has(t)) waitingStatus.set(t, new Map());
  const waiting = waitingStatus.get(t);
  const store = t.objectStore("snapshot");
  for (const name of COPY_SOURCES) {
    if (waiting.has(name)) {
      waiting.get(name).push({ id, status });
      continue;
    }
    const changes = [{ id, status }];
    waiting.set(name, changes);
    const request = store.get(name);
    request.onsuccess = () => {
      waiting.delete(name);
      const entry = request.result;
      if (!entry) return;
      let changed = false;
      for (const change of changes) {
        for (const row of entry.rows) {
          if (row["個別資料_id"] === change.id && row.status !== change.status) {
            row.status = change.status;
            changed = true;
          }
        }
      }
      if (changed) store.put(entry, name);
    };
  }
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

// Queues a write and applies it locally, in one transaction: applyLocal(t,
// entry) gets the transaction over the outbox, snapshot, cart and adds
// stores, and the queued entry (its op id included). For a purchase, the op
// id is record_purchase's op_id; for an add, shop_add's. `meta`, when given,
// is kept on the entry for display only and never sent. Returns the op id.
export async function enqueue(kind, payload, applyLocal = () => {}, meta = undefined) {
  const entry = {
    op_id: crypto.randomUUID(),
    kind,
    payload,
    created_at: nextCreatedAt(),
    attempts: 0,
    last_error: null,
    ...(meta === undefined ? {} : { meta }),
  };
  await tx(["outbox", "snapshot", "cart", "adds"], "readwrite", (t) => {
    t.objectStore("outbox").add(entry);
    applyLocal(t, entry);
  });
  changed();
  return entry.op_id;
}

const timedRequest = (build) => () => timed(build, REQUEST_TIMEOUT_MS);

// Replays -------------------------------------------------------------------
//
// Each returns {outcome: "done"} or {outcome: a classifyError class, status,
// reason}. A reason is {code, message, details} for a refusal (details, the
// error's DETAIL, names a purchase's refused line: shop-magazines D11), or
// {from, to, actual} for a cart write whose copy changed elsewhere.

const DONE = { outcome: "done" };

function failure(error, status) {
  return {
    outcome: classifyError(error, status),
    status,
    reason: {
      code: error?.code ?? null,
      message: String(error?.message ?? error),
      details: error?.details ?? null,
    },
  };
}

// D5: compare-and-set. Zero rows back means the copy is no longer `from`: if
// it is already `to`, an earlier send got through (a replay); otherwise the
// copy changed elsewhere, and the write needs attention.
async function replayStatus({ payload: { id, from, to } }) {
  const { data, error, status } = await withRetry(
    timedRequest((signal) =>
      db
        .from("個別資料")
        .update({ status: to })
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

// A kind with no replay here stays queued and is skipped: it never holds up
// the others.
const REPLAY = {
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
};

// Re-applies a still-queued write to a freshly fetched snapshot.
const REAPPLY = {
  status: (t, { id, to }) => setLocalStatus(t, id, to),
  purchase: (t, { lines }) => {
    for (const line of lines ?? []) {
      if (line["個別資料_id"] != null) setLocalStatus(t, line["個別資料_id"], "purchased");
    }
  },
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
const SETTLED = {
  status: ({ id, to }, rows) =>
    COPY_SOURCES.some((name) =>
      (rows[name] ?? []).some((row) => row["個別資料_id"] === id && row.status === to),
    ),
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
        REAPPLY[entry.kind]?.(t, entry.payload);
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
// D4).
function settle(entry) {
  return tx(["outbox", "adds", "prefs"], "readwrite", (t) => {
    t.objectStore("outbox").delete(entry.op_id);
    if (entry.kind === "add") updateAdd(t, entry.op_id, { sent: true });
    if (entry.kind === "purchase") {
      const prefs = t.objectStore("prefs");
      const request = prefs.get(SENT_PURCHASES);
      request.onsuccess = () => {
        prefs.put({ ...request.result, [entry.op_id]: entry }, SENT_PURCHASES);
      };
    }
  });
}

// Moves a refused write to `attention`. A cart write's saved earlier status
// goes with it: the copy never went in the cart. A refused add is marked so
// in the adds list; it is held in `attention` until dismissed.
function toAttention(entry, reason) {
  return tx(["outbox", "attention", "cart", "adds"], "readwrite", (t) => {
    t.objectStore("outbox").delete(entry.op_id);
    t.objectStore("attention").put({ ...entry, reason, refused_at: new Date().toISOString() });
    if (entry.kind === "status" && entry.payload.to === "in cart") {
      t.objectStore("cart").delete(entry.payload.id);
      t.objectStore("cart").delete(copyLineKey(entry.payload.id));
    }
    if (entry.kind === "add") updateAdd(t, entry.op_id, { state: "refused" });
  });
}

// The owner's dismissal of an attention item (app.js confirms a purchase
// first: its receipt is held only there). A dismissed add leaves the adds
// list too: the server never had it.
export async function dismissAttention(opId) {
  await tx(["attention", "adds"], "readwrite", (t) => {
    const attention = t.objectStore("attention");
    const request = attention.get(opId);
    request.onsuccess = () => {
      if (request.result?.kind === "add") t.objectStore("adds").delete(opId);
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
    if (result.outcome === "done" || result.outcome === "replayed") {
      await settle(entry);
      sent += 1;
      changed();
      continue;
    }
    if (result.outcome === "attention") {
      await toAttention(entry, result.reason);
      changed();
      continue;
    }
    // stop, auth, or 40001 past its retries: keep it, and keep the order.
    await put("outbox", {
      ...entry,
      attempts: entry.attempts + 1,
      last_error: result.reason.message,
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
  try {
    return await navigator.locks.request("shop-sync", { signal }, pass);
  } catch (error) {
    if (signal.aborted && error === signal.reason) return { sent: 0, state: "busy" };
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

// Writes and adds still on the device.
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
