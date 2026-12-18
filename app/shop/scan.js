// Scanning and typing ISBNs (spec client/shopping-pwa: Scan a barcode; design
// D11). The camera feeds frames to a BarcodeDetector: the native one when the
// browser has it, else the vendored ponyfill (vendor/barcode-detector.iife.js,
// a classic script defining window.BarcodeDetectionAPI) with its wasm from
// vendor/, never jsDelivr. A 978/979 code is accepted on two identical reads
// in a row; 192 (the price code under the ISBN) and 491 are dropped, and a
// 192 code alone asks for the upper barcode. The answer comes from
// isbn_lookup online, and from the snapshot and the local adds offline. A
// listed volume's result shows its listed copies as the list's cards, with
// their cart buttons (#268).
import { db } from "./auth.js";
import { snapshot } from "./cache.js";
import { applyLabels } from "./i18n.js";
import { all } from "./idb.js";
import { acceptCode, ISBN_CODE, normalizeIsbn } from "./isbn.js";
import { renderCard } from "./lists.js";

export { acceptCode, normalizeIsbn };

const LOOKUP_TIMEOUT_MS = 5000;
const FRAME_INTERVAL_MS = 150;

// The owned set, as the schema's is_owned() defines it.
const OWNED = new Set(["purchased", "shelved", "boxed", "stored", "superseded"]);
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

const video = () => document.getElementById("camera");
const scanShown = () =>
  !document.getElementById("app").hidden && !document.getElementById("view-scan").hidden;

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

// Starts the camera for the scan view. The owner's decision (2026-12-14,
// overriding D11's one stream for the session): the stream lives only while
// the scan view is shown, so the camera light goes out elsewhere, at the
// cost of a possible permission prompt on the next スキャン tap. When it
// can't be had (refused, no camera), the view says so and typing remains.
export function startCamera() {
  if (stream || starting) return starting ?? Promise.resolve();
  if (!navigator.mediaDevices?.getUserMedia) {
    showCameraNote(true);
    return Promise.resolve();
  }
  starting = getCamera()
    .then(async (media) => {
      // The page went to the background, or the owner left the scan view,
      // while the camera was being asked for.
      if (document.visibilityState === "hidden" || !scanShown()) {
        stopTracks(media);
        return;
      }
      stream = media;
      showCameraNote(false);
      const el = video();
      el.srcObject = media;
      await el.play().catch(() => {});
      nextFrame();
    })
    .catch(() => showCameraNote(true))
    .finally(() => {
      starting = null;
    });
  return starting;
}

// Stops every track: on leaving the scan view (app.js), and in the
// background (WebKit bug 280394: a stream kept there stops delivering
// frames). Back in the foreground on the scan view, or at the next スキャン
// tap, the camera is asked for again.
export function stopCamera() {
  clearTimeout(timer);
  timer = null;
  stopTracks(stream);
  stream = null;
  const el = video();
  if (el) el.srcObject = null;
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") stopCamera();
  else if (scanShown()) startCamera();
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
    title: rows[0] ? titleOf(rows[0]) : null,
  };
}

async function lookupOffline(isbn) {
  const [holdings, adds] = await Promise.all([snapshot("isbn_holding"), snapshot("shop_add_state")]);
  const rows = holdings.filter((row) => row.isbn === isbn);
  const waiting =
    adds.some((add) => add.isbn === isbn && add.state === "queued") ||
    (await localAddWaiting(isbn));
  return {
    ...classify(rows.flatMap((row) => row.item_statuses ?? []), rows.length > 0, waiting),
    title: rows[0] ? titleOf(rows[0]) : null,
  };
}

// Whether the volume is owned, listed (with its status), waiting to be added
// or untracked: from the API, or, when it doesn't answer, from the snapshot
// and the adds on this device. Also the matched title, when there is one.
export async function lookupIsbn(isbn) {
  return (await lookupOnline(isbn)) ?? lookupOffline(isbn);
}

