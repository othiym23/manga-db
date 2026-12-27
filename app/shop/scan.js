// Scanning and typing ISBNs (spec client/shopping-pwa: Scan a barcode; design
// D11). The camera feeds frames to a BarcodeDetector: the native one when the
// browser has it, else the vendored ponyfill (vendor/barcode-detector.iife.js,
// a classic script defining window.BarcodeDetectionAPI) with its wasm from
// vendor/, never jsDelivr. A 978/979 code is accepted on two identical reads
// in a row; 192 (the price code under the ISBN) is dropped, and a 192 code
// alone asks for the upper barcode. The answer comes from
// isbn_lookup online, and from the snapshot and the local adds offline. A
// listed volume's result shows its listed copies as the list's cards, with
// their cart buttons (#268), and its pending copies too (#278): from
// isbn_lookup online, from the shop_pending_copy snapshot offline.
// A magazine's 491 code is accepted as an ISBN is, and a frame's 192 price
// bar never competes with it (pickCode); it is looked up by
// magazine_code_lookup online, and by D5's steps over isbn_holding and
// shop_magazine offline (shop-magazines D10). A catalogued issue's result is
// a volume's; an uncatalogued one is `{magazine} {年月次}`, 「未登録の号」.
// 「文字で読む」 gives the camera up for iOS Live Text and takes the text
// it inserts (shop-read-printed-isbn D4); the barcode loop never sees it.
import { db } from "./auth.js";
import { coverOf, imageSrc, markOf, OWNED_STATUSES, snapshot } from "./cache.js";
import { amazonImg } from "./cover.js";
import { addCreators } from "./creators.js";
import { applyLabels, t } from "./i18n.js";
import { chosenStatus, statusChoice } from "./adds.js";
import { all } from "./idb.js";
import {
  acceptCode,
  describeIssue,
  findIsbns,
  ISBN_CODE,
  issueDesignation,
  MAGAZINE_CODE,
  magazineRows,
  normalizeIsbn,
  pickCode,
  readMagazineCode,
  typedIsbns,
} from "./isbn.js";
import { renderCard, titleNodes } from "./lists.js";

export { acceptCode, MAGAZINE_CODE, normalizeIsbn };

const LOOKUP_TIMEOUT_MS = 5000;
const FRAME_INTERVAL_MS = 150;

// The owned set, as the schema's is_owned() defines it, in the item_status
// enum's order (the owned copies' line, shop-scan-verdict D3).
const OWNED_ORDER = OWNED_STATUSES; // cache.js keeps them, for the owned images
const OWNED = new Set(OWNED_ORDER);
// Which status a listed volume shows when its copies differ: the one nearest
// the shop first.
const LISTED_ORDER = [
  "in cart",
  "want",
  "queued",
  "research",
  "out of print",
  "proxy request",
  "ordered",
  "pending",
];

// Detection -----------------------------------------------------------------

let detector = null;

async function getDetector() {
  if (detector) return detector;
  const native = window.BarcodeDetector;
  if (native && (await native.getSupportedFormats?.())?.includes("ean_13")) {
    detector = new native({ formats: ["ean_13"] });
    return detector;
  }
  const api = window.BarcodeDetectionAPI;
  api.prepareZXingModule({
    overrides: { locateFile: () => "vendor/zxing_reader.wasm" },
  });
  detector = new api.BarcodeDetector({ formats: ["ean_13"] });
  return detector;
}

// The EAN-13 codes in a frame (a video, an image or an ImageBitmap). When an
// ISBN is in the frame the other codes are left out, so the 192 price code
// printed under it never competes.
export async function detectFrame(source) {
  const found = await (await getDetector()).detect(source);
  const codes = [...new Set(found.map((barcode) => barcode.rawValue))];
  const isbns = codes.filter((code) => ISBN_CODE.test(code));
  return isbns.length > 0 ? isbns : codes;
}

// The camera ------------------------------------------------------------------

let stream = null;
let starting = null;
let timer = null;
// Whether the scan view is reading printed text (D4): the camera is
// Live Text's then, so the view counts as not shown to the barcode loop.
let reading = false;

const video = () => document.getElementById("camera");
const scanShown = () =>
  !reading &&
  !document.getElementById("app").hidden &&
  !document.getElementById("view-scan").hidden;

function showCameraNote(shown) {
  const note = document.getElementById("camera-note");
  note.hidden = !shown;
  video().hidden = shown;
}

// One frame every FRAME_INTERVAL_MS while the scan view is shown.
function nextFrame() {
  timer = setTimeout(async () => {
    if (!stream) return;
    const el = video();
    if (scanShown() && el.readyState >= 2) {
      try {
        handleCodes(await detectFrame(el));
      } catch {
        // A frame the decoder can't read: the next one may be clear.
      }
    }
    if (stream) nextFrame();
  }, FRAME_INTERVAL_MS);
}

// The rear camera, asked for 1920 px wide (D11 wants 1280 or more, but a
// camera that can't is still better than none): only `ideal` constraints,
// and on OverconstrainedError a second try with the rear camera alone.
const CONSTRAINTS = {
  audio: false,
  video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 } },
};
const FALLBACK = { audio: false, video: { facingMode: "environment" } };

