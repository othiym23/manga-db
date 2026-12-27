// Presets, the store filter layer, shelf order and cards (spec
// client/shopping-pwa; design D10). Everything here reads the snapshot's rows
// on the device; the filter is never sent to the server. Cards are built with
// textContent only.
import {
  amazonOf,
  coverOf,
  imageKey,
  imageSrc,
  imageUrl,
  markOf,
  photoUrl,
} from "./cache.js";
import { amazonMark } from "./cover.js";
import { addCreators } from "./creators.js";
import { applyLabels, t } from "./i18n.js";

// The statuses each preset lists. `in cart` copies stay in every preset
// (owner decision); `proxy request` and `ordered` are in none (shop_copy
// leaves them out as well).
export const PRESETS = {
  want: ["want", "in cart"],
  used: ["want", "queued", "research", "out of print", "in cart"],
  market: ["in cart"],
};

// Filter = {store, section, free}. `store` is the chosen 小売店 id (a section
// implies its 小売店); `section` is a Section or null; `free` holds the
// ad-hoc chips by kind. Kept in prefs (`filter`) on this device only.
export function emptyFilter() {
  return { store: null, section: null, free: { terms: [], publishers: [], series: [] } };
}

export const FREE_KINDS = ["terms", "publishers", "series"];

// A 小売店_売場 snapshot row as a Section: its id, 小売店 and the 統制語 and
// シリーズ ids it lists.
export function sectionOf(row) {
  return {
    id: row.id,
    store: row["小売店_id"],
    terms: (row["売場_統制語"] ?? []).map((link) => link["統制語_id"]),
    series: (row["売場_シリーズ"] ?? []).map((link) => link["シリーズ_id"]),
  };
}

// A saved filter checked against the current snapshot: the section is read
// afresh (its ids may have changed), or dropped with its 小売店 kept when it
// no longer exists; a 小売店 that no longer exists is dropped too.
export function resolveFilter(filter, stores, sections) {
  const out = { ...emptyFilter(), ...filter };
  out.free = { ...emptyFilter().free, ...filter?.free };
  if (out.store != null && !stores.some((store) => store.id === out.store)) {
    out.store = null;
  }
  const row = out.section && sections.find((section) => section.id === out.section.id);
  out.section = row ? sectionOf(row) : null;
  if (out.section) out.store = out.section.store;
  return out;
}

const meets = (ids, wanted) => wanted.some((id) => ids.includes(id));

// section_purchase_list's rule: the copy's effective terms meet the
// section's terms, or its シリーズ ids meet the section's シリーズ.
export function matchesSection(row, section) {
  return meets(row.term_ids ?? [], section.terms) || meets(row.series_ids ?? [], section.series);
}

// OR within a kind, AND across kinds; an empty kind keeps every row.
export function matchesFree(row, free) {
  return (
    (free.terms.length === 0 || meets(row.term_ids ?? [], free.terms)) &&
    (free.publishers.length === 0 || free.publishers.includes(row["出版社_id"])) &&
    (free.series.length === 0 || meets(row.series_ids ?? [], free.series))
  );
}

const collator = new Intl.Collator("ja", { numeric: true });

// Compares two sort keys with the collator; a missing key sorts last.
function byText(a, b) {
  if (a == null || b == null) return (a == null) - (b == null);
  return collator.compare(String(a), String(b));
}

const byNumber = (a, b) => (a ?? Infinity) - (b ?? Infinity);

// A 小売店 as the menus show it (receipt-details D9): its English name, its
// Japanese name in brackets when it has one, then its store_location when
// set, so a branch is told from a row of the same chain.
export function storeLabel(store) {
  const japanese = store.japanese_name ? `(${store.japanese_name})` : null;
  return [store.english_name, japanese, store.store_location]
    .filter((part) => part != null && part !== "")
    .join(" ");
}

// 小売店 rows in menu order: by label, then id (a store kept on the device,
// whose id is a string, after the rows).
export function sortStores(stores) {
  const byId = (a, b) => {
    if (typeof a.id !== typeof b.id) return typeof a.id === "string" ? 1 : -1;
    return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
  };
  return [...stores].sort((a, b) => byText(storeLabel(a), storeLabel(b)) || byId(a, b));
}

