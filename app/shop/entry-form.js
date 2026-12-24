// The 同人誌 entry form (change doujinshi-entry D13–D16; spec
// client/shopping-pwa, "A 同人誌 is entered from the market"): its own view,
// #view-doujinshi, over the synced data, so it works with no network. The
// rules are entry.js's; this module holds the view's state, draws it, keeps a
// draft in prefs as the owner types, and queues the entry (sync.js kind
// `doujinshi`). It also holds 「購入済みにする」 (D12: sync.js kind `bought`),
// its undo 「買いたいに戻す」 (undo-bought: kind `unbought`) and its date sheet, #bought-sheet, offered by the form's duplicate notice,
// the market cards and circle browsing. Part two adds the cover photo
// (D19–D22): taken with a file input, reduced (photo.js), kept in the
// `photos` store under a key the draft holds, blurred while the 成人指定 is
// adult, and queued with the entry (kind `doujinshi_cover`).
import { snapshot } from "./cache.js";
import {
  dateChoice,
  defaultStatus,
  entryPayload,
  findDuplicate,
  isAdult,
  iterationOf,
  kanaReading,
  localRows,
  noonTokyo,
  normalizeReading,
  readingProblem,
  scheduleDays,
  todayOf,
} from "./entry.js";
import { applyLabels, t } from "./i18n.js";
import { del, get, put } from "./idb.js";
import { reducePhoto, roomFor, sha256Hex } from "./photo.js";
import { markableCopy, searchCircles } from "./search.js";
import {
  applyEntry,
  applyUnbought,
  dropWaitingBought,
  enqueue,
  enqueueAll,
  setLocalStatus,
} from "./sync.js";

const $ = (selector) => document.querySelector(selector);

// prefs keys (D13–D15).
const DRAFT = "entryDraft";
const LAST_EVENT = "lastEvent";
const LOCAL_IDS = "localIds";

// The statuses an entry's copy may take (D8), in the form's order.
const STATUSES = ["pending", "want", "purchased", "shelved"];
// Circle matches shown under the search box.
const MATCHES = 8;
// The reading problems' labels (entry.js readingProblem).
const READING_PROBLEM = {
  katakana: "entry.readingKana",
  script: "entry.readingScript",
  comma: "entry.readingComma",
  trim: "entry.readingTrim",
};

// What app.js gives: show(name) shows a panel; refresh() redraws the list
// and search over the changed snapshot; send() runs a sync pass; notice(m)
// shows {key, title} in the app's status line, or clears this form's (null).
let hooks = { show: () => {}, refresh: () => {}, send: () => {}, notice: () => {} };

// The form's state, kept whole as the draft: {from, title, circles (サークル
// rows; a new one carries client_key), event (即売会_id or null), round,
// backIssue, date, rating, status, statusChosen, another (send despite the
// duplicate), photo ({key, type, sha256} of the photo in the `photos` store,
// or null: never its bytes), photoShown (an adult photo tapped clear: D22)}.
// `data` is the snapshot read when the form opened.
let state = null;
let data = null;
// The shown photo's object URL, revoked when it is replaced.
let photoUrl = null;
// The photo being reduced, so a send waits for it (and a second choice
// replaces the first in order).
let photoTaking = Promise.resolve();
let sending = false;
// The held copy the duplicate notice offers to mark bought, or null.
let duplicateCopy = null;

const today = () => todayOf(new Date());

// A double tap on 「送信」 sends one entry, but its second tap would land on
// whatever the closed form uncovers there (a market card's cart button:
// seen in the stack test). So a click inside 「送信」's place is swallowed
// for a double tap's span after the form closes on a send; a tap anywhere
// else goes through.
const DOUBLE_TAP_MS = 500;
function swallowClicksAt(rect) {
  const swallow = (event) => {
    const inside =
      event.clientX >= rect.left &&
      event.clientX <= rect.right &&
      event.clientY >= rect.top &&
      event.clientY <= rect.bottom;
    if (!inside) return;
    event.preventDefault();
    event.stopPropagation();
  };
  document.addEventListener("click", swallow, true);
  setTimeout(() => document.removeEventListener("click", swallow, true), DOUBLE_TAP_MS);
}

