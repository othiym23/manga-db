"""app/shop/lists.js's rowsFor, run in bun with auth.js and idb.js stubbed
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
      "export const get = async () => null; export const del = async () => {};" +
      "export const tx = async () => {};" }));
}});
const { rowsFor, emptyFilter } = await import(process.argv[1]);
const statuses = ["want", "queued", "research", "out of print", "in cart", "proxy request",
                  "ordered"];
const copies = statuses.map((status, i) => ({ status, "個別資料_id": i + 1, "出版社_id": 1,
                                              "出版社": "P", "著作_id": 1, "巻次": String(i) }));
const listed = (preset) => rowsFor(preset, copies, emptyFilter()).map((r) => r.status).sort();
console.log(JSON.stringify({ want: listed("want"), used: listed("used"),
                             market: listed("market") }));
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
