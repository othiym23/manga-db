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
from test_create import q, seed, worker_dsn
from test_harvest import LAST, page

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


@pytest.mark.docker
def test_report_lists_checked_failed_created(env):
    _, conn = env
    session = FakeSession(status=503)
    report = Report()
    runner.run(conn, client(session), report)
    [line] = summary(report)
    for word in ("created", "seen", "unmatched", "no-isbn", "reviewed",
                 "awaiting-isbn", "requests", "refusals"):  # fmt: skip
        assert word in line.detail
    failed = [i for i in report.items if i.kind == Kind.REQUEST_FAILED]
    assert any("503" in i.detail for i in failed)
    assert any(oai.ENDPOINT in i.detail or oai.ENDPOINT in i.target for i in failed)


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
