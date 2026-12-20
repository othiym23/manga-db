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
// "kept", "withdrawn"), or "refused" when the API refused it. scan.js reads `isbn` and
// `state` to tell an ISBN waiting to be added.
import { snapshot } from "./cache.js";
import { applyLabels, t } from "./i18n.js";
import { all } from "./idb.js";
import { ISBN_CODE, isbn10, normalizeIsbn } from "./isbn.js";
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
  group.setAttribute("role", "group");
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

// The owner's actions on a kept add (design D12): each queued as its kind,
// with `label` naming the add for the attention list if the server refuses.
// Nothing changes on the device but the queue: knownAdds reads the queued
// entry and shows the action waiting, until the server's row replaces it.
async function queueAction(kind, payload, label, send) {
  await enqueue(kind, payload, () => {}, { label });
  send();
}

export const retryAdd = (addOpId, label, send = syncNow) =>
  queueAction("add_retry", { add_op_id: addOpId }, label, send);

export const chooseAddPublisher = (addOpId, publisherId, label, send = syncNow) =>
  queueAction("add_publisher", { add_op_id: addOpId, 出版社_id: publisherId }, label, send);

export const withdrawAdd = (addOpId, label, send = syncNow) =>
  queueAction("add_withdraw", { add_op_id: addOpId }, label, send);

// The outbox kind of each action, and the action an add shows while one waits.
const ACTIONS = { add_retry: "retry", add_publisher: "publisher", add_withdraw: "withdraw" };

// Whether a kept add waits on the owner (spec: Kept adds ask for the owner):
// kept, for a reason other than already_tracked, and no action of theirs
// waiting to be sent.
export function needsOwner(add) {
  return add.state === "kept" && add.reason !== "already_tracked" && !add.action;
}

// Every add the device knows, those waiting on the owner first, then the
// rest, each group newest first: the snapshot's shop_add_state
// rows (the server's word, adds made elsewhere and at checkout included), and
// the local adds the snapshot doesn't have yet. Each is {op_id, isbn, title,
// note, copy_status, bought, created_at, state, reason, detail, next_retry_at,
// publishers, found, action}, with state "unsent" for a local add not yet sent
// and "refused" for one the API refused; `publishers` is [{出版社_id,
// native_name}] or null, `found` the record the worker read for a kept add
// ({title, creators, 出版者}; shop-adds-polish D1) or null, and `action` the
// owner's queued action, or null.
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
        next_retry_at: row.next_retry_at ?? null,
        publishers: row.publishers ?? null,
        found: row.found ?? null,
        action: null,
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
      next_retry_at: null,
      publishers: null,
      found: null,
      action: null,
    });
  }
  // A status set on the device and not yet sent shows, the latest winning;
  // so does an action not yet sent (D12).
  const pending = [...outbox].sort((a, b) =>
    a.created_at < b.created_at ? -1 : a.created_at > b.created_at ? 1 : 0,
  );
  for (const entry of pending) {
    const add = byOp.get(entry.payload?.add_op_id);
    if (!add) continue;
    if (entry.kind === "add_status") add.copy_status = entry.payload.status;
    else if (ACTIONS[entry.kind]) add.action = ACTIONS[entry.kind];
  }
  return [...byOp.values()].sort(
    (a, b) => Number(needsOwner(b)) - Number(needsOwner(a)) || newestFirst(a, b),
  );
}

// A button labelled by key `key`, or with the text `text` (a 出版社 name).
function button(className, key, text) {
  const el = document.createElement("button");
  el.type = "button";
  el.className = className;
  if (key) el.dataset.i18n = key;
  else el.textContent = text;
  return el;
}

// The date `M/D` of an instant, on the device's clock (D11: the owner travels;
// the date is what they read).
const monthDay = (date) => `${date.getMonth() + 1}/${date.getDate()}`;

// What a kept add waiting on the owner offers (D11): when a not_found add is
// next looked up; the 出版社 to choose among, when it names several, in a
// .choices row of their own; then an .actions row with 再照会, unless it is
// title_only, and 取り下げる, unless it was bought. Only the choices are drawn
// primary (shop-adds-polish D5).
function ownerNodes(add, now) {
  const nodes = [];
  if (add.reason === "not_found") {
    const next = add.next_retry_at ? new Date(add.next_retry_at) : null;
    nodes.push(
      next && next > now
        ? line("next", t("nextLookup").replace("{date}", monthDay(next)))
        : line("next", null, "lookupSoon"),
    );
  }
  const publishers = add.publishers ?? [];
  if (publishers.length >= 2) {
    nodes.push(line("choose", null, "choosePublisher"));
    const choices = document.createElement("div");
    choices.className = "choices";
    for (const publisher of publishers) {
      const el = button("publisher primary", null, publisher.native_name);
      el.dataset.publisherId = String(publisher["出版社_id"]);
      choices.append(el);
    }
    nodes.push(choices);
  }
  const actions = document.createElement("div");
  actions.className = "actions";
  if (add.reason !== "title_only") actions.append(button("retry", "retryAdd"));
  if (!add.bought) actions.append(button("withdraw", "withdrawAdd"));
  if (actions.childElementCount > 0) nodes.push(actions);
  return nodes;
}

