"""`discover adds` and the worker's 60 s tick (#83). Seams stand in for the
database and NDL: no test connects or sends a request."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

import adds
import locks
import ndl
import report as report_mod

_SPEC = importlib.util.spec_from_file_location(
    "discover_cli_adds",
    Path(__file__).resolve().parents[2] / "scripts" / "discover" / "__main__.py",
)
discover_main = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(discover_main)


class Conn:
    def __init__(self, name, opened):
        self.name, self.opened, self.closed = name, opened, False

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class World:
    """Records what run_adds opened, and what has_work/process were told."""

    def __init__(self, monkeypatch, work, outcomes):
        self.opened, self.conns, self.budgets, self.limits = [], [], [], []
        self.conn_dsns = []
        self.confirmed = []

        def connect(dsn):
            self.conn_dsns.append(dsn)
            self.opened.append("data")
            self.conns.append(Conn("data", self.opened))
            return self.conns[-1]

        def lock_connect(dsn):
            self.opened.append("lock")
            self.conns.append(Conn("lock", self.opened))
            return self.conns[-1]

        def make_client(budget):
            self.opened.append("client")
            self.budgets.append(budget)
            return SimpleNamespace(
                requests_made=0, refusals=[], stopped=None, failures=0,
                give_up_after=5,
            )  # fmt: skip

        def process(conn, client, rep, limit=adds.LIMIT):
            self.limits.append(limit)
            if outcomes:
                rep.add(report_mod.Kind.ADD_ADDED, adds.SOURCE, "1", detail="added")
            return outcomes

        monkeypatch.setattr(adds, "has_work", lambda conn: work)
        monkeypatch.setattr(adds, "process", process)
        monkeypatch.setattr(
            adds, "confirm_releases", lambda *a, **k: self.confirmed.append(k) or {}
        )
        self.seams = dict(
            connect=connect, lock_connect=lock_connect, make_client=make_client
        )


def run(world, tmp_path, *extra, **seams):
    args = discover_main.parse(["adds", "--report-dir", str(tmp_path), *extra])
    return discover_main.run_adds(args, **world.seams, **seams)


def test_adds_in_help_and_parse():
    args = discover_main.parse(["adds", "--limit", "3"])
    assert (args.command, args.limit) == ("adds", 3)


def test_no_work_opens_no_client_and_no_lock_connection(monkeypatch, tmp_path):
    monkeypatch.setenv("DISCOVER_DSN", "postgres://x")
    world = World(monkeypatch, work=False, outcomes={})
    assert run(world, tmp_path) == 0
    assert world.opened == ["data"]
    assert world.conns[0].closed
    assert world.limits == []
    assert list(tmp_path.iterdir()) == []


def test_settled_adds_write_a_report_with_the_pass_budget(monkeypatch, tmp_path):
    monkeypatch.setenv("DISCOVER_DSN", "postgres://x")
    world = World(monkeypatch, work=True, outcomes={"added": 1})
    assert run(world, tmp_path, "--limit", "5") == 0
    assert world.budgets == [adds.BUDGET]
    assert world.limits == [5]
    assert world.confirmed == [{"offline": False}]  # the tick looks up due marks
    assert all(c.closed for c in world.conns) and len(world.conns) == 2
    assert [p.name[:5] for p in tmp_path.iterdir()] == ["adds-"]


def test_nothing_settled_writes_no_report(monkeypatch, tmp_path):
    monkeypatch.setenv("DISCOVER_DSN", "postgres://x")
    world = World(monkeypatch, work=True, outcomes={})
    assert run(world, tmp_path) == 0
    assert list(tmp_path.iterdir()) == []

    # A pass whose adds all stopped still writes its ndl-lock-held line.
    def held(conn, client, rep, limit=adds.LIMIT):
        rep.add(report_mod.Kind.NDL_LOCK_HELD, adds.SOURCE, "", detail="waited")
        return {adds.STOPPED: 2}

    monkeypatch.setattr(adds, "process", held)
    assert run(world, tmp_path) == 0
    assert [p.name[:5] for p in tmp_path.iterdir()] == ["adds-"]


def test_client_is_budgeted_like_a_pass():
    client = discover_main.adds_client(adds.BUDGET)
    assert isinstance(client, ndl.Client)
    assert client.budget == adds.BUDGET


def test_missing_dsn(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("DISCOVER_DSN", raising=False)
    world = World(monkeypatch, work=True, outcomes={})
    assert run(world, tmp_path) == 2
    assert world.opened == []


def test_client_failure_closes_the_lock_connection(monkeypatch, tmp_path):
    """#247: a client that cannot be built still closes the lock connection."""
    monkeypatch.setenv("DISCOVER_DSN", "postgres://x")
    world = World(monkeypatch, work=True, outcomes={})

    def broken(budget):
        raise RuntimeError("no client")

    world.seams["make_client"] = broken
    with pytest.raises(RuntimeError):
        run(world, tmp_path)
    assert [c.name for c in world.conns] == ["data", "lock"]
    assert all(c.closed for c in world.conns)


