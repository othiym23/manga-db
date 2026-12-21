"""One discovery run (design D7, D8; spec ingestion/discovery).

Phases, in order, on one connection and one NDL client (so one request
budget): add missing search sources, harvest JPRO, check the due searches,
then look up ISBNs for volumes without one. The report ends with a summary
line, one line per refused request, and a line for a stop by a wait (a turn
not obtained, NDL's wait too long), whether or not the run completed."""

from collections.abc import Callable
from datetime import UTC, datetime

import psycopg

import harvest
import locks
import ndl
import search
import series
from publisher_names import load_names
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
    # The run's row exists before the first origin names it (the discover CLI's
    # gate has a run; a bare LocalGate has none).
    gate_run = getattr(client.gate, "run", None)
    if gate_run is None:
        raise RuntimeError("the discovery run needs a gate with an NDL run")
    run_id = gate_run.ensure()
    try:
        search.ensure_sources(conn, report)
        runs = series.load_runs(conn)
        known, seen = series.load_known_isbns(conn)
        names = load_names(conn)
        conn.commit()
        harvest.harvest(
            conn, client, runs, known, seen, names, report, tally, now, run_id
        )
        search.check_sources(
            conn, client, runs, known, seen, names, report, tally, run_id
        )
        ndl.run(conn, client, report, None, skip_recent=True)
    finally:
        summarize(client, report, tally)


def stopped(client: ndl.Client, report: Report, *, first: bool = False) -> None:
    """The report line for a run stopped by a wait (#237, design D6): its
    first turn, or a later one, not obtained within the gate's wait
    (ndl-lock-held), or NDL's shared wait longer than the run allows
    (request-failed). Nothing when the run was not stopped by a wait."""
    stop = client.stopped
    if isinstance(stop, locks.LockWaitExpired):
        minutes = round(stop.waited / 60)
        if first:
            detail = (
                f"waited {minutes} min for the NDL lock held by another NDL "
                "client; nothing was requested"
            )
        else:
            detail = (
                f"waited {minutes} min for a turn at the NDL lock after "
                f"{client.requests_made} requests; no further requests"
            )
        report.add(Kind.NDL_LOCK_HELD, SOURCE, "", detail=detail)
    elif isinstance(stop, locks.NdlWaitTooLong):
        until = stop.until.astimezone(UTC).strftime("%Y-%m-%dT%H:%M")
        bound = round((client.max_retry_after or 0) / 60)
        report.add(
            Kind.REQUEST_FAILED,
            SOURCE,
            "",
            target=ndl.ENDPOINT,
            detail=(
                f"NDL asked every client to wait until {until}Z "
                f"({round(stop.seconds / 60)} min), longer than the run's "
                f"{bound} min; no further requests"
            ),
        )


def summarize(client: ndl.Client, report: Report, tally: harvest.Tally) -> None:
    report.add(
        Kind.SUMMARY,
        SOURCE,
        "",
        detail=(
            f"created {tally.created}, seen {tally.seen}, "
            f"unmatched {tally.unmatched}, no-isbn {tally.no_isbn}, "
            f"reviewed {tally.reviewed}, awaiting-isbn {tally.awaiting}, "
            f"variants {tally.variants}; "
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
    stopped(client, report)