function getCamera() {
  const media = navigator.mediaDevices;
  return media.getUserMedia(CONSTRAINTS).catch((error) => {
    if (error?.name !== "OverconstrainedError") throw error;
    return media.getUserMedia(FALLBACK);
  });
}

const stopTracks = (media) => {
  for (const track of media?.getTracks() ?? []) track.stop();
};

const setTracks = (media, enabled) => {
  for (const track of media?.getTracks() ?? []) track.enabled = enabled;
};

const ended = (media) => media.getTracks().some((track) => track.readyState === "ended");

// How long the page may stay hidden before the stream is given up (D17).
const HIDDEN_STOP_MS = 5 * 60 * 1000;
// How long a video back from the background may stand still before its
// stream is replaced (WebKit bug 280394).
const STALL_CHECK_MS = 2000;
let hiddenTimer = null;

// The camera for the scan view (shop-adds-polish D10, #332, replacing #277's
// one stream per launch): iOS keeps the camera light on while the app holds a
// stream, even with its tracks disabled. So each opening of the scan view
// asks for the camera (iOS may prompt again), and leaving it stops the stream
// at once (stopCamera, from app.js). Only a hidden page keeps the stream,
// disabled (pauseCamera), for HIDDEN_STOP_MS. When it can't be had (refused,
// no camera), the view says so and typing remains.
export function startCamera() {
  if (stream && ended(stream)) stopCamera();
  if (stream) {
    resumeStream();
    return Promise.resolve();
  }
  if (starting) return starting;
  if (!navigator.mediaDevices?.getUserMedia) {
    showCameraNote(true);
    return Promise.resolve();
  }
  starting = getCamera()
    .then((media) => {
      stream = media;
      // While text is read the video stays hidden (review, Minor 5).
      if (!reading) showCameraNote(false);
      video().srcObject = media;
      // The owner left the scan view while the camera was being asked for:
      // stop it at once. The page went to the background instead: keep the
      // stream, disabled (the hidden timer gives it up after HIDDEN_STOP_MS).
      if (!scanShown()) stopCamera();
      else if (document.visibilityState !== "hidden") resumeStream();
      else setTracks(media, false);
    })
    .catch(() => {
      if (!reading) showCameraNote(true);
    })
    .finally(() => {
      starting = null;
    });
  return starting;
}

// The scan view is shown again: the tracks back on, the video playing, the
// frame loop running.
function resumeStream() {
  setTracks(stream, true);
  showCameraNote(false);
  video().play().catch(() => {});
  if (timer === null) nextFrame();
}

// Leaves the stream and its grant in place, with its tracks disabled and no
// frames read: only for the hidden page (iOS suspends capture in the
// background anyway), so a return to the scan view resumes without asking.
function pauseCamera() {
  clearTimeout(timer);
  timer = null;
  setTracks(stream, false);
  video()?.pause();
}

// Gives the stream up, so every track ends and the light goes out: on
// leaving the scan view (app.js), on pagehide, and after HIDDEN_STOP_MS in the
// background. The next スキャン tap asks for the camera again.
export function stopCamera() {
  clearTimeout(timer);
  timer = null;
  stopTracks(stream);
  stream = null;
  const el = video();
  if (el) el.srcObject = null;
}

// Back from the background on the scan view: a video that stands still is
// fed a new stream (WebKit bug 280394), which may ask again.
function checkStall() {
  const el = video();
  const kept = stream;
  const at = el.currentTime;
  setTimeout(() => {
    if (stream === kept && kept && scanShown() && el.currentTime === at) {
      stopCamera();
      startCamera();
    }
  }, STALL_CHECK_MS);
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") {
    pauseCamera();
    clearTimeout(hiddenTimer);
    hiddenTimer = setTimeout(stopCamera, HIDDEN_STOP_MS);
    return;
  }
  clearTimeout(hiddenTimer);
  hiddenTimer = null;
  if (!scanShown()) return;
  const kept = stream && !ended(stream);
  startCamera();
  if (kept) checkStall();
});
window.addEventListener("pagehide", stopCamera);

// Lookup ----------------------------------------------------------------------

function classify(statuses, known, waiting) {
  if (statuses.some((status) => OWNED.has(status))) return { kind: "owned" };
  if (statuses.length > 0) {
    const rank = (status) => {
      const i = LISTED_ORDER.indexOf(status);
      return i === -1 ? LISTED_ORDER.length : i;
    };
    const [status] = [...statuses].sort((a, b) => rank(a) - rank(b));
    return { kind: "listed", status };
  }
  // A 体現形 with no copy is known, not untracked (an add would be kept as
  // already tracked); shown as in the database but on no list.
  if (known) return { kind: "listed" };
  return { kind: waiting ? "waiting" : "untracked" };
}

const titleOf = (row) =>
  [row["著作の優先タイトル"], row["巻次"]].filter((part) => part != null && part !== "").join(" ");
// The title and 巻次 apart, for a title line that keeps the 巻次 with the
// title's end (titleLine; ui-audit-rules D3).
const partsOf = (row) => [row["著作の優先タイトル"], row["巻次"]];

