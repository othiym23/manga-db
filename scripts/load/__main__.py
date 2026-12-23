"""Load the Airtable base into Postgres.

    uv run --locked python scripts/load load [--only TABLE ...] [--allow-skips] [--no-images]
    uv run --locked python scripts/load isbn [--limit N]
    uv run --locked python scripts/load authority [--limit N] [--all]

Environment: LOAD_DSN (database), STORAGE_URL and STORAGE_SERVICE_KEY
(Storage; not needed with --no-images, which skips covers and label
marks). Airtable credentials (AIRTABLE_PAT, BASE_ID) come from .env,
loaded in main() and never at import. `isbn` and `authority` need only
LOAD_DSN. No credential is ever printed.
"""

import argparse
import contextlib
import signal
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import dotenv
import psycopg
import pyairtable
import requests

import authority
import progress
import circles
import config
import db
import doujinshi
import labels
import locks
import magazines
import ndl
import people
import publishers
import purchases
import report as report_mod
import source
import storage
import stores
import volumes
import works

# Per-table steps: source table name -> step(conn, all_records, report), where
# all_records holds every fetched table. A step writes through conn and adds
# to report; the caller commits. One step may serve several tables (紙単行本
# and 書籍 plan together, ruling R11): it runs once per run, at the first of
# its tables.
Step = Callable[
    [psycopg.Connection, dict[str, list[dict[str, Any]]], report_mod.Report], None
]
STEPS: dict[str, Step] = {
    "出版社": publishers.step,
    "stores": stores.step,
    "レーベル": labels.step,
    "著者": people.step,
    "サークル": circles.step,
    "作品": works.step,
    "紙単行本": volumes.step,
    "書籍": volumes.step,
    "雑誌": magazines.step,  # both tables, run once (shop-magazines D12)
    "号": magazines.step,
    "購入": purchases.step,
    "同人誌": doujinshi.step,
}

# Steps that take an `images` keyword (covers, label marks).
IMAGE_STEPS = (labels.step, volumes.step, doujinshi.step)

REVIEW_DIR = Path("data/review")


def endpoint(dsn: str) -> str:
    """host:port of a DSN, for error messages (never the password)."""
    try:
        parts = psycopg.conninfo.conninfo_to_dict(dsn)
    except psycopg.Error:
        return "(unparsable DSN)"
    return f"{parts.get('host', 'localhost')}:{parts.get('port', '5432')}"


def run_load(args: argparse.Namespace) -> int:
    dsn = os.environ.get("LOAD_DSN")
    if not dsn:
        print("LOAD_DSN is required", file=sys.stderr)
        return 2
    images = None
    if args.no_images:
        print("--no-images: covers and label marks are skipped", file=sys.stderr)
    else:
        url = os.environ.get("STORAGE_URL")
        key = os.environ.get("STORAGE_SERVICE_KEY")
        if not url or not key:
            print(
                "STORAGE_URL and STORAGE_SERVICE_KEY are required "
                "(or pass --no-images)",
                file=sys.stderr,
            )
            return 2
        uploader = storage.Uploader(url, key)
        try:
            for bucket in storage.BUCKETS:
                uploader.check_bucket(bucket)
        except RuntimeError as err:
            print(f"Storage check failed: {err}", file=sys.stderr)
            return 2
        except requests.RequestException as err:
            # The error text can name the URL; the type is enough.
            print(f"Storage unreachable: {type(err).__name__}", file=sys.stderr)
            return 2
        images = storage.Images(uploader)
    steps = [t for t in config.AIRTABLE_TABLES if not args.only or t in args.only]
    rep = report_mod.Report()

    api = pyairtable.Api(os.environ["AIRTABLE_PAT"])
    records = source.fetch(api, os.environ["BASE_ID"], list(config.AIRTABLE_TABLES))

    status = 0
    try:
        conn = db.connect(dsn)
    except psycopg.OperationalError:
        print(f"cannot connect to the database at {endpoint(dsn)}", file=sys.stderr)
        return 1
    ran: list[Step] = []
    with conn:
        for name in steps:
            step = STEPS.get(name)
            if step is None:
                print(f"{name}: no loader yet, skipped", file=sys.stderr)
                continue
            if step in ran:
                continue
            ran.append(step)
            names = [n for n in steps if STEPS.get(n) is step]

            def work(step: Step = step) -> report_mod.Report:
                # A fresh Report per attempt: a retried attempt's items are
                # dropped, and a committed one's are merged into the run's.
                attempt = report_mod.Report()
                if step in IMAGE_STEPS:
                    step(conn, records, attempt, images=images)
                else:
                    step(conn, records, attempt)
                conn.commit()
                return attempt

            try:
                rep.items.extend(
                    db.retry_serializable(work, on_retry=conn.rollback).items
                )
            except purchases.LedgerMissing as err:
                conn.rollback()
                print(f"{'+'.join(names)}: {err}", file=sys.stderr)
                status = 1
                break
            except psycopg.Error as err:
                conn.rollback()
                print(
                    f"{'+'.join(names)}: failed ({type(err).__name__}): "
                    f"{error_message(err)}",
                    file=sys.stderr,
                )
                status = 1
                break
            for n in names:
                print(f"{n}: {len(records[n])} records read")

    path = rep.write_csv(REVIEW_DIR, titles(records))
    for kind, count in sorted(rep.counts().items()):
        print(f"{kind.value}: {count}")
    print(f"report: {path}")
    return status or rep.exit_status(args.allow_skips)


