// The card editor (spec client/shopping-pwa: A tap on a card opens its
// editor, The editor changes a copy's status, Some statuses are shown but
// not changed in the editor, A discovered pending copy's status is a 新刊
// decision, The editor changes a copy's メモ, The editor changes a 同人誌's
// 成人指定, A card that leaves its list says where it went; change
// shop-card-edit, design D1–D11). One <dialog id="edit-sheet">, reused for
// every card: the full title and the card's identifiers as text, the status
// as rows of radio inputs, メモ and a 同人誌's 成人指定. Nothing is written
// until 保存, which queues one write per changed field through the outbox,
// so the editor works offline, and then shows the undo bar (D9, D10). Text
// is written with textContent only.
import { snapshot } from "./cache.js";
import { labelOf, toggleCart } from "./cart.js";
import { creatorLine } from "./creators.js";
import { byRatingOrder, isAdult } from "./entry.js";
import { applyLabels, t } from "./i18n.js";
import { isRevealed, issueCode, shownIn, titleNodes } from "./lists.js";
import { fillLabel } from "./receipt.js";
import { resultCopy } from "./scan.js";
import {
  addLocalCopy,
  applyPendingStatus,
  dropLocalPending,
  enqueueAll,
  noteValue,
  setLocalNote,
  setLocalRating,
  setLocalStatus,
} from "./sync.js";

const $ = (selector) => document.querySelector(selector);

// The editor's sources, in the order it reads them (D4b): listed books, 同人誌
// copies, then pending books.
export const EDITOR_SOURCES = ["shop_copy", "doujinshi_purchase_list", "shop_pending_copy"];

// The statuses the rows offer (D2): 長期品切れ only for a book that isn't
// `pending`; a pending copy never gets 見送り (R4).
const OFFERED = ["want", "queued", "research"];
const OUT_OF_PRINT = "out of print";
const PENDING = "pending";
const IN_CART = "in cart";

// Statuses whose rows are enabled (D5): the offered ones, and `pending`.
const editable = (status, book) =>
  OFFERED.includes(status) || status === PENDING || (book && status === OUT_OF_PRINT);

// What the app gives the editor (initEditor): `refresh`, which redraws the
// list and the results from the device's rows after a write; `send`, a sync
// pass; and `saved`, which shows the undo bar after 保存 with
// {title, label | labelKey, undo} (D9, D10).
let hooks = { refresh: async () => {}, send: () => {}, saved: () => {} };

// The open editor: {id, row, source, book, opened: {status, note, rating},
// ratings, unchecked, gone, return: {root, selector}}, or null when closed.
// `opened` holds the values the sheet opened with, which 保存 compares
// against (D3, D11); for a 同人誌, `ratings` are the 成人指定 offered (D8)
// and `unchecked` whether its 成人指定 is still marked unchecked; `gone`,
// whether a refresh has removed the copy from every source (D11).
let state = null;
let opening = false;

// The copy's row from the editor's sources (D4b), as {row, source}, or null.
// A copy in none of them (an online scan's pending copy, before the
// snapshot has it) comes from the scan's lookup with source null, marked
// `unlisted` as cart.js expects.
export async function editorRow(copyId) {
  for (const source of EDITOR_SOURCES) {
    const row = (await snapshot(source)).find((r) => r["個別資料_id"] === copyId);
    if (!row) continue;
    return { row: source === "shop_pending_copy" ? { ...row, unlisted: true } : row, source };
  }
  const scanned = resultCopy(copyId);
  return scanned ? { row: { ...scanned, unlisted: true }, source: null } : null;
}

// A row's title, in full (D1): the 著作's title and 巻次, or a 同人誌's.
function drawTitle(row) {
  const title = $("#edit-sheet-title");
  title.replaceChildren(...titleNodes(row["著作の優先タイトル"] ?? row.title, row["巻次"]));
}

function line(className, text) {
  const p = document.createElement("p");
  p.className = className;
  p.textContent = text;
  return p;
}