// An add saved on this device and not yet settled (adds.js writes them:
// {op_id, isbn, …, state}, state mirrored from shop_add_state once sent).
async function localAddWaiting(isbn) {
  const adds = await all("adds");
  return adds.some(
    (add) => (add.isbn ?? add.payload?.isbn) === isbn && (add.state ?? "queued") === "queued",
  );
}

async function withTimeout(build) {
  const controller = new AbortController();
  let timer;
  const timeout = new Promise((resolve) => {
    timer = setTimeout(() => {
      controller.abort();
      resolve({ error: { name: "AbortError", message: "timeout" } });
    }, LOOKUP_TIMEOUT_MS);
  });
  try {
    return await Promise.race([build(controller.signal), timeout]);
  } catch (error) {
    return { error };
  } finally {
    clearTimeout(timer);
  }
}

// An isbn_lookup row's pending copies, as shop_copy-shaped rows marked
// `unlisted` (shop_copy leaves pending out): their cards let the owner put
// them in the cart (design D17, #278).
function pendingCopies(row) {
  const ids = row["個別資料_id"] ?? [];
  return ids.flatMap((id, i) =>
    row.item_statuses?.[i] === "pending"
      ? [
          {
            "個別資料_id": id,
            status: "pending",
            "体現形_id": row["体現形_id"],
            isbn: row.normalized_isbn,
            "巻次": row["巻次"],
            "版表示": row["版表示"],
            edition_type: row.edition_type,
            language: row.language,
            "著作_id": row["著作_id"],
            "著作の優先タイトル": row["著作の優先タイトル"],
            "シリーズ_id": null,
            "シリーズ": row["シリーズ"],
            "シリーズ内番号": row["シリーズ内番号"],
            "出版社_id": null,
            "出版社": row["出版社"],
            "出版者": row["出版者"],
            "キャリア種別": row["キャリア種別"],
            "成年コミック": row["成年コミック"],
            term_ids: [],
            series_ids: [],
            creators: row.creators ?? [],
            unlisted: true,
          },
        ]
      : [],
  );
}

async function lookupOnline(isbn) {
  const [found, adds] = await Promise.all([
    withTimeout((signal) => db.rpc("isbn_lookup", { isbn }).abortSignal(signal)),
    withTimeout((signal) =>
      db
        .from("shop_add_state")
        .select("shop_add_id")
        .eq("isbn", isbn)
        .eq("state", "queued")
        .limit(1)
        .retry(false)
        .abortSignal(signal),
    ),
  ]);
  if (found.error || adds.error) return null;
  const rows = found.data ?? [];
  const waiting = adds.data.length > 0 || (await localAddWaiting(isbn));
  return {
    ...classify(rows.flatMap((row) => row.item_statuses ?? []), rows.length > 0, waiting),
    statuses: rows.flatMap((row) => row.item_statuses ?? []),
    title: rows[0] ? titleOf(rows[0]) : null,
    parts: rows[0] ? partsOf(rows[0]) : null,
    pending: rows.flatMap(pendingCopies),
    images: imagesOfRow(rows[0]),
    credited: rows[0] ?? null,
  };
}

const plainIsbn = (code) => String(code ?? "").replace(/-/g, "");

// A result's cover and mark (triage-layout D9), from its first row: null for
// each it lacks (and for a server too old to send the columns).
function imagesOfRow(row) {
  return { cover: row ? coverOf(row) : null, mark: row ? markOf(row) : null };
}

async function lookupOffline(isbn) {
  const [holdings, adds, pending] = await Promise.all([
    snapshot("isbn_holding"),
    snapshot("shop_add_state"),
    snapshot("shop_pending_copy"),
  ]);
  const rows = holdings.filter((row) => row.isbn === isbn);
  const waiting =
    adds.some((add) => add.isbn === isbn && add.state === "queued") ||
    (await localAddWaiting(isbn));
  return {
    ...classify(rows.flatMap((row) => row.item_statuses ?? []), rows.length > 0, waiting),
    statuses: rows.flatMap((row) => row.item_statuses ?? []),
    title: rows[0] ? titleOf(rows[0]) : null,
    parts: rows[0] ? partsOf(rows[0]) : null,
    images: imagesOfRow(rows[0]),
    credited: rows[0] ?? null,
    // The pending copies' cards (D17, #278): shop_copy rows of their own,
    // marked unlisted as the online ones are.
    pending: pending
      .filter((row) => plainIsbn(row.isbn) === isbn)
      .map((row) => ({ ...row, unlisted: true })),
  };
}

// Whether the volume is owned, listed (with its status), waiting to be added
// or untracked: from the API, or, when it doesn't answer, from the snapshot
// and the adds on this device. Also the matched title, when there is one.
export async function lookupIsbn(isbn) {
  return (await lookupOnline(isbn)) ?? lookupOffline(isbn);
}

