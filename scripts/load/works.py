"""Step 作品: Airtable 作品 -> 著作, 表現形, edition_run, discovery_source.

Rules (spec ingestion/airtable-loaders; design.md §3, §6):

- 著作.title is 原題 without a trailing parenthesized edition (split_edition);
  連載状況 is 完結 when 完結 is ticked, else 連載中; mangaupdates_url is
  `Baka Updates`; notes is `Notes` (Airtable rich text, kept as Markdown);
  アンソロジー is the 作品's アンソロジー checkbox, managed so that unticking it
  reaches an unedited row (ADR-011 §2). A novel 著作 is never an anthology.
- An edition-in-name 作品 (「X（新装版）」) is reported as EDITION_FROM_TITLE.
  When another 作品's 原題 equals the stripped title (after NFKC) it joins that
  original (ruling R8): it writes no 著作 or 表現形, only its own edition_run
  (and discovery source) on the original's 表現形. Otherwise it is its own 著作
  under the stripped title.
- A Japanese 表現形 (is_original) always; an English one when `licensed?` is
  ticked or any volume of the 著作 is on a レーベル whose 出版社 country maps to
  `en`. 表現形.title is the 著作 title (ja) or `licensed title` (en; ruling R3).
- One 作品-level edition_run per 表現形: 単行本, the stripped edition, or for a
  著作 with only 書籍 the edition of its first 書籍's インプリント
  (config.IMPRINT_EDITION). 既刊 is 日本版既刊 / 英語版既刊. Runs that only
  some volumes use are Task 10's.
- A 書籍 whose 作品 also has 紙単行本 is a novelization (ruling R7): one 著作
  per distinct novel_title of those 書籍, keyed "novel:<作品 id>:<novel title>",
  with a Japanese 表現形 and one run (no 既刊). Its ledger part, for 著作 and
  表現形, is "novel:<novel title>". Such a 書籍 on a label whose 出版社 maps to
  `en` is SKIPPED ("English novelization not supported yet") and forms no
  novel.
- `JP series page` becomes one `publisher_series_page` discovery source on the
  Japanese 表現形; needs_jp_egress when the host is (a subdomain of) one in
  config.JP_EGRESS_HOSTS. `enabled` is left to its default and not managed.
- Access points (sticky): 著作 `<first creator's 個人 access point>. <title>`,
  or the title alone for an anthology (NCR2018 #22.1.8.3) or without a
  creator; 表現形 `<著作 access point>. 日本語` / `. 英語`. Collisions get
  " (2)", " (3)", … in record-id order; a row already loaded keeps its access
  point (people.py's existing/taken split), so the anthology rule applies only
  to rows written from now on (design D7). The first creator is the first
  linked 著者 (紙単行本) or 作家 (書籍) of the best-ranked volume that has any
  creator: the lowest number (none counts as 1), then the record id (design
  D6). Volumes without creators and volumes whose 巻次 / 巻数 is 0 or a decimal
  (not_whole_from_one; the volume step skips them, #200) are passed over; the
  same ranking picks the 書籍 whose インプリント gives a books-only 著作's edition. A first creator
  whose 個人 was not loaded makes the 作品 UNRESOLVED (not written), so a wrong
  access point is never made sticky; an anthology needs no creator. A new
  著作 (or novel part) whose creator-linking volumes all fail
  not_whole_from_one is UNRESOLVED ("only volumes whose 巻次 is not a whole
  number from 1 credit a creator"), anthologies included.

Ledger parts: 著作 "" (or "novel:<title>"); 表現形 the language, "ja" or "en"
(or "novel:<title>"); discovery_source "". An edition_run's part names the
表現形 it hangs on and its edition type: "<表現形 part>:<edition_type>", prefixed
with "<original 作品 id>:" for a joining edition's run ("ja:単行本",
"recX:ja:新装版", "novel:<title>:文庫版"). So a run never moves between 表現形
(the ledger never rewrites primary keys; 巻 references edition_run): a changed
edition or a newly found original yields a new run. Ledger rows of a loaded
作品 that the current plan no longer produces (an edition that now joins its
original, a renamed novel, a dropped English 表現形, a run of another edition
type) are reported as GONE and kept, with any 巻 under them.

For the volume steps (Tasks 9 and 10):

- split_edition(title) -> (title, edition_type | None)
- novel_title(title) -> str, the novel 著作's title and key part
- WorkPlan.work_key: 作品 id (or novel key) -> the work key its volumes load
  under; a joining edition maps to its original's 作品 id
- WorkPlan.anthologies: the resolved work keys whose 作品 has アンソロジー
  ticked (never a novel key)
- WorkPlan.novels: (作品 id, "novel:<title>") of each novel 著作 planned
- current_plan(conn, all_records) -> WorkPlan, the plan load() follows
- expression_keys(conn, plan) -> {(work key, language): 表現形 primary key} for
  every key in plan.work_key, so a joining edition's own 作品 id resolves to
  its original's 表現形.
- work_ids(conn, plan) -> {resolved work key: 著作.id}.
"""

