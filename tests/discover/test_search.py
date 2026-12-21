"""The monthly NDL search (design D4; spec ingestion/discovery), run as
discovery_worker against the seeded series. A fake client stands in for NDL.
Needs Docker."""

import dataclasses

import psycopg
import pytest

import create
import harvest
import search
import series
from harvest import Tally
from locks import LockWaitExpired
from ndl import Candidate
from report import Kind, Report
from tests.discover.conftest import worker_dsn
from tests.discover.test_create import ISBN, q, seed, worker_run
from tests.discover.test_harvest import kinds

LOCATOR = "title=冷たくて 柔らか&publisher=講談社"
STOP = object()  # FakeSearch: stopped by a wait after sending a page


class FakeSearch:
    """ndl.Client's search surface: replies are lists, None for a failure, or
    STOP for a stop by a wait after a page was sent (a search over pages)."""

    def __init__(self, replies, budget=None):
        self.replies = list(replies)
        self.queries: list[tuple[str, str]] = []
        self.failures = 0
        self.budget = budget
        self.stopped = None

    @property
    def gave_up(self):
        return self.stopped is not None or self.failures >= 5

    @property
    def budget_spent(self):
        return self.budget is not None and len(self.queries) >= self.budget

    @property
    def requests_made(self):  # one request a search, sent
        return len(self.queries)

    def search(self, title, publisher):
        self.queries.append((title, publisher))
        reply = self.replies.pop(0)
        if reply is STOP:
            self.stopped = LockWaitExpired(3600)
            return None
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
        [(run.publisher_id, "講談社")],
        report, tally, worker_run(conn),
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
    (sid,) = q(db, "SELECT id FROM discovery_source")[0]
    assert search.due_sources(conn) == [
        search.Source(sid, run.expression_id, "冷たくて 柔らか", "講談社")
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


def test_source_checked_listed_only_after_success(env):
    db, conn, run = env
    set_source(db)
    report, _ = check(conn, run, FakeSearch([None]))
    assert kinds(report, Kind.SOURCE_CHECKED) == []
    report, _ = check(conn, run, FakeSearch([[volume()]]))
    (line,) = kinds(report, Kind.SOURCE_CHECKED)
    assert line.source_table == "ndl_search"
    assert line.target == "冷たくて 柔らか" and line.detail == "1 records"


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
    # A stop by a wait between a search's pages ends the phase, with no
    # failure line: no request failed (the runner reports the stop).
    client = FakeSearch([STOP, [volume()]])
    report, _ = check(conn, run, client)
    assert len(client.queries) == 1 and kinds(report, Kind.REQUEST_FAILED) == []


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
        # The 体現形's origin first, lane rows before it (RESTRICT; design D22).
        c.execute("DELETE FROM release_origin_harvest")
        c.execute("DELETE FROM release_origin_search")
        c.execute("DELETE FROM release_origin")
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
    outcome = series.classify(
        harvested, [run], known, seen, [(run.publisher_id, "講談社")]
    )
    report, tally = Report(), Tally()

    harvest.handle(
        conn, harvested, outcome, report, tally, known, seen,
        origin=create.Origin(worker_run(conn), "harvest"),
    )  # fmt: skip
    assert tally.created == 1
    report2, tally2 = check(conn, run, FakeSearch([[volume()]]), known, seen)
    assert tally2.created == 0 and tally2.seen == 1
    assert q(db, 'SELECT count(*) FROM "体現形" WHERE isbn = %s', ISBN) == [(1,)]


def test_result_matching_two_followed_series_goes_to_review(env):
    # Issue #117 (owner, 2026-12-13): each result is classified against every
    # followed series, so a record two of them match is reviewed, not filed
    # silently under the series that was searched.
    db, conn, run = env
    set_source(db)
    other = dataclasses.replace(
        run,
        expression_id=run.expression_id + 1000,
        series_ids=(),
        edition_type="新装版" if run.edition_type != "新装版" else "文庫版",
    )
    report, tally = Report(), Tally()
    search.check_sources(
        conn, FakeSearch([[volume()]]), [run, other], set(), set(),
        [(run.publisher_id, "講談社")], report, tally, worker_run(conn),
    )  # fmt: skip
    (item,) = kinds(report, Kind.DISCOVERY_REVIEW)
    assert "several edition runs" in item.detail
    assert tally.reviewed == 1 and tally.created == 0
    assert q(db, 'SELECT count(*) FROM "体現形" WHERE isbn = %s', ISBN) == [(0,)]


def test_search_volume_records_its_source(env):
    # Spec "A volume from the monthly search": the run, the item's guid and the
    # source searched.
    db, conn, run = env
    set_source(db)
    guid = "https://ndlsearch.ndl.go.jp/books/R100000002-I034383003"
    found = dataclasses.replace(volume(), record_id=guid)
    report, tally = Report(), Tally()
    run_id = worker_run(conn)
    search.check_sources(
        conn,
        FakeSearch([[found]]),
        [run],
        set(),
        set(),
        [(run.publisher_id, "講談社")],
        report,
        tally,
        run_id,
    )
    assert tally.created == 1
    assert q(
        db,
        "SELECT s.ndl_run_id, s.record_identifier, s.discovery_source_id = d.id "
        "FROM release_origin_search AS s, discovery_source AS d "
        "WHERE d.kind = 'ndl_search'",
    ) == [(run_id, guid, True)]


def test_parse_locator_handles_ampersand_in_title():
    assert search.parse_locator("title=A&B 1&publisher=講談社") == ("A&B 1", "講談社")
    assert search.parse_locator(LOCATOR) == ("冷たくて 柔らか", "講談社")


def add_manifestation(db, publisher, volume, released, isbn):
    """Another 巻 (of the seeded 新装版 run) with a 体現形 by a new publisher;
    released is a SQL date literal or NULL."""
    with psycopg.connect(db, autocommit=True) as c:
        pid = c.execute(
            'INSERT INTO "出版社" (native_name, english_name) VALUES (%s, %s) '
            "RETURNING id",
            (publisher, publisher),
        ).fetchone()[0]
        kid = c.execute(
            'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
            "SELECT id, '新装版', %s FROM \"表現形\" RETURNING id",
            (volume,),
        ).fetchone()[0]
        if isbn is not None:
            c.execute(
                'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "出版社_id", '
                f'"成年コミック", "版表示", release_date) '
                f"VALUES (%s, '冊子', %s, %s, false, '通常版', {released})",
                (kid, isbn, pid),
            )


def locator(db):
    return q(db, "SELECT locator FROM discovery_source")[0][0]


def test_source_takes_publisher_of_newest_manifestation(env):
    db, conn, _ = env
    with psycopg.connect(db, autocommit=True) as c:
        c.execute("UPDATE \"体現形\" SET release_date = '2026-01-01'")
    add_manifestation(db, "新潮社", "2", "'2026-06-01'", "9784088854090")
    add_manifestation(db, "集英社", "3", "'2025-06-01'", "9784088854106")
    search.ensure_sources(conn, Report())
    assert locator(db) == "title=冷たくて 柔らか&publisher=新潮社"


def test_source_tiebreaks_null_date_and_natural_volume(env):
    db, conn, _ = env
    # The seeded 体現形 (講談社, 巻 1) has a NULL date: any dated one beats it.
    add_manifestation(db, "新潮社", "25.2", "'2026-06-01'", "9784088854090")
    add_manifestation(db, "集英社", "25.10", "'2026-06-01'", "9784088854106")
    search.ensure_sources(conn, Report())
    assert locator(db) == "title=冷たくて 柔らか&publisher=集英社"


def test_source_ignores_volume_without_manifestation(env):
    db, conn, _ = env
    add_manifestation(db, "新潮社", "2", None, None)  # a 巻 and no 体現形
    search.ensure_sources(conn, Report())
    assert locator(db) == LOCATOR


def test_due_sources_order(env):
    db, conn, _ = env
    with psycopg.connect(db, autocommit=True) as c:
        c.execute(
            'INSERT INTO "表現形" ("著作_id", language, "典拠形アクセス・ポイント") '
            'SELECT "著作_id", \'ja\', x FROM "表現形", '
            "unnest(ARRAY['b', 'c']) AS x"
        )
        c.execute(
            'INSERT INTO discovery_source ("表現形_id", kind, locator, '
            "last_checked_at) SELECT id, 'ndl_search', 'title=' || id || "
            "'&publisher=P', CASE id WHEN 2 THEN now() - interval '31 days' "
            "WHEN 3 THEN now() - interval '40 days' END FROM \"表現形\""
        )
    assert [s.expression_id for s in search.due_sources(conn)] == [1, 3, 2]


def test_budget_spent_stops_searching(env):
    db, conn, run = env
    set_source(db)
    with psycopg.connect(db, autocommit=True) as c:
        c.execute(
            'INSERT INTO "表現形" ("著作_id", language, "典拠形アクセス・ポイント") '
            "SELECT \"著作_id\", 'ja', 'b' FROM \"表現形\""
        )
        c.execute(
            'INSERT INTO discovery_source ("表現形_id", kind, locator) '
            "SELECT max(id), 'ndl_search', 'title=B&publisher=P' FROM \"表現形\""
        )
    client = FakeSearch([[], []], budget=1)
    check(conn, run, client)
    assert len(client.queries) == 1
    assert q(
        db, "SELECT count(*) FROM discovery_source WHERE last_checked_at IS NULL"
    ) == [(1,)]
