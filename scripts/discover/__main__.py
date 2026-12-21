"""Daily discovery of new volumes of followed series.

    uv run --locked python scripts/discover run [--budget N] [--report-dir DIR]
    uv run --locked python scripts/discover adds [--limit N] [--report-dir DIR]
    uv run --locked python scripts/discover schedule
    uv run --locked python scripts/discover capture-isbn --out DIR ISBN [ISBN [ISBN]]

`adds` settles the shop adds queued from the shopping PWA, one pass now (#83).
`schedule` runs `run` daily at WORKER_AT (HH:MM, default 03:30) in the time
zone of TZ (default: the machine's), and runs `adds` every minute between those
runs; it never returns (the worker container).

`capture-isbn` saves NDL's raw reply to an isbn= query, one request per ISBN
(at most 3), as DIR/ndl-isbn-<ISBN>.xml, for the test fixtures (#83). It needs
the owner's OK for every NDL request, and LOAD_DSN (a lock connection only).

Environment: DISCOVER_DSN (the discovery_worker role; required),
DISCOVER_REPORT_DIR (default data/review under the repo). NDL trouble never
changes the exit status; a database failure does (1). The DSN is never
printed. A run sends its requests in turns at the NDL lock with every other
NDL client (#237, ADR-012): it waits at most WAIT seconds for each turn, and
NDL's shared wait at most an hour; past either it sends no more and says so
in the report (a first turn not obtained skips the NDL phases; the release
of pending copies still runs).
"""

import argparse
import os
import sys
import time as time_mod
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import datetime, time
from pathlib import Path
from typing import Any, NoReturn
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
# Run as a script, only this folder is on sys.path: the loaders' modules
# (ndl, report, db) live next door.
for _dir in (HERE, HERE.parent / "load"):
    if str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))

import psycopg  # noqa: E402
import requests  # noqa: E402

import adds  # noqa: E402
import db  # noqa: E402
import isbn as isbn_mod  # noqa: E402
import locks  # noqa: E402
import ndl  # noqa: E402
import release  # noqa: E402
import report as report_mod  # noqa: E402
import runner  # noqa: E402
import schedule  # noqa: E402

BUDGET = 90  # requests a run may make (design D6)
WAIT = 3600.0  # seconds a run waits for each turn at the NDL lock (design D6)


def endpoint(dsn: str) -> str:
    """host:port of a DSN, for error messages (never the password)."""
    try:
        parts = psycopg.conninfo.conninfo_to_dict(dsn)
    except psycopg.Error:
        return "(unparsable DSN)"
    return f"{parts.get('host', 'localhost')}:{parts.get('port', '5432')}"


def positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a positive integer")
    return value


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    go = sub.add_parser("run", help="harvest, search and look up ISBNs (NDL)")
    go.add_argument("--budget", type=positive_int, default=BUDGET,
                    help=f"most NDL requests this run (default {BUDGET})")  # fmt: skip
    go.add_argument("--report-dir", type=Path, help="where the CSV goes")
    add = sub.add_parser("adds", help="settle the queued shop adds (NDL, one pass)")
    add.add_argument("--limit", type=positive_int, default=adds.LIMIT,
                     help=f"most adds this pass (default {adds.LIMIT})")  # fmt: skip
    add.add_argument("--report-dir", type=Path, help="where the CSV goes")
    sub.add_parser("schedule", help="run daily at WORKER_AT, forever")
    cap = sub.add_parser("capture-isbn", help="save NDL's reply to isbn= queries")
    cap.add_argument("--out", type=Path, required=True, help="directory for the files")
    cap.add_argument("isbn", nargs="+", metavar="ISBN", help="13 digits")
    args = parser.parse_args(argv)
    if args.command == "capture-isbn" and len(args.isbn) > 3:
        parser.error("capture-isbn takes at most 3 ISBNs")
    return args


def report_dir(args: argparse.Namespace) -> Path:
    if args.report_dir is not None:
        return args.report_dir
    env = os.environ.get("DISCOVER_REPORT_DIR")
    return Path(env) if env else REPO / "data" / "review"


def login_failed(err: psycopg.Error) -> bool:
    """True when the server answered and refused the credentials (SQLSTATE class
    28), as opposed to not answering at all (issue #120)."""
    state = getattr(err, "sqlstate", None) or ""
    text = str(err).lower()
    return (
        state.startswith("28")
        or "authentication failed" in text
        or "no password supplied" in text
    )