// A store menu's value as a filter or board store: a 小売店 id, or the id of
// a store kept on the device ("new:<uuid>", design D16), or null.
export function storeValue(text) {
  if (text === "" || text == null) return null;
  return /^[0-9]+$/.test(text) ? Number(text) : text;
}

// A store's English name and branch as record_purchase matches them
// (design D16, receipt-details D9): trimmed, and a blank branch is none.
export function storeKey(englishName, location) {
  const branch = String(location ?? "").trim();
  return {
    english_name: String(englishName ?? "").trim(),
    store_location: branch === "" ? null : branch,
  };
}

export function sameStore(a, b) {
  const x = storeKey(a.english_name, a.store_location);
  const y = storeKey(b.english_name, b.store_location);
  return x.english_name === y.english_name && x.store_location === y.store_location;
}

// The 小売店 rows and the stores kept on the device (design D16), as the
// menus list them: a kept store that a row now matches (its purchase was
// recorded, and the snapshot refreshed) gives way to that row. Returns
// {stores, kept, replaced}: `kept` are the device's stores still needed, and
// `replaced` maps each given-way store's id to its row's id.
export function mergeStores(rows, local) {
  const kept = [];
  const replaced = new Map();
  for (const store of local) {
    const row = rows.find((r) => sameStore(r, store));
    if (row) replaced.set(store.id, row.id);
    else kept.push(store);
  }
  return { stores: [...rows, ...kept], kept, replaced };
}

const publisherKey = (row) => row["出版社"];
const seriesKey = (row) => row.series_reading ?? row["シリーズ"];
const workKey = (row) => row.work_reading ?? row["著作の優先タイトル"];

// Shelf order. want: 出版社, シリーズ (none last), 著作 (reading else title),
// 巻次, 版表示; used and market: 出版社, 著作, 巻次. Ids break ties between
// equal names, and the copy id makes the order total.
export function compareRows(preset) {
  const keys = [
    (a, b) => byText(publisherKey(a), publisherKey(b)),
    (a, b) => byNumber(a["出版社_id"], b["出版社_id"]),
  ];
  if (preset === "want") {
    keys.push(
      (a, b) => byText(seriesKey(a), seriesKey(b)),
      (a, b) => byNumber(a["シリーズ_id"], b["シリーズ_id"]),
    );
  }
  keys.push(
    (a, b) => byText(workKey(a), workKey(b)),
    (a, b) => byNumber(a["著作_id"], b["著作_id"]),
    (a, b) => byText(a["巻次"], b["巻次"]),
  );
  if (preset === "want") keys.push((a, b) => byText(a["版表示"], b["版表示"]));
  keys.push((a, b) => byNumber(a["個別資料_id"], b["個別資料_id"]));
  return (a, b) => {
    for (const key of keys) {
      const order = key(a, b);
      if (order) return order;
    }
    return 0;
  };
}

// 同人誌 (doujinshi_purchase_list rows) -------------------------------------

// The 同人誌 statuses the market preset lists, after its books (design D10):
// the wanted ones, and `pending`, announced for a coming event
// (doujinshi-entry D17).
export const DOUJINSHI_STATUSES = ["want", "in cart", "pending"];

// The 同人誌 statuses 「購入済みにする」 is offered for (doujinshi-entry D12):
// an `in cart` copy is on the 会計 board already.
export const MARKABLE_BOUGHT = ["want", "pending"];

// Where a copy with `status` is shown (shop-card-edit D10), as the label key
// of the preset that lists it, else 検索: the status × preset table behind
// 「購入保留中にしました（検索で表示されます）」. A 同人誌 is listed only on
// the market (DOUJINSHI_STATUSES); a book on 買いたい本 when wanted, else on
// 古本屋 (PRESETS.used); `in cart` is on every preset, so never announced.
export function shownIn(status, { doujinshi = false } = {}) {
  if (doujinshi) return DOUJINSHI_STATUSES.includes(status) ? "presetMarket" : "search";
  if (PRESETS.want.includes(status)) return "presetWant";
  return PRESETS.used.includes(status) ? "presetUsed" : "search";
}

// A row the device added for an entry still waiting to be sent: its id is a
// local, negative one (doujinshi-entry D15).
export const isLocalCopy = (id) => typeof id === "number" && id < 0;

