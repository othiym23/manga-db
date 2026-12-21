"""app/shop/isbn.js and cover.js, run in bun (mise's tools; no browser, no stack): the
camera filter and the typed-ISBN normalizer (spec client/shopping-pwa: Scan a
barcode; design D11) and the cover helper's address and placeholder test
(change pwa-amazon-covers D1, D8), and the ISBNs found in text (change
shop-read-printed-isbn D2, D8), and magazine codes: the shared case file
through readMagazineCode and issueDesignation, the frame's pick, the offline
lookup and an uncatalogued issue's result (change shop-magazines D4, D5, D10).
One bun process answers every case."""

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

OWNED_ISSUE = "4912137390465"  # コミック百合姫 2026年4月号
PRICE = "1920979006001"


def _read(code, kind, hint, last) -> dict:
    """acceptCode's answer (shop-magazines D10)."""
    return {"code": code, "kind": kind, "hint": hint, "last": last}


# The offline lookup's snapshot (shop-magazines D5, D9, D11): isbn_holding's
# issue rows and shop_magazine. 百合姫 2026年4月号 owned with its code,
# 2025年12月号 catalogued with none, and 2015年6月号 and 2025年6月号 sharing a
# pre-2026 code; キャラット (by 年月次) and Kiss (by 通巻) with no issue held.
YURI = {"著作_id": 10, "著作の優先タイトル": "コミック百合姫"}
HOLDINGS = [
    {
        **YURI,
        "体現形_id": 1,
        "書籍JANコード": OWNED_ISSUE,
        "巻次": "2026年4月号",
        "issue_year": 2026,
        "item_statuses": ["purchased"],
    },
    {
        **YURI,
        "体現形_id": 2,
        "書籍JANコード": None,
        "巻次": "2025年12月号",
        "issue_year": None,
        "item_statuses": [],
    },
    {
        **YURI,
        "体現形_id": 3,
        "書籍JANコード": "4910137390652",
        "巻次": "2015年6月号",
        "issue_year": 2015,
        "item_statuses": ["shelved"],
    },
    {
        **YURI,
        "体現形_id": 4,
        "書籍JANコード": "4910137390652",
        "巻次": "2025年6月号",
        "issue_year": 2025,
        "item_statuses": ["want"],
    },
]
MAGAZINES = [
    {**YURI, "雑誌コード": "13739", "numbered_by_date": True},
    {
        "著作_id": 11,
        "著作の優先タイトル": "まんがタイムきららキャラット",
        "雑誌コード": "18633",
        "numbered_by_date": True,
    },
    {
        "著作_id": 12,
        "著作の優先タイトル": "Kiss",
        "雑誌コード": "02993",
        "numbered_by_date": False,
    },
]
# What each offline lookup row is checked by.
ROW_KEYS = ("体現形_id", "catalogued", "creatable", "著作_id", "月号", "year")


def _row(manifestation, catalogued, creatable, work, month, year) -> dict:
    return dict(
        zip(ROW_KEYS, (manifestation, catalogued, creatable, work, month, year))
    )


MAGAZINE_CASES = json.loads(
    (SHOP.parents[1] / "tests" / "magazine_code_cases.json").read_text()
)

