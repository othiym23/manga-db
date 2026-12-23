"""Steps 紙単行本 and 書籍: records -> Volumes -> Editions -> rows.

Planning (resolve, group_editions, plan_credits, plan) is pure: no database,
no environment. Writing (Ids, load, step) follows, with covers (書影) when
step is given Images.

Rules (spec ingestion/airtable-loaders; design.md §3):

- A record loads under its one 作品 and one レーベル (紙単行本) or インプリント
  (書籍). None, or more than one, is SKIPPED, as is a label linking other than
  one 出版社 or whose 出版社 country has no language ("no language for
  country fr"). A 作品 the 作品 step did not plan is UNRESOLVED.
- Language: the label's 出版社 country through config.LANGUAGE_FOR_COUNTRY.
- 巻次: 紙単行本 巻次 / 書籍 巻数 without a trailing ".0"; none is "1". One
  that is not a whole number from 1 (works.not_whole_from_one: 0, 0.5, 8.5)
  is SKIPPED with its value, checked before the 作品: the book needs its own
  作品 (owner decision: no decimal 巻次, #200).
- Edition type (volume_edition): a parenthesized edition in the 作品 title,
  else for 書籍 the インプリント's (config.IMPRINT_EDITION), else for
  紙単行本 one in the volume title (before or after its volume number), else an
  English edition phrase listed for the 作品 (config.ENGLISH_EDITIONS), else
  単行本. An English title naming an "Edition" that is not listed is reported
  ENGLISH_EDITION_UNKNOWN. 版表示 is 通常版 unless the volume title has a
  special-edition marker (特装版, 限定版, 特別版, 豪華版) in parentheses or
  trailing it: 「宝石の国１３（特装版）」, 「女の園の星５特装版」 and
  「雨宮さん3巻　特別版」.
- Novelizations: a 書籍 whose 作品 also has 紙単行本 loads under the novel's
  work key works.work_key(作品 id, "novel:" + novel_title(title)); on an
  English label it is SKIPPED (as in the 作品 step).
- Status: Airtable's, which must be an item_status value. `duplicate` with a
  twin (another record of the same table with the same 作品, 巻次 and label)
  stays `duplicate`; without one it becomes `superseded`
  (SUPERSEDED). read?: config.READ_STATUS, empty -> unread, anything else
  SKIPPED; 書籍 are unread.
- ISBN: 紙単行本 from its Amazon and publisher URLs (isbn.from_urls); two
  different ones -> none, ISBN_CONFLICT. 書籍 have no URL fields.
- Editions (future 体現形): volumes with the same (著作 work key, language,
  edition type, 巻次, 出版社, 版表示). Within one, records cluster when they
  share an ISBN or an NFKC title with any 版表示 marker removed. More than one
  cluster makes every record of the key MERGED (a 巻次 typo), and none loads.
  One cluster with several ISBNs (same title) gives one 体現形 per ISBN, each
  record reported ISBN_REVIEW; its ISBN-less records are MERGED (ambiguous).
  Otherwise the cluster is one 体現形. Copies are ordered non-duplicate first,
  then by record id, with COPY_PAIRING for each copy after the first (the only
  source of pairing items).
- Credits (design D5): 紙単行本 著者 -> `unknown` on the 著作, reported
  UNKNOWN_CREDIT once per 著作 and 個人; 書籍 作家 -> 著者 on the 著作. In an
  anthology (WorkPlan.anthologies) both go on the record's 体現形 instead,
  keeping their role: the 紙単行本 著者 `unknown` (reported once per 体現形 and
  個人), the 書籍 作家 著者 (a 書籍's 作家 is its writer). Every 書籍 挿絵画家 -> 挿絵者 on
  the record's 体現形. A 体現形 credit has every record of the edition as a
  source; one whose 体現形 was not written gets no row and no report line.

Volume.work_id is a key of WorkPlan.work_key (controller ruling R9): the 作品
id, or the novel key. Editions and credits group by the resolved 著作,
work_key[work_id], so records of a joining edition 作品 and of its original
meet.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, NamedTuple

import psycopg

import config
import isbn as isbn_mod
import labels
import ledger
import people
import publishers
import storage
import works
from ledger import Desired
from report import Kind, Report

MANGA = "紙単行本"
BOOK = "書籍"
VOLUME = "巻"
MANIFESTATION = "体現形"
ITEM = "個別資料"
COVER = "書影"
CREDIT = "関連"
TSUJOBAN = "通常版"
UNKNOWN_ROLE = "unknown"
ILLUSTRATOR = "挿絵者"
BOOK_ROLES = (("作家", "著者"), ("挿絵画家", ILLUSTRATOR))
# Roles an anthology credits on each 体現形 rather than the 著作 (design D5).
ANTHOLOGY_ROLES = frozenset({UNKNOWN_ROLE, "著者"})
# Every credit row may move between targets (a 体現形 credit that was on the
# 表現形 or the 著作): a None from the plan clears these (D9.1).
CREDIT_TARGETS = frozenset({"著作_id", "表現形_id", "体現形_id"})

_LABEL_FIELD = {MANGA: "レーベル", BOOK: "インプリント"}
_NUMBER_FIELD = {MANGA: "巻次", BOOK: "巻数"}
_MARKERS = "特装版|限定版|特別版|豪華版"
# On NFKC text, where full-width parentheses and spaces are ASCII: a marker in
# parentheses anywhere, or trailing the title after optional spaces.
_SPECIAL = re.compile(
    rf"\s*[(][^()]*?(?P<edition>{_MARKERS})\s*[)]|\s*(?P<trailing>{_MARKERS})\s*$"
)
# _SPECIAL on raw text: full-width parentheses and the ideographic space too.
_SPECIAL_RAW = re.compile(
    rf"\s*[(（][^()（）]*?(?:{_MARKERS})\s*[)）]|\s*(?:{_MARKERS})\s*$"
)
_EDITION_WORD = re.compile(r"\bEdition\b", re.IGNORECASE)


def _nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def strip_版表示(title: str) -> str:
    """A volume title without its 版表示 marker, otherwise as written:
    「宝石の国１３（特装版）」 -> 「宝石の国１３」."""
    return _SPECIAL_RAW.sub("", title).strip()


def _text(value: str | None) -> str | None:
    return (value or "").strip() or None


def _date(value: str | None) -> date | None:
    """An Airtable date field ("2023-07-21") as a date."""
    return date.fromisoformat(value) if value else None


@dataclass(frozen=True)
class Volume:
    """One Airtable 紙単行本 or 書籍 record, resolved."""

    source_table: str  # "紙単行本" | "書籍"
    record_id: str
    work_id: str  # key of WorkPlan.work_key: 作品 id or novel key
    title: str  # 単行本のタイトル
    language: str  # "ja" | "en"
    edition_type: str
    巻次: str
    版表示: str
    label_id: str  # Airtable レーベル / インプリント id
    publisher_id: str  # Airtable 出版社 id (the label's)
    isbn: str | None
    status: str  # item_status, after the duplicate mapping
    read_status: str
    creators: tuple[tuple[str, str], ...]  # (Airtable 著者 id, 関連指示子)
    出版者: str | None = None  # 発行元表記
    amazon_url: str | None = None
    publisher_url: str | None = None
    release_date: date | None = None  # 紙単行本 release date, 書籍 publish date
    purchase_date: date | None = None  # earliest 購入日 (from purchase)


@dataclass(frozen=True)
class Edition:
    """One future 体現形: its copies, primary first."""

    volumes: tuple[Volume, ...]


@dataclass(frozen=True)
class Credit:
    """One 関連 row: on the 著作 (edition None) or an edition's 体現形."""

    work: str  # resolved 著作 work key (a value of WorkPlan.work_key)
    creator: str  # Airtable 著者 id
    role: str  # 関連指示子
    source_table: str  # the first volume giving it
    record_id: str
    # every (source table, record id) giving it, first included: each is a
    # ledger source, so losing the first volume moves nothing. For a 体現形
    # credit, every record of the edition.
    sources: tuple[tuple[str, str], ...] = ()
    # (source table, record id) of the edition's primary volume, for a
    # credit on its 体現形
    edition: tuple[str, str] | None = None


