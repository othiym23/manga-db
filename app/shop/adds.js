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
import { amazonImg } from "./cover.js";
import { applyLabels, t } from "./i18n.js";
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
  // The presets' segmented control (shop-scan-verdict D5).
  group.className = "add-status segmented";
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

// kept-add-actions D12: the five owner functions, each its own outbox kind,
// the payload their arguments. `volume` is sent NFKC-normalized and trimmed;
// a run's empty 巻次 as null, never '' (file_add_under_run refuses a blank).
export const makeFromBook = (addOpId, workId, volume, publisherId, label, send = syncNow) =>
  queueAction(
    "add_make",
    {
      add_op_id: addOpId,
      著作_id: workId,
      巻次: normalizeVolume(volume),
      出版社_id: publisherId,
    },
    label,
    send,
  );

export const chooseSeparateWork = (addOpId, label, send = syncNow) =>
  queueAction("add_separate", { add_op_id: addOpId }, label, send);

// kept-add-new-work D5: a new 著作 the owner names, queued as `add_new`
// (choose_add_new_work); the title trimmed only, so it keeps the record's
// widths as a worker-made 著作 does; the 巻次 as normalizeVolume gives it.
export const chooseNewWork = (addOpId, title, volume, label, send = syncNow) =>
  queueAction(
    "add_new",
    {
      add_op_id: addOpId,
      title: String(title ?? "").trim(),
      巻次: normalizeVolume(volume),
    },
    label,
    send,
  );

export const fileUnderRun = (addOpId, workId, editionType, volume, label, send = syncNow) =>
  queueAction(
    "add_run",
    {
      add_op_id: addOpId,
      著作_id: workId,
      edition_type: editionType,
      巻次: normalizeVolume(volume) || null,
    },
    label,
    send,
  );

export const linkVariant = (variantId, publisherId, label, send = syncNow) =>
  queueAction("variant_link", { variant_id: variantId, 出版社_id: publisherId }, label, send);

export const createPublisherForVariant = (variantId, nativeName, englishName, label, send = syncNow) =>
  queueAction(
    "variant_create",
    {
      variant_id: variantId,
      native_name: String(nativeName ?? "").trim(),
      english_name: String(englishName ?? "").trim(),
    },
    label,
    send,
  );

// The outbox kind of each action, and the action an add shows while one waits.
const ACTIONS = {
  add_retry: "retry",
  add_publisher: "publisher",
  add_withdraw: "withdraw",
  add_make: "make",
  add_separate: "separate",
  add_new: "new",
  add_run: "run",
};

// The outbox kinds acting on a 出版社 variant: one waiting marks the variant,
// and every add naming it, as waiting (D12).
const VARIANT_KINDS = new Set(["variant_link", "variant_create"]);

// Whether a kept add waits on the owner (spec: Kept adds ask for the owner):
// kept, for a reason other than already_tracked, and no action of theirs
// waiting to be sent.
export function needsOwner(add) {
  return add.state === "kept" && add.reason !== "already_tracked" && !add.action;
}

// A settled add stays in 追加した資料 this many days (owner, Gate 1).
export const SETTLED_DAYS = 7;

// Whether an add has settled: added, withdrawn, or kept as already tracked
// (登録済み; owner, Gate 3), so it asks nothing of the owner.
const isSettled = (add) =>
  add.state === "added" ||
  add.state === "withdrawn" ||
  (add.state === "kept" && add.reason === "already_tracked");

// Which section of 新刊 lists an add (triage-layout D3): "check" (要確認)
// when it waits on the owner; "adds" (追加した資料) while it is open, has a
// warning, or settled less than SETTLED_DAYS ago, counted from settled_at
// (an old snapshot without it keeps the add listed); else null.
export function addSection(add, now = new Date()) {
  if (needsOwner(add)) return "check";
  if ((add.warnings ?? []).length > 0 || !isSettled(add) || !add.settled_at) return "adds";
  return now - Date.parse(add.settled_at) < SETTLED_DAYS * 86400000 ? "adds" : null;
}

// Whether a kept add names the variant `id` (any reason: a `work unconfirmed`
// add names one too, preflight F24).
const keptNaming = (adds, id) => adds.some((add) => add.state === "kept" && add.variant?.id === id);

