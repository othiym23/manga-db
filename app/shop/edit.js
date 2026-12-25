// The card editor (spec client/shopping-pwa: A tap on a card opens its
// editor, The editor changes a copy's status; change shop-card-edit, design
// D1–D6). One <dialog id="edit-sheet">, reused for every card: the full
// title and the card's identifiers as text, the status as rows of radio
// inputs, メモ and a 同人誌's 成人指定. Nothing is written until 保存, which
// queues one write per changed field through the outbox, so the editor works
// offline. Text is written with textContent only.
import { snapshot } from "./cache.js";
import { labelOf } from "./cart.js";
import { applyLabels, t } from "./i18n.js";
import { issueCode, titleNodes } from "./lists.js";
import { resultCopy } from "./scan.js";
import { addLocalCopy, enqueue, setLocalStatus } from "./sync.js";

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
// list and the results from the device's rows after a write, and `send`, a
// sync pass.
let hooks = { refresh: async () => {}, send: () => {} };

// The open editor: {id, row, source, book, opened: {status}, return: {root,
// selector}}, or null when closed. `opened` holds the values the sheet opened
// with, which 保存 compares against (D3, D11).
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

// The card's identifiers, as text (D1): a book's 出版社 and シリーズ, then its
// ISBN (a magazine issue's 491 code); a 同人誌's circles, then its event. The
// cover, when the card drew one, as a thumbnail before them, blurred when the
// card's is (Claude Design's comps).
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
    ...lines.filter(([, value]) => value).map(([className, value]) => line(className, value)),
  );
  who.querySelector("img")?.remove();
  const cover = opener?.querySelector("img.cover");
  if (cover?.src) {
    const img = document.createElement("img");
    img.className = "cover";
    img.src = cover.src;
    img.alt = "";
    const blur = cover.closest("button.cover-blur");
    if (blur?.getAttribute("aria-pressed") === "false") img.classList.add("blurred");
    who.prepend(img);
  }
}

// One status row: a radio input drawn as a 44 px row, with a check on the
// chosen one (D2).
function statusRow(status, checked, disabled) {
  const row = document.createElement("label");
  row.className = "row";
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "status";
  input.value = status;
  input.checked = checked;
  input.disabled = disabled;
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
// pending copy's line 「未定（新刊）」 with none checked; else the greyed row.
// A pending copy's choice is a 新刊 decision (D6, `pending_status`), which
// plan Task 5 adds: until then its rows are drawn but not enabled.
function drawStatus() {
  const { row, book } = state;
  const status = row.status;
  const rows = $("#edit-sheet fieldset.status .rows");
  $("#edit-sheet fieldset.status .lead").hidden = status !== PENDING;
  if (!editable(status, book)) {
    rows.replaceChildren(offRow(status));
    return;
  }
  const offered = book && status !== PENDING ? [...OFFERED, OUT_OF_PRINT] : OFFERED;
  rows.replaceChildren(
    ...offered.map((value) => statusRow(value, value === status, status === PENDING)),
  );
}

// The status chosen in the sheet, or the one it opened with.
function chosenStatus() {
  return $('#edit-sheet input[name="status"]:checked')?.value ?? state.opened.status;
}

// 保存 is enabled only while something differs from what the sheet opened
// with, so opening and closing writes nothing (D3).
function changes() {
  if (!state) return {};
  const status = chosenStatus();
  return status !== state.opened.status ? { status } : {};
}

function refreshSave() {
  $("#edit-sheet button.save").disabled = Object.keys(changes()).length === 0;
}

// The sheet's height follows the visual viewport, so the on-screen keyboard
// shrinks it and the header stays in view (D1, Gate 3 fix 3).
function fitViewport() {
  const height = window.visualViewport?.height ?? window.innerHeight;
  $("#edit-sheet").style.setProperty("--edit-height", `${Math.round(height)}px`);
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
    state = {
      id: copyId,
      row,
      source,
      book,
      opened: { status: row.status },
      return: returnPlace(from),
    };
    applyLabels(dialog);
    drawTitle(row);
    drawWho(row, book, from);
    drawStatus();
    $("#edit-note").value = row.notes ?? "";
    // メモ and 成人指定 are wired by plan Tasks 4 and 6.
    $("#edit-note").readOnly = true;
    $("#edit-sheet fieldset.note .later").hidden = true;
    $("#edit-sheet fieldset.rating").hidden = true;
    refreshSave();
    fitViewport();
    window.visualViewport?.addEventListener("resize", fitViewport);
    dialog.returnValue = "";
    dialog.showModal();
    // Focus starts on キャンセル, not on a row (a stray Space would choose it).
    dialog.querySelector("button.cancel").focus();
    return true;
  } finally {
    opening = false;
  }
}

// Queues the sheet's changes (D3, D6): the status through the existing
// `status` compare-and-set, applied on the device at once (as cart.js's
// toggleCart does, a copy in no snapshot joins shop_copy).
async function save() {
  const { status } = changes();
  if (status === undefined) return false;
  const { id, row } = state;
  const from = state.opened.status;
  await enqueue("status", { id, from, to: status, label: labelOf(row) }, (tx) => {
    if (row.unlisted) addLocalCopy(tx, { ...row, status });
    else setLocalStatus(tx, id, status);
  });
  return true;
}

// The open editor's copy id, or null.
export const editorOpen = () => (state && $("#edit-sheet").open ? state.id : null);

// After each snapshot refresh while the sheet is open (D11). The sheet keeps
// the values it opened with; plan Task 6 adds the "gone" check here.
export async function refreshEditor() {
  if (!editorOpen()) return;
}

function returnFocus(place) {
  const root = place && document.getElementById(place.root);
  const card = root?.querySelector(place.selector);
  if (card) {
    card.focus();
    return;
  }
  const list = $("#list");
  list.tabIndex = -1;
  list.focus();
}

export function initEditor(given) {
  hooks = { ...hooks, ...given };
  const dialog = $("#edit-sheet");
  const form = dialog.querySelector("form");
  form.addEventListener("change", refreshSave);
  form.addEventListener("input", refreshSave);
  dialog.querySelector("button.cancel").addEventListener("click", () => dialog.close());
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = dialog.querySelector("button.save");
    if (button.disabled) return;
    button.disabled = true;
    let saved = false;
    try {
      saved = await save();
    } catch (error) {
      refreshSave(); // not queued (a quota error, say): save again
      throw error;
    }
    const place = state.return;
    dialog.close(saved ? "save" : "");
    if (!saved) return;
    // Focus returns after the redraw, to the copy's new card.
    try {
      await hooks.refresh();
    } finally {
      returnFocus(place);
    }
    await hooks.send();
  });
  dialog.addEventListener("close", () => {
    window.visualViewport?.removeEventListener("resize", fitViewport);
    const place = state?.return ?? null;
    state = null;
    if (dialog.returnValue !== "save") returnFocus(place);
  });
}
