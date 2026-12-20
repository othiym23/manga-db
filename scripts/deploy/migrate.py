"""Apply supabase/migrations/ to a database, each file once, in name order.

The history table is the Supabase CLI's own, created exactly as the CLI
creates it, so `supabase db push` later sees every file here as applied
(owner decision, 2026-12-06). Source:
supabase/cli apps/cli/src/command-internal/migration-history.ts, checked
2026-12-06: version text PRIMARY KEY, then statements text[] and name text
added with ADD COLUMN IF NOT EXISTS; files match `<digits>_<name>.sql`.

Each file runs in its own transaction, together with the insert recording it,
so a file is recorded only when it commits. The first failure stops the run.

Usage: migrate.py --dsn DSN [--dir supabase/migrations] [--storage FILE]
                  [--dry-run]

--storage FILE runs an idempotent SQL file (supabase/storage/setup.sql) after
the migrations, every time, in one transaction, without recording it.
The DSN may also come from the MIGRATE_DSN environment variable.
"""

import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import errors

FILE_NAME = re.compile(r"^(\d+)_(.+)\.sql$")
RETRIES = 3

# Verbatim from the CLI (see the module docstring).
HISTORY_SETUP = [
    "SET LOCAL lock_timeout = '4s'",
    "CREATE SCHEMA IF NOT EXISTS supabase_migrations",
    "CREATE TABLE IF NOT EXISTS supabase_migrations.schema_migrations "
    "(version text NOT NULL PRIMARY KEY)",
    "ALTER TABLE supabase_migrations.schema_migrations "
    "ADD COLUMN IF NOT EXISTS statements text[]",
    "ALTER TABLE supabase_migrations.schema_migrations "
    "ADD COLUMN IF NOT EXISTS name text",
]
RECORD = (
    "INSERT INTO supabase_migrations.schema_migrations (version, name, statements) "
    "VALUES (%s, %s, %s)"
)


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    path: Path


def ensure_history(conn: psycopg.Connection) -> None:
    with conn.transaction():
        for statement in HISTORY_SETUP:
            conn.execute(statement)


def pending(conn: psycopg.Connection, directory: Path) -> list[Migration]:
    """Files not yet recorded, sorted by file name (never listing order)."""
    done = {
        row[0]
        for row in conn.execute(
            "SELECT version FROM supabase_migrations.schema_migrations"
        )
    }
    found = []
    for path in sorted(directory.iterdir(), key=lambda p: p.name):
        match = FILE_NAME.match(path.name)
        if match and path.is_file() and match[1] not in done:
            found.append(Migration(match[1], match[2], path))
    return found


def apply(conn: psycopg.Connection, migration: Migration) -> None:
    """Run one file and record it, in one transaction; retry on 40001."""
    text = migration.path.read_text()
    for attempt in range(1, RETRIES + 1):
        try:
            with conn.transaction():
                conn.execute("SET LOCAL lock_timeout = '4s'")
                # No parameters: psycopg sends the text as is, several
                # statements included, and leaves % alone.
                conn.execute(text.encode())
                conn.execute(RECORD, [migration.version, migration.name, [text]])
            return
        except errors.SerializationFailure:
            if attempt == RETRIES:
                raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dsn", default=os.environ.get("MIGRATE_DSN"))
    parser.add_argument("--dir", type=Path, default=Path("supabase/migrations"))
    parser.add_argument("--storage", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if not args.dsn:
        parser.error("--dsn (or MIGRATE_DSN) is required")

    with psycopg.connect(args.dsn, autocommit=True) as conn:
        ensure_history(conn)
        todo = pending(conn, args.dir)
        # A migration's RAISE NOTICE reaches the deploy log (psycopg drops
        # notices with no handler), such as discount-plan's count of the
        # discount names it drops.
        conn.add_notice_handler(lambda d: print(f"{d.severity}: {d.message_primary}"))
        for migration in todo:
            if args.dry_run:
                print(f"would apply {migration.path.name}")
                continue
            try:
                apply(conn, migration)
            except psycopg.Error as e:
                print(f"FAILED {migration.path.name}: {e}")
                return 1
            print(f"applied {migration.path.name}")
        if args.storage and not args.dry_run:
            try:
                with conn.transaction():
                    conn.execute(args.storage.read_text().encode())
            except psycopg.Error as e:
                print(f"FAILED {args.storage.name}: {e}")
                return 1
            print(f"applied {args.storage.name} (storage setup)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
