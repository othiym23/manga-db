// Title search (spec client/shopping-pwa: Search by title; design D8), and
// circle search and browsing (Browse circles). Title search reads only what
// is on the device: the snapshot's listed copies (shop_copy), pending copies
// (shop_pending_copy, D17), owned volumes (isbn_holding), 同人誌 (同人誌_一覧)
// and the adds (adds.js). Circle search mirrors circle_or_title_lookup's
// circle match over the cached サークル, so it works offline. Results are
// built with textContent only; a listed or pending copy is shown as the
// list's card, with its cart button (#268).
import { coverNode } from "./cover.js";
import { addCreators } from "./creators.js";
import { applyLabels, currentLang } from "./i18n.js";
import {
  addImage,
  editable,
  isLocalCopy,
  MARKABLE_BOUGHT,
  renderCard,
  rowImages,
  titleNodes,
} from "./lists.js";

// The owned set, as the schema's is_owned() defines it (and scan.js).
const OWNED = new Set(["purchased", "shelved", "boxed", "stored", "superseded"]);

// NFKC, then lower case: full-width letters and digits match half-width
// ones, and case is ignored.
export const fold = (text) => String(text ?? "").normalize("NFKC").toLowerCase();

const collator = new Intl.Collator("ja", { numeric: true });
const byText = (a, b) => collator.compare(a ?? "", b ?? "");

// Results sort by title, then volume (巻次 in numeric order), then source and
// key, so equal titles always come out in one order.
function byResult(a, b) {
  return (
    byText(a.title, b.title) ||
    byText(a.volume, b.volume) ||
    byText(a.source, b.source) ||
    byText(String(a.key), String(b.key))
  );
}

// Match = {source: "copy" | "owned" | "doujinshi" | "add", key, title,
// volume, isbn, status, reason, row, holding, book, undo}; `holding` is an
// owned match's isbn_holding row and `book` a 同人誌's 同人誌_一覧 row, for
// their images (shop-doujinshi-covers D7); `undo` is a 同人誌's
// undoableCopy (undo-bought D1); `row` is a copy's shop_copy row (a
// pending copy's is marked `unlisted`, as scan.js marks its own, so the cart
// adds it to the device's shop_copy). `status` is the copy's status, "owned", a
// 同人誌's (doujinshiState: "owned", its wanted status, or "none"), or the
// add's state (adds.js: unsent, queued, added, kept, refused); `reason` is a
// kept add's reason.
//
// sources: {copies: shop_copy rows, pending: shop_pending_copy rows,
// holdings: isbn_holding rows, books: 同人誌_一覧 rows, wanted:
// doujinshi_purchase_list rows, adds: as adds.js knownAdds()}. A pending copy
// also in `copies` (put in the cart on this device) is shown from there,
// once. A holding is a match only when one of its copies is owned: its listed
// and pending copies are already among the others.
export function searchTitles(
  query,
  { copies = [], pending = [], holdings = [], books = [], wanted = [], adds = [] },
) {
  const needle = fold(query).trim();
  if (needle === "") return [];
  const hit = (title) => fold(title).includes(needle);
  const matches = [];
  const listed = new Set(copies.map((row) => row["個別資料_id"]));
  const unlisted = pending
    .filter((row) => !listed.has(row["個別資料_id"]))
    .map((row) => ({ ...row, unlisted: true }));
  for (const row of [...copies, ...unlisted]) {
    if (!hit(row["著作の優先タイトル"])) continue;
    matches.push({
      source: "copy",
      key: row["個別資料_id"],
      title: row["著作の優先タイトル"],
      volume: row["巻次"] ?? null,
      isbn: row.isbn ?? null,
      status: row.status,
      reason: null,
      row,
    });
  }
  for (const row of holdings) {
    if (!hit(row["著作の優先タイトル"])) continue;
    if (!(row.item_statuses ?? []).some((status) => OWNED.has(status))) continue;
    matches.push({
      source: "owned",
      key: row["体現形_id"],
      title: row["著作の優先タイトル"],
      volume: row["巻次"] ?? null,
      isbn: row.isbn ?? null,
      status: "owned",
      reason: null,
      holding: row,
    });
  }
  const local = localStatuses(wanted);
  for (const row of books) {
    if (!hit(row.title)) continue;
    const { state, status } = doujinshiState(row, local);
    matches.push({
      source: "doujinshi",
      key: row["同人誌_id"],
      title: row.title,
      volume: null,
      isbn: null,
      status: state === "owned" ? "owned" : (status ?? "none"),
      reason: null,
      book: row,
      undo: undoableCopy(row, local),
      edit: editCopy(row, wanted),
    });
  }
  for (const add of adds) {
    if (!add.title || !hit(add.title)) continue;
    matches.push({
      source: "add",
      key: add.op_id,
      title: add.title,
      volume: null,
      isbn: add.isbn ?? null,
      status: add.state,
      reason: add.reason ?? null,
    });
  }
  return matches.sort(byResult);
}