function el(tag, { className, text, i18n, attrs } = {}) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (i18n) {
    node.dataset.i18n = i18n;
    node.textContent = t(i18n);
  } else if (text !== undefined) {
    node.textContent = text;
  }
  for (const [name, value] of Object.entries(attrs ?? {})) node.setAttribute(name, value);
  return node;
}

// A message key, shown in `line` (an error <p>) and kept for a language
// change; null clears it.
function say(line, key) {
  if (key) line.dataset.errorKey = key;
  else delete line.dataset.errorKey;
  line.textContent = key ? t(key) : "";
}

async function readData() {
  const [circles, standIns, events, iterations, ratings, books, wanted] = await Promise.all(
    [
      "サークル",
      "stand_in_circle",
      "即売会",
      "即売会_回次",
      "成人指定",
      "同人誌_一覧",
      "doujinshi_purchase_list",
    ].map(snapshot),
  );
  return { circles, standIns, events, iterations, ratings, books, wanted };
}

function saveDraft() {
  put("prefs", state, DRAFT).catch(() => {});
}

// The iteration typed, and the date control it gives (D14). A 既刊's event
// is its debut, not where it is bought, so its date is any date (D8).
function dateControl() {
  const iteration =
    state.backIssue || state.event == null || !state.round
      ? null
      : iterationOf(data.iterations, state.event, state.round);
  return dateChoice(scheduleDays(iteration), today());
}

// The event or 回次 changed: the date is chosen again, and the status
// follows it until the owner chooses one. A 既刊's date is its purchase
// date, which its debut event says nothing about, so it stays (D8).
function eventChanged() {
  if (state.backIssue) return;
  state.date = dateControl().chosen;
  dateChanged();
}

function dateChanged() {
  if (!state.statusChosen) state.status = defaultStatus(state.date, today());
}

// Opens the form: with a draft, as it was (D13); else fresh, with the event
// last used on the device and `circleId` chosen. `from` is the panel to
// return to.
export async function openEntryForm({ circleId = null, from = "list" } = {}) {
  data = await readData();
  const draft = await get("prefs", DRAFT);
  if (draft && circleId == null) {
    // A tap's clear view lasts while the form is open; reopened, an adult
    // photo is blurred again.
    state = { photo: null, ...draft, photoShown: false };
  } else {
    // Opened from a circle, the form starts fresh, and the next save
    // replaces the draft: its photo goes with it, or nothing would ever
    // delete it from `photos`.
    if (draft?.photo) del("photos", draft.photo.key).catch(() => {});
    const last = (await get("prefs", LAST_EVENT)) ?? null;
    const held = last && data.events.some((e) => e.id === last.即売会_id);
    const circle = data.circles.find((c) => c.id === circleId);
    state = {
      from,
      title: "",
      circles: circle ? [circle] : [],
      event: held ? last.即売会_id : null,
      round: held ? String(last.回次) : "",
      backIssue: false,
      date: today(),
      rating: null,
      status: "purchased",
      statusChosen: false,
      another: false,
      photo: null,
      photoShown: false,
    };
    eventChanged();
  }
  sending = false;
  hooks.notice(null);
  closeNewCircle();
  $("#entry-circle-query").value = "";
  $("#entry-photo-input").value = "";
  say($("#entry-error"), null);
  say($("#entry-photo-error"), null);
  draw();
  await showPhoto();
  hooks.show("doujinshi");
}

function draw() {
  $("#entry-title").value = state.title;
  drawCircles();
  drawEvent();
  $("#entry-back-issue").checked = state.backIssue;
  drawDate();
  drawRating();
  drawStatus();
  drawPhoto();
  $("#entry-duplicate").hidden = true;
  $("#entry-send").disabled = sending;
}

function drawCircles() {
  const chosen = state.circles.map((circle, i) => {
    const li = el("li", { text: circle.優先名称 });
    const remove = el("button", {
      className: "remove",
      text: "×",
      attrs: { type: "button", "data-index": String(i), "data-i18n-label": "entry.removeCircle" },
    });
    remove.setAttribute("aria-label", t("entry.removeCircle"));
    li.append(" ", remove);
    return li;
  });
  $("#entry-chosen").replaceChildren(...chosen);
  drawMatches();
}

