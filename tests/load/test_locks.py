"""The NDL lock, its turns, the shared wait and their records (#216, #237;
spec ingestion/discovery, ingestion/airtable-loaders; design D1-D5, D9, D11,
D12). Docker: advisory locks need a real Postgres. Nothing here calls NDL:
every client has a scripted fake session and a fake clock and sleep."""

import secrets
import signal
import threading
import time
import types
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
import requests

import locks
import ndl
from tests.load.test_ndl import Reply, Timeline


def worker_dsn(migrated_db: str) -> str:
    """Give discovery_worker a login and a random password (never printed);
    return the database's DSN for that role. As tests/discover/test_create.py
    does; that module can't be imported from here (it needs scripts/discover
    on sys.path)."""
    password = secrets.token_urlsafe(16)
    with psycopg.connect(migrated_db, autocommit=True) as admin:
        admin.execute(f"ALTER ROLE discovery_worker LOGIN PASSWORD '{password}'")
    base = psycopg.conninfo.conninfo_to_dict(migrated_db)
    base.update(user="discovery_worker", password=password)
    return psycopg.conninfo.make_conninfo(**base)


_HOLDER = """
SELECT l.pid FROM pg_locks AS l, (SELECT hashtextextended(%s, 0) AS h) AS k
WHERE l.locktype = 'advisory' AND l.objsubid = 1 AND l.granted
AND l.database = (SELECT oid FROM pg_database WHERE datname = current_database())
AND l.classid::bigint = (k.h >> 32) & 4294967295
AND l.objid::bigint = k.h & 4294967295
"""

_WAITERS = """
SELECT count(*) FROM pg_locks
WHERE locktype = 'advisory' AND NOT granted
AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
"""

URL = "https://example.test/opensearch"
OK = Reply(200, b"<x/>")


def holder_pid(observer: psycopg.Connection, name: str) -> int | None:
    """The backend pid holding the advisory lock called name, or None."""
    row = observer.execute(_HOLDER, (name,)).fetchone()
    return row[0] if row else None


def waiters(observer: psycopg.Connection) -> int:
    return observer.execute(_WAITERS).fetchone()[0]


def wait_for_waiters(observer: psycopg.Connection, n: int, timeout: float = 5.0):
    """Poll until n advisory lock requests in this database are waiting."""
    deadline = time.monotonic() + timeout
    while waiters(observer) != n:
        if time.monotonic() > deadline:
            pytest.fail(f"expected {n} advisory waiters, saw {waiters(observer)}")
        time.sleep(0.02)


class ScriptedSession:
    """A fake NDL session for one client. Each get runs on_get(n) first (a
    fence), then appends (name, n) to the shared events, then answers with the
    next of replies (an exception is raised). n counts this session's gets
    from 1."""

    def __init__(self, name, replies, events, on_get=None):
        self.name = name
        self.replies = list(replies)
        self.events = events
        self.on_get = on_get
        self.n = 0

    def get(self, url, params=None, headers=None, timeout=None):
        self.n += 1
        if self.on_get is not None:
            self.on_get(self.n)
        self.events.append((self.name, self.n))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def gate_client(
    dsn: str,
    name: str,
    session,
    client: str = "load:isbn",
    wait: float | None = None,
    **kw,
) -> tuple[ndl.Client, locks.Gate, psycopg.Connection]:
    """A real ndl.Client on a Timeline of its own (client._clock; its sleeps
    are the fake sleep's), min_interval 30, with a real Gate on a lock
    connection of its own and its run ensured. The gate sleeps through the
    client's fake sleep (Gate(sleep=None)) and prints its takes after a wait
    as PrintWaits(name). The caller closes the lock connection; kw goes to the
    client."""
    line = Timeline()
    c = ndl.Client(session, min_interval=30, sleep=line.sleep, clock=line, **kw)
    lock_conn = locks.connect(dsn)
    run = locks.NdlRun(lock_conn, client, {})
    c.gate = locks.Gate(lock_conn, run, wait=wait, progress=locks.PrintWaits(name))
    run.ensure()
    return c, c.gate, lock_conn