@dataclass(frozen=True)
class VolumePlan:
    editions: list[Edition] = field(default_factory=list)
    credits: list[Credit] = field(default_factory=list)


@dataclass(frozen=True)
class LabelRef:
    publisher_id: str | None  # None when the label links other than one 出版社
    country: str | None  # territory, or the raw Airtable Country if unmapped
    imprint: str  # imprint name, else spine text: for the 版型 only


@dataclass(frozen=True)
class Lookups:
    labels: Mapping[str, LabelRef]
    work_titles: Mapping[str, str]  # 作品 id -> 原題
    has_manga: frozenset[str]  # 作品 ids with 紙単行本
    work_key: Mapping[str, str]  # WorkPlan.work_key
    twins: Mapping[tuple[str, str, str, str], tuple[str, ...]]
    # (source table, 作品 id, 巻次, label id) -> record ids, sorted
    anthologies: frozenset[str] = frozenset()  # WorkPlan.anthologies

    @classmethod
    def build(
        cls,
        all_records: Mapping[str, list[dict[str, Any]]],
        work_key: Mapping[str, str],
        anthologies: frozenset[str] = frozenset(),
    ) -> "Lookups":
        """From the Airtable records (出版社, レーベル, 作品, 紙単行本, 書籍) and
        the 作品 step's plan (works.current_plan(...): work_key and
        anthologies)."""
        country = {
            p["id"]: p["fields"].get("Country") or None for p in all_records["出版社"]
        }
        names = works.label_info(all_records["レーベル"], [])
        labels = {}
        for record in all_records["レーベル"]:
            links = record["fields"].get("出版社", [])
            publisher = links[0] if len(links) == 1 else None
            raw = country.get(publisher) if publisher else None
            labels[record["id"]] = LabelRef(
                publisher,
                config.COUNTRY_MAP.get(raw or "", raw),
                names[record["id"]].imprint,
            )
        titles = {
            r["id"]: (r["fields"].get("原題") or "").strip()
            for r in all_records["作品"]
        }
        by_work = works.volumes_by_work(all_records[MANGA], all_records[BOOK])
        twins: dict[tuple[str, str, str, str], list[str]] = {}
        for table in (MANGA, BOOK):
            for record in sorted(all_records[table], key=lambda r: r["id"]):
                fields = record["fields"]
                linked = fields.get("作品", [])
                label = fields.get(_LABEL_FIELD[table], [])
                if len(linked) == 1 and len(label) == 1:
                    number = format_巻次(fields.get(_NUMBER_FIELD[table]))
                    key = (table, linked[0], number, label[0])
                    twins.setdefault(key, []).append(record["id"])
        return cls(
            labels,
            titles,
            frozenset(w for w, v in by_work.items() if v.manga),
            dict(work_key),
            {k: tuple(v) for k, v in twins.items()},
            frozenset(anthologies),
        )


def format_巻次(n: float | int | None) -> str:
    """3.0 -> "3", 8.5 -> "8.5", 1.5000001 -> "1.5", None (a single-volume
    work) -> "1"."""
    if n is None:
        return "1"
    value = round(float(n), works.巻次_PLACES)
    if value.is_integer():
        return str(int(value))
    return f"{value:.{works.巻次_PLACES}f}".rstrip("0")


def _listed_english_edition(title: str, work_title: str) -> str | None:
    work = works.split_edition(_nfkc(work_title))[0]
    for (listed_work, phrase), edition in sorted(config.ENGLISH_EDITIONS.items()):
        if _nfkc(listed_work) == work and (phrase in title or phrase in _nfkc(title)):
            return edition
    return None


def volume_edition(
    title: str,
    work_title: str,
    language: str,
    imprint: str | None,
    source_table: str,
) -> tuple[str, str]:
    """(edition_type, 版表示) of a volume; see the module docstring."""
    text = _nfkc(title)
    special = _SPECIAL.search(text)
    版表示 = (special["edition"] or special["trailing"]) if special else TSUJOBAN
    _, work_edition = works.split_edition(_nfkc(work_title))
    if work_edition is not None:
        return work_edition, 版表示
    if source_table == BOOK:
        return config.IMPRINT_EDITION.get(imprint or "", config.DEFAULT_EDITION), 版表示
    # The edition may come before the volume number: 「X（ワイド版）①」.
    for candidate in (text, works.novel_title(text)):
        _, edition = works.split_edition(candidate)
        if edition is not None:
            return edition, 版表示
    if language == "en" and (listed := _listed_english_edition(title, work_title)):
        return listed, 版表示
    return config.DEFAULT_EDITION, 版表示