// The listed copies (shop_copy rows) of an ISBN, in copy id order: one card
// each on a listed volume's result (#268).
async function listedCopies(isbn) {
  const plain = (code) => String(code ?? "").replace(/-/g, "");
  return (await snapshot("shop_copy"))
    .filter((row) => plain(row.isbn) === isbn)
    .sort((a, b) => a["個別資料_id"] - b["個別資料_id"]);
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
}

function line(className, text, key) {
  const p = document.createElement("p");
  p.className = className;
  if (key) p.dataset.i18n = key;
  else p.textContent = text;
  return p;
}

// A listed volume whose copies the snapshot holds shows each copy as the
// list's card (#268), its status read from them, so a cart toggle redraws
// the result as it does the list. Otherwise (owned, known only, waiting,
// untracked, or a listing the snapshot hasn't caught up with) the result is
// its lines: the ISBN, title, kind and status.
function renderResult(isbn, { kind, status: found, title }, copies) {
  const cards = kind === "listed" ? copies : [];
  const status =
    cards.length > 0 ? classify(cards.map((row) => row.status), true, false).status : found;
  const result = document.createElement("div");
  result.id = "scan-result";
  result.dataset.kind = kind;
  result.dataset.isbn = isbn;
  if (status) result.dataset.status = status;
  result.append(line("isbn", isbn));
  if (cards.length > 0) {
    result.append(...cards.map(renderCard));
  } else {
    if (title) result.append(line("title", title));
    result.append(line("kind", null, kind === "listed" && !status ? "knownOnly" : kind));
    if (status) result.append(line("status", null, `status.${status}`));
  }
  if (kind === "untracked") {
    // 「追加」: app.js saves the add (adds.js), on this `shop:add` event.
    const add = document.createElement("button");
    add.type = "button";
    add.className = "add";
    add.dataset.i18n = "add";
    add.addEventListener("click", () =>
      document.dispatchEvent(new CustomEvent("shop:add", { detail: { isbn } })),
    );
    result.append(add);
  }
  applyLabels(result);
  document.getElementById("scan-output").replaceChildren(result);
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
  const [result, copies] = await Promise.all([lookupIsbn(isbn), listedCopies(isbn)]);
  if (mine !== lookups) return;
  current = { isbn, result };
  renderResult(isbn, result, copies);
}

// Redraws the result on show from the snapshot's copies, with no new lookup:
// after a cart toggle (app.js), the result's cards and the list agree.
export async function refreshResult() {
  if (!current) return;
  const { isbn, result } = current;
  const mine = lookups;
  const copies = await listedCopies(isbn);
  if (mine === lookups && current?.isbn === isbn) renderResult(isbn, result, copies);
}

// What the camera loop calls with each frame's codes: an ISBN when one is in
// the frame, else the first code.
export function handleCodes(codes) {
  const code = codes.find((c) => ISBN_CODE.test(c)) ?? codes[0];
  if (code === undefined) return;
  const read = acceptCode(code, last);
  last = read.last;
  if (read.hint) {
    // A 192 read while a result is shown is the code under the ISBN coming
    // into view: the result stays.
    if (document.getElementById("scan-result")) return;
    showHint("scanUpper");
    return;
  }
  if (!read.isbn || read.isbn === shown) return;
  shown = read.isbn;
  accept(read.isbn);
}

// A typed ISBN: any form isbn_normalize takes (full-width, hyphenated,
// ISBN-10). A 192 code asks for the upper barcode, as a scanned one does.
export function submitTyped(raw) {
  const isbn = normalizeIsbn(raw);
  if (isbn?.startsWith("192")) {
    clearResult();
    showHint("scanUpper");
    return;
  }
  if (!isbn || !ISBN_CODE.test(isbn)) {
    clearResult();
    showHint("invalidIsbn");
    return;
  }
  shown = isbn;
  accept(isbn);
}
