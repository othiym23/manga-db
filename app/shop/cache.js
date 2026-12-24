// The snapshot (design D9, D10): the rows the app filters offline, fetched
// whole and kept in IndexedDB's `snapshot` store as name → {rows, fetched_at}.
import { db, REQUEST_TIMEOUT_MS, timed } from "./auth.js";
import { amazonCode, coverUrlOf, isPlaceholder } from "./cover.js";
import { del, get, keys, put, tx } from "./idb.js";

// PostgREST answers at most PGRST_DB_MAX_ROWS (1000, deploy/compose.yaml) rows
// a request, so each source is read in pages on a stable order.
const PAGE = 1000;

// What the app syncs. `order` (a column, or columns in turn) makes the paging
// stable; `filter`, where given, narrows the query.
export const SNAPSHOT_SOURCES = [
  { name: "shop_copy", select: "*", order: "個別資料_id" },
  { name: "isbn_holding", select: "*", order: "体現形_id" },
  // The pending copies with an ISBN, on no list: an offline scan result's
  // cards for them (design D17, #278).
  { name: "shop_pending_copy", select: "*", order: "個別資料_id" },
  // The magazines with a 雑誌コード: a 491 code read offline as
  // magazine_code_lookup reads it online (shop-magazines D9).
  { name: "shop_magazine", select: "*", order: "著作_id" },
  {
    name: "統制語",
    select: "*",
    order: "id",
    filter: (query) => query.in("role", ["対象利用者", "著作の形式"]),
  },
  { name: "出版社", select: "*", order: "id" },
  { name: "シリーズ", select: "*", order: "id" },
  { name: "小売店", select: "*", order: "id" },
  // The discount programs, their rates, the owner's member numbers and the
  // stores each covers: the 会計 board's plan menu lists them, defaults to
  // the one program covering its store, prefills the plan's rate, and asks
  // when a receipt number is the plan's member number (receipt-details D4;
  // discount-plan D2, D4; purchase-transaction-number D5).
  { name: "discount_program", select: "*", order: "id" },
  { name: "discount_program_rate", select: "*", order: "discount_program_id" },
  {
    name: "discount_program_member_number",
    select: "*",
    order: "discount_program_id",
  },
  {
    name: "discount_program_store",
    select: "*",
    order: ["discount_program_id", "小売店_id"],
  },
  // Each program's paid periods: the plan form lists them, and the board
  // says when the plan has lapsed, offline too (plan-fees D6).
  {
    name: "discount_program_fee",
    select: "*",
    order: ["discount_program_id", "period_start"],
  },
  {
    name: "小売店_売場",
    select: "*, 売場_統制語(統制語_id), 売場_シリーズ(シリーズ_id)",
    order: "id",
  },
  { name: "shop_add_state", select: "*", order: "shop_add_id" },
  // The settle form's 著作 (followed first, with the 出版社 of each one's
  // latest volume and its edition runs) and the unlinked 出版社 names, so a
  // kept add is settled offline (kept-add-actions D11).
  { name: "shop_work", select: "*", order: "著作_id" },
  { name: "shop_publisher_variant", select: "*", order: "id" },
  // Every recorded purchase and its lines, for the purchase list: read whole
  // and replaced with the rest, so the list works offline (shop-purchase-list
  // D3).
  { name: "purchase_summary", select: "*", order: "id" },
  { name: "shop_purchase_line", select: "*", order: ["購入_id", "line_number"] },
  // 同人誌 (#66): the wanted copies, every 同人誌 with its circles and
  // copies' statuses, the circles' names, their placements at events, and
  // the stand-in circles, which a circle search never matches.
  { name: "doujinshi_purchase_list", select: "*", order: "個別資料_id" },
  { name: "同人誌_一覧", select: "*", order: "同人誌_id" },
  {
    name: "サークル",
    select: "id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形",
    order: "id",
  },
  {
    name: "サークル_即売会_回次",
    select: "*, 即売会_回次(回次, 即売会(優先名称))",
    order: ["サークル_id", "即売会_回次_id", "参加日"],
  },
  // kind tells the unknown stand-in, which an entry with no circle links
  // (doujinshi-entry D15, D16).
  { name: "stand_in_circle", select: "サークル_id, kind", order: "サークル_id" },
  // Each 同人誌's main cover, saved with the list's images and shown on its
  // card, its 検索 and circle rows and its board line (shop-doujinshi-covers
  // D1, D3).
  {
    name: "同人誌_書影",
    select: "同人誌_id, image_path, image_mime",
    order: "同人誌_id",
    filter: (query) => query.eq("is_main", true),
  },
  // The 同人誌 entry form (doujinshi-entry D14): the four 成人指定 (and their
  // JPRO codes, for the blur), the held 即売会, and their iterations with
  // each one's schedule, so the date offers the event's days offline.
  { name: "成人指定", select: "name, jpro_code, informal_name", order: "name" },
  { name: "即売会", select: "id, 優先名称, 優先名称の読み", order: "id" },
  {
    name: "即売会_回次",
    select: "*, 即売会_回次_開催(first_day, last_day)",
    order: "id",
  },
];