class Background:
    """Run fn in a thread; result holds its return value, error its exception."""

    def __init__(self, fn) -> None:
        self.result = None
        self.error: BaseException | None = None
        self.thread = threading.Thread(target=self._run, args=(fn,), daemon=True)
        self.thread.start()

    def _run(self, fn) -> None:
        try:
            self.result = fn()
        except BaseException as e:
            self.error = e

    def join(self, timeout: float) -> bool:
        self.thread.join(timeout)
        return not self.thread.is_alive()


def requesting(c: ndl.Client, gate: locks.Gate, gets: int):
    """A client's work: gets requests, each read, then the gate closed."""

    def run():
        for _ in range(gets):
            assert c.get(URL, {}) == b"<x/>"
            c.succeeded()
        gate.close()

    return run


def pause(observer: psycopg.Connection) -> tuple:
    """The shared wait: (not_before - modified_at, streak, set_by, reason)."""
    return observer.execute(
        "SELECT not_before - modified_at, refusals_in_a_row, set_by, reason "
        "FROM ndl_pause"
    ).fetchone()


def turns(observer: psycopg.Connection) -> list[tuple]:
    return observer.execute(
        "SELECT r.client, t.requests, t.ended_by FROM ndl_turn AS t "
        "INNER JOIN ndl_run AS r ON r.id = t.run_id ORDER BY t.taken_at"
    ).fetchall()


def releases_fully(dsn, name, gate, conn, errors):
    """After each release, through end_turn or close, the releasing session
    holds no count on ndl; else a message is appended to errors."""
    pid = conn.info.backend_pid
    end_turn = gate._end_turn

    def checked(ended_by, *, quiet):
        held = gate.held
        end_turn(ended_by, quiet=quiet)
        if held:
            with psycopg.connect(dsn, autocommit=True) as o:
                holders = [r[0] for r in o.execute(_HOLDER, (locks.NDL,))]
            if pid in holders:
                errors.append(f"{name} still holds ndl after its release")

    gate._end_turn = checked


