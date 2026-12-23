"""app/desk/covers/rules.js, run in bun (mise's tools; no browser, no stack):
the 表紙 page's list rules (cover-attach D2). The groups a row is listed
under, its Amazon and publisher links, and the list's order; and the desk's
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
]

SCRIPT = """
const rules = await import(`${process.argv[1]}/rules.js`);
const { LABELS } = await import(`${process.argv[1]}/../i18n.js`);
const cases = JSON.parse(process.argv[2]);
const answers = cases.map(([fn, args]) => {
  const answer = rules[fn](...args);
  return fn === "ordered" ? answer.map((row) => row["体現形_id"]) : answer;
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