// A failed read: status 0 is a network failure (postgrest-js reports a fetch
// that never got a response that way); 401/403 is the session.
export class SnapshotError extends Error {
  constructor(source, error, status) {
    super(`${source}: ${error.message}`);
    this.name = "SnapshotError";
    this.status = status;
    this.code = error.code;
  }
}

async function fetchSource({ name, select, order, filter }) {
  const rows = [];
  for (let from = 0; ; from += PAGE) {
    let query = db.from(name).select(select);
    if (filter) query = filter(query);
    for (const column of [order].flat()) query = query.order(column);
    // retry(false): postgrest-js would otherwise retry a failed GET three
    // times over 7 s before reporting it, and offline must show at once.
    // timed(): a page that never answers ends as no answer (status 0), so the
    // pass ends offline and lets go of the sync lock.
    const page = query.range(from, from + PAGE - 1).retry(false);
    const { data, error, status } = await timed(
      (signal) => page.abortSignal(signal),
      REQUEST_TIMEOUT_MS,
    );
    if (error) throw new SnapshotError(name, error, status);
    rows.push(...data);
    if (data.length < PAGE) return rows;
  }
}

// Reads every source, then replaces the stored snapshot in one transaction:
// any failure leaves the previous snapshot whole. `overlay`, when given, is
// {stores, apply(t, rows)}: apply runs in the same transaction (which also
// spans `stores`) after the puts, with rows as name → fetched rows (sync.js
// re-applies the queued writes there).
export async function refreshSnapshot(overlay = null) {
  const fetched = await Promise.all(SNAPSHOT_SOURCES.map(fetchSource));
  const fetchedAt = new Date().toISOString();
  const rows = Object.fromEntries(SNAPSHOT_SOURCES.map(({ name }, i) => [name, fetched[i]]));
  await tx(["snapshot", ...(overlay?.stores ?? [])], "readwrite", (t) => {
    const store = t.objectStore("snapshot");
    SNAPSHOT_SOURCES.forEach(({ name }, i) => {
      store.put({ rows: fetched[i], fetched_at: fetchedAt }, name);
    });
    overlay?.apply(t, rows);
  });
}

// Reads the named sources again and replaces them alone, in one
// transaction (a saved discount plan's three tables: discount-plan D5).
export async function refreshSources(names) {
  const sources = SNAPSHOT_SOURCES.filter(({ name }) => names.includes(name));
  const fetched = await Promise.all(sources.map(fetchSource));
  const fetchedAt = new Date().toISOString();
  await tx(["snapshot"], "readwrite", (t) => {
    const store = t.objectStore("snapshot");
    sources.forEach(({ name }, i) => store.put({ rows: fetched[i], fetched_at: fetchedAt }, name));
  });
}

export async function snapshot(name) {
  return (await get("snapshot", name))?.rows ?? [];
}

// When the snapshot was last refreshed (all sources are written together).
export async function fetchedAt() {
  const entry = await get("snapshot", SNAPSHOT_SOURCES[0].name);
  return entry ? new Date(entry.fetched_at) : null;
}