function drawMatches() {
  const query = $("#entry-circle-query").value;
  const taken = new Set(state.circles.map((c) => c.client_key ?? c.id));
  const found = searchCircles(query, data.circles, data.standIns)
    .filter((c) => !taken.has(c.client_key ?? c.id))
    .slice(0, MATCHES);
  $("#entry-circle-matches").replaceChildren(
    ...found.map((circle) => {
      const button = el("button", {
        attrs: { type: "button", "data-circle-id": String(circle.id) },
      });
      button.append(el("span", { text: circle.優先名称 }));
      if (circle.優先名称の読み) {
        button.append(" ", el("span", { className: "reading", text: circle.優先名称の読み }));
      }
      const li = el("li");
      li.append(button);
      return li;
    }),
  );
}

function drawEvent() {
  const select = $("#entry-event");
  const events = [...data.events].sort((a, b) =>
    String(a.優先名称の読み ?? a.優先名称).localeCompare(String(b.優先名称の読み ?? b.優先名称), "ja"),
  );
  select.replaceChildren(
    el("option", { i18n: "entry.noEvent", attrs: { value: "" } }),
    ...events.map((e) => el("option", { text: e.優先名称, attrs: { value: String(e.id) } })),
  );
  select.value = state.event == null ? "" : String(state.event);
  $("#entry-round").value = state.round;
}

function drawDate() {
  const control = dateControl();
  const days = $("#entry-day");
  const input = $("#entry-date");
  const byDay = control.mode === "days";
  days.hidden = !byDay;
  input.hidden = byDay;
  if (byDay) {
    const list = control.days.includes(state.date) ? control.days : [...control.days, state.date];
    days.replaceChildren(...list.map((d) => el("option", { text: d, attrs: { value: d } })));
    days.value = state.date;
  } else {
    input.value = state.date ?? "";
  }
  $("#entry-date-label").htmlFor = byDay ? "entry-day" : "entry-date";
}

function drawRating() {
  const ratings = [...data.ratings].sort(
    (a, b) => a.jpro_code.localeCompare(b.jpro_code) || a.name.localeCompare(b.name),
  );
  $("#entry-rating .buttons").replaceChildren(
    ...ratings.map((r) =>
      el("button", {
        text: r.informal_name,
        attrs: {
          type: "button",
          "data-rating": r.name,
          "aria-pressed": String(r.name === state.rating),
        },
      }),
    ),
  );
}

function drawStatus() {
  $("#entry-status .buttons").replaceChildren(
    ...STATUSES.map((status) =>
      el("button", {
        i18n: `status.${status}`,
        attrs: {
          type: "button",
          "data-status": status,
          "aria-pressed": String(status === state.status),
        },
      }),
    ),
  );
}

// The photo (D22): shown in .photo, a button labelled 「写真を表示」, with
// class `adult` while the 成人指定 is adult and the owner hasn't tapped it
// clear; hidden with no photo.
function drawPhoto() {
  const button = $("#entry-photo");
  button.hidden = !state.photo;
  const adult = Boolean(state.photo) && isAdult(state.rating, data.ratings);
  button.classList.toggle("adult", adult && !state.photoShown);
  button.setAttribute("aria-pressed", String(Boolean(state.photoShown)));
}

// Puts the draft's photo in the button's img, from the `photos` store. A
// photo the store no longer holds is dropped from the draft.
async function showPhoto() {
  const img = $("#entry-photo img");
  if (photoUrl) URL.revokeObjectURL(photoUrl);
  photoUrl = null;
  const stored = state.photo ? await get("photos", state.photo.key) : null;
  if (state.photo && !stored) {
    state.photo = null;
    saveDraft();
  }
  if (stored) {
    photoUrl = URL.createObjectURL(new Blob([stored.bytes], { type: stored.type }));
    img.src = photoUrl;
  } else {
    img.removeAttribute("src");
  }
  drawPhoto();
}

