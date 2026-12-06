"""
Migrate stores from Airtable (table 販売店) to Postgres (table 小売店).

Reads from Airtable, transforms field names and enum values, upserts into
小売店 on its natural key (title, store_location), and writes an
Airtable-to-Postgres ID map for use when migrating purchases later. The write
is one transaction, retried on SQLSTATE 40001 because writing roles default to
SERIALIZABLE (ADR-007).

Usage:
    uv run python scripts/migrate-stores.py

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

# Airtable table id (stable across renames; the table is named 販売店).
STORES_TABLE = "tblQ6uorLlkH1VlaT"

ID_MAP_DIR = Path("data/id-maps")
MAX_ATTEMPTS = 4

# Airtable country select values → Postgres territory enum values
COUNTRY_MAP = {
    "USA": "us",
    "日本": "jp",
}

INSERT_STORE_SQL = """
    INSERT INTO 小売店 (title, store_location, homepage_url, country, notes)
    VALUES (%(title)s, %(store_location)s, %(homepage_url)s,
            %(country)s, %(notes)s)
    ON CONFLICT ON CONSTRAINT 小売店_natural_key DO UPDATE SET
        homepage_url = EXCLUDED.homepage_url,
        country = EXCLUDED.country,
        notes = EXCLUDED.notes
    RETURNING id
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


def fetch_stores() -> list[dict[str, Any]]:
    """Fetch all records from the Airtable 販売店 table."""
    api = Api(os.environ["AIRTABLE_PAT"])
    return api.table(os.environ["BASE_ID"], STORES_TABLE).all()


def transform_record(record: dict[str, Any]) -> dict[str, Any] | None:
    """Map an Airtable 販売店 record to Postgres 小売店 columns.

    Returns None when name is blank (title is NOT NULL); the loader skips such
    records with a warning. A blank country takes the column default 'jp'; an
    unmapped non-blank country raises ValueError. Airtable has no branch
    field, so store_location is NULL.
    """
    fields = record["fields"]
    title = (fields.get("name") or "").strip()
    if not title:
        return None

    airtable_country = fields.get("country")
    if airtable_country is None:
        country = "jp"
    elif airtable_country in COUNTRY_MAP:
        country = COUNTRY_MAP[airtable_country]
    else:
        raise ValueError(f"unmapped country {airtable_country!r} on {record['id']}")

    return {
        "title": title,
        "store_location": None,
        "homepage_url": fields.get("URL"),
        "country": country,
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
            skips.append((record["id"], "no name"))
            print(f"  skipping {record['id']}: no name", file=sys.stderr)
            continue
        cur.execute(INSERT_STORE_SQL, row)
        pg_id = cur.fetchone()[0]
        if pg_id in owner and owner[pg_id] != record["id"]:
            key = row["title"]
            merges.append((owner[pg_id], record["id"], key))
            print(
                f"  warning: {record['id']} merged into {owner[pg_id]} "
                f"(same key {key!r}); the later record overwrote the earlier",
                file=sys.stderr,
            )
        owner.setdefault(pg_id, record["id"])
        id_map[record["id"]] = pg_id
    return LoadResult(id_map, skips, merges)


def load_stores(records: list[dict[str, Any]]) -> LoadResult:
    """One serializable transaction (retried on 40001) around the upsert."""

    def work() -> LoadResult:
        with psycopg.connect(conninfo()) as conn, conn.cursor() as cur:
            return upsert_records(cur, records)

    return retry_serializable(work)


def save_id_map(id_map: dict[str, int]) -> None:
    """Write the Airtable rec ID → Postgres serial ID mapping to JSON."""
    ID_MAP_DIR.mkdir(parents=True, exist_ok=True)
    path = ID_MAP_DIR / "stores.json"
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
    print("Fetching stores from Airtable...")
    records = fetch_stores()
    print(f"  {len(records)} records fetched")

    print("Loading into Postgres...")
    result = load_stores(records)
    print(f"  {len(result.id_map)} records upserted")

    save_id_map(result.id_map)
    status = finish(result, args.allow_skips)
    print("Done.")
    return status


if __name__ == "__main__":
    sys.exit(main())