// Market order: by first サークル (its reading, from the cached サークル,
// else its name; then its id), then the wanted before the `pending` ones
// (doujinshi-entry D17), then title, then copy id.
export function compareDoujinshi(circles = []) {
  const reading = new Map(circles.map((circle) => [circle.id, circle["優先名称の読み"]]));
  const firstId = (row) => row["サークル_id"]?.[0] ?? null;
  const circleKey = (row) => reading.get(firstId(row)) ?? row["サークル"]?.[0];
  const announced = (row) => (row.status === "pending" ? 1 : 0);
  const keys = [
    (a, b) => byText(circleKey(a), circleKey(b)),
    (a, b) => byNumber(firstId(a), firstId(b)),
    (a, b) => announced(a) - announced(b),
    (a, b) => byText(a.title, b.title),
    (a, b) => byNumber(a["個別資料_id"], b["個別資料_id"]),
  ];
  return (a, b) => {
    for (const key of keys) {
      const order = key(a, b);
      if (order) return order;
    }
    return 0;
  };
}

// The wanted 同人誌 a preset lists: only the market lists them. The store
// filter layer is not applied: it narrows book copies by a 小売店's sections
// or by terms, 出版社 and シリーズ (spec: Store filter layer), none of which a
// 同人誌 has, and a filter saved at a bookstore must not empty the 同人誌 at
// a 即売会.
export function doujinshiRowsFor(preset, rows, circles = []) {
  if (preset !== "market") return [];
  return rows
    .filter((row) => DOUJINSHI_STATUSES.includes(row.status))
    .sort(compareDoujinshi(circles));
}

// The copies a preset lists under the filter, in shelf order.
export function rowsFor(preset, copies, filter) {
  const statuses = PRESETS[preset] ?? PRESETS.want;
  return copies
    .filter(
      (row) =>
        statuses.includes(row.status) &&
        (!filter.section || matchesSection(row, filter.section)) &&
        matchesFree(row, filter.free),
    )
    .sort(compareRows(preset));
}

// Rendering ---------------------------------------------------------------

function heading(tag, className, text, labelKey) {
  const el = document.createElement(tag);
  el.className = className;
  if (text == null) el.dataset.i18n = labelKey;
  else el.textContent = text;
  return el;
}

// The fields a list's section heading names, which its cards leave out
// (shop-native-chrome D8): on the want list the 出版社 and シリーズ, on the
// others the 出版社.
const NAMED_WANT = ["出版社", "シリーズ"];
const NAMED_USED = ["出版社"];

// A want-list heading (shop-native-chrome D8): 「出版社 › シリーズ」, or the
// 出版社 and 「レーベルなし」. Each name is a part that wraps only inside
// itself (shop.css), and 「›」 ends the 出版社's part after a no-break space,
// so it never starts a line (client/app-design: A name breaks only between
// its parts). VoiceOver reads the two names, not the mark.
export function seriesHeading(row) {
  const el = document.createElement("h2");
  el.className = "group-series";
  const publisher = document.createElement("span");
  publisher.className = "publisher";
  const mark = document.createElement("span");
  mark.className = "mark";
  mark.setAttribute("aria-hidden", "true");
  mark.textContent = "\u00a0›";
  publisher.append(heading("span", "name", row["出版社"], "noPublisher"), mark);
  el.append(publisher, " ", heading("span", "series", row["シリーズ"], "noSeries"));
  return el;
}

