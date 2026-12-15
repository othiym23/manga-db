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
SERIALIZABLE transaction.

Every NDL client holds it in turns (#237; ADR-012 §2-§4; spec
ingestion/discovery, "A run holds the NDL lock while it talks to NDL"): a
Gate takes it before a request, and lets it go after the client's TURN-th
reply read, at its first failed request, or when the client has nothing more
to send. Postgres serves the waiters of a blocking take in the order they
began to wait, so a client that ends its turn queues behind every client
already waiting: two clients alternate, three go round in turn, and no client
goes first. A refusal sets one wait in ndl_pause that every client honours
before its next turn's first request. Each run, turn and run end is recorded
on the lock connection (ADR-012 §6). LocalGate is the in-memory gate an
ndl.Client has by default, with no lock and no records. Turns and
NDL_LOADERS, the loaders' earlier gate, remain until the loaders use Gate.
"""

import contextlib
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from datetime import datetime, timedelta
from typing import Any, Literal

import psycopg
from psycopg.types.json import Jsonb

import db
from progress import span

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
    """A connection for holding locks: autocommit and read committed. Only a
    Gate's records are written through it, each in a short transaction of its
    own, never during a take (#237, design D8)."""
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


# Gate: turns at the NDL lock, the shared wait and their records (#237).


def run_key(run_id: int) -> str:
    """The advisory key a run's lock connection holds for the run's whole life;
    ndl_run_status and ndl_lock_queue hash the same text (design D9)."""
    return f"ndl:run:{run_id}"


def _record[T](conn: psycopg.Connection, work: Callable[[], T]) -> T:
    """Run work as one SERIALIZABLE transaction on the lock connection,
    retried on a serialization failure (ADR-007; design D8)."""

    def attempt() -> T:
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            return work()

    return db.retry_serializable(attempt)


class NdlRun:
    """One run of an NDL client, recorded in ndl_run no later than its first
    take; its lock connection then holds run_key(id) until it closes, which
    is how ndl_run_status tells a live run from a dead one (design D9)."""

    def __init__(
        self, lock_conn: psycopg.Connection, client: str, options: dict[str, Any]
    ) -> None:
        self.conn = lock_conn
        self.client = client  # discover, adds, load:isbn or load:authority
        self.options = options
        self.id: int | None = None
        self._ended = False

    def ensure(self) -> int:
        """Record the run once, then hold its key; its id."""
        if self.id is None:

            def insert() -> int:
                row = self.conn.execute(
                    "INSERT INTO ndl_run (client, started_at, options) "
                    "VALUES (%s, clock_timestamp(), %s) RETURNING id",
                    (self.client, Jsonb(self.options)),
                ).fetchone()
                assert row is not None
                return row[0]

            self.id = _record(self.conn, insert)
            try_lock(self.conn, run_key(self.id))
        return self.id

    def end(self, how: str) -> None:
        """Record how the run ended (ndl_run_end.how), once; nothing for a run
        never recorded."""
        if self.id is None or self._ended:
            return
        run_id = self.id
        _record(
            self.conn,
            lambda: self.conn.execute(
                "INSERT INTO ndl_run_end (run_id, ended_at, how) "
                "VALUES (%s, clock_timestamp(), %s)",
                (run_id, how),
            ),
        )
        self._ended = True


def how_ended(client: Any, exc: BaseException | None) -> str:
    """ndl_run_end.how for a run that used client and ended with exc (None
    when it ended normally)."""
    if isinstance(exc, KeyboardInterrupt):
        return "interrupted"
    if isinstance(exc, psycopg.Error):
        return "failed"
    if isinstance(client.stopped, LockWaitExpired):
        return "lock-wait-expired"
    if isinstance(client.stopped, NdlWaitTooLong):
        return "ndl-wait-too-long"
    if client.failures >= client.give_up_after:
        return "gave-up"
    return "finished"


class PrintWaits:
    """The gate's progress for the worker and the add tick: a take after a
    wait prints `<prefix>: took the NDL lock after <span>` on stdout (design
    D10); the rest of the protocol prints nothing."""

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix

    def begin_wait(self) -> None:
        pass

    def end_wait(self) -> None:
        pass

    def took(self, waited: float) -> None:
        print(f"{self.prefix}: took the NDL lock after {span(waited)}", flush=True)

    def pausing(self, until: datetime | None) -> None:
        pass


_PAUSE = """
SELECT not_before, greatest(0, extract(epoch FROM not_before - clock_timestamp()))
FROM ndl_pause WHERE service = 'ndl'
"""

# One refusal (design D5): the streak picks the step (the last repeats), the
# longer of the step and a named wait is added to the database's clock, and
# not_before never moves earlier.
_REFUSED = """
UPDATE ndl_pause SET
    not_before = greatest(
        not_before,
        clock_timestamp() + make_interval(secs => greatest(
            coalesce(
                (%(steps)s::float8[])[
                    least(refusals_in_a_row + 1, cardinality(%(steps)s::float8[]))
                ],
                0
            ),
            coalesce(%(named)s::float8, 0)
        ))
    ),
    refusals_in_a_row = refusals_in_a_row + 1,
    set_by = %(by)s,
    reason = %(reason)s
WHERE service = 'ndl'
RETURNING refusals_in_a_row,
    greatest(0, extract(epoch FROM not_before - clock_timestamp()))::float8
"""

_TAKEN = """
INSERT INTO ndl_holder (service, run_id, wait_began_at, taken_at)
SELECT 'ndl', %(run)s, coalesce(%(began)s::timestamptz, t.now), t.now
FROM (SELECT clock_timestamp() AS now) AS t
ON CONFLICT (service) DO UPDATE SET
    run_id = excluded.run_id,
    wait_began_at = excluded.wait_began_at,
    taken_at = excluded.taken_at
RETURNING wait_began_at, taken_at
"""


class Gate:
    """The gate of an ndl.Client that shares NDL with other clients (#237,
    design D3): turns at the NDL lock on lock_conn, the shared wait in
    ndl_pause, and the run's turns recorded in ndl_turn.

    take(client) queues for NDL (bounded by wait seconds, LockWaitExpired
    after it) and records the take. before_request takes, then sleeps NDL's
    shared wait once per turn, or ends the turn and raises NdlWaitTooLong when
    the wait is past client.max_retry_after. after_request counts the request:
    the TURN-th reply read ends the turn (quota) unless inside whole(), a
    refusal moves the shared wait and ends the turn, a 200 that cannot be read
    ends it with no wait. end_turn releases NDL fully, then writes the turn.
    close ends a turn in progress. Every time is read from the database's
    clock; the shared wait is slept through the client's own sleep unless
    sleep is given, so a test's fake sleep applies (F2). progress hears
    begin_wait, end_wait, took(seconds) after a wait, and pausing(until)."""

    def __init__(
        self,
        lock_conn: psycopg.Connection,
        run: NdlRun,
        *,
        wait: float | None = None,
        progress: Any = None,
        steps: tuple[float, ...] = PAUSE_STEPS,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.conn = lock_conn
        self.run = run
        self.wait = wait
        self.progress = progress
        self.steps = steps
        self._sleep = sleep
        self.held = False
        self._client: Any = None  # the client served last (F19)
        self._streak = 0  # refusals in a row, as ndl_pause had it at the take
        self._whole = 0
        self._new_turn()

    def _new_turn(self) -> None:
        self._wait_began_at: datetime | None = None
        self._taken_at: datetime | None = None
        self._paused = False  # this turn has honoured the shared wait
        self._requests = 0
        self._replies = 0

    def _pause(self) -> tuple[datetime, float]:
        row = self.conn.execute(_PAUSE).fetchone()
        assert row is not None
        return row[0], float(row[1])

    def take(self, client: Any) -> None:
        """Hold NDL for a turn, queueing if it is held; nothing if held."""
        self._client = client
        if self.held:
            return
        bound = client.max_retry_after
        if bound is not None:
            until, left = self._pause()
            if left > bound:  # not worth a place in the queue
                raise NdlWaitTooLong(until, left)
        self.run.ensure()
        began: datetime | None = None
        if not try_lock(self.conn, NDL):
            row = self.conn.execute("SELECT clock_timestamp()").fetchone()
            assert row is not None
            began = row[0]
            if self.progress is not None:
                self.progress.begin_wait()
            try:
                taken = lock(self.conn, NDL, timeout=self.wait)
            finally:
                if self.progress is not None:
                    self.progress.end_wait()
            if not taken:
                raise LockWaitExpired(self.wait or 0.0)
        self.held = True
        self._new_turn()
        run_id = self.run.id

        def holder() -> tuple[datetime, datetime, int]:
            taken_row = self.conn.execute(
                _TAKEN, {"run": run_id, "began": began}
            ).fetchone()
            streak = self.conn.execute(
                "SELECT refusals_in_a_row FROM ndl_pause WHERE service = 'ndl'"
            ).fetchone()
            assert taken_row is not None and streak is not None
            return taken_row[0], taken_row[1], streak[0]

        self._wait_began_at, self._taken_at, self._streak = _record(self.conn, holder)
        if began is not None and self.progress is not None:
            waited = (self._taken_at - self._wait_began_at).total_seconds()
            self.progress.took(waited)
        client.space_from_now()

    def before_request(self, client: Any) -> None:
        self.take(client)
        if self._paused:
            return  # only the holder moves the wait, and a refusal ends a turn
        self._paused = True
        until, left = self._pause()
        if left <= 0:
            return
        bound = client.max_retry_after
        if bound is not None and left > bound:
            self.end_turn("done")
            raise NdlWaitTooLong(until, left)
        if self.progress is not None:
            self.progress.pausing(until)
        (self._sleep or client._sleep)(left)
        if self.progress is not None:
            self.progress.pausing(None)

    def after_request(
        self, client: Any, outcome: Outcome, retry_after: float | None = None
    ) -> float:
        if not self.held:
            return 0.0  # a reply judged after its turn ended: nothing to count
        self._requests += 1
        if outcome == "ok":
            self._replies += 1
            if self._streak > 0:
                _record(
                    self.conn,
                    lambda: self.conn.execute(
                        "UPDATE ndl_pause SET refusals_in_a_row = 0 "
                        "WHERE service = 'ndl'"
                    ),
                )
                self._streak = 0
            if self._replies >= TURN and not self._whole:
                self.end_turn("quota")
            return 0.0
        if outcome == "unreadable":
            self.end_turn("unreadable")
            return 0.0
        params = {
            "steps": list(self.steps),
            "named": retry_after,
            "by": self.run.client,
            "reason": _reason(client, outcome),
        }

        def refused() -> tuple[int, float]:
            row = self.conn.execute(_REFUSED, params).fetchone()
            assert row is not None
            return row[0], row[1]

        self._streak, left = _record(self.conn, refused)
        self.end_turn(outcome)
        return left

    @contextlib.contextmanager
    def whole(self) -> Iterator[None]:
        """Keep the requests inside in one turn (an OAI-PMH list; design D3): a
        failure still ends it, and on leaving, a turn at TURN replies or more
        ends as quota."""
        self._whole += 1
        try:
            yield
        finally:
            self._whole -= 1
        if not self._whole and self.held and self._replies >= TURN:
            self.end_turn("quota")

    def end_turn(self, ended_by: str) -> None:
        """Release NDL until this session holds no count of it, then record
        the turn (ndl_turn.ended_by); nothing when not held."""
        self._end_turn(ended_by, quiet=False)

    def _end_turn(self, ended_by: str, *, quiet: bool) -> None:
        if not self.held:
            return
        self.held = False
        row = (
            self.run.id,
            self._wait_began_at,
            self._taken_at,
            self._requests,
            ended_by,
        )
        self._new_turn()
        try:
            while unlock(self.conn, NDL):
                pass
            _record(
                self.conn,
                lambda: self.conn.execute(
                    "INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, "
                    "released_at, requests, ended_by) "
                    "VALUES (%s, %s, %s, clock_timestamp(), %s, %s)",
                    row,
                ),
            )
        except psycopg.Error:
            if not quiet:
                raise

    def close(self, ended_by: str = "done") -> None:
        """End a turn in progress (done; interrupted or error while an
        exception propagates, when a database error is dropped so that it
        cannot replace it: the connection's close frees the lock), first
        reporting a 200 the client served last left unjudged (F19)."""
        quiet = ended_by in ("interrupted", "error")
        try:
            if self._client is not None:
                self._client.report_unjudged()
        except psycopg.Error:
            if not quiet:
                raise
        self._end_turn(ended_by, quiet=quiet)


def _reason(client: Any, outcome: str) -> str:
    """ndl_pause.reason for the refusal just heard: its status, or no reply,
    and the Retry-After it named, e.g. `429, Retry-After 120`."""
    refusal = client.refusals[-1] if client.refusals else None
    if refusal is None:
        return outcome
    what = "no reply" if refusal.status is None else str(refusal.status)
    if refusal.retry_after is not None:
        what += f", Retry-After {refusal.retry_after}"
    return what
