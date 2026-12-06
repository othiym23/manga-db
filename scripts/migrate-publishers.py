"""
Migrate publishers from Airtable (table 出版社) to Postgres (table 出版社).

Two-pass migration:
  1. Insert all publishers (scalar fields only)
  2. Resolve "parent company" self-referential links into publisher_relationships

Re-runnable: pass 1 upserts on the natural key (出版社_native_name_key) and
pass 2 skips existing pairs. Each pass is one transaction, retried on
SQLSTATE 40001 because writing roles default to SERIALIZABLE (ADR-007).

Usage:
    uv run python scripts/migrate-publishers.py

Requires:
    AIRTABLE_PAT and BASE_ID in .env (loaded in main(), never at import)
    A running Postgres with supabase/migrations applied: the deployed database
    or a local supabase/postgres container (as `mise run db:test` builds; it
    removes its own). Connection from PGHOST/PGPORT etc., defaulting to
    localhost:5432, user postgres, password test
"""

import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import psycopg
from dotenv import load_dotenv
from pyairtable import Api

# --- Configuration ---

# Airtable table id (stable across renames; the table is named 出版社).
PUBLISHERS_TABLE = "tblcutLTtqrybBlGz"

ID_MAP_DIR = Path("data/id-maps")
MAX_ATTEMPTS = 4

# Airtable Country select values -> Postgres territory enum values
COUNTRY_MAP = {
    "日本": "jp",
    "USA": "us",
    "France": "fr",
    "Canada": "ca",
    "UK": "uk",
}

INSERT_PUBLISHER_SQL = """
    INSERT INTO 出版社
        (native_name, english_name, country, homepage_url, notes)
    VALUES
        (%(native_name)s, %(english_name)s, %(country)s,
         %(homepage_url)s, %(notes)s)
    ON CONFLICT ON CONSTRAINT 出版社_native_name_key DO UPDATE SET
        english_name = EXCLUDED.english_name,
        country = EXCLUDED.country,
        homepage_url = EXCLUDED.homepage_url,
        notes = EXCLUDED.notes
    RETURNING id
"""

INSERT_RELATIONSHIP_SQL = """
    INSERT INTO publisher_relationships
        (出版社_id, related_出版社_id, relationship)
    VALUES (%(child)s, %(parent)s, %(rel)s)
    ON CONFLICT DO NOTHING
"""


def conninfo() -> str:
    return (
        f"host={os.environ.get('PGHOST', 'localhost')} "
        f"port={os.environ.get('PGPORT', '5432')} "
        f"dbname={os.environ.get('PGDATABASE', 'postgres')} "
        f"user={os.environ.get('PGUSER', 'postgres')} "
        f"password={os.environ.get('PGPASSWORD', 'test')}"
    )


