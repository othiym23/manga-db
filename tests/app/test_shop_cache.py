"""app/shop/cache.js's cacheImages, run in bun with auth.js and idb.js stubbed
(spec client/shopping-pwa: Image saving is shown; design D9, #259): what it
reports as each image is stored, and where storage running out stops it. One
bun process answers every case."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

CACHE_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "cache.js"
COVER_READS = (
    Path(__file__).resolve().parents[1]
    / "deploy"
    / "fixtures"
    / "doujinshi_cover_reads.json"
)

# auth.js needs the vendored supabase-js and config.js, idb.js IndexedDB:
# both are swapped for stubs that read globalThis.__db and __idb.
SCRIPT = r"""
Bun.plugin({ name: "stub", setup(build) {
  build.onLoad({ filter: /\/app\/shop\/auth\.js$/ }, () => ({ loader: "js",
    contents: "export const db = globalThis.__db;" +
      "export const REQUEST_TIMEOUT_MS = 0;" +
      "export const timed = async (build) => { try { return await build(new AbortController().signal); }" +
      " catch (error) { return { error, status: 0 }; } };" }));
  build.onLoad({ filter: /\/app\/shop\/idb\.js$/ }, () => ({ loader: "js",
    contents: "const s = () => globalThis.__idb;" +
      "export const keys = (...a) => s().keys(...a);" +
      "export const put = (...a) => s().put(...a);" +
      "export const get = (...a) => s().get(...a);" +
      "export const del = (...a) => s().del(...a);" +
      "export const tx = (...a) => s().tx(...a);" }));
}});

// A path containing "fail" can't be downloaded. Each download's options and
// the most in flight at once are recorded (triage-layout: test_owned_lanes).
const flight = { now: 0, most: 0, options: [] };
globalThis.__db = { storage: { from: () => ({ download: async (path, options) => {
  flight.now += 1;
  flight.most = Math.max(flight.most, flight.now);
  flight.options.push(options ?? null);
  await new Promise((r) => setTimeout(r, Math.random() * 5));
  flight.now -= 1;
  if (path.includes("fail")) return { data: null, error: new Error("404") };
  return { data: { type: "image/png", arrayBuffer: async () => new ArrayBuffer(1) },
           error: null };
} }) } };

// Amazon (pwa-amazon-covers D4): fetch answers a 978 ISBN-10 from `shelf`
// (code → {type, w, h}), "cut" with a network failure; createImageBitmap reads
// the size the stub fetch put in the blob's type ("image/x-WxH").
const amazonCalls = [];
let shelf = {};
globalThis.fetch = async (url, options) => {
  amazonCalls.push({ url, options });
  await new Promise((r) => setTimeout(r, 20));
  const code = url.match(/\/P\/(\w+)\./)[1];
  if (shelf[code] === "cut") throw new TypeError("Failed to fetch");
  const [w, h] = shelf[code] ?? [300, 475];
  return { ok: true, blob: async () => new Blob(["x"], { type: `image/x-${w}x${h}` }) };
};
globalThis.createImageBitmap = async (blob) => {
  const [w, h] = blob.type.slice(8).split("x").map(Number);
  return { width: w, height: h, close() {} };
};

const cache = await import(process.argv[1]);
const { cacheImages, hasRoom, imagesOf, keepKeys, ownedImagesOf, pruneImages } = cache;
// The live 同人誌_書影 reply (fixtures/doujinshi_cover_reads.json, task 2.1)
// and a second 同人誌's main cover.
const coverRows = [
  ...JSON.parse(process.argv[2]).rest.body,
  { "同人誌_id": 99, image_path: "99/b.png", image_mime: "image/png" },
];
const image = (path) => ({ bucket: "cover_image", path, mime: null });