import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import psycopg

import access_points
import config
import ledger
import people
import relations
import report as report_mod
from ledger import Desired
from report import Kind, Report

SOURCE = "作品"
WORK = "著作"
EXPRESSION = "表現形"
RUN = "edition_run"
DISCOVERY = "discovery_source"
AP = "典拠形アクセス・ポイント"
LANGUAGE_NAMES = {"ja": "日本語", "en": "英語"}
NOVEL = "novel:"

_EDITION = re.compile(
    r"^(?P<title>.*?)\s*[（(][^（）()]*?"
    r"(?P<edition>完全版|新装版|ワイド版|愛蔵版|文庫版)\s*[）)]\s*$"
)
_TRAILING_NUMBER = re.compile(r"^(?P<title>.*?)\s*\d+(?:\.\d+)?$")


def split_edition(title: str) -> tuple[str, str | None]:
    """Strip a trailing parenthesized edition, half- or full-width parentheses,
    optionally after a publisher name: 「X（小学館完全版）」 -> ("X", "完全版").
    Other parenthesized text stays in the title."""
    match = _EDITION.match(title)
    if match is None or not match["title"].strip():
        return title.strip(), None
    return match["title"].strip(), match["edition"]


def novel_title(title: str) -> str:
    """A novelization 書籍's title without its volume number (NFKC first, so
    「小説 X １」 -> 「小説 X」). A title that is only a number is kept."""
    text = unicodedata.normalize("NFKC", title).strip()
    match = _TRAILING_NUMBER.match(text)
    if match is None or not match["title"].strip():
        return text
    return match["title"].strip()


def _nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


@dataclass(frozen=True)
class Label:
    """A レーベル (or インプリント) as the 作品 step needs it."""

    language: str | None  # its 出版社 country's language, if any
    imprint: str  # imprint name, else spine text: for config.IMPRINT_EDITION
    # only; the シリーズ name is the spine text (labels.py)


def label_info(
    label_records: list[dict[str, Any]], publisher_records: list[dict[str, Any]]
) -> dict[str, Label]:
    """Airtable レーベル id -> Label. A label linking other than one 出版社, or
    one whose country has no language, has language None."""
    country = {
        p["id"]: config.COUNTRY_MAP.get(p["fields"].get("Country") or "")
        for p in publisher_records
    }
    result = {}
    for record in label_records:
        fields = record["fields"]
        links = fields.get("出版社", [])
        territory = country.get(links[0]) if len(links) == 1 else None
        imprint = (fields.get("imprint name") or fields.get("spine text") or "").strip()
        result[record["id"]] = Label(
            config.LANGUAGE_FOR_COUNTRY.get(territory or ""), imprint
        )
    return result


class WorkVolumes(NamedTuple):
    manga: list[dict[str, Any]]  # 紙単行本 records
    books: list[dict[str, Any]]  # 書籍 records


def volumes_by_work(
    manga: Iterable[dict[str, Any]], books: Iterable[dict[str, Any]]
) -> dict[str, WorkVolumes]:
    """作品 id -> its 紙単行本 and 書籍 records, each list sorted by record id."""
    result: dict[str, WorkVolumes] = {}
    for records, index in ((manga, 0), (books, 1)):
        for record in sorted(records, key=lambda r: r["id"]):
            for work_id in record["fields"].get("作品", []):
                result.setdefault(work_id, WorkVolumes([], []))[index].append(record)
    return result


@dataclass(frozen=True)
class Expression:
    work: str  # work key
    language: str
    source_record: str
    part: str
    title: str | None