// The list's nodes (shop-native-chrome D8): a section per group, headed by
// an h2 that sticks under the header while the group's cards scroll. On the
// want list a group is a シリーズ (h2.group-series, seriesHeading); on the
// used bookstore, a 出版社 (h2.group-publisher); at the market, one group of
// the cart's books (h2.group-cart). Then the 同人誌
// (doujinshiRowsFor), a group per first サークル (h2.group-circle).
export function renderList(preset, rows, doujinshi = []) {
  const fragment = document.createDocumentFragment();
  const bySeries = preset === "want";
  let group = null;
  let key;
  const open = (next, title) => {
    key = next;
    group = document.createElement("section");
    group.className = "group";
    group.append(title);
    fragment.append(group);
  };
  // The market lists only its cart books (PRESETS): one group, first, headed
  // 「カゴの中」, whose cards name their own 出版社 (market-doujinshi-only D2).
  if (preset === "market" && rows.length > 0) {
    open("cart", heading("h2", "group-cart", null, "status.in cart"));
    for (const row of rows) group.append(renderCard(row, { list: true, named: [] }));
  }
  for (const row of preset === "market" ? [] : rows) {
    const next = bySeries
      ? `${row["出版社_id"]} ${row["シリーズ_id"]}`
      : `${row["出版社_id"]}`;
    if (group === null || next !== key) {
      open(
        next,
        bySeries
          ? seriesHeading(row)
          : heading("h2", "group-publisher", row["出版社"], "noPublisher"),
      );
    }
    group.append(renderCard(row, { list: true, named: bySeries ? NAMED_WANT : NAMED_USED }));
  }
  group = null;
  for (const row of doujinshi) {
    const next = `${row["サークル_id"]?.[0] ?? null}`;
    if (group === null || next !== key) {
      open(next, heading("h2", "group-circle", row["サークル"]?.[0], "noCircle"));
    }
    group.append(renderDoujinshiCard(row));
  }
  applyLabels(fragment);
  return fragment;
}

// The 版表示 the loaders give by default (migration 20261206000350): a card
// leaves it out, so a 特装版 stands out (shop-native-chrome D9).
const DEFAULT_EDITION = "通常版";

// Whether a card shows its copy's status as text (shop-native-chrome D9):
// never `in cart`, which its cart button says; on the list, not `want`,
// which every copy there is unless it says otherwise.
const showsStatus = (status, list) => status !== "in cart" && !(list && status === "want");

// The card's status line, or none (showsStatus).
function setStatus(card, status, list) {
  const line = card.querySelector(".status");
  if (showsStatus(status, list)) line.dataset.i18n = `status.${status}`;
  else line.remove();
}

// Marks a card (or 検索's 同人誌 row) as opening the card editor
// (shop-card-edit D4): focusable, and announced as opening a dialog. app.js
// opens the editor only for what is marked so: not a 新刊 card, a held,
// owned or add card, or a 同人誌 still waiting to be sent.
export function editable(el) {
  el.tabIndex = 0;
  el.setAttribute("aria-haspopup", "dialog");
}

// Sets the cart button as the status shows: 「カゴに入れる」, or 「カゴの中
// ✓」 pressed (cart.js toggles it).
function setCartButton(card, status) {
  const inCart = status === "in cart";
  const cart = card.querySelector("button.cart");
  cart.dataset.i18n = inCart ? "inCart" : "addToCart";
  cart.setAttribute("aria-pressed", String(inCart));
}

// A copy's メモ as a card shows it (shop-card-edit D12): in full, and none
// when it is blank.
const cardNote = (notes) => (notes != null && notes.trim() !== "" ? notes : null);

// A wanted or `pending` 同人誌 copy's card: its title, サークル, 即売会 and
// 回次, its メモ, and status, every value in full; the cart button as on a book's
// card, and 「購入済みにする」 for a `want` or `pending` copy (D12). A row
// still waiting to be sent (a local id, D15) says 「送信待ち」 and has no
// buttons: the server doesn't know its id yet.
export function renderDoujinshiCard(row) {
  const card = document
    .getElementById("doujinshi-card")
    .content.firstElementChild.cloneNode(true);
  card.dataset.copyId = row["個別資料_id"];
  card.dataset.status = row.status;
  const event = [row["即売会"], row["回次"]].filter((part) => part != null).join(" ");
  const values = {
    title: row.title,
    circles: (row["サークル"] ?? []).join("、"),
    event,
    notes: cardNote(row.notes),
  };
  for (const el of card.querySelectorAll("[data-field]")) {
    const value = values[el.dataset.field];
    if (value == null || value === "") el.remove();
    else el.textContent = value;
  }
  setStatus(card, row.status, true); // only the market lists 同人誌
  const waiting = card.querySelector(".waiting");
  if (isLocalCopy(row["個別資料_id"])) {
    waiting.hidden = false;
    for (const button of card.querySelectorAll("button")) button.remove();
  } else {
    waiting.remove();
    editable(card);
    setCartButton(card, row.status);
    if (!MARKABLE_BOUGHT.includes(row.status)) card.querySelector("button.bought").remove();
  }
  applyLabels(card);
  // Its cover, and no mark (shop-doujinshi-covers D2, D6): saved at sync,
  // and online until then, so a cover just uploaded shows before the next
  // images run saves it (D4).
  const { cover, adult, doujinshiId } = rowImages("doujinshi", row);
  addImage(card, cover, "cover", { adult, doujinshiId, network: true });
  return card;
}

