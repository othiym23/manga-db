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
    _publisher_matches,
    _spinoff_subtitle,
    _strip_marker,
    bare_volume,
    volume_of,
)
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
class Add:
    id: int
    isbn: str | None
    title: str | None
    publisher_id: int | None = None  # the owner's choice among several 出版社


# Queued adds, and adds whose next_retry_at has come (a not_found add, one
# interval after its last miss: add_retry_interval(), D7 step 10). No other
# kept reason is retried. A withdrawn add is neither.
_DUE = (
    "FROM shop_add_state AS s "
    "LEFT JOIN shop_add_publisher_choice AS c ON c.shop_add_id = s.shop_add_id "
    "WHERE s.state = 'queued' OR s.next_retry_at <= now()"
)


def has_work(conn: psycopg.Connection) -> bool:
    found = conn.execute(f"SELECT EXISTS (SELECT 1 {_DUE})").fetchone()[0]
    conn.commit()
    return bool(found)


def due_adds(conn: psycopg.Connection, limit: int = LIMIT) -> list[Add]:
    rows = conn.execute(
        f'SELECT s.shop_add_id, s.isbn, s.title, c."出版社_id" {_DUE} '
        "ORDER BY s.created_at, s.shop_add_id LIMIT %(limit)s",
        {"limit": limit},
    ).fetchall()
    conn.commit()
    return [Add(*row) for row in rows]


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
    """A decision to keep the add: reason and detail for keep_add, and found,
    the one record read for it ({title, creators, 出版者}), when there was one."""

    def __init__(
        self,
        reason: str,
        detail: str | None = None,
        publishers: list[int] | None = None,
    ):
        super().__init__(reason)
        self.reason, self.detail, self.publishers = reason, detail, publishers
        self.found: dict[str, Any] | None = None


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


def _one_publisher(
    conn: psycopg.Connection, c: Candidate, chosen: int | None = None
) -> int:
    """D7 step 5: the one 出版社 the record names. Never creates one. chosen:
    the owner's pick among several, used without reading 出版社."""
    if chosen is not None:
        return chosen
    ids = [
        pid
        for pid, name in conn.execute('SELECT id, native_name FROM "出版社"')
        if _publisher_matches(c.publisher, name)
    ]
    if not ids:
        raise _Keep("unknown_publisher", c.publisher)
    if len(ids) > 1:
        raise _Keep("ambiguous", f"{len(ids)} publishers", publishers=ids)
    return ids[0]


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
    conn: psycopg.Connection, work_id: int, number: str, edition: str
) -> str:
    """The 巻次 to write under the 著作's ja 表現形 (apply_add's choice): an
    existing 巻's when its number matches, else number. D7 step 7: a matching
    巻 whose 体現形 of the same 版表示 has no ISBN is the owner's to link."""
    rows = conn.execute(
        'SELECT k."巻次", t."版表示", t.isbn FROM "巻" AS k '
        'LEFT JOIN "体現形" AS t ON t."巻_id" = k.id '
        "WHERE k.edition_type = '単行本' AND k.\"表現形_id\" = ("
        '  SELECT h.id FROM "表現形" AS h '
        "  WHERE h.\"著作_id\" = %s AND h.language = 'ja' "
        "  ORDER BY h.is_original DESC, h.id LIMIT 1)",
        (work_id,),
    ).fetchall()
    same = [r for r in rows if bare_volume(r[0]) == number]
    if any(r[1] is not None and r[1] == edition and r[2] is None for r in same):
        raise _Keep("ambiguous", "volume exists without ISBN")
    return same[0][0] if same else number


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
    conn: psycopg.Connection, c: Candidate, publisher_id: int | None = None
) -> dict[str, Any]:
    """apply_add's volume argument for the record (D7 steps 5-8), or _Keep.
    Reads only; runs inside the caller's transaction."""
    publisher_id = _one_publisher(conn, c, publisher_id)
    t = _read_title(c.title)
    if t.marker in _EDITION_TYPES:
        raise _Keep("ambiguous", f"edition {t.marker}")
    subtitle = unicodedata.normalize("NFKC", t.subtitle or "")
    if _spinoff_subtitle(subtitle):
        raise _Keep("ambiguous", f"spin-off: {t.subtitle}")
    matched = _one_work(conn, c, t)
    edition = c.edition or "通常版"
    volume: dict[str, Any] = {
        "版表示": edition,
        "出版社_id": publisher_id,
        "出版者": c.publisher or None,
        "release_date": _release_date(c.issued),
        "シリーズ_id": _series(conn, publisher_id, c),
    }
    if matched is not None:
        work_id, number = matched
        if _confirmed(conn, work_id, c, frozenset({publisher_id})) is None:
            raise _Keep("ambiguous", "work unconfirmed")
        if number is None:
            raise _Keep("ambiguous", "no volume")
        volume["著作_id"] = work_id
        volume["巻次"] = _existing_volume(conn, work_id, number, edition)
        return volume
    # A new 著作, titled as published, its volume split off only by _split.
    title, number, unclear = _split(c, t)
    if unclear:
        raise _Keep("ambiguous", "volume unclear")
    # A new 著作: works.access_point_base's form, `<first creator>. <title>`,
    # or the title alone without a creator; qualified on collision.
    creator = creator_name(c.creators[0]) if c.creators else ""
    base = f"{creator}. {title}" if creator else title
    work_ap = access_points.assign({"": base}, _taken(conn, "著作"))[""]
    expression_ap = access_points.assign(
        {"": f"{work_ap}. {LANGUAGE}"}, _taken(conn, "表現形")
    )[""]
    reading = c.title_reading
    volume |= {
        "title": title,
        "読み": reading if reading and _KATAKANA.fullmatch(reading) else None,
        "著作_ap": work_ap,
        "表現形_ap": expression_ap,
        # No readable volume: a one-shot (Gate 2, owner decision 2).
        "巻次": number or "1",
    }
    return volume