// Images (design D9) -------------------------------------------------------
//
// Covers and marks are kept in IndexedDB's `images` store as {type, bytes}
// (an ArrayBuffer: WebKit refuses Blobs in IndexedDB in an ephemeral
// session), keyed by their Storage path, "<bucket>/<path>". Storage needs
// aal2, so a plain <img src> can't load them, and signed URLs would expire
// offline.

const COVER_BUCKET = "cover_image";
const DOUJINSHI_COVER_BUCKET = "doujinshi_cover_image";
const MARK_BUCKET = "composite_mark";
// Amazon's stand-in for a copy with no stored 書影 (pwa-amazon-covers D4): kept
// in `images` as "amazon/<ISBN-10>", never in the catalogue.
const AMAZON_BUCKET = "amazon";
// `prefs` key of {<ISBN-10>: checked at}: ISBNs Amazon had no image for, asked
// again once a day.
const AMAZON_NONE = "amazonNone";
const AMAZON_RECHECK_MS = 24 * 3600 * 1000;
// `prefs` key of {<ISBN-10>: failed at}: downloads that failed (offline, a
// refusal, no CORS header, a timeout), asked again after an hour, and no more
// Amazon downloads in a run after this many failures in a row.
const AMAZON_FAILED = "amazonFailed";
const AMAZON_FAILED_RECHECK_MS = 3600 * 1000;
const AMAZON_FAILURE_LIMIT = 5;
// imgproxy's 600 px serves as both the thumbnail and the full-size view.
const WIDTH = 600;
// Downloads in flight at once.
const LANES = 4;

export const imageKey = ({ bucket, path }) => `${bucket}/${path}`;

// The statuses of an owned copy, in the enum's order (scan.js lists them so).
export const OWNED_STATUSES = ["purchased", "shelved", "boxed", "stored", "superseded"];
const OWNED = new Set(OWNED_STATUSES);

// The mean size of a 600 px cover (triage-layout D9: 1,830 main 書影, about
// 70 KB each through imgproxy), for the room check before the owned pass.
export const OWNED_IMAGE_BYTES = 70 * 1024;

// A shop_copy row's cover and mark as {bucket, path, mime}, or null.
export function coverOf(row) {
  return row.cover_path ? { bucket: COVER_BUCKET, path: row.cover_path, mime: null } : null;
}

export function markOf(row) {
  return row.mark_path
    ? { bucket: MARK_BUCKET, path: row.mark_path, mime: row.mark_mime }
    : null;
}

// Amazon's image of a shop_copy row with no stored cover and a 978 ISBN, or
// null.
export function amazonOf(row) {
  const path = row.cover_path ? null : amazonCode(row.isbn);
  return path ? { bucket: AMAZON_BUCKET, path, mime: null } : null;
}

// A 同人誌_書影 snapshot row's image (shop-doujinshi-covers D1).
export function doujinshiCoverOf(row) {
  return { bucket: DOUJINSHI_COVER_BUCKET, path: row.image_path, mime: row.image_mime };
}

// 同人誌_id → its main cover's image, from the 同人誌_書影 snapshot rows.
export function doujinshiCovers(rows) {
  return new Map(rows.map((row) => [row["同人誌_id"], doujinshiCoverOf(row)]));
}

// The waiting cover photos (shop-doujinshi-covers D4): 同人誌_id → the key of
// its photo in `photos`, from the queued doujinshi_cover writes (`entries`:
// the outbox, and 要確認's items, which keep their photo too). A cover is
// found under its entry's local id, from the entry while it is queued, or
// from the cover's own meta.ids; and under the server id, once its replay
// has read it (meta.同人誌_id).
export function photoKeys(entries) {
  const local = new Map(
    entries
      .filter((entry) => entry.kind === "doujinshi")
      .map((entry) => [entry.op_id, entry.meta?.ids?.["同人誌_id"]]),
  );
  const out = new Map();
  for (const entry of entries) {
    if (entry.kind !== "doujinshi_cover") continue;
    const key = entry.payload?.photo_key;
    const ids = [
      local.get(entry.payload?.entry_op_id) ?? entry.meta?.ids?.["同人誌_id"],
      entry.meta?.["同人誌_id"],
    ];
    for (const id of ids) if (id != null && key) out.set(id, key);
  }
  return out;
}

