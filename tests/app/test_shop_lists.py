"""app/shop/lists.js's rowsFor and imageSource, run in bun with auth.js and idb.js stubbed
(spec client/shopping-pwa: Shopping presets, the market for 同人誌; design D1).
The grouping needs a DOM, so test_shop_stack.py covers that."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

LISTS_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "lists.js"

SCRIPT = r"""
Bun.plugin({ name: "stub", setup(build) {
  build.onLoad({ filter: /\/app\/shop\/auth\.js$/ }, () => ({ loader: "js",
    contents: "export const db = {}; export const REQUEST_TIMEOUT_MS = 0;" +
      "export const timed = async () => ({});" }));
  build.onLoad({ filter: /\/app\/shop\/idb\.js$/ }, () => ({ loader: "js",
    contents: "export const keys = async () => []; export const put = async () => {};" +
      "export const get = async (...a) => (globalThis.__get ?? (() => null))(...a);" +
      "export const del = async () => {};" +
      "export const tx = async () => {};" }));
}});
const { rowsFor, emptyFilter, imageSource, rowImages, setDoujinshiImages } =
  await import(process.argv[1]);
const statuses = ["want", "queued", "research", "out of print", "in cart", "proxy request",
                  "ordered"];
const copies = statuses.map((status, i) => ({ status, "個別資料_id": i + 1, "出版社_id": 1,
                                              "出版社": "P", "著作_id": 1, "巻次": String(i) }));
const listed = (preset) => rowsFor(preset, copies, emptyFilter()).map((r) => r.status).sort();
// A waiting photo whose bytes are gone (shop-doujinshi-covers review M1):
// 同人誌 5's photo key "gone" has nothing in `photos`, and its main cover is
// saved on the device.
const stored = { bucket: "doujinshi_cover_image", path: "5/a.jpg", mime: "image/jpeg" };
setDoujinshiImages({ covers: new Map([[5, stored]]), photos: new Map([[5, "gone"]]),
                     adult: () => false });
globalThis.__get = async (store, key) =>
  store === "images" && key === "doujinshi_cover_image/5/a.jpg"
    ? { bytes: new ArrayBuffer(1), type: "image/jpeg" } : undefined;
const { cover } = rowImages("doujinshi", { "同人誌_id": 5, "成人指定": "指定なし" });
const fallen = await imageSource(cover, false);
console.log(JSON.stringify({ want: listed("want"), used: listed("used"),
                             market: listed("market"),
                             fallback: fallen && { blob: fallen.url.startsWith("blob:"),
                                                   path: fallen.image.path,
                                                   photo: fallen.image.photo ?? null } }));
"""


@pytest.fixture(scope="module")
def listed():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(LISTS_JS)], capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


def test_out_of_print_at_the_used_bookstore(listed):
    """Scenario Out of print at the used bookstore; Committed copies never listed."""
    assert listed["used"] == ["in cart", "out of print", "queued", "research", "want"]
    assert listed["want"] == ["in cart", "want"]


def test_market_lists_only_cart_books(listed):
    """Scenario The market lists no wanted book."""
    assert listed["market"] == ["in cart"]


def test_missing_photo_falls_back_to_the_stored_cover(listed):
    """A waiting photo whose bytes are gone draws the 同人誌's stored main
    cover instead (shop-doujinshi-covers review M1)."""
    assert listed["fallback"] == {"blob": True, "path": "5/a.jpg", "photo": None}
