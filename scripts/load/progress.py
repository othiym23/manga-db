"""Progress lines on stderr for long NDL runs (#190; a first slice of #82).

Progress is a context manager: it prints a line when entered, one every
interval seconds from a timer thread (so a line arrives even during a long NDL
back-off), and one when left. The caller updates `done`; the client's
`requests_made` and `refusals` are read as they stand. Nothing secret is ever
printed: only counts.
"""

import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TextIO

INTERVAL = 300.0  # five minutes


class Progress:
    def __init__(
        self,
        name: str,
        client: Any,
        total: int | None = None,
        interval: float = INTERVAL,
        out: TextIO | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.name = name
        self.client = client
        self.total = total
        self.interval = interval
        self.out = out if out is not None else sys.stderr
        self._now = now
        self.done = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def line(self) -> str:
        refusals = list(self.client.refusals)
        too_many = sum(1 for r in refusals if r.status == 429)
        people = (
            f"{self.done}/{self.total}" if self.total is not None else str(self.done)
        )
        stamp = self._now().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        return (
            f"{stamp} INFO {self.name}: {people} people, "
            f"{self.client.requests_made} NDL requests, "
            f"{len(refusals)} refused ({too_many} × 429)"
        )

    def emit(self) -> None:
        print(self.line(), file=self.out, flush=True)

    def _tick(self) -> None:
        while not self._stop.wait(self.interval):
            self.emit()

    def __enter__(self) -> "Progress":
        self.emit()
        self._thread = threading.Thread(target=self._tick, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        self.emit()