// have: keys already stored; paths: listed; room: puts accepted before
// QuotaExceededError (null: no limit).
async function run({ have, paths, room = null, none = {}, failed = {}, shelf: s = {},
                    options }) {
  const stored = [...have];
  const prefs = { amazonNone: { ...none }, amazonFailed: { ...failed } };
  shelf = s;
  amazonCalls.length = 0;
  globalThis.__idb = {
    keys: async () => [...stored],
    get: async (store, key) => (store === "prefs" ? prefs[key] : undefined),
    del: async (store, key) => { stored.splice(stored.indexOf(key), 1); },
    put: async (store, entry, key) => {
      if (store === "prefs") { prefs[key] = entry; return; }
      if (room !== null && stored.length - have.length >= room) {
        throw new DOMException("full", "QuotaExceededError");
      }
      stored.push(key);
    },
  };
  const progress = [];
  const result = await cacheImages(
    paths.map((p) => (typeof p === "string" ? image(p) : p)),
    (p) => progress.push({ ...p }),
    ...(options ? [options] : []),
  );
  return { result, progress, stored, prefs: prefs.amazonNone, state: prefs, calls: [...amazonCalls] };
}

const amazon = (path) => ({ bucket: "amazon", path, mime: null });
const HOUR = 3600 * 1000;

const names = (n, prefix) => Array.from({ length: n }, (_, i) => `${prefix}${i}`);
// The order: stored covers and marks, then Amazon entries, each sorted.
const rows = [
  { isbn: "9784088725093", cover_path: null, mark_path: null },
  { isbn: "9784000000086", cover_path: "c/z.jpg", mark_path: null },
  { isbn: "9791234567896", cover_path: null, mark_path: null },
  { isbn: null, cover_path: null, mark_path: "m.png", mark_mime: "image/png" },
  { isbn: "9784009999992", cover_path: null, mark_path: null },
  { isbn: "9784088725093", cover_path: null, mark_path: null },
];
const listed = imagesOf(rows);
const order = listed.map((i) => `${i.bucket}/${i.path}`);
// The 同人誌 covers (shop-doujinshi-covers D3): stored images, sorted among
// them, before Amazon's.
const withCovers = imagesOf(rows, coverRows);
const coverOrder = withCovers.map((i) => `${i.bucket}/${i.path}`);
const quota = await run({ have: [], paths: listed, room: 2 });

// "No image": the placeholder is recorded, counted, and asked again after 24 h.
const now = Date.now();
const none = await run({
  have: [], paths: [amazon("1111111111"), amazon("2222222222"), amazon("3333333333"),
                    amazon("4444444444")],
  none: { "2222222222": now - 1 * HOUR, "3333333333": now - 25 * HOUR },
  shelf: { "1111111111": [1, 1], "3333333333": [1, 1], "4444444444": "cut" },
});
// A failed download is recorded, asked again after an hour, and five in a row
// end the run's Amazon downloads.
const codes = Array.from({ length: 20 }, (_, i) => String(1000000000 + i));
const down = await run({ have: [], paths: codes.map(amazon),
                         shelf: Object.fromEntries(codes.map((c) => [c, "cut"])) });
const later = await run({ have: [], paths: [...codes.map(amazon), amazon("2000000000")],
                          failed: { ...down.state.amazonFailed, "2000000000": now - 2 * HOUR },
                          shelf: {} });
const pruned = await run({ have: ["amazon/1111111111", "amazon/5555555555"], paths: [],
                           none: { "1111111111": now, "5555555555": now } });
await pruneImages(["amazon/1111111111"]);

// Owned images (triage-layout D9): the main 書影 of an owned holding and every
// holding's mark, under the keys imagesOf gives (Gate 3: one size, one key).
const holdings = [
  { item_statuses: ["shelved"], cover_path: "c/owned.jpg", mark_path: null },
  { item_statuses: ["want"], cover_path: "c/wanted.jpg", mark_path: null },
  { item_statuses: [], cover_path: null, mark_path: "m/mark.png", mark_mime: "image/png" },
  { item_statuses: ["boxed"] },
];
const owned = ownedImagesOf(holdings);
const sameKeys = imagesOf([holdings[0], holdings[2]]).map((i) => `${i.bucket}/${i.path}`);
// keepKeys: a list copy's cover, an owned holding's cover; not a stray one.
const copies = [{ cover_path: "c/listed.jpg", mark_path: null, isbn: null }];
const keep = keepKeys(holdings, copies, coverRows);
const kept = await run({ have: ["cover_image/c/listed.jpg", "cover_image/c/owned.jpg",
                                "cover_image/c/stray.jpg", "doujinshi_cover_image/99/b.png",
                                "doujinshi_cover_image/99/old.png"], paths: [] });
