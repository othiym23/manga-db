"""The worker's daily schedule (design D9): sleep until the next WORKER_AT in
the clock's own time zone, run, repeat. A failing run is logged and the loop
carries on. Logs hold times and exception types only, never a message (it
could carry a DSN)."""

import sys
from collections.abc import Callable
from datetime import datetime, time, timedelta
from typing import NoReturn


def next_run(now: datetime, at: time) -> datetime:
    """The next occurrence of `at` in now's time zone, strictly after now."""
    today = datetime.combine(now.date(), at, tzinfo=now.tzinfo)
    if today > now:
        return today
    # Wall-clock arithmetic on the date, not +24 h, so a DST change can't move
    # the time of day.
    return datetime.combine(now.date() + timedelta(days=1), at, tzinfo=now.tzinfo)


def loop(
    run_once: Callable[[], None],
    at: time,
    sleep: Callable[[float], None],
    now: Callable[[], datetime],
) -> NoReturn:
    while True:
        due = next_run(now(), at)
        print(f"schedule: next run {due.isoformat()}", flush=True)
        sleep(max((due - now()).total_seconds(), 0))
        try:
            run_once()
        except Exception as err:
            print(
                f"schedule: run failed ({type(err).__name__})",
                file=sys.stderr,
                flush=True,
            )
