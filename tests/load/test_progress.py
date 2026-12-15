"""Progress lines for long NDL runs (#190)."""

import io
import threading
from datetime import UTC, datetime

import ndl
import progress

T = datetime(2026, 12, 13, 22, 15, 3, tzinfo=UTC)


class FakeClient:
    def __init__(self, requests_made=0, refusals=()):
        self.requests_made = requests_made
        self.refusals = list(refusals)
        self.timeout = 60.0
        self.on_refusal = None


def refusal(status, retry_after=None):
    return ndl.Refusal(status, "https://ndlsearch.ndl.go.jp/api/sru", retry_after)


def test_line_counts_people_requests_and_429s():
    c = FakeClient(37, [refusal(429), refusal(429), refusal(None), refusal(429)])
    p = progress.Progress("load:authority", c, "people", total=40, now=lambda: T)
    p.done = 12
    assert p.line() == (
        "2026-12-13T22:15:03Z INFO load:authority: 12/40 people, "
        "37 NDL requests, 4 refused (3 × 429, 1 timeout)"
    )


def test_line_without_a_total():
    p = progress.Progress("load:authority", FakeClient(), "people", now=lambda: T)
    assert p.line() == (
        "2026-12-13T22:15:03Z INFO load:authority: 0 people, "
        "0 NDL requests, 0 refused (0 × 429)"
    )


def test_context_prints_at_start_and_end():
    out = io.StringIO()
    c = FakeClient()
    with progress.Progress(
        "x", c, "people", total=2, interval=3600, out=out, now=lambda: T
    ) as p:
        c.requests_made = 3
        p.done = 2
    lines = out.getvalue().splitlines()
    assert len(lines) == 2
    assert "0/2 people, 0 NDL requests" in lines[0]
    assert "2/2 people, 3 NDL requests" in lines[1]


def test_timer_prints_between_start_and_end():
    out = io.StringIO()
    ticked = threading.Event()

    class Out(io.StringIO):
        def write(self, s):
            n = out.write(s)
            if out.getvalue().count("\n") >= 3:
                ticked.set()
            return n

    with progress.Progress(
        "x", FakeClient(), "people", interval=0.01, out=Out(), now=lambda: T
    ):
        assert ticked.wait(5), "no timed progress line arrived"
    assert out.getvalue().count("\n") >= 4  # start, at least two ticks, end


def test_timer_stops_at_exit():
    out = io.StringIO()
    with progress.Progress(
        "x", FakeClient(), "people", interval=0.01, out=out, now=lambda: T
    ) as p:
        pass
    assert not p._thread.is_alive()


def test_line_breaks_down_refusals_other_than_429():
    c = FakeClient(9, [refusal(503), refusal(429), refusal(None), refusal(503)])
    p = progress.Progress("load:authority", c, "people", total=40, now=lambda: T)
    assert p.line().endswith("4 refused (1 × 429, 1 timeout, 2 × 503)")


def warned(r, wait):
    out = io.StringIO()
    p = progress.Progress(
        "load:authority", FakeClient(), "people", out=out, now=lambda: T
    )
    p.refused(r, wait)
    return out.getvalue()


def test_a_timeout_prints_a_warning_at_once():
    assert warned(refusal(None), 60.0) == (
        "2026-12-13T22:15:03Z WARN load:authority: NDL /api/sru: "
        "no reply within 60 s (timeout); retrying in 60 s\n"
    )


def test_a_5xx_prints_a_warning_with_its_retry_after():
    assert warned(refusal(503), 120.0) == (
        "2026-12-13T22:15:03Z WARN load:authority: NDL /api/sru: "
        "HTTP 503 (no Retry-After); retrying in 120 s\n"
    )
    assert warned(refusal(403, "300"), 300.0).endswith(
        "HTTP 403 (Retry-After 300); retrying in 300 s\n"
    )


def test_a_refusal_not_retried_says_so():
    assert warned(refusal(500), None).endswith(
        "HTTP 500 (no Retry-After); not retrying\n"
    )


def test_a_429_prints_no_warning():
    assert warned(refusal(429), 60.0) == ""


def test_context_hooks_the_client_and_unhooks_it():
    c = FakeClient()
    with progress.Progress("x", c, "people", interval=3600, out=io.StringIO()) as p:
        assert c.on_refusal == p.refused
    assert c.on_refusal is None


def test_wait_pause_and_take_are_shown():
    """#216, #237: the wait on every progress line until it ends, one INFO line
    for a take after a wait, and NDL's shared wait on the progress line."""
    clock = [datetime(2026, 12, 13, 9, 0, 0, tzinfo=UTC)]
    out = io.StringIO()
    p = progress.Progress(
        "load:isbn", FakeClient(), "volumes", total=3, out=out, now=lambda: clock[0]
    )
    assert "0/3 volumes" in p.line()
    p.begin_wait()
    assert out.getvalue() == ""  # a wait is shown on the progress line only
    clock[0] = datetime(2026, 12, 13, 9, 5, 30, tzinfo=UTC)
    assert p.line().endswith("; waiting for the NDL lock since 09:00Z (5 min)")
    p.end_wait()
    assert "waiting" not in p.line()
    p.took(300.0)
    lines = out.getvalue().splitlines()
    assert len(lines) == 1
    assert lines[0].endswith("INFO load:isbn: took the NDL lock after 5 min")
    p.took(42.0)
    assert out.getvalue().splitlines()[-1].endswith("after 42 s")
    p.pausing(datetime(2026, 12, 13, 9, 12, 0, tzinfo=UTC))
    assert p.line().endswith("; NDL asked to wait until 09:12Z")
    p.pausing(None)
    assert "asked to wait" not in p.line()