// The label key for a match's status.
export function statusKey({ source, status }) {
  if (source === "owned" || status === "owned") return "owned";
  if (source === "doujinshi" && status === "none") return "notInCollection";
  if (source === "add") return `addState.${status}`;
  return `status.${status}`;
}

function line(className, text, key) {
  const p = document.createElement("p");
  p.className = className;
  if (key) p.dataset.i18n = key;
  else p.textContent = text;
  return p;
}

// 「買いたいに戻す」 for `copy` (undoableCopy's): button.unbought with the
// copy's data-copy-id (undo-bought D1).
function unboughtButton(copy) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "unbought";
  button.dataset.i18n = "unmarkBought";
  button.dataset.copyId = String(copy["個別資料_id"]);
  return button;
}

// A row's images (shop-doujinshi-covers D2, D6, D7): its text moves into
// div.text, with the cover before it and the mark after, read from the
// device, else from the network without saving (lists.js addImage); an add
// with an ISBN has cover.js coverNode's fixed box instead, online only.
// data-images="settled" once each image is drawn or found missing.
function withImages(li, kind, row, isbn = null) {
  const text = document.createElement("div");
  text.className = "text";
  text.append(...li.childNodes);
  li.append(text);
  if (kind === "add") {
    if (isbn) li.prepend(coverNode(isbn));
    li.dataset.images = "settled";
    return;
  }
  const { cover, mark, adult, doujinshiId } = rowImages(kind, row);
  Promise.allSettled([
    addImage(li, cover, "cover", { network: true, adult, doujinshiId }),
    addImage(li, mark, "mark", { network: true }),
  ]).then(() => {
    li.dataset.images = "settled";
  });
}

const IMAGE_ROWS = { owned: "holding", doujinshi: "book" };

// One <li> per match: data-source, data-status, and the copy id, 体現形 id or
// op id; the title and volume, the ISBN when there is one, and the status; a
// 同人誌 with a `purchased` copy, 「買いたいに戻す」 (undo-bought D1); its
// images (withImages). A listed copy's <li> holds its card instead (lists.js
// renderCard, #268).
export function renderResults(matches) {
  const items = matches.map((match) => {
    const li = document.createElement("li");
    li.dataset.source = match.source;
    li.dataset.status = match.status;
    if (match.source === "copy") li.dataset.copyId = String(match.key);
    if (match.row) {
      li.append(renderCard(match.row));
      return li;
    }
    if (match.source === "owned") li.dataset.manifestationId = String(match.key);
    if (match.source === "doujinshi") li.dataset.doujinshiId = String(match.key);
    if (match.source === "add") li.dataset.opId = match.key;
    // The 巻次 kept with the title's end (ui-audit-rules D3).
    const titleLine = line("title");
    titleLine.replaceChildren(...titleNodes(match.title, match.volume));
    li.append(titleLine);
    if (match.holding) addCreators(li, match.holding);
    if (match.isbn) li.append(line("isbn", match.isbn));
    li.append(line("status", null, statusKey(match)));
    if (match.reason) li.append(line("reason", null, `reason.${match.reason}`));
    if (match.undo) li.append(unboughtButton(match.undo));
    if (match.edit != null) markEditable(li, match.edit);
    applyLabels(li);
    withImages(li, match.source, match[IMAGE_ROWS[match.source]], match.isbn);
    return li;
  });
  return items;
}

// Circles (spec client/shopping-pwa: Browse circles) -----------------------

// The statuses doujinshi_purchase_list lists: a 同人誌 copy in one is wanted.
const WANTED = new Set([
  "pending",
  "research",
  "queued",
  "want",
  "in cart",
  "proxy request",
  "ordered",
]);

// 個別資料_id → status from doujinshi_purchase_list rows. The device's copy
// carries the queued writes (sync.js), which 同人誌_一覧's arrays do not.
const localStatuses = (wanted) =>
  new Map(wanted.map((row) => [row["個別資料_id"], row.status]));