await pruneImages(keep);
flight.most = 0;
flight.options.length = 0;
const lanes = await run({ have: [], paths: names(8, "lane"), options: { lanes: 1 } });
const laneFlight = { most: flight.most, options: [...flight.options] };

// The waiting photos (D4): an entry still queued gives its local id; a cover
// whose entry was recorded gives the server id its write learned (meta); a
// cover with neither, nothing.
const photos = Object.fromEntries((cache.photoKeys ?? (() => []))([
  { op_id: "e1", kind: "doujinshi", payload: {}, meta: { ids: { "同人誌_id": -3 } } },
  { op_id: "c1", kind: "doujinshi_cover", payload: { entry_op_id: "e1", photo_key: "p1" } },
  { op_id: "c2", kind: "doujinshi_cover", payload: { entry_op_id: "e2", photo_key: "p2" },
    meta: { "同人誌_id": 41 } },
  { op_id: "c3", kind: "doujinshi_cover", payload: { entry_op_id: "e3", photo_key: "p3" } },
  // Its entry recorded, the cover still names the local id it was queued
  // with, which the device's row keeps until the snapshot is refreshed.
  { op_id: "c4", kind: "doujinshi_cover", payload: { entry_op_id: "e4", photo_key: "p4" },
    meta: { ids: { "同人誌_id": -7 }, "同人誌_id": 52 } },
]));
// Review M3: a cover moved to 要確認 by a refused upload (sync.js
// refusedItem: the write, its reason and refused_at), carrying the server id
// its replay read; its entry was recorded, so nothing else names it.
const attentionPhotos = Object.fromEntries(cache.photoKeys([
  { op_id: "c5", kind: "doujinshi_cover", payload: { entry_op_id: "e5", photo_key: "p5" },
    meta: { "同人誌_id": 63 }, reason: { message: "413" },
    refused_at: "2026-12-24T00:00:00.000Z" },
]));

// Review M6: a waiting photo's object URLs, once it is no longer waiting,
// are revoked only when no image on the page shows them.
const revoked = [];
const revoke = URL.revokeObjectURL;
URL.revokeObjectURL = (url) => { revoked.push(url); revoke(url); };
globalThis.__idb = { get: async (store) =>
  (store === "photos" ? { bytes: new ArrayBuffer(1), type: "image/x-100x150" } : undefined) };
const photoShown = await cache.photoUrl("p9");
globalThis.document = { images: [{ src: photoShown.thumb, dataset: {} }] };
cache.forgetPhotos(new Set());
const revokedWhileShown = revoked.includes(photoShown.full);
globalThis.document = { images: [] };
cache.forgetPhotos(new Set());
const revokedOnceGone = revoked.includes(photoShown.full);
URL.revokeObjectURL = revoke;

// Review M7: a 同人誌 cover whose download failed, drawn again with
// `remember`, isn't downloaded again (each try is a rendition, then the
// original).
Object.defineProperty(navigator, "onLine", { value: true, configurable: true });
const before = flight.options.length;
const failedCover = { bucket: "doujinshi_cover_image", path: "9/fail.jpg", mime: "image/jpeg" };
const drawn = [await cache.imageSrc(failedCover, { remember: true }),
               await cache.imageSrc(failedCover, { remember: true })];
const coverDownloads = flight.options.length - before;
// A minute on, it is asked again: one dropped request doesn't leave it blank.
const realNow = Date.now;
Date.now = () => realNow() + 61_000;
await cache.imageSrc(failedCover, { remember: true });
Date.now = realNow;
const askedAgain = flight.options.length - before - coverDownloads;