def run_discover(args: argparse.Namespace) -> int:
    dsn = os.environ.get("DISCOVER_DSN")
    if not dsn:
        print("DISCOVER_DSN is required", file=sys.stderr)
        return 2
    rep = report_mod.Report()
    client = ndl.Client(requests.Session(), budget=args.budget)
    status = 0
    conn = None
    try:
        conn = db.connect(dsn)
        # The NDL lock's own connection; closed, and the lock freed, at the
        # end of each run (under schedule the process never exits).
        lock_conn = locks.connect(dsn)
    except psycopg.Error as err:
        if conn is not None:
            conn.close()
        where = endpoint(dsn)  # never the DSN: it may hold the password
        if login_failed(err):
            print(f"cannot log in to the database at {where}", file=sys.stderr)
            detail = (
                f"the database at {where} refused the login (check the worker's "
                "password and role); nothing was run"
            )
        else:
            print(f"cannot connect to the database at {where}", file=sys.stderr)
            detail = f"the database at {where} could not be reached; nothing was run"
        rep.add(report_mod.Kind.SUMMARY, runner.SOURCE, "", detail=detail)
        conn = None
        status = 1
    try:
        if conn is not None:
            with conn, lock_conn:
                run = locks.NdlRun(lock_conn, "discover", {"budget": args.budget})
                run.ensure()  # so that a run stopped at its first take is recorded
                client.gate = locks.Gate(
                    lock_conn, run, wait=WAIT, progress=locks.PrintWaits("discover")
                )
                with locks.ending_run(client):
                    try:
                        client.gate.take(client)
                    except (locks.LockWaitExpired, locks.NdlWaitTooLong) as stop:
                        # The first turn: nothing was requested, and the
                        # NDL phases are skipped (design D6).
                        client.stopped = stop
                        runner.stopped(client, rep, first=True)
                    else:
                        runner.run(conn, client, rep)
                # No NDL request and no lock: runs whether or not the run got a turn (design D4).
                release.run(conn, rep)
    except psycopg.Error as err:
        print(f"discover: failed ({type(err).__name__})", file=sys.stderr)
        status = 1
    finally:
        try:
            path = rep.write_csv(report_dir(args), prefix="discover")
        except OSError as err:
            print(f"cannot write the report: {type(err).__name__}", file=sys.stderr)
            status = 1
            path = None
    for kind, count in sorted(rep.counts().items()):
        print(f"{kind.value}: {count}")
    if path is not None:
        print(f"report: {path}")
    return status


def adds_client(budget: int) -> ndl.Client:
    return ndl.Client(requests.Session(), budget=budget)


def run_adds(
    args: argparse.Namespace,
    connect: Callable[[str], Any] = db.connect,
    lock_connect: Callable[[str], Any] = locks.connect,
    make_client: Callable[[int], Any] = adds_client,
    cooldown: adds.NdlCooldown = adds.NDL_COOLDOWN,
) -> int:
    """One pass over the add queue (the worker's 60 s tick). Opens only the
    data connection to ask whether anything is due; the lock connection and
    the NDL client exist only for a pass with work. The client takes turns at
    the NDL lock with every other NDL client (#237, ADR-012), waiting at most
    adds.LOCK_TIMEOUT for a turn or for NDL's shared wait; the pass is
    recorded as an `adds` run only once it takes a turn. While `cooldown` is
    not ready (earlier ticks' requests all failed), the client's budget is 0,
    so only adds that need no request settle. Writes adds-<time>.csv only when
    the report has lines: a settled add, or an ndl-lock-held line when the
    turn did not come."""
    dsn = os.environ.get("DISCOVER_DSN")
    if not dsn:
        print("DISCOVER_DSN is required", file=sys.stderr)
        return 2
    rep = report_mod.Report()
    try:
        conn = connect(dsn)
        try:
            if not adds.has_work(conn):
                return 0
            budget = adds.BUDGET if cooldown.ready() else 0
            # The lock connection closes however the pass ends, a client that
            # cannot be built included (#247); closing it frees the lock.
            with lock_connect(dsn) as lock_conn:
                run = locks.NdlRun(
                    lock_conn, "adds", {"limit": args.limit, "budget": budget}
                )
                client = make_client(budget)
                client.max_retry_after = adds.LOCK_TIMEOUT
                client.gate = locks.Gate(
                    lock_conn,
                    run,
                    wait=adds.LOCK_TIMEOUT,
                    progress=locks.PrintWaits("adds"),
                )
                try:
                    with locks.ending_run(client):
                        adds.process(conn, client, rep, args.limit)
                        adds.confirm_releases(
                            conn,
                            client,
                            rep,
                            args.limit,
                            offline=client.stopped is not None,
                        )
                finally:
                    cooldown.record(client)
        finally:
            conn.close()
    except psycopg.Error as err:
        print(f"adds: failed ({type(err).__name__})", file=sys.stderr)
        return 1
    if not rep.items:
        return 0
    try:
        path = rep.write_csv(report_dir(args), prefix="adds")
    except OSError as err:
        print(f"cannot write the report: {type(err).__name__}", file=sys.stderr)
        return 1
    print(f"report: {path}")
    return 0


