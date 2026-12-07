"""List image paths with no Storage object, and objects no row names.

Spec platform/deployment, "Storage consistency check". Each table's
image_path names an object in that table's bucket (storage_buckets.py).
Exits 1 when either list is non-empty.

Usage: storage_check.py --dsn DSN   (or STORAGE_CHECK_DSN)
"""

import argparse
import os
import sys

import psycopg
from psycopg import sql
from storage_buckets import BUCKETS, TABLE_BUCKET

Pair = tuple[str, str]


def compare(referenced: set[Pair], stored: set[Pair]) -> tuple[list[Pair], list[Pair]]:
    """(missing, orphaned): referenced but not stored, stored but not referenced."""
    return sorted(referenced - stored), sorted(stored - referenced)


def report(missing: list[Pair], orphaned: list[Pair]) -> int:
    for bucket, name in missing:
        print(f"missing {bucket}/{name}")
    for bucket, name in orphaned:
        print(f"orphaned {bucket}/{name}")
    if missing or orphaned:
        return 1
    print("storage: consistent")
    return 0


def read(conn: psycopg.Connection) -> tuple[set[Pair], set[Pair]]:
    referenced: set[Pair] = set()
    for table, bucket in TABLE_BUCKET.items():
        rows = conn.execute(
            sql.SQL("SELECT image_path FROM public.{}").format(sql.Identifier(table))
        )
        referenced |= {(bucket, path) for (path,) in rows}
    stored = {
        (bucket, name)
        for bucket, name in conn.execute(
            "SELECT bucket_id, name FROM storage.objects WHERE bucket_id = ANY(%s)",
            [list(BUCKETS)],
        )
    }
    return referenced, stored


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dsn", default=os.environ.get("STORAGE_CHECK_DSN"))
    args = parser.parse_args(argv)
    if not args.dsn:
        parser.error("--dsn (or STORAGE_CHECK_DSN) is required")
    with psycopg.connect(args.dsn) as conn:
        referenced, stored = read(conn)
    return report(*compare(referenced, stored))


if __name__ == "__main__":
    sys.exit(main())