// Every cover and mark of the rows, once each, and each 同人誌's main cover
// (`covers`: 同人誌_書影 rows), sorted by key, then the Amazon images,
// sorted: a quota stop on one of those leaves the stored ones saved.
export function imagesOf(rows, covers = []) {
  const byKey = new Map();
  const amazon = new Map();
  for (const row of covers) {
    const image = doujinshiCoverOf(row);
    byKey.set(imageKey(image), image);
  }
  for (const row of rows) {
    for (const image of [coverOf(row), markOf(row)]) {
      if (image) byKey.set(imageKey(image), image);
    }
    const image = amazonOf(row);
    if (image) amazon.set(imageKey(image), image);
  }
  const sorted = (map) => [...map.keys()].sort().map((key) => map.get(key));
  return [...sorted(byKey), ...sorted(amazon)];
}

// The images an owned result shows (triage-layout D9): the main 書影 of each
// isbn_holding row with an owned copy, and every row's mark, once each,
// sorted by key, at the list copies' size and keys (Gate 3).
export function ownedImagesOf(holdings) {
  const byKey = new Map();
  for (const row of holdings) {
    const owned = (row.item_statuses ?? []).some((status) => OWNED.has(status));
    for (const image of [owned ? coverOf(row) : null, markOf(row)]) {
      if (image) byKey.set(imageKey(image), image);
    }
  }
  return [...byKey.keys()].sort().map((key) => byKey.get(key));
}

// The keys a prune keeps: the list copies' images, the 同人誌 main covers
// (`covers`: 同人誌_書影 rows) and the owned ones.
export function keepKeys(holdings, copies, covers = []) {
  return [
    ...new Set([...imagesOf(copies, covers), ...ownedImagesOf(holdings)].map(imageKey)),
  ];
}

// Whether `count` images of `bytesEach` leave room to spare (D9): at most half
// the free space. With no estimate, there is nothing to check against.
export function hasRoom(estimate, count, bytesEach) {
  if (!estimate) return true;
  return count * bytesEach <= (estimate.quota - estimate.usage) / 2;
}

// The 600 px rendition, or the original for an SVG (imgproxy rasterizes
// it) or when the rendition fails. null when neither can be read.
//
// An Amazon image is a CORS read with no credentials and no Referer (D3 A):
// its Blob, "none" for the host's 1 × 1 "no image" reply, or null when it
// can't be read (offline, timed out, refused).
async function download({ bucket, path, mime }) {
  if (bucket === AMAZON_BUCKET) return downloadAmazon(path);
  const store = db.storage.from(bucket);
  if (mime !== "image/svg+xml") {
    const { data, error } = await store.download(path, { transform: { width: WIDTH } });
    if (!error) return data;
  }
  const { data, error } = await store.download(path);
  return error ? null : data;
}

async function downloadAmazon(code) {
  // The body is read inside the timeout, so a stalled one is aborted too.
  const blob = await timed(async (signal) => {
    const response = await fetch(coverUrlOf(code), {
      mode: "cors",
      credentials: "omit",
      referrerPolicy: "no-referrer",
      signal,
    });
    return response.ok ? response.blob() : null;
  }, REQUEST_TIMEOUT_MS);
  if (!blob || blob.error) return null;
  try {
    const bitmap = await createImageBitmap(blob);
    const none = isPlaceholder(bitmap.width, bitmap.height);
    bitmap.close?.();
    return none ? "none" : blob;
  } catch {
    return null;
  }
}

const isQuotaError = (error) => error?.name === "QuotaExceededError";