def capture_isbn_problem(isbns: list[str]) -> str | None:
    """Why the ISBNs cannot be captured, or None: each must be 13 digits, start
    978/979 and have a correct check digit (they name files, too)."""
    for isbn in isbns:
        if not (isbn_mod.is_valid13(isbn) and isbn.startswith(("978", "979"))):
            return f"{isbn!r} is not a valid ISBN-13 (13 digits, 978/979, check digit)"
    return None


def run_capture(
    args: argparse.Namespace,
    client: ndl.Client | None = None,
    connect: Callable[[str], Any] = locks.connect,
) -> int:
    """Save NDL's raw reply to an isbn= query for each ISBN, under one turn at
    the NDL lock (waits at most WAIT; never the loaders' lock, like the worker).
    Between ISBNs it honours a wait NDL names, as the client's own (not the
    shared one): past an hour the client stops, and the ISBNs left are not
    sent. Sends nothing unless the caller has the owner's OK (see the module
    doc)."""
    problem = capture_isbn_problem(args.isbn)
    if problem is not None:
        print(problem, file=sys.stderr)
        return 2
    dsn = os.environ.get("LOAD_DSN")
    if not dsn:
        print("LOAD_DSN is required", file=sys.stderr)
        return 2
    if client is None:
        client = ndl.Client(requests.Session(), backoff=(), budget=len(args.isbn))
    client.backoff = ()  # one request per ISBN: the owner approves a count
    missed = 0
    current = ""

    def refused(refusal: ndl.Refusal, wait: float | None) -> None:
        if refusal.status is None:
            why = "timeout or connection error"
        else:
            why = f"HTTP {refusal.status}"
            if refusal.retry_after is not None:
                why += f" (Retry-After {refusal.retry_after})"
        print(f"capture-isbn: {current}: {why}; not retrying", file=sys.stderr)

    client.on_refusal = refused
    try:
        lock_conn = connect(dsn)
    except psycopg.Error:
        print(f"cannot connect to the database at {endpoint(dsn)}", file=sys.stderr)
        return 1
    with lock_conn:
        if not locks.try_lock(lock_conn, locks.NDL):
            minutes = round(WAIT / 60)
            print(f"capture-isbn: waiting for the NDL lock (up to {minutes} min)")
            if not locks.lock(lock_conn, locks.NDL, timeout=WAIT):
                print(
                    "capture-isbn: the NDL lock stayed held; nothing sent",
                    file=sys.stderr,
                )
                return 1
        print("capture-isbn: took the NDL lock", flush=True)
        try:
            args.out.mkdir(parents=True, exist_ok=True)
            client.space_from_now()
            for isbn in args.isbn:
                current = isbn
                sent = client.requests_made
                body = client.get(ndl.ENDPOINT, {"isbn": isbn, "cnt": ndl.PAGE})
                if body is None:
                    if client.requests_made == sent:
                        why = f": {client.stopped}" if client.stopped else ""
                        print(
                            f"capture-isbn: not sent for {isbn}{why}", file=sys.stderr
                        )
                    else:
                        print(f"capture-isbn: no reply for {isbn}", file=sys.stderr)
                    missed += 1
                    continue
                try:
                    ndl.total_results(body)  # an OpenSearch reply, empty or not
                except ET.ParseError, ValueError:
                    print(
                        f"capture-isbn: reply for {isbn} is not OpenSearch; not saved",
                        file=sys.stderr,
                    )
                    missed += 1
                    continue
                target = args.out / f"ndl-isbn-{isbn}.xml"
                target.write_bytes(body)
                print(f"capture-isbn: {isbn} -> {target}")
        finally:
            print("capture-isbn: released the NDL lock", flush=True)
    return 1 if missed else 0


def run_scheduled() -> NoReturn:
    try:
        at = time.fromisoformat(os.environ.get("WORKER_AT", "03:30"))
    except ValueError:
        sys.exit("WORKER_AT must be HH:MM")
    zone = os.environ.get("TZ")
    tz = ZoneInfo(zone) if zone else None

    def run_once() -> None:
        # Exactly `discover run` with its defaults (budget, DISCOVER_REPORT_DIR).
        status = run_discover(parse(["run"]))
        print(f"schedule: run finished with status {status}", flush=True)

    schedule.loop(
        run_once,
        at,
        time_mod.sleep,
        lambda: datetime.now(tz).astimezone(tz),
        tick=lambda: run_adds(parse(["adds"])),
    )


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    if args.command == "schedule":
        run_scheduled()
    if args.command == "capture-isbn":
        return run_capture(args)
    if args.command == "adds":
        return run_adds(args)
    return run_discover(args)


if __name__ == "__main__":
    sys.exit(main())
