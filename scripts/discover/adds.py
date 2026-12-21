"""The add processor: settle each queued shop add (#83; design D7; spec
catalog/volume-drafts).

An add with an ISBN is looked up with one NDL isbn= request and, on a sure
match, written by apply_add as a 著作/巻/体現形 and a want (or purchased) copy;
anything unsure is kept with keep_add, with a reason the owner reviews (a
not_found add is looked up again one add_retry_interval() later, a withdrawn
add never; several matching 出版社 are named, and the owner's choice is used
on the next pass). A keep decided after reading exactly one record stores that
record with the add (its title with the volume, creators without dates, and
出版者 as printed; shop-adds-polish D2), so the owner can choose from the card;
any other keep clears it. Both
are SECURITY DEFINER functions granted only to discovery_worker (D6), so this
module reads the catalogue and decides, and never writes a table itself.

The record's 出版者 is matched through publisher_name, so a linked variant
matches its 出版社 (kept-add-actions D4). A 出版者 no name matches is recorded
as an unlinked variant: on a known 著作 its label confirms, the add is filed
under that 著作's latest 出版社, which the variant suggests; otherwise the add
is kept naming the variant. The owner's choices are read with the add: a
出版社, a separate work, an edition run under a 著作 (D5), or a new 著作
with the owner's title and 巻次 (kept-add-new-work D4), made as a separate
work is but titled and numbered as the owner said. A title match
with an existing 著作 is confirmed by the label or the 出版社 unless the owner
chose the 著作 (D16), and one the 出版社 alone confirmed gets a
publisher_only_match warning on the add and a report line (D17).

Reply traps (live fixtures, 2026-12-14): dc:creator is in 個人 優先名称 form and
may carry dates ("よしなが, ふみ, 1971-"); seriesTitle is usually the レーベル
(マーガレットコミックス), so it rarely names a シリーズ; dcterms:issued may be a
partial date ("2023.10"), which gives no release date (ruling F5).

Logs hold counts and reasons only, never a DSN.
"""

import dataclasses
import re
import sys
import time
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import psycopg
from psycopg.types.json import Jsonb

import access_points
import db
import locks
from create import _release_date
from ndl import (
    Candidate,
    Unreadable,
    _norm,
    _spinoff_subtitle,
    _strip_marker,
    bare_volume,
    volume_of,
)
from publisher_names import load_names, matching_publishers
from report import Kind, Report

LIMIT = 20  # adds settled per pass
BUDGET = 20  # NDL requests per pass, for the caller's ndl.Client(budget=...)
# Seconds a pass waits for a turn at the NDL lock, and the longest NDL wait
# it waits out: longer than one turn of each other NDL client (design D6).
LOCK_TIMEOUT = 300
SOURCE = "shop_add"
STOPPED = "stopped"
ADDED = "added"
WITHDRAWN = "withdrawn"
LANGUAGE = "日本語"  # the ja 表現形's access point suffix, as works.py writes it
# Seconds the add tick sends no NDL request after a tick whose requests all
# failed: the first, second, and third and later such ticks in a row.
COOLDOWN = (15 * 60, 60 * 60, 6 * 60 * 60)

# A trailing ", 1971-" or ", 1928-1989" on a 個人 優先名称.
_DATES = re.compile(r",\s*\d{4}-(?:\d{4})?$")
# katakana_text's CHECK (ADR-001 §10): U+30A0 to U+30FF and white space.
_KATAKANA = re.compile("[" + chr(0x30A0) + "-" + chr(0x30FF) + r"\s]+")


@dataclass(frozen=True)
class RunChoice:
    """The owner filed the add under a 著作's run of an edition type, with the
    巻次 typed, if any (shop_add_run_choice, shop_add_run_volume; D5)."""

    work_id: int
    edition_type: str
    volume: str | None


@dataclass(frozen=True)
class NewWork:
    """The owner chose a new 著作 with this title and 巻次 (shop_add_new_work;
    kept-add-new-work D4)."""

    title: str
    volume: str


@dataclass(frozen=True)
class Add:
    id: int
    isbn: str | None
    title: str | None
    publisher_id: int | None = None  # the owner's choice among several 出版社
    separate_work: bool = False  # the owner chose a new 著作 (D5)
    run: RunChoice | None = None  # the owner chose an edition run (D5)
    new_work: NewWork | None = None  # the owner named a new 著作


@dataclass(frozen=True)
class Variant:
    """A printed 出版者 no name matched, to record as an unlinked variant,
    suggesting a 出版社 when the add was filed under one (D4 step 5)."""

    name: str
    suggested: int | None


