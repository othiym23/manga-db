"""The 雑誌 and 号 step: magazines and their issues (change shop-magazines, D12).

A 雑誌 record becomes a 著作 with one 表現形, a magazine_details row, its
demographic as an owner's 付与 and, when its issues' codes agree, a
著作_雑誌コード row. A 号 record becomes a 巻 of edition_type 雑誌, one 冊子
体現形 and one 個別資料 (ADR-001 §14, §16). The 巻次 is the issue's 順序表示
(NCR2018 #2.4.0.1), read from Airtable's free-text `volume number`.

``plan`` is pure: it decides every row and every report line from the records
alone, including the checks a 491 code must pass before it is stored. ``load``
resolves ids and writes through the ledger. No step here makes an NDL request.
"""

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any, NamedTuple

import psycopg

import access_points
import config
import isbn as isbn_mod
import ledger
import magazine_codes
import publishers
from ledger import Desired
from report import Kind, Report

MAGAZINE = "雑誌"
ISSUE = "号"
WORK = "著作"
EXPRESSION = "表現形"
DETAILS = "magazine_details"
CODE = "著作_雑誌コード"
TERM = "付与"
RUN = "edition_run"
VOLUME = "巻"
MANIFESTATION = "体現形"
ITEM = "個別資料"
AP = "典拠形アクセス・ポイント"
EDITION = "雑誌"
CARRIER = "冊子"
TSUJOBAN = "通常版"
LANGUAGE_NAMES = {"ja": "日本語", "en": "英語"}
AMAZON = "https://www.amazon.co.jp/dp/"

MOVES = "同人誌: moves to 同人誌 in #305"
UNREAD = "volume number not read: enter the year and month (2026-04) or the number (613)"  # fmt: skip
AS_TYPED = "volume number kept as typed: neither a year and month nor a number"


def _nfkc(text: str | None) -> str:
    return unicodedata.normalize("NFKC", text or "").strip()


def _date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


# --- the volume number --------------------------------------------------------


class VolumeNumber(NamedTuple):
    """The 巻次 a `volume number` gives, and its year and month when dated."""

    巻次: str
    year: int | None
    month: int | None


_YEAR_MONTH = (
    re.compile(r"(\d{4})\s*[-./]\s*(\d{1,2})"),
    re.compile(r"(\d{4})年\s*(\d{1,2})月号?"),
)
_SHORT_YEAR = re.compile(r"(\d{2})\.(\d{1,2})")
_NUMBER = re.compile(r"(?:第|no\.?|#)?\s*(\d+)\s*号?", re.IGNORECASE)


def _dated(year: int, month: int) -> VolumeNumber | None:
    if not 1 <= month <= 12:
        return None
    return VolumeNumber(magazine_codes.designation(year, month), year, month)


def parse_volume_number(text: str, near: date | None = None) -> VolumeNumber | None:
    """The 巻次 of an issue from Airtable's `volume number`, or None.

    After NFKC and trimming: a year and month (``2026-04``, ``2026.4``,
    ``2026/04``, ``2026年4月``, ``2026年4月号``, and ``25.10`` as 2025) give the
    fixed 年月次 form ``2026年4月号``; a number (``613``, ``613号``,
    ``第613号``, ``No.613``, ``#613``) gives ``613号``. A two-digit year is
    read as a year only when its month is within twelve months of ``near``
    (the issue's own date): リスアニ！'s ``50.5`` is no 2050年5月号, and with
    no date it is not read at all.
    """
    t = _nfkc(text)
    for pattern in _YEAR_MONTH:
        if m := pattern.fullmatch(t):
            return _dated(int(m[1]), int(m[2]))
    if m := _SHORT_YEAR.fullmatch(t):
        year = 2000 + int(m[1])
        months = (year - near.year) * 12 + int(m[2]) - near.month if near else None
        if months is None or abs(months) > 12:
            return None
        return _dated(year, int(m[2]))
    if (m := _NUMBER.fullmatch(t)) and int(m[1]) > 0:
        return VolumeNumber(f"{int(m[1])}号", None, None)
    return None


# --- the barcode field ---------------------------------------------------------


