"""app/shop/isbn.js, run in bun (mise's tools; no browser, no stack): the
camera filter and the typed-ISBN normalizer (spec client/shopping-pwa: Scan a
barcode; design D11). One bun process answers every case."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ISBN_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "isbn.js"

ISBN = "9784009999992"

# (function, arguments, expected result)
CASES = [
    ("acceptCode", [ISBN, None], {"isbn": None, "hint": None, "last": ISBN}),
    ("acceptCode", [ISBN, ISBN], {"isbn": ISBN, "hint": None, "last": ISBN}),
    (
        "acceptCode",
        ["4910123450123", "4910123450123"],
        {"isbn": None, "hint": None, "last": None},
    ),
    (
        "acceptCode",
        ["1920979006003", None],
        {"isbn": None, "hint": "upper", "last": None},
    ),
    (
        "acceptCode",
        ["9784009999991", "9784009999991"],
        {"isbn": None, "hint": None, "last": None},
    ),
    ("normalizeIsbn", ["4-00-999999-3"], ISBN),
    ("normalizeIsbn", ["400000008x"], "9784000000086"),
    ("normalizeIsbn", ["４００９９９９９９４"], None),
    ("normalizeIsbn", ["９７８ー４００９ー９９９９９２"], ISBN),
    ("normalizeIsbn", ["9784009999991"], None),
    # The cover's key (shop-adds-polish D13): the ISBN-10 the host was checked
    # with live, an X check digit, and a 979 ISBN, which has none.
    ("isbn10", ["9784088725093"], "4088725093"),
    ("isbn10", ["9784000000086"], "400000008X"),
    ("isbn10", ["9791234567896"], None),
]

SCRIPT = """
const isbn = await import(process.argv[1]);
const cases = JSON.parse(process.argv[2]);
console.log(JSON.stringify(cases.map(([name, args]) => isbn[name](...args))));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(ISBN_JS), json.dumps([c[:2] for c in CASES])],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    "index", range(len(CASES)), ids=[f"{name}-{args[0]}" for name, args, _ in CASES]
)
def test_isbn_js(answers, index):
    assert answers[index] == CASES[index][2]