// Downloads the images not yet cached, in key order. Within local-storage
// limits: once a write is refused for quota, the rest are left uncached (the
// cards show no image for them). onProgress({saved, total}) is called before
// the first download and after each image is stored, never when nothing is
// to be downloaded (#259): total is every image of `paths`, saved those
// stored so far, the ones already cached included. Returns {added, saved,
// total, full}: full when storage ran out.
export async function cacheImages(paths, onProgress = () => {}, { lanes = LANES } = {}) {
  const have = new Set(await keys("images"));
  const none = (await get("prefs", AMAZON_NONE)) ?? {};
  const failed = (await get("prefs", AMAZON_FAILED)) ?? {};
  const asked = Date.now();
  const recent = (image) =>
    image.bucket === AMAZON_BUCKET &&
    (asked - (none[image.path] ?? -Infinity) < AMAZON_RECHECK_MS ||
      asked - (failed[image.path] ?? -Infinity) < AMAZON_FAILED_RECHECK_MS);
  const todo = paths.filter((image) => !have.has(imageKey(image)) && !recent(image));
  const total = paths.length;
  let saved = total - todo.length;
  let added = 0;
  let full = false;
  let failures = 0;
  async function drain(queue) {
    let next = 0;
    async function lane() {
      while (!full && failures < AMAZON_FAILURE_LIMIT && next < queue.length) {
        const image = queue[next++];
        const blob = await download(image);
        if (!blob && image.bucket === AMAZON_BUCKET) {
          failures += 1;
          failed[image.path] = Date.now();
          await put("prefs", { ...failed }, AMAZON_FAILED);
        }
        if (!blob || full) continue;
        failures = 0;
        if (blob === "none") {
          none[image.path] = Date.now();
          await put("prefs", { ...none }, AMAZON_NONE);
          saved += 1;
          onProgress({ saved, total });
          continue;
        }
        const entry = { type: blob.type, bytes: await blob.arrayBuffer() };
        try {
          await put("images", entry, imageKey(image));
          added += 1;
          saved += 1;
          onProgress({ saved, total });
        } catch (error) {
          if (!isQuotaError(error)) throw error;
          full = true;
        }
      }
    }
    await Promise.all(Array.from({ length: lanes }, lane));
  }
  if (todo.length > 0) onProgress({ saved, total });
  // The stored covers and marks finish before the first Amazon image starts,
  // so an Amazon save never takes the last of the quota ahead of one.
  await drain(todo.filter((image) => image.bucket !== AMAZON_BUCKET));
  await drain(todo.filter((image) => image.bucket === AMAZON_BUCKET));
  return { added, saved, total, full };
}

// key → object URL, made once per page and revoked when the image is pruned.
const urls = new Map();

// An object URL for a cached image, or null when it isn't cached.
export async function imageUrl(key) {
  if (urls.has(key)) return urls.get(key);
  const entry = await get("images", key);
  if (!entry) return null;
  const blob = new Blob([entry.bytes], { type: entry.type });
  if (!urls.has(key)) urls.set(key, URL.createObjectURL(blob));
  return urls.get(key);
}

// An image to show (triage-layout D4, D9): the saved copy's object URL, else,
// online, the rendition downloaded now and shown, never stored; else null
// (offline with nothing saved, or a failed download). `image` may be null.
// With `remember`, a failed download isn't asked again for a minute, or until
// the device comes back online, so the lists' redraws don't download it again
// and again (shop-doujinshi-covers review M7), while one dropped request at a
// flaky venue doesn't leave the image blank until a reload. The next images
// run may still save it.
export async function imageSrc(image, { remember = false } = {}) {
  if (!image) return null;
  const key = imageKey(image);
  const saved = await imageUrl(key);
  if (saved) return saved;
  // Offline, only what is saved shows (spec client/shopping-pwa: Owned,
  // offline, not saved), even one fetched earlier this session.
  if (!navigator.onLine) return null;
  if (remember && Date.now() - (unshown.get(key) ?? -Infinity) < UNSHOWN_MS) return null;
  // One download per key, shared by every card showing it (a シリーズ mark
  // on many cards); a failed one is asked again next time, unless remembered.
  if (!fetched.has(key)) {
    fetched.set(
      key,
      download(image).then((blob) => {
        if (blob && blob !== "none") return URL.createObjectURL(blob);
        fetched.delete(key);
        return null;
      }),
    );
  }
  const url = await fetched.get(key);
  if (!url && remember) unshown.set(key, Date.now());
  return url;
}

// The keys whose download failed under imageSrc's `remember` → when, kept
// UNSHOWN_MS and forgotten when the device comes back online.
const unshown = new Map();
const UNSHOWN_MS = 60_000;
globalThis.addEventListener?.("online", () => unshown.clear());