// The unlinked variants the list above the adds shows (D12, preflight F24):
// all but those a kept add offering `link` names, which its card shows.
export function listedVariants(adds, variants) {
  return variants.filter(
    (variant) =>
      !adds.some(
        (add) =>
          add.state === "kept" &&
          (add.offers ?? []).includes("link") &&
          add.variant?.id === variant.id,
      ),
  );
}

// What waits on the owner (spec: Kept adds ask for the owner; Unlinked 出版社
// names ask for the owner): the kept adds needsOwner counts, plus the
// unlinked variants no kept add names and no queued write of theirs acts on.
// A warning on an added add is not counted (D17).
export function ownerCount(adds, variants) {
  return (
    adds.filter(needsOwner).length +
    variants.filter((variant) => !variant.waiting && !keptNaming(adds, variant.id)).length
  );
}

// The unlinked variants (shop_publisher_variant), each with `waiting` when a
// variant_* write for it is still queued, by name.
export async function knownVariants() {
  const [rows, outbox] = await Promise.all([snapshot("shop_publisher_variant"), all("outbox")]);
  const waiting = new Set(
    outbox.filter((entry) => VARIANT_KINDS.has(entry.kind)).map((e) => e.payload?.variant_id),
  );
  return rows
    .map((row) => ({ ...row, waiting: waiting.has(row.id) }))
    .sort((a, b) => a.name.localeCompare(b.name, "ja") || a.id - b.id);
}

// The 巻次 as sent: NFKC, trimmed (D7 step 2), and a bare number written
// with 第, 巻, brackets or leading zeros reduced to the number, as the
// worker's bare_volume does ("02", "第２巻", "(2)", "第 2 巻" -> "2"; "00" ->
// "0"); any other form ("2.5", "別巻", "上") as typed (#394; kept-add-new-work D6).
const BARE_VOLUME = /^第?[(\[]?(\d+)[)\]]?巻?$/;
export function normalizeVolume(text) {
  const typed = String(text ?? "").normalize("NFKC").trim();
  // bare_volume's _norm drops all white space before it reads the form.
  const bare = BARE_VOLUME.exec(typed.replace(/\s+/g, ""));
  return bare ? bare[1].replace(/^0+(?=\d)/, "") : typed;
}

// 「新しい著作」's prefill from the record a keep read (kept-add-new-work
// D5): {title, volume}. The record's title as published, widths kept (the
// owner's title is not NFKC-normalized, so a 著作 made here reads as a
// worker-made one does; only the number is NFKC'd, by normalizeVolume), without
// an edition marker or the subtitle after an ISBD separator, its trailing
// number split off as the worker's _TRAILING_VOLUME reads one (第, a bracket
// or white space allowed before it, 巻 after, decimals allowed, either
// width), glued or not: the owner confirms what the worker would not guess.
// No number gives volume ""; no record, both "".
//
// The marker is stripped as _strip_marker does: leading, trailing, or a whole
// token before a volume number ("X 新版 2"); a marker among more title words
// stays.
const MARKERS = "新装版|文庫版|完全版|愛蔵版|新版";
const DIGIT = "[0-9０-９]";
const NUMBER = `${DIGIT}+(?:[.．]${DIGIT}+)?`;
const AFTER_LEAD = `第?[(\\[（［]?${NUMBER}[)\\]）］]?巻?`;
const LEADING_MARKER = new RegExp(`^(?:${MARKERS})\\s*`);
const TRAILING_MARKER = new RegExp(`\\s*(?:${MARKERS})$`);
const MID_MARKER = new RegExp(`\\s+(?:${MARKERS})(?=\\s+${AFTER_LEAD}$)`);
const withoutMarker = (title) =>
  [LEADING_MARKER, TRAILING_MARKER, MID_MARKER]
    .map((marker) => title.replace(marker, ""))
    .find((stripped) => stripped !== title) ?? title;
const TRAILING_VOLUME = new RegExp(
  `^(.*?[^0-9０-９])(?:\\s*第|\\s*[(\\[（［]|\\s+|)(${NUMBER})[)\\]）］]?巻?$`,
);
export function newWorkPrefill(found) {
  if (!found?.title) return { title: "", volume: "" };
  const unmarked = String(found.title)
    .trim()
    .split(/\s[:=：＝]\s/)[0];
  const full = withoutMarker(unmarked).trim();
  const numbered = TRAILING_VOLUME.exec(full);
  if (!numbered) return { title: full, volume: "" };
  return { title: numbered[1].trim(), volume: normalizeVolume(numbered[2]) };
}

