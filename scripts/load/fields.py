"""Field coverage: every field of a loaded Airtable table is read by a loader
or ignored for a stated reason (airtable-coverage-check D4).

Pure data and pure functions. Importing this module reads no file: the schema
is read by `load_schema`, at run time. Tables are keyed by the `--only` name
(`stores`, not 販売店).
"""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import config

# The committed export, at the repository root: tests that chdir still find it.
SCHEMA = Path(__file__).resolve().parents[2] / "airtable_schema.json"

# The fields each table's loader reads, found in the step modules. A field read
# only to report that it is not loaded (購入 `fees`, 号 `purchases`) is read:
# each record's value or link count is in the review CSV.
READ: dict[str, frozenset[str]] = {
    "出版社": frozenset(
        {"Country", "English name", "Notes", "parent company", "web home", "会社名"}
    ),
    "stores": frozenset({"Notes", "URL", "country", "name"}),
    "レーベル": frozenset(
        {"Notes", "imprint name", "spine text", "web home", "レーベルロゴ", "出版社"}
    ),
    "著者": frozenset(
        {
            "BOOTH",
            "Baka Updates",
            "Bsky",
            "Pixiv",
            "X",
            "notes",
            "romaji name",
            "サークル",  # circles reads it, to refuse a text value
            "ヨミ",
            "別名",
            "名前",
        }
    ),
    "サークル": frozenset(
        {
            "BOOTH",
            "Name",
            "X",
            "notes",
            "pixiv",
            "romaji name",
            "メロンブックス",
            "ヨミ",
            "著者",
        }
    ),
    "作品": frozenset(
        {
            "Baka Updates",
            "JP series page",
            "Notes",
            "licensed title",
            "licensed?",
            "アンソロジー",
            "原題",
            "完結",
            "日本版既刊",
            "英語版既刊",
            "関連の種類",
            "関連作品",
        }
    ),
    "紙単行本": frozenset(
        {
            "Amazon page",
            "publisher page",
            "read?",
            "release date",
            "status",
            "レーベル",
            "作品",
            "単行本のタイトル",
            "巻次",
            "書影",
            "発行元表記",
            "著者",
            "購入日 (from purchase)",
        }
    ),
    "書籍": frozenset(
        {
            "cover",
            "publish date",
            "status",
            "インプリント",
            "作品",
            "作家",
            "単行本のタイトル",
            "巻数",
            "挿絵画家",
        }
    ),
    "雑誌": frozenset(
        {"Notes", "Romanized name", "demographic", "publisher", "schedule", "雑誌名"}
    ),
    "号": frozenset(
        {
            "ISBN / ASIN",
            "Notes",
            "format",
            "periodical",
            "publication date",
            "purchases",
            "sale date",
            "status",
            "stories",
            "title",
            "volume number",
        }
    ),
    "購入": frozenset(
        {
            "Created",
            "LN volumes",
            "date",
            "fees",
            "issues",
            "name",
            "notes",
            "order page",
            "shipping",
            "shipping method",
            "status",
            "store order ID",
            "total $",
            "total ¥",
            "volumes",
            "販売店",
            "電子の巻",
        }
    ),
    "同人誌": frozenset(
        {
            "Content rating",
            "Cover",
            "Event",
            "Notes",
            "Publication date",
            "Purchase link",
            "Series",
            "サークル",
            "作家",
            "同人誌名",
        }
    ),
}

INVERSE = "inverse link: loaded from the other table's side"
MIRROR = "Airtable's mirror of a self-link: one side of the pair is enough"
COMPUTED = "computed in Airtable (formula, rollup, lookup or count)"
TIMESTAMP = "Airtable's timestamp: Postgres keeps its own"
KEPT = "not loaded: #478"
ELSEWHERE = "tracked elsewhere (owner, airtable-coverage-check Gate 3)"
DIGITAL = "link to 電子単行本, an excluded table (digital volumes: loader is #451)"
SERIALIZATION = "link to 掲載, an excluded table (serializations: #19)"
NOTES = "not loaded: #485"