def _keep(
    conn: psycopg.Connection,
    add: Add,
    reason: str,
    detail: str | None,
    publishers: list[int] | None = None,
    found: dict[str, Any] | None = None,
) -> None:
    """keep_add; found None removes any record stored with the add."""
    conn.execute(
        "SELECT keep_add(%s, %s::shop_add_kept_reason, %s, %s::integer[], %s)",
        (add.id, reason, detail, publishers, None if found is None else Jsonb(found)),
    )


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


def _write(conn: psycopg.Connection, add: Add, decide: Any) -> tuple[str, str | None]:
    """Run decide (returning a volume for apply_add, None for none, or raising
    _Keep) and its write in one transaction, committed; retried on 40001.
    (outcome, detail)."""

    def work() -> tuple[str, str | None]:
        try:
            volume = decide()
        except _Keep as keep:
            _keep(conn, add, keep.reason, keep.detail, keep.publishers, keep.found)
            # The owner may have withdrawn the add during the lookup: keep_add
            # then wrote nothing, and the add is withdrawn (ruling R2).
            outcome = _outcome(conn, add, None)
            conn.commit()
            if outcome == WITHDRAWN:
                return WITHDRAWN, None
            return keep.reason, keep.detail
        copy = conn.execute(
            "SELECT apply_add(%s, %s)",
            (add.id, None if volume is None else Jsonb(volume)),
        ).fetchone()[0]
        outcome = _outcome(conn, add, copy)
        conn.commit()
        return outcome, None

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
        return "ambiguous", detail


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
        outcome, detail = _write(conn, add, _raise(_Keep("title_only")))
    elif _tracked(conn, add.isbn):
        # D6 step 2: apply_add decides want or already_tracked; no request.
        outcome, detail = _write(conn, add, lambda: None)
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
            decide = _decision(conn, add.isbn, cands, add.publisher_id)
        outcome, detail = _write(conn, add, decide)
    kind = Kind.ADD_ADDED if outcome == ADDED else Kind.ADD_KEPT
    report.add(
        kind,
        SOURCE,
        str(add.id),
        target=add.isbn or "",
        detail=outcome if detail is None else f"{outcome}: {detail}",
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
    publisher_id: int | None = None,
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

    def decide() -> dict[str, Any]:
        try:
            return describe(conn, record, publisher_id)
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