def resolve(
    record: dict[str, Any], source_table: str, ctx: Lookups, report: Report
) -> Volume | None:
    """The Volume a record loads as, or None (reported) when it does not load."""
    record_id, fields = record["id"], record["fields"]

    def skip(detail: str) -> None:
        report.add(Kind.SKIPPED, source_table, record_id, VOLUME, detail)

    number_field = _NUMBER_FIELD[source_table]
    if works.not_whole_from_one(fields.get(number_field)):
        value = format_巻次(fields[number_field])
        return skip(
            f"{number_field} {value} is not a whole number from 1: "
            "give the book its own 作品 (#200)"
        )
    linked = fields.get("作品", [])
    if len(linked) != 1:
        return skip(f"links {len(linked)} 作品")
    work = linked[0]
    label_field = _LABEL_FIELD[source_table]
    label_links = fields.get(label_field, [])
    if not label_links:
        return skip(f"no {label_field}")
    if len(label_links) > 1:
        return skip(f"links {len(label_links)} {label_field}")
    label_id = label_links[0]
    label = ctx.labels.get(label_id)
    if label is None:
        report.add(
            Kind.UNRESOLVED,
            source_table,
            record_id,
            VOLUME,
            f"{label_field} {label_id} not found",
        )
        return None
    if label.publisher_id is None:
        return skip(f"{label_field} {label_id} links no single 出版社")
    language = config.LANGUAGE_FOR_COUNTRY.get(label.country or "")
    if language is None:
        return skip(f"no language for country {label.country or '(none)'}")

    status = fields.get("status")
    if not status:
        return skip("no status")
    if status not in config.ITEM_STATUSES:
        return skip(f"status {status!r} is not an item_status value")
    if source_table == MANGA:
        read = fields.get("read?")
        read_status = "unread" if not read else config.READ_STATUS.get(read)
        if read_status is None:
            return skip(f"read? {read!r} has no read_status mapping")
    else:
        read_status = "unread"

    title = (fields.get("単行本のタイトル") or "").strip()
    novel = source_table == BOOK and work in ctx.has_manga
    if novel and language != "ja":
        return skip("English novelization not supported yet")
    work_id = (
        works.work_key(work, works.NOVEL + works.novel_title(title)) if novel else work
    )
    if work_id not in ctx.work_key:
        report.add(
            Kind.UNRESOLVED,
            source_table,
            record_id,
            VOLUME,
            f"作品 {work} was not loaded" + (f" (novel {work_id})" if novel else ""),
        )
        return None

    # A novel's run takes its edition from the インプリント (works.plan).
    work_title = "" if novel else ctx.work_titles.get(work, "")
    edition_type, 版表示 = volume_edition(
        title, work_title, language, label.imprint, source_table
    )
    if (
        language == "en"
        and _EDITION_WORD.search(title)
        and _listed_english_edition(title, work_title) is None
    ):
        report.add(
            Kind.ENGLISH_EDITION_UNKNOWN,
            source_table,
            record_id,
            VOLUME,
            f"「{title}」 names an edition not in config.ENGLISH_EDITIONS; "
            f"loaded as {edition_type}",
        )

    number = format_巻次(fields.get(_NUMBER_FIELD[source_table]))
    found: str | None = None
    if source_table == MANGA:
        found, conflict = isbn_mod.from_urls(
            fields.get("Amazon page"), fields.get("publisher page")
        )
        if conflict:
            report.add(
                Kind.ISBN_CONFLICT,
                source_table,
                record_id,
                MANIFESTATION,
                "Amazon and publisher URLs give different ISBNs; neither is stored",
            )

    if status == "duplicate":
        twins = [
            r
            for r in ctx.twins.get((source_table, work, number, label_id), ())
            if r != record_id
        ]
        if not twins:
            status = "superseded"
            report.add(
                Kind.SUPERSEDED,
                source_table,
                record_id,
                ITEM,
                "duplicate without a twin (same 作品, 巻次 and label): "
                "loads as superseded",
            )

    if source_table == MANGA:
        creators = tuple((a, UNKNOWN_ROLE) for a in fields.get("著者", []))
    else:
        creators = tuple(
            (a, role) for link, role in BOOK_ROLES for a in fields.get(link, [])
        )
    purchases = sorted(fields.get("購入日 (from purchase)") or [])
    return Volume(
        source_table,
        record_id,
        work_id,
        title,
        language,
        edition_type,
        number,
        版表示,
        label_id,
        label.publisher_id,
        found,
        status,
        read_status,
        creators,
        _text(fields.get("発行元表記")),
        _text(fields.get("Amazon page")),
        _text(fields.get("publisher page")),
        _date(fields.get("release date") or fields.get("publish date")),
        _date(purchases[0]) if purchases else None,
    )


def _title_key(title: str) -> str | None:
    """A title compared for copies: NFKC, without a 版表示 marker."""
    return _SPECIAL.sub("", _nfkc(title)).strip() or None