function line(className, text, key) {
  const p = document.createElement("p");
  p.className = className;
  if (key) p.dataset.i18n = key;
  else p.textContent = text;
  return p;
}

// What the worker's record said (shop-adds-polish D3): its title, its
// creators joined with 「、」 and its 出版者 as printed, as muted lines under
// the owner's own ISBN, title and note, beside the add's cover box. A record title that repeats the
// owner's `title`, after NFKC and white-space folding, is left out (owner's
// answer 5: no duplication).
const sameText = (a, b) => {
  const fold = (text) => (text ?? "").normalize("NFKC").replace(/\s+/g, " ").trim();
  return fold(a) !== "" && fold(a) === fold(b);
};

// The add's cover (shop-adds-polish D13; spec: An add's cover, when shown, is
// never stored): a fixed 52 × 74 box, always drawn so the card's layout never
// depends on the image, holding an <img> from Amazon's host by the ISBN-10,
// set only while online and only for a 978 ISBN. The host answers a book it
// has no image for with a 1 × 1 GIF (checked live, 2026-12-20), so that, or a
// failed load, hides the image and leaves the box empty. The service worker
// ignores cross-origin requests and the precache never names the host, so the
// app stores no cover; the browser's own HTTP cache is not the app's. The 会計
// board's ISBN-only lines use it too (receipt-details D27).
const COVER_HOST = "https://images-na.ssl-images-amazon.com";

export function coverNode(isbn) {
  const box = document.createElement("div");
  box.className = "cover";
  const code = isbn10(isbn);
  if (!code || !navigator.onLine) return box;
  const img = document.createElement("img");
  img.alt = "";
  img.setAttribute("loading", "lazy");
  img.setAttribute("decoding", "async");
  img.setAttribute("referrerpolicy", "no-referrer");
  img.addEventListener("load", () => {
    if (img.naturalWidth <= 1) img.hidden = true;
  });
  img.addEventListener("error", () => {
    img.hidden = true;
  });
  img.src = `${COVER_HOST}/images/P/${code}.09.LZZZZZZZ.jpg`;
  box.append(img);
  return box;
}

function foundNode(found, title, isbn) {
  const block = document.createElement("div");
  block.className = "found";
  block.append(coverNode(isbn));
  if (found.title && !sameText(found.title, title)) {
    block.append(line("found-title", found.title));
  }
  const creators = found.creators ?? [];
  if (creators.length > 0) block.append(line("found-creators", creators.join("、")));
  if (found["出版者"]) block.append(line("found-publisher", found["出版者"]));
  return block;
}

// One <li> per add: data-op-id, data-isbn, data-state and data-reason; the
// ISBN and title, the note, the record the worker read, the state and, for a
// kept add, its reason and detail, the detail left out when the add names
// several 出版社, whose buttons already say so (shop-adds-polish D4). An add
// not bought and unsent, queued or kept also shows its status choice
// (data-copy-status); app.js sends a press. A kept add waiting on the
// owner then shows what it offers (ownerNodes), judged against `now`. An add
// with the owner's action queued has data-action, reads 送信待ち and offers
// nothing until the server answers.
export function renderAdds(adds, now = new Date()) {
  return adds.map((add) => {
    const li = document.createElement("li");
    li.dataset.opId = add.op_id;
    li.dataset.state = add.state;
    if (add.action) li.dataset.action = add.action;
    const open = !add.bought && !add.action && ["unsent", "queued", "kept"].includes(add.state);
    if (open) li.dataset.copyStatus = add.copy_status;
    if (add.isbn) li.dataset.isbn = add.isbn;
    if (add.reason) li.dataset.reason = add.reason;
    if (add.isbn) li.append(line("isbn", add.isbn));
    if (add.title) li.append(line("title", add.title));
    if (add.note) li.append(line("note", add.note));
    if (add.found) li.append(foundNode(add.found, add.title, add.isbn));
    li.append(line("state", null, add.action ? "addState.unsent" : `addState.${add.state}`));
    if (add.reason) li.append(line("reason", null, `reason.${add.reason}`));
    const several = (add.publishers ?? []).length >= 2;
    if (add.detail && !several) li.append(line("detail", add.detail));
    if (open) li.append(statusChoice(add.copy_status));
    if (needsOwner(add)) li.append(...ownerNodes(add, now));
    applyLabels(li);
    return li;
  });
}