// 同人誌 covers (shop-doujinshi-covers) -------------------------------------

// What rowImages reads for a 同人誌, set by app.js from the snapshot and the
// queues before each draw (setDoujinshiImages): 同人誌_id → its main cover
// (cache.js doujinshiCovers), 同人誌_id → its waiting photo's key
// (photoKeys), and whether a 成人指定 blurs (entry.js isAdult over the
// snapshot's 成人指定 rows).
let doujinshiImages = { covers: new Map(), photos: new Map(), adult: () => false };

export function setDoujinshiImages({ covers, photos, adult }) {
  doujinshiImages = { covers, photos, adult };
}

// The 同人誌 whose adult cover a tap has shown clear (D5): kept in memory
// only, so the page's next load, when the app is reopened, blurs them again;
// forgotten too when the view or the preset changes (owner, Gate 4,
// 2026-12-24).
const revealed = new Set();

// Blurs every revealed cover again: the owner moved away from where they
// were shown (another view, or another preset). The covers already drawn are
// blurred in place too, since a view shown again is not redrawn (Gate 4
// recheck, 2026-12-24).
export function forgetReveals() {
  revealed.clear();
  for (const button of document.querySelectorAll('button.cover-blur[aria-pressed="true"]')) {
    button.setAttribute("aria-pressed", "false");
  }
}

// A row's cover, mark and blur (D2), as {cover, mark, adult, doujinshiId}.
// kind "copy" (a shop_copy row) and "owned" (an isbn_holding row): the stored
// 書影, else Amazon's image, and the 結合商標. "doujinshi" (a 同人誌_一覧,
// doujinshi_purchase_list or circle_or_title_lookup row): the photo waiting
// on the device ({photo: key, fallback}, D4; `fallback`, its main cover, is
// drawn when the photo's bytes are gone, review M1), else its main cover; no
// mark; blurred when its 成人指定 is adult. "add": none (its row draws cover.js coverNode).
export function rowImages(kind, row) {
  const none = { cover: null, mark: null, adult: false, doujinshiId: null };
  if (kind === "add" || !row) return none;
  if (kind === "doujinshi") {
    const id = row["同人誌_id"];
    const photo = doujinshiImages.photos.get(id);
    const stored = doujinshiImages.covers.get(id) ?? null;
    return {
      cover: photo ? { photo, fallback: stored } : stored,
      mark: null,
      adult: doujinshiImages.adult(row["成人指定"]),
      doujinshiId: id,
    };
  }
  return { ...none, cover: coverOf(row) ?? amazonOf(row), mark: markOf(row) };
}

// Whether a tap has shown the 同人誌's covers clear since the view or the
// preset last changed (D5, #539).
export const isRevealed = (doujinshiId) => revealed.has(String(doujinshiId));

// Shows a 同人誌's blurred covers clear wherever they are drawn, now and in
// later draws (D5); the redraw is in place, so scroll and focus stay put.
export function revealCover(doujinshiId) {
  revealed.add(String(doujinshiId));
  for (const button of document.querySelectorAll(
    `button.cover-blur[data-doujinshi-id="${CSS.escape(String(doujinshiId))}"]`,
  )) {
    button.setAttribute("aria-pressed", "true");
  }
}

// What an image is drawn from, as {url, full, image}, or null: a waiting
// photo's thumbnail (`full`, the photo itself, for the full-size view;
// review M4), else, when its bytes are gone, its `fallback` (review M1); the
// saved copy's; else, with `network`, imageSrc's download, shown and never
// stored, and a failed one not asked again (review M7). `image` is the one
// drawn.
export async function imageSource(image, network) {
  if (image.photo) {
    const urls = await photoUrl(image.photo);
    if (urls) return { url: urls.thumb, full: urls.full, image };
    if (!image.fallback) return null;
    image = image.fallback;
  }
  const url = await (network
    ? imageSrc(image, { remember: true })
    : imageUrl(imageKey(image)));
  return url ? { url, full: null, image } : null;
}