// The card's identifiers, as text (D1): a book's creators, every one
// (show-creators D4), its 出版社 and シリーズ, then its
// ISBN (a magazine issue's 491 code); a 同人誌's circles, then its event. The
// cover, when the card drew one, as a thumbnail before them (Claude Design's
// comps), blurred by drawThumbBlur.
function drawWho(row, book, opener) {
  const who = $("#edit-sheet .who");
  const text = who.querySelector(".text");
  const lines = book
    ? [
        ["imprint", [row["出版社"], row["シリーズ"]].filter((part) => part).join(" · ")],
        ["isbn", row.isbn?.replace(/-/g, "") ?? issueCode(row)],
      ]
    : [
        ["imprint", (row["サークル"] ?? []).join("、")],
        ["imprint", [row["即売会"], row["回次"]].filter((part) => part != null).join(" ")],
      ];
  text.replaceChildren(
    $("#edit-sheet-title"),
    ...[creatorLine(row, { all: true })].filter(Boolean),
    ...lines.filter(([, value]) => value).map(([className, value]) => line(className, value)),
  );
  who.querySelector("img")?.remove();
  const cover = opener?.querySelector("img.cover");
  if (cover?.src) {
    const img = document.createElement("img");
    img.className = "cover";
    img.src = cover.src;
    img.alt = "";
    who.prepend(img);
  }
}

// The thumbnail's blur follows the 成人指定 chosen in the sheet at once
// (spec: the cover's blur on every view follows the new value as soon as it
// is chosen), except on a cover a tap has shown clear (D5), which stays clear
// until the view or the preset changes (#539); opening the sheet over the
// list is neither. A book's never blurs.
function drawThumbBlur() {
  const img = $("#edit-sheet .who img.cover");
  if (!img) return;
  const id = state.row["同人誌_id"];
  const adult = !state.book && !isRevealed(id) && isAdult(chosenRating(), state.ratings);
  img.classList.toggle("blurred", adult);
}

// One status row: a radio input drawn as a 44 px row, with a check on the
// chosen one (D2).
function statusRow(status, checked) {
  const row = document.createElement("label");
  row.className = "row";
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "status";
  input.value = status;
  input.checked = checked;
  const label = document.createElement("span");
  label.className = "label";
  label.textContent = t(`status.${status}`);
  const check = document.createElement("span");
  check.className = "check";
  check.setAttribute("aria-hidden", "true");
  check.textContent = "✓";
  row.append(input, label, check);
  return row;
}

// A status the editor shows but doesn't change (D2, D5): one greyed row,
// with the reason.
function offRow(status) {
  const row = document.createElement("div");
  row.className = "row off";
  row.setAttribute("aria-disabled", "true");
  const label = document.createElement("span");
  label.className = "label";
  label.textContent = t(`status.${status}`);
  const check = document.createElement("span");
  check.className = "check";
  check.setAttribute("aria-hidden", "true");
  check.textContent = "✓";
  const why = document.createElement("span");
  why.className = "why";
  why.textContent = t(status === IN_CART ? "edit.inCartHint" : "edit.ownedHint");
  row.append(label, check, why);
  return row;
}

// The status section (D2): the rows offered, the current one checked; a
// pending copy's line 「未定（新刊）」 above its three rows, none checked;
// else the greyed row, and for a copy in the cart 「カゴから出す」 (D5).
function drawStatus() {
  const { row, book } = state;
  const status = row.status;
  const rows = $("#edit-sheet fieldset.status .rows");
  $("#edit-sheet fieldset.status .lead").hidden = status !== PENDING;
  $("#edit-sheet fieldset.status button.out").hidden = status !== IN_CART;
  if (!editable(status, book)) {
    rows.replaceChildren(offRow(status));
    return;
  }
  const offered = book && status !== PENDING ? [...OFFERED, OUT_OF_PRINT] : OFFERED;
  rows.replaceChildren(...offered.map((value) => statusRow(value, value === status)));
}

// The status chosen in the sheet, or the one it opened with.
function chosenStatus() {
  return $('#edit-sheet input[name="status"]:checked')?.value ?? state.opened.status;
}

// メモ is edited only for a copy in one of the editor's sources (D4b): one
// found only by the scan's lookup has nowhere on the device to keep it.
const noteEditable = () => state.source !== null;