// magazine_code_lookup's rows for a 491 code (D5): from the API, or, when it
// doesn't answer, D5's steps over the snapshot (isbn.js magazineRows).
async function magazineLookup(code) {
  const found = await withTimeout((signal) =>
    db.rpc("magazine_code_lookup", { code }).abortSignal(signal),
  );
  if (!found.error) return found.data ?? [];
  const [holdings, magazines] = await Promise.all([
    snapshot("isbn_holding"),
    snapshot("shop_magazine"),
  ]);
  return magazineRows(code, holdings, magazines);
}

// A magazine code's result (D10): `issues`, each catalogued issue holding
// the code as a volume's result is (its own kind, status and title, keyed by
// 体現形_id: a pre-2026 code is shared by issues ten years apart), and
// `issue`, the uncatalogued reading, when there is one. The result's own
// kind and status are the issues' together; kind `issue` when only the
// reading is, and `notInDatabase` when nothing is.
export async function lookupMagazine(code) {
  const rows = await magazineLookup(code);
  const catalogued = rows.filter((row) => row.catalogued);
  const issue = rows.find((row) => !row.catalogued) ?? null;
  if (catalogued.length === 0) {
    return { kind: issue ? "issue" : "notInDatabase", issue, title: null, pending: [] };
  }
  return {
    ...classify(
      catalogued.flatMap((row) => row.item_statuses ?? []),
      true,
      false,
    ),
    title: titleOf(catalogued[0]),
    parts: partsOf(catalogued[0]),
    issues: catalogued.map((row) => ({
      ...classify(row.item_statuses ?? [], true, false),
      statuses: row.item_statuses ?? [],
      title: titleOf(row),
      parts: partsOf(row),
      id: row["体現形_id"],
    })),
    pending: [],
    issue,
  };
}

// How the 会計 board takes a 491 code (D11), from the snapshot: `placed`
// when it places exactly one issue, catalogued or creatable (a `jan` line);
// else an uncatalogued `magazine` line. `label` is the issue's title, or the
// magazine and the 年月次 the code reads as, or "" when it names neither.
export async function placeMagazine(code) {
  const [holdings, magazines] = await Promise.all([
    snapshot("isbn_holding"),
    snapshot("shop_magazine"),
  ]);
  const rows = magazineRows(code, holdings, magazines);
  const [row] = rows;
  const placed = rows.length === 1 && (row.catalogued || row.creatable);
  if (rows.length === 1 && row.catalogued) {
    return { placed, label: titleOf(row), id: row["体現形_id"] };
  }
  const reading = readMagazineCode(code);
  const magazine = magazines.find((m) => m["雑誌コード"] === reading?.["雑誌コード"]);
  const named = magazine && reading["月号"] !== null && reading.year !== null;
  return {
    placed,
    label: named
      ? `${magazine["著作の優先タイトル"]} ${issueDesignation(reading.year, reading["月号"])}`
      : "",
  };
}

// The ISBNs and magazine codes the snapshot shows owned (isbn_holding rows
// with an owned copy), for the board's 「複本」 hint.
export async function ownedIsbns() {
  const holdings = await snapshot("isbn_holding");
  return new Set(
    holdings
      .filter((row) => (row.item_statuses ?? []).some((status) => OWNED.has(status)))
      .flatMap((row) => [plainIsbn(row.isbn), row["書籍JANコード"]])
      .filter((code) => code),
  );
}

// Whether a snapshot row is the volume or issue of `code`: an ISBN, or a
// magazine issue's 491 code (D9).
const hasCode = (row, code) => plainIsbn(row.isbn) === code || row["書籍JANコード"] === code;

// The listed copies (shop_copy rows) of an ISBN or magazine code, in copy id
// order: one card each on a listed volume's or issue's result (#268). `ids`
// are 体現形_ids whose copies count too: a magazine issue catalogued with no
// code (D5 step 2) is found by its 巻次, not its code.
async function listedCopies(code, ids = []) {
  return (await snapshot("shop_copy"))
    .filter((row) => hasCode(row, code) || ids.includes(row["体現形_id"]))
    .sort((a, b) => a["個別資料_id"] - b["個別資料_id"]);
}

// A result's issues' 体現形_ids (lookupMagazine), for listedCopies.
const issueIds = (result) => (result.issues ?? []).map((issue) => issue.id);

// The copy 「＋ スキャンして追加」 puts in the cart for a listed ISBN
// (receipt-details D26): the first of the result's cards with a status
// shop_copy lists other than in cart, or null, which leaves an ISBN-only
// line. An allow-list: a copy just bought stays in the device's shop_copy as
// `purchased` until the next refresh, and must never be carted again.
const CARTABLE = new Set(["research", "queued", "want", "out of print"]);

// `id` is a magazine issue's 体現形_id (placeMagazine), when it has one.
export async function boardCopy(isbn, id = null) {
  const ids = id === null || id === undefined ? [] : [id];
  return (await listedCopies(isbn, ids)).find((row) => CARTABLE.has(row.status)) ?? null;
}

