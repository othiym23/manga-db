"""The cover_fetch queue: claim a request, record the answer, clean up, and
the serve loop (cover-attach D4, D5).

cover_fetcher runs at SERIALIZABLE (ADR-007), so each transaction is retried
on a serialization failure. The package stays self-contained (the fetcher's
image copies scripts/fetch alone), so the retry is its own, the same shape as
scripts/load/db.py's.
"""

import sys
from collections.abc import Callable
from typing import NoReturn

import psycopg

from . import guard

MAX_ATTEMPTS = 4
WAIT_S = 30  # a missed notification is picked up this late at worst


def _retry[T](conn: psycopg.Connection, work: Callable[[], T]) -> T:
    """Run work (one transaction on conn) again on SQLSTATE 40001."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with conn.transaction():
                return work()
        except psycopg.errors.SerializationFailure:
            if attempt == MAX_ATTEMPTS:
                raise
            print(f"serialization failure, retry {attempt}", file=sys.stderr)
    raise AssertionError("unreachable")


def claim(conn: psycopg.Connection) -> tuple[int, str] | None:
    """Mark the oldest pending request fetching and return (id, url), or None.
    A request left fetching over 2 minutes (a crash) is made pending first."""

    def work():
        conn.execute(
            "UPDATE cover_fetch SET state = 'pending', claimed_at = NULL"
            " WHERE state = 'fetching' AND claimed_at < now() - interval '2 minutes'"
        )
        row = conn.execute(
            "UPDATE cover_fetch SET state = 'fetching', claimed_at = now()"
            " WHERE id = (SELECT id FROM cover_fetch WHERE state = 'pending'"
            " ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1)"
            " RETURNING id, url"
        ).fetchone()
        return (row[0], row[1]) if row else None

    return _retry(conn, work)


def finish(
    conn: psycopg.Connection, id: int, result: guard.Fetched | guard.Refused
) -> None:  # noqa: A002
    """Record the bytes or the refusal. A request the page has deleted, or
    one reclaimed meanwhile, is left alone."""
    if isinstance(result, guard.Fetched):
        sql = (
            "UPDATE cover_fetch SET state = 'done', bytes = %s, mime = %s,"
            " byte_size = %s, final_url = %s, finished_at = now()"
            " WHERE id = %s AND state = 'fetching'"
        )
        params = [result.bytes, result.mime, len(result.bytes), result.final_url, id]
    else:
        sql = (
            "UPDATE cover_fetch SET state = 'refused',"
            " refusal = %s::cover_fetch_refusal, http_status = %s, finished_at = now()"
            " WHERE id = %s AND state = 'fetching'"
        )
        params = [result.reason, result.http_status, id]
    _retry(conn, lambda: conn.execute(sql, params))


def clean(conn: psycopg.Connection) -> int:
    """Delete requests finished more than a day ago; return how many."""
    return _retry(
        conn,
        lambda: (
            conn.execute(
                "DELETE FROM cover_fetch WHERE finished_at < now() - interval '1 day'"
            ).rowcount
        ),
    )


def drain(
    conn: psycopg.Connection, *, allow_loopback: bool, loopback_to: str | None = None
) -> None:
    """Clean up, then claim and fetch until nothing is pending."""
    clean(conn)
    while (job := claim(conn)) is not None:
        id_, url = job
        try:
            result = guard.fetch(
                url, allow_loopback=allow_loopback, loopback_to=loopback_to
            )
        except Exception as e:  # one bad request must not stop the service
            print(f"cover_fetch {id_}: {type(e).__name__}", file=sys.stderr)
            result = guard.Refused("network")
        finish(conn, id_, result)
        what = (
            f"done, {len(result.bytes)} bytes {result.mime}"
            if isinstance(result, guard.Fetched)
            else f"refused, {result.reason}"
            + (f" ({result.http_status})" if result.http_status else "")
        )
        print(f"cover_fetch {id_}: {what}", flush=True)


def serve(
    dsn: str, *, allow_loopback: bool, loopback_to: str | None = None
) -> NoReturn:
    """LISTEN on cover_fetch; drain the queue at start, on each notification,
    and at least every WAIT_S seconds. Never returns; a database failure
    raises, and the container restarts it."""
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("LISTEN cover_fetch")
        while True:
            drain(conn, allow_loopback=allow_loopback, loopback_to=loopback_to)
            for _ in conn.notifies(timeout=WAIT_S, stop_after=1):
                pass