// A 同人誌's 成人指定 (D8): the vocabulary the entry form loads, in its
// order, and whether 同人誌_一覧 marks the 同人誌's 成人指定 unchecked
// (成人指定_未確認; doujinshi_purchase_list doesn't carry the mark).
async function readRating(row) {
  const [ratings, list] = await Promise.all([snapshot("成人指定"), snapshot("同人誌_一覧")]);
  const listed = list.find((r) => r["同人誌_id"] === row["同人誌_id"]);
  return {
    ratings: [...ratings].sort(byRatingOrder),
    unchecked: listed?.["成人指定_未確認"] === true,
  };
}

// The 成人指定 section is shown, and edited, for a 同人誌 once the device
// holds the vocabulary.
const ratingEditable = () => !state.book && state.ratings.length > 0;

// The 成人指定 section (D8): one button per rating, labelled by its
// informal_name, the 同人誌's pressed; 「未確認」 beside the legend while
// unchecked (Gate 2).
function drawRating() {
  const fieldset = $("#edit-sheet fieldset.rating");
  fieldset.hidden = !ratingEditable();
  fieldset.querySelector(".tag").hidden = !state.unchecked;
  fieldset.querySelector(".ratings").replaceChildren(
    ...state.ratings.map((rating) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.rating = rating.name;
      button.setAttribute("aria-pressed", String(rating.name === state.opened.rating));
      button.textContent = rating.informal_name;
      return button;
    }),
  );
}

// The 成人指定 chosen in the sheet, or the one it opened with.
function chosenRating() {
  return (
    $('#edit-sheet .ratings button[aria-pressed="true"]')?.dataset.rating ?? state.opened.rating
  );
}

// 保存 is enabled only while something differs from what the sheet opened
// with, so opening and closing writes nothing (D3). An all-blank メモ is
// null, as stored (D7). An unchecked 成人指定 is a change even when it is
// the same: 保存 writes it back, which confirms it (Gate 2).
function changes() {
  if (!state) return {};
  const found = {};
  const status = chosenStatus();
  if (status !== state.opened.status) found.status = status;
  const note = noteValue($("#edit-note").value);
  if (noteEditable() && note !== state.opened.note) found.note = note;
  if (ratingEditable()) {
    const rating = chosenRating();
    if (rating !== state.opened.rating || state.unchecked) found.rating = rating;
  }
  return found;
}

// 保存 reads 「確認」 while the only write would be the unchecked 成人指定,
// unchanged (Gate 3, small point). The label is replaced only when it
// changes: the textarea's `change` fires as a press on 保存 blurs it, and
// WebKit drops the click when the pressed text node is replaced in between.
function refreshSave() {
  const found = changes();
  const keys = Object.keys(found);
  const button = $("#edit-sheet button.save");
  button.disabled = keys.length === 0 || state?.gone === true;
  const confirm = keys.length === 1 && state && found.rating === state.opened.rating;
  const key = confirm ? "edit.confirm" : "edit.save";
  if (button.dataset.i18n === key) return;
  button.dataset.i18n = key;
  button.textContent = t(key);
}

// The sheet's height follows the visual viewport, so the on-screen keyboard
// shrinks it and the header stays in view (D1, Gate 3 fix 3); not `vh`,
// which the keyboard leaves alone. Its bottom sits on the visual viewport's
// bottom (--edit-bottom), above the keyboard, which covers the layout
// viewport's lower part rather than shrinking it.
function fitViewport() {
  const viewport = window.visualViewport;
  const sheet = $("#edit-sheet");
  const height = viewport?.height ?? window.innerHeight;
  const layout = document.documentElement.clientHeight;
  const below = viewport ? Math.max(0, layout - viewport.offsetTop - viewport.height) : 0;
  sheet.style.setProperty("--edit-height", `${Math.round(height)}px`);
  sheet.style.setProperty("--edit-bottom", `${Math.round(below)}px`);
}

// Where focus returns on close (D4b, Focus): the opener's root and a selector
// for the same copy's card there, which may be a new node after a redraw.
function returnPlace(opener) {
  if (!opener) return null;
  const root = opener.closest("[id]");
  const selector = opener.matches("li[data-doujinshi-id]")
    ? `li[data-doujinshi-id="${CSS.escape(opener.dataset.doujinshiId)}"]`
    : `article.card[data-copy-id="${CSS.escape(opener.dataset.copyId)}"]`;
  return root ? { root: root.id, selector } : null;
}