@dataclass(frozen=True)
class Run:
    work: str  # work key of the 表現形 it belongs to
    language: str
    edition_type: str
    既刊: int | None
    source_record: str
    part: str


@dataclass(frozen=True)
class Source:
    work: str  # work key; always on the Japanese 表現形
    locator: str
    needs_jp_egress: bool
    source_record: str


@dataclass
class WorkPlan:
    著作: list[Desired] = field(default_factory=list)
    expressions: list[Expression] = field(default_factory=list)
    runs: list[Run] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    work_key: dict[str, str] = field(default_factory=dict)
    anthologies: set[str] = field(default_factory=set)
    novels: list[tuple[str, str]] = field(default_factory=list)
    # (作品 id, part) -> the 著作's access point before any qualifier
    bases: dict[tuple[str, str], str] = field(default_factory=dict)


def access_point_base(creator_ap: str | None, title: str) -> str:
    """A 著作's access point before collisions are qualified: the title alone
    for an anthology or a 著作 without a creator, else `<creator AP>. <title>`.
    The caller passes creator_ap None for an anthology."""
    return f"{creator_ap}. {title}" if creator_ap else title


def work_key(record: str, part: str) -> str:
    """The work key of the 著作 a 作品 record wrote under part."""
    return record if part == "" else f"{NOVEL}{record}:{part.removeprefix(NOVEL)}"


# Decimal places kept in a 巻次 from a number field (書籍 巻数 is decimal):
# enough for 25.25, few enough to drop float noise (1.5000001).
巻次_PLACES = 4


def not_whole_from_one(n: float | int | None) -> bool:
    """True when an Airtable 巻次 / 巻数, rounded to format_巻次's places, is
    not a whole number from 1: 0, 0.5, 8.5 (owner decision: no decimal 巻次,
    #200).

    The one test of "this book cannot load as a volume", shared by
    volumes.resolve and _first; None (a single-volume work, loaded as 1)
    passes."""
    if n is None:
        return False
    value = round(float(n), 巻次_PLACES)
    return not value.is_integer() or value < 1


def _number(value: Any) -> float:
    return 1.0 if value is None else float(value)


def _rank(record: dict[str, Any], number: str) -> tuple[float, str]:
    """The number (none counts as 1), then the record id."""
    return (_number(record["fields"].get(number)), record["id"])


def _first(records: list[dict[str, Any]], number: str) -> dict[str, Any] | None:
    """The best-ranked record whose number is a whole number from 1 (design
    D6), or None."""
    candidates = [r for r in records if not not_whole_from_one(r["fields"].get(number))]
    return min(candidates, key=lambda r: _rank(r, number), default=None)


def _int(value: Any) -> int | None:
    return None if value is None else int(value)


