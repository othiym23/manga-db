"""NDL lookup: parsing, matching, the client's pacing, and run (Docker).

Fixtures are recorded live replies (tests/load/fixtures/ndl/README.md). Nothing
here calls NDL.
"""

import secrets
from datetime import UTC, datetime

import psycopg
import pytest
import requests

import isbn as isbn_mod
import locks
import ndl
from tests.load.conftest import REPO
from ndl import Candidate
from report import Kind, Report
from tests.load.test_load_volumes import (
    AMAZON,
    ISBN,
    US_LABEL,
    JP_PUB,
    book,
    execute,
    kinds,
    manga,
    records,
    rows,
    run as load,
    work,
)

FIXTURES = REPO / "tests" / "load" / "fixtures" / "ndl"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def cand(title, volume=None, publisher="集英社", *isbns):
    return Candidate(title, volume, publisher, frozenset(isbns))


def n(raw: str) -> str:
    out = isbn_mod.normalize(raw)
    assert out is not None
    return out


# --- parsing and matching (live replies) -------------------------------------


def test_parse_dandadan_fixture():
    xml = fixture("dandadan-shueisha.xml")
    found = ndl.parse(xml)
    assert len(found) == 29 == ndl.total_results(xml)
    twenty_seven = next(c for c in found if c.title == "ダンダダン 27")
    assert twenty_seven.volume is None
    assert twenty_seven.isbns == {"9784088854083"}  # ISBN and ISBN13 deduplicated
    assert twenty_seven.publisher == "集英社"  # repeated dc:publisher merged
    hyphenated = next(c for c in found if c.volume == "10")
    assert hyphenated.isbns == {"9784088835037"}
    assert next(c for c in found if c.title == "Nonno").isbns == frozenset()


def test_parse_error_body_has_no_items():
    assert ndl.parse(fixture("too-many-requests-429.xml")) == []


@pytest.mark.parametrize("title", ["ダンダダン 27", "ダンダダン２７", "ダンダダン　27"])
def test_volume_from_title_variants(title):
    assert ndl.volume_of(cand(title), "ダンダダン") == "27"


def test_volume_field_wins_and_brackets_go():
    assert ndl.volume_of(cand("ダンダダン", "10"), "ダンダダン") == "10"
    assert ndl.volume_of(cand("薬屋のひとりごと", "[1]"), "薬屋のひとりごと") == "1"


def test_spinoff_never_matches():
    spinoff = cand("ダンダダンダイズカン")
    assert ndl.volume_of(spinoff, "ダンダダン") is None
    assert ndl.volume_of(cand("ダンダダンダイズカン", "27"), "ダンダダン") is None


def test_decide_on_dandadan_fixture():
    found = ndl.parse(fixture("dandadan-shueisha.xml"))
    assert ndl.decide(found, "ダンダダン", "27", "集英社", set(), ndl.PLAIN) == (
        "9784088854083",
        [],
    )
    assert (
        ndl.decide(found, "ダンダダン", "10", "集英社", set(), ndl.PLAIN)[0]
        == "9784088835037"
    )
    isbn, review = ndl.decide(found, "ダンダダン", "99", "集英社", set(), ndl.PLAIN)
    assert (isbn, review) == (None, [])


def test_decide_publisher_must_match():
    found = ndl.parse(fixture("dandadan-shueisha.xml"))
    isbn, review = ndl.decide(found, "ダンダダン", "27", "講談社", set(), ndl.PLAIN)
    assert isbn is None
    assert [c.title for c in review] == ["ダンダダン 27"]


def test_decide_on_volume_field_fixture():
    found = ndl.parse(fixture("shoujo-shumatsu-volume-field.xml"))
    assert len(found) == 6
    assert ndl.decide(found, "少女終末旅行", "3", "新潮社", set(), ndl.PLAIN)[0] == n(
        "978-4-10-771874-7"
    )


def test_special_edition_record_goes_to_review():
    # Recorded: 少女終末旅行 6 is the 限定版 (dcndl:edition); a plain 体現形
    # must not take its ISBN.
    found = ndl.parse(fixture("shoujo-shumatsu-volume-field.xml"))
    isbn, review = ndl.decide(found, "少女終末旅行", "6", "新潮社", set(), ndl.PLAIN)
    assert isbn is None
    assert [c.edition for c in review] == ["限定版"]
    assert (
        ndl.decide(found, "少女終末旅行", "5", "新潮社", set(), ndl.PLAIN)[0]
        is not None
    )


def test_manifestation_with_an_edition_goes_to_review():
    found = ndl.parse(fixture("shoujo-shumatsu-volume-field.xml"))
    isbn, review = ndl.decide(found, "少女終末旅行", "3", "新潮社", set(), "限定版")
    assert isbn is None
    assert len(review) == 1


def test_plain_edition_label_is_plain():
    plain = cand("A 1", None, "集英社", "9784088820798")
    labelled = Candidate("A 1", None, "集英社", plain.isbns, "通常版")
    assert (
        ndl.decide([labelled], "A", "1", "集英社", set(), ndl.PLAIN)[0]
        == "9784088820798"
    )


@pytest.mark.parametrize(
    "body", [b"<html>busy</html>", fixture("too-many-requests-429.xml")]
)
def test_xml_that_is_not_opensearch_is_a_failure_not_a_no_match(body):
    # Issue #115: a 200 without openSearch:totalResults is not an empty result.
    c, _ = client(FakeSession(Reply(200, body)), min_interval=0)
    assert c.search("A", "B") is None
    assert c.failures == 1


def test_non_integer_total_is_unavailable():
    bad = fixture("dandadan-shueisha.xml").replace(
        b"<openSearch:totalResults>29<", b"<openSearch:totalResults>many<"
    )
    c, _ = client(FakeSession(Reply(200, bad)), min_interval=0)
    assert c.search("A", "B") is None
    assert c.failures == 1