// Opens the copy's editor (D1, D4). `from` is the card (or 検索's 同人誌 row)
// it was opened from, for the cover thumbnail and the focus on close.
export async function openEditor(copyId, { from = null } = {}) {
  const dialog = $("#edit-sheet");
  if (dialog.open || opening) return false;
  opening = true;
  try {
    const found = await editorRow(copyId);
    if (!found) return false;
    const { row, source } = found;
    const book = row["同人誌_id"] == null;
    const { ratings, unchecked } = book
      ? { ratings: [], unchecked: false }
      : await readRating(row);
    state = {
      id: copyId,
      row,
      source,
      book,
      opened: {
        status: row.status,
        note: noteValue(row.notes),
        rating: book ? null : row["成人指定"],
      },
      ratings,
      unchecked,
      gone: false,
      return: returnPlace(from),
    };
    applyLabels(dialog);
    $("#edit-sheet .gone").hidden = true;
    drawTitle(row);
    drawWho(row, book, from);
    drawStatus();
    // メモ (D7), read-only with 「同期後に編集できます」 for a copy in none
    // of the editor's sources (D4b); then a 同人誌's 成人指定 (D8).
    const note = $("#edit-note");
    note.value = row.notes ?? "";
    note.readOnly = !noteEditable();
    $("#edit-sheet fieldset.note .later").hidden = noteEditable();
    drawRating();
    drawThumbBlur();
    refreshSave();
    fitViewport();
    window.visualViewport?.addEventListener("resize", fitViewport);
    window.visualViewport?.addEventListener("scroll", fitViewport);
    dialog.returnValue = "";
    dialog.showModal();
    // Focus starts on キャンセル, not on a row (a stray Space would choose it).
    dialog.querySelector("button.cancel").focus();
    return true;
  } finally {
    opening = false;
  }
}

// Queues the sheet's changes (D3, D6–D8) in one outbox transaction, in the
// order status, メモ, 成人指定, applied on the device at once. The status goes through
// the existing `status` compare-and-set; a pending copy's through
// `pending_status`, a 新刊 decision when discovery found it. Either way a
// copy in no list's snapshot (a pending book) joins shop_copy, as cart.js's
// toggleCart does, and leaves shop_pending_copy. The decision keeps the row
// in meta.row, so REAPPLY (applyPendingStatus) puts a book back in
// shop_copy after a refresh while it is still queued; a pending 同人誌 only
// takes the status in doujinshi_purchase_list. メモ is the `note` compare-and-set, set
// locally in every source that holds the copy. A 同人誌's 成人指定 is the
// `rating` compare-and-set (D8), from = to when an unchecked one is only
// confirmed; set locally on every row of the 同人誌, with its label
// (informal_name, kept in meta for REAPPLY), so its covers re-blur or
// un-blur at the redraw.
async function save() {
  const { status, note, rating } = changes();
  if (status === undefined && note === undefined && rating === undefined) return null;
  const { id, row, opened } = state;
  const label = labelOf(row);
  const items = [];
  const applies = [];
  if (status !== undefined) {
    const from = state.opened.status;
    if (from === PENDING) {
      const { unlisted: _unlisted, ...kept } = row;
      items.push({
        kind: "pending_status",
        payload: { copy_id: id, to: status, label },
        meta: { label, row: kept },
      });
      applies.push((tx, entry) => {
        if (row.unlisted) {
          addLocalCopy(tx, { ...row, status });
          dropLocalPending(tx, id);
        } else applyPendingStatus(tx, { copy_id: id, to: status }, entry);
      });
    } else {
      items.push({ kind: "status", payload: { id, from, to: status, label } });
      applies.push((tx) => {
        if (row.unlisted) addLocalCopy(tx, { ...row, status });
        else setLocalStatus(tx, id, status);
      });
    }
  }
  if (note !== undefined) {
    // The attention line reads 「メモ：A → B」 under the copy's title (meta.label).
    items.push({ kind: "note", payload: { id, from: state.opened.note, to: note }, meta: { label } });
    applies.push((tx) => setLocalNote(tx, id, note));
  }
  if (rating !== undefined) {
    const doujinshiId = row["同人誌_id"];
    const informal = state.ratings.find((r) => r.name === rating)?.informal_name;
    items.push({
      kind: "rating",
      payload: { doujinshi_id: doujinshiId, from: state.opened.rating, to: rating, label },
      meta: { label, informal },
    });
    applies.push((tx) => setLocalRating(tx, doujinshiId, rating, informal));
  }
  await enqueueAll(items, (tx, entries) => applies.forEach((apply, i) => apply(tx, entries[i])));
  // What the save changed, for the undo bar (D9): a 成人指定 only confirmed
  // (from = to) changed nothing, and has nothing to undo.
  const changed = {};
  if (status !== undefined) changed.status = { from: opened.status, to: status };
  if (note !== undefined) changed.note = { from: opened.note, to: note };
  if (rating !== undefined && rating !== opened.rating) {
    changed.rating = { from: opened.rating, to: rating };
  }
  return {
    id,
    row,
    label,
    book: state.book,
    ratings: state.ratings,
    changed,
    decided: status !== undefined && opened.status === PENDING,
  };
}