class Codes(NamedTuple):
    """What a 号's `ISBN / ASIN` holds: at most one of these is set."""

    jan: str | None = None  # a 13-digit 491 code, not yet checked
    isbn: str | None = None
    asin: str | None = None
    other: str | None = None  # a 458 JAN, a 192 code, a typo: not stored


_ASIN = re.compile(r"B0[0-9A-Z]{8}")


def read_codes(value: Any) -> Codes:
    text = value.get("text") if isinstance(value, dict) else value
    t = _nfkc(text if isinstance(text, str) else None).upper()
    if not t:
        return Codes()
    if _ASIN.fullmatch(t):
        return Codes(asin=t)
    digits = re.sub(r"[^0-9X]", "", t)
    if len(digits) == 13 and digits.startswith("491"):
        return Codes(jan=digits)
    if (number := isbn_mod.normalize(digits)) and number.startswith(("978", "979")):
        return Codes(isbn=number)
    return Codes(other=t)


# --- the plan --------------------------------------------------------------------


@dataclass(frozen=True)
class Magazine:
    record: str
    title: str
    language: str
    publisher: int  # 出版社.id: its issues' 体現形 are this 出版社's
    schedule: str | None
    notes: str | None
    terms: tuple[tuple[str, str], ...]  # (vocabulary role, label)
    code: str | None = None  # 雑誌コード, when its issues' codes agree


@dataclass(frozen=True)
class Issue:
    record: str
    magazine: str  # the 雑誌 record
    巻次: str
    title: str | None
    publication_date: str | None
    release_date: str | None  # Airtable's sale date
    notes: str | None
    status: str
    isbn: str | None
    jan: str | None  # 書籍JANコード, when it passed every check
    amazon_url: str | None
    copy_number: int = 1


@dataclass
class Plan:
    magazines: list[Magazine]
    issues: list[Issue]


def _magazines(
    records: list[dict[str, Any]],
    countries: Mapping[str, str | None],
    publisher_ids: Mapping[str, int],
    report: Report,
) -> tuple[dict[str, Magazine], set[str]]:
    """The loadable magazines by record id, and the ガレット record ids."""
    doujinshi = {_nfkc(n).casefold() for n in config.DOUJINSHI_MAGAZINES}
    held: set[str] = set()
    result: dict[str, Magazine] = {}
    for r in records:
        rid, f = r["id"], r["fields"]
        name = (f.get("雑誌名") or "").strip()
        if _nfkc(name).casefold() in doujinshi:
            held.add(rid)
            report.add(Kind.AWAITING_DOUJINSHI, MAGAZINE, rid, detail=MOVES)
            continue
        if not name:
            report.add(Kind.SKIPPED, MAGAZINE, rid, detail="no 雑誌名")
            continue
        links = f.get("publisher") or []
        if not links or links[0] not in publisher_ids:
            report.add(
                Kind.UNRESOLVED,
                MAGAZINE,
                rid,
                target=WORK,
                detail="its 出版社 is not loaded" if links else "no publisher link",
            )
            continue
        territory = config.COUNTRY_MAP.get(countries.get(links[0]) or "")
        language = "en" if config.LANGUAGE_FOR_COUNTRY.get(territory) == "en" else "ja"
        terms: tuple[tuple[str, str], ...] = ()
        if demographic := f.get("demographic"):
            if demographic not in config.MAGAZINE_DEMOGRAPHICS:
                report.add(
                    Kind.UNRESOLVED,
                    MAGAZINE,
                    rid,
                    target=TERM,
                    detail=f"demographic {demographic!r} maps to no term",
                )
            elif term := config.MAGAZINE_DEMOGRAPHICS[demographic]:
                terms = (term,)
        if f.get("Romanized name"):
            report.add(Kind.SUMMARY, MAGAZINE, rid, detail="Romanized name not loaded")
        result[rid] = Magazine(
            rid,
            name,
            language,
            publisher_ids[links[0]],
            f.get("schedule"),
            f.get("Notes"),
            terms,
        )
    return result, held


class _Draft(NamedTuple):
    record: str
    fields: dict[str, Any]
    magazine: str
    number: VolumeNumber
    codes: Codes