// What the board's ISBN-only and magazine-code lines show (receipt-details
// D27; shop-magazines D11), by ISBN or code: the
// snapshot's title and 巻次, and a label from the lookup's own classify: a
// pending copy (a followed series' new volume) is シリーズ新刊; untracked,
// waiting or known with no copy is 新規; owned has none (the line's 複本 mark
// says it), nor has any other listed status.
export async function isbnFacts(isbns) {
  const holdings = await snapshot("isbn_holding");
  const facts = new Map();
  for (const isbn of new Set(isbns)) {
    const rows = holdings.filter((row) => hasCode(row, isbn));
    const { kind, status } = classify(
      rows.flatMap((row) => row.item_statuses ?? []),
      rows.length > 0,
      false,
    );
    let label = null;
    if (kind === "listed" && status === "pending") label = "boardSeriesNew";
    else if (kind !== "owned" && !status) label = "boardNew";
    facts.set(isbn, {
      title: rows[0] ? titleOf(rows[0]) : null,
      parts: rows[0] ? partsOf(rows[0]) : null,
      label,
    });
  }
  return facts;
}

// The view ----------------------------------------------------------------------

// Where an accepted ISBN goes: null shows the lookup; a function (the 会計
// board's 「＋ スキャンして追加」) takes it instead.
let target = null;
// The previous camera read, and the ISBN on show (a code held in front of the
// camera is read every frame, and is looked up once).
let last = null;
let shown = null;
let lookups = 0;
// The result on show, as {isbn, result}, redrawn by refreshResult.
let current = null;

export function scanInto(fn) {
  target = fn;
  shown = null;
  last = null;
  document.getElementById("scan-target").hidden = !fn;
}

function showHint(key) {
  const hint = document.getElementById("scan-hint");
  hint.hidden = !key;
  if (key) {
    hint.dataset.i18n = key;
    applyLabels(hint.parentElement);
  }
}

function clearResult() {
  lookups += 1; // a lookup still running is no longer wanted
  current = null;
  document.getElementById("scan-result")?.remove();
  document.getElementById("scan-choice")?.remove();
}

function line(className, text, key) {
  const p = document.createElement("p");
  p.className = className;
  if (key) p.dataset.i18n = key;
  else p.textContent = text;
  return p;
}

// The verdicts' icons (shop-scan-verdict D2): a shape of its own for each,
// drawn in the band's text colour, so no answer rests on colour alone.
const ICONS = {
  check: '<circle cx="12" cy="12" r="9.5"/><path d="M7.5 12.5l3 3 6-6.5"/>',
  bookmark: '<path d="M6.5 3h11v18l-5.5-4.5L6.5 21z"/>',
  cart: '<path d="M2 3.5h3l2.4 11h10.8l2.3-8H6.2"/><circle cx="9.5" cy="19.5" r="1.6"/><circle cx="17" cy="19.5" r="1.6"/>',
  clock: '<circle cx="12" cy="12" r="9.5"/><path d="M12 6.5V12l3.5 2.5"/>',
  magnifier: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/>',
  plus: '<circle cx="12" cy="12" r="9.5"/><path d="M12 7.5v9M7.5 12h9"/>',
  hourglass: '<path d="M6 2.5h12M6 21.5h12M7.5 2.5v3.5l4.5 6-4.5 6v3.5M16.5 2.5v3.5l-4.5 6 4.5 6v3.5"/>',
  dash: '<circle cx="12" cy="12" r="9.5"/><path d="M7.5 12h9"/>',
  slash: '<circle cx="12" cy="12" r="9.5"/><path d="M5.5 5.5l13 13"/>',
};

// A result's verdict (D1, D2): its word's label key, its band (the fill,
// shop.css) and its icon. `status` is a listed result's status, the
// copies' first in LISTED_ORDER.
function verdictOf(kind, status) {
  if (kind === "owned") return { key: "owned", band: "owned", icon: "check" };
  if (kind === "listed" && status === "in cart") {
    return { key: "status.in cart", band: "cart", icon: "cart" };
  }
  if (kind === "listed" && status === "want") {
    return { key: "status.want", band: "want", icon: "bookmark" };
  }
  if (kind === "listed" && status) {
    const icon = status === "research" ? "magnifier" : "clock";
    return { key: `status.${status}`, band: "listed", icon };
  }
  if (kind === "listed") return { key: "knownOnly", band: "muted", icon: "dash" };
  if (kind === "waiting") return { key: "waiting", band: "muted", icon: "hourglass" };
  if (kind === "untracked") return { key: "untracked", band: "untracked", icon: "plus" };
  if (kind === "issue") return { key: "issueNotCatalogued", band: "untracked", icon: "plus" };
  return { key: "notInDatabase", band: "muted", icon: "slash" };
}

// The verdict band (D1): the result's first line, its icon and word, read by
// VoiceOver within #scan-output's role="status".
function verdict(kind, status) {
  const { key, band, icon } = verdictOf(kind, status);
  const p = document.createElement("p");
  p.className = "verdict";
  p.dataset.band = band;
  p.dataset.icon = icon;
  p.innerHTML =
    '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" ' +
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
    `${ICONS[icon]}</svg>`;
  const word = document.createElement("span");
  word.dataset.i18n = key;
  p.append(word);
  return p;
}

