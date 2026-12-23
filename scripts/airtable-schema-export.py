"""
Airtable Schema Export
======================
Exports your base's full schema (tables, fields, types, linked table
references) to a JSON file you can share for migration planning.

Prerequisites:
    pip install requests

Usage:
    1. Set the two variables below
    2. Run: python airtable_schema_export.py [--raw PATH]
    3. Output: airtable_schema.json in the current directory; with --raw, the
       metadata API's reply is also written to PATH exactly as received (the
       read-only capture behind tests/load/fixtures/airtable_meta_tables.json)

Finding your credentials:
    - Personal Access Token: https://airtable.com/create/tokens
      (create one with schema.bases:read scope for your base)
    - Base ID: open your base in a browser, it's the "app..." string
      in the URL: https://airtable.com/appXXXXXXXXXXXXXX/...
"""

import argparse
import requests
import json
import sys
import os
from dotenv import load_dotenv

load_dotenv()

AIRTABLE_PAT = os.environ["AIRTABLE_PAT"]  # your personal access token
BASE_ID = os.environ["BASE_ID"]  # your base ID

OUTPUT_FILE = "airtable_schema.json"


def export_schema(raw_path=None):
    url = f"https://api.airtable.com/v0/meta/bases/{BASE_ID}/tables"
    headers = {"Authorization": f"Bearer {AIRTABLE_PAT}"}

    resp = requests.get(url, headers=headers)
    if resp.status_code != 200:
        print(f"Error {resp.status_code}: {resp.text}", file=sys.stderr)
        sys.exit(1)

    raw = resp.json()
    if raw_path:
        with open(raw_path, "w", encoding="utf-8") as fp:
            json.dump(raw, fp, ensure_ascii=False, indent=2)
            fp.write("\n")
        print(f"Wrote the reply as received to {raw_path}")
    tables = []

    for t in raw.get("tables", []):
        fields = []
        for f in t.get("fields", []):
            field_info = {
                "id": f.get("id"),
                "name": f.get("name"),
                "type": f.get("type"),
            }
            # Capture options — this is where linked table IDs,
            # select choices, formula expressions, etc. live
            if "options" in f:
                field_info["options"] = f["options"]

            # Capture description if present
            if "description" in f:
                field_info["description"] = f["description"]

            fields.append(field_info)

        tables.append(
            {
                "id": t.get("id"),
                "name": t.get("name"),
                "description": t.get("description"),
                "primaryFieldId": t.get("primaryFieldId"),
                "fields": fields,
            }
        )

    output = {
        "baseId": BASE_ID,
        "tableCount": len(tables),
        "tables": tables,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as fp:
        json.dump(output, fp, ensure_ascii=False, indent=2)

    # Also print a human-readable summary to stdout
    print(f"Exported {len(tables)} tables to {OUTPUT_FILE}\n")
    for t in tables:
        link_fields = [f for f in t["fields"] if f["type"] == "multipleRecordLinks"]
        attach_fields = [f for f in t["fields"] if f["type"] == "multipleAttachments"]
        print(f"  {t['name']}")
        print(f"    {len(t['fields'])} fields", end="")
        if link_fields:
            print(f", {len(link_fields)} links", end="")
        if attach_fields:
            print(f", {len(attach_fields)} attachment fields", end="")
        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export the base's schema.")
    parser.add_argument(
        "--raw",
        metavar="PATH",
        help="also write the metadata API's reply, as received, to PATH",
    )
    export_schema(parser.parse_args().raw)