# Queued adds, and adds whose next_retry_at has come (a not_found add, one
# interval after its last miss: add_retry_interval(), D7 step 10). No other
# kept reason is retried. A withdrawn add is neither. The owner's choices
# outlive the kept row, so they are read here (D5).
_DUE = (
    "FROM shop_add_state AS s "
    "LEFT JOIN shop_add_publisher_choice AS c ON c.shop_add_id = s.shop_add_id "
    "LEFT JOIN shop_add_separate_work AS w ON w.shop_add_id = s.shop_add_id "
    "LEFT JOIN shop_add_run_choice AS r ON r.shop_add_id = s.shop_add_id "
    "LEFT JOIN shop_add_run_volume AS v ON v.shop_add_id = s.shop_add_id "
    "LEFT JOIN shop_add_new_work AS n ON n.shop_add_id = s.shop_add_id "
    "WHERE s.state = 'queued' OR s.next_retry_at <= now()"
)


# 体現形 made from the book whose NDL lookup has come due (D6).
_DUE_MARKS = (
    'FROM release_awaiting_ndl AS m JOIN "体現形" AS t ON t.id = m."体現形_id" '
    'JOIN "巻" AS k ON k.id = t."巻_id" '
    'JOIN "出版社" AS p ON p.id = t."出版社_id" '
    "WHERE m.next_lookup_at <= now() AND t.isbn IS NOT NULL"
)


def has_work(conn: psycopg.Connection) -> bool:
    found = conn.execute(
        f"SELECT EXISTS (SELECT 1 {_DUE}) OR EXISTS (SELECT 1 {_DUE_MARKS})"
    ).fetchone()[0]
    conn.commit()
    return bool(found)


def due_adds(conn: psycopg.Connection, limit: int = LIMIT) -> list[Add]:
    rows = conn.execute(
        f'SELECT s.shop_add_id, s.isbn, s.title, c."出版社_id", '
        'w.shop_add_id IS NOT NULL, r."著作_id", r.edition_type::text, v."巻次", '
        'n.title, n."巻次" '
        f"{_DUE} ORDER BY s.created_at, s.shop_add_id LIMIT %(limit)s",
        {"limit": limit},
    ).fetchall()
    conn.commit()
    return [
        Add(
            add_id,
            isbn,
            title,
            chosen,
            separate,
            None if work_id is None else RunChoice(work_id, edition_type, typed),
            None if new_title is None else NewWork(new_title, new_volume),
        )
        for (
            add_id,
            isbn,
            title,
            chosen,
            separate,
            work_id,
            edition_type,
            typed,
            new_title,
            new_volume,
        ) in rows
    ]


def creator_name(creator: str) -> str:
    """A dc:creator without its trailing dates: "よしなが, ふみ, 1971-" ->
    "よしなが, ふみ"."""
    return _DATES.sub("", creator.strip()).strip()


# Edition markers that name an edition_type of their own: apply_add writes
# 単行本 only, so such a record is the owner's to file.
_EDITION_TYPES = {"新装版", "文庫版", "完全版", "愛蔵版"}
# The published title is read without NFKC, so the ISBD separator and the
# volume token are matched in either width (\s covers the ideographic space).
_SEPARATOR = re.compile(r"\s[:=：＝]\s")
# A trailing volume number, decimals allowed (works.py's _TRAILING_NUMBER):
# "X 2.5" splits at the space, never at the dot. lead is what stands before
# the number: white space, 第 or a bracket; empty when it is glued ("No.6").
_TRAILING_VOLUME = re.compile(
    r"(?P<title>.*?\D)(?P<lead>\s*第|\s*[(\[（［]|\s+|)"
    r"(?P<number>\d+(?:\.\d+)?)[)\]）］]?巻?"
)


@dataclass(frozen=True)
class _Title:
    """A record's dc:title, as published, read into its parts."""

    unmarked: str  # without an edition marker; subtitle and volume kept
    full: str  # the title proper: no marker, no subtitle
    proper: str  # the title proper without a trailing volume token
    volume: str | None  # that trailing volume number
    glued: bool  # nothing stands between the number and the title
    subtitle: str | None
    marker: str | None


def _read_title(title: str) -> _Title:
    unmarked, marker = _strip_marker(title.strip())
    full, subtitle = unmarked, None
    if found := _SEPARATOR.search(unmarked):
        full = unmarked[: found.start()].strip()
        subtitle = unmarked[found.end() :].strip()
    if numbered := _TRAILING_VOLUME.fullmatch(full):
        return _Title(
            unmarked,
            full,
            numbered["title"].strip(),
            numbered["number"],
            not numbered["lead"],
            subtitle,
            marker,
        )
    return _Title(unmarked, full, full, None, False, subtitle, marker)


def _reading_for(c: Candidate, t: _Title, title: str) -> str | None:
    """The 読み of a new 著作 the owner titled (kept-add-new-work D4): the
    record's title reading only when the owner's title is the record's title
    proper (with or without its trailing number); the reading's own trailing
    number is dropped only when the owner's title drops the number too (a
    title that keeps it, "NO.6", keeps the reading whole); None when it does
    not fit or is not katakana."""
    reading = c.title_reading
    if not reading or _norm(title) not in {_norm(t.proper), _norm(t.full)}:
        return None
    reading = reading.strip()
    if t.volume is not None and _norm(title) == _norm(t.proper):
        if numbered := _TRAILING_VOLUME.fullmatch(reading):
            reading = numbered["title"].strip()
    return reading if _KATAKANA.fullmatch(reading) else None


