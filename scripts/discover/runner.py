"""One discovery run (design D7, D8; spec ingestion/discovery).

Phases, in order, on one connection and one NDL client (so one request
budget): add missing search sources, harvest JPRO, check the due searches,
then look up ISBNs for volumes without one. The report ends with a summary
line and one line per refused request, whether or not the run completed."""

from collections.abc import Callable
from datetime import UTC, datetime

import psycopg

import harvest
import ndl
import search
import series
from report import Kind, Report

SOURCE = "discover"  # report source_table of the summary and refusal lines


def _now() -> datetime:
    return datetime.now(UTC)


def run(
    conn: psycopg.Connection,
    client: ndl.Client,
    report: Report,
    now: Callable[[], datetime] = _now,
) -> None:
    """Run every phase. The summary and refusal lines are added even when a
    phase raises (the exception still propagates)."""
    tally = harvest.Tally()
    try:
        search.ensure_sources(conn, report)
        runs = series.load_runs(conn)
        known, seen = series.load_known_isbns(conn)
        conn.commit()
        harvest.harvest(conn, client, runs, known, seen, report, tally, now)
        search.check_sources(conn, client, runs, known, seen, report, tally)
        ndl.run(conn, client, report, None, skip_recent=True)
    finally:
        summarize(client, report, tally)


def summarize(client: ndl.Client, report: Report, tally: harvest.Tally) -> None:
    report.add(
        Kind.SUMMARY,
        SOURCE,
        "",
        detail=(
            f"created {tally.created}, seen {tally.seen}, "
            f"unmatched {tally.unmatched}, no-isbn {tally.no_isbn}, "
            f"reviewed {tally.reviewed}, awaiting-isbn {tally.awaiting}; "
            f"requests {client.requests_made}, refusals {len(client.refusals)}"
        ),
    )
    for refusal in client.refusals:
        status = "no reply" if refusal.status is None else refusal.status
        retry = refusal.retry_after or "none"
        report.add(
            Kind.REQUEST_FAILED,
            SOURCE,
            "",
            target=refusal.url,
            detail=f"NDL answered {status} (retry-after {retry})",
        )