// A photo chosen (D19): reduced, refused when it leaves no room to spare or
// can't be read, else kept in `photos` under a new key, replacing the one
// before. The 成人指定's clear view is reset (D22).
async function takePhoto(file) {
  const line = $("#entry-photo-error");
  const form = state;
  if (!form) return;
  // a photo reduced for this form stays with it
  say(line, null);
  let reduced;
  try {
    reduced = await reducePhoto(file);
  } catch {
    say(line, "entry.photoUnreadable");
    return;
  }
  if (!(await roomFor(reduced.bytes))) {
    say(line, "entry.photoNoRoom");
    return;
  }
  if (state !== form) return; // the form was left (or reopened) meanwhile
  const photo = {
    key: crypto.randomUUID(),
    type: reduced.type,
    sha256: await sha256Hex(reduced.bytes),
  };
  try {
    await put("photos", { type: reduced.type, bytes: reduced.bytes }, photo.key);
  } catch {
    // QuotaExceededError, or any failed write: keep no photo.
    del("photos", photo.key).catch(() => {});
    if (state === form) say(line, "entry.photoNoRoom");
    return;
  }
  if (state !== form) {
    del("photos", photo.key).catch(() => {});
    return;
  }
  const before = state.photo;
  state.photo = photo;
  state.photoShown = false;
  changed();
  if (before) del("photos", before.key).catch(() => {});
  await showPhoto();
}

// 「新しいサークル…」 (D13): name, reading and romanized name inline.
function closeNewCircle() {
  $("#entry-new").hidden = true;
  $("#entry-new-circle").setAttribute("aria-expanded", "false");
  for (const id of ["#entry-new-name", "#entry-new-reading", "#entry-new-romaji"]) {
    $(id).value = "";
  }
  say($("#entry-new .error"), null);
}

const newCircleTyped = () =>
  !$("#entry-new").hidden &&
  ["#entry-new-name", "#entry-new-reading", "#entry-new-romaji"].some((id) => $(id).value.trim());

// Adds the typed new circle to the chosen ones, or says what is missing;
// true when added.
function addNewCircle() {
  const line = $("#entry-new .error");
  const name = $("#entry-new-name").value.trim();
  const reading = normalizeReading($("#entry-new-reading").value);
  if (!name) {
    say(line, "entry.circleNameNeeded");
    return false;
  }
  const problem = readingProblem(reading);
  if (problem) {
    say(line, READING_PROBLEM[problem]);
    return false;
  }
  const romaji = $("#entry-new-romaji").value.trim();
  state.circles.push({
    client_key: crypto.randomUUID(),
    優先名称: name,
    優先名称の読み: reading,
    優先名称_ローマ字読み形: romaji || null,
  });
  closeNewCircle();
  changed();
  drawCircles();
  return true;
}

// Any change the owner makes: kept as the draft, and a duplicate shown
// before is set aside.
function changed() {
  state.another = false;
  $("#entry-duplicate").hidden = true;
  saveDraft();
}

// The checks made on the device (spec: a title, a 成人指定, each new
// circle's reading, a 回次 above zero with an event, a date); the first
// failing one's message key, or null.
function problemOf() {
  if (!state.title.trim()) return "entry.titleNeeded";
  for (const circle of state.circles) {
    if (circle.client_key && readingProblem(normalizeReading(circle.優先名称の読み))) {
      return "entry.readingKana";
    }
  }
  if (state.event != null && !(Number.isInteger(Number(state.round)) && Number(state.round) > 0)) {
    return "entry.roundNeeded";
  }
  if (!state.date) return "entry.dateNeeded";
  if (!state.rating) return "entry.ratingNeeded";
  return null;
}

// D16: a held 同人誌 like the entry, shown with its status; 「購入済みにする」
// for its `want` or `pending` copy (D12, with the form's date), and
// 「別の同人誌として登録」, which sends the entry anyway.
function showDuplicate(book) {
  const box = $("#entry-duplicate");
  const statuses = (book.item_statuses ?? []).map((s) => t(`status.${s}`)).join(" · ");
  const text = el("p");
  text.append(el("span", { className: "title", text: book.title }));
  if (statuses) text.append(" ", el("span", { className: "status", text: statuses }));
  const parts = [text];
  if (book.所蔵) parts.push(el("p", { className: "owned", i18n: "ownedAlready" }));
  const local = new Map(data.wanted.map((row) => [row.個別資料_id, row.status]));
  duplicateCopy = markableCopy(book, local);
  if (duplicateCopy) {
    parts.push(
      el("button", { className: "bought", i18n: "markBought", attrs: { type: "button" } }),
    );
  }
  parts.push(
    el("button", { className: "another", i18n: "addAsAnother", attrs: { type: "button" } }),
  );
  box.replaceChildren(...parts);
  box.hidden = false;
}