// The cover photos waiting on the device (shop-doujinshi-covers D4): key in
// `photos` → {promise, urls}, urls being {thumb, full} object URLs once made,
// made once per page as `urls` are. forgetPhotos retires them once the photo
// is gone.
const photoUrls = new Map();
// The width the lists' thumbnail of a waiting photo is drawn at: about four
// times the 52 px box, so a 1600 px photo isn't decoded whole for each list
// surface (review M4).
const THUMB_WIDTH = 200;

// A photo in `photos` as object URLs, {thumb, full}: `thumb`, a small JPEG
// for the lists, `full`, the photo itself for the full-size view; null when
// the photo isn't there.
export function photoUrl(key) {
  if (!photoUrls.has(key)) {
    const held = { urls: null };
    held.promise = makePhotoUrls(key).then((urls) => {
      if (urls) held.urls = urls;
      else if (photoUrls.get(key) === held) photoUrls.delete(key);
      return urls;
    });
    photoUrls.set(key, held);
  }
  return photoUrls.get(key).promise;
}

async function makePhotoUrls(key) {
  const entry = await get("photos", key);
  if (!entry) return null;
  const blob = new Blob([entry.bytes], { type: entry.type });
  const full = URL.createObjectURL(blob);
  const small = await thumbnail(blob);
  return { full, thumb: small ? URL.createObjectURL(small) : full };
}

// The photo drawn THUMB_WIDTH wide on a canvas and encoded as JPEG, or null
// when it is no wider (the photo itself serves) or can't be drawn. Safari
// 16.7 lacks createImageBitmap's resize options, so the canvas does the
// scaling.
async function thumbnail(blob) {
  let bitmap = null;
  let canvas = null;
  try {
    bitmap = await createImageBitmap(blob);
    if (!(bitmap.width > THUMB_WIDTH)) return null;
    canvas = document.createElement("canvas");
    canvas.width = THUMB_WIDTH;
    canvas.height = Math.max(1, Math.round((bitmap.height * THUMB_WIDTH) / bitmap.width));
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    return await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
  } catch {
    return null;
  } finally {
    bitmap?.close?.();
    // WebKit frees a canvas's backing store only at garbage collection.
    if (canvas) canvas.width = canvas.height = 0;
  }
}

// The object URLs of photos no longer waiting, revoked once no image on the
// page shows them (review M6): a view not redrawn yet, such as the 会計
// board or 検索, may still show one.
const retired = new Set();

const shown = (url) =>
  [...(globalThis.document?.images ?? [])].some(
    (img) => img.src === url || img.dataset?.fullSrc === url,
  );

// Retires the object URLs of the photos not in `keep` (a Set of keys), and
// revokes every retired one that no image shows any more. Called before each
// draw, so a URL the draw replaces is revoked by a later one.
export function forgetPhotos(keep) {
  const retire = (urls) => {
    if (!urls) return;
    retired.add(urls.full);
    retired.add(urls.thumb);
  };
  for (const [key, held] of photoUrls) {
    if (keep.has(key)) continue;
    photoUrls.delete(key);
    if (held.urls) retire(held.urls);
    else held.promise.then(retire);
  }
  for (const url of retired) {
    if (shown(url)) continue;
    URL.revokeObjectURL(url);
    retired.delete(url);
  }
}

// Images fetched to show and not stored (imageSrc), one object URL per key,
// kept for the page's life as the saved ones are (`urls`), so a redraw
// reuses it rather than leaking a new one.
const fetched = new Map();

// Deletes the cached images whose keys are not in `keep`, and the "no image"
// and failure records of Amazon images not kept.
export async function pruneImages(keep) {
  const wanted = new Set(keep);
  for (const name of [AMAZON_NONE, AMAZON_FAILED]) {
    const records = (await get("prefs", name)) ?? {};
    const kept = Object.fromEntries(
      Object.entries(records).filter(([code]) => wanted.has(`${AMAZON_BUCKET}/${code}`)),
    );
    if (Object.keys(kept).length !== Object.keys(records).length) await put("prefs", kept, name);
  }
  for (const key of await keys("images")) {
    if (wanted.has(key)) continue;
    await del("images", key);
    if (urls.has(key)) URL.revokeObjectURL(urls.get(key));
    urls.delete(key);
  }
}