def error_message(err: psycopg.Error) -> str:
    """The server's primary message (never the DSN, which an error does not
    carry) so a failed step can be diagnosed (issue #127)."""
    message = err.diag.message_primary or (str(err).strip().splitlines() or [""])[0]
    constraint = err.diag.constraint_name
    return f"{message} [{constraint}]" if constraint else message


def titles(records: dict[str, list[dict[str, Any]]]) -> dict[tuple[str, str], str]:
    """(source table, record id) -> the record's primary field, for the CSV."""
    return {
        (table, r["id"]): str(
            r["fields"].get(config.PRIMARY_FIELD[table]) or ""
        ).strip()
        for table, rows in records.items()
        if table in config.PRIMARY_FIELD
        for r in rows
    }


@contextlib.contextmanager
def taking_turns(
    lock_conn: psycopg.Connection,
    client: ndl.Client,
    name: str,
    options: dict[str, Any],
    unit: str,
    total: int | None = None,
) -> Iterator[progress.Progress]:
    """A loader's NDL run (#237, design D3, D9): record the run before any
    data is read, then give the client a Gate on lock_conn, so that its
    requests go in turns at the NDL lock with every other NDL client, and
    yield the run's Progress. On the way out, locks.ending_run ends the turn
    in progress and records how the run ended."""
    run = locks.NdlRun(lock_conn, name, options)
    run.ensure()
    with progress.Progress(name, client, unit, total=total) as prog:
        client.gate = locks.Gate(lock_conn, run, progress=prog)
        with locks.ending_run(client):
            yield prog


def run_isbn(args: argparse.Namespace) -> int:
    """NDL ISBN lookup: needs only LOAD_DSN. NDL trouble never changes the
    exit status; the review list goes to the same CSV directory as load's.
    Its requests go in turns at the NDL lock (#237)."""
    dsn = os.environ.get("LOAD_DSN")
    if not dsn:
        print("LOAD_DSN is required", file=sys.stderr)
        return 2
    try:
        conn = db.connect(dsn)
    except psycopg.OperationalError:
        print(f"cannot connect to the database at {endpoint(dsn)}", file=sys.stderr)
        return 1
    try:
        lock_conn = locks.connect(dsn)  # the NDL lock's own connection (#216)
    except psycopg.OperationalError:
        conn.close()
        print(f"cannot connect to the database at {endpoint(dsn)}", file=sys.stderr)
        return 1
    rep = report_mod.Report()
    # A loader waits out any wait NDL names (#237, design D5).
    client = ndl.Client(requests.Session(), max_retry_after=None)
    with conn, lock_conn:
        try:
            with taking_turns(
                lock_conn, client, "load:isbn", {"limit": args.limit}, "volumes"
            ) as prog:
                ndl.run(conn, client, rep, args.limit, skip_recent=False, progress=prog)
        except psycopg.Error as err:
            conn.rollback()
            print(f"isbn: failed ({type(err).__name__})", file=sys.stderr)
            return 1
    path = rep.write_csv(REVIEW_DIR)
    for kind, count in sorted(rep.counts().items()):
        print(f"{kind.value}: {count}")
    print(f"report: {path}")
    return 0


