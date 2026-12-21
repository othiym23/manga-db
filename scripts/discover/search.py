"""The monthly NDL search per followed series (design D4; spec
ingestion/discovery "Followed series have a monthly NDL search").

ensure_sources gives each followed 表現形 one ndl_search source whose locator
is `title=<著作 title>&publisher=<latest 出版社.native_name>`. The latest
体現形 is the newest by release date over all the 表現形's edition runs; on a
tie the run earlier in the edition_type enum wins, then the higher 巻次, then
the higher id. check_sources searches each due source once and acts on every
result against all runs, since a record can belong to any followed series.

Deliberate (owner, 2026-12-13, #117): results are classified against every
followed series, not only the searched one. That costs no extra requests, and a
record matching two followed series goes to review (series.classify) instead of
being filed silently under the searched series. The archived design D4's
"restricted to the source's series" was wrong; the main spec never said it.
"""

from dataclasses import dataclass
from datetime import timedelta

import psycopg

import create
import harvest
from ndl import Client
from report import Kind, Report
from series import Run, classify

MONTHLY = timedelta(days=30)
KIND = "ndl_search"
_PUBLISHER = "&publisher="

# Not a magazine (a 著作 with a magazine_details row, ADR-001 §14): its
# issues have no ISBN and NDL's title search can't match a 月号. The
# magazine_details row marks a magazine even before its first issue is
# catalogued, which a test on its 巻' edition_type would miss
# (shop-magazines D15).
_FOLLOWED = """
SELECT DISTINCT ON (e.id) e.id, w.title, p.native_name
FROM "表現形" AS e
INNER JOIN "著作" AS w ON w.id = e."著作_id"
LEFT JOIN "巻" AS k ON k."表現形_id" = e.id
LEFT JOIN "体現形" AS t ON t."巻_id" = k.id
LEFT JOIN "出版社" AS p ON p.id = t."出版社_id"
WHERE e.language = 'ja' AND w."連載状況" NOT IN ('完結', '打ち切り')
  AND NOT EXISTS (SELECT 1 FROM magazine_details AS m WHERE m."著作_id" = w.id)
  AND NOT EXISTS (
    SELECT 1 FROM discovery_source AS s
    WHERE s."表現形_id" = e.id AND s.kind = 'ndl_search'
  )
ORDER BY e.id, t.id IS NULL, t.release_date DESC NULLS LAST,
    k.edition_type, k."巻次" DESC, t.id DESC
"""


@dataclass(frozen=True)
class Source:
    id: int
    expression_id: int
    title: str
    publisher: str


def parse_locator(locator: str) -> tuple[str, str]:
    """Split on the first `&publisher=` (a title may hold `&`), drop `title=`."""
    # A title holding the literal "&publisher=" would mis-split here.
    title, _, publisher = locator.partition(_PUBLISHER)
    return title.removeprefix("title="), publisher


def ensure_sources(conn: psycopg.Connection, report: Report) -> int:
    """Insert the missing ndl_search sources; return how many were added."""
    added = 0
    for expression_id, title, publisher in conn.execute(_FOLLOWED).fetchall():
        if publisher is None:
            report.add(
                Kind.DISCOVERY_REVIEW,
                KIND,
                "",
                target=title,
                detail=f"表現形 {expression_id} has no 体現形, so no publisher "
                "to search with",
            )
            continue
        conn.execute(
            'INSERT INTO discovery_source ("表現形_id", kind, locator) '
            "VALUES (%s, %s, %s)",
            (expression_id, KIND, f"title={title}{_PUBLISHER}{publisher}"),
        )
        added += 1
    conn.commit()
    return added


def due_sources(conn: psycopg.Connection) -> list[Source]:
    rows = conn.execute(
        'SELECT id, "表現形_id", locator FROM due_discovery_source '
        "WHERE kind = 'ndl_search' "
        "AND (last_checked_at IS NULL OR last_checked_at < now() - %s) "
        "ORDER BY last_checked_at NULLS FIRST, id",
        (MONTHLY,),
    ).fetchall()
    conn.commit()
    return [Source(i, e, *parse_locator(loc)) for i, e, loc in rows]


def check_sources(
    conn: psycopg.Connection,
    client: Client,
    runs: list[Run],
    known: set[str],
    seen: set[str],
    names: list[tuple[int, str]],
    report: Report,
    tally: harvest.Tally,
    run_id: int,
) -> None:
    """Search each due source once; stop when the client gave up or the budget
    is spent. last_checked_at is set only after a search that returned a list."""
    for source in due_sources(conn):
        if client.gave_up or client.budget_spent:
            return
        found = client.search(source.title, source.publisher)
        if found is None and client.stopped is not None:
            return  # stopped by a wait, maybe between pages (runner reports it)
        if found is None:
            report.add(
                Kind.REQUEST_FAILED,
                KIND,
                "",
                target=source.title,
                detail=f"NDL search for {source.publisher} failed after its retries",
            )
            continue
        for record in found:
            outcome = classify(record, runs, known, seen, names)
            harvest.handle(
                conn, record, outcome, report, tally, known, seen, source=KIND,
                origin=create.Origin(run_id, "search", source.id),
            )  # fmt: skip
        conn.execute(
            "UPDATE discovery_source SET last_checked_at = now() WHERE id = %s",
            (source.id,),
        )
        conn.commit()
        report.add(
            Kind.SOURCE_CHECKED,
            KIND,
            "",
            target=source.title,
            detail=f"{len(found)} records",
        )