@pytest.mark.docker
def test_ndl_lock_queue(migrated_db, capsys):
    events: list = []
    wc, wgate, w = gate_client(
        worker_dsn(migrated_db),
        "worker",
        ScriptedSession("W", [OK], events),
        client="discover",
        wait=0.5,
    )
    lc, lgate, t = gate_client(
        migrated_db, "loader", ScriptedSession("L", [OK, OK], events)
    )
    with (
        psycopg.connect(migrated_db, autocommit=True) as obs,
        psycopg.connect(migrated_db, autocommit=True) as h,
        w,
        t,
    ):
        # A: the worker cannot take a held lock within its bound (probe 5)...
        assert locks.try_lock(h, locks.NDL)
        started = time.monotonic()
        with pytest.raises(locks.LockWaitExpired):
            wgate.take(wc)
        assert 0.4 < time.monotonic() - started < 2.0
        assert waiters(obs) == 0
        # ...then queues; a loader's request now waits behind it (probe 2).
        wgate.wait = None
        queued = Background(lambda: wc.get(URL, {}))
        wait_for_waiters(obs, 1)
        loader = Background(lambda: lc.get(URL, {}))
        wait_for_waiters(obs, 2)
        assert events == []

        # B: the holder's release grants the queued worker, ahead of the
        # loader and of the holder's own retake (probe 4).
        assert locks.unlock(h, locks.NDL)
        assert queued.join(1.0) and queued.result == b"<x/>"
        assert locks.try_lock(h, locks.NDL) is False
        assert holder_pid(obs, locks.NDL) == w.info.backend_pid
        assert events == [("W", 1)]

        # C: the worker's release lets the loader's request go, 30 s after its
        # take however long it waited (design D4).
        lc._clock.now += 1000  # a long wait for the lock
        wgate.close()
        assert loader.join(1.0) and loader.result == b"<x/>"
        assert events == [("W", 1), ("L", 1)]
        assert lc._clock.sleeps == [30.0]
        lc.succeeded()
        lgate.close()
        # An uncontended take is spaced too (another client may have used and
        # freed the lock while this one was outside it; design D5).
        lc._clock.now += 1000
        assert lc.get(URL, {}) == b"<x/>"
        assert lc._clock.sleeps == [30.0, 30.0]
        lgate.close()
        assert holder_pid(obs, locks.NDL) is None
        # The worker's 200, never judged, was counted when its gate closed (F19).
        assert turns(obs) == [
            ("discover", 1, "done"),
            ("load:isbn", 1, "done"),
            ("load:isbn", 1, "done"),
        ]
        # Only the take after a wait is logged.
        assert capsys.readouterr().out.count("loader: took the NDL lock after") == 1

        # D: a holder whose connection ends frees the lock (probe 8).
        x = psycopg.connect(migrated_db, autocommit=True)
        assert locks.try_lock(x, locks.NDL)
        with locks.connect(worker_dsn(migrated_db)) as w2:
            waiting = Background(lambda: locks.lock(w2, locks.NDL, timeout=5))
            wait_for_waiters(obs, 1)
            x.close()
            assert waiting.join(1.0) and waiting.result is True

            # E: Ctrl-C during a blocked take cancels the server-side wait and
            # leaves the connection usable (probe 9; #215's SIGTERM path).
            def interrupt(signum, frame):
                raise KeyboardInterrupt

            previous = signal.signal(signal.SIGALRM, interrupt)
            try:
                with locks.connect(migrated_db) as y:
                    signal.setitimer(signal.ITIMER_REAL, 0.3)
                    with pytest.raises(KeyboardInterrupt):
                        locks.lock(y, locks.NDL)
                    assert waiters(obs) == 0
                    assert y.execute("SELECT 1").fetchone() == (1,)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, previous)


@pytest.mark.docker
def test_turns_alternate_in_queue_order(migrated_db):
    """Three clients with nine requests each take turns of three, in the
    order they queued (design D1, D12; probes 1-4)."""
    names = {"A": "discover", "B": "load:isbn", "C": "load:authority"}
    events: list = []
    errors: list = []
    sent = dict.fromkeys(names, 0)
    clients: dict = {}
    a_in = threading.Event()
    go = threading.Event()
    obs = psycopg.connect(migrated_db, autocommit=True)

    def fence(name):
        def on_get(n):
            sent[name] = n
            for other, (c, _, _) in clients.items():
                if other != name:
                    c._clock.now += 100  # the others' wait goes on
            if name == "A" and n == 1:
                a_in.set()
                go.wait(5)
            if n % 3 == 0:  # the turn's last reply: every other client still
                # sending has queued (F4: none once they are done)
                wait_for_waiters(obs, sum(sent[o] < 9 for o in names if o != name))

        return on_get

    try:
        for name, client in names.items():
            session = ScriptedSession(name, [OK] * 9, events, fence(name))
            clients[name] = gate_client(migrated_db, name, session, client=client)
            releases_fully(migrated_db, name, *clients[name][1:], errors)
        runs = {"A": Background(requesting(*clients["A"][:2], 9))}
        assert a_in.wait(5)
        runs["B"] = Background(requesting(*clients["B"][:2], 9))
        wait_for_waiters(obs, 1)
        runs["C"] = Background(requesting(*clients["C"][:2], 9))
        wait_for_waiters(obs, 2)
        go.set()
        assert all(r.join(20.0) for r in runs.values())
        assert [r.error for r in runs.values()] == [None] * 3
        assert errors == []
        assert [e[0] for e in events] == list("AAABBBCCC" * 3)
        # Every request, each turn's first included, followed a 30 s spacing
        # sleep, though the client's clock ran on while it waited (design D4).
        for c, _, _ in clients.values():
            assert c._clock.sleeps == [30.0] * 9
        assert turns(obs) == [(names[n], 3, "quota") for n in "ABC" * 3]
    finally:
        go.set()
        for _, _, conn in clients.values():
            conn.close()
        obs.close()