// 「元に戻す」 (D9): the reverse of each write the save queued, each a
// compare-and-set from the saved value back to the opened one, so an undo
// after a change elsewhere goes to 要確認 like any other write. Applied on
// the device at once, in one outbox transaction; then the views redraw and
// a sync pass sends them.
async function undoSave({ id, row, label, ratings, changed }) {
  const items = [];
  const applies = [];
  if (changed.status) {
    const { from, to } = changed.status;
    items.push({ kind: "status", payload: { id, from: to, to: from, label } });
    applies.push((tx) => setLocalStatus(tx, id, from));
  }
  if (changed.note) {
    const { from, to } = changed.note;
    items.push({ kind: "note", payload: { id, from: to, to: from }, meta: { label } });
    applies.push((tx) => setLocalNote(tx, id, from));
  }
  if (changed.rating) {
    const { from, to } = changed.rating;
    const doujinshiId = row["同人誌_id"];
    const informal = ratings.find((r) => r.name === from)?.informal_name;
    items.push({
      kind: "rating",
      payload: { doujinshi_id: doujinshiId, from: to, to: from, label },
      meta: { label, informal },
    });
    applies.push((tx) => setLocalRating(tx, doujinshiId, from, informal));
  }
  await enqueueAll(items, (tx) => applies.forEach((apply) => apply(tx)));
}

// The undo bar after 保存 (D9, D10), or nothing when the save only
// confirmed a 成人指定. A card that left the list on screen, or a 新刊
// decision, is announced with its new status and where it is shown;
// otherwise the bar names what changed: one field, or 「変更しました」 for
// more. A decision has no undo (decide_candidate has no reverse), so its bar
// only announces.
function announce(saved, place) {
  const fields = Object.keys(saved.changed);
  if (fields.length === 0) return;
  const root = place && document.getElementById(place.root);
  const left =
    place?.root === "list" && !root?.querySelector(place.selector) && saved.changed.status;
  const text = {};
  if (left || saved.decided) {
    const status = saved.changed.status.to;
    const where = shownIn(status, { doujinshi: !saved.book });
    text.label = fillLabel(
      fillLabel(t("moved"), "status", t(`status.${status}`)),
      "place",
      t(where),
    );
  } else {
    text.labelKey = fields.length > 1 ? "undoBar.edited" : `undoBar.${fields[0]}`;
  }
  const undo = saved.decided
    ? null
    : async () => {
        await undoSave(saved);
        try {
          await hooks.refresh();
        } finally {
          returnFocus(place);
        }
        await hooks.send();
      };
  hooks.saved({ title: saved.label, ...text, undo });
}

