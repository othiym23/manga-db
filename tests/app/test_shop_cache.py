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

# auth.js needs the vendored supabase-js and config.js, idb.js IndexedDB:
# both are swapped for stubs that read globalThis.__db and __idb.
SCRIPT = r"""
Bun.plugin({ name: "stub", setup(build) {
  build.onLoad({ filter: /\/app\/shop\/auth\.js$/ }, () => ({ loader: "js",
    contents: "export const db = globalThis.__db;" +
      "export const REQUEST_TIMEOUT_MS = 0; export const timed = null;" }));
  build.onLoad({ filter: /\/app\/shop\/idb\.js$/ }, () => ({ loader: "js",
    contents: "const s = () => globalThis.__idb;" +
      "export const keys = (...a) => s().keys(...a);" +
      "export const put = (...a) => s().put(...a);" +
      "export const get = (...a) => s().get(...a);" +
      "export const del = (...a) => s().del(...a);" +
      "export const tx = (...a) => s().tx(...a);" }));
}});

// A path containing "fail" can't be downloaded.
globalThis.__db = { storage: { from: () => ({ download: async (path) => {
  await new Promise((r) => setTimeout(r, Math.random() * 5));
  if (path.includes("fail")) return { data: null, error: new Error("404") };
  return { data: { type: "image/png", arrayBuffer: async () => new ArrayBuffer(1) },
           error: null };
} }) } };

const { cacheImages } = await import(process.argv[1]);
const image = (path) => ({ bucket: "cover_image", path, mime: null });

// have: keys already stored; paths: listed; room: puts accepted before
// QuotaExceededError (null: no limit).
async function run({ have, paths, room = null }) {
  const stored = [...have];
  globalThis.__idb = {
    keys: async () => [...stored],
    put: async (store, entry, key) => {
      if (room !== null && stored.length - have.length >= room) {
        throw new DOMException("full", "QuotaExceededError");
      }
      stored.push(key);
    },
  };
  const progress = [];
  const result = await cacheImages(paths.map(image), (p) => progress.push({ ...p }));
  return { result, progress };
}

const names = (n, prefix) => Array.from({ length: n }, (_, i) => `${prefix}${i}`);
console.log(JSON.stringify({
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
        [bun, "-e", SCRIPT, str(CACHE_JS)],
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
