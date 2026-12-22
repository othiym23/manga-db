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
       migrate.py --dsn DSN [--dir supabase/migrations] --check

--storage FILE runs an idempotent SQL file (supabase/storage/setup.sql) after
the migrations, every time, in one transaction, without recording it.
The DSN may also come from the MIGRATE_DSN environment variable.

--check is read-only (unified-app D20; run by deploy:migrated before every
deploy:sync): one READ ONLY transaction, no history table created. It prints
`unapplied <file>` for each file not recorded (every file when there is no
history table yet) and exits 1 if any, else `all migrations applied` and 0.
With DEPLOY_FIRST_INSTALL=1 it warns and exits 0 without connecting: the
first install's sync comes before the database exists (README step 2).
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


def migrations(directory: Path) -> list[Migration]:
    """Every migration file, sorted by file name (never listing order)."""
    found = []
    for path in sorted(directory.iterdir(), key=lambda p: p.name):
        match = FILE_NAME.match(path.name)
        if match and path.is_file():
            found.append(Migration(match[1], match[2], path))
    return found


def pending(conn: psycopg.Connection, directory: Path) -> list[Migration]:
    """Files not yet recorded, sorted by file name (never listing order)."""
    done = {
        row[0]
        for row in conn.execute(
            "SELECT version FROM supabase_migrations.schema_migrations"
        )
    }
    return [m for m in migrations(directory) if m.version not in done]


def check(conn: psycopg.Connection, directory: Path) -> int:
    """Print the unapplied files; 1 if any. Never writes (D20)."""
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        has_history = conn.execute(
            "SELECT to_regclass('supabase_migrations.schema_migrations') IS NOT NULL"
        ).fetchone()[0]
        todo = pending(conn, directory) if has_history else migrations(directory)
    for migration in todo:
        print(f"unapplied {migration.path.name}")
    if todo:
        print("apply them first: deploy:migrate (deploy/README.md)", file=sys.stderr)
        return 1
    print("all migrations applied")
    return 0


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
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.check and (args.dry_run or args.storage):
        parser.error("--check takes no --dry-run or --storage")
    if args.check and os.environ.get("DEPLOY_FIRST_INSTALL") == "1":
        print(
            "warning: DEPLOY_FIRST_INSTALL=1: migrations not checked (first install only)"
        )
        return 0
    if not args.dsn:
        parser.error("--dsn (or MIGRATE_DSN) is required")

    if args.check:
        try:
            with psycopg.connect(args.dsn, autocommit=True) as conn:
                return check(conn, args.dir)
        except psycopg.OperationalError as e:
            print(f"cannot check migrations ({e}); is deploy:tunnel running?")
            return 2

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
