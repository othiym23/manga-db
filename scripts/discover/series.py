"""Followed series, their edition runs, and classifying a record against them.

Design D2 (openspec/changes/discovery-workers): a followed series is a
Japanese 表現形 whose 著作 is neither 完結 nor 打ち切り; a run is its 巻 of one
edition_type. classify is pure; load_runs and load_known_isbns read the
database.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import psycopg

import isbn as isbn_mod
import ndl
from ndl import Candidate

# Edition marker in a title -> edition_type. 新版 (revised edition) is still
# stripped and reported by ndl.match_title, but no edition_type is it, so it
# names no run and the record goes to review.
MARKER_EDITION = {
    "新装版": "新装版",
    "文庫版": "文庫版",
    "完全版": "完全版",
    "愛蔵版": "愛蔵版",
}


@dataclass(frozen=True)
class Run:
    expression_id: int
    edition_type: str
    work_title: str
    volumes: frozenset[str]  # normalized 巻次 already held
    latest_manifestation_id: int
    publisher_id: int
    publisher_name: str
    adult: bool
    series_ids: tuple[int, ...]
    # Every edition_type among the 表現形's 巻, whatever the publisher and
    # whether or not the 巻 has a 体現形: "the only run" means one of these.
    edition_types: frozenset[str]
    # Normalized 巻次 of this run's 巻 that have a 体現形 without an ISBN:
    # only those await one (spec "A volume known without its ISBN is not
    # duplicated").
    volumes_awaiting_isbn: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Outcome:
    kind: Literal[
        "unmatched",
        "no-isbn",
        "seen",
        "known-isbn",
        "known-awaiting-isbn",
        "review",
        "create",
    ]
    run: Run | None
    volume: str | None
    isbn: str | None
    detail: str


_LATEST = """
SELECT DISTINCT ON (e.id, k.edition_type)
    e.id, k.edition_type, w.title, t.id, t."出版社_id", p.native_name,
    t."成年コミック",
    ARRAY(
        SELECT s."シリーズ_id" FROM "体現形_シリーズ" AS s
        WHERE s."体現形_id" = t.id ORDER BY s."シリーズ_id"
    )
FROM "体現形" AS t
INNER JOIN "巻" AS k ON k.id = t."巻_id"
INNER JOIN "表現形" AS e ON e.id = k."表現形_id"
INNER JOIN "著作" AS w ON w.id = e."著作_id"
INNER JOIN "出版社" AS p ON p.id = t."出版社_id"
WHERE e.language = 'ja' AND w."連載状況" NOT IN ('完結', '打ち切り')
ORDER BY e.id, k.edition_type,
    t.release_date DESC NULLS LAST, k."巻次" DESC, t.id DESC
"""

_VOLUMES = """
SELECT k."表現形_id", k.edition_type, k."巻次",
    EXISTS (
        SELECT 1 FROM "体現形" AS t WHERE t."巻_id" = k.id AND t.isbn IS NULL
    )
FROM "巻" AS k
"""


def load_runs(conn: psycopg.Connection) -> list[Run]:
    """One Run per edition run of each followed series that has a 体現形."""
    held: dict[tuple[int, str], set[str]] = {}
    awaiting: dict[tuple[int, str], set[str]] = {}
    editions: dict[int, set[str]] = {}
    for expr, edition, number, without_isbn in conn.execute(_VOLUMES):
        held.setdefault((expr, edition), set()).add(ndl.bare_volume(number))
        if without_isbn:
            awaiting.setdefault((expr, edition), set()).add(ndl.bare_volume(number))
        editions.setdefault(expr, set()).add(edition)
    return [
        Run(
            expr,
            edition,
            title,
            frozenset(held.get((expr, edition), ())),
            tid,
            pid,
            pname,
            adult,
            tuple(sids),
            frozenset(editions[expr]),
            frozenset(awaiting.get((expr, edition), ())),
        )
        for expr, edition, title, tid, pid, pname, adult, sids in conn.execute(
            _LATEST
        ).fetchall()
    ]


def load_known_isbns(conn: psycopg.Connection) -> tuple[set[str], set[str]]:
    """(ISBNs on 体現形, ISBNs seen through ndl_search)."""
    manifested = {
        r[0] for r in conn.execute('SELECT isbn FROM "体現形" WHERE isbn IS NOT NULL')
    }
    seen = {
        r[0]
        for r in conn.execute(
            "SELECT identifier FROM seen_identifier WHERE source_kind = 'ndl_search'"
        )
    }
    return manifested, seen


def _out(kind, run=None, volume=None, isbn=None, detail="") -> Outcome:
    return Outcome(kind, run, volume, isbn, detail)


def classify(
    record: Candidate,
    runs: Sequence[Run],
    isbns_on_manifestations: set[str],
    seen: set[str],
) -> Outcome:
    """Decide what to do with one record (design D2's order)."""
    matched = [
        (run, tm)
        for run in runs
        if (tm := ndl.match_title(record, run.work_title)).kind != "other"
        if ndl._publisher_matches(record.publisher, run.publisher_name)
    ]
    if not matched:
        return _out(
            "unmatched", detail="no followed series matches title and publisher"
        )
    isbns = sorted(n for i in record.isbns if (n := isbn_mod.normalize(i)))
    if not isbns:
        return _out("no-isbn", detail="the record carries no valid ISBN")
    if any(n in isbns_on_manifestations for n in isbns):
        return _out("known-isbn", isbn=isbns[0], detail="ISBN is on a 体現形")
    if any(n in seen for n in isbns):
        return _out("seen", isbn=isbns[0], detail="ISBN already seen")
    marker = matched[0][1].edition_marker
    if marker is not None:
        wanted = MARKER_EDITION.get(marker)
        chosen = [m for m in matched if m[0].edition_type == wanted]
        if len(chosen) != 1:
            if wanted is None:
                why = "it names no edition run"
            elif not chosen:
                why = f"the series has no {wanted} run"
            else:
                why = f"{len(chosen)} {wanted} runs match"
            return _out(
                "review",
                volume=matched[0][1].volume,
                isbn=isbns[0],
                detail=f"marker {marker}, but {why}",
            )
    elif len(matched) != 1 or len(matched[0][0].edition_types) != 1:
        return _out(
            "review",
            volume=matched[0][1].volume,
            isbn=isbns[0],
            detail="the series has several edition runs and the title names none",
        )
    else:
        chosen = matched
    run, tm = chosen[0]
    if tm.spinoff_subtitle is not None:
        return _out(
            "review",
            run,
            isbn=isbns[0],
            detail=f"subtitle suggests a spin-off: {tm.spinoff_subtitle}",
        )
    if tm.kind == "unreadable":
        return _out(
            "review", run, isbn=isbns[0], detail="the title gives no readable volume"
        )
    if tm.volume in {ndl.bare_volume(v) for v in run.volumes}:
        if not ndl._is_plain(record):
            why = f"special edition of an existing volume ({record.edition})"
        elif tm.volume not in {ndl.bare_volume(v) for v in run.volumes_awaiting_isbn}:
            why = "another ISBN for an existing volume"
        else:
            return _out(
                "known-awaiting-isbn",
                run,
                tm.volume,
                isbns[0],
                f"volume {tm.volume} is already in the run",
            )
        return _out("review", run, tm.volume, isbns[0], f"volume {tm.volume}: {why}")
    if not ndl._is_plain(record):
        return _out(
            "review", run, tm.volume, isbns[0], f"edition {record.edition}, not 通常版"
        )
    return _out("create", run, tm.volume, isbns[0])
