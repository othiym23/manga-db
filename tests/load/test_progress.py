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


def refusal(status):
    return ndl.Refusal(status, "https://ndlsearch.ndl.go.jp/api/sru", None)


def test_line_counts_people_requests_and_429s():
    c = FakeClient(37, [refusal(429), refusal(429), refusal(None), refusal(429)])
    p = progress.Progress("load:authority", c, total=40, now=lambda: T)
    p.done = 12
    assert p.line() == (
        "2026-12-13T22:15:03Z INFO load:authority: 12/40 people, "
        "37 NDL requests, 4 refused (3 × 429)"
    )


def test_line_without_a_total():
    p = progress.Progress("load:authority", FakeClient(), now=lambda: T)
    assert p.line() == (
        "2026-12-13T22:15:03Z INFO load:authority: 0 people, "
        "0 NDL requests, 0 refused (0 × 429)"
    )


def test_context_prints_at_start_and_end():
    out = io.StringIO()
    c = FakeClient()
    with progress.Progress("x", c, total=2, interval=3600, out=out, now=lambda: T) as p:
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

    with progress.Progress("x", FakeClient(), interval=0.01, out=Out(), now=lambda: T):
        assert ticked.wait(5), "no timed progress line arrived"
    assert out.getvalue().count("\n") >= 4  # start, at least two ticks, end


def test_timer_stops_at_exit():
    out = io.StringIO()
    with progress.Progress(
        "x", FakeClient(), interval=0.01, out=out, now=lambda: T
    ) as p:
        pass
    assert not p._thread.is_alive()