def test_decide_on_light_novel_fixture():
    found = ndl.parse(fixture("kusuriya-lightnovel.xml"))
    title = "薬屋のひとりごと"
    assert ndl.decide(found, title, "2", "主婦の友社", set(), ndl.PLAIN)[0] == n(
        "978-4-07-410821-3"
    )
    # "[1]" is volume 1.
    assert (
        ndl.decide(found, title, "1", "主婦の友社", set(), ndl.PLAIN)[0]
        == "9784072981986"
    )
    # Two records for volume 11, both by 主婦の友インフォス: review, no guess.
    isbn, review = ndl.decide(
        found, title, "11", "主婦の友インフォス", set(), ndl.PLAIN
    )
    assert isbn is None
    assert sorted(i for c in review for i in c.isbns) == [
        n("978-4-07-448226-9"),
        n("978-4-07-448440-9"),
    ]


def test_several_candidates_go_to_review():
    a = cand("A 1", None, "集英社", "9784088820798")
    b = cand("A", "1", "集英社", "9784088854083")
    isbn, review = ndl.decide([a, b], "A", "1", "集英社", set(), ndl.PLAIN)
    assert isbn is None
    assert review == [a, b]


def test_single_match_sets_isbn():
    a = cand("A 1", None, "集英社", "9784088820798")
    assert ndl.decide(
        [a, cand("A 2", None, "集英社", "9784088854083")],
        "A",
        "1",
        "集英社",
        set(),
        ndl.PLAIN,
    ) == (
        "9784088820798",
        [],
    )


def test_isbn_in_use_is_not_reused():
    a = cand("A 1", None, "集英社", "9784088820798")
    isbn, review = ndl.decide([a], "A", "1", "集英社", {"9784088820798"}, ndl.PLAIN)
    assert (isbn, review) == (None, [a])


def test_candidate_without_isbn_is_dropped():
    assert ndl.decide([cand("A 1")], "A", "1", "集英社", set(), ndl.PLAIN) == (None, [])


# --- the client --------------------------------------------------------------


class Reply:
    def __init__(self, status, content=b"", headers=None):
        self.status_code = status
        self.content = content
        self.headers = headers or {}


class FakeSession:
    def __init__(self, *replies, clock=None, duration=0.0):
        self.replies = list(replies)
        self.calls = []
        self.starts = []
        self.ends = []
        self.clock = clock
        self.duration = duration

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, dict(params), dict(headers)))
        self.timeout = timeout
        if self.clock:
            self.starts.append(self.clock.now)
            self.clock.now += self.duration
            self.ends.append(self.clock.now)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Timeline:
    """A fake monotonic clock that the fake sleep advances."""

    def __init__(self, start=1000.0):
        self.now = start
        self.sleeps = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def __call__(self):
        return self.now


def client(session, **kw):
    sleeps = []
    c = ndl.Client(session, sleep=sleeps.append, clock=lambda: 0.0, **kw)
    return c, sleeps


def timed(*replies, duration=0.0, **kw):
    line = Timeline()
    session = FakeSession(*replies, clock=line, duration=duration)
    c = ndl.Client(session, sleep=line.sleep, clock=line, **kw)
    return c, session, line


URL = "https://example.test/sru"


def test_client_backs_off_on_429():
    ok = fixture("shoujo-shumatsu-volume-field.xml")
    c, session, line = timed(
        Reply(429, fixture("too-many-requests-429.xml")),
        Reply(429, fixture("too-many-requests-429.xml")),
        Reply(200, ok),
        min_interval=0,
    )
    found = c.search("少女終末旅行", "新潮社")
    assert [x.volume for x in found] == ["1", "2", "3", "4", "5", "6"]
    assert line.sleeps == [60, 120]
    _, params, _ = session.calls[0]
    assert params == {
        "title": "少女終末旅行",
        "publisher": "新潮社",
        "cnt": 200,
        "idx": 1,
    }


def test_requests_start_30s_after_previous_ended():
    c, session, _ = timed(Reply(200, b"<x/>"), Reply(200, b"<y/>"), duration=5.0)
    assert c.get(URL, {"q": "1"}) == b"<x/>"
    assert c.get(URL, {"q": "2"}) == b"<y/>"
    assert session.starts[1] - session.ends[0] >= 30


def test_backoff_60_120_240_then_give_up_on_request():
    c, session, line = timed(*[Reply(429) for _ in range(4)])
    assert c.get(URL, {}) is None
    assert line.sleeps == [60, 120, 240]
    assert len(session.calls) == 4
    assert c.failures == 1  # one request, however many retries


def test_retry_after_seconds_longer_than_backoff_wins():
    c, _, line = timed(Reply(429, headers={"Retry-After": "120"}), Reply(200, b"<x/>"))
    assert c.get(URL, {}) == b"<x/>"
    assert line.sleeps == [120]


def test_retry_after_shorter_than_backoff_is_ignored():
    c, _, line = timed(Reply(429, headers={"Retry-After": "5"}), Reply(200, b"<x/>"))
    c.get(URL, {})
    assert line.sleeps == [60]


def test_retry_after_http_date_is_honoured():
    now = datetime(2026, 12, 13, 3, 30, tzinfo=UTC)
    when = "Sun, 13 Dec 2026 03:34:00 GMT"  # 240 s on
    line = Timeline()
    session = FakeSession(
        Reply(503, headers={"Retry-After": when}), Reply(200, b"<x/>")
    )
    c = ndl.Client(session, sleep=line.sleep, clock=line, now=lambda: now)
    assert c.get(URL, {}) == b"<x/>"
    assert line.sleeps == [240]


def test_unparseable_retry_after_is_ignored_but_recorded():
    c, _, line = timed(Reply(429, headers={"Retry-After": "soon"}), Reply(200, b"<x/>"))
    c.get(URL, {})
    assert line.sleeps == [60]
    assert c.refusals == [ndl.Refusal(429, URL, "soon")]


def test_timeout_counts_as_failure_and_is_retried():
    c, session, line = timed(requests.Timeout(), Reply(200, b"<x/>"))
    assert c.get(URL, {}) == b"<x/>"
    assert line.sleeps == [60]
    assert session.timeout == 60.0
    assert c.refusals == [ndl.Refusal(None, URL, None)]


def test_retry_delay_replaces_spacing():
    c, session, line = timed(Reply(500), Reply(200, b"<x/>"), duration=2.0)
    c.get(URL, {})
    assert line.sleeps == [60]
    assert session.starts[1] - session.ends[0] == 60