@pytest.mark.docker
def test_refusal_ends_the_turn_and_pauses_all(migrated_db):
    """A refusal ends the turn and sets one wait every client honours; refusals
    in a row lengthen it, and a reply read ends the streak (design D5)."""
    events: list = []
    seen: dict = {}
    a_in = threading.Event()
    go = threading.Event()
    obs = psycopg.connect(migrated_db, autocommit=True)

    def a_get(n):
        if n == 1:
            a_in.set()
            go.wait(5)
        if n == 3:
            seen["after B's refusal"] = pause(obs)

    def b_get(n):
        seen[f"B {n}"] = pause(obs)

    a_session = ScriptedSession(
        "A", [OK, Reply(429, headers={"Retry-After": "120"}), OK], events, a_get
    )
    b_session = ScriptedSession("B", [requests.Timeout(), OK], events, b_get)
    a, a_gate, a_conn = gate_client(
        migrated_db, "A", a_session, client="load:authority"
    )
    b, b_gate, b_conn = gate_client(migrated_db, "B", b_session, client="discover")
    try:
        a_run = Background(requesting(a, a_gate, 2))
        assert a_in.wait(5)
        b_run = Background(requesting(b, b_gate, 1))
        wait_for_waiters(obs, 1)
        go.set()
        assert a_run.join(10.0) and b_run.join(10.0)
        assert (a_run.error, b_run.error) == (None, None)

        # A's 429 ended its turn, and B, queued, took the next one.
        assert events == [("A", 1), ("A", 2), ("B", 1), ("A", 3), ("B", 2)]
        assert turns(obs) == [
            ("load:authority", 2, "429"),
            ("discover", 1, "no-reply"),
            ("load:authority", 1, "done"),
            ("discover", 1, "done"),
        ]
        assert obs.execute(
            "SELECT client, requests, replies FROM ndl_run_status ORDER BY id"
        ).fetchall() == [("load:authority", 3, 2), ("discover", 2, 1)]

        # B waited out A's named wait before its first request.
        assert b._clock.sleeps[0] >= 115
        wait, streak, by, reason = seen["B 1"]
        assert wait >= timedelta(seconds=120)
        assert (streak, by, reason) == (1, "load:authority", "429, Retry-After 120")
        # B's refusal, the second in a row, waits the second step: 120 s.
        wait, streak, by, reason = seen["after B's refusal"]
        assert wait >= timedelta(seconds=120)
        assert (streak, by, reason) == (2, "discover", "no reply")
        assert a._clock.sleeps[-1] >= 115
        # A's reply read ended the streak.
        assert seen["B 2"][1] == 0
    finally:
        go.set()
        a_conn.close()
        b_conn.close()
        obs.close()