// A title or reading folded for the 著作 search (D12): NFKC, lower case, no
// white space, and hiragana as katakana, so 「くすりや」 finds 読み
// 「クスリヤ…」 and "spy ×" finds 「ＳＰＹ×ＦＡＭＩＬＹ」.
const foldWork = (text) =>
  String(text ?? "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/\s+/g, "")
    .replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0x60));

// The 著作 (shop_work rows) the form offers for `query`: with no query, the
// followed ones; else those whose title or 読み holds it. The followed first,
// then by title (spec: Followed series first, 出版社 prefilled; A 著作
// found by title).
export function searchWorks(works, query) {
  const needle = foldWork(query);
  const hits = works.filter((work) =>
    needle === ""
      ? work.followed
      : foldWork(work.title).includes(needle) || foldWork(work["読み"]).includes(needle),
  );
  return hits.sort(
    (a, b) =>
      Number(Boolean(b.followed)) - Number(Boolean(a.followed)) ||
      String(a.title).localeCompare(String(b.title), "ja") ||
      a["著作_id"] - b["著作_id"],
  );
}

// How many 著作 a typed query lists before 「他N件」 (review 8, Important 1).
export const WORK_CAP = 30;

// The picker's list for `query`: {shown, more}. With no query, every
// followed 著作, uncut (the owner follows about 100: none may be out of
// reach); a typed query's matches cut at `cap`, `more` counting the rest.
export function workResults(works, query, cap = WORK_CAP) {
  const found = searchWorks(works, query);
  if (foldWork(query) === "") return { shown: found, more: 0 };
  return { shown: found.slice(0, cap), more: Math.max(0, found.length - cap) };
}

// Whether filing under `editionType` adds to the 著作's run or starts one
// (spec: An existing edition run offered; A new edition run offered).
export const editionOffer = (work, editionType) =>
  (work?.edition_types ?? []).includes(editionType) ? "existing" : "new";

// Why the settle form can't be sent, as a label key, or null (D12; spec: No
// 巻次, no request; A blank title, no request). `form` is {mode: make | new |
// run | link | create, addOpId, variantId, workId, editionType, title,
// volume, publisherId, nativeName, englishName, label}.
export function settleProblem(form) {
  const blank = (text) => String(text ?? "").trim() === "";
  switch (form.mode) {
    case "make":
      if (form.workId == null) return "workNeeded";
      if (normalizeVolume(form.volume) === "") return "volumeNeeded";
      return form.publisherId == null ? "publisherNeeded" : null;
    case "new":
      if (blank(String(form.title ?? "").normalize("NFKC"))) return "titleNeeded";
      return normalizeVolume(form.volume) === "" ? "volumeNeeded" : null;
    case "run":
      return form.workId == null ? "workNeeded" : null;
    case "link":
      return form.publisherId == null ? "publisherNeeded" : null;
    case "create":
      return blank(form.nativeName) || blank(form.englishName) ? "namesNeeded" : null;
    default:
      return "unknownMode";
  }
}

// Sends the settle form: its problem's key, with nothing queued, or null once
// its write is queued and `send` started.
export async function submitSettle(form, send = syncNow) {
  const problem = settleProblem(form);
  if (problem) return problem;
  const { label } = form;
  if (form.mode === "make") {
    await makeFromBook(form.addOpId, form.workId, form.volume, form.publisherId, label, send);
  } else if (form.mode === "new") {
    await chooseNewWork(form.addOpId, form.title, form.volume, label, send);
  } else if (form.mode === "run") {
    await fileUnderRun(form.addOpId, form.workId, form.editionType, form.volume, label, send);
  } else if (form.mode === "link") {
    await linkVariant(form.variantId, form.publisherId, label, send);
  } else {
    await createPublisherForVariant(form.variantId, form.nativeName, form.englishName, label, send);
  }
  return null;
}

