"""Harvesting NDL's jpro-book OAI-PMH set on NDL's clock (design D1), and acting
on each record's outcome (D2, D3, D8; spec ingestion/discovery).

Window walk: a run starts at harvested_through - OVERLAP (FIRST_RUN_BACK before
the worker's clock on the first run). It asks for closed windows [s, s + WINDOW)
while s + WINDOW is before "the present", then one open window with no until.
The present is the worker's clock until NDL first replies, and NDL's latest
responseDate after that, so euterpe's clock never sets from or until once NDL
has answered. A window whose first page reports more than OVERSIZED records is
not paged: it is replaced by its two halves, oldest first, down to MIN_WINDOW;
a window no longer than MIN_WINDOW that is still oversized is skipped and
reported; an oversized window lying wholly in the overlap (ending at or
before the stored harvested_through) is skipped without splitting, since an
earlier run covered it. After each complete (or skipped) window,
harvested_through becomes its until, or for the open window its first page's
responseDate, never moving backwards, and is committed. A failed request, an OAI error or an unreadable reply ends the
harvest for this run with progress unchanged; so does a spent budget, or a stop
by a wait (a turn at the NDL lock, or NDL's shared wait, past its bound).
"""

import contextlib
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NoReturn

import psycopg

import create
import oai
from ndl import Candidate, Client
from report import Kind, Report
from series import Outcome, Run, classify

WINDOW = timedelta(days=1)
OVERLAP = timedelta(days=1)
FIRST_RUN_BACK = timedelta(days=7)
OVERSIZED = 10_000
MIN_WINDOW = timedelta(minutes=1)

SOURCE = oai.SET  # report source_table for harvested records


@dataclass
class Tally:
    created: int = 0
    seen: int = 0
    unmatched: int = 0
    no_isbn: int = 0
    reviewed: int = 0
    awaiting: int = 0
    variants: int = 0


def _stamp(t: datetime) -> str:
    return oai.list_params(t, None)["from"]


def _target(outcome: Outcome) -> str:
    run, volume = outcome.run, outcome.volume or "?"
    if run is None:
        return f"edition run unknown, 巻次 {volume}"
    return f"{run.work_title} [{run.edition_type}] 巻次 {volume}"


def _describe(record: Candidate) -> str:
    return (
        f"{record.title} ({record.publisher or '出版者不明'}, "
        f"版 {record.edition or '-'})"
    )


def handle(
    conn: psycopg.Connection,
    record: Candidate,
    outcome: Outcome,
    report: Report,
    tally: Tally,
    known: set[str],
    seen: set[str],
    *,
    source: str = SOURCE,
    origin: create.Origin,
) -> None:
    """Act on one record's outcome: create, record seen, report or count.

    A created or seen ISBN joins both known and seen, so a duplicate later in
    the same run is "known-isbn" and creates nothing."""
    kind = outcome.kind
    if kind == "unmatched":
        tally.unmatched += 1
        return
    if kind == "variant":
        # Recorded, not seen: once the owner links it, the record is found again
        # (spec "An unknown 出版者 is recorded").
        printed = record.publisher.strip()
        (recorded,) = conn.execute(
            "SELECT record_publisher_variant(%s, %s)", (printed, outcome.suggested)
        ).fetchone()
        conn.commit()
        if recorded["recorded"]:
            report.add(
                Kind.PUBLISHER_VARIANT,
                source,
                outcome.isbn or "",
                target=printed,
                detail=f"{_describe(record)}; suggested 出版社 {outcome.suggested or '-'}",
            )
            tally.variants += 1
        return
    if kind == "no-isbn":
        tally.no_isbn += 1
        return
    if kind == "seen":
        tally.seen += 1
        return
    isbn = outcome.isbn or ""
    if kind == "known-isbn":
        # An owned volume is recorded as seen (spec "Known volumes add nothing").
        create.record_seen(conn, isbn)
        conn.commit()
        seen.add(isbn)
        tally.seen += 1
        return
    if kind == "known-awaiting-isbn":
        report.add(
            Kind.KNOWN_AWAITING_ISBN,
            source,
            isbn,
            target=_target(outcome),
            detail=f"{outcome.detail}: {_describe(record)}",
        )
        tally.awaiting += 1
        return
    if kind == "review":
        report.add(
            Kind.DISCOVERY_REVIEW,
            source,
            isbn,
            target=_target(outcome),
            detail=f"{outcome.detail}: {_describe(record)}",
        )
        tally.reviewed += 1
        return
    if kind != "create" or outcome.run is None or not outcome.volume:
        raise ValueError(f"unknown outcome {kind}")
    # OpenSearch candidates (the monthly search) carry no dcterms:issued.
    issued = record.issued if isinstance(record, oai.Record) else None
    try:
        item = create.create_volume(
            conn, outcome.run, outcome.volume, isbn, issued, origin, record.record_id
        )
    except psycopg.Error as e:
        report.add(
            Kind.DISCOVERY_REVIEW,
            source,
            isbn,
            target=_target(outcome),
            detail=f"the database refused it ({type(e).__name__}): {_describe(record)}",
        )
        tally.reviewed += 1
        return
    report.add(
        Kind.DISCOVERED,
        source,
        isbn,
        target=_target(outcome),
        detail=f"pending 個別資料 {item}, issued {issued or '-'}: {_describe(record)}",
    )
    known.add(isbn)
    seen.add(isbn)
    tally.created += 1


class _Stop(Exception):
    """The harvest ends for this run; the current window stays incomplete."""


