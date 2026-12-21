"""The JPRO harvest on NDL's clock (design D1, D2, D8; spec ingestion/discovery).

NDL replies are the trimmed fixtures, edited in the test where a page needs
another responseDate or completeListSize; a fake client returns them in order
and records the params. The harvest runs as discovery_worker. Needs Docker."""

import contextlib
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest

import create
import harvest
import ndl
import oai
import series
from harvest import Tally
from oai import Record
from publisher_names import load_names
from report import Kind, Report
from tests.discover.conftest import worker_dsn
from tests.discover.test_create import ISBN, OTHER, make_run, seed, worker_run

FIXTURES = Path(__file__).parent / "fixtures"
PAGE = (FIXTURES / "oai-jpro-book-page.xml").read_text()  # 3 records, a token
LAST = (FIXTURES / "oai-jpro-book-last-page.xml").read_text()  # 2, no token
TOKEN = re.search(r"<resumptionToken[^>]*>([^<]+)<", PAGE)[1]
R = datetime(2026, 12, 13, 13, 44, 42, tzinfo=UTC)  # the fixtures' responseDate
H = timedelta(hours=1)
SET = "jpro-book"


def stamp(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def page(text: str = LAST, response: datetime = R, size: int | None = None) -> bytes:
    text = text.replace(
        f"<responseDate>{stamp(R)}<", f"<responseDate>{stamp(response)}<"
    )
    if size is not None:
        text = text.replace('completeListSize="1140"', f'completeListSize="{size}"')
    return text.encode()


def oai_error(code: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
        f"<responseDate>{stamp(R)}</responseDate>"
        f'<error code="{code}">expired</error></OAI-PMH>'
    ).encode()


class FakeClient:
    """ndl.Client's surface: get returns the next page (None = a failed
    request), gave_up and budget_spent as the real one counts them."""

    def __init__(self, pages, budget=None):
        self.pages = list(pages)
        self.params: list[dict] = []
        self.budget = budget
        self.requests_made = 0
        self.failures = 0
        self.stopped = None  # the wait that stopped the client

    @property
    def gave_up(self):
        return self.stopped is not None or self.failures >= 5

    @property
    def budget_spent(self):
        return self.budget is not None and self.requests_made >= self.budget

    def get(self, endpoint, params):
        assert endpoint == oai.ENDPOINT
        if self.gave_up or self.budget_spent:
            return None
        self.params.append(params)
        self.requests_made += 1
        body = self.pages.pop(0) if self.pages else None
        if body is None:
            self.failures += 1  # a request that used up its retries
        return body

    def succeeded(self):
        self.failures = 0

    def whole(self):
        return contextlib.nullcontext()

    def failed(self):
        self.failures += 1


@pytest.fixture
def db(migrated_db):
    return migrated_db


def set_progress(db, through: datetime) -> None:
    with psycopg.connect(db, autocommit=True) as c:
        c.execute(
            "INSERT INTO discovery_harvest (set_spec, harvested_through) "
            "VALUES (%s, %s)",
            (SET, through),
        )


def _stamp_of(t: datetime) -> str:
    return harvest._stamp(t)


def progress(db) -> datetime | None:
    with psycopg.connect(db) as c:
        row = c.execute(
            "SELECT harvested_through FROM discovery_harvest WHERE set_spec = %s",
            (SET,),
        ).fetchone()
    return None if row is None else row[0]


def go(
    db, pages, now, runs=(), budget=None, known=None, seen=None, client=None, names=()
):
    """One harvest as discovery_worker; return (client, report, tally)."""
    client = client or FakeClient(pages, budget)
    report, tally = Report(), Tally()
    with psycopg.connect(worker_dsn(db)) as conn:
        harvest.harvest(
            conn,
            client,
            list(runs),
            set() if known is None else known,
            set() if seen is None else seen,
            list(names),
            report,
            tally,
            lambda: now,
            make_run(db),
        )
    return client, report, tally


def kinds(report: Report, kind: Kind):
    return [i for i in report.items if i.kind == kind]


# --- the window walk -------------------------------------------------------


def test_next_run_starts_a_day_before_last_end(db):
    last_end = datetime(2026, 12, 14, 18, 30, tzinfo=UTC)
    set_progress(db, last_end)
    client, _, _ = go(db, [page(response=last_end + timedelta(seconds=5))], last_end)
    assert client.params == [oai.list_params(last_end - timedelta(days=1), None)]
    assert client.params[0]["from"] == "2026-12-13T18:30:00Z"


def test_last_window_has_no_until(db):
    set_progress(db, R - 36 * H)  # start R-60h: two closed windows, then open
    client, _, _ = go(db, [page(), page(), page()], R)
    assert client.params == [
        oai.list_params(R - 60 * H, R - 36 * H),
        oai.list_params(R - 36 * H, R - 12 * H),
        oai.list_params(R - 12 * H, None),
    ]
    assert progress(db) == R


def test_progress_is_ndl_response_date(db):
    set_progress(db, R)
    answered = R + timedelta(minutes=16)
    go(db, [page(response=answered)], R)  # one open window
    assert progress(db) == answered


def test_ndl_clock_not_worker_clock(db):
    """A worker clock days ahead does not add windows NDL hasn't reached."""
    set_progress(db, R - 12 * H)
    client, _, _ = go(db, [page(), page()], R + timedelta(days=3))
    assert client.params == [
        oai.list_params(R - 36 * H, R - 12 * H),
        oai.list_params(R - 12 * H, None),
    ]
    assert progress(db) == R


def test_resumption_token_followed(db):
    set_progress(db, R)
    later = R + timedelta(minutes=1)
    client, _, _ = go(db, [page(PAGE), page(response=later)], R)
    assert client.params == [
        oai.list_params(R - 24 * H, None),
        oai.resume_params(TOKEN),
    ]
    assert progress(db) == R  # the first page's responseDate, not the last's


@pytest.mark.docker
def test_harvest_list_is_one_turn(db):
    """Spec "A harvest list is not split": a list of four pages (three
    resumptionTokens) is fetched in one turn, though a loader queued at the
    first page (#237, design D3, D6)."""
    from tests.load.test_locks import (
        OK,
        Background,
        ScriptedSession,
        gate_client,
        requesting,
        wait_for_waiters,
    )
    from tests.load.test_ndl import Reply

    set_progress(db, R)  # one open window
    events: list = []
    loader: list = []
    obs = psycopg.connect(db, autocommit=True)
    lc, lgate, lconn = gate_client(
        db, "L", ScriptedSession("L", [OK], events), client="load:authority"
    )

    def queue_loader(n):
        if n == 1:
            loader.append(Background(requesting(lc, lgate, 1)))
            wait_for_waiters(obs, 1)

    pages = [Reply(200, page(PAGE))] * 3 + [Reply(200, page())]
    wc, wgate, wconn = gate_client(
        worker_dsn(db),
        "W",
        ScriptedSession("W", pages, events, queue_loader),
        client="discover",
    )
    try:
        _, report, _ = go(db, [], R, client=wc)
        wgate.close()
        assert loader[0].join(5.0) and loader[0].error is None
        assert events == [("W", 1), ("W", 2), ("W", 3), ("W", 4), ("L", 1)]
        [window] = kinds(report, Kind.HARVEST_WINDOW)
        assert "11 records" in window.detail  # 3 x 3 + 2
        first = obs.execute(
            "SELECT r.client, t.requests, t.ended_by FROM ndl_turn AS t "
            "INNER JOIN ndl_run AS r ON r.id = t.run_id ORDER BY t.taken_at LIMIT 1"
        ).fetchone()
        assert first == ("discover", 4, "quota")
    finally:
        for conn in (wconn, lconn, obs):
            conn.close()


def test_interrupted_window_leaves_progress(db):
    set_progress(db, R)
    client, report, _ = go(db, [page(PAGE), None], R)
    assert len(client.params) == 2
    assert progress(db) == R
    assert len(kinds(report, Kind.REQUEST_FAILED)) == 1
    assert not kinds(report, Kind.HARVEST_WINDOW)
    # the next run asks for the same window again
    again, _, _ = go(db, [page()], R)
    assert again.params[0] == client.params[0]


def test_oai_error_is_a_failed_request(db):
    set_progress(db, R)
    client, report, _ = go(db, [page(PAGE), oai_error("badResumptionToken")], R)
    assert len(client.params) == 2
    assert progress(db) == R
    (failed,) = kinds(report, Kind.REQUEST_FAILED)
    assert "badResumptionToken" in failed.detail


def test_unreadable_reply_is_a_failed_request(db):
    set_progress(db, R)
    client, report, _ = go(db, [b"<html>busy</html>", page()], R)
    assert len(client.params) == 1  # the harvest stops for this run
    assert progress(db) == R
    assert len(kinds(report, Kind.REQUEST_FAILED)) == 1


class _Reply:
    status_code = 200
    headers: dict = {}

    def __init__(self, content):
        self.content = content


class _Session:
    def __init__(self, bodies):
        self.bodies = list(bodies)
        self.calls = 0

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls += 1
        return _Reply(self.bodies.pop(0))


def test_five_unreadable_pages_in_a_row_give_up(db):
    """A 200 that cannot be read is a failed request, with the real client."""
    set_progress(db, R)
    session = _Session([b"<html>busy", oai_error("badArgument")] * 3)
    client = ndl.Client(session, min_interval=0, sleep=lambda s: None)
    for _ in range(5):
        assert not client.gave_up
        go(db, [], R, client=client)
    assert client.gave_up
    go(db, [], R, client=client)
    assert session.calls == 5  # the sixth run asked nothing
    assert progress(db) == R


def test_readable_page_resets_failures(db):
    set_progress(db, R)
    session = _Session([page()])
    client = ndl.Client(session, min_interval=0, sleep=lambda s: None)
    client.failures = 4
    go(db, [], R, client=client)
    assert client.failures == 0
    assert progress(db) == R


def test_first_run_starts_seven_days_back(db):
    client, _, _ = go(db, [page()] * 8, R)
    assert client.params[0] == oai.list_params(R - timedelta(days=7), R - 6 * 24 * H)
    # six closed days, then the open window from R-24h (R-24h + 24h is not
    # before NDL's present R)
    assert len(client.params) == 7
    assert client.params[-1] == oai.list_params(R - 24 * H, None)
    assert "until" not in client.params[-1]
    assert progress(db) == R


def test_oversized_window_is_halved(db):
    # overlap [R-48h, R-24h) is read; [R-24h, R) lies after the stored value
    set_progress(db, R - 24 * H)
    # NDL answers at R+1h, so [R-24h, R) is a closed window
    big = page(PAGE, size=300_000, response=R + H)
    rest = [page(response=R + H)] * 3
    client, report, _ = go(db, [page(response=R + H), big, *rest], R + H)
    assert client.params == [
        oai.list_params(R - 48 * H, R - 24 * H),
        oai.list_params(R - 24 * H, R),
        oai.list_params(R - 24 * H, R - 12 * H),  # no resumptionToken followed
        oai.list_params(R - 12 * H, R),
        oai.list_params(R, None),
    ]
    assert progress(db) == R + H
    assert not kinds(report, Kind.HARVEST_SKIPPED)


def test_unsplittable_window_skipped_and_reported(db):
    start = R - timedelta(minutes=2)
    set_progress(db, start)  # overlap [start-24h, start) is read normally
    big = page(PAGE, size=300_000)
    # open window of 2 min -> halves of 1 min; the first is still oversized
    client, report, _ = go(db, [page(), big, big, page()], R - timedelta(seconds=30))
    minute = start + timedelta(minutes=1)
    assert client.params == [
        oai.list_params(start - 24 * H, start),
        oai.list_params(start, None),
        oai.list_params(start, minute),
        oai.list_params(minute, None),
    ]
    (skipped,) = kinds(report, Kind.HARVEST_SKIPPED)
    assert stamp(start) in skipped.target and stamp(minute) in skipped.target
    assert "300000" in skipped.detail
    assert progress(db) == R


def test_one_minute_open_window_skipped(db):
    start = R - timedelta(minutes=1)
    set_progress(db, start)
    big = page(PAGE, size=10_001)
    client, report, _ = go(db, [page(), big], R - timedelta(seconds=30))
    assert client.params[1] == oai.list_params(start, None)
    assert len(client.params) == 2
    assert len(kinds(report, Kind.HARVEST_SKIPPED)) == 1
    assert progress(db) == R  # moved past it


def test_oversized_overlap_skipped_and_progress_never_drops(db):
    """Run 1: the overlap window is oversized (skipped, not split), the open
    window is oversized and split, and the budget runs out mid-split. Run 2
    skips the overlap again and reaches new time."""
    set_progress(db, R)
    later = R + 2 * H
    big = page(PAGE, size=300_000, response=later)
    first = [big, big, page(PAGE, response=later)]
    client, report, _ = go(db, first, R + timedelta(minutes=1), budget=3)
    assert client.params == [
        oai.list_params(R - 24 * H, R),  # the overlap, wholly before R
        oai.list_params(R, None),
        oai.list_params(R, R + H),  # resume would exceed the budget
    ]
    (overlap,) = kinds(report, Kind.HARVEST_SKIPPED)
    assert "overlap" in overlap.detail
    assert progress(db) == R  # never below the stored value

    client, report, _ = go(db, [big, page(response=later + H)], later)
    assert client.params == [
        oai.list_params(R - 24 * H, R),
        oai.list_params(R, None),
    ]
    (overlap,) = kinds(report, Kind.HARVEST_SKIPPED)
    assert "overlap" in overlap.detail
    assert progress(db) == later + H


def test_budget_spent_without_progress_is_reported(db):
    """Issue #116: when the budget runs out and harvested_through did not move,
    the report says so (watch only: the budget is unchanged)."""
    set_progress(db, R)
    later = R + 2 * H
    big = page(PAGE, size=300_000, response=later)
    _, report, _ = go(db, [big, big, page(PAGE, response=later)], R, budget=3)
    assert progress(db) == R
    (line,) = kinds(report, Kind.SUMMARY)
    assert "did not advance" in line.detail and "budget" in line.detail
    assert _stamp_of(R) in line.target


def test_progress_made_is_not_reported_as_a_stall(db):
    set_progress(db, R)
    _, report, _ = go(db, [page(response=R + H)], R)
    assert progress(db) == R + H
    assert not kinds(report, Kind.SUMMARY)


def test_progress_never_moves_backwards(db):
    """NDL answering with a time before the stored value leaves it alone."""
    set_progress(db, R + H)
    go(db, [page()], R)  # open window [R-23h, ...) answered at R
    assert progress(db) == R + H


def test_list_of_exactly_oversized_is_read(db):
    set_progress(db, R)
    client, report, _ = go(db, [page(PAGE, size=10_000), page()], R)
    assert client.params[1] == oai.resume_params(TOKEN)
    assert not kinds(report, Kind.HARVEST_SKIPPED)


def test_harvest_window_reported(db):
    set_progress(db, R - 12 * H)
    _, report, _ = go(db, [page(PAGE), page(), page()], R)
    closed, open_ = kinds(report, Kind.HARVEST_WINDOW)
    assert stamp(R - 36 * H) in closed.target and stamp(R - 12 * H) in closed.target
    assert "5 records" in closed.detail  # 3 + 2, the deleted one dropped
    assert stamp(R - 12 * H) in open_.target and stamp(R) in open_.target
    assert "2 records" in open_.detail


def test_budget_spent_stops_between_pages(db):
    set_progress(db, R)
    client, report, _ = go(db, [page(PAGE), page()], R, budget=1)
    assert len(client.params) == 1
    assert progress(db) == R
    assert not kinds(report, Kind.REQUEST_FAILED)  # not a failure
    assert not kinds(report, Kind.HARVEST_WINDOW)


def test_gave_up_client_requests_nothing(db):
    set_progress(db, R)
    client = FakeClient([page()])
    client.failures = 5
    report = Report()
    with psycopg.connect(worker_dsn(db)) as conn:
        harvest.harvest(
            conn, client, [], set(), set(), [], report, Tally(), lambda: R, make_run(db)
        )
    assert client.params == []
    assert progress(db) == R


def test_records_are_classified(db):
    """The KADOKAWA fixture record is 巻 1 of a followed run that has 巻 1."""
    run = series.Run(
        1, "単行本", "貧乏家族の長男はやがて『魔王』に成り上がる", frozenset({"1"}),
        10, 1, "ＫＡＤＯＫＡＷＡ", False, (), frozenset({"単行本"}),
        frozenset({"1"}), publisher_names=("ＫＡＤＯＫＡＷＡ",),
    )  # fmt: skip
    set_progress(db, R)
    names = [(1, "ＫＡＤＯＫＡＷＡ")]
    _, report, tally = go(db, [page(PAGE), page()], R, runs=[run], names=names)
    (awaiting,) = kinds(report, Kind.KNOWN_AWAITING_ISBN)
    assert "9784049525755" in awaiting.source_record
    assert tally.awaiting == 1
    assert tally.unmatched == 4


def test_variant_recorded_then_found(migrated_db):
    """An unknown 出版者 for a followed series is recorded, not created, and
    its ISBN stays unseen; once the owner links it, the same window creates."""
    db = migrated_db
    run = replace(seed(db), edition_type="新装版")
    names = [(run.publisher_id, "講談社")]
    text = PAGE.replace(
        "貧乏家族の長男はやがて『魔王』に成り上がる 1", "冷たくて 柔らか 8"
    )
    isbn = "9784049525755"
    set_progress(db, R)
    _, report, tally = go(db, [page(text), page()], R, runs=[run], names=names)
    (line,) = kinds(report, Kind.PUBLISHER_VARIANT)
    assert "ＫＡＤＯＫＡＷＡ" in line.detail or "ＫＡＤＯＫＡＷＡ" in line.target
    assert tally.variants == 1 and tally.created == 0
    # The same window again: the variant is already recorded, so it is neither
    # reported nor counted (M4).
    with psycopg.connect(db, autocommit=True) as c:
        c.execute("UPDATE discovery_harvest SET harvested_through = %s", (R,))
    _, report, tally = go(db, [page(text), page()], R, runs=[run], names=names)
    assert kinds(report, Kind.PUBLISHER_VARIANT) == [] and tally.variants == 0
    with psycopg.connect(db) as c:
        assert c.execute(
            'SELECT count(*) FROM "体現形" WHERE isbn = %s', (isbn,)
        ).fetchone() == (0,)
        assert c.execute(
            "SELECT count(*) FROM seen_identifier WHERE identifier = %s", (isbn,)
        ).fetchone() == (0,)
        vid, suggested = c.execute(
            'SELECT v.id, s."出版社_id" FROM publisher_variant v '
            "JOIN publisher_variant_suggestion s ON s.variant_id = v.id"
        ).fetchone()
        assert suggested == run.publisher_id
        c.execute("SELECT link_publisher_variant(%s, %s)", (vid, run.publisher_id))
        c.commit()
    with psycopg.connect(worker_dsn(db)) as c:
        names = load_names(c)
    assert (run.publisher_id, "ＫＡＤＯＫＡＷＡ") in names
    run = replace(run, publisher_names=("講談社", "ＫＡＤＯＫＡＷＡ"))
    _, report, tally = go(db, [page(text), page()], R, runs=[run], names=names)
    assert tally.created == 1 and kinds(report, Kind.PUBLISHER_VARIANT) == []
    with psycopg.connect(db) as c:
        assert c.execute(
            'SELECT count(*) FROM "個別資料" WHERE status = %s', ("pending",)
        ).fetchone() == (1,)
        assert c.execute(
            "SELECT count(*) FROM seen_identifier WHERE identifier = %s", (isbn,)
        ).fetchone() == (1,)


# --- handle: one outcome ---------------------------------------------------


def rec(title="冷たくて 柔らか 8", isbns=(ISBN,), **kw):
    return Record(title, kw.get("volume"), "講談社", frozenset(isbns),
                  kw.get("edition"), issued=kw.get("issued", "2027-01-10"))  # fmt: skip


@pytest.fixture
def env(migrated_db):
    run = seed(migrated_db)
    with psycopg.connect(worker_dsn(migrated_db)) as conn:
        yield migrated_db, conn, run


def q(db, sql, *args):
    with psycopg.connect(db) as c:
        return c.execute(sql, args).fetchall()


def handle(conn, run, record, known, seen, report, tally):
    out = series.classify(record, [run], known, seen, [(run.publisher_id, "講談社")])
    origin = create.Origin(worker_run(conn), "harvest")
    harvest.handle(conn, record, out, report, tally, known, seen, origin=origin)
    return out


def test_handle_creates_and_reports(env):
    db, conn, run = env
    known, seen, report, tally = {OTHER}, set(), Report(), Tally()
    out = handle(conn, run, rec(), known, seen, report, tally)
    assert out.kind == "create"
    (item,) = report.items
    assert item.kind == Kind.DISCOVERED
    assert item.source_record == ISBN
    assert "冷たくて 柔らか" in item.target and "新装版" in item.target
    assert "8" in item.target
    assert tally.created == 1
    assert ISBN in known and ISBN in seen
    assert q(db, 'SELECT count(*) FROM "個別資料" WHERE status = %s', "pending") == [
        (1,)
    ]
    # harvest hands the record's dcterms:issued on to the new 体現形
    assert q(db, 'SELECT release_date::text FROM "体現形" WHERE isbn = %s', ISBN) == [
        ("2027-01-10",)
    ]
    # the same record again in this run creates nothing more
    again = handle(conn, run, rec(), known, seen, report, tally)
    assert again.kind == "known-isbn"
    assert tally.created == 1 and tally.seen == 1
    assert q(db, 'SELECT count(*) FROM "巻" WHERE "巻次" = %s', "8") == [(1,)]


def test_handle_known_isbn_recorded_seen(env):
    db, conn, run = env
    known, seen, report, tally = {OTHER}, set(), Report(), Tally()
    out = handle(conn, run, rec(isbns=(OTHER,)), known, seen, report, tally)
    assert out.kind == "known-isbn"
    assert report.items == []
    assert tally.seen == 1
    assert OTHER in seen
    # committed: visible from another connection
    assert q(db, "SELECT identifier FROM seen_identifier") == [(OTHER,)]


def test_handle_seen_counts_only(env):
    db, conn, run = env
    known, seen, report, tally = set(), {ISBN}, Report(), Tally()
    assert handle(conn, run, rec(), known, seen, report, tally).kind == "seen"
    assert report.items == [] and tally.seen == 1
    assert q(db, 'SELECT count(*) FROM "巻" WHERE "巻次" = %s', "8") == [(0,)]


def test_handle_refused_insert_goes_to_review(env):
    db, conn, run = env
    report, tally, known, seen = Report(), Tally(), set(), set()
    # OTHER is on a 体現形 the run doesn't know of: the database refuses it
    out = series.Outcome("create", run, "8", OTHER, "")
    harvest.handle(
        conn, rec(isbns=(OTHER,)), out, report, tally, known, seen,
        origin=create.Origin(worker_run(conn), "harvest"),
    )  # fmt: skip
    (item,) = report.items
    assert item.kind == Kind.DISCOVERY_REVIEW
    assert "UniqueViolation" in item.detail
    assert tally.reviewed == 1 and tally.created == 0
    assert OTHER not in seen and OTHER not in known
    assert q(db, "SELECT count(*) FROM seen_identifier") == [(0,)]
    # the connection is still usable
    handle(conn, run, rec(), set(), set(), report, tally)
    assert tally.created == 1


def test_handle_review_not_seen(env):
    db, conn, run = env
    report, tally, seen = Report(), Tally(), set()
    out = handle(conn, run, rec(edition="特装版"), set(), seen, report, tally)
    assert out.kind == "review"
    (item,) = report.items
    assert item.kind == Kind.DISCOVERY_REVIEW
    assert "特装版" in item.detail and item.source_record == ISBN
    assert "冷たくて 柔らか 8" in item.detail  # the record's title
    assert tally.reviewed == 1 and ISBN not in seen
    assert q(db, "SELECT count(*) FROM seen_identifier") == [(0,)]


def test_handle_known_awaiting_isbn(env):
    _, conn, run = env
    run = replace(run, volumes_awaiting_isbn=frozenset({"1"}))
    report, tally = Report(), Tally()
    out = handle(conn, run, rec("冷たくて 柔らか 1"), set(), set(), report, tally)
    assert out.kind == "known-awaiting-isbn"
    (item,) = report.items
    assert item.kind == Kind.KNOWN_AWAITING_ISBN
    assert "1" in item.target and item.source_record == ISBN
    assert tally.awaiting == 1


def test_handle_counts_unmatched_and_no_isbn(env):
    _, conn, run = env
    report, tally = Report(), Tally()
    handle(conn, run, rec("別の作品 3"), set(), set(), report, tally)
    handle(conn, run, rec(isbns=()), set(), set(), report, tally)
    assert report.items == []
    assert (tally.unmatched, tally.no_isbn) == (1, 1)