// Every add the device knows, those waiting on the owner first, then the
// rest, each group newest first: the snapshot's shop_add_state
// rows (the server's word, adds made elsewhere and at checkout included), and
// the local adds the snapshot doesn't have yet. Each is {op_id, isbn, title,
// note, copy_status, bought, created_at, state, reason, detail, next_retry_at,
// publishers, found, offers, variant, work_choice, awaiting_ndl, warnings,
// settled_at, action}, with state "unsent" for a local add not yet sent and "refused" for
// one the API refused; `publishers` is [{出版社_id, native_name}] or null,
// `found` the record the worker read for a kept add ({title, creators,
// 出版者}; shop-adds-polish D1) or null, `offers` the actions it offers
// besides retry and withdraw, `variant` the printed name it names ({id, name,
// suggested}) or null, `warnings` [{kind, detail}] (kept-add-actions D5, D6,
// D17), and `action` the owner's queued action, or null: "link" while a
// write on its variant waits.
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
        offers: row.offers ?? [],
        variant: row.variant ?? null,
        work_choice: row.work_choice ?? null,
        awaiting_ndl: row.awaiting_ndl ?? false,
        warnings: row.warnings ?? [],
        settled_at: row.settled_at ?? null,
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
      offers: [],
      variant: null,
      work_choice: null,
      awaiting_ndl: false,
      warnings: [],
      settled_at: null,
      action: null,
    });
  }
  // A status set on the device and not yet sent shows, the latest winning;
  // so does an action not yet sent (D12).
  const pending = [...outbox].sort((a, b) =>
    a.created_at < b.created_at ? -1 : a.created_at > b.created_at ? 1 : 0,
  );
  for (const entry of pending) {
    if (VARIANT_KINDS.has(entry.kind)) {
      for (const add of byOp.values()) {
        if (add.state === "kept" && add.variant?.id === entry.payload?.variant_id) {
          add.action = "link";
        }
      }
      continue;
    }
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

// `template` with its {key} placeholders filled from `values` (or, given a
// string, its one placeholder). A function replacer, so a name holding `$&`
// or `$'` reaches the text as written (review 8, Minor 3).
const fill = (template, values) =>
  template.replace(/\{(\w+)\}/g, (match, key) =>
    typeof values === "string" ? values : String(values[key] ?? match),
  );

// The actions a kept add waiting on the owner offers (D11; kept-add-actions
// D12, preflight F21), in drawing order, each {kind, key | text, …}: the
// 出版社 to choose among when it names several (`publisher`); from its
// `offers`, the printed name it names (`variant`, a line), a one-tap link to
// the suggested 出版社 (`link`) and the 出版社 picker (`pick`), then
// 本から作成 (`make`, for an add offering make or new: 「新しい著作」 is in
// its form; kept-add-new-work D2), 別の著作 (`separate`) and 版に追加 (`run`,
// with the marker's edition type); then 再照会, unless it is title_only, and
// 取り下げる, unless it was bought. Read from the server's `offers` alone: no
// reason logic here.
export function ownerActions(add) {
  const actions = [];
  const publishers = add.publishers ?? [];
  if (publishers.length >= 2) {
    for (const publisher of publishers) {
      actions.push({
        kind: "publisher",
        publisherId: publisher["出版社_id"],
        text: publisher.native_name,
      });
    }
  }
  const offers = add.offers ?? [];
  const variant = add.variant;
  if (offers.includes("link") && variant) {
    actions.push({ kind: "variant", text: variant.name, variantId: variant.id });
    if (variant.suggested) {
      actions.push({
        kind: "link",
        variantId: variant.id,
        publisherId: variant.suggested["出版社_id"],
        text: fill(t("linkTo"), variant.suggested.native_name),
      });
    }
    actions.push({ kind: "pick", key: "choosePublisher", variantId: variant.id });
  }
  if (offers.includes("make") || offers.includes("new")) {
    actions.push({ kind: "make", key: "makeFromBook" });
  }
  if (offers.includes("separate")) actions.push({ kind: "separate", key: "separateWork" });
  if (offers.includes("run")) {
    const editionType = /^edition (\S+)$/.exec(add.detail ?? "")?.[1] ?? null;
    if (editionType) actions.push({ kind: "run", key: "fileUnderRun", editionType });
  }
  if (add.reason !== "title_only") actions.push({ kind: "retry", key: "retryAdd" });
  if (!add.bought) actions.push({ kind: "withdraw", key: "withdrawAdd" });
  return actions;
}

// The 「注意」 lines of an added add (D17), one per warning, each {kind,
// text}: what the warning is and its detail. None for an add in any other
// state.
export function warningLines(add) {
  if (add.state !== "added") return [];
  return (add.warnings ?? []).map((warning) => ({
    kind: warning.kind,
    text: fill(t("warningLine"), {
      what: t(`warning.${warning.kind}`),
      detail: warning.detail ?? "",
    }),
  }));
}

// A button for an action of ownerActions: its kind as its class, plus
// `primary` for the choices, and its ids as data attributes.
function actionButton(action) {
  const primary = !["retry", "withdraw", "pick"].includes(action.kind);
  const kind = action.kind === "link" ? "link-variant" : action.kind;
  const el = button(primary ? `${kind} primary` : kind, action.key, action.text);
  if (action.publisherId != null) el.dataset.publisherId = String(action.publisherId);
  if (action.variantId != null) el.dataset.variantId = String(action.variantId);
  if (action.editionType) el.dataset.editionType = action.editionType;
  return el;
}

// What a kept add waiting on the owner offers, drawn (D11; kept-add-actions
// D12): when a not_found add is next looked up; 「出版社を選ぶ」 over the
// 出版社 it names, in a .choices row of their own; the printed name it names;
// the other choices in a .choices row; then an .actions row with 再照会 and
// 取り下げる. Only the choices are drawn primary (shop-adds-polish D5).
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
  const actions = ownerActions(add);
  const publishers = actions.filter((action) => action.kind === "publisher");
  if (publishers.length > 0) {
    nodes.push(line("choose", null, "choosePublisher"));
    const choices = document.createElement("div");
    choices.className = "choices";
    choices.append(...publishers.map(actionButton));
    nodes.push(choices);
  }
  const variant = actions.find((action) => action.kind === "variant");
  if (variant) nodes.push(line("variant", fill(t("printedName"), variant.text)));
  const others = actions.filter((a) => !["publisher", "variant", "retry", "withdraw"].includes(a.kind));
  if (others.length > 0) {
    const choices = document.createElement("div");
    choices.className = "choices settle";
    choices.append(...others.map(actionButton));
    nodes.push(choices);
  }
  const rest = actions.filter((action) => ["retry", "withdraw"].includes(action.kind));
  if (rest.length > 0) {
    const row = document.createElement("div");
    row.className = "actions";
    row.append(...rest.map(actionButton));
    nodes.push(row);
  }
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
// depends on the image, holding Amazon's image (cover.js `amazonImg`: by the
// ISBN-10, a 978 ISBN only, the host's 1 × 1 "no image" reply hidden), set
// only while online. The service worker ignores cross-origin requests and the
// precache never names the host, so the app stores no cover here; the
// browser's own HTTP cache is not the app's. The 会計 board's ISBN-only lines
// use it too (receipt-details D27).
export function coverNode(isbn) {
  const box = document.createElement("div");
  box.className = "cover";
  if (!navigator.onLine) return box;
  const img = amazonImg(isbn);
  if (img) box.append(img);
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

// The band that leads a 要確認 card (triage-layout D2): shop-scan-verdict's
// outlined 未登録 band, holding the label `key` and no icon.
export function band(key) {
  const p = document.createElement("p");
  p.className = "verdict";
  p.dataset.band = "untracked";
  p.dataset.i18n = key;
  return p;
}

// Whether an add's status can still be set: not bought, no action of the
// owner's queued, and unsent, queued or kept.
const isOpen = (add) =>
  !add.bought && !add.action && ["unsent", "queued", "kept"].includes(add.state);

// The data attributes an add's <li> carries, in 要確認 and 追加した資料.
function addItem(add) {
  const li = document.createElement("li");
  li.dataset.opId = add.op_id;
  li.dataset.state = add.state;
  if (add.action) li.dataset.action = add.action;
  if (isOpen(add)) li.dataset.copyStatus = add.copy_status;
  if (add.isbn) li.dataset.isbn = add.isbn;
  if (add.reason) li.dataset.reason = add.reason;
  if (add.variant) li.dataset.variantName = add.variant.name;
  return li;
}

// One <li> per add in 要確認 (the kept adds waiting on the owner): led by
// the band naming its reason (triage-layout D2); data-op-id, data-isbn,
// data-state and data-reason; the ISBN and title, the note, the record the
// worker read, the state and, for a kept add, its detail, the detail left out when the add names
// several 出版社, whose buttons already say so (shop-adds-polish D4). An add
// not bought and unsent, queued or kept also shows its status choice
// (data-copy-status); app.js sends a press. A kept add waiting on the
// owner then shows what it offers (ownerNodes), judged against `now`. An add
// with the owner's action queued has data-action, reads 送信待ち and offers
// nothing until the server answers. One naming a variant has
// data-variant-name; an added one awaiting NDL reads 「NDL未確認」, and one
// with warnings a 「注意」 line each (kept-add-actions D12, D17).
export function renderAdds(adds, now = new Date()) {
  return adds.map((add) => {
    const li = addItem(add);
    const open = isOpen(add);
    if (add.reason) li.append(band(`reason.${add.reason}`));
    if (add.isbn) li.append(line("isbn", add.isbn));
    if (add.title) li.append(line("title", add.title));
    if (add.note) li.append(line("note", add.note));
    if (add.found) li.append(foundNode(add.found, add.title, add.isbn));
    li.append(line("state", null, add.action ? "addState.unsent" : `addState.${add.state}`));
    const several = (add.publishers ?? []).length >= 2;
    // The printed name a kept add names is drawn by ownerNodes; a detail
    // repeating it is left out.
    const named = needsOwner(add) && sameText(add.detail, add.variant?.name);
    if (add.detail && !several && !named) li.append(line("detail", add.detail));
    // An added add awaiting NDL says so, with its warnings beside it
    // (kept-add-actions D6, D17).
    if (add.state === "added" && add.awaiting_ndl) li.append(line("ndl", null, "awaitingNdl"));
    for (const warning of warningLines(add)) {
      const p = line("warning", warning.text);
      p.dataset.kind = warning.kind;
      li.append(p);
    }
    if (open) li.append(statusChoice(add.copy_status));
    if (needsOwner(add)) li.append(...ownerNodes(add, now));
    applyLabels(li);
    return li;
  });
}

// One compact row per add in 追加した資料 (triage-layout D3): the same data
// attributes as renderAdds; its label (the 体現形's title and 巻次 from
// `titles`, by ISBN, else the add's title, else its ISBN); its state, a kept
// add 登録済み reading so, and an add with the owner's action queued 送信待ち;
// 「NDL未確認」 for an added add awaiting NDL; each warning in the error
// colour; and, for an open add, its status choice. No cover, note or record.
export function renderAddRows(adds, titles = new Map()) {
  return adds.map((add) => {
    const li = addItem(add);
    li.classList.add("row");
    li.append(line("title", (add.isbn && titles.get(add.isbn)) || add.title || add.isbn));
    const tracked = add.state === "kept" && add.reason === "already_tracked";
    const state = add.action
      ? "addState.unsent"
      : tracked
        ? "reason.already_tracked"
        : `addState.${add.state}`;
    li.append(line("state", null, state));
    if (add.state === "added" && add.awaiting_ndl) li.append(line("ndl", null, "awaitingNdl"));
    for (const warning of warningLines(add)) {
      const p = line("warning", warning.text);
      p.dataset.kind = warning.kind;
      li.append(p);
    }
    if (isOpen(add)) li.append(statusChoice(add.copy_status));
    applyLabels(li);
    return li;
  });
}

// One <li> per listed unlinked variant (D12; spec: Unlinked 出版社 names ask
// for the owner), data-variant-id, led by the band 「未登録の出版社名」
// (triage-layout D2): its printed name; while a write on it
// waits, 送信待ち and nothing else; otherwise a .choices row with the
// one-tap link to its suggested 出版社, when it has one, and 「出版社を選ぶ」,
// which opens the picker (with 「新しい出版社」).
export function renderVariants(variants) {
  return variants.map((variant) => {
    const li = document.createElement("li");
    li.dataset.variantId = String(variant.id);
    li.append(band("variantsHeading"), line("variant-name", variant.name));
    if (variant.waiting) {
      li.dataset.waiting = "true";
      li.append(line("state", null, "addState.unsent"));
    } else {
      const row = document.createElement("div");
      row.className = "choices";
      if (variant.suggested_publisher_id != null) {
        row.append(
          actionButton({
            kind: "link",
            variantId: variant.id,
            publisherId: variant.suggested_publisher_id,
            text: fill(t("linkTo"), variant.suggested_name ?? ""),
          }),
        );
      }
      row.append(actionButton({ kind: "pick", key: "choosePublisher", variantId: variant.id }));
      li.append(row);
    }
    applyLabels(li);
    return li;
  });
}

// The settle dialog (D12): one <dialog id="settle-add"> with a mode per
// action, drawn from the snapshot, so it works offline.
//   make    a 著作 (searched; the followed listed first), a required 巻次 and
//           the 出版社, prefilled from the chosen 著作's latest volume; when
//           the add offers new, 「新しい著作」 is a button above the list, which
//           turns it into
//   new     a required title and 巻次, prefilled from the record its keep
//           read (newWorkPrefill), and no 出版社: the record's 出版者
//           decides it; choosing a listed 著作 returns to make
//           (kept-add-new-work D5);
//   run     a 著作, the offer it makes for the marker's edition type
//           (「既存の〇〇に追加」 or 「〇〇を新しく始める」) and an optional 巻次;
//   link    a 出版社 for the variant, or 「新しい出版社」, which turns it into
//   create  the native name, prefilled with the printed name, and the
//           English name, both required.
// `request` is {mode, addOpId, variantId, variantName, editionType, found,
// offers, label, onQueued}; onQueued, if given, is called once the write is
// queued (app.js: a link from the split's pane moves the choice on).
// 「送信」 checks the form (settleProblem), shows the problem's label and
// queues nothing, or queues the write and closes; it is disabled while a send
// runs, so a double tap queues one write. A call while the dialog is open, or
// opening, does nothing (review 8, Minor 4). The chosen 著作 and the run's
// offer are announced (aria-live in index.html); 「新しい出版社」 moves focus
// to the English name, the native name being prefilled.
export async function openSettle(dialog, request, send = syncNow) {
  if (dialog.open || dialog.dataset.opening) return;
  dialog.dataset.opening = "true";
  let works;
  let publishers;
  try {
    [works, publishers] = await Promise.all([snapshot("shop_work"), snapshot("出版社")]);
  } finally {
    delete dialog.dataset.opening;
  }
  if (dialog.open) return;
  const sortedPublishers = [...publishers].sort(
    (a, b) => String(a.native_name).localeCompare(String(b.native_name), "ja") || a.id - b.id,
  );
  const form = dialog.querySelector("form");
  const field = (name) => form.elements[name];
  const part = (selector) => dialog.querySelector(selector);
  let mode = request.mode;
  let workId = null;
  form.reset();
  part(".send").disabled = false;
  part(".error").textContent = "";
  delete part(".error").dataset.errorKey;

  function show() {
    const titles = {
      make: "makeFromBook",
      new: "makeFromBook",
      run: "fileUnderRun",
      link: "choosePublisher",
      create: "newPublisher",
    };
    part(".settle-title").dataset.i18n = titles[mode];
    part(".settle-subject").textContent = request.label ?? "";
    part(".settle-work").hidden = !["make", "new", "run"].includes(mode);
    part(".settle-new-title").hidden = mode !== "new";
    part(".settle-volume").hidden = !["make", "new", "run"].includes(mode);
    part(".settle-volume span").dataset.i18n = mode === "run" ? "volumeOptional" : "volume";
    part(".settle-publisher").hidden = !["make", "link"].includes(mode);
    part(".new-publisher").hidden = mode !== "link";
    part(".settle-create").hidden = mode !== "create";
    applyLabels(dialog);
  }

  function drawWorks() {
    const list = part(".work-results");
    const { shown, more } = workResults(works, field("workQuery").value);
    const rest = part(".work-more");
    rest.hidden = more === 0;
    rest.textContent = more === 0 ? "" : fill(t("workMore"), { n: String(more) });
    const offersNew = (request.offers ?? []).includes("new") && ["make", "new"].includes(mode);
    // 「新しい著作」 is its own button above the list, with a heading over
    // the list (Gate 4), not an item in it.
    const fresh = part(".new-work");
    fresh.hidden = !offersNew;
    fresh.setAttribute("aria-pressed", String(mode === "new"));
    part(".work-existing").hidden = !offersNew;
    list.replaceChildren(
      ...shown.map((work) => {
        const li = document.createElement("li");
        const el = button("work", null, work.title);
        el.dataset.workId = String(work["著作_id"]);
        el.setAttribute("aria-pressed", String(work["著作_id"] === workId));
        li.append(el);
        return li;
      }),
    );
  }

  function drawPublishers(selected) {
    const select = field("publisher");
    const needle = String(field("publisherQuery").value).normalize("NFKC").toLowerCase().trim();
    const hit = (p) =>
      p.id === selected ||
      needle === "" ||
      `${p.native_name} ${p.english_name ?? ""}`.normalize("NFKC").toLowerCase().includes(needle);
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "—";
    select.replaceChildren(
      none,
      ...sortedPublishers.filter(hit).map((p) => {
        const option = document.createElement("option");
        option.value = String(p.id);
        option.textContent = p.native_name;
        return option;
      }),
    );
    select.value = selected == null ? "" : String(selected);
  }

  const chosenPublisher = () => (field("publisher").value === "" ? null : Number(field("publisher").value));

  function chooseWork(id) {
    if (mode === "new") {
      mode = "make";
      show();
    }
    workId = id;
    const work = works.find((w) => w["著作_id"] === id);
    part(".chosen-work").textContent = work?.title ?? "";
    if (mode === "make" && work?.["出版社_id"] != null) {
      field("publisherQuery").value = "";
      drawPublishers(work["出版社_id"]);
    }
    const offer = part(".edition-offer");
    if (mode === "run" && work) {
      const key = editionOffer(work, request.editionType) === "existing" ? "runExisting" : "runNew";
      offer.dataset.offer = editionOffer(work, request.editionType);
      offer.textContent = fill(t(key), { type: request.editionType });
    } else {
      offer.textContent = "";
      delete offer.dataset.offer;
    }
    drawWorks();
  }

  part(".chosen-work").textContent = "";
  part(".edition-offer").textContent = "";
  delete part(".edition-offer").dataset.offer;
  show();
  drawWorks();
  drawPublishers(null);
  field("workQuery").oninput = drawWorks;
  field("publisherQuery").oninput = () => drawPublishers(chosenPublisher());
  // Enter in the 巻次 or a name field sends, through 「送信」 (review 8,
  // Minor 6); Enter in a search field, or ending an IME composition, sends
  // nothing. The form itself never submits (no page load).
  form.onkeydown = (event) => {
    if (event.key !== "Enter" || event.isComposing || event.keyCode === 229) return;
    const target = event.target;
    if (!(target instanceof HTMLInputElement)) return;
    event.preventDefault();
    if (target.type !== "search") part(".send").click();
  };
  form.onsubmit = (event) => event.preventDefault();
  dialog.onclick = async (event) => {
    const el = event.target.closest("button");
    if (!el) return;
    if (el.dataset.workId) {
      chooseWork(Number(el.dataset.workId));
    } else if (el.classList.contains("new-work")) {
      mode = "new";
      workId = null;
      const prefill = newWorkPrefill(request.found);
      field("newTitle").value = prefill.title;
      field("volume").value = prefill.volume;
      part(".chosen-work").textContent = "";
      show();
      drawWorks();
      field("newTitle").focus();
    } else if (el.classList.contains("new-publisher")) {
      mode = "create";
      field("nativeName").value = request.variantName ?? "";
      show();
      field("englishName").focus();
    } else if (el.classList.contains("cancel")) {
      dialog.close();
    } else if (el.classList.contains("send")) {
      if (el.disabled) return;
      el.disabled = true;
      let problem;
      try {
        problem = await submitSettle(
          {
            mode,
            addOpId: request.addOpId,
            variantId: request.variantId,
            editionType: request.editionType,
            workId,
            title: field("newTitle").value,
            volume: field("volume").value,
            publisherId: chosenPublisher(),
            nativeName: field("nativeName").value,
            englishName: field("englishName").value,
            label: request.label,
          },
          send,
        );
      } finally {
        el.disabled = false;
      }
      if (problem) {
        part(".error").dataset.errorKey = problem;
        part(".error").textContent = t(problem);
      } else {
        dialog.close();
        request.onQueued?.();
      }
    }
  };
  dialog.showModal();
}