// Adds an image to the card once it is read: the cover first, the mark
// last. A missing image adds nothing, so its place stays empty. Resolves
// whether it drew. The 会計 board's lines draw theirs with it too
// (shop-checkout-polish D4), and the 検索 and circle rows
// (shop-doujinshi-covers D2). Read from the device's cache, or with
// `network` from the network when not saved (imageSrc). An `adult` cover is
// wrapped in button.cover-blur, labelled 「表紙を表示」 and pressed once
// shown clear (D5); a waiting photo marks the card data-cover-source="photo"
// (D4).
export async function addImage(
  card,
  image,
  className,
  { network = false, adult = false, doujinshiId = null } = {},
) {
  if (!image) return false;
  const source = await imageSource(image, network);
  if (!source) return false;
  image = source.image;
  const img = document.createElement("img");
  img.className = className;
  img.src = source.url;
  if (source.full) img.dataset.fullSrc = source.full;
  img.alt = t(className === "cover" ? "cover" : "mark");
  img.tabIndex = 0;
  if (className !== "cover") {
    card.append(img);
    return true;
  }
  if (image.photo) card.dataset.coverSource = "photo";
  if (adult) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "cover-blur";
    button.dataset.doujinshiId = String(doujinshiId);
    button.dataset.i18nLabel = "showCover";
    button.setAttribute("aria-label", t("showCover"));
    button.setAttribute("aria-pressed", String(revealed.has(String(doujinshiId))));
    img.tabIndex = -1; // the button takes focus
    button.append(img);
    card.prepend(button);
    return true;
  }
  if (image.bucket !== "amazon") {
    card.prepend(img);
    return true;
  }
  // Amazon's image, marked as Amazon's: a small Amazon mark under it
  // (pwa-amazon-covers D5).
  const box = document.createElement("div");
  box.className = "cover-box";
  const tag = document.createElement("p");
  tag.className = "amazon-tag";
  tag.append(amazonMark("amazon-mark.png", t("amazonTag")));
  box.append(img, tag);
  applyLabels(box);
  card.dataset.coverSource = "amazon";
  card.prepend(box);
  return true;
}

// A magazine issue's 491 code (書籍JANコード), or null for any other row.
export const issueCode = (row) =>
  row["書籍JANコード"]?.startsWith("491") ? row["書籍JANコード"] : null;

// A title and its 巻次 as nodes (client/app-design: A name breaks only
// between its parts; ui-audit-rules D3): the title's last character and the
// 巻次 share a span that never wraps (.keep), so the 巻次 never starts a line
// alone; a no-break space alone doesn't hold after Japanese text. `volume` is
// the 巻次's text or its element. The text reads as labelOf's: "title 巻次".
export function titleWithVolume(title, volume) {
  const chars = Array.from(title);
  const keep = document.createElement("span");
  keep.className = "keep";
  keep.append(chars.pop() ?? "", " ", volume);
  return [chars.join(""), keep];
}

// A title line's nodes: titleWithVolume's when there are a title and a 巻次,
// else the one that there is. The text reads as labelOf's.
export function titleNodes(title, volume) {
  if (title && volume) return titleWithVolume(title, volume);
  return [[title, volume].filter((part) => part != null && part !== "").join(" ")];
}

// `label` ("title 巻次", as labelOf joins them) as titleNodes' nodes, when it
// ends with " " and `volume`; else the label as it is.
export function labelNodes(label, volume) {
  const tail = volume ? ` ${volume}` : null;
  if (tail && label.endsWith(tail) && label.length > tail.length) {
    return titleWithVolume(label.slice(0, -tail.length), volume);
  }
  return [label];
}