// What an owned result holds (D3): the owned copies' statuses, each once,
// in the enum's order, with 「×N」 when N copies, more than one, have it:
// 「本棚 ×2 · 箱詰」. Each status and its count kept on one line.
function ownedCopies(statuses) {
  const p = document.createElement("p");
  p.className = "owned-copies";
  const parts = OWNED_ORDER.flatMap((status) => {
    const n = statuses.filter((one) => one === status).length;
    if (n === 0) return [];
    const part = document.createElement("span");
    part.className = "keep";
    const name = document.createElement("span");
    name.dataset.i18n = `status.${status}`;
    part.append(name);
    if (n > 1) {
      const count = document.createElement("span");
      count.dataset.i18n = "copies";
      count.dataset.n = String(n);
      part.append(" ", count);
    }
    return [part];
  });
  parts.forEach((part, i) => p.append(...(i > 0 ? [" · ", part] : [part])));
  return p;
}

// A copy's card on a result: as the list's, less the status the band names
// (D4), said once.
function resultCard(row, status) {
  const card = renderCard(row);
  if (row.status === status) card.querySelector(".status")?.remove();
  return card;
}

// A listed volume whose copies the snapshot holds shows each copy as the
// list's card (#268), its status read from them, so a cart toggle redraws
// the result as it does the list. Otherwise (owned, known only, waiting,
// untracked, or a listing the snapshot hasn't caught up with) the result is
// its lines: the title, when known, then the ISBN. Either way the verdict
// band leads (shop-scan-verdict D1).
function renderResult(isbn, found, copies) {
  if (found.issues) {
    renderIssues(isbn, found, copies);
    return;
  }
  renderVolume(isbn, found, copies);
}

// A result's title line: the 巻次 kept with the title's end when the parts
// are known (ui-audit-rules D3), else `title` as it is.
function titleLine(title, parts) {
  const p = line("title", title);
  if (parts) p.replaceChildren(...titleNodes(...parts));
  return p;
}

// A no-card result's card (triage-layout D9), with the creators of
// `credited`, the volume's row: the 書影 (saved, else fetched;
// else, online, Amazon's for a 978 ISBN) first, the lines in a .body, the
// mark last. An image that can't be had leaves no element.
function heldCard(isbn, kind, title, parts, statuses, images, credited) {
  const card = document.createElement("article");
  card.className = "card held";
  const body = document.createElement("div");
  body.className = "body";
  if (title) {
    body.append(titleLine(title, parts));
    addCreators(body, credited);
  }
  body.append(line("isbn", isbn));
  if (kind === "owned") body.append(ownedCopies(statuses));
  card.append(body);
  const image = (src, className, key) => {
    const img = document.createElement("img");
    img.className = className;
    img.src = src;
    img.alt = t(key);
    return img;
  };
  const cover = images?.cover
    ? imageSrc(images.cover).then((src) => {
        if (src) card.prepend(image(src, "cover", "cover"));
      })
    : null;
  if (!images?.cover && navigator.onLine) {
    const img = amazonImg(isbn);
    if (img) {
      img.className = "cover";
      card.prepend(img);
    }
  }
  const mark = imageSrc(images?.mark ?? null).then((src) => {
    if (src) card.append(image(src, "mark", "mark"));
  });
  // Both looked for (drawn, or found missing): data-images="settled".
  Promise.allSettled([cover, mark]).then(() => {
    card.dataset.images = "settled";
  });
  return card;
}

function renderVolume(
  isbn,
  {
    kind,
    status: found,
    statuses = [],
    title,
    parts = null,
    pending = [],
    issue = null,
    images = null,
    credited = null,
  },
  copies,
) {
  // The snapshot's row wins: a pending copy put in the cart is in it then.
  const listed = new Set(copies.map((row) => row["個別資料_id"]));
  const extra = pending.filter((row) => !listed.has(row["個別資料_id"]));
  const cards = kind === "listed" ? [...copies, ...extra] : [];
  const status =
    cards.length > 0 ? classify(cards.map((row) => row.status), true, false).status : found;
  const result = document.createElement("div");
  result.id = "scan-result";
  result.dataset.kind = kind;
  result.dataset.isbn = isbn;
  if (status) result.dataset.status = status;
  result.append(verdict(kind, status));
  if (cards.length > 0) {
    result.append(...cards.map((row) => resultCard(row, status)));
  } else if (kind === "owned" || (kind === "listed" && title)) {
    // An owned or known volume (triage-layout D9): a card, its cover left
    // and mark right, around the title, the ISBN and the owned copies.
    result.append(heldCard(isbn, kind, title, parts, statuses, images, credited));
  } else if (kind !== "issue") {
    // The title, then the ISBN once (a card shows its own: shop-adds-polish,
    // owner's answer 5), in regular weight (D4).
    if (title) result.append(titleLine(title, parts));
    result.append(line("isbn", isbn));
  }
  if (issue) result.append(...issueLines(isbn, issue, kind !== "issue"));
  if (kind === "untracked") {
    // The status the copy gets, then 「追加」: app.js saves the add
    // (adds.js), on this `shop:add` event.
    const choice = statusChoice();
    result.append(choice);
    const add = document.createElement("button");
    add.type = "button";
    add.className = "add primary"; // the result's one filled control (D5)
    add.dataset.i18n = "add";
    add.addEventListener("click", () =>
      document.dispatchEvent(
        new CustomEvent("shop:add", { detail: { isbn, copy_status: chosenStatus(choice) } }),
      ),
    );
    result.append(add);
  }
  if (kind === "owned") {
    // 「カゴに入れる」: app.js asks, then puts another copy on the board.
    const cart = document.createElement("button");
    cart.type = "button";
    cart.className = "cart-owned";
    cart.dataset.i18n = "addToCart";
    cart.addEventListener("click", () =>
      document.dispatchEvent(new CustomEvent("shop:cart-owned", { detail: { code: isbn, label: title } })),
    );
    result.append(cart);
  }
  applyLabels(result);
  document.getElementById("scan-output").replaceChildren(result);
}

