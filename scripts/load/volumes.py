"""Steps 紙単行本 and 書籍, planning half: records -> Volumes -> Editions.

Pure: no database, no environment. Task 10 writes the plan (巻, 体現形,
個別資料, 関連); Task 11 adds covers.

Rules (spec ingestion/airtable-loaders; design.md §3):

- A record loads under its one 作品 and one レーベル (紙単行本) or インプリント
  (書籍). None, or more than one, is SKIPPED, as is a label linking other than
  one 出版社 or whose 出版社 country has no language ("no language for
  country fr"). A 作品 the 作品 step did not plan is UNRESOLVED.
- Language: the label's 出版社 country through config.LANGUAGE_FOR_COUNTRY.
- 巻次: 紙単行本 巻次 / 書籍 巻数 without a trailing ".0"; none is "1".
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
- Credits: 紙単行本 著者 -> `unknown` on the 著作, reported UNKNOWN_CREDIT once
  per 著作 and 個人; 書籍 作家 -> 著者 on the 著作, 挿絵画家 -> 挿絵者 on the
  volume's 表現形.

Volume.work_id is a key of WorkPlan.work_key (controller ruling R9): the 作品
id, or the novel key. Editions and credits group by the resolved 著作,
work_key[work_id], so records of a joining edition 作品 and of its original
meet.
"""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import config
import isbn as isbn_mod
import works
from report import Kind, Report

MANGA = "紙単行本"
BOOK = "書籍"
VOLUME = "巻"
MANIFESTATION = "体現形"
ITEM = "個別資料"
CREDIT = "関連"
TSUJOBAN = "通常版"
UNKNOWN_ROLE = "unknown"
BOOK_ROLES = (("作家", "著者"), ("挿絵画家", "挿絵者"))
EXPRESSION_ROLES = frozenset({"挿絵者"})

_LABEL_FIELD = {MANGA: "レーベル", BOOK: "インプリント"}
_NUMBER_FIELD = {MANGA: "巻次", BOOK: "巻数"}
_MARKERS = "特装版|限定版|特別版|豪華版"
# On NFKC text, where full-width parentheses and spaces are ASCII: a marker in
# parentheses anywhere, or trailing the title after optional spaces.
_SPECIAL = re.compile(
    rf"\s*[(][^()]*?(?P<edition>{_MARKERS})\s*[)]|\s*(?P<trailing>{_MARKERS})\s*$"
)
_EDITION_WORD = re.compile(r"\bEdition\b", re.IGNORECASE)


def _nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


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


@dataclass(frozen=True)
class Edition:
    """One future 体現形: its copies, primary first."""

    volumes: tuple[Volume, ...]


@dataclass(frozen=True)
class Credit:
    """One 関連 row: on the 著作 (language None) or a 表現形."""

    work: str  # resolved 著作 work key (a value of WorkPlan.work_key)
    language: str | None
    creator: str  # Airtable 著者 id
    role: str  # 関連指示子
    source_table: str  # the first volume giving it
    record_id: str


@dataclass(frozen=True)
class VolumePlan:
    editions: list[Edition] = field(default_factory=list)
    credits: list[Credit] = field(default_factory=list)


@dataclass(frozen=True)
class LabelRef:
    publisher_id: str | None  # None when the label links other than one 出版社
    country: str | None  # territory, or the raw Airtable Country if unmapped
    name: str  # imprint name, else spine text


@dataclass(frozen=True)
class Lookups:
    labels: Mapping[str, LabelRef]
    work_titles: Mapping[str, str]  # 作品 id -> 原題
    has_manga: frozenset[str]  # 作品 ids with 紙単行本
    work_key: Mapping[str, str]  # WorkPlan.work_key
    twins: Mapping[tuple[str, str, str, str], tuple[str, ...]]
    # (source table, 作品 id, 巻次, label id) -> record ids, sorted

    @classmethod
    def build(
        cls,
        all_records: Mapping[str, list[dict[str, Any]]],
        work_key: Mapping[str, str],
    ) -> "Lookups":
        """From the Airtable records (出版社, レーベル, 作品, 紙単行本, 書籍) and
        the 作品 step's plan (works.current_plan(...).work_key)."""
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
                names[record["id"]].name,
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
        )


def format_巻次(n: float | int | None) -> str:
    """3.0 -> "3", 8.5 -> "8.5", None (a single-volume work) -> "1"."""
    if n is None:
        return "1"
    value = float(n)
    return str(int(value)) if value.is_integer() else str(value)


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
        title, work_title, language, label.name, source_table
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
                    f"same 作品/巻次/label as {', '.join(others)} with a "
                    "different title; none of them loads",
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
    editions: Sequence[Edition], work_key: Mapping[str, str], report: Report
) -> list[Credit]:
    """One Credit per (著作, 表現形 language or None, 個人, role), from the
    volumes that load; UNKNOWN_CREDIT once per 著作 and 個人."""
    credits: dict[tuple[str, str | None, str, str], Credit] = {}
    vols = sorted((v for e in editions for v in e.volumes), key=lambda v: v.record_id)
    for v in vols:
        work = work_key[v.work_id]
        for creator, role in v.creators:
            language = v.language if role in EXPRESSION_ROLES else None
            key = (work, language, creator, role)
            if key in credits:
                continue
            credits[key] = Credit(
                work, language, creator, role, v.source_table, v.record_id
            )
            if role == UNKNOWN_ROLE:
                report.add(
                    Kind.UNKNOWN_CREDIT,
                    v.source_table,
                    v.record_id,
                    CREDIT,
                    f"著者 {creator} on 著作 {work}: no role in Airtable, "
                    "loaded as unknown",
                )
    return list(credits.values())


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
    return VolumePlan(editions, plan_credits(editions, ctx.work_key, report))