def test_five_failed_gets_in_a_row_give_up():
    c, session, _ = timed(*[Reply(500) for _ in range(5)], backoff=(), give_up_after=5)
    for _ in range(5):
        assert not c.gave_up
        assert c.get(URL, {}) is None
    assert c.gave_up
    assert c.get(URL, {}) is None
    assert len(session.calls) == 5  # the 6th get made no request


def test_a_200_alone_does_not_reset_consecutive_failures():
    """Only the caller knows whether the body was readable (spec
    ingestion/discovery: a 200 that cannot be read is a failure)."""
    c, _, _ = timed(Reply(500), Reply(200, b"<x/>"), backoff=())
    assert c.get(URL, {}) is None
    assert c.failures == 1
    assert c.get(URL, {}) == b"<x/>"
    assert c.failures == 1
    c.succeeded()
    assert c.failures == 0
    c.failed()
    assert c.failures == 1


def test_an_unjudged_200_is_reported_ok_at_the_next_get():
    """#237 (F19): a 200 the caller never judged still ends the shared streak,
    so the next refusal waits the first step again."""
    c, _, line = timed(
        Reply(500), Reply(200, b"<x/>"), Reply(500), Reply(200, b"<y/>"), min_interval=0
    )
    assert c.get(URL, {}) == b"<x/>"
    assert c.get(URL, {}) == b"<y/>"
    assert line.sleeps == [60, 60]


def test_five_unreadable_200s_through_search_give_up():
    c, session, _ = timed(*[Reply(200, b"<html>busy") for _ in range(6)])
    for _ in range(5):
        assert not c.gave_up
        assert c.search("A", "B") is None
    assert c.gave_up
    assert c.search("A", "B") is None
    assert len(session.calls) == 5  # no 6th request


def test_readable_search_resets_consecutive_failures():
    ok = fixture("shoujo-shumatsu-volume-field.xml")
    c, _, _ = timed(*[Reply(200, b"<html>busy") for _ in range(4)], Reply(200, ok))
    for _ in range(4):
        assert c.search("A", "B") is None
    assert c.failures == 4
    assert c.search("A", "B")
    assert c.failures == 0


def test_named_wait_past_the_limit_stops_the_client():
    c, session, line = timed(
        Reply(429, headers={"Retry-After": "7200"}), Reply(200, b"<x/>")
    )
    assert c.get(URL, {}) is None
    assert isinstance(c.stopped, locks.NdlWaitTooLong)
    assert c.stopped.seconds == 7200
    assert c.gave_up
    assert line.sleeps == []  # never retried sooner than named
    assert len(session.calls) == 1
    assert c.refusals == [ndl.Refusal(429, URL, "7200")]
    assert c.failures == 1
    assert c.get(URL, {}) is None
    assert len(session.calls) == 1  # a stopped client sends nothing


def test_named_http_date_wait_past_the_limit_stops_the_client():
    now = datetime(2026, 12, 13, 3, 30, tzinfo=UTC)
    when = "Mon, 14 Dec 2026 03:30:00 GMT"  # a day on
    line = Timeline()
    session = FakeSession(
        Reply(503, headers={"Retry-After": when}), Reply(200, b"<x/>")
    )
    c = ndl.Client(session, sleep=line.sleep, clock=line, now=lambda: now)
    assert c.get(URL, {}) is None
    assert isinstance(c.stopped, locks.NdlWaitTooLong)
    assert c.stopped.until == datetime(2026, 12, 14, 3, 30, tzinfo=UTC)
    assert c.gave_up
    assert line.sleeps == []
    assert len(session.calls) == 1
    assert c.refusals == [ndl.Refusal(503, URL, when)]
    assert c.failures == 1
    assert c.get(URL, {}) is None
    assert len(session.calls) == 1


def test_unbounded_client_waits_out_a_long_named_wait():
    c, _, line = timed(
        Reply(429, headers={"Retry-After": "7200"}),
        Reply(200, b"<x/>"),
        max_retry_after=None,
    )
    assert c.get(URL, {}) == b"<x/>"
    assert 7200 in line.sleeps
    assert c.stopped is None


def test_budget_spent_makes_no_request():
    c, session, _ = timed(Reply(200, b"<x/>"), Reply(200, b"<y/>"), budget=2)
    assert not c.budget_spent
    c.get(URL, {})
    c.get(URL, {})
    assert c.budget_spent
    assert c.get(URL, {}) is None
    assert len(session.calls) == 2
    assert c.requests_made == 2


def test_each_retry_counts_against_the_budget():
    c, session, _ = timed(*[Reply(429) for _ in range(4)], budget=2)
    assert c.get(URL, {}) is None
    assert len(session.calls) == 2
    assert c.budget_spent


def test_refusals_record_status_and_retry_after():
    c, _, _ = timed(
        Reply(429, headers={"Retry-After": "90"}), Reply(503), Reply(200, b"<x/>")
    )
    c.get(URL, {})
    assert c.refusals == [ndl.Refusal(429, URL, "90"), ndl.Refusal(503, URL, None)]


def heard(*replies, **kw):
    c, _, _ = timed(*replies, **kw)
    calls = []
    c.on_refusal = lambda r, wait: calls.append((r, wait))
    c.get(URL, {})
    return calls


def test_on_refusal_hears_each_refusal_and_the_wait_before_the_retry():
    assert heard(Reply(503), requests.Timeout(), Reply(200, b"<x/>")) == [
        (ndl.Refusal(503, URL, None), 60),
        (ndl.Refusal(None, URL, None), 120),
    ]


def test_on_refusal_wait_is_the_longer_retry_after():
    calls = heard(Reply(429, headers={"Retry-After": "90"}), Reply(200, b"<x/>"))
    assert calls == [(ndl.Refusal(429, URL, "90"), 90)]


def test_on_refusal_wait_is_none_when_there_is_no_retry():
    assert heard(Reply(500), backoff=()) == [(ndl.Refusal(500, URL, None), None)]
    assert heard(Reply(429, headers={"Retry-After": "999999999"})) == [
        (ndl.Refusal(429, URL, "999999999"), None)
    ]


