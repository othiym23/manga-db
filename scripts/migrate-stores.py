"""
Migrate stores from Airtable to Postgres.

First migration script — intentionally simple to establish the pattern.
Reads from Airtable, transforms field names and enum values, inserts into
the Postgres stores table, and writes an Airtable-to-Postgres ID map for
use when migrating purchases later.

Usage:
    uv run python scripts/migrate-stores.py

Requires:
    AIRTABLE_PAT and BASE_ID in .env (same as airtable-schema-export.py)
    A running Postgres instance (defaults to localhost:5432, user postgres,
    password test — the throwaway container from CLAUDE.md DDL validation)
"""

import json
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from pyairtable import Api

load_dotenv()

# --- Configuration ---

AIRTABLE_PAT = os.environ["AIRTABLE_PAT"]
BASE_ID = os.environ["BASE_ID"]
STORES_TABLE = "stores"

PG_HOST = os.environ.get("PGHOST", "localhost")
PG_PORT = os.environ.get("PGPORT", "5432")
PG_DBNAME = os.environ.get("PGDATABASE", "postgres")
PG_USER = os.environ.get("PGUSER", "postgres")
PG_PASSWORD = os.environ.get("PGPASSWORD", "test")

ID_MAP_DIR = Path("data/id-maps")

# Airtable country select values → Postgres territory enum values
COUNTRY_MAP = {
    "USA": "us",
    "日本": "jp",
}


def fetch_stores():
    """Fetch all records from the Airtable stores table."""
    api = Api(AIRTABLE_PAT)
    table = api.table(BASE_ID, STORES_TABLE)
    return table.all()


def transform_record(record):
    """Map an Airtable stores record to Postgres stores columns."""
    fields = record["fields"]
    return {
        "title": fields.get("name"),
        "homepage_url": fields.get("URL"),
        "country": COUNTRY_MAP.get(fields.get("country"), "jp"),
        "notes": fields.get("Notes"),
    }


def load_stores(records):
    """Insert transformed records into Postgres and return the ID map."""
    conninfo = (
        f"host={PG_HOST} port={PG_PORT} dbname={PG_DBNAME} "
        f"user={PG_USER} password={PG_PASSWORD}"
    )
    id_map = {}

    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            for record in records:
                row = transform_record(record)
                if not row["title"]:
                    print(f"  skipping {record['id']}: no name", file=sys.stderr)
                    continue

                cur.execute(
                    """
                    INSERT INTO stores (title, homepage_url, country, notes)
                    VALUES (%(title)s, %(homepage_url)s, %(country)s, %(notes)s)
                    RETURNING id
                    """,
                    row,
                )
                pg_id = cur.fetchone()[0]
                id_map[record["id"]] = pg_id

        conn.commit()

    return id_map


def save_id_map(id_map):
    """Write the Airtable rec ID → Postgres serial ID mapping to JSON."""
    ID_MAP_DIR.mkdir(parents=True, exist_ok=True)
    path = ID_MAP_DIR / "stores.json"
    with open(path, "w") as f:
        json.dump(id_map, f, indent=2)
    print(f"ID map written to {path}")


def main():
    print("Fetching stores from Airtable...")
    records = fetch_stores()
    print(f"  {len(records)} records fetched")

    print("Loading into Postgres...")
    id_map = load_stores(records)
    print(f"  {len(id_map)} records inserted")

    save_id_map(id_map)

    skipped = len(records) - len(id_map)
    if skipped:
        print(f"  {skipped} records skipped (no name)")

    print("Done.")


if __name__ == "__main__":
    main()