def _needs_jp_egress(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    return any(host == h or host.endswith("." + h) for h in config.JP_EGRESS_HOSTS)


def _volume_labels(volumes: list[dict[str, Any]]) -> list[str]:
    return [
        label
        for v in volumes
        for label in v["fields"].get("レーベル", [])
        + v["fields"].get("インプリント", [])
    ]


@dataclass
class _Work:
    """A 著作 to write, before access points are assigned."""

    record: str
    part: str
    title: str
    values: dict[str, Any]
    creator: str | None  # Airtable 著者 id of the first creator
    languages: set[str]
    en_title: str | None


def plan(
    works: list[dict[str, Any]],
    volumes: dict[str, WorkVolumes],
    creator_aps: dict[str, str],
    labels: dict[str, Label],
    report: Report,
    taken: Iterable[str] = frozenset(),
    existing: dict[tuple[str, str], str] | None = None,
) -> WorkPlan:
    """Plan 著作 rows and the 表現形, runs and sources hanging off them.

    creator_aps: Airtable 著者 id -> 個人 access point, for loaded people.
    labels: Airtable レーベル id -> Label. taken: 著作 access points in the
    database. existing: (作品 id, part) -> the access point its 著作 already has.
    """
    existing = existing or {}
    records = sorted(works, key=lambda r: r["id"])
    titles: dict[str, str] = {}
    for record in records:
        title = (record["fields"].get("原題") or "").strip()
        if title:
            titles[record["id"]] = title
        else:
            report.add(Kind.SKIPPED, SOURCE, record["id"], WORK, "no 原題")
    by_title: dict[str, list[str]] = {}
    for record_id, title in titles.items():
        by_title.setdefault(_nfkc(title), []).append(record_id)

    result = WorkPlan()
    planned: dict[str, _Work] = {}  # work key -> work
    joins: list[tuple[dict[str, Any], str, str]] = []  # (record, original, edition)
    run_specs: list[Run] = []

    def is_english(fields: dict[str, Any], vols: list[dict[str, Any]]) -> bool:
        return bool(fields.get("licensed?")) or any(
            labels.get(label, Label(None, "")).language == "en"
            for label in _volume_labels(vols)
        )

    def imprint_edition(book: dict[str, Any] | None) -> str:
        if book is not None:
            for label in book["fields"].get("インプリント", []):
                if label in labels:
                    return config.IMPRINT_EDITION.get(
                        labels[label].imprint, config.DEFAULT_EDITION
                    )
        return config.DEFAULT_EDITION

    def first_creator(vols: list[dict[str, Any]], link: str, number: str) -> str | None:
        credited = [v for v in vols if v["fields"].get(link)]
        first = _first(credited, number)
        return None if first is None else first["fields"][link][0]

    def only_unloadable(
        record: str, part: str, vols: list[dict[str, Any]], link: str, number: str
    ) -> bool:
        """Report a new 著作 whose creator-linking volumes all fail
        not_whole_from_one."""
        credited = [v for v in vols if v["fields"].get(link)]
        if (
            not credited
            or (record, part) in existing
            or not all(not_whole_from_one(v["fields"].get(number)) for v in credited)
        ):
            return False
        report.add(
            Kind.UNRESOLVED,
            SOURCE,
            record,
            WORK,
            "only volumes whose 巻次 is not a whole number from 1 credit a creator",
        )
        return True

    def resolvable(record: str, part: str, creator: str | None) -> bool:
        if creator is None or creator in creator_aps or (record, part) in existing:
            return True
        report.add(
            Kind.UNRESOLVED,
            SOURCE,
            record,
            WORK,
            f"first creator 著者 {creator} was not loaded",
        )
        return False

    for record in records:
        record_id = record["id"]
        if record_id not in titles:
            continue
        fields = record["fields"]
        title, edition = split_edition(titles[record_id])
        if edition is not None:
            original = next(
                (r for r in by_title.get(_nfkc(title), []) if r != record_id), None
            )
            report.add(
                Kind.EDITION_FROM_TITLE,
                SOURCE,
                record_id,
                WORK,
                f"edition {edition}; "
                + (f"joins 作品 {original}" if original else f"own 著作 「{title}」"),
            )
            if original is not None:
                joins.append((record, original, edition))
                continue
        vols = volumes.get(record_id, WorkVolumes([], []))
        main = vols.manga or vols.books
        link = "著者" if vols.manga else "作家"
        number = "巻次" if vols.manga else "巻数"
        first = _first(main, number)
        anthology = bool(fields.get("アンソロジー"))
        creator = None if anthology else first_creator(main, link, number)
        if only_unloadable(record_id, "", main, link, number) or not resolvable(
            record_id, "", creator
        ):
            continue
        english = is_english(fields, main)
        planned[record_id] = _Work(
            record_id,
            "",
            title,
            {
                "title": title,
                "連載状況": "完結" if fields.get("完結") else "連載中",
                "mangaupdates_url": fields.get("Baka Updates") or None,
                "notes": fields.get("Notes") or None,
                "アンソロジー": anthology,
            },
            creator,
            {"ja", "en"} if english else {"ja"},
            (fields.get("licensed title") or "").strip() or None,
        )
        result.work_key[record_id] = record_id
        if anthology:
            result.anthologies.add(record_id)
        run_edition = edition or (
            config.DEFAULT_EDITION if vols.manga else imprint_edition(first)
        )
        run_specs.append(
            Run(
                record_id,
                "ja",
                run_edition,
                _int(fields.get("日本版既刊")),
                record_id,
                f"ja:{run_edition}",
            )
        )
        if english:
            run_specs.append(
                Run(
                    record_id,
                    "en",
                    run_edition,
                    _int(fields.get("英語版既刊")),
                    record_id,
                    f"en:{run_edition}",
                )
            )
        if url := (fields.get("JP series page") or "").strip():
            result.sources.append(
                Source(record_id, url, _needs_jp_egress(url), record_id)
            )
        if vols.manga and vols.books:
            groups: dict[str, list[dict[str, Any]]] = {}
            for b in vols.books:
                if is_english({}, [b]):
                    report.add(
                        Kind.SKIPPED,
                        "書籍",
                        b["id"],
                        WORK,
                        "English novelization not supported yet",
                    )
                    continue
                name = novel_title(b["fields"].get("単行本のタイトル") or "")
                if name:
                    groups.setdefault(name, []).append(b)
            for name in sorted(groups):
                part = NOVEL + name
                key = work_key(record_id, part)
                first_book = _first(groups[name], "巻数")
                creator = first_creator(groups[name], "作家", "巻数")
                if only_unloadable(
                    record_id, part, groups[name], "作家", "巻数"
                ) or not resolvable(record_id, part, creator):
                    continue
                planned[key] = _Work(
                    record_id,
                    part,
                    name,
                    {"title": name, "アンソロジー": False},
                    creator,
                    {"ja"},
                    None,
                )
                result.work_key[key] = key
                result.novels.append((record_id, part))
                book_edition = imprint_edition(first_book)
                run_specs.append(
                    Run(
                        key,
                        "ja",
                        book_edition,
                        None,
                        record_id,
                        f"{part}:{book_edition}",
                    )
                )

    for record, original, edition in joins:
        record_id, fields = record["id"], record["fields"]
        if original not in planned:
            report.add(
                Kind.UNRESOLVED,
                SOURCE,
                record_id,
                WORK,
                f"original 作品 {original} was not loaded",
            )
            continue
        result.work_key[record_id] = original
        vols = volumes.get(record_id, WorkVolumes([], []))
        run_specs.append(
            Run(
                original,
                "ja",
                edition,
                _int(fields.get("日本版既刊")),
                record_id,
                f"{original}:ja:{edition}",
            )
        )
        if is_english(fields, vols.manga or vols.books):
            planned[original].languages.add("en")
            run_specs.append(
                Run(
                    original,
                    "en",
                    edition,
                    _int(fields.get("英語版既刊")),
                    record_id,
                    f"{original}:en:{edition}",
                )
            )
        if url := (fields.get("JP series page") or "").strip():
            result.sources.append(
                Source(original, url, _needs_jp_egress(url), record_id)
            )

    def ref(w: _Work) -> str:
        return f"{w.record}\x00{w.part}"

    # A kept 著作 may have an unloaded creator (its base goes unused).
    bases = {
        (w.record, w.part): access_point_base(creator_aps.get(w.creator), w.title)
        for w in planned.values()
    }
    result.bases = bases
    fresh = {
        ref(w): bases[(w.record, w.part)]
        for w in planned.values()
        if (w.record, w.part) not in existing
    }
    kept = {
        ref(w): existing[(w.record, w.part)]
        for w in planned.values()
        if (w.record, w.part) in existing
    }
    assigned = access_points.assign(fresh, set(taken) | set(kept.values())) | kept

    for w in sorted(planned.values(), key=lambda w: (w.record, w.part)):
        ap = assigned[ref(w)]
        key = work_key(w.record, w.part)
        result.著作.append(
            Desired(
                SOURCE,
                w.record,
                WORK,
                w.part,
                {AP: ap},
                w.values | {AP: ap},
                frozenset({AP}),
            )
        )
        for language in sorted(w.languages, key=lambda lang: lang != "ja"):
            result.expressions.append(
                Expression(
                    key,
                    language,
                    w.record,
                    _expression_part(w.part, language),
                    w.title if language == "ja" else w.en_title,
                )
            )
    result.runs = sorted(run_specs, key=lambda r: (r.source_record, r.part))
    result.sources.sort(key=lambda s: s.source_record)
    return result


def _expression_part(work_part: str, language: str) -> str:
    """Ledger part of a 表現形: the language for a 作品's own 著作, the work
    part ("novel:<title>") for a novel, which is Japanese only."""
    return work_part or language


def _expression_ref(expression: Expression) -> tuple[str, str]:
    return (expression.source_record, expression.part)


def expression_rows(
    p: WorkPlan,
    work_ids: dict[str, int],
    work_aps: dict[str, str],
    taken: Iterable[str],
    existing: dict[tuple[str, str], str],
) -> list[Desired]:
    """表現形 rows for the planned expressions whose 著作 exists.

    work_ids / work_aps: work key -> 著作.id / its access point in the database.
    existing: (作品 id, part) -> the access point its 表現形 already has.
    """
    expressions = [e for e in p.expressions if e.work in work_ids]

    def ref(e: Expression) -> str:
        return f"{e.source_record}\x00{e.part}"

    kept = {
        ref(e): existing[_expression_ref(e)]
        for e in expressions
        if _expression_ref(e) in existing
    }
    fresh = {
        ref(e): f"{work_aps[e.work]}. {LANGUAGE_NAMES[e.language]}"
        for e in expressions
        if _expression_ref(e) not in existing
    }
    assigned = access_points.assign(fresh, set(taken) | set(kept.values())) | kept
    rows = []
    for e in expressions:
        natural = {"著作_id": work_ids[e.work], "language": e.language}
        values = natural | {
            "is_original": e.language == "ja",
            "title": e.title,
            AP: assigned[ref(e)],
        }
        rows.append(
            Desired(
                SOURCE,
                e.source_record,
                EXPRESSION,
                e.part,
                natural,
                values,
                frozenset({AP}),
            )
        )
    return rows


def run_rows(p: WorkPlan, expression_ids: dict[tuple[str, str], int]) -> list[Desired]:
    rows = []
    for r in p.runs:
        expression = expression_ids.get((r.work, r.language))
        if expression is None:
            continue
        natural = {"表現形_id": expression, "edition_type": r.edition_type}
        rows.append(
            Desired(
                SOURCE,
                r.source_record,
                RUN,
                r.part,
                natural,
                natural | {"既刊": r.既刊},
            )
        )
    return rows


def source_rows(
    p: WorkPlan, expression_ids: dict[tuple[str, str], int]
) -> list[Desired]:
    rows = []
    for s in p.sources:
        expression = expression_ids.get((s.work, "ja"))
        if expression is None:
            continue
        natural = {
            "表現形_id": expression,
            "kind": "publisher_series_page",
            "locator": s.locator,
        }
        rows.append(
            Desired(
                SOURCE,
                s.source_record,
                DISCOVERY,
                "",
                natural,
                natural | {"needs_jp_egress": s.needs_jp_egress},
            )
        )
    return rows


def _ledger(conn: psycopg.Connection, target_table: str) -> dict[tuple[str, str], Any]:
    """(作品 id, part) -> target key, for every row the 作品 step wrote."""
    rows = conn.execute(
        "SELECT source_record, part, target_key FROM ingest.load_source "
        "WHERE source_table = %s AND target_table = %s",
        (SOURCE, target_table),
    ).fetchall()
    return {(record, part): key for record, part, key in rows}


def expression_keys(
    conn: psycopg.Connection, p: WorkPlan
) -> dict[tuple[str, str], dict]:
    """(work key, language) -> 表現形 primary key, for every key in p.work_key.

    Follows the current plan, not every ledger row: a joining edition's 作品
    id resolves to its original's 表現形, even if the edition once had its own.
    p comes from load() or current_plan().
    """
    loaded = _ledger(conn, EXPRESSION)
    by_work = {
        (e.work, e.language): loaded[_expression_ref(e)]
        for e in p.expressions
        if _expression_ref(e) in loaded
    }
    return {
        (key, language): by_work[(work, language)]
        for key, work in p.work_key.items()
        for language in LANGUAGE_NAMES
        if (work, language) in by_work
    }


def work_ids(conn: psycopg.Connection, p: WorkPlan) -> dict[str, int]:
    """Resolved work key (a value of p.work_key) -> 著作.id, for the 著作 the
    current plan produces. p comes from load() or current_plan()."""
    wanted = set(p.work_key.values())
    return {
        key: target["id"]
        for (record, part), target in _ledger(conn, WORK).items()
        if (key := work_key(record, part)) in wanted
    }


def _access_points(conn: psycopg.Connection, table: str) -> dict[int, str]:
    return dict(conn.execute(f'SELECT id, "{AP}" FROM "{table}"').fetchall())


def creator_access_points(
    conn: psycopg.Connection, people_records: list[dict[str, Any]]
) -> dict[str, str]:
    """Airtable 著者 id -> 個人 access point, for current, loaded records."""
    current = {r["id"] for r in people_records}
    by_id = _access_points(conn, people.TARGET)
    return {
        record: by_id[key["id"]]
        for record, key in ledger.target_keys(
            conn, people.SOURCE, people.TARGET
        ).items()
        if record in current and key["id"] in by_id
    }


def _plan(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: Report,
) -> WorkPlan:
    work_aps_by_id = _access_points(conn, WORK)
    existing = {
        ref: work_aps_by_id[key["id"]]
        for ref, key in _ledger(conn, WORK).items()
        if key["id"] in work_aps_by_id
    }
    return plan(
        all_records[SOURCE],
        volumes_by_work(all_records["紙単行本"], all_records["書籍"]),
        creator_access_points(conn, all_records[people.SOURCE]),
        label_info(all_records["レーベル"], all_records["出版社"]),
        report,
        taken=work_aps_by_id.values(),
        existing=existing,
    )


def current_plan(
    conn: psycopg.Connection, all_records: dict[str, list[dict[str, Any]]]
) -> WorkPlan:
    """The plan load() follows, recomputed (report items dropped): for the
    volume steps, with expression_keys."""
    return _plan(conn, all_records, Report())


def _wanted(p: WorkPlan) -> set[tuple[str, str, str]]:
    """(target table, 作品 id, part) of every row this plan produces."""
    return (
        {(WORK, d.source_record, d.part) for d in p.著作}
        | {(EXPRESSION, e.source_record, e.part) for e in p.expressions}
        | {(RUN, r.source_record, r.part) for r in p.runs}
        | {(DISCOVERY, s.source_record, "") for s in p.sources}
    )


def report_no_longer_produced(
    conn: psycopg.Connection, p: WorkPlan, report: Report
) -> None:
    """GONE for ledger rows of 作品 this run loaded that this plan no longer
    produces (an edition that now joins its original, a renamed novel, a
    dropped English 表現形). The rows stay in Postgres.

    A record that did not load (skipped, unresolved) is reported by its own
    item, not as GONE (#129). Link tables are left out: a dropped relation was
    withdrawn by relations.load (airtable-coverage-check D8)."""
    wanted = _wanted(p)
    rows = conn.execute(
        "SELECT target_table, source_record, part, target_key "
        "FROM ingest.load_source WHERE source_table = %s "
        "ORDER BY source_record, target_table, part",
        (SOURCE,),
    ).fetchall()
    for table, record, part, key in rows:
        if (
            (SOURCE, record) in report.loaded
            and table not in ledger.LINK_TABLES
            and (table, record, part) not in wanted
        ):
            what = table + (f" part {part}" if part else "")
            report.add(
                Kind.GONE,
                SOURCE,
                record,
                target=f"{table} {json.dumps(key, ensure_ascii=False, sort_keys=True)}",
                detail=f"no longer produced: {what}; kept in Postgres",
            )


def load(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: Report,
) -> WorkPlan:
    p = _plan(conn, all_records, report)
    keys = ledger.apply(conn, p.著作, report)
    work_ids = {work_key(r[1], r[3]): key["id"] for r, key in keys.items()}
    work_aps_by_id = _access_points(conn, WORK)
    work_aps = {k: work_aps_by_id[i] for k, i in work_ids.items()}

    expression_aps_by_id = _access_points(conn, EXPRESSION)
    expression_existing = {
        ref: expression_aps_by_id[key["id"]]
        for ref, key in _ledger(conn, EXPRESSION).items()
        if key["id"] in expression_aps_by_id
    }
    keys = ledger.apply(
        conn,
        expression_rows(
            p, work_ids, work_aps, expression_aps_by_id.values(), expression_existing
        ),
        report,
    )
    by_ref = {_expression_ref(e): (e.work, e.language) for e in p.expressions}
    expression_ids = {by_ref[(r[1], r[3])]: key["id"] for r, key in keys.items()}
    ledger.apply(conn, run_rows(p, expression_ids), report)
    ledger.apply(conn, source_rows(p, expression_ids), report)
    relations.load(
        conn,
        relations.plan(all_records[SOURCE], p, relations.vocabulary(conn), report),
        work_ids,
        report,
    )
    ledger.report_gone(conn, SOURCE, {r["id"] for r in all_records[SOURCE]}, report)
    report_no_longer_produced(conn, p, report)
    return p


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: report_mod.Report,
) -> None:
    load(conn, all_records, report)