def test_user_agent_names_the_repository():
    c, session, _ = timed(Reply(200, b"<x/>"))
    c.get(URL, {})
    assert session.calls[0][2] == {
        "User-Agent": "manga-db/0.2 (+https://github.com/othiym23/manga-db)"
    }


def test_client_retries_a_timeout_then_gives_up_with_none():
    c, _, line = timed(*[requests.Timeout() for _ in range(8)], min_interval=0)
    assert c.search("A", "B") is None
    assert line.sleeps == [60, 120, 240]
    assert c.failures == 1
    # The streak carries into the next search: it first waits out the last
    # step, and each refusal waits the last step again (#237, design D5).
    assert c.search("A", "B") is None
    assert line.sleeps == [60, 120, 240, 240, 240, 240, 240]
    assert c.failures == 2


def test_client_gives_up_after_consecutive_failures():
    c, _, _ = timed(
        *[Reply(429) for _ in range(8)], min_interval=0, backoff=(1,), give_up_after=2
    )
    assert c.search("A", "B") is None
    assert not c.gave_up
    assert c.search("A", "B") is None
    assert c.gave_up


def test_search_pages_by_200():
    # Hand-built from the recorded ダンダダン page: only totalResults is
    # changed (29 -> 320), to exercise paging without a live 2-page reply.
    page = fixture("dandadan-shueisha.xml").replace(
        b"<openSearch:totalResults>29<", b"<openSearch:totalResults>320<"
    )
    session = FakeSession(Reply(200, page), Reply(200, page))
    c, _ = client(session, min_interval=0)
    assert len(c.search("ダンダダン", "集英社")) == 58
    assert [call[1]["idx"] for call in session.calls] == [1, 201]
    assert {call[1]["cnt"] for call in session.calls} == {200}


# --- run, in the database ----------------------------------------------------


class FakeClient:
    """search(title, publisher) -> a canned list, or None; records its calls."""

    budget_spent = False
    stopped = None  # or the wait that stopped the client

    def __init__(self, answers=None, default=None, gave_up_after=None):
        self.answers = answers or {}
        self.default = default
        self.calls = []
        self.failures = 0
        self.limit = gave_up_after

    @property
    def gave_up(self):
        return self.limit is not None and self.failures >= self.limit

    def search(self, title, publisher):
        self.calls.append((title, publisher))
        answer = self.answers.get((title, publisher), self.default)
        self.failures = self.failures + 1 if answer is None else 0
        return answer


def lookup(dsn, client, limit=None, skip_recent=False):
    report = Report()
    with psycopg.connect(dsn) as conn:
        ndl.run(conn, client, report, limit, skip_recent=skip_recent)
    return report


def worker_dsn(migrated_db):
    """discovery_worker with a login and a random password (never printed)."""
    password = secrets.token_urlsafe(16)
    execute(migrated_db, f"ALTER ROLE discovery_worker LOGIN PASSWORD '{password}'")
    base = psycopg.conninfo.conninfo_to_dict(migrated_db)
    base.update(user="discovery_worker", password=password)
    return psycopg.conninfo.make_conninfo(**base)


def attempts(dsn):
    return rows(
        dsn,
        'SELECT k."巻次", a.outcome FROM isbn_lookup_attempt a '
        'JOIN "体現形" t ON t.id = a."体現形_id" JOIN "巻" k ON k.id = t."巻_id" '
        "ORDER BY 1",
    )


def age_attempts(dsn, days):
    execute(
        dsn,
        "UPDATE isbn_lookup_attempt SET attempted_at = now() - make_interval(days => %s)",
        (days,),
    )


def one_volume(dsn):
    w = work("W1", "A")
    load(dsn, records([w], [manga("V1", w, 1, "A1")]))


def isbns(dsn):
    return rows(
        dsn,
        'SELECT k."巻次", t.isbn FROM "体現形" t JOIN "巻" k ON k.id = t."巻_id" '
        "ORDER BY 1",
    )


