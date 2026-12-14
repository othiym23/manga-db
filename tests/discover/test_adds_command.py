"""`discover adds` and the worker's 60 s tick (#83). Seams stand in for the
database and NDL: no test connects or sends a request."""

import importlib.util
from pathlib import Path

import adds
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


class World:
    """Records what run_adds opened, and what has_work/process were told."""

    def __init__(self, monkeypatch, work, outcomes):
        self.opened, self.conns, self.budgets, self.limits = [], [], [], []
        self.conn_dsns = []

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
            return object()

        def process(conn, lock_conn, client, rep, limit=adds.LIMIT):
            self.limits.append(limit)
            if outcomes:
                rep.add(report_mod.Kind.ADD_ADDED, adds.SOURCE, "1", detail="added")
            return outcomes

        monkeypatch.setattr(adds, "has_work", lambda conn: work)
        monkeypatch.setattr(adds, "process", process)
        self.seams = dict(
            connect=connect, lock_connect=lock_connect, make_client=make_client
        )


def run(world, tmp_path, *extra):
    args = discover_main.parse(["adds", "--report-dir", str(tmp_path), *extra])
    return discover_main.run_adds(args, **world.seams)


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
    assert all(c.closed for c in world.conns) and len(world.conns) == 2
    assert [p.name[:5] for p in tmp_path.iterdir()] == ["adds-"]


def test_nothing_settled_writes_no_report(monkeypatch, tmp_path):
    monkeypatch.setenv("DISCOVER_DSN", "postgres://x")
    world = World(monkeypatch, work=True, outcomes={})
    assert run(world, tmp_path) == 0
    assert list(tmp_path.iterdir()) == []


def test_client_is_budgeted_like_a_pass():
    client = discover_main.adds_client(adds.BUDGET)
    assert isinstance(client, ndl.Client)
    assert client.budget == adds.BUDGET


def test_missing_dsn(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("DISCOVER_DSN", raising=False)
    world = World(monkeypatch, work=True, outcomes={})
    assert run(world, tmp_path) == 2
    assert world.opened == []