def _drafts(
    records: list[dict[str, Any]],
    magazines: Mapping[str, Magazine],
    held: set[str],
    report: Report,
) -> list[_Draft]:
    """The 号 that load, before their codes are checked."""
    result = []
    for r in records:
        rid, f = r["id"], r["fields"]
        links = f.get("periodical") or []
        if any(link in held for link in links):
            report.add(Kind.AWAITING_DOUJINSHI, ISSUE, rid, detail=MOVES)
            continue
        if len(links) != 1 or links[0] not in magazines:
            detail = (
                "no 雑誌 link"
                if not links
                else "links several 雑誌"
                if len(links) > 1
                else "its 雑誌 is not loaded"
            )
            report.add(Kind.SKIPPED, ISSUE, rid, detail=detail)
            continue
        if f.get("format") == "digital":
            report.add(
                Kind.DIGITAL_NOT_LOADED, ISSUE, rid, detail="digital: not loaded (#298)"
            )
            continue
        status = f.get("status")
        if not status or status not in config.ITEM_STATUSES:
            detail = (
                f"status {status!r} is not an item status" if status else "no status"
            )
            report.add(Kind.SKIPPED, ISSUE, rid, detail=detail)
            continue
        raw = f.get("volume number") or ""
        near = _date(f.get("publication date")) or _date(f.get("sale date"))
        number = parse_volume_number(raw, near)
        codes = read_codes(f.get("ISBN / ASIN"))
        if number is None and codes.jan is None and raw.strip():
            # No 491 code to check the number against: the 巻次 is the number
            # as typed, trimmed, as a shop add's typed 巻次 is (#394; owner,
            # 2026-12-21). A near-date reading above still wins.
            number = VolumeNumber(raw.strip(), None, None)
            report.add(
                Kind.ISSUE_NUMBER_AS_TYPED,
                ISSUE,
                rid,
                detail=f"{AS_TYPED}; it is {number.巻次!r}",
            )
        if number is None:
            report.add(Kind.SKIPPED, ISSUE, rid, detail=f"{UNREAD}; it is {raw!r}")
            continue
        if f.get("format") == "both":
            report.add(
                Kind.DIGITAL_NOT_LOADED,
                ISSUE,
                rid,
                detail="the digital half is not loaded (#298)",
            )
        if codes.other is not None:
            report.add(Kind.JAN_NOT_STORED, ISSUE, rid, detail=codes.other)
        for name in ("purchases", "stories"):
            if n := len(f.get(name) or []):
                report.add(
                    Kind.SUMMARY, ISSUE, rid, detail=f"{n} {name} links not loaded"
                )
        result.append(_Draft(rid, f, links[0], number, codes))
    return result


def _magazine_codes(
    drafts: list[_Draft], magazines: Mapping[str, Magazine], report: Report
) -> dict[str, str]:
    """雑誌 record -> 雑誌コード: the one odd 雑誌コード of its issues' valid
    491 codes (a 本誌's; a 増刊's is even, 手引き p. 2)."""
    found: dict[str, set[str]] = defaultdict(set)
    for d in drafts:
        reading = magazine_codes.read(d.codes.jan)
        if reading is not None and not reading.増刊:
            found[d.magazine].add(reading.雑誌コード)
    result: dict[str, str] = {}
    for mid in magazines:
        codes = sorted(found.get(mid, ()))
        if len(codes) == 1:
            result[mid] = codes[0]
        elif codes:
            report.add(
                Kind.MAGAZINE_CODE_DISAGREES, MAGAZINE, mid, detail=", ".join(codes)
            )
    # One code, one magazine (著作_雑誌コード's UNIQUE): a code two magazines
    # claim is recorded for neither.
    owners: dict[str, list[str]] = defaultdict(list)
    for mid, code in result.items():
        owners[code].append(mid)
    for code, mids in owners.items():
        if len(mids) > 1:
            for mid in mids:
                others = ", ".join(magazines[m].title for m in mids if m != mid)
                report.add(
                    Kind.MAGAZINE_CODE_DISAGREES,
                    MAGAZINE,
                    mid,
                    detail=f"{code} is also {others}'s",
                )
                del result[mid]
    return result