// A catalogued magazine code's result (D10): the band for the issues
// together, then each issue holding the code as a volume's result is,
// matched to its copies by 体現形_id (a pre-2026 code is shared by issues
// ten years apart): a listed issue's cards, or its title, with its owned
// copies and 「カゴに入れる」 when owned; then the uncatalogued reading, when
// there is one. The code once, after the first title, when no card shows it.
function renderIssues(code, { kind, issues, issue }, copies) {
  const blocks = issues.map((one) => ({
    one,
    cards:
      one.kind === "listed" ? copies.filter((row) => row["体現形_id"] === one.id) : [],
  }));
  const shown = blocks.flatMap(({ cards }) => cards);
  const { status } = classify(
    blocks.flatMap(({ one, cards }) =>
      cards.length > 0 ? cards.map((row) => row.status) : one.statuses,
    ),
    true,
    false,
  );
  // Each issue's own verdict, in a line of its own, only where the band
  // can't say it for all: the issues' verdicts differ, or an uncatalogued
  // reading sits beside them; never for an owned one, whose copies' line
  // says it (review M2).
  const verdicts = new Set(blocks.map(({ one }) => verdictOf(one.kind, one.status).key));
  const several = verdicts.size > 1 || Boolean(issue);
  const result = document.createElement("div");
  result.id = "scan-result";
  result.dataset.kind = kind;
  result.dataset.isbn = code;
  if (status) result.dataset.status = status;
  result.append(verdict(kind, status));
  let codeShown = shown.length > 0;
  for (const { one, cards } of blocks) {
    if (cards.length > 0) {
      result.append(...cards.map((row) => resultCard(row, status)));
      continue;
    }
    result.append(titleLine(one.title, one.parts));
    if (!codeShown) {
      result.append(line("isbn", code));
      codeShown = true;
    }
    if (several && one.kind !== "owned") {
      result.append(line("issue-kind", null, verdictOf(one.kind, one.status).key));
    }
    if (one.kind === "owned") result.append(ownedCopies(one.statuses));
    if (one.kind === "owned") {
      // 「カゴに入れる」: app.js asks, then puts another copy on the board.
      const cart = document.createElement("button");
      cart.type = "button";
      cart.className = "cart-owned";
      cart.dataset.i18n = "addToCart";
      cart.addEventListener("click", () =>
        document.dispatchEvent(
          new CustomEvent("shop:cart-owned", { detail: { code, label: one.title } }),
        ),
      );
      result.append(cart);
    }
  }
  if (issue) result.append(...issueLines(code, issue, true));
  applyLabels(result);
  document.getElementById("scan-output").replaceChildren(result);
}

// An uncatalogued issue's lines (D10): `{magazine} {年月次}`, then its code
// when it is the result's verdict (「未登録の号」 is then the band's), or
// 「未登録の号」 in a line of its own when it follows catalogued issues
// (`beside`); the year when it was inferred from a pre-2026 code, and, when
// the issue can be created, 「欲しい」, which queues its want (app.js, on
// `shop:want-issue`) and then reads 「欲しい ✓」, and 「カゴに入れる」, which
// puts a line for it on the 会計 board (app.js, on `shop:cart-issue`); none
// for a magazine numbered by 通巻.
function issueLines(code, row, beside) {
  const { title, yearInferred, actions } = describeIssue(row);
  const nodes = [
    line("title", title),
    beside ? line("issue-kind", null, "issueNotCatalogued") : line("isbn", code),
  ];
  if (yearInferred !== null) {
    // By key, so a language switch redraws it (applyLabels fills {year}).
    const year = line("year-inferred", null, "yearInferred");
    year.dataset.year = yearInferred;
    nodes.push(year);
  }
  if (actions.includes("want")) {
    const want = document.createElement("button");
    want.type = "button";
    want.className = "want-issue";
    want.dataset.i18n = "wantIssue";
    want.addEventListener("click", () => {
      want.disabled = true;
      want.dataset.i18n = "wantedIssue";
      applyLabels(want.parentElement);
      document.dispatchEvent(
        new CustomEvent("shop:want-issue", { detail: { code, label: title } }),
      );
    });
    nodes.push(want);
  }
  if (actions.includes("cart")) {
    const cart = document.createElement("button");
    cart.type = "button";
    cart.className = "cart-issue";
    cart.dataset.i18n = "addToCart";
    cart.addEventListener("click", () =>
      document.dispatchEvent(
        new CustomEvent("shop:cart-issue", { detail: { code, label: title } }),
      ),
    );
    nodes.push(cart);
  }
  return nodes;
}

