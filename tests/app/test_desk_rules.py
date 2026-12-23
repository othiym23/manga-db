"""app/desk/covers/rules.js, run in bun (mise's tools; no browser, no stack):
the 表紙 page's rules (cover-attach D2, D3, D6, D7). The groups a row is
listed under, its Amazon and publisher links, and the list's order; the URL
taken from a paste or a drop, the format by the bytes, Amazon's size code,
the size check and the object path; and the desk's
string table, app/desk/i18n.js. One bun process answers every case; no link
is ever fetched."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

COVERS = Path(__file__).resolve().parents[2] / "app" / "desk" / "covers"


def _row(**columns) -> dict:
    """A cover_gaps row: its columns, None unless given."""
    keys = (
        "体現形_id",
        "著作の優先タイトル",
        "巻次",
        "出版社",
        "シリーズ",
        "isbn",
        "groups",
        "amazon_url",
        "publisher_url",
        "homepage_url",
    )
    return {key: columns.get(key) for key in keys}


ISBN = "9784009999992"
AMAZON = "https://www.amazon.co.jp/dp/4009999999"
PUBLISHER_PAGE = "https://example.invalid/books/1"
HOMEPAGE = "https://example.invalid/"

IMG = "https://img.example.invalid/c.jpg"
IMG_AMP = f"{IMG}?a=1&amp;b=2"
AMAZON_IMG = "https://m.media-amazon.com/images/I"
SHA = "ab" * 32

# 出版社 › シリーズ (none last), then the title, then natural 巻次.
UNORDERED = [
    _row(体現形_id=1, 出版社="B社", シリーズ=None, 著作の優先タイトル="甲", 巻次="1"),
    _row(
        体現形_id=2, 出版社="A社", シリーズ="二", 著作の優先タイトル="乙", 巻次="25.10"
    ),
    _row(体現形_id=3, 出版社="A社", シリーズ=None, 著作の優先タイトル="甲", 巻次="1"),
    _row(
        体現形_id=4, 出版社="A社", シリーズ="二", 著作の優先タイトル="乙", 巻次="25.2"
    ),
    _row(体現形_id=5, 出版社="A社", シリーズ="一", 著作の優先タイトル="丙", 巻次="2"),
    _row(体現形_id=6, 出版社="A社", シリーズ="二", 著作の優先タイトル="乙", 巻次="3"),
]

# (function, args, expected); for `ordered`, the expected 体現形_id order.
CASES = [
    ("amazonLink", [_row(isbn=ISBN, amazon_url=AMAZON)], AMAZON),
    (
        "amazonLink",
        [_row(isbn=ISBN)],
        f"https://www.amazon.co.jp/s?k={ISBN}",
    ),
    (
        "publisherLink",
        [_row(publisher_url=PUBLISHER_PAGE, homepage_url=HOMEPAGE)],
        PUBLISHER_PAGE,
    ),
    ("publisherLink", [_row(homepage_url=HOMEPAGE)], HOMEPAGE),
    ("publisherLink", [_row()], None),
    # Stored links come from Airtable unchecked: only an absolute http(s) URL
    # is used, anything else is treated as absent (review fix 1).
    (
        "amazonLink",
        [_row(isbn=ISBN, amazon_url="javascript:alert(1)")],
        f"https://www.amazon.co.jp/s?k={ISBN}",
    ),
    (
        "amazonLink",
        [_row(isbn=ISBN, amazon_url="www.amazon.co.jp/dp/4009999999")],
        f"https://www.amazon.co.jp/s?k={ISBN}",
    ),
    (
        "publisherLink",
        [_row(publisher_url="example.invalid/books/1", homepage_url=HOMEPAGE)],
        HOMEPAGE,
    ),
    # No ISBN and no stored link: no Amazon link at all.
    ("amazonLink", [_row()], None),
    ("ordered", [UNORDERED], [5, 6, 4, 2, 3, 1]),
    # The view's order (owned, wanted, queued, digital) whatever the input's.
    (
        "groupOf",
        [_row(groups=["digital", "wanted", "owned"])],
        ["owned", "wanted", "digital"],
    ),
    ("groupOf", [_row(groups=["queued"])], ["queued"]),
    ("groupOf", [_row()], []),
    # Attaching (cover-attach D3, D6, D7).
    ("urlFromPaste", ["  https://img.example.invalid/c.jpg\n"], IMG),
    ("urlFromPaste", ["表紙の画像"], None),
    ("urlFromPaste", ["javascript:alert(1)"], None),
    ("urlFromPaste", ["img.example.invalid/c.jpg"], None),
    ("urlFromDrop", [{"uriList": f"# comment\r\n{IMG}\r\n"}], IMG),
    (
        "urlFromDrop",
        [{"html": f'<meta charset="utf-8"><img alt="x" src="{IMG_AMP}">'}],
        f"{IMG}?a=1&b=2",
    ),
    ("urlFromDrop", [{"uriList": "", "html": "<p>no image</p>"}], None),
    ("urlFromDrop", [{}], None),
    ("sniff", [{"bytes": [0xFF, 0xD8, 0xFF, 0xE0, 0, 0x10]}], "image/jpeg"),
    (
        "sniff",
        [{"bytes": [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]}],
        "image/png",
    ),
    ("sniff", [{"bytes": list(b"RIFF\x10\x00\x00\x00WEBPVP8 ")}], "image/webp"),
    ("sniff", [{"bytes": list(b"<!doctype html><title>x</title>")}], None),
    # All 8 bytes of PNG's signature, as the fetcher checks (guard.py).
    ("sniff", [{"bytes": [0x89, 0x50, 0x4E, 0x47, 0, 0, 0, 0]}], None),
    ("sniff", [{"bytes": list(b"RIFF\x10\x00\x00\x00WAVEfmt ")}], None),
    ("withoutSizeCode", [f"{AMAZON_IMG}/81abc._SL500_.jpg"], f"{AMAZON_IMG}/81abc.jpg"),
    (
        "withoutSizeCode",
        [f"{AMAZON_IMG}/81abc._SX331_BO1,204,203,200_.jpg"],
        f"{AMAZON_IMG}/81abc.jpg",
    ),
    (
        "withoutSizeCode",
        ["https://images-na.ssl-images-amazon.com/images/I/81abc._SL500_.jpg"],
        "https://images-na.ssl-images-amazon.com/images/I/81abc.jpg",
    ),
    ("withoutSizeCode", ["https://img.example.invalid/81abc._SL500_.jpg"], None),
    (
        "withoutSizeCode",
        ["https://media-amazon.com.example.invalid/a._SL500_.jpg"],
        None,
    ),
    ("withoutSizeCode", [f"{AMAZON_IMG}/81abc.jpg"], None),
    ("larger", [{"w": 764, "h": 1200}, {"w": 764, "h": 1200}], "a"),
    ("larger", [{"w": 764, "h": 1200}, {"w": 500, "h": 785}], "a"),
    ("larger", [{"w": 500, "h": 785}, {"w": 764, "h": 1200}], "b"),
    ("isSmall", [{"w": 999, "h": 500}], True),
    ("isSmall", [{"w": 1000, "h": 1500}], False),
    ("objectPath", [7, SHA, "image/jpeg"], f"7/{SHA}.jpg"),
    ("objectPath", [7, SHA, "image/png"], f"7/{SHA}.png"),
    ("objectPath", [7, SHA, "image/webp"], f"7/{SHA}.webp"),
    # PostgREST v14's JSON for a bytea: `\\x` and hex (PGRST107 refuses
    # application/octet-stream on a table read; checked on the stack).
    ("bytesFromHex", ["\\x89504e47ff00"], [0x89, 0x50, 0x4E, 0x47, 0xFF, 0x00]),
    ("bytesFromHex", ["\\x"], []),
    ("bytesFromHex", ["89504e47"], None),
    ("bytesFromHex", ["\\x8950z"], None),
    ("bytesFromHex", ["\\x895"], None),
]

SCRIPT = """
const rules = await import(`${process.argv[1]}/rules.js`);
const { LABELS } = await import(`${process.argv[1]}/../i18n.js`);
const cases = JSON.parse(process.argv[2]);
// {bytes: [...]} stands for a Uint8Array, which JSON can't carry.
const arg = (value) => (value?.bytes ? new Uint8Array(value.bytes) : value);
// A case that throws answers {error}, so one case can't hide the rest.
const answers = cases.map(([fn, args]) => {
  try {
    const answer = rules[fn](...args.map(arg));
    if (fn === "ordered") return answer.map((row) => row["体現形_id"]);
    return answer instanceof Uint8Array ? [...answer] : answer;
  } catch (error) {
    return { error: String(error) };
  }
});
console.log(JSON.stringify({ answers, labels: LABELS }));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(COVERS), json.dumps([c[:2] for c in CASES])],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize("index", range(len(CASES)), ids=lambda i: f"{CASES[i][0]}-{i}")
def test_rules_js(answers, index):
    assert answers["answers"][index] == CASES[index][2]


def test_desk_labels_both_languages(answers):
    """app/desk/i18n.js: every key has a non-empty string in both languages
    (spec client/app-design: Every string has both languages)."""
    labels = answers["labels"]
    keys = set(labels["ja"]) | set(labels["en"])
    missing = sorted(
        f"{lang}:{key}"
        for key in keys
        for lang in ("ja", "en")
        if not (isinstance(labels[lang].get(key), str) and labels[lang][key].strip())
    )
    assert missing == []