class Reply:
    def __init__(self, status):
        self.status_code, self.content, self.headers = status, b"<rss/>", {}


class LocalOnly(locks.LocalGate):
    """The gate run_adds builds, without its database: the run is never
    recorded, so closing it and ending the run do nothing. Records the wait
    each gate was given."""

    waits: list = []

    def __init__(self, lock_conn, run, **kw):
        super().__init__()
        self.run = run
        LocalOnly.waits.append(kw.get("wait"))


def test_failed_ticks_cool_down(monkeypatch, tmp_path):
    """Review I4: after a tick whose requests all failed, later ticks send
    nothing until a cooldown rising 15 min -> 1 h -> 6 h has passed; a reply
    resets it (NDL's named waits are ndl_pause's, #237). A fake clock and
    session: no request leaves the test."""
    monkeypatch.setenv("DISCOVER_DSN", "postgres://x")
    monkeypatch.setattr(locks, "Gate", LocalOnly)
    monkeypatch.setattr(LocalOnly, "waits", [])
    world = World(monkeypatch, work=True, outcomes={})
    replies, sent, clock, clients = [], [], [0.0], []
    session = SimpleNamespace(get=lambda *a, **k: (sent.append(1), replies.pop(0))[1])

    def make_client(budget):
        clients.append(
            ndl.Client(
                session,
                budget=budget,
                backoff=(),
                sleep=lambda s: None,
                clock=lambda: 0,
            )
        )
        return clients[-1]

    world.seams["make_client"] = make_client
    monkeypatch.setattr(
        adds,
        "process",
        lambda conn, client, rep, limit: (client.get(ndl.ENDPOINT, {}), {})[1],
    )
    cooldown = adds.NdlCooldown(clock=lambda: clock[0])

    def tick_at(seconds, *reply):
        clock[0] = seconds
        replies[:] = list(reply)
        before = len(sent)
        run(world, tmp_path, cooldown=cooldown)
        return len(sent) - before

    assert tick_at(0, Reply(503)) == 1  # first failed tick: 15 min
    assert tick_at(899, Reply(200)) == 0
    assert tick_at(900, Reply(503)) == 1  # second failed tick: 1 h
    assert tick_at(900 + 3599, Reply(200)) == 0
    assert tick_at(900 + 3600, Reply(200)) == 1  # a reply resets the cooldown
    assert tick_at(900 + 3660, Reply(503)) == 1
    assert tick_at(900 + 3660 + 899, Reply(200)) == 0  # back to 15 min
    # Each tick waits at most adds.LOCK_TIMEOUT, for a turn and for NDL.
    assert {c.max_retry_after for c in clients} == {adds.LOCK_TIMEOUT}
    assert set(LocalOnly.waits) == {adds.LOCK_TIMEOUT}


def test_stopped_client_makes_release_lookups_offline(monkeypatch, tmp_path):
    monkeypatch.setenv("DISCOVER_DSN", "postgres://x")
    world = World(monkeypatch, work=True, outcomes={})
    make = world.seams["make_client"]

    def stopped(budget):
        client = make(budget)
        client.stopped = RuntimeError("stopped")
        return client

    world.seams["make_client"] = stopped
    assert run(world, tmp_path) == 0
    assert world.confirmed == [{"offline": True}]