def _split(c: Candidate, t: _Title) -> tuple[str, str | None, bool]:
    """(title, volume, unclear) for the record. The trailing number is split
    off the title only when dcndl:volume is absent or the same number; when
    dcndl:volume differs, the number belongs to the title ("NO.6" volume 1).
    unclear: a glued number ("No.6") with no dcndl:volume to settle it."""
    field = bare_volume(c.volume) if c.volume is not None and _norm(c.volume) else None
    if t.volume is None:
        return t.full, field, False
    token = bare_volume(t.volume)
    if field is None:
        return (t.full, None, True) if t.glued else (t.proper, token, False)
    return (t.proper if field == token else t.full), field, False


def _record_key(c: Candidate) -> tuple[str, ...]:
    """Records of one book agree on this: the title without its volume, the
    volume read from either place, subtitle, marker and 出版社."""
    t = _read_title(c.title)
    title, volume, _ = _split(c, t)
    return (
        _norm(title),
        volume or "",
        _norm(t.subtitle or ""),
        t.marker or "",
        _norm(c.publisher),
    )


def distinct_records(cands: list[Candidate], isbn: str) -> list[Candidate]:
    """The records holding isbn, those agreeing on title, volume and 出版社
    after _norm merged into one (the NDL and JPRO records of one book, D7 step
    4). A merged record keeps the first record's fields and fills each empty one
    from a later record."""
    merged: dict[tuple[str, ...], Candidate] = {}
    for c in cands:
        if isbn not in c.isbns:
            continue
        key = _record_key(c)
        if key not in merged:
            merged[key] = c
            continue
        first = merged[key]
        merged[key] = dataclasses.replace(
            first,
            isbns=first.isbns | c.isbns,
            edition=first.edition or c.edition,
            creators=first.creators or c.creators,
            title_reading=first.title_reading or c.title_reading,
            series_title=first.series_title or c.series_title,
            issued=first.issued or c.issued,
        )
    return list(merged.values())


class _Keep(Exception):
    """A decision to keep the add: reason and detail for keep_add; found, the
    one record read for it ({title, creators, 出版者}), when there was one;
    and variant, its printed 出版者 when no name matched it (D3, D4)."""

    def __init__(
        self,
        reason: str,
        detail: str | None = None,
        publishers: list[int] | None = None,
    ):
        super().__init__(reason)
        self.reason, self.detail, self.publishers = reason, detail, publishers
        self.found: dict[str, Any] | None = None
        self.variant: str | None = None


def found_record(c: Candidate) -> dict[str, Any]:
    """keep_add's found argument for the one record read (shop-adds-polish
    D1): the title with its volume appended when the record gives it
    separately, each creator without its dates, and the 出版者 as printed,
    every dc:publisher included."""
    title = f"{c.title} {c.volume}" if c.volume else c.title
    return {
        "title": title,
        "creators": [creator_name(x) for x in c.creators],
        "出版者": c.publisher,
    }


def _publishers(
    conn: psycopg.Connection, c: Candidate, chosen: int | None = None
) -> frozenset[int]:
    """D4 step 1: the 出版社 the record's 出版者 names through publisher_name,
    one or none (unknown for now); several keep the add naming them. Never
    creates one. chosen: the owner's pick among several, used without reading
    the names."""
    if chosen is not None:
        return frozenset({chosen})
    ids = matching_publishers(c.publisher, load_names(conn))
    if len(ids) > 1:
        raise _Keep("ambiguous", f"{len(ids)} publishers", publishers=sorted(ids))
    return ids


def _one_work(
    conn: psycopg.Connection, c: Candidate, t: _Title
) -> tuple[int, str | None] | None:
    """D7 steps 6-7: the 著作 the record belongs to and its volume, or None for
    a new 著作. A 著作 matches when volume_of reads the record as one of its
    volumes (its title alone or followed by a number), or its title is the
    record's title proper. Of several, the one whose title is exactly the
    title proper (with or without the number) wins; otherwise ambiguous."""
    unmarked = dataclasses.replace(c, title=t.unmarked)
    exact = {_norm(t.proper), _norm(t.full)}
    found: dict[int, tuple[str, str | None]] = {}
    for wid, title in conn.execute('SELECT id, title FROM "著作"'):
        read = volume_of(unmarked, title)
        if read is not None or _norm(title) in exact:
            found[wid] = (title, read)
    if len(found) > 1:
        found = {w: m for w, m in found.items() if _norm(m[0]) in exact}
        if len(found) != 1:
            raise _Keep("ambiguous", "several works")
    if not found:
        return None
    ((wid, (title, read)),) = found.items()
    if read is not None:
        return wid, bare_volume(read)
    # volume_of reads only digits after the title; a "第3巻" form is read
    # when the 著作 title is the title proper without it.
    return wid, _split(c, t)[1] if _norm(title) == _norm(t.proper) else None


