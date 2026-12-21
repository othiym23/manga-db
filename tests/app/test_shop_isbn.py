"""app/shop/isbn.js and cover.js, run in bun (mise's tools; no browser, no stack): the
camera filter and the typed-ISBN normalizer (spec client/shopping-pwa: Scan a
barcode; design D11) and the cover helper's address and placeholder test
(change pwa-amazon-covers D1, D8), and the ISBNs found in text (change
shop-read-printed-isbn D2, D8). One bun process answers every case."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SHOP = Path(__file__).resolve().parents[2] / "app" / "shop"

ISBN = "9784009999992"
HOST = "https://images-na.ssl-images-amazon.com/images/P"
COVER_4088725093 = f"{HOST}/4088725093.09.LZZZZZZZ.jpg"
COVER_400000008X = f"{HOST}/400000008X.09.LZZZZZZZ.jpg"

# (module, function, arguments, expected result)
CASES = [
    ("isbn", "acceptCode", [ISBN, None], {"isbn": None, "hint": None, "last": ISBN}),
    ("isbn", "acceptCode", [ISBN, ISBN], {"isbn": ISBN, "hint": None, "last": ISBN}),
    (
        "isbn",
        "acceptCode",
        ["4910123450123", "4910123450123"],
        {"isbn": None, "hint": None, "last": None},
    ),
    (
        "isbn",
        "acceptCode",
        ["1920979006003", None],
        {"isbn": None, "hint": "upper", "last": None},
    ),
    (
        "isbn",
        "acceptCode",
        ["9784009999991", "9784009999991"],
        {"isbn": None, "hint": None, "last": None},
    ),
    ("isbn", "normalizeIsbn", ["4-00-999999-3"], ISBN),
    ("isbn", "normalizeIsbn", ["400000008x"], "9784000000086"),
    ("isbn", "normalizeIsbn", ["４００９９９９９９４"], None),
    ("isbn", "normalizeIsbn", ["９７８ー４００９ー９９９９９２"], ISBN),
    ("isbn", "normalizeIsbn", ["9784009999991"], None),
    # The cover's key (shop-adds-polish D13): the ISBN-10 the host was checked
    # with live, an X check digit, and a 979 ISBN, which has none.
    ("isbn", "isbn10", ["9784088725093"], "4088725093"),
    ("isbn", "isbn10", ["9784000000086"], "400000008X"),
    ("isbn", "isbn10", ["9791234567896"], None),
    # The cover helper (pwa-amazon-covers D1): a hyphenated 978 ISBN, an X
    # check digit, a 979 ISBN, and no ISBN.
    ("cover", "amazonCoverUrl", ["978-4-08-872509-3"], COVER_4088725093),
    ("cover", "amazonCoverUrl", ["9784000000086"], COVER_400000008X),
    ("cover", "amazonCoverUrl", ["9791234567896"], None),
    ("cover", "amazonCoverUrl", [None], None),
    # The placeholder is 1 x 1: both sides at or below 1, never the width alone.
    ("cover", "isPlaceholder", [1, 1], True),
    ("cover", "isPlaceholder", [1, 2], False),
    ("cover", "isPlaceholder", [299, 475], False),
    # ISBNs in text (shop-read-printed-isbn D2): a 日本図書コード, an ISBN-10, a
    # bad check digit, two ISBNs, an ISBN-13 with its own ISBN-10, spaces for
    # hyphens, a misread 13 whose 10-digit tail is valid, full-width text, an
    # X check, 192 and 491 codes, and the two shapes Live Text inserted on the
    # owner's iPhone (design, "Device findings" (b) and (c)).
    ("isbn", "findIsbns", ["ISBN978-4-949999-16-8 C3000 ¥2000E"], ["9784949999168"]),
    ("isbn", "findIsbns", ["ISBN4-06-546079-4"], ["9784065460795"]),
    ("isbn", "findIsbns", ["ISBN978-4-949999-16-0"], []),
    (
        "isbn",
        "findIsbns",
        ["ISBN4-06-546079-4 / ISBN978-4-949999-16-8"],
        ["9784065460795", "9784949999168"],
    ),
    ("isbn", "findIsbns", ["ISBN978-4-06-546079-5 (4-06-546079-4)"], ["9784065460795"]),
    ("isbn", "findIsbns", ["ISBN 978 4 949999 16 8"], ["9784949999168"]),
    ("isbn", "findIsbns", ["ISBN 978 4 06 546079 4"], []),
    (
        "isbn",
        "findIsbns",
        ["ＩＳＢＮ９７８－４－９４９９９９－１６－８"],
        ["9784949999168"],
    ),
    ("isbn", "findIsbns", ["isbn4-00-000008-x"], ["9784000000086"]),
    ("isbn", "findIsbns", ["1920979006003 4910123450123"], []),
    (
        "isbn",
        "findIsbns",
        ["$13.99 USA ($18.99 CAN) ISBN 979-8-89863-067-6 51399>"],
        ["9798898630676"],
    ),
    ("isbn", "findIsbns", ["9784065443576"], ["9784065443576"]),
    # A 奥付's phone numbers are 3 hyphenated groups, never an ISBN-10 (4).
    ("isbn", "findIsbns", ["電話 03-5395-3606 販売 03-5395-5817"], []),
    # Live Text's digits glued to the ISBN field's 9784 (review, Important 1).
    ("isbn", "typedIsbns", ["97849784065443576"], ["9784065443576"]),
    # Only a 13-digit 978/979 tail is retried: 9784 before a valid ISBN-10 is
    # a mistyped number, not that volume (re-review).
    ("isbn", "typedIsbns", ["97844065460794"], []),
    # An ISBN-10 hyphenated in 3 groups, the check digit joined to the title
    # (406544357's check digit is 1, computed).
    ("isbn", "findIsbns", ["ISBN4-06-5443571"], ["9784065443576"]),
]

SCRIPT = """
const dir = process.argv[1];
const cases = JSON.parse(process.argv[2]);
const modules = {};
const answers = [];
for (const [name, fn, args] of cases) {
  modules[name] ??= await import(`${dir}/${name}.js`);
  answers.push(modules[name][fn](...args));
}
console.log(JSON.stringify(answers));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(SHOP), json.dumps([c[:3] for c in CASES])],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    "index", range(len(CASES)), ids=[f"{name}-{args[0]}" for _, name, args, _ in CASES]
)
def test_isbn_js(answers, index):
    assert answers[index] == CASES[index][3]
