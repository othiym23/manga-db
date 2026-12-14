// Adds: volumes no list knows, which the owner wants tracked (spec
// client/shopping-pwa: Adds wait on the device until the app is online;
// design D3, D9). An add is saved in the `adds` store and queued in the
// outbox as kind `add` in one transaction, then sent; it is marked sent only
// once the server has it (sync.js), and its outcome is mirrored from
// shop_add_state on each refresh. Nothing here deletes an add: a refused one
// waits in `attention` until the owner dismisses it.
//
// A local add is {op_id, isbn, title, note, created_at, sent, state, reason,
// detail}: state "queued" until the server's row says otherwise ("added",
// "kept"), or "refused" when the API refused it. scan.js reads `isbn` and
// `state` to tell an ISBN waiting to be added.
import { snapshot } from "./cache.js";
import { applyLabels } from "./i18n.js";
import { all } from "./idb.js";
import { ISBN_CODE, normalizeIsbn } from "./isbn.js";
import { enqueue, syncNow } from "./sync.js";

// An add the form can't save, with the label key saying why.
export class AddError extends Error {
  constructor(key) {
    super(key);
    this.name = "AddError";
    this.key = key;
  }
}

const blankToNull = (value) => {
  const text = String(value ?? "").trim();
  return text === "" ? null : text;
};

// Saves an add with an ISBN (any form isbn_normalize takes), a title, or
// both, and an optional note; then sends at once with `send` (app.js passes
// its sync, which also redraws). Resolves with the op id once the add is on
// the device; the send runs on. Throws AddError for an invalid ISBN or when
// neither ISBN nor title is given.
export async function saveAdd({ isbn, title, note }, send = syncNow) {
  const typed = blankToNull(isbn);
  const code = typed === null ? null : normalizeIsbn(typed);
  if (typed !== null && !(code && ISBN_CODE.test(code))) throw new AddError("invalidIsbn");
  const payload = { isbn: code, title: blankToNull(title), note: blankToNull(note) };
  if (payload.isbn === null && payload.title === null) throw new AddError("addNeedsIsbnOrTitle");
  const opId = await enqueue("add", payload, (t, entry) => {
    t.objectStore("adds").put({
      op_id: entry.op_id,
      ...payload,
      created_at: entry.created_at,
      sent: false,
      state: "queued",
      reason: null,
      detail: null,
    });
  });
  send();
  return opId;
}

const newestFirst = (a, b) =>
  Date.parse(b.created_at) - Date.parse(a.created_at) ||
  (a.op_id < b.op_id ? -1 : a.op_id > b.op_id ? 1 : 0);

// Every add the device knows, newest first: the snapshot's shop_add_state
// rows (the server's word, adds made elsewhere and at checkout included), and
// the local adds the snapshot doesn't have yet. Each is {op_id, isbn, title,
// note, created_at, state, reason, detail}, with state "unsent" for a local
// add not yet sent and "refused" for one the API refused.
export async function knownAdds() {
  const [local, server] = await Promise.all([all("adds"), snapshot("shop_add_state")]);
  const byOp = new Map(
    server.map((row) => [
      row.op_id,
      {
        op_id: row.op_id,
        isbn: row.isbn ?? null,
        title: row.title ?? null,
        note: row.note ?? null,
        created_at: row.created_at,
        state: row.state,
        reason: row.reason ?? null,
        detail: row.detail ?? null,
      },
    ]),
  );
  for (const add of local) {
    if (byOp.has(add.op_id)) continue;
    const state = add.state === "refused" ? "refused" : add.sent ? add.state : "unsent";
    byOp.set(add.op_id, {
      op_id: add.op_id,
      isbn: add.isbn,
      title: add.title,
      note: add.note,
      created_at: add.created_at,
      state,
      reason: add.reason ?? null,
      detail: add.detail ?? null,
    });
  }
  return [...byOp.values()].sort(newestFirst);
}

function line(className, text, key) {
  const p = document.createElement("p");
  p.className = className;
  if (key) p.dataset.i18n = key;
  else p.textContent = text;
  return p;
}

// One <li> per add: data-op-id, data-isbn, data-state and data-reason; the
// ISBN and title, the note, the state and, for a kept add, its reason and
// detail. No button: a kept add is not withdrawn here (Gate 2, decision 3).
export function renderAdds(adds) {
  return adds.map((add) => {
    const li = document.createElement("li");
    li.dataset.opId = add.op_id;
    li.dataset.state = add.state;
    if (add.isbn) li.dataset.isbn = add.isbn;
    if (add.reason) li.dataset.reason = add.reason;
    if (add.isbn) li.append(line("isbn", add.isbn));
    if (add.title) li.append(line("title", add.title));
    if (add.note) li.append(line("note", add.note));
    li.append(line("state", null, `addState.${add.state}`));
    if (add.reason) li.append(line("reason", null, `reason.${add.reason}`));
    if (add.detail) li.append(line("detail", add.detail));
    applyLabels(li);
    return li;
  });
}