# (module, function, arguments, expected result)
CASES = [
    ("isbn", "acceptCode", [ISBN, None], _read(None, None, None, ISBN)),
    ("isbn", "acceptCode", [ISBN, ISBN], _read(ISBN, "isbn", None, ISBN)),
    # A 491 code is accepted as an ISBN is, on two reads in a row
    # (shop-magazines D10); one with a bad check digit is not.
    ("isbn", "acceptCode", [OWNED_ISSUE, None], _read(None, None, None, OWNED_ISSUE)),
    (
        "isbn",
        "acceptCode",
        [OWNED_ISSUE, OWNED_ISSUE],
        _read(OWNED_ISSUE, "magazine", None, OWNED_ISSUE),
    ),
    (
        "isbn",
        "acceptCode",
        ["4919137391253", "4919137391253"],
        _read(None, None, None, None),
    ),
    ("isbn", "acceptCode", [PRICE, None], _read(None, None, "upper", None)),
    (
        "isbn",
        "acceptCode",
        ["9784009999991", "9784009999991"],
        _read(None, None, None, None),
    ),
    # The code a frame is read for: an ISBN, else a 491 code, else the first
    # (a 192 alone, which asks for the upper barcode). A 491 code with its 192
    # price bar, a ムック's 978 with its 192, and an empty frame.
    ("isbn", "pickCode", [[PRICE, OWNED_ISSUE]], OWNED_ISSUE),
    ("isbn", "pickCode", [[PRICE, ISBN]], ISBN),
    ("isbn", "pickCode", [[PRICE]], PRICE),
    ("isbn", "pickCode", [[]], None),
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
    # The shared case file (shop-magazines D4): every read case, `near` as
    # the ISO date the app holds, and every 年月次 form.
    *(
        ("isbn", "readMagazineCode", [case["code"], case["near"]], case["reading"])
        for case in MAGAZINE_CASES["read"]
    ),
    *(
        ("isbn", "issueDesignation", [case["year"], case["月号"]], case["designation"])
        for case in MAGAZINE_CASES["designation"]
    ),
    # The lookup offline, D5's steps over the snapshot: a catalogued issue;
    # one catalogued with no code, found by its 巻次; an issue of a 年月次
    # magazine, creatable; of a 通巻 one (Kiss), not; an unknown 雑誌コード;
    # and a code two issues ten years apart share (two rows, no reading).
    (
        "isbn",
        "magazineRows",
        [OWNED_ISSUE, HOLDINGS, MAGAZINES],
        [_row(1, True, False, 10, 4, 2026)],
    ),
    (
        "isbn",
        "magazineRows",
        ["4910137391253", HOLDINGS, MAGAZINES],
        [_row(2, True, False, 10, 12, 2025)],
    ),
    (
        "isbn",
        "magazineRows",
        ["4912186330177", HOLDINGS, MAGAZINES],
        [_row(None, False, True, 11, 1, 2027)],
    ),
    (
        "isbn",
        "magazineRows",
        ["4912029930175", HOLDINGS, MAGAZINES],
        [_row(None, False, False, 12, 1, 2027)],
    ),
    ("isbn", "magazineRows", ["4912099710165", HOLDINGS, MAGAZINES], []),
    (
        "isbn",
        "magazineRows",
        ["4910137390652", HOLDINGS, MAGAZINES],
        [_row(3, True, False, 10, 6, 2015), _row(4, True, False, 10, 6, 2025)],
    ),
    # An uncatalogued issue's result (D10): its title, the year stated when
    # inferred, and its buttons, 「欲しい」 and 「カゴに入れる」; a 通巻 magazine's
    # issue has none.
    (
        "isbn",
        "describeIssue",
        [
            {
                "著作の優先タイトル": "Kiss",
                "月号": 1,
                "year": 2027,
                "year_inferred": False,
                "creatable": False,
            }
        ],
        {"title": "Kiss 2027年1月号", "yearInferred": None, "actions": []},
    ),
    (
        "isbn",
        "describeIssue",
        [
            {
                "著作の優先タイトル": "コミック百合姫",
                "月号": 6,
                "year": 2025,
                "year_inferred": True,
                "creatable": True,
            }
        ],
        {
            "title": "コミック百合姫 2025年6月号",
            "yearInferred": 2025,
            "actions": ["want", "cart"],
        },
    ),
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


def _case_id(index: int) -> str:
    _, name, args, _ = CASES[index]
    first = args[0] if isinstance(args[0], (str, int)) or args[0] is None else index
    return f"{name}-{first}"


@pytest.mark.parametrize("index", range(len(CASES)), ids=_case_id)
def test_isbn_js(answers, index):
    _, name, _, expected = CASES[index]
    answer = answers[index]
    if name == "magazineRows":  # each row by the columns that decide it
        answer = [{key: row.get(key) for key in ROW_KEYS} for row in answer]
    assert answer == expected