// A 同人誌_一覧 row as {state: "owned" | "wanted" | "neither", status?,
// copyId?}: owned when any copy is (所蔵, or a local status in the owned
// set), else wanted with the first wanted copy's status and id, in copy
// order. 所蔵 is read only when the device has no status for any of the
// row's copies: a copy put back to 買いたい on the device (undo-bought D3)
// is still owned in a row read before it.
function devicesStatuses(row, local) {
  const ids = row["個別資料_id"] ?? [];
  return (row.item_statuses ?? []).map((status, i) => local.get(ids[i]) ?? status);
}

export function doujinshiState(row, local = new Map()) {
  const ids = row["個別資料_id"] ?? [];
  const statuses = devicesStatuses(row, local);
  const held = ids.some((id) => local.has(id)) ? false : row["所蔵"];
  if (held || statuses.some((status) => OWNED.has(status))) return { state: "owned" };
  const i = statuses.findIndex((s) => WANTED.has(s));
  return i >= 0 ? { state: "wanted", status: statuses[i], copyId: ids[i] } : { state: "neither" };
}

// The copy a 同人誌's 検索 row opens in the card editor (shop-card-edit
// D4a): its copy in doujinshi_purchase_list (`wanted`), the lowest copy
// number when there are several, as a 個別資料_id; or null for a 同人誌 with
// none there (owned only), or one whose copy is still waiting to be sent.
export function editCopy(row, wanted = []) {
  const ids = wanted
    .filter((copy) => copy["同人誌_id"] === row["同人誌_id"])
    .map((copy) => copy["個別資料_id"])
    .filter((id) => !isLocalCopy(id))
    .sort((a, b) => a - b);
  return ids[0] ?? null;
}

// A 同人誌 row that opens the card editor for copy `id` (D4a).
function markEditable(li, id) {
  li.dataset.editCopy = String(id);
  editable(li);
}

// The copy 「購入済みにする」 is offered for (doujinshi-entry D12), as
// {個別資料_id, status, title}, or null: a `want` or `pending` copy the
// server knows (not one still waiting to be sent, D15).
export function markableCopy(row, local = new Map()) {
  const { status, copyId } = doujinshiState(row, local);
  if (!MARKABLE_BOUGHT.includes(status) || copyId == null || isLocalCopy(copyId)) return null;
  return { 個別資料_id: copyId, status, title: row.title };
}

// The copy 「買いたいに戻す」 is offered for (undo-bought D1, D6), as
// {個別資料_id, title}, or null: the first `purchased` copy in copy order,
// by the device's status where it has one, of a 同人誌 the server knows (not
// one still waiting to be sent, D15). A `shelved` copy never offers it.
export function undoableCopy(row, local = new Map()) {
  if (row?.["同人誌_id"] == null || isLocalCopy(row["同人誌_id"])) return null;
  const ids = row["個別資料_id"] ?? [];
  const i = devicesStatuses(row, local).findIndex((status) => status === "purchased");
  if (i < 0 || isLocalCopy(ids[i])) return null;
  return { 個別資料_id: ids[i], title: row.title };
}

const circleKey = (circle) => circle["優先名称の読み"] ?? circle["優先名称"];

// The cached サークル whose 優先名称, reading or romanized name contains the
// query, both sides NFKC-normalized and lower-cased, as
// circle_or_title_lookup matches them. Stand-in circles (stand_in_circle
// rows) never match. Sorted by reading, then name and id.
export function searchCircles(query, circles, standIns = []) {
  const wanted = fold(query).trim();
  if (wanted === "") return [];
  const skip = new Set(standIns.map((row) => row["サークル_id"]));
  return circles
    .filter(
      (circle) =>
        !skip.has(circle.id) &&
        [circle["優先名称"], circle["優先名称の読み"], circle["優先名称_ローマ字読み形"]].some(
          (name) => name != null && fold(name).includes(wanted),
        ),
    )
    .sort(
      (a, b) =>
        byText(circleKey(a), circleKey(b)) ||
        byText(a["優先名称"], b["優先名称"]) ||
        a.id - b.id,
    );
}

// A circle's 同人誌 as {row, state, status?}, by title then id. books:
// 同人誌_一覧 rows (or circle_or_title_lookup's, the same shape); wanted:
// doujinshi_purchase_list rows.
export function circleBooks(circleId, { books = [], wanted = [] }) {
  const local = localStatuses(wanted);
  return books
    .filter((row) => (row["サークル_id"] ?? []).includes(circleId))
    .sort((a, b) => byText(a.title, b.title) || a["同人誌_id"] - b["同人誌_id"])
    .map((row) => ({ row, ...doujinshiState(row, local) }));
}