// Local ids for the rows shown until the next snapshot (D15): negative, from
// a prefs counter. A new circle already on the device keeps its id.
async function localIds(payload) {
  let next = (await get("prefs", LOCAL_IDS)) ?? -1;
  const take = () => next--;
  const ids = { 同人誌_id: take(), 個別資料_id: take(), circles: {} };
  for (const circle of state.circles) {
    if (!circle.client_key) continue;
    ids.circles[circle.client_key] = circle.id ?? take();
  }
  await put("prefs", next, LOCAL_IDS);
  return ids;
}

async function submit() {
  if (sending) return;
  // A photo still being reduced is waited for; `sending` meanwhile, so a
  // double tap's second tap finds it set and does nothing.
  sending = true;
  try {
    await photoTaking;
  } finally {
    sending = false;
  }
  if (!state) return;
  const line = $("#entry-error");
  if (newCircleTyped() && !addNewCircle()) {
    say(line, $("#entry-new .error").dataset.errorKey ?? null);
    return;
  }
  const problem = problemOf();
  say(line, problem);
  if (problem) return;
  const first = state.circles[0];
  const duplicate = state.another
    ? null
    : findDuplicate(
        { title: state.title, firstCircle: first ? (first.id ?? first.client_key) : null },
        data.books,
        data.standIns,
      );
  if (duplicate) {
    showDuplicate(duplicate);
    return;
  }
  sending = true;
  $("#entry-send").disabled = true;
  try {
    const event = data.events.find((e) => e.id === state.event);
    const payload = entryPayload({
      title: state.title,
      成人指定: state.rating,
      status: state.status,
      date: state.date,
      backIssue: state.backIssue,
      circles: state.circles,
      event: event ? { 即売会: event.優先名称, 回次: state.round } : null,
    });
    const ids = await localIds(payload);
    const rows = localRows(payload, ids, data);
    // A 既刊's event is its debut, not the event the owner is at (D8).
    const lastEvent =
      event && !state.backIssue ? { 即売会_id: event.id, 回次: Number(state.round) } : null;
    const meta = { label: payload.title, ids, rows };
    // The photo goes with its entry, just after it, and is put under its key
    // in the same transaction (D20).
    const { photo } = state;
    const stored = photo ? await get("photos", photo.key) : null;
    const entryOp = crypto.randomUUID();
    const items = [{ kind: "doujinshi", payload, meta, op_id: entryOp }];
    if (stored) {
      items.push({
        kind: "doujinshi_cover",
        // The local id, so the photo is drawn as the device's row's cover
        // until the snapshot replaces it (shop-doujinshi-covers D4).
        meta: { ids: { 同人誌_id: ids.同人誌_id } },
        payload: {
          entry_op_id: entryOp,
          photo_key: photo.key,
          mime: photo.type,
          sha256: photo.sha256,
          label: payload.title,
        },
      });
    }
    await enqueueAll(
      items,
      (tx, [entry]) => {
        applyEntry(tx, entry.payload, entry);
        if (stored) tx.objectStore("photos").put(stored, photo.key);
        const prefs = tx.objectStore("prefs");
        if (lastEvent) prefs.put(lastEvent, LAST_EVENT);
        prefs.delete(DRAFT);
      },
      stored ? ["photos"] : [],
    );
    const { from } = state;
    state = null;
    swallowClicksAt($("#entry-send").getBoundingClientRect());
    hooks.show(from);
    // The photo gone from the device: the entry went without it, and the
    // status line (a polite live region) says so until the next entry
    // starts (doujinshi-photo-fixes D2, #515).
    if (photo && !stored) hooks.notice({ key: "entry.photoLost", title: payload.title });
    hooks.refresh();
    hooks.send();
  } finally {
    sending = false;
    $("#entry-send").disabled = false;
  }
}