// 「カゴから出す」 (D5): the copy leaves the cart through cart.js's toggleCart,
// back to its status before the cart, with the cart store's bookkeeping.
// The sheet stays open and is drawn again from the copy's new row, with the
// status rows enabled; what it opened with is now that row, since the change
// is already queued.
async function takeOutOfCart() {
  if (!state || state.row.status !== IN_CART) return;
  const { id } = state;
  const button = $("#edit-sheet fieldset.status button.out");
  button.disabled = true;
  try {
    if ((await toggleCart(state.row)) === null) return;
  } finally {
    button.disabled = false;
  }
  // The take-out is sent even if the sheet closes during the redraw.
  try {
    await hooks.refresh();
    const found = await editorRow(id);
    if (!found || editorOpen() !== id) return;
    state.row = found.row;
    state.source = found.source;
    state.opened.status = found.row.status;
    drawStatus();
    refreshSave();
    // The button is gone: focus moves to the copy's status, now a row.
    const chosen = $('#edit-sheet input[name="status"]:checked');
    (chosen ?? $("#edit-sheet button.cancel")).focus();
  } finally {
    await hooks.send();
  }
}

// The open editor's copy id, or null.
export const editorOpen = () => (state && $("#edit-sheet").open ? state.id : null);

// After each snapshot refresh while the sheet is open (D11). The sheet keeps
// the values it opened with, and a change elsewhere goes to 要確認 through
// the compare-and-set. A copy the refresh removed from every source (bought
// elsewhere, dismissed, deleted; on another device or in another tab) can't
// be saved: the sheet stays open, with 保存 disabled and a line saying why,
// until キャンセル. A copy that was in none to begin with (an online scan's
// pending copy) is left alone.
export async function refreshEditor() {
  const id = editorOpen();
  if (id === null || state.gone || state.source === null) return;
  const found = await editorRow(id);
  if (found?.source != null || editorOpen() !== id) return;
  state.gone = true;
  $("#edit-sheet .gone").hidden = false;
  refreshSave();
}

// Focus goes back to the copy's card; if that has gone, to the place it was
// opened from (検索's results, the scan result) while it is shown, and
// only then to the list, which those views hide.
function returnFocus(place) {
  const root = place && document.getElementById(place.root);
  const card = root?.querySelector(place.selector);
  if (card) {
    card.focus();
    return;
  }
  const fallback = root?.getClientRects().length ? root : $("#list");
  fallback.tabIndex = -1;
  fallback.focus();
}

export function initEditor(given) {
  hooks = { ...hooks, ...given };
  const dialog = $("#edit-sheet");
  const form = dialog.querySelector("form");
  form.addEventListener("change", refreshSave);
  form.addEventListener("input", refreshSave);
  dialog.querySelector("button.cancel").addEventListener("click", () => dialog.close());
  // A failure (not queued: a quota error, say) reaches the app's
  // unhandledrejection message; the button is enabled again to retry.
  dialog.querySelector("fieldset.status button.out").addEventListener("click", takeOutOfCart);
  // A 成人指定 button presses itself and releases the others (D8).
  dialog.querySelector("fieldset.rating .ratings").addEventListener("click", (event) => {
    const chosen = event.target.closest("button[data-rating]");
    if (!chosen) return;
    for (const button of dialog.querySelectorAll(".ratings button[data-rating]")) {
      button.setAttribute("aria-pressed", String(button === chosen));
    }
    drawThumbBlur();
    refreshSave();
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = dialog.querySelector("button.save");
    if (button.disabled) return;
    button.disabled = true;
    // Read before the await: Escape during the outbox write closes the
    // sheet, and the close handler sets state to null.
    const place = state.return;
    let saved = null;
    try {
      saved = await save();
    } catch (error) {
      refreshSave(); // not queued (a quota error, say): save again
      throw error;
    }
    dialog.close(saved ? "save" : "");
    if (!saved) return;
    // Focus returns after the redraw, to the copy's new card; then the bar
    // says what changed, or where a card that left the list went (D9, D10).
    try {
      await hooks.refresh();
    } finally {
      returnFocus(place);
    }
    announce(saved, place);
    await hooks.send();
  });
  dialog.addEventListener("close", () => {
    window.visualViewport?.removeEventListener("resize", fitViewport);
    window.visualViewport?.removeEventListener("scroll", fitViewport);
    const place = state?.return ?? null;
    state = null;
    if (dialog.returnValue !== "save") returnFocus(place);
  });
}