def run_authority(args: argparse.Namespace) -> int:
    """NDL 典拠ID lookup: needs only LOAD_DSN. NDL trouble never changes the
    exit status; the review list goes to the same CSV directory as load's.
    Exits 3, before asking NDL anything, when another run holds the
    load:authority advisory lock (#193). Its requests go in turns at the NDL
    lock (#237). Its people counts are kept in authority_run, and the summary
    printed from them after the report lines, also on an interrupt (#187)."""
    dsn = os.environ.get("LOAD_DSN")
    if not dsn:
        print("LOAD_DSN is required", file=sys.stderr)
        return 2
    try:
        conn = db.connect(dsn)
    except psycopg.OperationalError:
        print(f"cannot connect to the database at {endpoint(dsn)}", file=sys.stderr)
        return 1
    if not locks.try_lock(conn, locks.AUTHORITY):
        conn.close()
        print("another load:authority run is in progress; exiting", file=sys.stderr)
        return 3
    try:
        lock_conn = locks.connect(dsn)  # the NDL lock's own connection (#216)
    except psycopg.OperationalError:
        conn.close()
        print(f"cannot connect to the database at {endpoint(dsn)}", file=sys.stderr)
        return 1
    rep = report_mod.Report()
    # A loader waits out any wait NDL names (#237, design D5).
    client = ndl.Client(requests.Session(), max_retry_after=None)
    interrupted = False
    summary = None

    def stop(signum: int, frame: Any) -> None:
        raise KeyboardInterrupt  # SIGTERM takes the Ctrl-C path (#215)

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        with conn, lock_conn:
            run_id = None
            try:
                with taking_turns(
                    lock_conn,
                    client,
                    "load:authority",
                    {"limit": args.limit, "all": args.all},
                    "people",
                    total=args.limit,
                ) as prog:
                    # The run is recorded (ndl_run) just before this.
                    authority.start_run(conn, client.gate.run.id)
                    run_id = client.gate.run.id
                    authority.run(
                        conn,
                        client,
                        rep,
                        args.limit,
                        all_people=args.all,
                        progress=prog,
                        run_id=run_id,
                    )
            except KeyboardInterrupt:
                # The person in progress is rolled back; those already decided
                # were committed one by one, and their review lines are in rep.
                conn.rollback()
                interrupted = True
            except psycopg.Error as err:
                conn.rollback()
                print(f"authority: failed ({type(err).__name__})", file=sys.stderr)
                return 1
            if run_id is not None:  # read before conn closes (F13)
                try:
                    summary = authority.summary(conn, run_id)
                except psycopg.Error as err:
                    # The run's own outcome stands; only the line is lost.
                    print(
                        f"authority: summary unavailable ({type(err).__name__})",
                        file=sys.stderr,
                    )
    finally:
        signal.signal(signal.SIGTERM, previous)
    path = rep.write_csv(REVIEW_DIR)
    for kind, count in sorted(rep.counts().items()):
        print(f"{kind.value}: {count}")
    print(f"report: {path}")
    if summary is not None:
        print(summary)
    if interrupted:
        print(
            "interrupted; the remaining people are left for the next run",
            file=sys.stderr,
        )
        return 130
    return 0


def positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a positive integer")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    load = sub.add_parser("load", help="load source tables into Postgres")
    load.add_argument("--only", nargs="+", choices=list(config.AIRTABLE_TABLES))
    load.add_argument("--allow-skips", action="store_true")
    load.add_argument(
        "--no-images",
        action="store_true",
        help="skip covers and label marks (no Storage needed)",
    )
    isbn = sub.add_parser("isbn", help="recover ISBNs (NDL)")
    isbn.add_argument("--limit", type=positive_int, help="look up at most N volumes")
    found = sub.add_parser("authority", help="link NDL 典拠ID (NDL)")
    found.add_argument("--limit", type=positive_int, help="look up at most N people")
    found.add_argument(
        "--all",
        action="store_true",
        help="look up everyone without a 典拠ID, ignoring earlier lookups",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "isbn":
        return run_isbn(args)  # LOAD_DSN only: no Airtable credentials
    if args.command == "authority":
        return run_authority(args)  # LOAD_DSN only, as isbn
    dotenv.load_dotenv()
    return run_load(args)


if __name__ == "__main__":
    sys.exit(main())