// 「購入済みにする」 (D12): queues the copy's compare-and-set from the status
// shown to `purchased`, with `date` at noon in Japan (D8) as its purchase
// date and no 購入, and shows it at once: the copy leaves the market and
// circle browsing counts it owned. Never for a copy still waiting to be sent
// (a local id, D15): its callers don't offer it. Writes no lastEvent: the
// date is a purchase date, as a 既刊's is. Resolves true once queued, false
// for a repeat tap or no date (undo-bar D4).
const marking = new Set();
export async function markBought(row, date) {
  const id = row.個別資料_id;
  if (marking.has(id) || !date) return false;
  marking.add(id);
  try {
    await enqueue(
      "bought",
      { id, from: row.status, to: "purchased", purchase_date: noonTokyo(date), label: row.title },
      (tx) => setLocalStatus(tx, id, "purchased"),
    );
  } finally {
    marking.delete(id);
  }
  hooks.refresh();
  hooks.send();
  return true;
}

// 「買いたいに戻す」 (undo-bought D1–D3, D5): puts `row`'s copy
// ({個別資料_id, title}, search.js undoableCopy) back to `want` with no
// purchase date, and shows it at once: the 同人誌 is wanted again, with
// 「購入済みにする」, and its card is back at the market. When the copy's
// 「購入済みにする」 write is still waiting to be sent, that write is dropped
// instead and nothing is queued (D5); else kind `unbought` is queued. No
// sheet: 「購入済みにする」 undoes it.
const unmarking = new Set();
export async function unmarkBought(row) {
  const id = row.個別資料_id;
  if (unmarking.has(id)) return;
  unmarking.add(id);
  try {
    if (!(await dropWaitingBought(id))) {
      await enqueue("unbought", { id, label: row.title }, (tx) => applyUnbought(tx, { id }));
    }
  } finally {
    unmarking.delete(id);
  }
  hooks.refresh();
  hooks.send();
}

// The sheet's date, prefilled as the form's (D12, D14): from the event last
// used on the device, today when it is one of its days, else its first day;
// with no schedule or no event, today. A 既刊's debut event is never the
// event last used (D8), so it never decides this date.
async function boughtDate() {
  const [iterations, last] = await Promise.all([snapshot("即売会_回次"), get("prefs", LAST_EVENT)]);
  const iteration = last ? iterationOf(iterations, last.即売会_id, last.回次) : null;
  return dateChoice(scheduleDays(iteration), today()).chosen;
}

// #bought-sheet for `row` ({個別資料_id, status, title}): the date, then
// 「購入済みにする」 marks it bought; キャンセル or Escape does nothing.
// `onMarked(row)` is called once the mark is queued: the market card passes
// it to show the undo bar; circle browsing passes nothing (undo-bar D4).
// `boughtOpening` is set before the date's IndexedDB read, so a second tap
// while one sheet is opening does nothing: two close listeners would mark
// both copies bought on one confirm (final review L-b).
let boughtOpening = false;

export async function openBoughtSheet(row, { onMarked } = {}) {
  const dialog = $("#bought-sheet");
  if (dialog.open || boughtOpening) return;
  boughtOpening = true;
  try {
    $("#bought-sheet-title").textContent = row.title ?? "";
    $("#bought-date").value = await boughtDate();
    applyLabels(dialog);
    dialog.returnValue = "";
    dialog.addEventListener(
      "close",
      () => {
        if (dialog.returnValue !== "confirm") return;
        markBought(row, $("#bought-date").value).then((queued) => {
          if (queued) onMarked?.(row);
        });
      },
      { once: true },
    );
    dialog.showModal();
  } finally {
    boughtOpening = false; // once shown, dialog.open guards
  }
}

// Leaves the form for the panel it was opened from, dropping the draft
// (キャンセル, or the held copy marked bought instead).
function leave() {
  const from = state?.from ?? "list";
  const photo = state?.photo;
  state = null;
  del("prefs", DRAFT).catch(() => {});
  if (photo) del("photos", photo.key).catch(() => {});
  hooks.show(from);
}

