"""The daily run and its command line (design D7, D8, D10; spec
ingestion/discovery, "Each run writes a report"). NDL is a fake requests
session that records every URL; the run connects as discovery_worker.
Needs Docker."""

import csv
import importlib.util
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest

import ndl
import oai
import runner
from report import Kind, Report
from tests.discover.conftest import worker_dsn
from tests.discover.test_create import q, seed, worker_run
from tests.discover.test_harvest import LAST, R, page, set_progress
from tests.load.test_locks import URL

REPO = Path(__file__).resolve().parents[2]

OPENSEARCH_EMPTY = (
    b'<?xml version="1.0" encoding="UTF-8"?>'
    b'<rss xmlns:openSearch="http://a9.com/-/spec/opensearchrss/1.0/" version="2.0">'
    b"<channel><openSearch:totalResults>0</openSearch:totalResults></channel></rss>"
)


class Reply:
    def __init__(self, status, content=b"", headers=None):
        self.status_code = status
        self.content = content
        self.headers = headers or {}


class FakeSession:
    """requests.Session's get: records URLs; OAI gets the last-page fixture,
    OpenSearch an empty result; status overrides every reply (an NDL outage)."""

    def __init__(self, status=200, headers=None):
        self.urls: list[str] = []
        self.status = status
        self.headers = headers

    def get(self, url, params=None, headers=None, timeout=None):
        self.urls.append(url)
        if self.status != 200:
            return Reply(self.status, b"", self.headers)
        body = page(LAST) if url == oai.ENDPOINT else OPENSEARCH_EMPTY
        return Reply(200, body)


REAL_CLIENT = ndl.Client


class StubRun:
    """What the discover CLI's gate has as `run`: ensure() gives the id of an
    ndl_run row (here one written through the worker's connection)."""

    def __init__(self, conn):
        self.conn = conn
        self.id = None
        self.ensured = 0

    def ensure(self) -> int:
        self.ensured += 1
        if self.id is None:
            self.id = worker_run(self.conn)
        return self.id


def client(session, budget=90, conn=None):
    c = REAL_CLIENT(session, min_interval=0, backoff=(0, 0, 0), budget=budget,
                    sleep=lambda s: None)  # fmt: skip
    if conn is not None:
        c.gate.run = StubRun(conn)
    return c


