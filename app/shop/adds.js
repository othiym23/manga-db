// Adds: volumes no list knows, which the owner wants tracked (spec
// client/shopping-pwa: Adds wait on the device until the app is online;
// design D3, D9). An add is saved in the `adds` store and queued in the
// outbox as kind `add` in one transaction, then sent; it is marked sent only
// once the server has it (sync.js), and its outcome is mirrored from
// shop_add_state on each refresh. Nothing here deletes an add: a refused one
// waits in `attention` until the owner dismisses it.
//
// A local add is {op_id, isbn, title, note, copy_status, created_at, sent,
// state, reason, detail}: state "queued" until the server's row says otherwise ("added",
// "kept"), or "refused" when the API refused it. scan.js reads `isbn` and
// `state` to tell an ISBN waiting to be added.
import { snapshot } from "./cache.js";
import { applyLabels } from "./i18n.js";
import { all } from "./idb.js";
import { ISBN_CODE, normalizeIsbn } from "./isbn.js";
import { enqueue, syncNow } from "./sync.js";

// The statuses an add can give its copy (spec: Default is want), in the order
// the choice shows them.
export const ADD_STATUSES = ["want", "queued", "research"];

// The choice of status: one button per status, `selected` pressed; a click
// presses that one and unpresses the others. app.js and scan.js put it
// before 「追加」; renderAdds puts one in each add that can still change.
export function statusChoice(selected = "want") {
  const group = document.createElement("div");
  group.className = "add-status";
  group.setAttribute("role", "radiogroup");
  group.dataset.i18nLabel = "addStatus";
  const buttons = ADD_STATUSES.map((status) => {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.status = status;
    button.dataset.i18n = `status.${status}`;
    button.setAttribute("aria-pressed", String(status === selected));
    return button;
  });
  group.append(...buttons);
  group.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-status]");
    if (!button) return;
    for (const other of buttons) other.setAttribute("aria-pressed", String(other === button));
  });
  applyLabels(group);
  return group;
}

// The status the group has pressed.
export function chosenStatus(group) {
  return group.querySelector('button[aria-pressed="true"]')?.dataset.status ?? "want";
}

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
export async function saveAdd({ isbn, title, note, copy_status = "want" }, send = syncNow) {
  const typed = blankToNull(isbn);
  const code = typed === null ? null : normalizeIsbn(typed);
  if (typed !== null && !(code && ISBN_CODE.test(code))) throw new AddError("invalidIsbn");
  const payload = { isbn: code, title: blankToNull(title), note: blankToNull(note), copy_status };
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

// Sets the status of the add `addOpId`, sent as `add_status` (set_add_status):
// on the device at once, if it has the add; `label` names it for the
// attention list if the server refuses.
export async function setAddStatus(addOpId, status, label, send = syncNow) {
  await enqueue(
    "add_status",
    { add_op_id: addOpId, status },
    (t) => {
      const store = t.objectStore("adds");
      const request = store.get(addOpId);
      request.onsuccess = () => {
        if (request.result) store.put({ ...request.result, copy_status: status });
      };
    },
    { label },
  );
  send();
}

// Every add the device knows, newest first: the snapshot's shop_add_state
// rows (the server's word, adds made elsewhere and at checkout included), and
// the local adds the snapshot doesn't have yet. Each is {op_id, isbn, title,
// note, copy_status, bought, created_at, state, reason, detail}, with state "unsent" for a local
// add not yet sent and "refused" for one the API refused.
export async function knownAdds() {
  const [local, server, outbox] = await Promise.all([
    all("adds"),
    snapshot("shop_add_state"),
    all("outbox"),
  ]);
  const byOp = new Map(
    server.map((row) => [
      row.op_id,
      {
        op_id: row.op_id,
        isbn: row.isbn ?? null,
        title: row.title ?? null,
        note: row.note ?? null,
        copy_status: row.copy_status ?? "want",
        bought: row["購入_id"] != null,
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
      copy_status: add.copy_status ?? "want",
      bought: false,
      created_at: add.created_at,
      state,
      reason: add.reason ?? null,
      detail: add.detail ?? null,
    });
  }
  // A status set on the device and not yet sent shows; the latest wins.
  const pending = outbox
    .filter((entry) => entry.kind === "add_status")
    .sort((a, b) => (a.created_at < b.created_at ? -1 : a.created_at > b.created_at ? 1 : 0));
  for (const entry of pending) {
    const add = byOp.get(entry.payload.add_op_id);
    if (add) add.copy_status = entry.payload.status;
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
// detail. An add not bought and unsent, queued or kept also shows its status
// choice (data-copy-status); app.js sends a press. No withdraw button yet.
export function renderAdds(adds) {
  return adds.map((add) => {
    const li = document.createElement("li");
    li.dataset.opId = add.op_id;
    li.dataset.state = add.state;
    const open = !add.bought && ["unsent", "queued", "kept"].includes(add.state);
    if (open) li.dataset.copyStatus = add.copy_status;
    if (add.isbn) li.dataset.isbn = add.isbn;
    if (add.reason) li.dataset.reason = add.reason;
    if (add.isbn) li.append(line("isbn", add.isbn));
    if (add.title) li.append(line("title", add.title));
    if (add.note) li.append(line("note", add.note));
    li.append(line("state", null, `addState.${add.state}`));
    if (add.reason) li.append(line("reason", null, `reason.${add.reason}`));
    if (add.detail) li.append(line("detail", add.detail));
    if (open) li.append(statusChoice(add.copy_status));
    applyLabels(li);
    return li;
  });
}