def _clusters(vols: list[Volume]) -> list[list[Volume]]:
    """The volumes of one key, joined by a shared ISBN or a shared title
    (_title_key); each cluster in record-id order."""
    parent = list(range(len(vols)))

    def find(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    for same in (lambda v: v.isbn, lambda v: _title_key(v.title)):
        first: dict[str, int] = {}
        for i, v in enumerate(vols):
            if (value := same(v)) is not None:
                parent[find(i)] = find(first.setdefault(value, i))
    clusters: dict[int, list[Volume]] = {}
    for i, v in enumerate(vols):
        clusters.setdefault(find(i), []).append(v)
    return sorted(clusters.values(), key=lambda c: c[0].record_id)


def _edition(vols: list[Volume], report: Report) -> Edition:
    """Copies of one 体現形, non-duplicate first; COPY_PAIRING per later copy."""
    ordered = sorted(vols, key=lambda v: (v.status == "duplicate", v.record_id))
    primary = ordered[0]
    for n, v in enumerate(ordered[1:], start=2):
        report.add(
            Kind.COPY_PAIRING,
            v.source_table,
            v.record_id,
            ITEM,
            f"copy {n} of the 体現形 of {primary.record_id}",
            primary.record_id,
        )
    return Edition(tuple(ordered))


def group_editions(
    volumes: Sequence[Volume], report: Report, work_key: Mapping[str, str]
) -> list[Edition]:
    """Group volumes into future 体現形 (see the module docstring).

    work_key: WorkPlan.work_key, to group by the resolved 著作 (ruling R9).
    """
    by_key: dict[tuple[str, ...], list[Volume]] = {}
    for v in sorted(volumes, key=lambda v: v.record_id):
        key = (
            work_key[v.work_id],
            v.language,
            v.edition_type,
            v.巻次,
            v.publisher_id,
            v.版表示,
        )
        by_key.setdefault(key, []).append(v)
    editions = []
    for key in sorted(by_key):
        vols = by_key[key]
        clusters = _clusters(vols)
        if len(clusters) > 1:
            for v in vols:
                others = [o.record_id for o in vols if o is not v]
                report.add(
                    Kind.MERGED,
                    v.source_table,
                    v.record_id,
                    MANIFESTATION,
                    "same 著作, language, edition type, 巻次, 出版社 and 版表示 "
                    f"as {', '.join(others)} with a different title; "
                    "none of them loads",
                    " ".join(others),
                )
            continue
        isbns = sorted({v.isbn for v in vols if v.isbn is not None})
        if len(isbns) <= 1:
            editions.append(_edition(vols, report))
            continue
        for v in vols:
            if v.isbn is None:
                report.add(
                    Kind.MERGED,
                    v.source_table,
                    v.record_id,
                    MANIFESTATION,
                    "ambiguous: several ISBNs share this title "
                    f"({', '.join(isbns)}); not loaded",
                    " ".join(o.record_id for o in vols if o is not v),
                )
        for number in isbns:
            group = [v for v in vols if v.isbn == number]
            for v in group:
                report.add(
                    Kind.ISBN_REVIEW,
                    v.source_table,
                    v.record_id,
                    MANIFESTATION,
                    f"same title, different ISBNs: {', '.join(isbns)}",
                    " ".join(o.record_id for o in vols if o.isbn not in (None, number)),
                )
            editions.append(_edition(group, report))
    return editions


def plan_credits(
    editions: Sequence[Edition],
    work_key: Mapping[str, str],
    anthologies: frozenset[str],
    report: Report,
) -> list[Credit]:
    """The credits of the volumes that load (design D5).

    One Credit per (著作, 個人, role) on the 著作, and one per (著作, 個人,
    role, edition) on an edition's 体現形: every 挿絵者, and in an anthology
    (anthologies: resolved work keys) every 著者 or unknown creator, with its
    role. UNKNOWN_CREDIT once per 著作 and 個人, or per 体現形 and 個人."""
    type Key = tuple[str, str, str, tuple[str, str] | None]
    credits: dict[Key, Credit] = {}
    sources: dict[Key, list[tuple[str, str]]] = {}
    vols = sorted(
        ((v, e) for e in editions for v in e.volumes), key=lambda ve: ve[0].record_id
    )
    for v, e in vols:
        primary = e.volumes[0]
        work = work_key[v.work_id]
        anthology = work in anthologies
        for creator, role in v.creators:
            guest = anthology and role in ANTHOLOGY_ROLES
            on_edition = guest or role == ILLUSTRATOR
            edition = (primary.source_table, primary.record_id) if on_edition else None
            key = (work, creator, role, edition)
            if edition is None:
                sources.setdefault(key, []).append((v.source_table, v.record_id))
            if key in credits:
                continue
            if edition is not None:
                sources[key] = [
                    (x.source_table, x.record_id)
                    for x in sorted(e.volumes, key=lambda x: x.record_id)
                ]
            credits[key] = Credit(
                work, creator, role, v.source_table, v.record_id, edition=edition
            )
            if role != UNKNOWN_ROLE:
                continue
            where = (
                f"体現形 of {primary.record_id} (巻次 {primary.巻次}) "
                f"of anthology 著作 {work}"
                if edition is not None
                else f"著作 {work}: no role in Airtable, loaded as unknown"
            )
            report.add(
                Kind.UNKNOWN_CREDIT,
                v.source_table,
                v.record_id,
                CREDIT,
                f"著者 {creator} on {where}",
            )
    return [replace(c, sources=tuple(sources[k])) for k, c in credits.items()]


def plan(
    all_records: Mapping[str, list[dict[str, Any]]], ctx: Lookups, report: Report
) -> VolumePlan:
    """Resolve every 紙単行本 and 書籍 record (by record id), group the
    volumes into editions, and collect their credits."""
    resolved = []
    for table in (MANGA, BOOK):
        for record in sorted(all_records[table], key=lambda r: r["id"]):
            if (v := resolve(record, table, ctx, report)) is not None:
                resolved.append(v)
    editions = group_editions(resolved, report, ctx.work_key)
    return VolumePlan(
        editions, plan_credits(editions, ctx.work_key, ctx.anthologies, report)
    )


# --- writing ------------------------------------------------------------------

RUN = "edition_run"
SERIES_MEMBER = "体現形_シリーズ"
CARRIER = "冊子"
# Values a copy may give differently from its edition's primary volume; the
# 体現形 keeps the primary's (design.md §3, "Twins").
_COPY_FIELDS = ("出版者", "amazon_url", "publisher_url", "release_date")


@dataclass(frozen=True)
class Ids:
    """Database ids of what earlier steps loaded in this run."""

    publishers: Mapping[str, int]  # Airtable 出版社 id -> 出版社.id
    series: Mapping[str, int]  # Airtable レーベル id -> シリーズ.id
    people: Mapping[str, int]  # Airtable 著者 id -> 個人.id
    works: Mapping[str, int]  # resolved work key -> 著作.id
    expressions: Mapping[tuple[str, str], int]  # (work key, language) -> 表現形.id
    # (表現形.id, edition_type) of every edition_run the 作品 step writes
    planned_runs: frozenset[tuple[int, str]] = frozenset()

    @classmethod
    def build(
        cls,
        conn: psycopg.Connection,
        all_records: Mapping[str, list[dict[str, Any]]],
        wp: works.WorkPlan,
    ) -> "Ids":
        """From the ledger, restricted to records this run loads (not skipped,
        not gone) and to rows that still exist."""

        def existing(table: str) -> set[int]:
            rows = conn.execute(f'SELECT id FROM "{table}"').fetchall()
            return {r[0] for r in rows}

        def loaded(source: str, target: str, current: set[str]) -> dict[str, int]:
            alive = existing(target)
            return {
                record: key["id"]
                for record, key in ledger.target_keys(conn, source, target).items()
                if record in current and key["id"] in alive
            }

        publisher_ids = labels.publisher_ids(conn, all_records[publishers.SOURCE])
        label_records = {
            d.source_record
            for d in labels.plan(all_records[labels.SOURCE], publisher_ids, Report())
        }
        people_records = {
            d.source_record
            for d in people.plan(all_records[people.SOURCE], set(), Report())
        }
        alive_works = existing(works.WORK)
        alive_expressions = existing(works.EXPRESSION)
        expressions = {
            k: v["id"]
            for k, v in works.expression_keys(conn, wp).items()
            if v["id"] in alive_expressions
        }
        return cls(
            publisher_ids,
            loaded(labels.SOURCE, labels.TARGET, label_records),
            loaded(people.SOURCE, people.TARGET, people_records),
            {k: i for k, i in works.work_ids(conn, wp).items() if i in alive_works},
            expressions,
            frozenset(
                (expressions[(r.work, r.language)], r.edition_type)
                for r in wp.runs
                if (r.work, r.language) in expressions
            ),
        )


# The constraint triggers that check a 体現形's 出版社 against its シリーズ.
_SERIES_CHECKS = '"体現形_出版社_検査", "体現形_シリーズ_検査"'

# The edition's tables from the top: what an unplaced edition does not write.
_BELOW_PLACE = (RUN, VOLUME, MANIFESTATION, SERIES_MEMBER, ITEM, COVER, CREDIT)


class Produced(NamedTuple):
    wanted: set[ledger.SourceRef]  # every row reference this run produced
    blocked: set[tuple[str, str, str]]  # (source table, record, target table)


@dataclass(frozen=True)
class _Placed:
    """An edition whose parents resolved: where its rows go."""

    edition: Edition
    expression: int  # 表現形.id
    publisher: int  # 出版社.id
    series: int  # シリーズ.id

    @property
    def primary(self) -> Volume:
        return self.edition.volumes[0]

    @property
    def run(self) -> tuple[int, str]:
        return (self.expression, self.primary.edition_type)

    @property
    def volume_key(self) -> tuple[int, str, str]:
        return (self.expression, self.primary.edition_type, self.primary.巻次)


def _by_record(desired: list[Desired]) -> list[Desired]:
    return sorted(desired, key=lambda d: (d.source_record, d.source_table, d.part))


def _unresolved(edition: Edition, report: Report, detail: str) -> None:
    for v in edition.volumes:
        report.add(Kind.UNRESOLVED, v.source_table, v.record_id, MANIFESTATION, detail)


def _place(editions: Sequence[Edition], ids: Ids, report: Report) -> list[_Placed]:
    placed = []
    for e in sorted(editions, key=lambda e: e.volumes[0].record_id):
        p = e.volumes[0]
        expression = ids.expressions.get((p.work_id, p.language))
        publisher = ids.publishers.get(p.publisher_id)
        series = ids.series.get(p.label_id)
        missing = [
            what
            for what, found in (
                (f"表現形 ({p.work_id}, {p.language})", expression),
                (f"出版社 {p.publisher_id}", publisher),
                (f"シリーズ of label {p.label_id}", series),
            )
            if found is None
        ]
        if expression is None or publisher is None or series is None:
            _unresolved(e, report, "not loaded: " + ", ".join(missing))
            continue
        placed.append(_Placed(e, expression, publisher, series))
    return placed


def _report_copies(edition: Edition, report: Report) -> None:
    """TWIN_DISAGREES for a copy giving a value other than the primary's.

    A copy that leaves a field empty agrees: nothing of it is lost."""
    primary = edition.volumes[0]
    for v in edition.volumes[1:]:
        differ = [
            f
            for f in _COPY_FIELDS
            if getattr(v, f) is not None and getattr(v, f) != getattr(primary, f)
        ]
        if differ:
            report.add(
                Kind.TWIN_DISAGREES,
                v.source_table,
                v.record_id,
                MANIFESTATION,
                f"copy of {primary.record_id}'s 体現形 gives other "
                f"{', '.join(differ)}; the 体現形 keeps {primary.record_id}'s",
                primary.record_id,
            )


def _run_rows(placed: Sequence[_Placed], ids: Ids) -> list[Desired]:
    """edition_run rows the 作品 step does not write (ruling R10): 既刊 is
    not managed here.

    The ledger part names the run's 表現形 and edition type,
    "run:<表現形 id>:<edition_type>", as the 作品 step's run parts do (ruling
    T7 I-a): the ledger never rewrites a primary key, so a record that moves to
    another 表現形 yields a new run, and the old one is reported no longer
    produced."""
    rows = []
    for x in placed:
        if x.run in ids.planned_runs:
            continue
        natural = {"表現形_id": x.expression, "edition_type": x.primary.edition_type}
        rows += [
            Desired(
                v.source_table,
                v.record_id,
                RUN,
                f"run:{x.expression}:{x.primary.edition_type}",
                natural,
                natural,
            )
            for v in x.edition.volumes
        ]
    return _by_record(rows)


def _volume_rows(placed: Sequence[_Placed]) -> list[Desired]:
    """The 巻 of each edition, from every copy. Editions sharing a 巻 (a
    特装版 and its 通常版) pass the same values: the title of the 通常版's
    primary, else of the lowest record id, without a 版表示 marker."""
    by_key: dict[tuple[int, str, str], list[_Placed]] = {}
    for x in placed:
        by_key.setdefault(x.volume_key, []).append(x)
    rows = []
    for (expression, edition_type, number), group in by_key.items():
        title_from = min(
            group, key=lambda x: (x.primary.版表示 != TSUJOBAN, x.primary.record_id)
        ).primary
        natural = {
            "表現形_id": expression,
            "edition_type": edition_type,
            "巻次": number,
        }
        values = natural | {"title": strip_版表示(title_from.title) or None}
        rows += [
            Desired(v.source_table, v.record_id, VOLUME, "", natural, values)
            for x in group
            for v in x.edition.volumes
        ]
    return _by_record(rows)


def _copy_numbers(
    conn: psycopg.Connection,
    placed: Sequence[tuple[_Placed, int]],
    adopted: Mapping[tuple[str, str], int] | None = None,
) -> dict[tuple[str, str], int]:
    """(source table, record id) -> copy_number, stable across runs.

    A record already loaded onto the same 体現形 keeps the number it was given
    (from the ledger's from_source, so an edit or deletion in Postgres does
    not free it). A new copy takes the next number above every number in use
    on that 体現形, in the edition's order. Copies are never renumbered. A copy
    in adopted (record -> number) takes over the discovered copy of that number
    (design D11)."""
    adopted = adopted or {}
    given = {
        (table, record): source
        for table, record, source in conn.execute(
            "SELECT s.source_table, s.source_record, t.from_source "
            "FROM ingest.load_source AS s "
            "INNER JOIN ingest.load_target AS t USING (target_table, target_key) "
            "WHERE s.target_table = %s AND s.part = '' "
            "AND s.source_table = ANY(%s)",
            (ITEM, [MANGA, BOOK]),
        ).fetchall()
    }
    ids = [m for _, m in placed]
    in_use: dict[int, set[int]] = {m: set() for m in ids}
    for m, number in conn.execute(
        'SELECT "体現形_id", copy_number FROM "個別資料" WHERE "体現形_id" = ANY(%s)',
        (ids,),
    ).fetchall():
        in_use[m].add(number)
    for source in given.values():
        if source.get("体現形_id") in in_use:
            in_use[source["体現形_id"]].add(source["copy_number"])
    numbers: dict[tuple[str, str], int] = {}
    for x, m in placed:
        taken: set[int] = set()
        fresh = []
        for v in x.edition.volumes:
            ref = (v.source_table, v.record_id)
            source = given.get(ref)
            if (
                source is not None
                and source.get("体現形_id") == m
                and source["copy_number"] not in taken
            ):
                numbers[ref] = source["copy_number"]
                taken.add(source["copy_number"])
            elif ref in adopted and adopted[ref] not in taken:
                numbers[ref] = adopted[ref]
                taken.add(adopted[ref])
            else:
                fresh.append(ref)
        for ref in fresh:
            numbers[ref] = max(in_use[m] | taken, default=0) + 1
            taken.add(numbers[ref])
    return numbers


def report_no_longer_produced(
    conn: psycopg.Connection,
    source_table: str,
    produced: "Produced",
    report: Report,
) -> None:
    """GONE for ledger rows of records this run loaded that it did not produce
    (a volume moved to another 体現形). The rows stay in Postgres; compare
    works.report_no_longer_produced. Rows blocked by a row above them (already
    reported) are not listed again, nor are the rows of a record that did not
    load (#129). Link tables are left out: load withdrew their dropped rows
    (airtable-coverage-check D8)."""
    rows = conn.execute(
        "SELECT source_record, target_table, part, target_key "
        "FROM ingest.load_source WHERE source_table = %s "
        "ORDER BY source_record, target_table, part",
        (source_table,),
    ).fetchall()
    for record, table, part, key in rows:
        if (
            (source_table, record) in report.loaded
            and table not in ledger.LINK_TABLES
            and (source_table, record, table, part) not in produced.wanted
            and (source_table, record, table) not in produced.blocked
        ):
            what = table + (f" part {part}" if part else "")
            report.add(
                Kind.GONE,
                source_table,
                record,
                target=f"{table} {json.dumps(key, ensure_ascii=False, sort_keys=True)}",
                detail=f"no longer produced: {what}; kept in Postgres",
            )


_ATTACHMENT_FIELD = {MANGA: "書影", BOOK: "cover"}


def _cover_rows(
    conn: psycopg.Connection,
    images: storage.Images,
    placed: Sequence[tuple[_Placed, int]],
    attachments: Mapping[tuple[str, str], list[dict[str, Any]]],
    report: Report,
) -> list[Desired]:
    """書影 rows: every copy's distinct attachments, uploaded as they are
    read (Airtable's URLs expire). Same bytes are one path and one row, with
    every copy that has them as a source. Only the edition primary's first
    attachment is the main cover when the 体現形 has no other main; is_main is
    written at insert only."""
    rows: list[Desired] = []
    for x, manifestation_id in placed:
        stored = {
            v.record_id: images.store(
                COVER,
                manifestation_id,
                attachments.get((v.source_table, v.record_id), []),
                report,
                v.source_table,
                v.record_id,
            )
            for v in x.edition.volumes
        }
        first = stored[x.primary.record_id]
        candidate = first[0].path if first else None
        other_main = conn.execute(
            'SELECT EXISTS (SELECT 1 FROM "書影" WHERE "体現形_id" = %s '
            "AND is_main AND image_path IS DISTINCT FROM %s)",
            (manifestation_id, candidate),
        ).fetchone()[0]
        main = storage.main_cover(candidate, other_main)
        for v in x.edition.volumes:
            for s in stored[v.record_id]:
                natural = {"image_path": s.path}
                rows.append(
                    Desired(
                        v.source_table,
                        v.record_id,
                        COVER,
                        storage.sha(s.path),
                        natural,
                        natural
                        | {
                            "体現形_id": manifestation_id,
                            "image_mime": s.mime,
                            "is_main": s.path == main,
                        },
                        # Never demoted or promoted: the owner picks the main
                        # cover (a second main would break 書影_one_main_idx).
                        frozenset({"is_main"}),
                    )
                )
    return _by_record(rows)


def _isbn(edition: Edition) -> str | None:
    """The edition's ISBN: one at most among its copies (group_editions)."""
    return next((v.isbn for v in edition.volumes if v.isbn is not None), None)


class _Discovered(NamedTuple):
    """A discovery-created 体現形 an edition adopts (design D11)."""

    id: int
    isbn: str


# Rows with no ingest.load_source row were not loaded: discovery created them
# (design D11, openspec/changes/discovery-workers).
_UNLOADED = (
    "NOT EXISTS (SELECT 1 FROM ingest.load_source AS s "
    "WHERE s.target_table = %s AND s.target_key = jsonb_build_object('id', {}.id))"
)
_SAME_EDITION = (
    'SELECT t.id, t.isbn FROM "体現形" AS t WHERE t."巻_id" = %s '
    'AND t."キャリア種別" = %s AND t."出版社_id" = %s AND t."版表示" = %s '
)


def _linked(conn: psycopg.Connection, target_table: str) -> dict[tuple[str, str], int]:
    """(source table, record) -> id of the target_table row it is loaded into."""
    return {
        (table, record): key["id"]
        for table in (MANGA, BOOK)
        for record, key in ledger.target_keys(conn, table, target_table).items()
    }


def _discovered_manifestations(
    conn: psycopg.Connection,
    placed: Sequence[tuple[_Placed, int]],
    report: Report | None = None,
) -> dict[Edition, _Discovered]:
    """Editions none of whose copies is loaded yet that adopt a
    discovery-created 体現形 (design D11): their 巻 holds exactly one such
    体現形 with the same キャリア種別, 出版社 and 版表示, and either the
    edition's ISBN equals its ISBN, or the edition has no ISBN and no 体現形
    has the edition's natural key with a NULL ISBN. A 体現形 is adopted by one
    edition at most. An edition with several candidates, or whose one candidate
    another edition took, adopts none; a non-failing DISCOVERY_REVIEW line says
    so (issue #125)."""
    linked = _linked(conn, MANIFESTATION)
    found: dict[Edition, _Discovered] = {}
    for x, volume_id in placed:
        if any((v.source_table, v.record_id) in linked for v in x.edition.volumes):
            continue
        number = _isbn(x.edition)
        args = (volume_id, CARRIER, x.publisher, x.primary.版表示)
        if (
            number is None
            and conn.execute(_SAME_EDITION + "AND t.isbn IS NULL", args).fetchone()
        ):
            continue  # the natural key names a row: existing rules adopt it
        candidates = conn.execute(
            _SAME_EDITION
            + "AND t.isbn IS NOT NULL AND (%s::text IS NULL OR t.isbn = %s) AND "
            + _UNLOADED.format("t")
            + " ORDER BY t.id",
            (*args, number, number, MANIFESTATION),
        ).fetchall()
        why = None
        if len(candidates) == 1:
            candidate = _Discovered(*candidates[0])
            if candidate not in found.values():
                found[x.edition] = candidate
            else:
                why = (
                    f"the discovery-created 体現形 {candidate.id} was adopted by "
                    "another edition"
                )
        elif len(candidates) > 1:
            ids = ", ".join(str(c[0]) for c in candidates)
            why = f"{len(candidates)} discovery-created 体現形 match ({ids})"
        if why is not None and report is not None:
            p = x.primary
            report.add(
                Kind.DISCOVERY_REVIEW,
                p.source_table,
                p.record_id,
                f"{VOLUME} {json.dumps({'id': volume_id})}",
                f"{why}; none adopted, the record gets its own 体現形",
            )
    return found


def _fill_discovered(
    conn: psycopg.Connection,
    placed: Sequence[tuple[_Placed, int]],
    adopted: Mapping[Edition, _Discovered],
) -> None:
    """Give an adopted 体現形 the edition primary's values for the columns
    discovery left NULL; its own values (and its ISBN) are kept."""
    for x, _ in placed:
        if (found := adopted.get(x.edition)) is None:
            continue
        p = x.primary
        conn.execute(
            'UPDATE "体現形" SET "出版者" = coalesce("出版者", %s), '
            "amazon_url = coalesce(amazon_url, %s), "
            "publisher_url = coalesce(publisher_url, %s), "
            "release_date = coalesce(release_date, %s) WHERE id = %s",
            (p.出版者, p.amazon_url, p.publisher_url, p.release_date, found.id),
        )


def _discovered_copies(
    conn: psycopg.Connection, placed: Sequence[tuple[_Placed, int]]
) -> dict[tuple[str, str], int]:
    """(source table, record) -> copy_number of the discovery-created
    `pending` 個別資料 its copy takes over (design D11): the edition's first
    copy not yet loaded, when its 体現形 has exactly one such 個別資料."""
    linked = _linked(conn, ITEM)
    found: dict[tuple[str, str], int] = {}
    for x, manifestation_id in placed:
        ref = next(
            (
                (v.source_table, v.record_id)
                for v in x.edition.volumes
                if (v.source_table, v.record_id) not in linked
            ),
            None,
        )
        if ref is None:
            continue
        copies = conn.execute(
            'SELECT i.copy_number FROM "個別資料" AS i WHERE i."体現形_id" = %s '
            "AND i.status = 'pending' AND " + _UNLOADED.format("i"),
            (manifestation_id, ITEM),
        ).fetchall()
        if len(copies) == 1:
            found[ref] = copies[0][0]
    return found


def _report_adopted(
    x: _Placed,
    found: _Discovered,
    copies: Mapping[tuple[str, str], int],
    report: Report,
) -> None:
    """ADOPTED_DISCOVERED for the edition's primary record."""
    p = x.primary
    copy = next(
        (
            (v, copies[(v.source_table, v.record_id)])
            for v in x.edition.volumes
            if (v.source_table, v.record_id) in copies
        ),
        None,
    )
    detail = f"adopted the discovered 体現形, ISBN {found.isbn} kept; " + (
        f"its pending copy {copy[1]} takes {copy[0].record_id}'s status "
        f"{copy[0].status}"
        if copy is not None
        else "no pending copy to take over: a new copy added"
    )
    report.add(
        Kind.ADOPTED_DISCOVERED,
        p.source_table,
        p.record_id,
        f"{MANIFESTATION} {json.dumps({'id': found.id})}",
        detail,
    )


def _report_copy_taken(
    v: Volume, manifestation_id: int, number: int, report: Report
) -> None:
    """ADOPTED_DISCOVERED for a copy that took over a ledger-less pending
    個別資料 on a 体現形 that was not itself adopted (design D11)."""
    report.add(
        Kind.ADOPTED_DISCOVERED,
        v.source_table,
        v.record_id,
        f"{ITEM} "
        + json.dumps(
            {"体現形_id": manifestation_id, "copy_number": number},
            ensure_ascii=False,
        ),
        f"took over the pending copy {number} of {MANIFESTATION} "
        f"{manifestation_id}, which now takes {v.record_id}'s status {v.status}",
    )


def _sole_isbn_of_edition(
    conn: psycopg.Connection,
    volume_id: int,
    x: _Placed,
    given: set[str],
) -> str | None:
    """The ISBN a 体現形 of this edition's (巻, キャリア種別, 出版社, 版表示) now
    carries, when exactly one row matches and none of them has a NULL ISBN: an
    ISBN set after the load (load:isbn, or by hand) must not make a new copy
    of the volume insert a parallel 体現形 (issue #126). An ISBN another
    edition of this run gives, or a discovered 体現形 it adopts, is that
    edition's.

    The row's ledger links are not consulted: another live record linked to it
    is a twin (same 巻, 出版社 row and 版表示, as when two 出版社 records share
    a 会社名) and shares the row, as ledger._adopt does for any natural key; a
    record gone from Airtable leaves its row kept, for the replacement to take.
    """
    matches = conn.execute(
        _SAME_EDITION, (volume_id, CARRIER, x.publisher, x.primary.版表示)
    ).fetchall()
    if len(matches) != 1 or matches[0][1] is None or matches[0][1] in given:
        return None
    return matches[0][1]


def _manifestation_rows(
    conn: psycopg.Connection,
    placed: Sequence[tuple[_Placed, int]],
    report: Report,
    adopted: Mapping[Edition, _Discovered] | None = None,
) -> list[Desired]:
    """One 体現形 per edition, with its primary volume's values; every copy
    is a source of it, so the primary may change without a GONE row. An ISBN
    already on
    another 体現形 (UNIQUE), or claimed by an earlier record of this run, is
    reported ISBN_CONFLICT and left off.

    An edition without an ISBN looks its 体現形 up by the ISBN of the
    discovered 体現形 it adopts (adopted), or of the 体現形 a copy of it is
    already loaded into (set since by discovery or the NDL lookup), so the
    row is found, not duplicated; its value stays NULL, which never clears
    an ISBN (design D11)."""
    adopted = adopted or {}
    linked = _linked(conn, MANIFESTATION)
    held_isbn = dict(
        conn.execute(
            'SELECT id, isbn FROM "体現形" WHERE id = ANY(%s) AND isbn IS NOT NULL',
            (sorted(set(linked.values())),),
        ).fetchall()
    )
    rows = []
    given = {n for x, _ in placed if (n := _isbn(x.edition)) is not None}
    # A discovered 体現形 another edition adopts is that edition's: the #126
    # fallback must not reach it too, or two editions would take over its one
    # pending copy (issue #125's review line says the record gets its own).
    given |= {found.isbn for found in adopted.values()}
    for x, volume_id in placed:
        p = x.primary
        number = _isbn(x.edition)
        lookup = number
        if number is None:
            found = adopted.get(x.edition)
            lookup = (
                found.isbn
                if found is not None
                else next(
                    (
                        held_isbn[m]
                        for v in x.edition.volumes
                        if (m := linked.get((v.source_table, v.record_id))) in held_isbn
                    ),
                    None,
                )
            )
            if lookup is None:
                lookup = _sole_isbn_of_edition(conn, volume_id, x, given)
        natural = {
            "巻_id": volume_id,
            "キャリア種別": CARRIER,
            "出版社_id": x.publisher,
            "版表示": p.版表示,
            "isbn": lookup,
        }
        values = natural | {
            "isbn": number,
            "出版者": p.出版者,
            "amazon_url": p.amazon_url,
            "publisher_url": p.publisher_url,
            "release_date": p.release_date,
        }
        rows += [
            Desired(v.source_table, v.record_id, MANIFESTATION, "", natural, values)
            for v in x.edition.volumes
        ]
    rows = _by_record(rows)

    # Only an ISBN the record gives is checked: one it is looked up by is
    # already on the row it names.
    isbns = sorted({d.values["isbn"] for d in rows if d.values["isbn"]})
    held = {
        isbn: (row_id, natural)
        for isbn, row_id, natural in conn.execute(
            "SELECT isbn, id, jsonb_build_object('巻_id', \"巻_id\", "
            "'キャリア種別', \"キャリア種別\", '出版社_id', \"出版社_id\", "
            "'版表示', \"版表示\", 'isbn', isbn) "
            'FROM "体現形" WHERE isbn = ANY(%s)',
            (isbns,),
        ).fetchall()
    }
    claimed: dict[str, dict[str, Any]] = {}
    result = []
    for d in rows:
        number = d.values["isbn"]
        conflict = None
        if number is not None:
            if number in claimed and claimed[number] != d.natural:
                conflict = "another record of this run"
            elif number in held:
                row_id, natural = held[number]
                mine = linked.get((d.source_table, d.source_record))
                if row_id != mine and natural != ledger.to_json(d.natural):
                    conflict = f"体現形 {row_id}"
        if conflict is not None:
            report.add(
                Kind.ISBN_CONFLICT,
                d.source_table,
                d.source_record,
                MANIFESTATION,
                f"ISBN {number} is already on {conflict}; loaded without it",
            )
            natural = d.natural | {"isbn": None}
            d = Desired(
                d.source_table,
                d.source_record,
                MANIFESTATION,
                d.part,
                natural,
                d.values | {"isbn": None},
            )
        elif number is not None:
            claimed.setdefault(number, d.natural)
        result.append(d)
    return result


def _credit_rows(
    credits: Sequence[Credit],
    ids: Ids,
    manifestations: Mapping[tuple[str, str], int],
    report: Report,
) -> tuple[list[Desired], set[tuple[str, str]]]:
    """関連 rows, each source with part "<著者 id>:<role>", and the held
    sources: every (source table, record id) of a credit whose 個人 or 著作
    did not load. The credit is reported UNRESOLVED once, on its first
    source, but each of its sources is a ledger source of the row, so each
    is held out of withdraw (final review M1).

    manifestations: (source table, record id) of an edition's primary ->
    体現形.id, for the editions whose 体現形 was written. A 体現形 credit of
    any other edition gets no row and no report line: the block above it was
    reported, and CREDIT is in _BELOW_PLACE, so it is not withdrawn."""
    rows = []
    held: set[tuple[str, str]] = set()
    for c in credits:
        manifestation = None
        if c.edition is not None:
            manifestation = manifestations.get(c.edition)
            if manifestation is None:
                continue
        person = ids.people.get(c.creator)
        work = ids.works.get(c.work)
        if person is None or work is None:
            missing = "個人" if person is None else "著作"
            report.add(
                Kind.UNRESOLVED,
                c.source_table,
                c.record_id,
                CREDIT,
                f"{c.role} 著者 {c.creator} on {c.work}: {missing} not loaded",
            )
            held.update(c.sources or ((c.source_table, c.record_id),))
            continue
        natural = {
            "個人_id": person,
            "関連指示子": c.role,
            "著作_id": work if manifestation is None else None,
            "表現形_id": None,
            "体現形_id": manifestation,
        }
        rows += [
            Desired(
                table,
                record,
                CREDIT,
                f"{c.creator}:{c.role}",
                natural,
                natural,
                clearable=CREDIT_TARGETS,
            )
            for table, record in c.sources or ((c.source_table, c.record_id),)
        ]
    return _by_record(rows), held


def _withdraw_links(
    conn: psycopg.Connection,
    table: str,
    desired: Sequence[Desired],
    blocked: set[tuple[str, str, str]],
    report: Report,
    part_loads: Callable[[str], bool] = lambda part: True,
    held: Set[tuple[str, str]] = frozenset(),
) -> None:
    """Withdraw the table's links (体現形_シリーズ, 関連) that copies loaded in
    this run no longer give: deleted and reported LINK_REMOVED (D8, #61).

    A link stays when its copy did not load, a row above it was blocked, the
    copy has a failing item on the table (flagged), the copy is held (a
    source of a credit whose 個人 or 著作 did not load: _credit_rows reports
    it UNRESOLVED on the first source only, so flagged alone would miss the
    others), or the record its part names (a credit's 著者: part_loads) did
    not load."""
    for source_table in (MANGA, BOOK):
        flagged = report.flagged(source_table, table)
        ledger.withdraw(
            conn,
            source_table,
            table,
            lambda record, part, source_table=source_table, flagged=flagged: (
                (source_table, record) in report.loaded
                and (source_table, record, table) not in blocked
                and record not in flagged
                and (source_table, record) not in held
                and part_loads(part)
            ),
            {
                (d.source_record, d.part)
                for d in desired
                if d.source_table == source_table
            },
            report,
        )


def load(
    conn: psycopg.Connection,
    editions: list[Edition],
    ids: Ids,
    report: Report,
    credits: Sequence[Credit] = (),
    images: storage.Images | None = None,
    attachments: Mapping[tuple[str, str], list[dict[str, Any]]] | None = None,
) -> "Produced":
    """Write the planned editions and credits, in stages through ledger.apply:
    edition_run (gaps only) -> 巻 -> 体現形 -> 体現形_シリーズ -> 個別資料 ->
    関連 (on the 著作, or on a 体現形 written above). Every copy of an edition is a source of its run, 巻, 体現形 and
    membership (identical values), so a change of primary moves nothing. A
    row the ledger does not return (deleted in Postgres, reported
    KEPT_DELETED) stops the rows below it.

    Returns the ledger references of every row this run produced, and the
    (source table, record, target table) it could not write because a row
    above was blocked (UNRESOLVED or KEPT_DELETED), for
    report_no_longer_produced.

    With images, each copy's attachments (attachments: (source table, record)
    -> Airtable attachment list) become 書影 rows. Without, cover rows are
    left alone and not reported as no longer produced."""
    placed = _place(editions, ids, report)
    for x in placed:
        _report_copies(x.edition, report)

    runs_wanted = _run_rows(placed, ids)
    ledger.apply(conn, runs_wanted, report)
    runs = {
        (r[0], r[1])
        for r in conn.execute(
            'SELECT "表現形_id", edition_type::text FROM edition_run'
        ).fetchall()
    }
    blocked: set[tuple[str, str, str]] = set()

    def block(edition: Edition, below: Sequence[str]) -> None:
        blocked.update(
            (v.source_table, v.record_id, t) for v in edition.volumes for t in below
        )

    placed_editions = {x.edition for x in placed}
    for e in editions:
        if e not in placed_editions:
            block(e, _BELOW_PLACE)
    with_run = []
    for x in placed:
        if x.run in runs:
            with_run.append(x)
        else:
            _unresolved(x.edition, report, f"edition_run {x.run} does not exist")
            block(x.edition, _BELOW_PLACE[1:])

    volume_rows = _volume_rows(with_run)
    keys = ledger.apply(conn, volume_rows, report)

    def key(v: Volume, table: str, part: str = "") -> int | None:
        found = keys.get((v.source_table, v.record_id, table, part))
        return None if found is None else found["id"]

    with_volume = []
    for x in with_run:
        if (volume_id := key(x.primary, VOLUME)) is not None:
            with_volume.append((x, volume_id))
        else:
            block(x.edition, _BELOW_PLACE[2:])
    adopted = _discovered_manifestations(conn, with_volume, report)
    manifestation_rows = _manifestation_rows(conn, with_volume, report, adopted)
    _fill_discovered(conn, with_volume, adopted)
    # A record moved to another publisher's label changes its 体現形's 出版社
    # before its シリーズ membership follows: check the pair once both are
    # written (the triggers are DEFERRABLE).
    conn.execute(f"SET CONSTRAINTS {_SERIES_CHECKS} DEFERRED")
    keys = ledger.apply(conn, manifestation_rows, report)
    with_manifestation = []
    for x, _ in with_volume:
        if (manifestation_id := key(x.primary, MANIFESTATION)) is not None:
            with_manifestation.append((x, manifestation_id))
        else:
            block(x.edition, _BELOW_PLACE[3:])

    copies = _discovered_copies(conn, with_manifestation)
    numbers = _copy_numbers(conn, with_manifestation, copies)
    members, items = [], []
    for x, manifestation_id in with_manifestation:
        reported = (found := adopted.get(x.edition)) is not None and found.id == (
            manifestation_id
        )
        if reported:
            _report_adopted(x, found, copies, report)
        natural = {"体現形_id": manifestation_id}
        members += [
            Desired(
                v.source_table,
                v.record_id,
                SERIES_MEMBER,
                "",
                natural,
                natural | {"シリーズ_id": x.series},
            )
            for v in x.edition.volumes
        ]
        for v in x.edition.volumes:
            number = numbers[(v.source_table, v.record_id)]
            if copies.get((v.source_table, v.record_id)) == number:
                if not reported:  # else the 体現形's adoption line names it
                    _report_copy_taken(v, manifestation_id, number, report)
                # The ledger adopts the row and writes nothing: the record's
                # values overwrite the discovered copy's first (design D11).
                conn.execute(
                    'UPDATE "個別資料" SET status = %s, read_status = %s, '
                    'purchase_date = %s WHERE "体現形_id" = %s AND copy_number = %s',
                    (
                        v.status,
                        v.read_status,
                        v.purchase_date,
                        manifestation_id,
                        number,
                    ),
                )
            natural = {
                "体現形_id": manifestation_id,
                "同人誌_id": None,
                "copy_number": number,
            }
            items.append(
                Desired(
                    v.source_table,
                    v.record_id,
                    ITEM,
                    "",
                    natural,
                    natural
                    | {
                        "status": v.status,
                        "read_status": v.read_status,
                        "purchase_date": v.purchase_date,
                    },
                )
            )
    manifestations = {
        (x.primary.source_table, x.primary.record_id): manifestation_id
        for x, manifestation_id in with_manifestation
    }
    credit_rows, held = _credit_rows(credits, ids, manifestations, report)
    stages = [runs_wanted, volume_rows, manifestation_rows, members, items]
    _withdraw_links(conn, SERIES_MEMBER, members, blocked, report)
    ledger.apply(conn, _by_record(members), report)
    conn.execute(f"SET CONSTRAINTS {_SERIES_CHECKS} IMMEDIATE")
    ledger.apply(conn, _by_record(items), report)
    _withdraw_links(
        conn,
        CREDIT,
        credit_rows,
        blocked,
        report,
        lambda part: part.rsplit(":", 1)[0] in ids.people,
        held,
    )
    ledger.apply(conn, credit_rows, report)
    if images is None:
        for e in editions:
            block(e, [COVER])
    else:
        cover_rows = _cover_rows(
            conn, images, with_manifestation, attachments or {}, report
        )
        ledger.apply(conn, cover_rows, report)
        stages.append(cover_rows)
    wanted = {
        (d.source_table, d.source_record, d.target_table, d.part)
        for stage in [*stages, credit_rows]
        for d in stage
    }
    return Produced(wanted, blocked)


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: Report,
    images: storage.Images | None = None,
) -> None:
    """Steps 紙単行本 and 書籍 together (ruling R11): plan both tables, write,
    then report records gone from either."""
    # works.plan's own items were reported by the 作品 step.
    wp = works.current_plan(conn, all_records)
    ctx = Lookups.build(all_records, wp.work_key, frozenset(wp.anthologies))
    vp = plan(all_records, ctx, report)
    attachments = {
        (table, r["id"]): r["fields"].get(_ATTACHMENT_FIELD[table]) or []
        for table in (MANGA, BOOK)
        for r in all_records[table]
    }
    produced = load(
        conn,
        vp.editions,
        Ids.build(conn, all_records, wp),
        report,
        vp.credits,
        images,
        attachments,
    )
    for table in (MANGA, BOOK):
        present = {r["id"] for r in all_records[table]}
        ledger.report_gone(conn, table, present, report)
        report_no_longer_produced(conn, table, produced, report)