@pytest.mark.docker
def test_turn_records_and_views(migrated_db):
    """Turns and runs are recorded; ndl_run_status and ndl_lock_queue read
    them (design D9; spec scenarios "Turns are recorded", "The holder and the
    waiters can be read", "A dead run is told from a live one")."""
    events: list = []
    a, a_gate, a_conn = gate_client(
        migrated_db, "A", ScriptedSession("A", [OK] * 5, events)
    )
    b, b_gate, b_conn = gate_client(
        migrated_db, "B", ScriptedSession("B", [OK], events), client="discover"
    )
    with psycopg.connect(migrated_db, autocommit=True) as obs, a_conn, b_conn:
        requesting(a, a_gate, 5)()
        assert turns(obs) == [("load:isbn", 3, "quota"), ("load:isbn", 2, "done")]
        status = (
            "SELECT turns, requests, replies, state FROM ndl_run_status WHERE id = %s"
        )
        assert obs.execute(status, (a_gate.run.id,)).fetchone() == (2, 5, 5, "running")

        # A holds ndl mid-turn while B queues.
        a_gate.take(a)
        b_run = Background(lambda: b.get(URL, {}))
        wait_for_waiters(obs, 1)
        queue = obs.execute(
            "SELECT pid, granted, run_id, client, since FROM ndl_lock_queue "
            "ORDER BY granted DESC"
        ).fetchall()
        (taken_at,) = obs.execute("SELECT taken_at FROM ndl_holder").fetchone()
        (waitstart,) = obs.execute(
            "SELECT waitstart FROM pg_locks WHERE pid = %s AND NOT granted",
            (b_conn.info.backend_pid,),
        ).fetchone()
        assert queue == [
            (a_conn.info.backend_pid, True, a_gate.run.id, "load:isbn", taken_at),
            (b_conn.info.backend_pid, False, b_gate.run.id, "discover", waitstart),
        ]

        # B's process is killed while it waits, without recording its end.
        obs.execute("SELECT pg_terminate_backend(%s, 5000)", (b_conn.info.backend_pid,))
        assert b_run.join(5.0) and isinstance(b_run.error, psycopg.OperationalError)
        state = "SELECT client, state FROM ndl_run_status ORDER BY id"
        assert obs.execute(state).fetchall() == [
            ("load:isbn", "running"),
            ("discover", "died"),
        ]
        # close releases every count this session holds on ndl.
        assert locks.try_lock(a_conn, locks.NDL)
        errors: list = []
        releases_fully(migrated_db, "A", a_gate, a_conn, errors)
        a_gate.close()
        assert errors == [] and not a_gate.held
        a_gate.run.end("finished")
        a_gate.run.end("finished")  # once only
        assert obs.execute(state).fetchall() == [
            ("load:isbn", "finished"),
            ("discover", "died"),
        ]
        assert events == [("A", n) for n in range(1, 6)]


def test_record_error_does_not_replace_keyboard_interrupt(monkeypatch):
    """An unlock or a record write that fails (a dead lock connection) must
    not mask a Ctrl-C already propagating: run_authority needs the
    KeyboardInterrupt to write its report (#215)."""

    def broken(*args, **kwargs):
        raise psycopg.OperationalError("connection lost")

    monkeypatch.setattr(locks, "unlock", broken)
    monkeypatch.setattr(locks, "_record", broken)

    def held() -> locks.Gate:
        gate = locks.Gate(None, locks.NdlRun(None, "load:isbn", {}))
        gate.held = True
        return gate

    with pytest.raises(KeyboardInterrupt):
        try:
            raise KeyboardInterrupt
        except KeyboardInterrupt:
            held().close("interrupted")
            raise
    with pytest.raises(psycopg.OperationalError):
        held().close("done")


def _stopped(stopped=None, failures=0):
    return types.SimpleNamespace(stopped=stopped, failures=failures, give_up_after=5)


@pytest.mark.parametrize(
    ("client", "exc", "how"),
    [
        (_stopped(), KeyboardInterrupt(), "interrupted"),
        (_stopped(), psycopg.OperationalError("lost"), "failed"),
        (_stopped(), ValueError("a bug"), "failed"),
        (_stopped(locks.LockWaitExpired(300)), None, "lock-wait-expired"),
        (
            _stopped(locks.NdlWaitTooLong(datetime.now(UTC), 7200)),
            None,
            "ndl-wait-too-long",
        ),
        (_stopped(failures=5), None, "gave-up"),
        (_stopped(failures=4), None, "finished"),
    ],
)
def test_how_ended(client, exc, how):
    """Every branch of ndl_run_end.how; a run that crashed on any exception
    but Ctrl-C is failed, never finished (Task 4 review)."""
    assert locks.how_ended(client, exc) == how