export function initEntryForm(given) {
  hooks = { ...hooks, ...given };
  const form = $("#entry-form");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });
  $("#entry-cancel").addEventListener("click", leave);
  $("#entry-title").addEventListener("input", (event) => {
    state.title = event.target.value;
    changed();
  });
  $("#entry-circle-query").addEventListener("input", drawMatches);
  $("#entry-circle-matches").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-circle-id]");
    if (!button) return;
    const id = Number(button.dataset.circleId);
    const circle = data.circles.find((c) => c.id === id);
    if (!circle) return;
    state.circles.push(circle);
    $("#entry-circle-query").value = "";
    changed();
    drawCircles();
  });
  $("#entry-chosen").addEventListener("click", (event) => {
    const button = event.target.closest("button.remove");
    if (!button) return;
    state.circles.splice(Number(button.dataset.index), 1);
    changed();
    drawCircles();
  });
  $("#entry-new-circle").addEventListener("click", () => {
    if ($("#entry-new").hidden) {
      $("#entry-new").hidden = false;
      $("#entry-new-circle").setAttribute("aria-expanded", "true");
      $("#entry-new-name").focus();
    } else {
      closeNewCircle();
    }
  });
  $("#entry-new-add").addEventListener("click", addNewCircle);
  // Hiragana becomes katakana as it is typed (D10), but never inside an
  // IME composition, which a rewrite of the value would break.
  const reading = $("#entry-new-reading");
  const convert = () => {
    const value = kanaReading(reading.value);
    if (value !== reading.value) reading.value = value;
  };
  reading.addEventListener("input", (event) => {
    if (!event.isComposing) convert();
  });
  reading.addEventListener("compositionend", convert);
  $("#entry-event").addEventListener("change", (event) => {
    state.event = event.target.value === "" ? null : Number(event.target.value);
    eventChanged();
    changed();
    draw();
  });
  $("#entry-round").addEventListener("input", (event) => {
    state.round = event.target.value.trim();
    eventChanged();
    changed();
    drawDate();
    drawStatus();
  });
  // 「既刊」 clears the event: it is chosen only when the event the book was
  // first sold at is known (D8; Gate 2 answer 1), and stays on when it is.
  $("#entry-back-issue").addEventListener("change", (event) => {
    state.backIssue = event.target.checked;
    if (state.backIssue) {
      state.event = null;
      state.round = "";
    } else {
      eventChanged(); // the date follows the event again
    }
    changed();
    drawEvent();
    drawDate();
    drawStatus();
  });
  for (const id of ["#entry-day", "#entry-date"]) {
    $(id).addEventListener("change", (event) => {
      state.date = event.target.value;
      dateChanged();
      changed();
      drawStatus();
    });
  }
  $("#entry-date").addEventListener("input", (event) => {
    state.date = event.target.value;
    dateChanged();
    changed();
    drawStatus();
  });
  $("#entry-rating").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-rating]");
    if (!button) return;
    if (button.dataset.rating !== state.rating) state.photoShown = false; // D22
    state.rating = button.dataset.rating;
    changed();
    drawRating();
    drawPhoto();
  });
  // No `capture`: iOS offers the camera and the photo library (D19).
  $("#entry-photo-input").addEventListener("change", (event) => {
    const [file] = event.target.files ?? [];
    if (!file) return;
    photoTaking = photoTaking.then(() => takePhoto(file)).catch(() => {});
  });
  // A tap shows an adult photo clear, and another blurs it again (D22).
  $("#entry-photo").addEventListener("click", () => {
    state.photoShown = !state.photoShown;
    drawPhoto();
  });
  $("#entry-status").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-status]");
    if (!button) return;
    state.status = button.dataset.status;
    state.statusChosen = true;
    changed();
    drawStatus();
  });
  $("#entry-duplicate").addEventListener("click", (event) => {
    if (event.target.closest("button.bought") && duplicateCopy) {
      // The held one instead (D16): no entry is queued.
      const copy = duplicateCopy;
      const { date } = state;
      duplicateCopy = null;
      leave();
      markBought(copy, date);
      return;
    }
    if (!event.target.closest("button.another")) return;
    state.another = true;
    submit();
  });
  applyLabels(form);
}