def load_cli():
    spec = importlib.util.spec_from_file_location(
        "discover_cli", REPO / "scripts" / "discover" / "__main__.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    return cli


def summary(report: Report):
    return [i for i in report.items if i.kind == Kind.SUMMARY]


@pytest.fixture
def env(migrated_db):
    seed(migrated_db)
    with psycopg.connect(worker_dsn(migrated_db)) as conn:
        yield migrated_db, conn


@pytest.mark.docker
def test_phases_run_in_order_and_share_budget(env, monkeypatch):
    db, conn = env
    order, run_ids = [], {}
    for mod, name in (
        (runner.search, "ensure_sources"),
        (runner.harvest, "harvest"),
        (runner.search, "check_sources"),
        (runner.ndl, "run"),
    ):
        real = getattr(mod, name)

        def spy(*a, _real=real, _name=name, **k):
            order.append(_name)
            run_ids[_name] = a[-1] if _name in ("harvest", "check_sources") else None
            return _real(*a, **k)

        monkeypatch.setattr(mod, name, spy)
    session = FakeSession()
    c = client(session, budget=3, conn=conn)
    # NDL's clock is the fixtures' (R): a real clock moves past R + 6 days and
    # leaves the harvest fewer windows than the budget (#274).
    runner.run(conn, c, Report(), now=lambda: R)
    assert order == ["ensure_sources", "harvest", "check_sources", "run"]
    # The gate's run is ensured once, before the first phase, and its id is
    # what harvest and the search record as the origin's run (C2).
    assert c.gate.run.ensured == 1
    assert run_ids["harvest"] == run_ids["check_sources"] == c.gate.run.id
    assert run_ids["harvest"] is not None
    # A first run walks seven day windows; they spend the whole budget of 3,
    # so the search and ISBN phases had none left.
    assert c.requests_made == 3
    assert session.urls == [oai.ENDPOINT] * 3
    assert q(db, "SELECT count(*) FROM discovery_source") == [(1,)]


@pytest.mark.docker
def test_budget_is_shared_across_phases(env):
    _, conn = env
    session = FakeSession()
    c = client(session, budget=1, conn=conn)
    runner.run(conn, c, Report())
    assert len(session.urls) == 1  # the harvest spent it; no search followed
    assert session.urls == [oai.ENDPOINT]


@pytest.mark.docker
def test_requests_only_to_ndl(env):
    _, conn = env
    session = FakeSession()
    runner.run(conn, client(session, conn=conn), Report())
    assert ndl.ENDPOINT in session.urls and oai.ENDPOINT in session.urls
    assert all(u.startswith("https://ndlsearch.ndl.go.jp/") for u in session.urls)


def opensearch_with(title, number, isbn):
    return (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<rss xmlns:openSearch="http://a9.com/-/spec/opensearchrss/1.0/" '
        b'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        b'xmlns:dcndl="http://ndl.go.jp/dcndl/terms/" '
        b'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.0">'
        b"<channel><openSearch:totalResults>1</openSearch:totalResults><item>"
        + f"<dc:title>{title} {number}</dc:title><dcndl:volume>{number}</dcndl:volume>"
        f"<dc:publisher>講談社</dc:publisher>"
        f'<dc:identifier xsi:type="dcndl:ISBN">{isbn}</dc:identifier>'.encode()
        + b"</item></channel></rss>"
    )


class ThreeSourceSession(FakeSession):
    """OAI: an empty harvest. OpenSearch: A finds a new volume, B nothing,
    C is refused (503) every time."""

    def get(self, url, params=None, headers=None, timeout=None):
        if url == oai.ENDPOINT:
            return super().get(url, params, headers, timeout)
        self.urls.append(url)
        title = params["title"]
        if title == "C":
            return Reply(503)
        if title == "A":
            return Reply(200, opensearch_with("A", 8, "9784088820798"))
        return Reply(200, OPENSEARCH_EMPTY)


@pytest.mark.docker
def test_report_lists_checked_failed_created(migrated_db):
    # Spec "A run with a failure still reports": three sources, one fails.
    run = seed(migrated_db)
    with psycopg.connect(migrated_db, autocommit=True) as c:
        c.execute("UPDATE \"著作\" SET title = 'A'")
        for title in ("A", "B", "C"):
            c.execute(
                'INSERT INTO discovery_source ("表現形_id", kind, locator) '
                "VALUES (%s, 'ndl_search', %s)",
                (run.expression_id, f"title={title}&publisher=講談社"),
            )
    with psycopg.connect(worker_dsn(migrated_db)) as conn:
        report = Report()
        runner.run(conn, client(ThreeSourceSession(), conn=conn), report)
    created = [i for i in report.items if i.kind == Kind.DISCOVERED]
    assert len(created) == 1 and created[0].source_record == "9784088820798"
    failed = [i for i in report.items if i.kind == Kind.REQUEST_FAILED]
    named = [i for i in failed if i.target == "C"]
    assert len(named) == 1 and "講談社" in named[0].detail
    assert any("503" in i.detail and i.target == ndl.ENDPOINT for i in failed)
    checked = [i for i in report.items if i.kind == Kind.SOURCE_CHECKED]
    assert sorted(i.target for i in checked) == ["A", "B"]
    assert sorted(i.detail for i in checked) == ["0 records", "1 records"]
    # last_checked_at agrees: set on the two that answered, not the failed one.
    assert q(
        migrated_db,
        "SELECT locator, last_checked_at IS NOT NULL FROM discovery_source "
        "ORDER BY locator",
    ) == [
        ("title=A&publisher=講談社", True),
        ("title=B&publisher=講談社", True),
        ("title=C&publisher=講談社", False),
    ]
    [line] = summary(report)
    assert "created 1" in line.detail


@pytest.mark.docker
def test_report_lists_failures_with_status(env):
    _, conn = env
    report = Report()
    runner.run(conn, client(FakeSession(status=503), conn=conn), report)
    [line] = summary(report)
    for word in ("created", "seen", "unmatched", "no-isbn", "reviewed",
                 "awaiting-isbn", "requests", "refusals"):  # fmt: skip
        assert word in line.detail
    failed = [i for i in report.items if i.kind == Kind.REQUEST_FAILED]
    assert any("503" in i.detail and i.target == oai.ENDPOINT for i in failed)


@pytest.mark.docker
def test_report_written_when_database_unreachable(tmp_path, monkeypatch, capsys):
    cli = load_cli()
    dsn = "postgresql://nobody:hunter2secret@127.0.0.1:1/none"
    monkeypatch.setenv("DISCOVER_DSN", dsn)
    assert cli.main(["run", "--report-dir", str(tmp_path)]) == 1
    [path] = tmp_path.glob("discover-*.csv")
    text = path.read_text(encoding="utf-8")
    assert "summary" in text and "127.0.0.1:1" in text
    captured = capsys.readouterr()
    assert "hunter2secret" not in captured.err + captured.out + text


@pytest.mark.docker
def test_failed_login_is_not_reported_as_unreachable(
    migrated_db, tmp_path, monkeypatch, capsys
):
    # Issue #120: a wrong password is a login failure, not a dead database.
    good = worker_dsn(migrated_db)
    base = psycopg.conninfo.conninfo_to_dict(good)
    base.update(password="wrong-password-xyz")
    monkeypatch.setenv("DISCOVER_DSN", psycopg.conninfo.make_conninfo(**base))
    cli = load_cli()
    assert cli.main(["run", "--report-dir", str(tmp_path)]) == 1
    [path] = tmp_path.glob("discover-*.csv")
    text = path.read_text(encoding="utf-8")
    assert "could not be reached" not in text
    assert "login" in text and "password" in text
    captured = capsys.readouterr()
    assert "wrong-password-xyz" not in captured.err + captured.out + text


def test_unwritable_report_exits_1(tmp_path, monkeypatch, capsys):
    cli = load_cli()
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("DISCOVER_DSN", "postgresql://u:p@127.0.0.1:1/none")
    assert cli.main(["run", "--report-dir", str(blocker / "sub")]) == 1
    assert "cannot write the report" in capsys.readouterr().err


@pytest.mark.docker
def test_ndl_down_exits_zero_with_report(migrated_db, tmp_path, monkeypatch, capsys):
    seed(migrated_db)
    cli = load_cli()
    monkeypatch.setenv("DISCOVER_DSN", worker_dsn(migrated_db))
    monkeypatch.setattr(cli.requests, "Session", lambda: FakeSession(status=429))
    monkeypatch.setattr(
        cli.ndl, "Client",
        lambda session, budget=None: client(session, budget),
    )  # fmt: skip
    assert cli.main(["run", "--report-dir", str(tmp_path)]) == 0
    [path] = tmp_path.glob("discover-*.csv")
    kinds = {row["kind"] for row in csv.DictReader(path.open(encoding="utf-8"))}
    assert {"summary", "request-failed"} <= kinds
    assert "pending-released" not in kinds
    assert "release: 0 moved (0 want, 0 queued)" in capsys.readouterr().out


@pytest.mark.docker
def test_report_written_when_database_fails(migrated_db, tmp_path, monkeypatch, capsys):
    seed(migrated_db)
    cli = load_cli()
    dsn = worker_dsn(migrated_db)
    monkeypatch.setenv("DISCOVER_DSN", dsn)
    monkeypatch.setattr(cli.requests, "Session", lambda: FakeSession())

    def boom(*a, **k):
        raise psycopg.OperationalError("connection dropped")

    monkeypatch.setattr(runner.harvest, "harvest", boom)
    assert cli.main(["run", "--report-dir", str(tmp_path)]) == 1
    [path] = tmp_path.glob("discover-*.csv")
    assert "summary" in path.read_text(encoding="utf-8")
    assert dsn not in capsys.readouterr().err


def test_missing_dsn_exits_2(monkeypatch, capsys, tmp_path):
    cli = load_cli()
    monkeypatch.delenv("DISCOVER_DSN", raising=False)
    assert cli.main(["run", "--report-dir", str(tmp_path)]) == 2
    assert "DISCOVER_DSN" in capsys.readouterr().err


def test_budget_must_be_positive(capsys):
    cli = load_cli()
    with pytest.raises(SystemExit):
        cli.main(["run", "--budget", "0"])


def test_report_dir_from_environment(monkeypatch):
    cli = load_cli()
    monkeypatch.setenv("DISCOVER_REPORT_DIR", "/somewhere")
    args = cli.parse(["run"])
    assert cli.report_dir(args) == Path("/somewhere")
    assert args.budget == 90


def test_runs_directly_as_a_script(tmp_path):
    import subprocess
    import sys

    env = {"PATH": "/usr/bin:/bin"}
    done = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "discover"), "run"],
        env=env, capture_output=True, text=True, cwd=tmp_path,
    )  # fmt: skip
    assert done.returncode == 2 and "DISCOVER_DSN" in done.stderr