def _withheld(
    jan: str, expected: str | None, zoukan: str | None, shared: bool
) -> str | None:
    """Why a 491 code may not be stored on its issue, or None (spec "Issue
    codes are checked before they load")."""
    if magazine_codes.read(jan) is None:
        return "bad check digit"
    if shared and jan != expected:
        return "another issue's code"
    if expected is not None and jan not in (expected, zoukan):
        return "not this issue's code"
    return None


def _months(start: date, months: int) -> date:
    index = start.year * 12 + start.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def _date_suspect(sale: date, number: VolumeNumber) -> str | None:
    """A sale date more than six months before, or more than a month after,
    the issue's 月号's month (Q7)."""
    if number.year is None or number.month is None:
        return None
    month = date(number.year, number.month, 1)
    earliest = _months(month, -6)
    latest = _months(month, 2) - timedelta(days=1)
    if earliest <= sale <= latest:
        return None
    return f"sale date {sale} is outside {earliest} to {latest} for {number.巻次}"


def plan(
    all_records: Mapping[str, list[dict[str, Any]]],
    publisher_ids: Mapping[str, int],
    report: Report,
) -> Plan:
    """Every magazine and issue to load. publisher_ids: Airtable 出版社 record
    id -> 出版社.id, for the loaded 出版社."""
    countries = {r["id"]: r["fields"].get("Country") for r in all_records["出版社"]}
    magazines, held = _magazines(
        all_records[MAGAZINE], countries, publisher_ids, report
    )
    drafts = _drafts(all_records[ISSUE], magazines, held, report)
    codes = _magazine_codes(drafts, magazines, report)
    uses = Counter(d.codes.jan for d in drafts if d.codes.jan)
    copies: Counter[tuple[str, str]] = Counter()
    issues = []
    for d in drafts:
        f, number = d.fields, d.number
        code = codes.get(d.magazine)
        expected = zoukan = None
        if code is not None and number.year is not None and number.month is not None:
            expected = magazine_codes.compose(code, number.month, number.year)
            if int(code) < 99999:
                zoukan = magazine_codes.compose(
                    f"{int(code) + 1:05d}", number.month, number.year
                )
        jan = d.codes.jan
        if jan is not None and (why := _withheld(jan, expected, zoukan, uses[jan] > 1)):
            report.add(
                Kind.CODE_WITHHELD,
                ISSUE,
                d.record,
                detail=f"{jan}: {why}",
                candidates=expected or "",
            )
            jan = None
        sale = _date(f.get("sale date"))
        if sale is not None and (suspect := _date_suspect(sale, number)):
            report.add(Kind.ISSUE_DATE_SUSPECT, ISSUE, d.record, detail=suspect)
        copies[(d.magazine, number.巻次)] += 1
        issues.append(
            Issue(
                d.record,
                d.magazine,
                number.巻次,
                f.get("title"),
                f.get("publication date"),
                f.get("sale date"),
                f.get("Notes"),
                f["status"],
                d.codes.isbn,
                jan,
                AMAZON + d.codes.asin if d.codes.asin else None,
                copies[(d.magazine, number.巻次)],
            )
        )
    return Plan(
        [replace(m, code=codes.get(m.record)) for m in magazines.values()], issues
    )


# --- the database ------------------------------------------------------------------


def _ids(keys: Mapping[ledger.SourceRef, ledger.Key]) -> dict[str, int]:
    """Airtable record id -> the id of the row it produced."""
    return {ref[1]: key["id"] for ref, key in keys.items()}


def _access_points(conn: psycopg.Connection, table: str) -> dict[int, str]:
    return dict(conn.execute(f'SELECT id, "{AP}" FROM "{table}"').fetchall())


def _assign(
    conn: psycopg.Connection,
    table: str,
    bases: Mapping[str, str],
    report: Report,
) -> dict[str, str]:
    """Record id -> access point for table's rows from 雑誌 records: the one a
    loaded row has (the column is sticky), else its base, qualified if taken."""
    by_id = _access_points(conn, table)
    existing = {
        record: by_id[key["id"]]
        for record, key in ledger.target_keys(conn, MAGAZINE, table).items()
        if key["id"] in by_id and record in bases
    }
    fresh = {r: base for r, base in bases.items() if r not in existing}
    assigned = access_points.assign(fresh, set(by_id.values()))
    for record, ap in assigned.items():
        if ap != fresh[record]:
            report.add(
                Kind.ACCESS_POINT_QUALIFIED,
                MAGAZINE,
                record,
                target=table,
                detail=f"{fresh[record]!r} is taken: {ap!r}",
            )
    return assigned | existing