async function accept(isbn) {
  showHint(null);
  if (target) {
    // One ISBN per 「＋ スキャンして追加」 tap: the target is dropped before it
    // runs, so the frames that follow add nothing.
    const take = target;
    scanInto(null);
    try {
      await take(isbn);
    } catch (error) {
      console.error(error);
      showHint("addFailed");
    }
    return;
  }
  clearResult();
  const mine = lookups;
  const lookup = MAGAZINE_CODE.test(isbn) ? lookupMagazine : lookupIsbn;
  const result = await lookup(isbn);
  const copies = await listedCopies(isbn, issueIds(result));
  if (mine !== lookups) return;
  current = { isbn, result };
  renderResult(isbn, result, copies);
}

// A pending copy on the result on show, by id, for the cart (app.js).
export function resultCopy(id) {
  return current?.result.pending?.find((row) => row["個別資料_id"] === id);
}

// Redraws the result on show from the snapshot's copies, with no new lookup:
// after a cart toggle (app.js), the result's cards and the list agree.
export async function refreshResult() {
  if (!current) return;
  const { isbn, result } = current;
  const mine = lookups;
  const copies = await listedCopies(isbn, issueIds(result));
  if (mine === lookups && current?.isbn === isbn) renderResult(isbn, result, copies);
}

// What the camera loop calls with each frame's codes: an ISBN when one is in
// the frame, else a magazine's 491 code, else the first (pickCode).
export function handleCodes(codes) {
  const code = pickCode(codes);
  if (code === null) return;
  const read = acceptCode(code, last);
  last = read.last;
  if (read.hint) {
    // A 192 read while a result is shown is the code under the ISBN coming
    // into view: the result stays.
    if (document.getElementById("scan-result")) return;
    showHint("scanUpper");
    return;
  }
  if (!read.code || read.code === shown) return;
  shown = read.code;
  accept(read.code);
}

// Several ISBNs in one text (D5): one button each, in the order found; the
// one tapped is looked up as a scan's.
function showChoice(isbns) {
  clearResult();
  showHint(null);
  const choice = document.createElement("div");
  choice.id = "scan-choice";
  choice.append(line("choose", null, "chooseIsbn"));
  for (const isbn of isbns) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "isbn";
    button.textContent = isbn;
    button.addEventListener("click", () => {
      choice.remove();
      shown = isbn;
      accept(isbn);
    });
    choice.append(button);
  }
  applyLabels(choice);
  document.getElementById("scan-output").replaceChildren(choice);
}

// Text that may hold ISBNs: Live Text's insertion, or a paste (D2, D3).
// One is taken as a scan's; several are offered (D5); none says so.
// Returns whether an ISBN was taken.
export function lookUpText(raw) {
  return takeIsbns(findIsbns(raw));
}

function takeIsbns(isbns) {
  if (isbns.length === 1) {
    [shown] = isbns;
    accept(shown);
    return true;
  }
  if (isbns.length > 1) {
    showChoice(isbns);
    return false;
  }
  clearResult();
  showHint("noIsbnFound");
  return false;
}

// Reading printed text (D4): the barcode reader's stream is given up, so
// iOS Live Text has the camera and the light goes out; the ISBN form and
// the video give way to the text field (app.js empties and focuses it).
function showReading(on) {
  reading = on;
  document.getElementById("text-read").hidden = !on;
  document.getElementById("isbn-form").hidden = on;
  document.getElementById("read-text").hidden = on;
  if (on) {
    video().hidden = true;
    document.getElementById("camera-note").hidden = true;
  }
}

export function readText() {
  stopCamera();
  showReading(true);
  showHint(null);
}

// Back to barcodes, on the scan view (「バーコードに戻る」): the camera is
// asked for again and the frame loop resumes, as on opening the view.
export function readBarcodes() {
  endTextRead();
  return startCamera();
}

// Text reading ends (app.js, on any change of view): the scan view opens on
// barcodes next time.
export function endTextRead() {
  if (!reading) return;
  showReading(false);
  video().hidden = false;
}

// A typed ISBN: any form isbn_normalize takes (full-width, hyphenated,
// ISBN-10), or a magazine's 491 code, read as typed (shop-magazines D10). A
// 192 code asks for the upper barcode, as a scanned one does.
// Anything else that isn't one ISBN is searched for ISBNs, as a pasted
// 日本図書コード (shop-read-printed-isbn D3).
// Returns whether the ISBN was taken (app.js then readies the field).
export function submitTyped(raw) {
  const isbn = normalizeIsbn(raw);
  if (isbn?.startsWith("192")) {
    clearResult();
    showHint("scanUpper");
    return false;
  }
  if (!isbn || !(ISBN_CODE.test(isbn) || MAGAZINE_CODE.test(isbn))) {
    const found = typedIsbns(raw);
    if (found.length > 0) return takeIsbns(found);
    clearResult();
    showHint("invalidCode");
    return false;
  }
  shown = isbn;
  accept(isbn);
  return true;
}