def released_copy(db, run) -> int:
    """A pending discovered copy of 巻 2, released yesterday (Japan), after an
    owned 巻 1: it moves to want. Returns its id. One transaction, as
    check_origin writes a `manual` origin at commit for a copy without one."""
    with psycopg.connect(db, autocommit=True) as c:
        c.execute(
            'INSERT INTO "個別資料" ("体現形_id", status) VALUES (%s, \'shelved\')',
            (run.latest_manifestation_id,),
        )
    with psycopg.connect(db) as c:
        vid = c.execute(
            'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
            "VALUES (%s, %s, '2') RETURNING id",
            (run.expression_id, run.edition_type),
        ).fetchone()[0]
        tid = c.execute(
            'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "出版社_id", '
            "\"版表示\", release_date) VALUES (%s, '冊子', '9784063600025', %s, "
            "'通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1) RETURNING id",
            (vid, run.publisher_id),
        ).fetchone()[0]
        c.execute(
            'INSERT INTO release_origin ("体現形_id", source, originated_at) '
            "VALUES (%s, 'discovery', now())",
            (tid,),
        )
        copy = c.execute(
            'INSERT INTO "個別資料" ("体現形_id", status) VALUES (%s, \'pending\') '
            "RETURNING id",
            (tid,),
        ).fetchone()[0]
        c.execute(
            'INSERT INTO item_origin ("個別資料_id", source, originated_at) '
            "VALUES (%s, 'discovery', now())",
            (copy,),
        )
    return copy