@pytest.mark.docker
def test_single_match_sets_isbn_in_db(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1")]))
    answer = [cand("A 1", None, "講談社", "9784088820798")]
    fake = FakeClient({("A", "講談社"): answer})
    report = lookup(migrated_db, fake)
    assert isbns(migrated_db) == [("1", "9784088820798")]
    assert not kinds(report, Kind.ISBN_REVIEW)
    (item,) = kinds(report, Kind.ISBN_SET)
    assert item.detail == "9784088820798"
    assert item.target.startswith("体現形 ") and item.source_record


@pytest.mark.docker
def test_several_candidates_go_to_review_in_db(migrated_db):
    w = work("W1", "A")
    v = manga("V1", w, 1, "A1")
    load(migrated_db, records([w], [v]))
    both = [
        cand("A 1", None, "講談社", "9784088820798"),
        cand("A", "1", "講談社", "9784088854083"),
    ]
    report = lookup(migrated_db, FakeClient(default=both))
    assert isbns(migrated_db) == [("1", None)]
    (item,) = kinds(report, Kind.ISBN_REVIEW)
    assert (item.source_table, item.source_record) == ("紙単行本", v["id"])
    assert "9784088820798" in item.candidates and "9784088854083" in item.candidates


@pytest.mark.docker
def test_undecided_without_candidates_is_still_listed(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1")]))
    report = lookup(migrated_db, FakeClient(default=[]))
    (item,) = kinds(report, Kind.ISBN_REVIEW)
    assert item.candidates == ""


@pytest.mark.docker
def test_isbn_in_use_is_not_reused_in_db(migrated_db):
    w = work("W1", "A")
    holder = manga("V1", w, 1, "A1", **{"Amazon page": AMAZON})
    load(migrated_db, records([w], [holder, manga("V2", w, 2, "A2")]))
    answer = [cand("A 2", None, "講談社", ISBN)]
    report = lookup(migrated_db, FakeClient(default=answer))
    assert isbns(migrated_db) == [("1", ISBN), ("2", None)]
    assert len(kinds(report, Kind.ISBN_REVIEW)) == 1


@pytest.mark.docker
def test_isbn_in_use_is_checked_inside_the_transaction(migrated_db):
    # Another writer takes the ISBN between the search and the decision.
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")]))

    class Racing(FakeClient):
        def search(self, title, publisher):
            found = super().search(title, publisher)
            if len(self.calls) == 1:
                execute(
                    migrated_db,
                    'UPDATE "体現形" SET isbn = %s WHERE id = ('
                    'SELECT t.id FROM "体現形" t JOIN "巻" k ON k.id = t."巻_id" '
                    "WHERE k.\"巻次\" = '2')",
                    (ISBN,),
                )
            return found

    fake = Racing(default=[cand("A 1", None, "講談社", ISBN)])
    report = lookup(migrated_db, fake)
    assert isbns(migrated_db) == [("1", None), ("2", ISBN)]
    assert len(kinds(report, Kind.ISBN_REVIEW)) == 1


@pytest.mark.docker
def test_light_novels_are_looked_up(migrated_db):
    w = work("W1", "B")
    b = book("B1", w, "B", 3, status="want")
    load(migrated_db, records([w], [], [b]))
    fake = FakeClient(default=[cand("B 3", None, "講談社", "9784088820798")])
    lookup(migrated_db, fake)
    assert fake.calls == [("B", JP_PUB["fields"]["会社名"])]
    assert isbns(migrated_db) == [("3", "9784088820798")]


@pytest.mark.docker
def test_want_and_queued_come_first_then_id(migrated_db):
    w = work("W1", "A")
    vols = [
        manga("V1", w, 1, "A1", status="shelved"),
        manga("V2", w, 2, "A2", status="want"),
        manga("V3", w, 3, "A3", status="shelved"),
        manga("V4", w, 4, "A4", status="queued"),
    ]
    load(migrated_db, records([w], vols))
    fake = FakeClient(default=[])
    report = lookup(migrated_db, fake)
    order = [i.source_record for i in kinds(report, Kind.ISBN_REVIEW)]
    assert order == [vols[1]["id"], vols[3]["id"], vols[0]["id"], vols[2]["id"]]


@pytest.mark.docker
def test_limit_stops_early(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")]))
    fake = FakeClient(default=[])
    lookup(migrated_db, fake, limit=1)
    assert len(fake.calls) == 1


@pytest.mark.docker
def test_existing_isbn_is_never_queried_or_replaced(migrated_db):
    w = work("W1", "A")
    load(
        migrated_db, records([w], [manga("V1", w, 1, "A1", **{"Amazon page": AMAZON})])
    )
    fake = FakeClient(default=[cand("A 1", None, "講談社", "9784088854083")])
    lookup(migrated_db, fake)
    assert fake.calls == []
    assert isbns(migrated_db) == [("1", ISBN)]


@pytest.mark.docker
def test_ndl_down_does_not_fail(migrated_db, monkeypatch, capsys):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")]))
    fake = FakeClient(default=None, gave_up_after=1)
    report = lookup(migrated_db, fake)
    assert isbns(migrated_db) == [("1", None), ("2", None)]
    assert report.items == []  # left for the next run, not for review
    assert len(fake.calls) == 1  # gave up: no further requests
    assert "not answering" in capsys.readouterr().err
    # A client stopped by a wait (the worker's turn) is not NDL not answering.
    stopped = FakeClient(default=None, gave_up_after=1)
    stopped.stopped = locks.LockWaitExpired(3600)
    lookup(migrated_db, stopped)
    assert len(stopped.calls) == 1
    assert "not answering" not in capsys.readouterr().err


@pytest.mark.docker
def test_ndl_down_exit_status_is_zero(migrated_db, monkeypatch, tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "load_cli_isbn", REPO / "scripts" / "load" / "__main__.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1")]))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    monkeypatch.setattr(
        ndl.Client, "search", lambda self, title, publisher: None, raising=True
    )
    assert cli.main(["isbn", "--limit", "5"]) == 0
    assert list((tmp_path / "data" / "review").glob("load-*.csv"))
    assert isbns(migrated_db) == [("1", None)]


@pytest.mark.docker
def test_isbn_survives_next_load(migrated_db):
    w = work("W1", "A")
    recs = records([w], [manga("V1", w, 1, "A1")])
    load(migrated_db, recs)
    before = rows(
        migrated_db,
        "SELECT from_source FROM ingest.load_target WHERE target_table = '体現形'",
    )
    lookup(migrated_db, FakeClient(default=[cand("A 1", None, "講談社", ISBN)]))
    assert isbns(migrated_db) == [("1", ISBN)]
    # from_source is unchanged; written now holds the ISBN.
    assert (
        rows(
            migrated_db,
            "SELECT from_source FROM ingest.load_target WHERE target_table = '体現形'",
        )
        == before
    )
    assert rows(
        migrated_db,
        "SELECT written ->> 'isbn' FROM ingest.load_target "
        "WHERE target_table = '体現形'",
    ) == [(ISBN,)]
    report = load(migrated_db, recs)  # Airtable unchanged
    assert isbns(migrated_db) == [("1", ISBN)]
    assert not kinds(report, Kind.KEPT_EDITED)
    assert [i for i in report.items if i.kind != Kind.UNKNOWN_CREDIT] == []


