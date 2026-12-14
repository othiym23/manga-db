"""The worker's daily schedule (design D9): when the next run is, and a loop
that outlives a failing run. No Docker, no clock, no sleeping."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

import schedule

JST = ZoneInfo("Asia/Tokyo")
AT = time(3, 30)


def test_next_run_later_today():
    now = datetime(2026, 12, 14, 1, 0, tzinfo=JST)
    assert schedule.next_run(now, AT) == datetime(2026, 12, 14, 3, 30, tzinfo=JST)


def test_next_run_tomorrow():
    # Exactly at the time: strictly after, so the next day.
    now = datetime(2026, 12, 14, 3, 30, tzinfo=JST)
    assert schedule.next_run(now, AT) == datetime(2026, 12, 15, 3, 30, tzinfo=JST)


def test_next_run_after_the_time_today():
    now = datetime(2026, 12, 14, 23, 59, 59, 999, tzinfo=JST)
    assert schedule.next_run(now, AT) == datetime(2026, 12, 15, 3, 30, tzinfo=JST)


def test_next_run_keeps_the_time_zone_across_dst():
    la = ZoneInfo("America/Los_Angeles")
    now = datetime(2026, 3, 7, 12, 0, tzinfo=la)  # the day before DST starts
    got = schedule.next_run(now, AT)
    assert got == datetime(2026, 3, 8, 3, 30, tzinfo=la)
    assert got.utcoffset() == timedelta(hours=-7)


class Stop(Exception):
    pass


def make_clock(start):
    """A clock that only moves when the loop sleeps."""
    state = {"now": start, "slept": [], "limit": 3}

    def sleep(seconds):
        state["slept"].append(seconds)
        if len(state["slept"]) > state["limit"]:
            raise Stop
        state["now"] += timedelta(seconds=seconds)

    return state, sleep, lambda: state["now"]


def test_loop_runs_once_per_day_and_sleeps_until_the_time(capsys):
    state, sleep, now = make_clock(datetime(2026, 12, 14, 1, 0, tzinfo=JST))
    calls = []
    with pytest.raises(Stop):
        schedule.loop(lambda: calls.append(state["now"]), AT, sleep, now)
    assert calls == [
        datetime(2026, 12, 14, 3, 30, tzinfo=JST),
        datetime(2026, 12, 15, 3, 30, tzinfo=JST),
        datetime(2026, 12, 16, 3, 30, tzinfo=JST),
    ]
    assert state["slept"][0] == 2.5 * 3600
    assert state["slept"][1] == 24 * 3600
    # A line before each sleep names the next run.
    out = capsys.readouterr().out
    assert "next run 2026-12-14T03:30:00+09:00" in out


def test_loop_survives_exception(capsys):
    state, sleep, now = make_clock(datetime(2026, 12, 14, 1, 0, tzinfo=JST))
    calls = []

    def run_once():
        calls.append(1)
        raise RuntimeError("password=hunter2")

    with pytest.raises(Stop):
        schedule.loop(run_once, AT, sleep, now)
    assert len(calls) == 3
    captured = capsys.readouterr()
    # The type is logged, never the message (it could hold a DSN).
    assert "RuntimeError" in captured.err
    assert "hunter2" not in captured.out + captured.err


def run_ticking(start, ticks_limit=4, every=60.0):
    """Drive loop() with a tick; returns (events, state) where events lists
    ('tick'|'run', time) in order."""
    state, sleep, now = make_clock(start)
    state["limit"] = ticks_limit
    events = []
    with pytest.raises(Stop):
        schedule.loop(
            lambda: events.append(("run", state["now"])),
            AT,
            sleep,
            now,
            tick=lambda: events.append(("tick", state["now"])),
            every=every,
        )
    return events, state


def at(h, m):
    return datetime(2026, 12, 14, h, m, tzinfo=JST)


def test_tick_runs_between_daily_runs():
    events, state = run_ticking(at(3, 28), ticks_limit=3)
    assert events == [
        ("tick", at(3, 28)),
        ("tick", at(3, 29)),
        ("run", at(3, 30)),
        ("tick", at(3, 31)),
    ]
    assert state["slept"][:3] == [60, 60, 60]


def test_due_run_wins_over_tick():
    events, _ = run_ticking(at(3, 30) - timedelta(seconds=30), ticks_limit=2)
    # The first sleep is cut to the 30 s left; the due iteration runs, not ticks.
    assert events[0] == ("tick", at(3, 30) - timedelta(seconds=30))
    assert events[1] == ("run", at(3, 30))
    assert ("tick", at(3, 30)) not in events


def test_failing_tick_logged_and_loop_continues(capsys):
    state, sleep, now = make_clock(at(3, 0))
    calls = []

    def tick():
        calls.append(state["now"])
        raise ValueError("password=hunter2")

    with pytest.raises(Stop):
        schedule.loop(lambda: None, AT, sleep, now, tick=tick, every=60)
    assert len(calls) == 4
    err = capsys.readouterr()
    assert "schedule: tick failed (ValueError)" in err.err
    assert "hunter2" not in err.out + err.err


def test_next_run_line_printed_only_when_due_changes(capsys):
    run_ticking(at(3, 28), ticks_limit=4)
    out = capsys.readouterr().out
    assert out.count("schedule: next run") == 2  # today's 03:30, then tomorrow's