def run_rows(db):
    """(client, how) of every NDL run, oldest first (how None while running)."""
    return q(
        db,
        "SELECT r.client, e.how FROM ndl_run AS r "
        "LEFT JOIN ndl_run_end AS e ON e.run_id = r.id ORDER BY r.id",
    )


def turn_rows(db):
    return q(
        db,
        "SELECT r.client, t.requests, t.ended_by FROM ndl_turn AS t "
        "INNER JOIN ndl_run AS r ON r.id = t.run_id ORDER BY t.taken_at",
    )


def csv_rows(directory):
    [path] = directory.glob("discover-*.csv")
    return list(csv.DictReader(path.open(encoding="utf-8")))


def twelve_days_back(db):
    """Harvest progress twelve days before the fixtures' responseDate: a run
    has twelve closed windows and an open one to ask for, then a search."""
    set_progress(db, R - timedelta(days=12))


def patch_cli(cli, monkeypatch, dsn, session, make=None):
    monkeypatch.setenv("DISCOVER_DSN", dsn)
    monkeypatch.setattr(cli.requests, "Session", lambda: session)
    monkeypatch.setattr(
        cli.ndl, "Client",
        make or (lambda session, budget=None: client(session, budget)),
    )  # fmt: skip


@pytest.mark.docker
def test_turn_waits_expire(migrated_db, tmp_path, monkeypatch, capsys):
    """Spec "A lock held too long skips the day's run" and "A later turn that
    does not come ends the run's requests" (#237, design D6), with WAIT cut
    to 1 s."""
    import locks
    from tests.load.test_locks import Background, wait_for_waiters

    run = seed(migrated_db)
    twelve_days_back(migrated_db)
    copy = released_copy(migrated_db, run)
    cli = load_cli()
    assert cli.WAIT == 3600.0
    monkeypatch.setattr(cli, "WAIT", 1.0)

    # (1) Held from the start: the first turn never comes.
    session = FakeSession()
    patch_cli(cli, monkeypatch, worker_dsn(migrated_db), session)
    first = tmp_path / "first"
    with psycopg.connect(migrated_db, autocommit=True) as other:
        assert locks.try_lock(other, locks.NDL)
        assert cli.main(["run", "--report-dir", str(first)]) == 0
    out = capsys.readouterr().out
    rows = csv_rows(first)
    # Spec "Released copies move without NDL": no turn, yet the copy moves.
    assert [r["kind"] for r in rows] == ["ndl-lock-held", "pending-released"]
    [(released,)] = q(
        migrated_db,
        "SELECT release_date::text FROM \"体現形\" WHERE isbn = '9784063600025'",
    )
    assert rows[1]["source_table"] == "discover"
    assert rows[1]["source_record"] == str(copy)
    assert rows[1]["target"] == "冷たくて 柔らか 2"
    assert rows[1]["detail"] == f"released {released}: pending -> want"
    assert q(migrated_db, 'SELECT status FROM "個別資料" WHERE id = %s', copy) == [
        ("want",)
    ]
    assert rows[0]["source_table"] == "discover"
    assert (
        "for the NDL lock held by another NDL client; nothing was requested"
        in (rows[0]["detail"])
    )
    assert session.urls == []
    assert "ndl-lock-held: 1" in out
    assert "pending-released: 1" in out
    assert "release: 1 moved (1 want, 0 queued)" in out
    assert run_rows(migrated_db) == [("discover", "lock-wait-expired")]

    # (2) During the ninth request another session queues; it is granted when
    # the third turn ends and keeps the lock past the run's wait.
    with (
        psycopg.connect(migrated_db, autocommit=True) as obs,
        psycopg.connect(migrated_db, autocommit=True) as other,
    ):
        queued: list = []

        class Session(FakeSession):
            def get(self, url, params=None, headers=None, timeout=None):
                if len(self.urls) == 8:  # this is the ninth
                    queued.append(Background(lambda: locks.lock(other, locks.NDL)))
                    wait_for_waiters(obs, 1)
                return super().get(url, params, headers, timeout)

        session = Session()
        patch_cli(cli, monkeypatch, worker_dsn(migrated_db), session)
        later = tmp_path / "later"
        assert cli.main(["run", "--report-dir", str(later)]) == 0
        assert len(session.urls) == 9  # the scenario's ten, at a turn boundary
        assert queued[0].join(1.0) and queued[0].result is True
    held = [r for r in csv_rows(later) if r["kind"] == "ndl-lock-held"]
    assert len(held) == 1
    # A stop before sending is not a failed request of the harvest's window.
    assert not [r for r in csv_rows(later) if r["kind"] == "request-failed"]
    assert (
        "for a turn at the NDL lock after 9 requests; no further requests"
        in held[0]["detail"]
    )
    assert run_rows(migrated_db)[-1] == ("discover", "lock-wait-expired")
    assert turn_rows(migrated_db) == [("discover", 3, "quota")] * 3