# Fields no loader reads, by table: field -> why.
IGNORED: dict[str, dict[str, str]] = {
    "出版社": {
        "imprints": INVERSE,
        "JP series": INVERSE,
        "US series": INVERSE,
        "periodicals": INVERSE,
        "total series": COMPUTED,
        "# JP series": COMPUTED,
        "# US series": COMPUTED,
        "合計": COMPUTED,
        "号数": COMPUTED,
        "巻数": COMPUTED,
        "created": (
            "the owner's sort key for an Airtable view; Postgres keeps its own "
            "created_at"
        ),
    },
    "stores": {"orders": INVERSE},
    "レーベル": {
        "manga": INVERSE,
        "LN volumes": INVERSE,
        "電子の巻": DIGITAL,
        "合計": COMPUTED,
        "紙単行本数": COMPUTED,
        "電子単行本数": COMPUTED,
        "書籍数": COMPUTED,
        "associated magazine": KEPT,
    },
    "著者": {
        "manga": INVERSE,
        "doujinshi": INVERSE,
        "books (author)": INVERSE,
        "books (illustrator)": INVERSE,
        "From field: 別名": MIRROR,
        "電子の巻": DIGITAL,
        "stories": SERIALIZATION,
    },
    "サークル": {"doujinshi": INVERSE},
    "作品": {
        "manga": INVERSE,
        "doujinshi": INVERSE,
        "LN volumes": INVERSE,
        "From field: 関連作品": MIRROR,
        "電子の巻": DIGITAL,
        "stories": SERIALIZATION,
        "public title": COMPUTED,
        "Unpurchased volumes": COMPUTED,
        "Created": TIMESTAMP,
        "Last Modified": TIMESTAMP,
        "日本版所持": ELSEWHERE,
        "英語版所持": ELSEWHERE,
        "last checked": ELSEWHERE,
        "Japanese publisher": ELSEWHERE,
        "American publisher": ELSEWHERE,
        "US series page": KEPT,
        "scanlation title": KEPT,
        "scanlation": KEPT,
    },
    "紙単行本": {
        "購入": INVERSE,
        "著者ヨミ": COMPUTED,
        "common name for series": COMPUTED,
        "出版社": COMPUTED,
        "レーベルロゴ": COMPUTED,
        "created": TIMESTAMP,
        "last modified": TIMESTAMP,
        "notes": NOTES,
    },
    "書籍": {
        "purchases": INVERSE,
        "Created": TIMESTAMP,
        "Last Modified": TIMESTAMP,
        "notes": NOTES,
    },
    "雑誌": {
        "号": INVERSE,
        "English publisher name": COMPUTED,
        "合計": COMPUTED,
        "type": "one choice, magazine, on every record: it carries nothing",
    },
    "号": {"# of pages": KEPT},
    "購入": {"cover (from volumes)": COMPUTED},
    # A lookup of the linked サークル's ヨミ, which the サークル step loads.
    "同人誌": {"ヨミ (from サークル)": COMPUTED},
}


def load_schema(path: Path = SCHEMA) -> dict[str, Any]:
    """The committed Airtable schema export."""
    return json.loads(path.read_text(encoding="utf-8"))


def schema_fields(schema: Mapping[str, Any]) -> dict[str, frozenset[str]]:
    """Each loaded table's field names in the schema, found by table id. A
    loaded table the schema lacks is left out."""
    by_id = {t["id"]: t for t in schema["tables"]}
    return {
        name: frozenset(f["name"] for f in by_id[tid]["fields"])
        for name, tid in config.AIRTABLE_TABLES.items()
        if tid in by_id
    }


def uncovered(schema: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Sorted (table, field): each schema field of a loaded table that is in
    neither READ nor IGNORED, and each listed name the schema lacks."""
    known = schema_fields(schema)
    out: set[tuple[str, str]] = set()
    for table in config.AIRTABLE_TABLES:
        listed = READ.get(table, frozenset()) | set(IGNORED.get(table, {}))
        present = known.get(table, frozenset())
        out |= {(table, f) for f in present ^ listed}
    return sorted(out)