def _confirmed(
    conn: psycopg.Connection,
    work_id: int,
    c: Candidate,
    publisher_ids: frozenset[int],
) -> Literal["label", "出版社", "both"] | None:
    """D16 (#292): which signals confirm the title match with the 著作, or None
    when it stands on neither. Each signal agrees, disagrees or is unknown,
    against the 著作's ja 体現形. The label (seriesTitle) agrees when it names
    a シリーズ of one of them, disagrees when it names a シリーズ none of them
    has, and is unknown when it names no シリーズ at all (シリーズ names are
    spine-logo spellings, which NDL's may not match). The 出版社 agrees when one
    of them is of one in publisher_ids, disagrees when none is, and is unknown
    when publisher_ids is empty. The match stands when one signal agrees and
    neither disagrees; the 出版社 alone is a basis a warning is raised for."""
    rows = conn.execute(
        'SELECT t."出版社_id", s.name FROM "表現形" AS h '
        'JOIN "巻" AS k ON k."表現形_id" = h.id '
        'JOIN "体現形" AS t ON t."巻_id" = k.id '
        'LEFT JOIN "体現形_シリーズ" AS ts ON ts."体現形_id" = t.id '
        'LEFT JOIN "シリーズ" AS s ON s.id = ts."シリーズ_id" '
        "WHERE h.\"著作_id\" = %s AND h.language = 'ja'",
        (work_id,),
    ).fetchall()
    publisher: bool | None = None
    if publisher_ids:
        publisher = any(r[0] in publisher_ids for r in rows)
    label: bool | None = None
    if c.series_title:
        want = _norm(c.series_title)
        if any(r[1] is not None and _norm(r[1]) == want for r in rows):
            label = True
        elif any(
            _norm(name) == want
            for (name,) in conn.execute('SELECT name FROM "シリーズ"')
        ):
            label = False
    if publisher is False or label is False:
        return None
    if publisher and label:
        return "both"
    if label:
        return "label"
    return "出版社" if publisher else None


def _existing_volume(
    conn: psycopg.Connection,
    work_id: int,
    number: str,
    edition: str,
    edition_type: str = "単行本",
) -> str | tuple[Literal["体現形"], int]:
    """The 巻次 to write in the 著作's run of edition_type under its ja 表現形
    (apply_add's choice): an existing 巻's when its number matches, else
    number. D8: when that 巻 has exactly one 体現形 of the same 版表示 without
    an ISBN, ("体現形", its id), which takes the add's ISBN; several are the
    owner's to sort out."""
    rows = conn.execute(
        'SELECT k."巻次", t.id, t."版表示", t.isbn FROM "巻" AS k '
        'LEFT JOIN "体現形" AS t ON t."巻_id" = k.id '
        'WHERE k.edition_type = %s AND k."表現形_id" = ('
        '  SELECT h.id FROM "表現形" AS h '
        "  WHERE h.\"著作_id\" = %s AND h.language = 'ja' "
        "  ORDER BY h.is_original DESC, h.id LIMIT 1)",
        (edition_type, work_id),
    ).fetchall()
    same = [r for r in rows if bare_volume(r[0]) == bare_volume(number)]
    bare = sorted(
        r[1] for r in same if r[1] is not None and r[2] == edition and r[3] is None
    )
    if len(bare) > 1:
        raise _Keep("ambiguous", "volume exists without ISBN")
    if bare:
        return "体現形", bare[0]
    return same[0][0] if same else number


def _latest_publisher(conn: psycopg.Connection, work_id: int) -> int | None:
    """D4 step 5: the 出版社 of the 著作's latest ja 体現形, in series._LATEST's
    order (release date, latest first, undated last; then 巻次; then id)."""
    row = conn.execute(
        'SELECT t."出版社_id" FROM "表現形" AS h '
        'JOIN "巻" AS k ON k."表現形_id" = h.id '
        'JOIN "体現形" AS t ON t."巻_id" = k.id '
        "WHERE h.\"著作_id\" = %s AND h.language = 'ja' "
        'ORDER BY t.release_date DESC NULLS LAST, k."巻次" DESC, t.id DESC LIMIT 1',
        (work_id,),
    ).fetchone()
    return None if row is None else row[0]


def _series(conn: psycopg.Connection, publisher_id: int, c: Candidate) -> int | None:
    """D7 step 8: the one シリーズ of the 出版社 named by seriesTitle."""
    if not c.series_title:
        return None
    want = _norm(c.series_title)
    ids = [
        sid
        for sid, name in conn.execute(
            'SELECT id, name FROM "シリーズ" WHERE "出版社_id" = %s', (publisher_id,)
        )
        if _norm(name) == want
    ]
    return ids[0] if len(ids) == 1 else None