def _terms(conn: psycopg.Connection) -> dict[tuple[str, str], int]:
    """(role, label) -> 統制語.id, in the owner's vocabulary of that role."""
    rows = conn.execute(
        'SELECT t.role::text, t.label, t.id FROM "統制語" AS t '
        "INNER JOIN vocabulary AS v ON v.id = t.vocabulary_id "
        "WHERE v.name = v.role::text"
    ).fetchall()
    return {(role, label): tid for role, label, tid in rows}


def _isbns(
    conn: psycopg.Connection, issues: list[Issue], report: Report
) -> list[Issue]:
    """The issues, each ISBN that another 体現形 holds dropped and reported."""
    wanted = sorted({i.isbn for i in issues if i.isbn})
    held = dict(
        conn.execute(
            'SELECT isbn, id FROM "体現形" WHERE isbn = ANY(%s)', (wanted,)
        ).fetchall()
    )
    mine = {
        r: k["id"] for r, k in ledger.target_keys(conn, ISSUE, MANIFESTATION).items()
    }
    claimed: set[str] = set()
    result = []
    for i in issues:
        if i.isbn is None:
            result.append(i)
            continue
        owner = held.get(i.isbn)
        if i.isbn in claimed or (owner is not None and owner != mine.get(i.record)):
            report.add(
                Kind.ISBN_CONFLICT,
                ISSUE,
                i.record,
                target=MANIFESTATION,
                detail=f"{i.isbn} is another 体現形's; not stored",
            )
            i = replace(i, isbn=None)
        else:
            claimed.add(i.isbn)
        result.append(i)
    return result