@pytest.mark.docker
def test_one_search_per_series(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")]))
    fake = FakeClient(
        default=[
            cand("A 1", None, "講談社", "9784088820798"),
            cand("A 2", None, "講談社", "9784088854083"),
        ]
    )
    lookup(migrated_db, fake)
    assert fake.calls == [("A", "講談社")]
    assert isbns(migrated_db) == [("1", "9784088820798"), ("2", "9784088854083")]


@pytest.mark.docker
def test_english_edition_is_not_queried(migrated_db):
    w = work("W1", "めぞん一刻", **{"licensed?": True, "licensed title": "Maison"})
    load(migrated_db, records([w], [manga("V1", w, 5, "Maison 5", label=US_LABEL)]))
    fake = FakeClient(default=[])
    report = lookup(migrated_db, fake)
    assert fake.calls == [] and report.items == []


@pytest.mark.docker
def test_edition_volume_goes_to_review_in_db(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1")]))
    execute(migrated_db, 'UPDATE "体現形" SET "版表示" = \'限定版\'')
    report = lookup(
        migrated_db, FakeClient(default=[cand("A 1", None, "講談社", ISBN)])
    )
    assert isbns(migrated_db) == [("1", None)]
    (item,) = kinds(report, Kind.ISBN_REVIEW)
    assert "版表示 限定版" in item.detail


@pytest.mark.docker
def test_own_row_gaining_an_isbn_is_left_alone(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1")]))

    class Racing(FakeClient):
        def search(self, title, publisher):
            found = super().search(title, publisher)
            execute(migrated_db, 'UPDATE "体現形" SET isbn = %s', ("9784088854083",))
            return found

    before = rows(migrated_db, "SELECT written FROM ingest.load_target")
    report = lookup(migrated_db, Racing(default=[cand("A 1", None, "講談社", ISBN)]))
    assert isbns(migrated_db) == [("1", "9784088854083")]
    assert rows(migrated_db, "SELECT written FROM ingest.load_target") == before
    assert report.items == []


def test_decide_requires_the_edition():
    # The 体現形's 版表示 decides whether a match may be set: never defaulted.
    import inspect

    edition = inspect.signature(ndl.decide).parameters["edition"]
    assert edition.default is inspect.Parameter.empty


def _match(title, work, volume=None):
    return ndl.match_title(cand(title, volume), work)


def test_match_title_number():
    m = _match("冷たくて 柔らか 8", "冷たくて 柔らか")
    assert (m.kind, m.volume, m.edition_marker) == ("volume", "8", None)


def test_match_title_bracketed_kodansha():
    assert _match("生徒会にも穴はある！(014)", "生徒会にも穴はある！").volume == "14"


def test_match_title_number_with_kan():
    m = _match("X 3巻", "X")
    assert (m.kind, m.volume) == ("volume", "3")


def test_match_title_fullwidth():
    m = _match("キャシャーンＲ　3", "キャシャーンR")
    assert (m.kind, m.volume) == ("volume", "3")


def test_match_title_alone_is_unreadable():
    assert _match("X", "X").kind == "unreadable"


@pytest.mark.parametrize("suffix", ["上", "中", "下", "前編", "後編", "完結編"])
def test_match_title_jo_ge_unreadable(suffix):
    assert _match(f"X {suffix}", "X").kind == "unreadable"


def test_match_title_other_words_is_other():
    m = _match("ダンダダン ダイズカン", "ダンダダン")
    assert (m.kind, m.volume) == ("other", None)
    assert _match("Y 3", "X").kind == "other"


def test_match_title_marker_reported():
    m = _match("新装版 名探偵マーニー 7", "名探偵マーニー")
    assert (m.kind, m.volume, m.edition_marker) == ("volume", "7", "新装版")
    assert (
        _match("名探偵マーニー 7 文庫版", "名探偵マーニー").edition_marker == "文庫版"
    )


@pytest.mark.parametrize(
    "title, expected",
    [
        ("X 新装版 3", ("volume", "3", "新装版")),
        ("X 新装版 : sub", ("unreadable", None, "新装版")),
        # a marker inside a longer word is no marker (#234)
        ("X 最新版 3", ("other", None, None)),
    ],
)
def test_match_title_marker_before_volume_or_subtitle(title, expected):
    m = _match(title, "X")
    assert (m.kind, m.volume, m.edition_marker) == expected


def test_strip_marker_mid_title_any_width():
    # the add processor reads titles without NFKC (#234)
    assert ndl._strip_marker("X\u3000新装版\u3000３") == ("X\u3000３", "新装版")


def test_match_title_volume_field_wins():
    m = _match("X", "X", "8")
    assert (m.kind, m.volume) == ("volume", "8")
    assert _match("X 3", "X", "[08]").volume == "8"


def test_match_title_nonnumeric_volume_field_unreadable():
    assert _match("X", "X", "32巻1号").kind == "unreadable"


def test_sequel_title_digit_is_other():
    assert _match("ガールズ2 3", "ガールズ").kind == "other"
    m = _match("ガールズ 23", "ガールズ")
    assert (m.kind, m.volume) == ("volume", "23")
    assert _match("ガールズ第3巻", "ガールズ").volume == "3"


def test_glued_volume_after_punctuation():
    work = "丸の内で就職したら、幽霊物件担当でした。"
    m = _match(work + "15", work)
    assert (m.kind, m.volume) == ("volume", "15")
    assert _match("ダンダダン27", "ダンダダン").volume == "27"
    assert _match("ダンダダン 27", "ダンダダン").volume == "27"


@pytest.mark.docker
def test_sure_match_sets_isbn_and_attempt(migrated_db):
    one_volume(migrated_db)
    lookup(migrated_db, FakeClient(default=[cand("A 1", None, "講談社", ISBN)]))
    assert isbns(migrated_db) == [("1", ISBN)]
    assert attempts(migrated_db) == [("1", "set")]


@pytest.mark.docker
def test_outcomes_review_no_match_and_failed(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1")]))
    both = [
        cand("A 1", None, "講談社", "9784088820798"),
        cand("A", "1", "講談社", "9784088854083"),
    ]
    lookup(migrated_db, FakeClient(default=both))
    assert attempts(migrated_db) == [("1", "review")]
    lookup(migrated_db, FakeClient(default=[]))
    assert attempts(migrated_db) == [("1", "no-match")]
    lookup(migrated_db, FakeClient(default=None))
    assert attempts(migrated_db) == [("1", "failed")]


@pytest.mark.docker
def test_every_volume_of_a_shared_search_gets_an_attempt(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")]))
    fake = FakeClient(default=[cand("A 1", None, "講談社", ISBN)])
    lookup(migrated_db, fake)
    assert len(fake.calls) == 1
    assert attempts(migrated_db) == [("1", "set"), ("2", "no-match")]


@pytest.mark.docker
def test_no_match_waits_30_days(migrated_db):
    one_volume(migrated_db)
    lookup(migrated_db, FakeClient(default=[]))
    age_attempts(migrated_db, 10)
    fake = FakeClient(default=[])
    lookup(migrated_db, fake, skip_recent=True)
    assert fake.calls == []
    age_attempts(migrated_db, 31)
    lookup(migrated_db, fake, skip_recent=True)
    assert len(fake.calls) == 1


@pytest.mark.docker
def test_failed_attempt_is_retried(migrated_db):
    one_volume(migrated_db)
    lookup(migrated_db, FakeClient(default=None))
    fake = FakeClient(default=[])
    lookup(migrated_db, fake, skip_recent=True)
    assert len(fake.calls) == 1


@pytest.mark.docker
def test_manual_run_ignores_attempts(migrated_db):
    one_volume(migrated_db)
    lookup(migrated_db, FakeClient(default=[]))
    fake = FakeClient(default=[])
    lookup(migrated_db, fake, skip_recent=False)
    assert len(fake.calls) == 1


@pytest.mark.docker
def test_ledger_updated_through_function(migrated_db):
    one_volume(migrated_db)
    lookup(migrated_db, FakeClient(default=[cand("A 1", None, "講談社", ISBN)]))
    assert rows(
        migrated_db,
        "SELECT written ->> 'isbn' FROM ingest.load_target "
        "WHERE target_table = '体現形'",
    ) == [(ISBN,)]


@pytest.mark.docker
def test_budget_spent_stops_lookup(migrated_db):
    w = work("W1", "A")
    w2 = work("W2", "B")
    load(
        migrated_db,
        records([w, w2], [manga("V1", w, 1, "A1"), manga("V2", w2, 1, "B1")]),
    )

    class Budget(FakeClient):
        @property
        def budget_spent(self):
            return len(self.calls) >= 1

    fake = Budget(default=[])
    lookup(migrated_db, fake)
    assert len(fake.calls) == 1


@pytest.mark.docker
def test_budget_spent_still_decides_volumes_of_a_cached_search(migrated_db):
    w = work("W1", "A")
    w2 = work("W2", "B")
    load(
        migrated_db,
        records(
            [w, w2],
            [
                manga("V1", w, 1, "A1"),
                manga("V2", w, 2, "A2"),
                manga("V3", w2, 3, "B3"),
            ],
        ),
    )

    class Budget(FakeClient):
        @property
        def budget_spent(self):
            return len(self.calls) >= 1

    fake = Budget(default=[cand("A 1", None, "講談社", ISBN)])
    lookup(migrated_db, fake)
    assert fake.calls == [("A", "講談社")]  # B's search is never made
    # A's search was already made: its second volume is still decided.
    assert attempts(migrated_db) == [("1", "set"), ("2", "no-match")]


@pytest.mark.docker
def test_runs_as_discovery_worker(migrated_db):
    w = work("W1", "A")
    load(migrated_db, records([w], [manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")]))
    dsn = worker_dsn(migrated_db)
    both = [
        cand("A 1", None, "講談社", ISBN),
        cand("A 2", None, "講談社", "9784088854083"),
        cand("A", "2", "講談社", "9784088854090"),
    ]
    report = lookup(dsn, FakeClient(default=both), skip_recent=True)
    assert isbns(migrated_db) == [("1", ISBN), ("2", None)]
    assert attempts(migrated_db) == [("1", "set"), ("2", "review")]
    (item,) = kinds(report, Kind.ISBN_REVIEW)
    assert item.source_table == "紙単行本"


# --- the title proper when NDL adds a subtitle (design D2; owner 2026-12-13) ---

BOKUYABA = "僕の心のヤバイやつ"


def by_title(found, title, volume=None, edition="*"):
    return next(
        c
        for c in found
        if c.title == title
        and (volume is None or c.volume == volume)
        and (edition == "*" or c.edition == edition)
    )


def test_bokuyaba_fixture_matches():
    found = ndl.parse(fixture("bokuyaba-subtitled-and-spinoffs.xml"))
    assert len(found) == 8
    one = ndl.match_title(by_title(found, BOKUYABA, "1"), BOKUYABA)
    assert (one.kind, one.volume) == ("volume", "1")
    special = ndl.match_title(by_title(found, BOKUYABA, "13", "特装版"), BOKUYABA)
    assert (special.kind, special.volume) == ("volume", "13")
    plain = ndl.match_title(by_title(found, BOKUYABA, "13", None), BOKUYABA)
    assert (plain.kind, plain.volume) == ("volume", "13")
    others = [
        c
        for c in found
        if c.title.startswith(("僕の心のヤバイやつ ラブ", "僕の心のヤバイやつ　ラブ"))
        or "ガイドブック" in c.title
        or c.title.startswith("伊織")
    ]
    assert len(others) == 4
    assert {ndl.match_title(c, BOKUYABA).kind for c in others} == {"other"}


def test_bokuyaba_bunsatsu_is_other_today():
    # 【分冊版】 is neither an edition marker nor a volume: pinned as it is.
    found = ndl.parse(fixture("bokuyaba-subtitled-and-spinoffs.xml"))
    split = next(c for c in found if "分冊版" in c.title)
    assert ndl.match_title(split, BOKUYABA).kind == "other"


def test_tenmaku_subtitle_fixture():
    found = ndl.parse(fixture("tenmaku-subtitle.xml"))
    work = "天幕のジャードゥーガル"
    sub = next(c for c in found if "Mongol" in c.title)
    tm = ndl.match_title(sub, work)
    assert (tm.kind, tm.volume) == ("volume", "1")
    serial = next(c for c in found if "話売り" in c.title)
    assert ndl.match_title(serial, work).kind == "other"


@pytest.mark.parametrize(
    "title",
    ["天幕 : A Witch", "天幕 = A Witch", "天幕　：　A Witch", "天幕　＝　A Witch"],
)
def test_subtitle_separators_are_ignored(title):
    tm = ndl.match_title(cand(title, "2"), "天幕")
    assert (tm.kind, tm.volume) == ("volume", "2")


def test_colon_without_spaces_is_not_a_separator():
    assert ndl.match_title(cand("天幕:外", "2"), "天幕").kind == "other"


def test_subtitle_with_embedded_volume_field_wins():
    tm = ndl.match_title(
        cand("後宮あやし女官 : 陰陽道士は後宮の闇を祓う", "２"), "後宮あやし女官"
    )
    assert (tm.kind, tm.volume, tm.spinoff_subtitle) == ("volume", "2", None)


def test_volume_in_title_proper_before_subtitle():
    tm = ndl.match_title(cand("天幕 3 : A Witch"), "天幕")
    assert (tm.kind, tm.volume) == ("volume", "3")


def test_spinoff_subtitle_goes_to_review():
    tm = ndl.match_title(cand(f"{BOKUYABA} : 外伝", "1"), BOKUYABA)
    assert tm.kind == "unreadable"
    assert tm.spinoff_subtitle == "外伝"


def test_subtitle_of_another_work_stays_other():
    assert ndl.match_title(cand("別の本 : 外伝", "1"), BOKUYABA).kind == "other"


def test_decide_fills_isbn_of_a_subtitled_record():
    found = ndl.parse(fixture("tenmaku-subtitle.xml"))
    assert ndl.decide(
        found, "天幕のジャードゥーガル", "1", "秋田書店", set(), ndl.PLAIN
    ) == (
        "9784253264464",
        [],
    )


def test_decide_does_not_fill_from_a_spinoff_subtitle():
    c = Candidate(f"{BOKUYABA} : 外伝", "1", "秋田書店", frozenset({"9784253264464"}))
    assert ndl.decide([c], BOKUYABA, "1", "秋田書店", set(), ndl.PLAIN) == (None, [])


def page_with(total: int, *items: tuple[str, str, str]) -> bytes:
    """An OpenSearch page saying total results, with one item for each
    (title, publisher, ISBN)."""
    body = "".join(
        f"<item><dc:title>{title}</dc:title><dc:publisher>{publisher}</dc:publisher>"
        f'<dc:identifier xsi:type="dcndl:ISBN">{number}</dc:identifier></item>'
        for title, publisher, number in items
    )
    return (
        '<rss xmlns:openSearch="http://a9.com/-/spec/opensearchrss/1.0/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcndl="http://ndl.go.jp/dcndl/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.0">'
        f"<channel><openSearch:totalResults>{total}</openSearch:totalResults>"
        f"{body}</channel></rss>"
    ).encode()


@pytest.mark.docker
def test_long_search_is_split_between_turns(migrated_db, monkeypatch, tmp_path, capsys):
    """#237: load:isbn's search pages may be split between turns. A worker
    that queues during the first page takes the turn after the third; the
    fourth page follows, spaced from the retake, and the volume is decided
    from all four pages (spec ingestion/airtable-loaders, "A long search is
    split between turns", "A loader resumes after the worker")."""
    import importlib.util

    from tests.load.test_locks import (
        Background,
        ScriptedSession,
        gate_client,
        holder_pid,
        turns,
        wait_for_waiters,
    )

    spec = importlib.util.spec_from_file_location(
        "load_cli_isbn_turns", REPO / "scripts" / "load" / "__main__.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    a, b = work("W1", "A"), work("W2", "B")
    load(
        migrated_db, records([a, b], [manga("V1", a, 1, "A1"), manga("V2", b, 1, "B1")])
    )
    found = "9784088820798"
    empty_page = page_with(700)  # four pages of 200
    last_page = page_with(700, ("A 1", "講談社", found))
    events: list = []
    workers: list = []
    made: list = []

    class Line(Timeline):
        def sleep(self, seconds):
            events.append(("sleep", seconds))
            super().sleep(seconds)

    line = Line()
    wc, wgate, w_conn = gate_client(
        worker_dsn(migrated_db),
        "worker",
        ScriptedSession("W", [], events),
        client="discover",
    )

    def worker_turn():
        with psycopg.connect(migrated_db, autocommit=True) as watch:
            wgate.take(wc)
            events.append("worker-granted")
            wait_for_waiters(watch, 1)  # load:isbn waits for its next turn
            line.now += 1000  # a long worker turn
            events.append("worker-released")
            wgate.close()

    with psycopg.connect(migrated_db, autocommit=True) as obs, w_conn:

        class Session:
            def get(self, url, params=None, headers=None, timeout=None):
                (loader,) = made
                pid = loader.gate.conn.info.backend_pid
                assert holder_pid(obs, locks.NDL) == pid
                events.append((params["title"], params["idx"]))
                if params["title"] == "B":
                    return Reply(200, page_with(1))
                if params["idx"] == 1:
                    workers.append(Background(worker_turn))
                    wait_for_waiters(obs, 1)
                return Reply(200, last_page if params["idx"] > 600 else empty_page)

        real = ndl.Client

        def scripted(session, **kw):
            made.append(
                real(Session(), min_interval=30, sleep=line.sleep, clock=line, **kw)
            )
            return made[-1]

        monkeypatch.setattr(cli.ndl, "Client", scripted)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("LOAD_DSN", migrated_db)
        assert cli.main(["isbn"]) == 0
        assert workers[0].join(5) and workers[0].error is None
        assert made[0].max_retry_after is None  # a loader waits out any wait
        assert turns(obs) == [
            ("load:isbn", 3, "quota"),
            ("discover", 0, "done"),
            ("load:isbn", 2, "done"),
        ]
        assert obs.execute(
            "SELECT options, state FROM ndl_run_status WHERE client = 'load:isbn'"
        ).fetchone() == ({"limit": None}, "finished")
    assert events == [
        ("sleep", 30.0),
        ("A", 1),  # the first take is spaced
        ("sleep", 30.0),
        ("A", 1 + ndl.PAGE),
        ("sleep", 30.0),
        ("A", 1 + 2 * ndl.PAGE),  # three replies end the turn
        "worker-granted",
        "worker-released",
        ("sleep", 30.0),  # spaced from the retake, not from A's third page
        ("A", 1 + 3 * ndl.PAGE),
        ("sleep", 30.0),
        ("B", 1),
    ]
    assert ("1", found) in isbns(migrated_db)  # only page 4 names it
    lines = [s for s in capsys.readouterr().err.splitlines() if "INFO load:isbn:" in s]
    assert "2/2 volumes" in lines[-1]
    assert sum("took the NDL lock after" in s for s in lines) == 1
