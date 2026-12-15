"""Progress lines on stderr for long NDL runs (#190; a first slice of #82).

Progress is a context manager: it prints a line when entered, one every
interval seconds from a timer thread (so a line arrives even during a long NDL
back-off), and one when left. The caller updates `done`; the client's
`requests_made` and `refusals` are read as they stand. While entered, it also
hooks the client's on_refusal and prints a WARN line at once for each refusal
that is not a 429 (#195): a timeout, a 5xx or a 4xx each mean something
different, and a 403 may be NDL blocking heavy access. 429s are expected and
are only counted. While a loader waits for the NDL lock (#216), begin_wait
starts the wait, and every progress line says how long the wait has lasted
until end_wait; took logs a take after a wait, and pausing puts NDL's shared
wait on the line while it is slept (#237). Nothing secret is ever printed:
counts, statuses, the endpoint's path and Retry-After values only.
"""

import sys
import threading
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TextIO
from urllib.parse import urlsplit

INTERVAL = 300.0  # five minutes


def span(seconds: float) -> str:
    """A wait for a log line: `<n> s` under 90 s, else `<n> min`, rounded
    (#237; shared with locks.PrintWaits)."""
    if seconds < 90:
        return f"{round(seconds)} s"
    return f"{round(seconds / 60)} min"


class Progress:
    def __init__(
        self,
        name: str,
        client: Any,
        unit: str,
        total: int | None = None,
        interval: float = INTERVAL,
        out: TextIO | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.name = name
        self.client = client
        self.unit = unit  # what done counts: "people", "volumes"
        self.total = total
        self.interval = interval
        self.out = out if out is not None else sys.stderr
        self._now = now
        self.done = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._hooked: Any = None
        self._waiting_since: datetime | None = None
        self._paused_until: datetime | None = None

    def _stamp(self) -> str:
        return self._now().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    def line(self) -> str:
        refusals = list(self.client.refusals)
        kinds = Counter(r.status for r in refusals)
        too_many = kinds.pop(429, 0)
        parts = [f"{too_many} × 429"]
        if timeouts := kinds.pop(None, 0):
            parts.append(f"{timeouts} timeout")
        parts += [f"{n} × {status}" for status, n in sorted(kinds.items())]
        done = f"{self.done}/{self.total}" if self.total is not None else str(self.done)
        text = (
            f"{self._stamp()} INFO {self.name}: {done} {self.unit}, "
            f"{self.client.requests_made} NDL requests, "
            f"{len(refusals)} refused ({', '.join(parts)})"
        )
        since = self._waiting_since
        if since is not None:
            minutes = int((self._now() - since).total_seconds() // 60)
            text += (
                f"; waiting for the NDL lock since "
                f"{since.astimezone(UTC):%H:%M}Z ({minutes} min)"
            )
        until = self._paused_until
        if until is not None:
            text += f"; NDL asked to wait until {until.astimezone(UTC):%H:%M}Z"
        return text

    def begin_wait(self) -> None:
        """A wait for the NDL lock begins: every progress line shows it until
        end_wait."""
        self._waiting_since = self._now()

    def took(self, waited: float) -> None:
        """The NDL lock was taken after a wait of waited seconds (a take
        without a wait prints nothing)."""
        self._info(f"took the NDL lock after {span(waited)}")

    def pausing(self, until: datetime | None) -> None:
        """NDL's shared wait is being slept until until (None: it is over);
        every progress line shows it meanwhile."""
        self._paused_until = until

    def lock_taken(self) -> None:
        self._info("took the NDL lock")

    def lock_released(self) -> None:
        self._info("released the NDL lock")

    def _info(self, text: str) -> None:
        print(f"{self._stamp()} INFO {self.name}: {text}", file=self.out, flush=True)

    def end_wait(self) -> None:
        self._waiting_since = None

    def refused(self, refusal: Any, wait: float | None) -> None:
        """The client's on_refusal hook: a WARN line for anything but a 429."""
        if refusal.status == 429:
            return
        if refusal.status is None:
            what = f"no reply within {self.client.timeout:.0f} s (timeout)"
        elif refusal.retry_after is None:
            what = f"HTTP {refusal.status} (no Retry-After)"
        else:
            what = f"HTTP {refusal.status} (Retry-After {refusal.retry_after})"
        then = "not retrying" if wait is None else f"retrying in {wait:.0f} s"
        print(
            f"{self._stamp()} WARN {self.name}: NDL {urlsplit(refusal.url).path}: "
            f"{what}; {then}",
            file=self.out,
            flush=True,
        )

    def emit(self) -> None:
        print(self.line(), file=self.out, flush=True)

    def _tick(self) -> None:
        while not self._stop.wait(self.interval):
            self.emit()

    def __enter__(self) -> "Progress":
        self._hooked = self.client.on_refusal
        self.client.on_refusal = self.refused
        self.emit()
        self._thread = threading.Thread(target=self._tick, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        self.client.on_refusal = self._hooked
        self.emit()