console.log(JSON.stringify({
  coverOrder, coverShape: withCovers.find((i) => i.bucket === "doujinshi_cover_image"), photos,
  attentionPhotos, revokedWhileShown, revokedOnceGone, failedCover: { drawn, coverDownloads, askedAgain },
  owned: owned.map((i) => `${i.bucket}/${i.path}`), ownedShape: owned, sameKeys, keep,
  keptAfterPrune: kept.stored, lanes: { saved: lanes.result.saved, ...laneFlight },
  room: [hasRoom({ quota: 100, usage: 60 }, 4, 5), hasRoom({ quota: 100, usage: 60 }, 5, 5),
         hasRoom(null, 1000, 1000)],
  order, quota, none, down: { calls: down.calls.length, failed: Object.keys(down.state.amazonFailed) },
  later: later.calls.map((c) => c.url.split("/P/")[1].slice(0, 10)),
  pruned: { stored: pruned.stored, prefs: pruned.state.amazonNone },
  saving: await run({ have: ["cover_image/old0", "cover_image/old1"],
                      paths: [...names(2, "old"), ...names(6, "new")] }),
  full: await run({ have: [], paths: names(10, "new"), room: 3 }),
  failed: await run({ have: [], paths: [...names(3, "new"), "fail0"] }),
  nothing: await run({ have: ["cover_image/old0"], paths: ["old0"] }),
}));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(CACHE_JS), COVER_READS.read_text()],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def test_progress_counts_up_to_total(answers):
    # N is every listed image, and the count starts at those already saved.
    progress = answers["saving"]["progress"]
    assert progress[0] == {"saved": 2, "total": 8}
    assert [p["saved"] for p in progress] == list(range(2, 9))
    assert answers["saving"]["result"] == {
        "added": 6,
        "saved": 8,
        "total": 8,
        "full": False,
    }


def test_storage_full_stops_and_says_so(answers):
    full = answers["full"]
    assert full["result"] == {"added": 3, "saved": 3, "total": 10, "full": True}
    assert full["progress"][-1] == {"saved": 3, "total": 10}


def test_failed_download_is_not_counted(answers):
    assert answers["failed"]["result"] == {
        "added": 3,
        "saved": 3,
        "total": 4,
        "full": False,
    }


def test_nothing_to_save_reports_nothing(answers):
    assert answers["nothing"]["progress"] == []
    assert answers["nothing"]["result"]["added"] == 0


def test_amazon_entries_follow_stored_and_a_quota_stop_keeps_them(answers):
    # D4: each sorted, the stored cover and mark first; 979, no-ISBN and
    # covered copies add no Amazon entry, and one ISBN adds one.
    assert [k.split("/")[0] for k in answers["order"]] == [
        "composite_mark",
        "cover_image",
        "amazon",
        "amazon",
    ]
    # The 同人誌 covers (shop-doujinshi-covers D3) are stored images: sorted
    # with the others, before every Amazon image, from the live reply's rows.
    fixture = json.loads(COVER_READS.read_text())["rest"]["body"][0]
    assert answers["coverOrder"] == [
        "composite_mark/m.png",
        "cover_image/c/z.jpg",
        f"doujinshi_cover_image/{fixture['image_path']}",
        "doujinshi_cover_image/99/b.png",
        *answers["order"][2:],
    ]
    assert answers["coverShape"] == {
        "bucket": "doujinshi_cover_image",
        "path": fixture["image_path"],
        "mime": fixture["image_mime"],
    }
    amazon_keys = answers["order"][2:]
    assert amazon_keys == sorted(amazon_keys) and len(amazon_keys) == 2
    quota = answers["quota"]
    assert quota["result"]["full"] is True
    assert quota["result"]["saved"] == 2
    assert len(quota["stored"]) == 2 and not any(
        k.startswith("amazon/") for k in quota["stored"]
    )
    # No credentials, no Referer, a CORS read (D3 A).
    options = quota["calls"][0]["options"]
    assert options["mode"] == "cors"
    assert options["credentials"] == "omit"
    assert options["referrerPolicy"] == "no-referrer"


def test_amazon_none_is_recorded_counted_and_asked_after_a_day(answers):
    none = answers["none"]
    asked = sorted(c["url"].split("/P/")[1][:10] for c in none["calls"])
    # 2222 was checked an hour ago: not asked. 3333's check is a day old: asked.
    assert asked == ["1111111111", "3333333333", "4444444444"]
    assert none["result"]["added"] == 0
    # 1111 and 3333 were placeholders (checked now), 2222 stays, 4444 failed.
    assert set(none["prefs"]) == {"1111111111", "2222222222", "3333333333"}
    assert none["prefs"]["3333333333"] > none["prefs"]["2222222222"]
    assert none["result"]["saved"] == 3 and none["result"]["total"] == 4
    assert none["stored"] == []


