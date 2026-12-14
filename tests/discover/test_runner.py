"""The daily run and its command line (design D7, D8, D10; spec
ingestion/discovery, "Each run writes a report"). NDL is a fake requests
session that records every URL; the run connects as discovery_worker.
Needs Docker."""

import csv
import importlib.util
from pathlib import Path

import psycopg
import pytest

import ndl
import oai
import runner
from report import Kind, Report
from tests.discover.conftest import worker_dsn
from tests.discover.test_create import q, seed
from tests.discover.test_harvest import LAST, page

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


def client(session, budget=90):
    return REAL_CLIENT(session, min_interval=0, backoff=(0, 0, 0), budget=budget,
                      sleep=lambda s: None)  # fmt: skip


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
    order = []
    for mod, name in (
        (runner.search, "ensure_sources"),
        (runner.harvest, "harvest"),
        (runner.search, "check_sources"),
        (runner.ndl, "run"),
    ):
        real = getattr(mod, name)

        def spy(*a, _real=real, _name=name, **k):
            order.append(_name)
            return _real(*a, **k)

        monkeypatch.setattr(mod, name, spy)
    session = FakeSession()
    c = client(session, budget=3)
    runner.run(conn, c, Report())
    assert order == ["ensure_sources", "harvest", "check_sources", "run"]
    # A first run walks seven day windows; they spend the whole budget of 3,
    # so the search and ISBN phases had none left.
    assert c.requests_made == 3
    assert session.urls == [oai.ENDPOINT] * 3
    assert q(db, "SELECT count(*) FROM discovery_source") == [(1,)]


@pytest.mark.docker
def test_budget_is_shared_across_phases(env):
    _, conn = env
    session = FakeSession()
    c = client(session, budget=1)
    runner.run(conn, c, Report())
    assert len(session.urls) == 1  # the harvest spent it; no search followed
    assert session.urls == [oai.ENDPOINT]


@pytest.mark.docker
def test_requests_only_to_ndl(env):
    _, conn = env
    session = FakeSession()
    runner.run(conn, client(session), Report())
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
        runner.run(conn, client(ThreeSourceSession()), report)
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
    runner.run(conn, client(FakeSession(status=503)), report)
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
def test_ndl_down_exits_zero_with_report(migrated_db, tmp_path, monkeypatch):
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


@pytest.mark.docker
def test_lock_held_skips_the_run(migrated_db, tmp_path, monkeypatch, capsys):
    """#216: another session holds the NDL lock past the wait: no request, an
    ndl-lock-held report line, exit 0."""
    import locks

    seed(migrated_db)
    cli = load_cli()
    assert cli.WAIT == 3600.0
    monkeypatch.setattr(cli, "WAIT", 1.0)
    session = FakeSession()
    monkeypatch.setenv("DISCOVER_DSN", worker_dsn(migrated_db))
    monkeypatch.setattr(cli.requests, "Session", lambda: session)
    monkeypatch.setattr(
        cli.ndl, "Client",
        lambda session, budget=None: client(session, budget),
    )  # fmt: skip
    with psycopg.connect(migrated_db, autocommit=True) as other:
        assert locks.try_lock(other, locks.NDL)
        assert cli.main(["run", "--report-dir", str(tmp_path)]) == 0
    [path] = tmp_path.glob("discover-*.csv")
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert [r["kind"] for r in rows] == ["ndl-lock-held"]
    assert rows[0]["source_table"] == "discover"
    assert "waited " in rows[0]["detail"]
    assert "nothing was requested" in rows[0]["detail"]
    assert session.urls == []
    out = capsys.readouterr().out
    assert "discover: waiting for the NDL lock (up to " in out
    assert "ndl-lock-held: 1" in out


@pytest.mark.docker
def test_run_holds_the_lock_and_spaces_its_first_request(
    migrated_db, tmp_path, monkeypatch, capsys
):
    """#216: the run holds the NDL lock, as discovery_worker, for every
    request; its first request comes 30 s after the take; the hold ends with
    the run."""
    import locks
    from tests.load.test_locks import holder_pid

    seed(migrated_db)
    cli = load_cli()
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
                events.append(("get", url))
                return super().get(url, params, headers, timeout)

        monkeypatch.setenv("DISCOVER_DSN", worker_dsn(migrated_db))
        monkeypatch.setattr(cli.requests, "Session", lambda: Session())
        monkeypatch.setattr(
            cli.ndl, "Client",
            lambda session, budget=None: REAL_CLIENT(
                session, min_interval=30, backoff=(0, 0, 0), budget=budget,
                sleep=lambda s: events.append(("sleep", s)), clock=lambda: 0.0,
            ),
        )  # fmt: skip
        assert cli.main(["run", "--report-dir", str(tmp_path)]) == 0
        assert events[0] == ("sleep", 30.0)
        assert events[1][0] == "get"
        assert holders and set(holders) == {"discovery_worker"}
        out = capsys.readouterr().out
        assert out.index("discover: took the NDL lock") < out.index(
            "discover: released the NDL lock"
        )
        assert locks.try_lock(obs, locks.NDL)  # the hold ended with the run
