"""Load the Airtable base into Postgres.

    uv run --locked python scripts/load load [--only TABLE ...] [--allow-skips]
    uv run --locked python scripts/load isbn [--limit N]

Environment: LOAD_DSN (database), STORAGE_URL and STORAGE_SERVICE_KEY
(Storage). Airtable credentials (AIRTABLE_PAT, BASE_ID) come from .env,
loaded in main() and never at import. No credential is ever printed.
"""

import argparse
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import dotenv
import psycopg
import pyairtable

import config
import db
import report as report_mod
import source

# Per-table steps, filled in by later tasks: name -> step(conn, records,
# report). A step writes through conn; the caller commits it.
Step = Callable[[psycopg.Connection, list[dict[str, Any]], report_mod.Report], None]
STEPS: dict[str, Step] = {}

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
    tables = [t for t in config.AIRTABLE_TABLES if not args.only or t in args.only]
    rep = report_mod.Report()

    api = pyairtable.Api(os.environ["AIRTABLE_PAT"])
    records = source.fetch(api, os.environ["BASE_ID"], tables)

    status = 0
    try:
        conn = db.connect(dsn)
    except psycopg.OperationalError:
        print(f"cannot connect to the database at {endpoint(dsn)}", file=sys.stderr)
        return 1
    with conn:
        for name in tables:
            step = STEPS.get(name)
            if step is None:
                print(f"{name}: no loader yet, skipped", file=sys.stderr)
                continue

            def work(step: Step = step, name: str = name) -> None:
                step(conn, records[name], rep)
                conn.commit()

            try:
                db.retry_serializable(work, on_retry=conn.rollback)
            except psycopg.Error as err:
                conn.rollback()
                print(f"{name}: failed ({type(err).__name__})", file=sys.stderr)
                status = 1
                break
            print(f"{name}: {len(records[name])} records loaded")

    path = rep.write_csv(REVIEW_DIR)
    for kind, count in sorted(rep.counts().items()):
        print(f"{kind.value}: {count}")
    print(f"report: {path}")
    return status or rep.exit_status(args.allow_skips)


def run_isbn(args: argparse.Namespace) -> int:
    print("isbn: not implemented yet", file=sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    load = sub.add_parser("load", help="load source tables into Postgres")
    load.add_argument("--only", nargs="+", choices=list(config.AIRTABLE_TABLES))
    load.add_argument("--allow-skips", action="store_true")
    isbn = sub.add_parser("isbn", help="recover ISBNs (NDL)")
    isbn.add_argument("--limit", type=int)
    args = parser.parse_args(argv)
    dotenv.load_dotenv()
    return run_load(args) if args.command == "load" else run_isbn(args)


if __name__ == "__main__":
    sys.exit(main())
