"""The monthly NDL search (design D4; spec ingestion/discovery), run as
discovery_worker against the seeded series. A fake client stands in for NDL.
Needs Docker."""

import psycopg
import pytest

import harvest
import search
import series
from harvest import Tally
from ndl import Candidate
from report import Kind, Report
from test_create import ISBN, q, seed, worker_dsn
from test_harvest import kinds

LOCATOR = "title=冷たくて 柔らか&publisher=講談社"


class FakeSearch:
    """ndl.Client's search surface: replies are lists, or None for a failure."""

    def __init__(self, replies, budget=None):
        self.replies = list(replies)
        self.queries: list[tuple[str, str]] = []
        self.failures = 0
        self.budget = budget

    @property
    def gave_up(self):
        return self.failures >= 5

    @property
    def budget_spent(self):
        return self.budget is not None and len(self.queries) >= self.budget

    def search(self, title, publisher):
        self.queries.append((title, publisher))
        reply = self.replies.pop(0)
        self.failures = self.failures + 1 if reply is None else 0
        return reply


def volume(number="8", isbn=ISBN):
    return Candidate(f"冷たくて 柔らか {number}", number, "講談社", frozenset({isbn}))


@pytest.fixture
def env(migrated_db):
    run = seed(migrated_db)
    with psycopg.connect(worker_dsn(migrated_db)) as conn:
        yield migrated_db, conn, run


def sources(db):
    return q(db, "SELECT kind, locator, enabled FROM discovery_source")


def set_source(db, enabled=True, checked="NULL"):
    with psycopg.connect(db, autocommit=True) as c:
        c.execute(
            'INSERT INTO discovery_source ("表現形_id", kind, locator, enabled, '
            f"last_checked_at) SELECT id, 'ndl_search', %s, %s, {checked} "
            'FROM "表現形"',
            (LOCATOR, enabled),
        )


def check(conn, run, client, known=None, seen=None):
    report, tally = Report(), Tally()
    search.check_sources(
        conn, client, [run],
        set() if known is None else known,
        set() if seen is None else seen,
        report, tally,
    )  # fmt: skip
    return report, tally


def test_followed_series_gains_one_source(env):
    db, conn, _ = env
    assert search.ensure_sources(conn, Report()) == 1
    assert search.ensure_sources(conn, Report()) == 0
    assert sources(db) == [("ndl_search", LOCATOR, True)]


def test_disabled_source_left_alone(env):
    db, conn, run = env
    set_source(db, enabled=False)
    assert search.ensure_sources(conn, Report()) == 0
    client = FakeSearch([[]])
    check(conn, run, client)
    assert client.queries == [] and len(sources(db)) == 1


def test_recently_checked_source_waits(env):
    db, conn, run = env
    set_source(db, checked="now() - interval '10 days'")
    client = FakeSearch([[]])
    check(conn, run, client)
    assert client.queries == []
    assert search.due_sources(conn) == []


def test_old_source_is_due(env):
    db, conn, run = env
    set_source(db, checked="now() - interval '31 days'")
    assert search.due_sources(conn) == [
        search.Source(1, run.expression_id, "冷たくて 柔らか", "講談社")
    ]


def test_completed_series_not_searched(env):
    db, conn, run = env
    set_source(db)
    with psycopg.connect(db, autocommit=True) as c:
        c.execute('UPDATE "著作" SET "連載状況" = \'完結\'')
    client = FakeSearch([[]])
    check(conn, run, client)
    assert client.queries == []
    assert search.ensure_sources(conn, Report()) == 0


def test_last_checked_set_only_on_success(env):
    db, conn, run = env
    set_source(db)
    check(conn, run, FakeSearch([None]))
    assert q(db, "SELECT last_checked_at FROM discovery_source") == [(None,)]
    check(conn, run, FakeSearch([[]]))
    assert q(db, "SELECT last_checked_at IS NOT NULL FROM discovery_source") == [
        (True,)
    ]


def test_failed_query_reported_and_run_continues(env):
    db, conn, run = env
    set_source(db)
    with psycopg.connect(db, autocommit=True) as c:
        c.execute(
            'INSERT INTO "表現形" ("著作_id", language, "典拠形アクセス・ポイント") '
            "SELECT \"著作_id\", 'ja', 'second' FROM \"表現形\""
        )
        c.execute(
            'INSERT INTO discovery_source ("表現形_id", kind, locator) '
            "SELECT max(id), 'ndl_search', 'title=B&publisher=P' FROM \"表現形\""
        )
    client = FakeSearch([None, [volume()]])
    report, tally = check(conn, run, client)
    assert len(client.queries) == 2
    (failed,) = kinds(report, Kind.REQUEST_FAILED)
    assert "冷たくて 柔らか" in failed.target
    assert tally.created == 1
    assert q(
        db, "SELECT count(*) FROM discovery_source WHERE last_checked_at IS NULL"
    ) == [(1,)]


def test_stops_when_client_gave_up(env):
    db, conn, run = env
    set_source(db)
    client = FakeSearch([[]])
    client.failures = 5
    check(conn, run, client)
    assert client.queries == []


def test_ensure_sources_skips_series_without_manifestation(env):
    db, conn, _ = env
    with psycopg.connect(db, autocommit=True) as c:
        c.execute('DELETE FROM "体現形_シリーズ"')
        c.execute('DELETE FROM "体現形"')
    report = Report()
    assert search.ensure_sources(conn, report) == 0
    assert sources(db) == []
    (item,) = kinds(report, Kind.DISCOVERY_REVIEW)
    assert item.target == "冷たくて 柔らか"


def test_same_isbn_in_harvest_and_search_creates_once(env):
    db, conn, run = env
    set_source(db)
    known, seen = set(), set()
    harvested = volume()
    outcome = series.classify(harvested, [run], known, seen)
    report, tally = Report(), Tally()

    harvest.handle(conn, harvested, outcome, report, tally, known, seen)
    assert tally.created == 1
    report2, tally2 = check(conn, run, FakeSearch([[volume()]]), known, seen)
    assert tally2.created == 0 and tally2.seen == 1
    assert q(db, 'SELECT count(*) FROM "体現形" WHERE isbn = %s', ISBN) == [(1,)]


def test_parse_locator_handles_ampersand_in_title():
    assert search.parse_locator("title=A&B 1&publisher=講談社") == ("A&B 1", "講談社")
    assert search.parse_locator(LOCATOR) == ("冷たくて 柔らか", "講談社")
