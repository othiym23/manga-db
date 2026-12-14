"""Named, session-level Postgres advisory locks for runs that must not overlap.

A run takes its lock on a database connection and holds it for the life of
that connection, or until it unlocks: Postgres releases a session-level
advisory lock when the session ends, so a crash or a dropped tunnel frees it
too.

AUTHORITY keeps two load:authority runs apart (#193): taken with try_lock on
the run's data connection, it makes a second run exit at once.

NDL is the NDL lock (#216; spec ingestion/discovery, design D1-D3): whoever
holds it may send NDL requests. It lives on a lock connection of its own
(connect), never on a data connection, so a wait never sits inside a
SERIALIZABLE transaction. The discovery worker queues for it with lock (a
blocking take, bounded by a timeout) and holds it for its whole run. The
loaders take it one unit at a time through Turns, and queue on NDL_LOADERS
first so that they take turns among themselves; the worker never takes
NDL_LOADERS, so it is served ahead of any loader's next unit.
"""

import contextlib
from collections.abc import Iterator
from typing import Any

import psycopg

AUTHORITY = "load:authority"
NDL = "ndl"
NDL_LOADERS = "ndl:loaders"


def connect(dsn: str) -> psycopg.Connection:
    """A connection for holding locks: autocommit, read committed, and never
    written through (design D2)."""
    conn = psycopg.connect(dsn, autocommit=True)
    conn.execute("SET default_transaction_isolation = 'read committed'")
    return conn


def try_lock(conn: psycopg.Connection, name: str) -> bool:
    """Take the advisory lock called name for this session; False if another
    session holds it or one is queued for it. Never waits."""
    row = conn.execute(
        "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))", (name,)
    ).fetchone()
    if not conn.autocommit:
        conn.commit()
    return bool(row and row[0])


def lock(conn: psycopg.Connection, name: str, timeout: float | None = None) -> bool:
    """Wait for the advisory lock called name and take it for this session.

    With a timeout (seconds), give up after it and return False; without one,
    wait for as long as it takes. Both timeouts are set for this one
    transaction, so a role's default lock_timeout or statement_timeout can
    neither cut an unbounded wait short nor stretch a bounded one. A Ctrl-C
    raises KeyboardInterrupt, and psycopg cancels the server-side wait."""
    limit = "0" if timeout is None else f"{max(1, round(timeout * 1000))}ms"
    try:
        with conn.transaction():
            conn.execute(
                "SELECT set_config('lock_timeout', %s, true), "
                "set_config('statement_timeout', '0', true)",
                (limit,),
            )
            conn.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (name,))
    except psycopg.errors.LockNotAvailable:
        return False
    return True


def unlock(conn: psycopg.Connection, name: str) -> bool:
    """Release one hold of the advisory lock called name; False if this
    session did not hold it."""
    row = conn.execute(
        "SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (name,)
    ).fetchone()
    if not conn.autocommit:
        conn.commit()
    return bool(row and row[0])


class Turns:
    """A loader's gate around one unit of NDL work: `with turns(): ...`.

    Entry takes NDL_LOADERS, then NDL, on the lock connection conn. If either
    is held (or queued for), it shows the wait on the progress line
    (begin_wait/end_wait) and waits with no time limit. It logs one line when
    it holds NDL and one when it lets go (lock_taken/lock_released). Every entry calls
    client.space_from_now(), so the first request starts the client's spacing
    after the take: another client may have taken the lock, sent its last
    request and freed it while this one was outside (design D5). The cost is
    small, because the client's last-request time is set when a request ends:
    the extra wait is about the time spent outside the lock. Exit releases NDL,
    then NDL_LOADERS; an unlock error does not replace an exception already
    propagating (closing the connection frees the locks)."""

    def __init__(self, conn: psycopg.Connection, client: Any, progress: Any = None):
        self.conn = conn
        self.client = client
        self.progress = progress

    @contextlib.contextmanager
    def __call__(self) -> Iterator[None]:
        waited = False
        held: list[str] = []
        try:
            for key in (NDL_LOADERS, NDL):
                if not try_lock(self.conn, key):
                    if not waited and self.progress is not None:
                        self.progress.begin_wait()
                    waited = True
                    lock(self.conn, key)
                held.append(key)
            if waited and self.progress is not None:
                self.progress.end_wait()
            if self.progress is not None:
                self.progress.lock_taken()
            self.client.space_from_now()
            yield
        except BaseException:
            _unlock_all(self.conn, held, quiet=True)
            self._released(held)
            raise
        else:
            _unlock_all(self.conn, held, quiet=False)
            self._released(held)

    def _released(self, held: list[str]) -> None:
        if self.progress is not None and NDL in held:
            self.progress.lock_released()


def _unlock_all(conn: psycopg.Connection, held: list[str], *, quiet: bool) -> None:
    """Release held in reverse order. When quiet (an exception is already
    propagating), a database error is dropped so it cannot replace it, e.g. a
    KeyboardInterrupt; the connection's close frees the locks anyway."""
    for key in reversed(held):
        try:
            unlock(conn, key)
        except psycopg.Error:
            if not quiet:
                raise
