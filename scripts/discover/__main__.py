"""Daily discovery of new volumes of followed series.

    uv run --locked python scripts/discover run [--budget N] [--report-dir DIR]

Environment: DISCOVER_DSN (the discovery_worker role; required),
DISCOVER_REPORT_DIR (default data/review under the repo). NDL trouble never
changes the exit status; a database failure does (1). The DSN is never
printed.
"""

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
# Run as a script, only this folder is on sys.path: the loaders' modules
# (ndl, report, db) live next door.
for _dir in (HERE, HERE.parent / "load"):
    if str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))

import psycopg  # noqa: E402
import requests  # noqa: E402

import db  # noqa: E402
import ndl  # noqa: E402
import report as report_mod  # noqa: E402
import runner  # noqa: E402

BUDGET = 90  # requests a run may make (design D6)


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
    return parser.parse_args(argv)


def report_dir(args: argparse.Namespace) -> Path:
    if args.report_dir is not None:
        return args.report_dir
    env = os.environ.get("DISCOVER_REPORT_DIR")
    return Path(env) if env else REPO / "data" / "review"


def run_discover(args: argparse.Namespace) -> int:
    dsn = os.environ.get("DISCOVER_DSN")
    if not dsn:
        print("DISCOVER_DSN is required", file=sys.stderr)
        return 2
    rep = report_mod.Report()
    client = ndl.Client(requests.Session(), budget=args.budget)
    status = 0
    try:
        conn = db.connect(dsn)
    except psycopg.Error:
        where = endpoint(dsn)  # never the DSN: it may hold the password
        print(f"cannot connect to the database at {where}", file=sys.stderr)
        rep.add(
            report_mod.Kind.SUMMARY,
            runner.SOURCE,
            "",
            detail=f"the database at {where} could not be reached; nothing was run",
        )
        conn = None
        status = 1
    try:
        if conn is not None:
            with conn:
                runner.run(conn, client, rep)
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


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    return run_discover(args)


if __name__ == "__main__":
    sys.exit(main())