const eventName = (placement) => {
  const iteration = placement["即売会_回次"];
  return [iteration?.["即売会"]?.["優先名称"], iteration?.["回次"]]
    .filter((part) => part != null)
    .join(" ");
};

// A circle's placements (サークル_即売会_回次 rows, with the 回次 and 即売会
// name embedded), by day, then event and 配置場所.
export function circlePlacements(circleId, placements) {
  return placements
    .filter((row) => row["サークル_id"] === circleId)
    .sort(
      (a, b) =>
        byText(a["参加日"], b["参加日"]) ||
        byText(eventName(a), eventName(b)) ||
        byText(a["配置場所"], b["配置場所"]),
    );
}

// 参加日 (a date, YYYY-MM-DD) as month and day: 12月30日, or December 30.
export function formatDay(date, lang = currentLang()) {
  return new Intl.DateTimeFormat(lang === "en" ? "en" : "ja", {
    month: "long",
    day: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${date}T00:00:00Z`));
}

// One <section class="circle" data-circle-id> per found circle: its name and
// romanized name, a .placement line per placement (event, day, 配置場所), and
// its 同人誌, each <li data-doujinshi-id data-state> with its title and
// state, and then button.add-doujinshi (「同人誌を登録」 with the circle:
// doujinshi-entry D13). A wanted or `pending` 同人誌 has button.bought
// (「購入済みにする」, D12, with the copy's data-copy-id and data-status), and
// an owned one with a `purchased` copy button.unbought (「買いたいに戻す」,
// undo-bought D1) in its place; one still waiting to be sent says
// 「送信待ち」 instead (D15). sources: {books,
// fresh, wanted, placements}; `fresh`, when given, is circle_or_title_lookup's
// answer, used for each circle its rows cover (any row links it): a circle
// the answer leaves out keeps the cached `books`. The device's own rows (a
// local, negative 同人誌_id) are added to the answer, which can't hold them
// (plan Review Focus 1).
export function renderCircles(
  found,
  { books = [], fresh = null, wanted = [], placements = [] },
) {
  const covered = new Set((fresh ?? []).flatMap((row) => row["サークル_id"] ?? []));
  const answered = fresh && [...fresh, ...books.filter((row) => isLocalCopy(row["同人誌_id"]))];
  const local = localStatuses(wanted);
  return found.map((circle) => {
    const section = document.createElement("section");
    section.className = "circle";
    section.dataset.circleId = String(circle.id);
    const name = document.createElement("h3");
    name.textContent = circle["優先名称"];
    if (circle["優先名称_ローマ字読み形"]) {
      const romanized = document.createElement("span");
      romanized.className = "romanized";
      romanized.textContent = circle["優先名称_ローマ字読み形"];
      name.append(" ", romanized);
    }
    section.append(name);
    for (const placement of circlePlacements(circle.id, placements)) {
      const text = [eventName(placement), formatDay(placement["参加日"]), placement["配置場所"]];
      section.append(line("placement", text.filter((part) => part).join(" ")));
    }
    const list = document.createElement("ul");
    list.className = "circle-books";
    const source = covered.has(circle.id) ? answered : books;
    for (const { row, state, status } of circleBooks(circle.id, { books: source, wanted })) {
      const li = document.createElement("li");
      li.dataset.doujinshiId = String(row["同人誌_id"]);
      li.dataset.state = state;
      if (status) li.dataset.status = status;
      li.append(line("title", row.title));
      const key =
        state === "owned" ? "owned" : state === "wanted" ? `status.${status}` : "notInCollection";
      li.append(line("status", null, key));
      const copy = markableCopy(row, local);
      const undo = undoableCopy(row, local);
      if (isLocalCopy(row["同人誌_id"])) {
        li.append(line("waiting", null, "pending"));
      } else if (undo) {
        li.append(unboughtButton(undo));
      } else if (copy) {
        const bought = document.createElement("button");
        bought.type = "button";
        bought.className = "bought";
        bought.dataset.i18n = "markBought";
        bought.dataset.copyId = String(copy["個別資料_id"]);
        bought.dataset.status = copy.status;
        li.append(bought);
      }
      const edit = editCopy(row, wanted);
      if (edit != null) markEditable(li, edit);
      withImages(li, "doujinshi", row);
      list.append(li);
    }
    const add = document.createElement("button");
    add.type = "button";
    add.className = "add-doujinshi";
    add.dataset.i18n = "addDoujinshi";
    add.dataset.circleId = String(circle.id);
    section.append(list, add);
    applyLabels(section);
    return section;
  });
}