def _taken(conn: psycopg.Connection, table: str) -> set[str]:
    return {
        r[0] for r in conn.execute(f'SELECT "典拠形アクセス・ポイント" FROM "{table}"')
    }


def describe(
    conn: psycopg.Connection, c: Candidate, add: Add
) -> tuple[dict[str, Any], Variant | None, str | None]:
    """(apply_add's volume argument for the record, the variant to record
    first, the publisher_only_match warning's detail), or _Keep (D4). Reads
    only; runs inside the caller's transaction. A keep raised after no name
    matched the 出版者 carries it as the variant to record (D4 step 4)."""
    ids = _publishers(conn, c, add.publisher_id)
    try:
        return _describe(conn, c, add, ids)
    except _Keep as keep:
        if not ids and _norm(c.publisher):
            keep.variant = c.publisher
        raise


def _describe(
    conn: psycopg.Connection, c: Candidate, add: Add, ids: frozenset[int]
) -> tuple[dict[str, Any], Variant | None, str | None]:
    t = _read_title(c.title)
    subtitle = unicodedata.normalize("NFKC", t.subtitle or "")
    spinoff = _spinoff_subtitle(subtitle) is not None
    # The owner's new 著作 acts as a separate work (kept-add-new-work D4).
    separate = add.separate_work or add.new_work is not None
    # D4 step 2: an edition marker is filed only under the run the owner chose
    # for that marker's type, or, on a spin-off the owner made a separate
    # work, in the new 著作's run of that type (a run choice and a separate
    # work would otherwise undo each other; review-5 I1).
    run = add.run if add.run is not None and add.run.edition_type == t.marker else None
    marked_spinoff = spinoff and separate and t.marker in _EDITION_TYPES
    if t.marker in _EDITION_TYPES and run is None and not marked_spinoff:
        raise _Keep("ambiguous", f"edition {t.marker}")
    # D4 step 3: a spin-off subtitle is a new 著作 only by the owner's choice.
    if spinoff and not separate:
        raise _Keep("ambiguous", f"spin-off: {t.subtitle}")
    # D4 step 4: the 著作 the owner chose, or a new one, or the one matched.
    basis = None
    matched: tuple[int, str | None] | None = None
    if run is not None:
        _, number, unclear = _split(c, t)
        typed = run.volume or (None if unclear else number)
        if typed is None:
            # No 巻次 typed or read: the card offers the run again (F25).
            raise _Keep("ambiguous", f"edition {t.marker}")
        matched = run.work_id, typed
    elif not separate:
        try:
            matched = _one_work(conn, c, t)
        except _Keep:
            if ids:
                raise
            # Several 著作 and no 出版社: the spec's unknown publisher (F26).
            raise _Keep("unknown_publisher", c.publisher) from None
        if matched is not None:
            basis = _confirmed(conn, matched[0], c, ids)
            if basis is None:
                raise _Keep("ambiguous", "work unconfirmed")
            if matched[1] is None:
                raise _Keep("ambiguous", "no volume")
    # D4 step 5: no 出版社 matched. An existing 著作 lends its latest 出版社,
    # which the variant suggests; a new one waits for the owner's link.
    found_variant = None
    if ids:
        (publisher_id,) = ids
    else:
        publisher_id = None if matched is None else _latest_publisher(conn, matched[0])
        if publisher_id is None:
            raise _Keep("unknown_publisher", c.publisher)
        if _norm(c.publisher):
            found_variant = Variant(c.publisher, publisher_id)
    edition = c.edition or "通常版"
    if run is not None:
        edition_type = run.edition_type
    elif marked_spinoff:
        edition_type = t.marker
    else:
        edition_type = "単行本"
    volume: dict[str, Any] = {
        "版表示": edition,
        "出版社_id": publisher_id,
        "出版者": c.publisher or None,
        "release_date": _release_date(c.issued),
        "シリーズ_id": _series(conn, publisher_id, c),
        "edition_type": edition_type,
    }
    if matched is not None:
        work_id, number = matched
        assert number is not None
        existing = _existing_volume(conn, work_id, number, edition, edition_type)
        if isinstance(existing, tuple):
            volume["体現形_id"] = existing[1]
        else:
            volume["巻次"] = existing
        volume["著作_id"] = work_id
        warning = None
        if basis == "出版社":
            (name,) = conn.execute(
                'SELECT native_name FROM "出版社" WHERE id = %s', (publisher_id,)
            ).fetchone()
            warning = f"confirmed by the 出版社 {name} alone (printed {c.publisher})"
        return volume, found_variant, warning
    if add.new_work is not None:
        # The owner's title and 巻次 stand: no split, no spin-off subtitle,
        # and the reading only when it fits (kept-add-new-work D4).
        title = add.new_work.title
        number = bare_volume(add.new_work.volume)
        reading = _reading_for(c, t, title)
    else:
        # A new 著作, titled as published, its volume split off only by
        # _split; a spin-off the owner made a separate work keeps its
        # subtitle.
        title, number, unclear = _split(c, t)
        if unclear:
            raise _Keep("ambiguous", "volume unclear")
        if spinoff:
            title = f"{title} : {t.subtitle}"
        reading = c.title_reading
        if reading and not _KATAKANA.fullmatch(reading):
            reading = None
    # A new 著作: works.access_point_base's form, `<first creator>. <title>`,
    # or the title alone without a creator; qualified on collision.
    creator = creator_name(c.creators[0]) if c.creators else ""
    base = f"{creator}. {title}" if creator else title
    work_ap = access_points.assign({"": base}, _taken(conn, "著作"))[""]
    expression_ap = access_points.assign(
        {"": f"{work_ap}. {LANGUAGE}"}, _taken(conn, "表現形")
    )[""]
    volume |= {
        "title": title,
        "読み": reading or None,
        "著作_ap": work_ap,
        "表現形_ap": expression_ap,
        # No readable volume: a one-shot (Gate 2, owner decision 2).
        "巻次": number or "1",
    }
    return volume, found_variant, None


