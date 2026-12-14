"""Apply the seed files: classification and store layouts (design D13).

    uv run --locked python scripts/seed [--dry-run] [FILE ...]

Environment: LOAD_DSN (the database, as postgres over deploy:tunnel). With no
FILE, applies seed/classification.toml and seed/store-layouts.toml together.
--dry-run rolls back and prints the same report. The DSN is never printed.
"""

import argparse
import os
import sys
from pathlib import Path

import psycopg

import seed

ATTEMPTS = 4


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="seed", description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args(argv)
    dsn = os.environ.get("LOAD_DSN")
    if not dsn:
        print("LOAD_DSN is not set", file=sys.stderr)
        return 2
    data = seed.merge(*(seed.load(p) for p in args.files or seed.DEFAULT_FILES))
    with psycopg.connect(dsn, autocommit=False) as conn:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                report = seed.apply(conn, data, dry_run=args.dry_run)
                break
            except ValueError as err:
                print(f"seed: {err}", file=sys.stderr)
                return 1
            except psycopg.errors.SerializationFailure:
                if attempt == ATTEMPTS:
                    raise
                print(f"  serialization failure, retry {attempt}", file=sys.stderr)
    if args.dry_run:
        print("dry run: rolled back")
    for line in report.lines():
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
