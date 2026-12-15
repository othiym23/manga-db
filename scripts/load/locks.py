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

Every ndl.Client asks a gate before each request (#237, design D3); LocalGate
is the in-memory one it has by default, with no lock and no records.
"""

import contextlib
from collections.abc import Iterator
from contextlib import AbstractContextManager
from datetime import datetime, timedelta
from typing import Any, Literal

import psycopg

AUTHORITY = "load:authority"
NDL = "ndl"
NDL_LOADERS = "ndl:loaders"

TURN = 3  # successful requests per turn at the NDL lock (#237, design D2)
# The shared wait after a refusal, indexed by the shared streak of refusals;
# the last step repeats (design D5).
PAUSE_STEPS = (60.0, 120.0, 240.0)

# What one request came to, as Client.get reports it to its gate: a readable
# 200, a 429, another status, no reply at all, or a 200 that cannot be read.
Outcome = Literal["ok", "429", "status", "no-reply", "unreadable"]


class LockWaitExpired(Exception):
    """The NDL lock stayed held past the client's bound on a wait (design D6)."""

    def __init__(self, waited: float) -> None:
        super().__init__(f"waited {waited:.0f} s for the NDL lock")
        self.waited = waited


class NdlWaitTooLong(Exception):
    """NDL's shared wait ends further off than the client waits (design D5)."""

    def __init__(self, until: datetime, seconds: float) -> None:
        super().__init__(f"NDL asked to wait {seconds:.0f} s, until {until}")
        self.until = until
        self.seconds = seconds


class LocalGate:
    """The gate an ndl.Client has when no other is given: no lock and no
    records, only the shared wait, kept in memory for this one client (#237).

    The wait and the streak of refusals are read on the client's own clock, and
    the steps are the client's backoff: a refusal sets not_before to
    max(not_before, now + max(step, Retry-After)), the last step repeating and
    no steps meaning no wait beyond Retry-After; any `ok` ends the streak; a
    200 that cannot be read sets no wait. before_request sleeps the rest of the
    wait through the client's own sleep, so a fake sleep in a test applies, or
    raises NdlWaitTooLong when it is longer than client.max_retry_after."""

    def __init__(self) -> None:
        self.not_before: float | None = None
        self.streak = 0

    def _left(self, client: Any) -> float:
        if self.not_before is None:
            return 0.0
        return max(0.0, self.not_before - client._clock())

    def before_request(self, client: Any) -> None:
        left = self._left(client)
        if left <= 0:
            return
        bound = client.max_retry_after
        if bound is not None and left > bound:
            raise NdlWaitTooLong(client._now() + timedelta(seconds=left), left)
        client._sleep(left)

    def after_request(
        self, client: Any, outcome: Outcome, retry_after: float | None = None
    ) -> float:
        if outcome == "ok":
            self.streak = 0
            return 0.0
        if outcome == "unreadable":
            return 0.0
        steps = client.backoff
        step = steps[min(self.streak, len(steps) - 1)] if steps else 0.0
        self.streak += 1
        until = client._clock() + max(step, retry_after or 0.0)
        if self.not_before is None or until > self.not_before:
            self.not_before = until
        return self._left(client)

    def whole(self) -> AbstractContextManager[None]:
        """No turns to keep whole without a lock."""
        return contextlib.nullcontext()

    def close(self, ended_by: str = "done") -> None:
        """Nothing is held or recorded, so nothing to end."""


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