@pytest.mark.docker
def test_run_alone_takes_turns_and_keeps_its_pace(
    migrated_db, tmp_path, monkeypatch, capsys
):
    """Spec "A client alone keeps its pace" and "Spacing holds across the
    hand-off": seven requests in three turns, as discovery_worker, each 30 s
    after the previous one ended or after the take (#237)."""
    import locks
    from tests.load.test_locks import holder_pid
    from tests.load.test_ndl import Timeline

    seed(migrated_db)
    twelve_days_back(migrated_db)
    cli = load_cli()
    line = Timeline()
    events: list = []
    holders: list = []

    with psycopg.connect(migrated_db, autocommit=True) as obs:

        class Session(FakeSession):
            def get(self, url, params=None, headers=None, timeout=None):
                pid = holder_pid(obs, locks.NDL)
                role = obs.execute(
                    "SELECT usename FROM pg_stat_activity WHERE pid = %s", (pid,)
                ).fetchone()
                holders.append(role[0] if role else None)
                events.append(("get", line.now))
                return super().get(url, params, headers, timeout)

        def make(session, budget=None):
            c = REAL_CLIENT(session, min_interval=30, backoff=(0, 0, 0),
                            budget=budget, sleep=line.sleep, clock=line)  # fmt: skip
            spaced = c.space_from_now

            def taken():
                events.append(("take", line.now))
                spaced()

            c.space_from_now = taken
            return c

        patch_cli(cli, monkeypatch, worker_dsn(migrated_db), Session(), make)
        assert cli.main(["run", "--budget", "7", "--report-dir", str(tmp_path)]) == 0
        gets = [i for i, e in enumerate(events) if e[0] == "get"]
        assert len(gets) == 7
        for i in gets:  # duration 0: a request ends when it starts
            assert events[i][1] - events[i - 1][1] >= 30.0
        assert holders == ["discovery_worker"] * 7
        assert turn_rows(migrated_db) == [
            ("discover", 3, "quota"),
            ("discover", 3, "quota"),
            ("discover", 1, "done"),
        ]
        [(run_id,)] = q(migrated_db, "SELECT id FROM ndl_run")
        assert locks.try_lock(obs, locks.NDL)
        assert locks.try_lock(obs, locks.run_key(run_id))
    out = capsys.readouterr().out
    assert "NDL lock" not in out  # no take waited; releases print nothing