def test_prune_drops_amazon_none_entries_not_kept(answers):
    assert set(answers["pruned"]["prefs"]) == {"1111111111"}
    assert answers["pruned"]["stored"] == ["amazon/1111111111"]


def test_failed_amazon_downloads_wait_an_hour_and_stop_the_run(answers):
    down = answers["down"]
    # Five failures in a row end the run: the four lanes in flight finish, and
    # no more start.
    assert 5 <= down["calls"] <= 8
    assert len(down["failed"]) == down["calls"]
    # Each failed ISBN is skipped for an hour; one failed two hours ago is asked.
    assert set(answers["later"]) == (
        {f"{1000000000 + i}" for i in range(20)} - set(down["failed"])
    ) | {"2000000000"}


def test_owned_images_of(answers):
    """The main 書影 of an owned holding and every holding's mark, once each,
    sorted, in imagesOf's shape and keys (triage-layout D9; Gate 3)."""
    assert answers["owned"] == ["composite_mark/m/mark.png", "cover_image/c/owned.jpg"]
    assert answers["owned"] == sorted(answers["sameKeys"])
    assert all(set(i) == {"bucket", "path", "mime"} for i in answers["ownedShape"])


def test_keep_keys_union(answers):
    """A list copy keeps its cover, and so does an owned holding; a key named
    by neither is pruned (spec: A list copy keeps its cover)."""
    fixture = json.loads(COVER_READS.read_text())["rest"]["body"][0]
    assert set(answers["keep"]) == {
        "cover_image/c/listed.jpg",
        "cover_image/c/owned.jpg",
        "composite_mark/m/mark.png",
        # Every 同人誌's main cover (shop-doujinshi-covers D3); not one no
        # 同人誌 names any more.
        f"doujinshi_cover_image/{fixture['image_path']}",
        "doujinshi_cover_image/99/b.png",
    }
    assert answers["keptAfterPrune"] == [
        "cover_image/c/listed.jpg",
        "cover_image/c/owned.jpg",
        "doujinshi_cover_image/99/b.png",
    ]


def test_photo_keys(answers):
    """A waiting photo stands in for its 同人誌's cover (shop-doujinshi-covers
    D4): under the entry's local id while the entry is queued, under the
    server id its requeued write carries once the entry is recorded, and
    under the local id the cover was queued with after that, while the
    device's row still has it."""
    assert answers["photos"] == {"-3": "p1", "41": "p2", "-7": "p4", "52": "p4"}


def test_photo_keys_attention(answers):
    """A cover moved to 要確認 after its entry was recorded keeps its photo
    under the server id its write carries (shop-doujinshi-covers review
    M3)."""
    assert answers["attentionPhotos"] == {"63": "p5"}


def test_photo_urls_revoked_once_unshown(answers):
    """A photo no longer waiting keeps its object URL while an image still
    shows it, and gives it up at a later draw (review M6)."""
    assert answers["revokedWhileShown"] is False
    assert answers["revokedOnceGone"] is True


def test_failed_cover_download_remembered(answers):
    """A failed 同人誌 cover download is not asked again for a
    minute (review M7): one try, a rendition then the original; a minute on
    it is tried again."""
    assert answers["failedCover"] == {
        "drawn": [None, None],
        "coverDownloads": 2,
        "askedAgain": 2,
    }


def test_room_check(answers):
    """Room to spare is half the free space; no estimate, no check (spec: Not
    enough room)."""
    assert answers["room"] == [True, False, True]


def test_owned_lanes(answers):
    """One lane: never two downloads at once, each at the list copies' 600 px
    (Gate 3)."""
    assert answers["lanes"]["saved"] == 8
    assert answers["lanes"]["most"] == 1
    assert answers["lanes"]["options"] == [{"transform": {"width": 600}}] * 8