def _keep(
    conn: psycopg.Connection,
    add: Add,
    reason: str,
    detail: str | None,
    publishers: list[int] | None = None,
    found: dict[str, Any] | None = None,
    variant: int | None = None,
) -> None:
    """keep_add; found None removes any record stored with the add, variant
    None the variant it named."""
    conn.execute(
        "SELECT keep_add(%s, %s::shop_add_kept_reason, %s, %s::integer[], %s, %s)",
        (
            add.id,
            reason,
            detail,
            publishers,
            None if found is None else Jsonb(found),
            variant,
        ),
    )


def _record_variant(conn: psycopg.Connection, variant: Variant) -> int:
    """record_publisher_variant: the variant's id, recorded unless it exists,
    with the suggestion unless it is linked or suggests one already (D2)."""
    (recorded,) = conn.execute(
        "SELECT record_publisher_variant(%s, %s)", (variant.name, variant.suggested)
    ).fetchone()
    return int(recorded["id"])


def _outcome(conn: psycopg.Connection, add: Add, copy: int | None) -> str:
    """ "added", "withdrawn", or the reason apply_add or keep_add kept the add
    for."""
    if copy is not None:
        return ADDED
    row = conn.execute(
        "SELECT state, reason::text FROM shop_add_state WHERE shop_add_id = %s",
        (add.id,),
    ).fetchone()
    if row and row[0] == WITHDRAWN:
        return WITHDRAWN
    return row[1] if row and row[1] else ADDED


def _write(
    conn: psycopg.Connection, add: Add, decide: Any
) -> tuple[str, str | None, str | None]:
    """Run decide (returning describe's triple, with a volume of None for
    none, or raising _Keep) and its write in one transaction, committed;
    retried on 40001. A variant is recorded first, so keep_add can name it
    (D4). A warning is recorded once apply_add has added the add (D17).
    (outcome, detail, warning): the caller reports the warning after the
    commit, so a retry cannot report it twice (preflight F13)."""

    def work() -> tuple[str, str | None, str | None]:
        try:
            volume, variant, warning = decide()
        except _Keep as keep:
            named = None
            if keep.variant is not None:
                # In doubt, the variant suggests nothing (D4 steps 4-5).
                named = _record_variant(conn, Variant(keep.variant, None))
            _keep(
                conn,
                add,
                keep.reason,
                keep.detail,
                keep.publishers,
                keep.found,
                named,
            )
            # The owner may have withdrawn the add during the lookup: keep_add
            # then wrote nothing, and the add is withdrawn (ruling R2).
            outcome = _outcome(conn, add, None)
            conn.commit()
            if outcome == WITHDRAWN:
                return WITHDRAWN, None, None
            return keep.reason, keep.detail, None
        if variant is not None:
            _record_variant(conn, variant)
        copy = conn.execute(
            "SELECT apply_add(%s, %s)",
            (add.id, None if volume is None else Jsonb(volume)),
        ).fetchone()[0]
        if copy is None:
            warning = None  # kept or settled already: only an added add warns
        elif warning is not None:
            conn.execute(
                "SELECT record_add_warning(%s, 'publisher_only_match', %s)",
                (add.id, warning),
            )
        outcome = _outcome(conn, add, copy)
        conn.commit()
        return outcome, None, warning

    try:
        return db.retry_serializable(work, on_retry=conn.rollback)
    except (psycopg.errors.IntegrityError, psycopg.errors.DataError) as err:
        # A refused write (a constraint, a race on an access point, a value
        # the column refuses) keeps the add for the owner rather than failing
        # it again on every pass; stderr names the constraint, so a bug in
        # describe shows in the log as well as in the review list. A unique
        # violation from a concurrent insert is kept too, not retried: safe
        # while one pass runs at a time (the worker's tick runs them in turn;
        # the NDL lock is held only for a turn, #237). Any other error
        # propagates.
        conn.rollback()
        constraint = err.diag.constraint_name
        named = f"{err.sqlstate} {constraint}" if constraint else str(err.sqlstate)
        print(
            f"adds: add {add.id} refused by the database ({named})",
            file=sys.stderr,
            flush=True,
        )
        detail = f"database refused ({named})"
        db.retry_serializable(
            lambda: (_keep(conn, add, "ambiguous", detail), conn.commit()),
            on_retry=conn.rollback,
        )
        return "ambiguous", detail, None


