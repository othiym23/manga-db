"""The NDL lock and the loaders' turns (#216; spec ingestion/discovery,
ingestion/airtable-loaders; design D1-D3, D8, D9). Docker: advisory locks
need a real Postgres. Nothing here calls NDL."""

import secrets
import signal
import threading
import time

import psycopg
import pytest

import locks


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


class Spacer:
    """A client that only counts space_from_now calls."""

    def __init__(self) -> None:
        self.spaced = 0

    def space_from_now(self) -> None:
        self.spaced += 1


class Background:
    """Run fn in a thread; result holds its return value."""

    def __init__(self, fn) -> None:
        self.result = None
        self.thread = threading.Thread(target=self._run, args=(fn,), daemon=True)
        self.thread.start()

    def _run(self, fn) -> None:
        self.result = fn()

    def join(self, timeout: float) -> bool:
        self.thread.join(timeout)
        return not self.thread.is_alive()


@pytest.mark.docker
def test_ndl_lock_queue(migrated_db):
    worker = worker_dsn(migrated_db)
    with (
        psycopg.connect(migrated_db, autocommit=True) as obs,
        psycopg.connect(migrated_db, autocommit=True) as h,
        locks.connect(worker) as w,
        locks.connect(migrated_db) as t,
    ):
        # A: the worker cannot take a held lock within its timeout (probe 5)...
        assert locks.try_lock(h, locks.NDL)
        started = time.monotonic()
        assert locks.lock(w, locks.NDL, timeout=0.5) is False
        assert 0.4 < time.monotonic() - started < 2.0
        # ...then queues; a loader's turn now waits behind it (probe 2).
        queued = Background(lambda: locks.lock(w, locks.NDL))
        wait_for_waiters(obs, 1)
        spacer = Spacer()
        ran = threading.Event()

        turns = locks.Turns(t, spacer)

        def unit():
            with turns():
                ran.set()

        loader = Background(unit)
        time.sleep(0.3)
        assert not ran.is_set()
        wait_for_waiters(obs, 2)

        # B: the holder's release grants the queued worker, ahead of the
        # loader and of the holder's own retake (probe 4).
        assert locks.unlock(h, locks.NDL)
        assert queued.join(1.0) and queued.result is True
        assert locks.try_lock(h, locks.NDL) is False
        assert holder_pid(obs, locks.NDL) == w.info.backend_pid
        assert not ran.is_set()

        # C: the worker's release lets the loader's unit run, spaced once.
        assert locks.unlock(w, locks.NDL)
        assert ran.wait(1.0)
        assert loader.join(1.0)
        assert spacer.spaced == 1
        # An uncontended take is spaced too (another client may have used and
        # freed the lock while this one was outside it; design D5).
        with turns():
            pass
        assert spacer.spaced == 2
        assert holder_pid(obs, locks.NDL) is None
        assert holder_pid(obs, locks.NDL_LOADERS) is None

        # D: a holder whose connection ends frees the lock (probe 8).
        x = psycopg.connect(migrated_db, autocommit=True)
        assert locks.try_lock(x, locks.NDL)
        with locks.connect(worker) as w2:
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
def test_loaders_alternate(migrated_db):
    log: list[tuple[str, str]] = []
    barrier = threading.Barrier(2)
    spacers = {"A": Spacer(), "B": Spacer()}

    def loader(name):
        with locks.connect(migrated_db) as conn:
            turns = locks.Turns(conn, spacers[name])
            barrier.wait()
            for _ in range(3):
                with turns():
                    log.append(("in", name))
                    time.sleep(0.1)
                    log.append(("out", name))

    runs = [Background(lambda n=n: loader(n)) for n in "AB"]
    assert all(r.join(10.0) for r in runs)
    assert len(log) == 12
    for i in range(0, 12, 2):  # strict in/out pairs: units never overlap
        assert log[i][0] == "in" and log[i + 1] == ("out", log[i][1])
    order = "".join(name for what, name in log if what == "in")
    assert order in ("ABABAB", "BABABA")
    # Every unit after the very first followed the other loader's unit, so
    # each entry is spaced (design D5).
    assert spacers["A"].spaced == spacers["B"].spaced == 3


def test_unlock_error_does_not_replace_keyboard_interrupt(monkeypatch):
    """An unlock that fails (a dead lock connection) must not mask a Ctrl-C
    already propagating: run_authority needs the KeyboardInterrupt to write
    its report (#215)."""
    monkeypatch.setattr(locks, "try_lock", lambda conn, name: True)

    def broken(conn, name):
        raise psycopg.OperationalError("connection lost")

    monkeypatch.setattr(locks, "unlock", broken)
    with pytest.raises(KeyboardInterrupt):
        with locks.Turns(None, Spacer())():
            raise KeyboardInterrupt
    with pytest.raises(psycopg.OperationalError):
        with locks.Turns(None, Spacer())():
            pass