// One copy's card: every value it shows in full (the CSS wraps, never
// elides). Standing alone (a scan or 検索 result) it shows every field; on
// the list (`list`), it leaves out the fields its section heading names
// (`named`) and the status `want` (shop-native-chrome D8, D9). Either way,
// no 通常版 and no `in cart` as text.
export function renderCard(row, { list = false, named = [] } = {}) {
  const card = document.getElementById("card").content.firstElementChild.cloneNode(true);
  card.dataset.copyId = row["個別資料_id"];
  card.dataset.status = row.status;
  // A magazine issue has no ISBN: its card shows its 491 code there
  // (shop-magazines D10).
  const values = { ...row, isbn: row.isbn?.replace(/-/g, "") ?? issueCode(row) };
  values.notes = cardNote(row.notes); // under the ISBN (shop-card-edit D12)
  if (values["版表示"] === DEFAULT_EDITION) values["版表示"] = null;
  for (const field of named) values[field] = null;
  for (const el of card.querySelectorAll("[data-field]")) {
    const value = values[el.dataset.field];
    if (value == null || value === "") el.remove();
    else el.textContent = value;
  }
  const imprint = card.querySelector(".imprint");
  if (imprint.children.length === 0) imprint.remove();
  const titleLine = card.querySelector(".title");
  const [name, volume] = ["著作の優先タイトル", "巻次"].map((field) =>
    titleLine.querySelector(`[data-field="${field}"]`),
  );
  if (name && volume) {
    const [head, keep] = titleWithVolume(name.textContent, volume);
    name.textContent = head;
    titleLine.replaceChildren(name, keep);
  }
  addCreators(card, row);
  setStatus(card, row.status, list);
  setCartButton(card, row.status);
  editable(card);
  applyLabels(card);
  // A stored 書影 always wins; Amazon's image stands in for a missing one.
  const { cover, mark } = rowImages("copy", row);
  addImage(card, cover, "cover");
  addImage(card, mark, "mark");
  return card;
}

function option(value, text, selected) {
  const el = document.createElement("option");
  el.value = value;
  el.textContent = text;
  el.selected = selected;
  return el;
}

// The filter's controls, from the snapshot: the 小売店 and its sections (in
// display_order), and the chips for each kind. A kind's chips are those found
// on the preset's copies, plus any chosen ones.
export function renderFilter(filter, { rows, stores, sections, terms, publishers, series }) {
  const storeSelect = document.getElementById("store");
  storeSelect.replaceChildren(
    option("", t("anyStore"), filter.store == null),
    ...sortStores(stores).map((store) =>
      option(store.id, storeLabel(store), store.id === filter.store),
    ),
  );

  const sectionSelect = document.getElementById("section");
  const ofStore = sections
    .filter((section) => section["小売店_id"] === filter.store)
    .sort((a, b) => a.display_order - b.display_order || a.id - b.id);
  sectionSelect.replaceChildren(
    option("", t("anySection"), !filter.section),
    ...ofStore.map((section) =>
      option(
        section.id,
        `${section.floor_label} ${section.name}`,
        section.id === filter.section?.id,
      ),
    ),
  );
  sectionSelect.closest("label").hidden = ofStore.length === 0;

  const present = { terms: new Set(), publishers: new Set(), series: new Set() };
  for (const row of rows) {
    for (const id of row.term_ids ?? []) present.terms.add(id);
    present.publishers.add(row["出版社_id"]);
    for (const id of row.series_ids ?? []) present.series.add(id);
  }
  const choices = {
    terms: terms.map((term) => ({
      id: term.id,
      role: term.role,
      label: term.label,
      key: term.label,
    })),
    publishers: publishers.map((p) => ({ id: p.id, label: p.native_name, key: p.native_name })),
    series: series.map((s) => ({ id: s.id, label: s.name, key: s["読み"] ?? s.name })),
  };
  // A group per kind, and per role for the terms (data-role in index.html).
  for (const group of document.querySelectorAll("#free [data-kind]")) {
    const { kind, role } = group.dataset;
    const chosen = filter.free[kind];
    const chips = choices[kind]
      .filter((choice) => !role || choice.role === role)
      .filter((choice) => present[kind].has(choice.id) || chosen.includes(choice.id))
      .sort((a, b) => byText(a.key, b.key) || a.id - b.id)
      .map((choice) => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chip";
        chip.dataset.id = choice.id;
        chip.textContent = choice.label;
        chip.setAttribute("aria-pressed", String(chosen.includes(choice.id)));
        return chip;
      });
    group.querySelector(".chips").replaceChildren(...chips);
    group.hidden = chips.length === 0;
  }
  const active = filter.section || FREE_KINDS.some((kind) => filter.free[kind].length);
  document.getElementById("clear-filter").hidden = !active && filter.store == null;
}