def _tracked(conn: psycopg.Connection, isbn: str) -> bool:
    found = conn.execute(
        'SELECT EXISTS (SELECT 1 FROM "体現形" WHERE isbn = %s)', (isbn,)
    ).fetchone()[0]
    conn.commit()  # no snapshot is held across the NDL request
    return bool(found)


def settle(
    conn: psycopg.Connection,
    client: Any,
    add: Add,
    report: Report,
    offline: bool = False,
) -> str:
    """Settle one add (D7 steps 1-9): "added", the reason it was kept, or
    "withdrawn" when the owner gave the add up meanwhile, or "stopped" when NDL
    gave no reply (the add stays queued). offline: an add that needs a request
    is "stopped" without one, as after an earlier stop."""
    if add.isbn is None:
        outcome, detail, warning = _write(conn, add, _raise(_Keep("title_only")))
    elif _tracked(conn, add.isbn):
        # D6 step 2: apply_add decides want or already_tracked; no request.
        outcome, detail, warning = _write(conn, add, lambda: (None, None, None))
    elif offline:
        return STOPPED
    else:
        try:
            cands = client.isbn_search(add.isbn)
        except Unreadable:
            decide = _raise(_Keep("not_found", "unreadable reply"))
        else:
            if cands is None:
                return STOPPED
            decide = _decision(conn, add.isbn, cands, add)
        outcome, detail, warning = _write(conn, add, decide)
    kind = Kind.ADD_ADDED if outcome == ADDED else Kind.ADD_KEPT
    report.add(
        kind,
        SOURCE,
        str(add.id),
        target=add.isbn or "",
        detail=outcome if detail is None else f"{outcome}: {detail}",
    )
    if warning is not None:
        report.add(
            Kind.ADD_WARNING, SOURCE, str(add.id), target=add.isbn or "", detail=warning
        )
    return outcome


def _raise(keep: _Keep) -> Any:
    def decide() -> None:
        raise keep

    return decide


def _decision(
    conn: psycopg.Connection,
    isbn: str,
    cands: list[Candidate],
    add: Add,
) -> Any:
    """D7 step 4: one distinct record is described for apply_add; none or
    several keep the add. A keep raised while describing the one record
    carries that record (shop-adds-polish D2)."""
    records = distinct_records(cands, isbn)
    if not records:
        return _raise(_Keep("not_found"))
    if len(records) > 1:
        return _raise(_Keep("ambiguous", f"{len(records)} records"))
    (record,) = records

    def decide() -> tuple[dict[str, Any], Variant | None, str | None]:
        try:
            return describe(conn, record, add)
        except _Keep as keep:
            keep.found = found_record(record)
            raise

    return decide