def load(
    conn: psycopg.Connection,
    all_records: Mapping[str, list[dict[str, Any]]],
    report: Report,
) -> Plan:
    publisher_ids = {
        r: k["id"]
        for r, k in ledger.target_keys(
            conn, publishers.SOURCE, publishers.TARGET
        ).items()
    }
    p = plan(all_records, publisher_ids, report)
    seen = {r["id"] for r in all_records[MAGAZINE]}

    aps = _assign(conn, WORK, {m.record: m.title for m in p.magazines}, report)
    work_ids = _ids(
        ledger.apply(
            conn,
            [
                Desired(
                    MAGAZINE,
                    m.record,
                    WORK,
                    "",
                    {AP: aps[m.record]},
                    {"title": m.title, AP: aps[m.record]},
                    frozenset({AP}),
                )
                for m in p.magazines
            ],
            report,
        )
    )
    magazines = [m for m in p.magazines if m.record in work_ids]
    work_aps = _access_points(conn, WORK)
    expression_aps = _assign(
        conn,
        EXPRESSION,
        {
            m.record: f"{work_aps[work_ids[m.record]]}. {LANGUAGE_NAMES[m.language]}"
            for m in magazines
        },
        report,
    )
    expression_rows = []
    for m in magazines:
        natural = {"著作_id": work_ids[m.record], "language": m.language}
        values = natural | {
            "is_original": m.language == "ja",
            "title": m.title,
            AP: expression_aps[m.record],
        }
        expression_rows.append(
            Desired(
                MAGAZINE, m.record, EXPRESSION, "", natural, values, frozenset({AP})
            )
        )
    expression_ids = _ids(ledger.apply(conn, expression_rows, report))

    ledger.apply(
        conn,
        [
            Desired(
                MAGAZINE,
                m.record,
                DETAILS,
                "",
                {"著作_id": work_ids[m.record]},
                {
                    "著作_id": work_ids[m.record],
                    "schedule": m.schedule,
                    "notes": m.notes,
                },
            )
            for m in magazines
        ],
        report,
    )

    # A link is withdrawn only while its 雑誌 loads in this run and has no
    # UNRESOLVED item on the table: a skipped 雑誌 keeps its links (D8).
    coded = [m for m in magazines if m.code is not None]
    flagged = report.flagged(MAGAZINE, CODE)
    ledger.withdraw(
        conn,
        MAGAZINE,
        CODE,
        lambda record, part: record in work_ids and record not in flagged,
        {(m.record, "") for m in coded},
        report,
    )
    ledger.apply(
        conn,
        [
            Desired(
                MAGAZINE,
                m.record,
                CODE,
                "",
                {"著作_id": work_ids[m.record]},
                {"著作_id": work_ids[m.record], "雑誌コード": m.code},
            )
            for m in coded
        ],
        report,
    )

    terms = _terms(conn)
    term_rows = []
    for m in magazines:
        for role, label in m.terms:
            term = terms.get((role, label))
            if term is None:
                report.add(
                    Kind.UNRESOLVED,
                    MAGAZINE,
                    m.record,
                    target=TERM,
                    detail=f"no {role} term {label!r} (mise run seed)",
                )
                continue
            natural = {
                "統制語_id": term,
                "著作_id": work_ids[m.record],
                "巻_id": None,
                "source": "所有者",
            }
            term_rows.append(
                Desired(MAGAZINE, m.record, TERM, f"{role}:{label}", natural, natural)
            )
    flagged = report.flagged(MAGAZINE, TERM)
    ledger.withdraw(
        conn,
        MAGAZINE,
        TERM,
        lambda record, part: record in work_ids and record not in flagged,
        {(d.source_record, d.part) for d in term_rows},
        report,
    )
    ledger.apply(conn, term_rows, report)

    runs = []
    for m in magazines:
        if m.record in expression_ids:
            natural = {"表現形_id": expression_ids[m.record], "edition_type": EDITION}
            runs.append(Desired(MAGAZINE, m.record, RUN, "", natural, natural))
    ledger.apply(conn, runs, report)

    by_record = {m.record: m for m in magazines}
    issues = [
        i
        for i in _isbns(conn, p.issues, report)
        if i.magazine in expression_ids and i.magazine in by_record
    ]
    volume_rows = []
    for i in issues:
        natural = {
            "表現形_id": expression_ids[i.magazine],
            "edition_type": EDITION,
            "巻次": i.巻次,
        }
        volume_rows.append(
            Desired(ISSUE, i.record, VOLUME, "", natural, natural | {"title": i.title})
        )
    volume_ids = _ids(ledger.apply(conn, volume_rows, report))

    manifestation_rows = []
    for i in issues:
        if i.record not in volume_ids:
            continue
        natural = {
            "巻_id": volume_ids[i.record],
            "キャリア種別": CARRIER,
            "出版社_id": by_record[i.magazine].publisher,
            "版表示": TSUJOBAN,
            "isbn": i.isbn,
        }
        values = natural | {
            "書籍JANコード": i.jan,
            "publication_date": i.publication_date,
            "release_date": i.release_date,
            "amazon_url": i.amazon_url,
            "notes": i.notes,
        }
        # A code withheld on this run is cleared even when an earlier run
        # stored it (spec ingestion/airtable-loaders: a code that fails any
        # check is left off the issue). An owner's own edit is still kept.
        manifestation_rows.append(
            Desired(
                ISSUE,
                i.record,
                MANIFESTATION,
                "",
                natural,
                values,
                clearable=frozenset({"書籍JANコード"}),
            )
        )
    manifestation_ids = _ids(ledger.apply(conn, manifestation_rows, report))

    item_rows = []
    for i in issues:
        if i.record not in manifestation_ids:
            continue
        natural = {
            "体現形_id": manifestation_ids[i.record],
            "同人誌_id": None,
            "copy_number": i.copy_number,
        }
        item_rows.append(
            Desired(ISSUE, i.record, ITEM, "", natural, natural | {"status": i.status})
        )
    ledger.apply(conn, item_rows, report)

    ledger.report_gone(conn, MAGAZINE, seen, report)
    ledger.report_gone(conn, ISSUE, {r["id"] for r in all_records[ISSUE]}, report)
    return p


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: Report,
) -> None:
    load(conn, all_records, report)