@pytest.mark.docker
def test_worker_and_loader_alternate(migrated_db, tmp_path, monkeypatch):
    """Spec "The worker and a loader alternate": the daily run and a
    load:authority client, nine requests each, pass the lock after every
    turn (#237, design D12; fences as test_turns_alternate_in_queue_order)."""
    import threading

    from tests.load.test_locks import (
        OK,
        Background,
        ScriptedSession,
        gate_client,
        requesting,
        wait_for_waiters,
    )

    seed(migrated_db)
    twelve_days_back(migrated_db)
    cli = load_cli()
    events: list = []
    sent = {"W": 0, "L": 0}
    w_in = threading.Event()
    go = threading.Event()
    obs = psycopg.connect(migrated_db, autocommit=True)

    def fence(name, n):
        sent[name] = n
        if name == "W" and n == 1:
            w_in.set()
            go.wait(5)
        if n % 3 == 0:  # the turn's last reply: the other queued, if it can (F4)
            other = "L" if name == "W" else "W"
            wait_for_waiters(obs, 1 if sent[other] < 9 else 0)

    class Session(FakeSession):
        def get(self, url, params=None, headers=None, timeout=None):
            fence("W", len(self.urls) + 1)
            events.append(("W", len(self.urls) + 1))
            return super().get(url, params, headers, timeout)

    loader = gate_client(  # before the patch: cli.ndl is the ndl module
        migrated_db,
        "L",
        ScriptedSession("L", [OK] * 9, events, lambda n: fence("L", n)),
        client="load:authority",
    )
    patch_cli(cli, monkeypatch, worker_dsn(migrated_db), Session())
    try:
        worker = Background(
            lambda: cli.main(["run", "--budget", "9", "--report-dir", str(tmp_path)])
        )
        assert w_in.wait(5)
        other = Background(requesting(*loader[:2], 9))
        wait_for_waiters(obs, 1)
        go.set()
        assert worker.join(20.0) and other.join(20.0)
        assert (worker.error, other.error) == (None, None)
        assert worker.result == 0
        assert [e[0] for e in events] == list("WWWLLL" * 3)
        turns = turn_rows(migrated_db)
        assert all(requests <= 3 for _, requests, _ in turns)
        assert [t for t in turns if t[2] != "done"] == [
            (c, 3, "quota") for c in ("discover", "load:authority") * 3
        ]
    finally:
        go.set()
        loader[2].close()
        obs.close()