@dataclass
class _Walk:
    conn: psycopg.Connection
    client: Client
    runs: list[Run]
    known: set[str]
    seen: set[str]
    names: list[tuple[int, str]]
    report: Report
    tally: Tally
    run_id: int
    present: datetime
    stored: datetime | None  # harvested_through when the run started
    advanced: bool = False  # harvested_through moved forward this run

    def fetch(self, params: dict[str, str], window: str) -> oai.OaiPage:
        if self.client.gave_up or self.client.budget_spent:
            raise _Stop  # nothing left to ask with; not a new failure
        body = self.client.get(oai.ENDPOINT, params)
        if body is None:
            if self.client.stopped is not None:
                raise _Stop  # stopped by a wait (runner reports it)
            self.fail(window, "request failed after its retries")
        try:
            page = oai.parse_oai(body)
        except oai.OaiError as e:
            self.client.failed()  # a 200 that cannot be used still failed
            self.fail(window, f"OAI-PMH error {e.code}: {e.message}")
        except (ET.ParseError, ValueError) as e:
            self.client.failed()
            self.fail(window, f"unreadable reply: {e}")
        self.client.succeeded()
        self.present = page.response_date  # NDL's clock from now on
        return page

    def fail(self, window: str, why: str) -> NoReturn:
        self.report.add(Kind.REQUEST_FAILED, SOURCE, "", target=window, detail=why)
        raise _Stop

    def records(self, page: oai.OaiPage) -> None:
        for record in page.records:
            outcome = classify(record, self.runs, self.known, self.seen, self.names)
            handle(
                self.conn, record, outcome, self.report, self.tally,
                self.known, self.seen, origin=create.Origin(self.run_id, "harvest"),
            )  # fmt: skip

    def save(self, through: datetime) -> None:
        self.conn.execute(
            "INSERT INTO discovery_harvest (set_spec, harvested_through) "
            "VALUES (%s, %s) ON CONFLICT (set_spec) "
            "DO UPDATE SET harvested_through = GREATEST("
            "discovery_harvest.harvested_through, EXCLUDED.harvested_through)",
            (oai.SET, through),
        )
        self.conn.commit()
        if self.stored is None or through > self.stored:
            self.advanced = True

    def window(self, start: datetime, until: datetime | None) -> None:
        """Harvest [start, until) (open when until is None), splitting it if
        oversized; progress is saved after each complete or skipped part."""
        label = f"{_stamp(start)} .. {_stamp(until) if until else 'open'}"
        # The list, first page through the last resumptionToken page, is one
        # turn at the NDL lock (design D3); left before an oversized window's
        # halves, which are lists of their own.
        with contextlib.ExitStack() as one_turn:
            one_turn.enter_context(self.client.whole())
            first = self.fetch(oai.list_params(start, until), label)
            self._window(start, until, first, one_turn)

    def _window(
        self,
        start: datetime,
        until: datetime | None,
        first: oai.OaiPage,
        one_turn: contextlib.ExitStack,
    ) -> None:
        end = until or first.response_date
        label = f"{_stamp(start)} .. {_stamp(end)}"
        size = first.complete_list_size
        if size is not None and size > OVERSIZED:
            if self.stored is not None and end <= self.stored:
                # Wholly in the overlap: an earlier run already read, split or
                # skipped this period; splitting it again could spend the
                # whole budget every run without reaching new time.
                self.report.add(
                    Kind.HARVEST_SKIPPED,
                    SOURCE,
                    "",
                    target=label,
                    detail=f"completeListSize {size} over {OVERSIZED} in the "
                    "overlap, already covered by an earlier run",
                )
                return
            span = end - start
            if span <= MIN_WINDOW:
                self.report.add(
                    Kind.HARVEST_SKIPPED,
                    SOURCE,
                    "",
                    target=label,
                    detail=f"completeListSize {size} over {OVERSIZED} in a window "
                    f"of {span}; left to the monthly search",
                )
                self.save(end)
                return
            half = timedelta(seconds=int((span / 2).total_seconds()))
            mid = start + max(half, MIN_WINDOW)
            one_turn.close()
            self.window(start, mid)
            # Stays open when this window was open; an open window that keeps
            # coming back oversized is bounded by the run's budget.
            self.window(mid, until)
            return
        count = len(first.records)
        self.records(first)
        token = first.token
        while token is not None:
            page = self.fetch(oai.resume_params(token), label)
            count += len(page.records)
            self.records(page)
            token = page.token
        one_turn.close()
        self.report.add(
            Kind.HARVEST_WINDOW,
            SOURCE,
            "",
            target=label,
            detail=f"{count} records" + ("" if until else " (open window)"),
        )
        self.save(end)


def harvest(
    conn: psycopg.Connection,
    client: Client,
    runs: list[Run],
    known: set[str],
    seen: set[str],
    names: list[tuple[int, str]],
    report: Report,
    tally: Tally,
    now: Callable[[], datetime],
    run_id: int,
) -> None:
    """Harvest jpro-book from the stored progress up to NDL's present."""
    row = conn.execute(
        "SELECT harvested_through FROM discovery_harvest WHERE set_spec = %s",
        (oai.SET,),
    ).fetchone()
    conn.commit()
    clock = now()
    stored = None if row is None else row[0]
    start = clock - FIRST_RUN_BACK if stored is None else stored - OVERLAP
    walk = _Walk(
        conn, client, runs, known, seen, names, report, tally, run_id, clock, stored
    )
    try:
        while start + WINDOW < walk.present:
            walk.window(start, start + WINDOW)
            start += WINDOW
        walk.window(start, None)
    except _Stop:
        if stored is not None and not walk.advanced and client.budget_spent:
            # The overlap plus the new window may not fit the budget (#116).
            # Report only; the budget is unchanged (#180).
            report.add(
                Kind.SUMMARY,
                SOURCE,
                "",
                target=f"harvested_through {_stamp(stored)}",
                detail="harvest did not advance: the request budget ran out "
                "before any window completed (overlap plus new window too big?)",
            )
        return