class NdlCooldown:
    """The add tick's "not before" for NDL requests, kept across ticks by the
    worker process (review I4). Each tick builds a new ndl.Client, so without
    this an NDL outage would be met with a fresh round of requests every
    minute. NDL's own named waits are shared by every client in ndl_pause
    (#237, design D5); these steps are the tick's own schedule.

    After each tick, record(client) sets not_before to the next COOLDOWN step
    when every request of the tick failed; a tick with a reply resets the
    steps. While not ready, the tick runs with a budget of 0: adds that need
    no request still settle."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self.not_before: float | None = None
        self.failed_ticks = 0

    def ready(self) -> bool:
        return self.not_before is None or self._clock() >= self.not_before

    def record(self, client: Any) -> None:
        sent = client.requests_made
        if sent == 0:
            return
        if len(client.refusals) >= sent:  # no reply at all
            wait = COOLDOWN[min(self.failed_ticks, len(COOLDOWN) - 1)]
            self.failed_ticks += 1
            self.not_before = self._clock() + wait
            print(f"adds: no NDL request for {wait} s", flush=True)
        else:
            self.failed_ticks = 0
            self.not_before = None


# The worker process's one cooldown (the tick runs run_adds every minute).
NDL_COOLDOWN = NdlCooldown()


def process(
    conn: psycopg.Connection,
    client: Any,
    report: Report,
    limit: int = LIMIT,
) -> dict[str, int]:
    """One pass: settle the due adds, oldest first, and return how many ended
    each way. The client's gate takes a turn at the NDL lock at its first
    request (#237). After the first add NDL gave no reply for, later adds that
    need a request stay queued without one ("stopped"), and the rest still
    settle; a turn that did not come is one ndl-lock-held report line."""
    outcomes: Counter[str] = Counter()
    offline = False
    for add in due_adds(conn, limit):
        outcome = settle(conn, client, add, report, offline=offline)
        outcomes[outcome] += 1
        if outcome == STOPPED and not offline:
            offline = True
            if isinstance(client.stopped, locks.LockWaitExpired):
                report.add(
                    Kind.NDL_LOCK_HELD,
                    SOURCE,
                    "",
                    detail=(
                        f"waited {round(client.stopped.waited)} s for a turn at "
                        "the NDL lock; adds that need NDL stay queued"
                    ),
                )
                print("adds: NDL lock held; adds that need NDL stay queued", flush=True)
    summary = ", ".join(f"{n} {k}" for k, n in sorted(outcomes.items())) or "none due"
    print(f"adds: {summary}", flush=True)
    return dict(outcomes)


def _call(conn: psycopg.Connection, statement: str, params: tuple[Any, ...]) -> None:
    """One worker function call, committed; retried on 40001."""
    db.retry_serializable(
        lambda: (conn.execute(statement, params), conn.commit()),
        on_retry=conn.rollback,
    )


def confirm_releases(
    conn: psycopg.Connection,
    client: Any,
    report: Report,
    limit: int = LIMIT,
    offline: bool = False,
) -> dict[str, int]:
    """D6: look up each 体現形 made from the book that still awaits NDL, oldest
    due first, with the add tick's client (one turn, one budget, no new
    client). One record holding the ISBN confirms it through confirm_release,
    which fills only what is empty; a 巻次 or 出版者 the record reads
    differently is reported and the owner's values stand. No record, several,
    or an unreadable reply wait a week (note_release_unconfirmed). No reply at
    all stops the pass, as for adds; offline sends nothing. Returns the counts
    of "confirmed", "waiting" and "stopped"."""
    outcomes: Counter[str] = Counter()
    if offline:
        return dict(outcomes)
    rows = conn.execute(
        'SELECT t.id, t.isbn, k."巻次", t."出版社_id", p.native_name '
        f"{_DUE_MARKS} "
        "ORDER BY m.next_lookup_at, t.id LIMIT %s",
        (limit,),
    ).fetchall()
    conn.commit()
    names = load_names(conn)
    conn.commit()
    for release_id, isbn, number, publisher_id, publisher_name in rows:
        try:
            cands = client.isbn_search(isbn)
        except Unreadable:
            cands = []
        if cands is None:
            outcomes[STOPPED] += 1
            if isinstance(client.stopped, locks.LockWaitExpired):
                report.add(
                    Kind.NDL_LOCK_HELD,
                    SOURCE,
                    "",
                    detail=(
                        f"waited {round(client.stopped.waited)} s for a turn at "
                        "the NDL lock; lookups of releases awaiting NDL stay due"
                    ),
                )
                print("adds: NDL lock held; release lookups stay due", flush=True)
            break
        records = distinct_records(cands, isbn)
        if len(records) != 1:
            _call(conn, "SELECT note_release_unconfirmed(%s)", (release_id,))
            outcomes["waiting"] += 1
            continue
        (c,) = records
        _, read_volume, _ = _split(c, _read_title(c.title))
        differs = []
        if read_volume is not None and read_volume != bare_volume(number):
            differs.append(f"巻次 {number} → {read_volume}")
        if _norm(c.publisher) and publisher_id not in matching_publishers(
            c.publisher, names
        ):
            differs.append(f"出版社 {publisher_name} → {c.publisher}")
        conn.commit()
        found = {
            "release_date": _release_date(c.issued),
            "出版者": c.publisher or None,
            "シリーズ_id": _series(conn, publisher_id, c),
        }
        try:
            _call(conn, "SELECT confirm_release(%s, %s)", (release_id, Jsonb(found)))
        except psycopg.Error as err:
            # Never leave the mark due: the same request would repeat every tick
            # and block the marks behind it. Look again in a week.
            conn.rollback()
            _call(conn, "SELECT note_release_unconfirmed(%s)", (release_id,))
            outcomes["failed"] += 1
            report.add(
                Kind.RELEASE_FAILED,
                SOURCE,
                str(release_id),
                target=isbn,
                detail=f"confirm_release refused ({err.sqlstate})",
            )
            continue
        outcomes["confirmed"] += 1
        report.add(Kind.RELEASE_CONFIRMED, SOURCE, str(release_id), target=isbn)
        if differs:
            report.add(
                Kind.RELEASE_DIFFERS,
                SOURCE,
                str(release_id),
                target=isbn,
                detail="; ".join(differs) + " (the owner's values stand)",
            )
    if outcomes:
        print(
            "adds: releases "
            + ", ".join(f"{n} {k}" for k, n in sorted(outcomes.items())),
            flush=True,
        )
    return dict(outcomes)