@pytest.mark.docker
def test_long_named_wait_stops_the_run(migrated_db, tmp_path, monkeypatch):
    """Spec "A long named wait ends the run's requests": a 429 naming two
    hours stops the run, which says so and exits 0; the wait holds for the
    next run (F3) and for a loader (#237, design D5)."""
    from tests.load.test_locks import OK, ScriptedSession, gate_client

    seed(migrated_db)
    cli = load_cli()

    class Session(FakeSession):
        def get(self, url, params=None, headers=None, timeout=None):
            if len(self.urls) == 1:  # the second request
                self.urls.append(url)
                return Reply(429, b"", {"Retry-After": "7200"})
            return super().get(url, params, headers, timeout)

    session = Session()
    patch_cli(cli, monkeypatch, worker_dsn(migrated_db), session)
    first = tmp_path / "first"
    assert cli.main(["run", "--report-dir", str(first)]) == 0
    assert len(session.urls) == 2
    # modified_at is the refusal's transaction (D5: from the database clock).
    [(named,)] = q(migrated_db, "SELECT not_before - modified_at FROM ndl_pause")
    assert named.total_seconds() >= 7200
    wait = [
        r for r in csv_rows(first)
        if r["kind"] == "request-failed" and r["target"] == ndl.ENDPOINT
    ]  # fmt: skip
    assert len(wait) == 1
    detail = wait[0]["detail"]
    assert detail.startswith("NDL asked every client to wait until ")
    assert detail.endswith(
        "Z (120 min), longer than the run's 60 min; no further requests"
    )
    assert run_rows(migrated_db) == [("discover", "ndl-wait-too-long")]

    # F3: the next run, while the wait stands, requests nothing and says why.
    session = FakeSession()
    patch_cli(cli, monkeypatch, worker_dsn(migrated_db), session)
    again = tmp_path / "again"
    assert cli.main(["run", "--report-dir", str(again)]) == 0
    assert session.urls == []
    rows = csv_rows(again)
    # The OAI fixtures' dcterms:issued dates (2027-01-02 to 2027-01-23) pass
    # soon, after which a harvested copy is released and moved in a later run.
    kinds = [r["kind"] for r in rows if r["kind"] != "pending-released"]
    assert kinds == ["request-failed"]
    assert rows[0]["detail"].startswith("NDL asked every client to wait until ")
    assert run_rows(migrated_db)[-1] == ("discover", "ndl-wait-too-long")

    # A loader waits it out (on its fake clock) before its one request.
    monkeypatch.setattr(cli.ndl, "Client", REAL_CLIENT)  # cli.ndl is ndl
    events: list = []
    slept: list = []
    c, gate, conn = gate_client(
        migrated_db,
        "L",
        ScriptedSession(
            "L", [OK], events, lambda n: slept.append(sum(c._clock.sleeps))
        ),
        client="load:authority",
        max_retry_after=None,
    )
    with conn:
        assert c.get(URL, {}) == b"<x/>"
        c.succeeded()
        gate.close()
    assert events == [("L", 1)]
    assert slept[0] >= 7195