def retry_serializable[T](work: Callable[[], T]) -> T:
    """Run work (one whole transaction), retrying on SQLSTATE 40001."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return work()
        except psycopg.errors.SerializationFailure:
            if attempt == MAX_ATTEMPTS:
                raise
            print(f"  serialization failure, retry {attempt}", file=sys.stderr)
    raise AssertionError("unreachable")


def fetch_publishers() -> list[dict[str, Any]]:
    """Fetch all records from the Airtable 出版社 table."""
    api = Api(os.environ["AIRTABLE_PAT"])
    return api.table(os.environ["BASE_ID"], PUBLISHERS_TABLE).all()


def transform_record(record: dict[str, Any]) -> dict[str, Any] | None:
    """Map an Airtable 出版社 record to Postgres 出版社 columns.

    Returns None when 会社名 is blank (native_name is NOT NULL and part of the
    natural key); the loader skips such records with a warning. An unmapped
    non-blank Country raises ValueError rather than guessing a territory.
    """
    fields = record["fields"]
    native_name = (fields.get("会社名") or "").strip()
    if not native_name:
        return None

    airtable_country = fields.get("Country")
    if airtable_country is None:
        country = "jp"  # the column default
    elif airtable_country in COUNTRY_MAP:
        country = COUNTRY_MAP[airtable_country]
    else:
        raise ValueError(f"unmapped Country {airtable_country!r} on {record['id']}")

    return {
        "native_name": native_name,
        # english_name is NOT NULL: fall back to the native name
        "english_name": fields.get("English name") or native_name,
        "country": country,
        "homepage_url": fields.get("web home"),
        "notes": fields.get("Notes"),
    }


class LoadResult(NamedTuple):
    id_map: dict[str, int]
    skips: list[tuple[str, str]]  # (Airtable id, reason)
    merges: list[tuple[str, str, str]]  # (first id, later id, shared key)


def upsert_records(cur: Any, records: list[dict[str, Any]]) -> LoadResult:
    """Upsert records through cur; collect skips and silent merges.

    Two Airtable records sharing a natural key upsert into one row (the later
    overwrites the earlier), so both ids map to one Postgres id: report it.
    """
    id_map: dict[str, int] = {}
    owner: dict[int, str] = {}  # Postgres id -> first Airtable id
    skips: list[tuple[str, str]] = []
    merges: list[tuple[str, str, str]] = []
    for record in records:
        try:
            row = transform_record(record)
        except ValueError as err:
            skips.append((record["id"], str(err)))
            print(f"  skipping {record['id']}: {err}", file=sys.stderr)
            continue
        if row is None:
            skips.append((record["id"], "no 会社名"))
            print(f"  skipping {record['id']}: no 会社名", file=sys.stderr)
            continue
        cur.execute(INSERT_PUBLISHER_SQL, row)
        pg_id = cur.fetchone()[0]
        if pg_id in owner and owner[pg_id] != record["id"]:
            key = row["native_name"]
            merges.append((owner[pg_id], record["id"], key))
            print(
                f"  warning: {record['id']} merged into {owner[pg_id]} "
                f"(same key {key!r}); the later record overwrote the earlier",
                file=sys.stderr,
            )
        owner.setdefault(pg_id, record["id"])
        id_map[record["id"]] = pg_id
    return LoadResult(id_map, skips, merges)


def load_publishers(records: list[dict[str, Any]]) -> LoadResult:
    """One serializable transaction (retried on 40001) around the upsert."""

    def work() -> LoadResult:
        with psycopg.connect(conninfo()) as conn, conn.cursor() as cur:
            return upsert_records(cur, records)

    return retry_serializable(work)


def load_relationships(records: list[dict[str, Any]], id_map: dict[str, int]) -> int:
    """Pass 2: Resolve 'parent company' links into publisher_relationships."""

    def work() -> int:
        count = 0
        with psycopg.connect(conninfo()) as conn, conn.cursor() as cur:
            for record in records:
                rec_id = record["id"]
                if rec_id not in id_map:
                    continue
                for parent_rec_id in record["fields"].get("parent company", []):
                    if parent_rec_id not in id_map:
                        print(
                            f"  warning: parent {parent_rec_id} not found "
                            f"for {record['fields'].get('会社名')}",
                            file=sys.stderr,
                        )
                        continue
                    if id_map[parent_rec_id] == id_map[rec_id]:
                        continue  # CHECK forbids a self-relationship
                    cur.execute(
                        INSERT_RELATIONSHIP_SQL,
                        {
                            "child": id_map[rec_id],
                            "parent": id_map[parent_rec_id],
                            "rel": "is owned by",
                        },
                    )
                    count += cur.rowcount
        return count

    return retry_serializable(work)


def save_id_map(id_map: dict[str, int]) -> None:
    """Write the Airtable rec ID -> Postgres serial ID mapping to JSON."""
    ID_MAP_DIR.mkdir(parents=True, exist_ok=True)
    path = ID_MAP_DIR / "publishers.json"
    with open(path, "w") as f:
        json.dump(id_map, f, indent=2)
    print(f"ID map written to {path}")


def finish(result: LoadResult, allow_skips: bool) -> int:
    """Print the skipped/merged summary; return the process exit status."""
    for rec_id, reason in result.skips:
        print(f"  SKIPPED {rec_id}: {reason}", file=sys.stderr)
    for first, later, key in result.merges:
        print(f"  MERGED {later} into {first} (key {key!r})", file=sys.stderr)
    if (result.skips or result.merges) and not allow_skips:
        print(
            "Some records were skipped or merged; later loaders that link to "
            "them will fail. Fix the source data or pass --allow-skips.",
            file=sys.stderr,
        )
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument(
        "--allow-skips",
        action="store_true",
        help="exit 0 even if records were skipped or merged",
    )
    args = parser.parse_args(argv)
    load_dotenv()
    print("Fetching publishers from Airtable...")
    records = fetch_publishers()
    print(f"  {len(records)} records fetched")

    print("Pass 1: Loading publishers into Postgres...")
    result = load_publishers(records)
    print(f"  {len(result.id_map)} publishers upserted")

    print("Pass 2: Resolving parent company relationships...")
    rel_count = load_relationships(records, result.id_map)
    print(f"  {rel_count} relationships inserted")

    save_id_map(result.id_map)
    status = finish(result, args.allow_skips)
    print("Done.")
    return status


if __name__ == "__main__":
    sys.exit(main())
