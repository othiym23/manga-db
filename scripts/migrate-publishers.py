"""
Migrate publishers from Airtable to Postgres.

Two-pass migration:
  1. Insert all publishers (scalar fields only)
  2. Resolve "parent company" self-referential links into publisher_relationships

Usage:
    uv run python scripts/migrate-publishers.py

Requires:
    AIRTABLE_PAT and BASE_ID in .env
    A running Postgres instance (defaults to throwaway container)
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
PUBLISHERS_TABLE = "publishers"

PG_HOST = os.environ.get("PGHOST", "localhost")
PG_PORT = os.environ.get("PGPORT", "5432")
PG_DBNAME = os.environ.get("PGDATABASE", "postgres")
PG_USER = os.environ.get("PGUSER", "postgres")
PG_PASSWORD = os.environ.get("PGPASSWORD", "test")

ID_MAP_DIR = Path("data/id-maps")

COUNTRY_MAP = {
    "日本": "jp",
    "USA": "us",
    "France": "fr",
    "Canada": "ca",
}


def fetch_publishers():
    """Fetch all records from the Airtable publishers table."""
    api = Api(AIRTABLE_PAT)
    table = api.table(BASE_ID, PUBLISHERS_TABLE)
    return table.all()


def transform_record(record):
    """Map an Airtable publisher record to Postgres publishers columns."""
    fields = record["fields"]
    native_name = fields.get("会社名")
    english_name = fields.get("English name")

    if not native_name:
        return None

    return {
        "native_name": native_name,
        # fall back to native name if no English name provided
        "english_name": english_name or native_name,
        "country": COUNTRY_MAP.get(fields.get("Country"), "jp"),
        "homepage_url": fields.get("web home"),
        "notes": fields.get("Notes"),
    }


def load_publishers(records):
    """Pass 1: Insert publishers, return ID map."""
    conninfo = (
        f"host={PG_HOST} port={PG_PORT} dbname={PG_DBNAME} "
        f"user={PG_USER} password={PG_PASSWORD}"
    )
    id_map = {}

    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            for record in records:
                row = transform_record(record)
                if row is None:
                    print(f"  skipping {record['id']}: no 会社名", file=sys.stderr)
                    continue

                cur.execute(
                    """
                    INSERT INTO publishers
                        (native_name, english_name, country, homepage_url, notes)
                    VALUES
                        (%(native_name)s, %(english_name)s, %(country)s,
                         %(homepage_url)s, %(notes)s)
                    RETURNING id
                    """,
                    row,
                )
                pg_id = cur.fetchone()[0]
                id_map[record["id"]] = pg_id

        conn.commit()

    return id_map


def load_relationships(records, id_map):
    """Pass 2: Resolve 'parent company' links into publisher_relationships."""
    conninfo = (
        f"host={PG_HOST} port={PG_PORT} dbname={PG_DBNAME} "
        f"user={PG_USER} password={PG_PASSWORD}"
    )
    count = 0

    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            for record in records:
                rec_id = record["id"]
                if rec_id not in id_map:
                    continue

                parent_ids = record["fields"].get("parent company", [])
                for parent_rec_id in parent_ids:
                    if parent_rec_id not in id_map:
                        print(
                            f"  warning: parent {parent_rec_id} not found "
                            f"for {record['fields'].get('会社名')}",
                            file=sys.stderr,
                        )
                        continue

                    cur.execute(
                        """
                        INSERT INTO publisher_relationships
                            (publisher_id, related_publisher_id, relationship)
                        VALUES (%(child)s, %(parent)s, %(rel)s)
                        ON CONFLICT DO NOTHING
                        """,
                        {
                            "child": id_map[rec_id],
                            "parent": id_map[parent_rec_id],
                            "rel": "is owned by",
                        },
                    )
                    count += 1

        conn.commit()

    return count


def save_id_map(id_map):
    """Write the Airtable rec ID -> Postgres serial ID mapping to JSON."""
    ID_MAP_DIR.mkdir(parents=True, exist_ok=True)
    path = ID_MAP_DIR / "publishers.json"
    with open(path, "w") as f:
        json.dump(id_map, f, indent=2)
    print(f"ID map written to {path}")


def main():
    print("Fetching publishers from Airtable...")
    records = fetch_publishers()
    print(f"  {len(records)} records fetched")

    print("Pass 1: Loading publishers into Postgres...")
    id_map = load_publishers(records)
    print(f"  {len(id_map)} publishers inserted")

    skipped = len(records) - len(id_map)
    if skipped:
        print(f"  {skipped} records skipped")

    print("Pass 2: Resolving parent company relationships...")
    rel_count = load_relationships(records, id_map)
    print(f"  {rel_count} relationships inserted")

    save_id_map(id_map)
    print("Done.")


if __name__ == "__main__":
    main()