def test_interrupt_inside_a_release_leaves_the_turn_held(monkeypatch):
    """A Ctrl-C between two unlocks keeps held True, so close("interrupted")
    releases the rest (Task 4 review)."""
    counts = [2]  # ndl taken twice by this session
    calls = []

    def unlock(conn, name):
        calls.append(name)
        if len(calls) == 1:
            raise KeyboardInterrupt
        if counts[0] == 0:
            return False
        counts[0] -= 1
        return True

    monkeypatch.setattr(locks, "unlock", unlock)
    monkeypatch.setattr(locks, "_record", lambda conn, work: None)
    gate = locks.Gate(None, locks.NdlRun(None, "load:isbn", {}))
    gate.held = True
    with pytest.raises(KeyboardInterrupt):
        gate.end_turn("quota")
    assert gate.held
    gate.close("interrupted")
    assert (counts, gate.held) == ([0], False)


def test_interrupt_right_after_the_take_still_releases(monkeypatch):
    """A Ctrl-C after a queued take returns and before the turn starts (here
    in progress.end_wait) leaves the gate held, so close("interrupted")
    releases ndl (Task 4 review)."""
    released = []
    monkeypatch.setattr(locks, "try_lock", lambda conn, name: False)
    monkeypatch.setattr(locks, "lock", lambda conn, name, timeout=None: True)
    monkeypatch.setattr(
        locks, "unlock", lambda conn, name: not released and not released.append(name)
    )
    monkeypatch.setattr(locks, "_record", lambda conn, work: None)

    class Progress:
        def begin_wait(self):
            pass

        def end_wait(self):
            raise KeyboardInterrupt

    now = types.SimpleNamespace(fetchone=lambda: (datetime.now(UTC),))
    conn = types.SimpleNamespace(execute=lambda *a: now)
    run = locks.NdlRun(conn, "load:isbn", {})
    run.id = 1  # ensured
    gate = locks.Gate(conn, run, progress=Progress())
    with pytest.raises(KeyboardInterrupt):
        gate.take(
            types.SimpleNamespace(max_retry_after=None, report_unjudged=lambda: None)
        )
    assert gate.held
    gate.close("interrupted")
    assert released == [locks.NDL] and not gate.held


@pytest.mark.docker
def test_interrupted_take_releases_and_writes_no_turn(migrated_db):
    """A Ctrl-C after the lock is granted and before the take is recorded:
    close releases ndl and writes no turn, as no turn began (Task 5 review)."""
    with (
        psycopg.connect(migrated_db, autocommit=True) as other,
        locks.connect(migrated_db) as conn,
    ):
        assert locks.try_lock(other, locks.NDL)

        class Progress:
            def begin_wait(self):
                locks.unlock(other, locks.NDL)  # the take is granted at once

            def end_wait(self):
                raise KeyboardInterrupt

        run = locks.NdlRun(conn, "load:isbn", {})
        gate = locks.Gate(conn, run, progress=Progress())
        c = ndl.Client(None, max_retry_after=None)
        with pytest.raises(KeyboardInterrupt):
            gate.take(c)
        assert gate.held
        gate.close("done")  # not quiet: a failed turn insert would raise here
        assert not gate.held
        assert turns(other) == []
        assert locks.try_lock(other, locks.NDL)


class _Run:
    def __init__(self):
        self.how = []

    def end(self, how):
        self.how.append(how)


def test_run_is_ended_when_the_close_fails():
    """A close that fails on a normal end still records the run's end, as
    failed, and its error propagates (Task 5 review)."""

    class Gate:
        run = _Run()

        def close(self, ended_by):
            assert ended_by == "done"
            raise psycopg.OperationalError("connection dropped")

    c = types.SimpleNamespace(gate=Gate(), stopped=None, failures=0, give_up_after=5)
    with pytest.raises(psycopg.OperationalError), locks.ending_run(c):
        pass
    assert Gate.run.how == ["failed"]
