"""The Airtable source: the only module that uses pyairtable."""

from collections.abc import Sequence
from typing import Any

import pyairtable

import config


def _trimmed(record: dict[str, Any]) -> dict[str, Any]:
    """The record with every text field stripped; a field that strips to empty
    is dropped, so it reads as missing. Lists and other values are untouched."""
    fields: dict[str, Any] = {}
    for name, value in record.get("fields", {}).items():
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        fields[name] = value
    return {**record, "fields": fields}


def fetch(
    api: pyairtable.Api, base_id: str, tables: Sequence[str]
) -> dict[str, list[dict[str, Any]]]:
    """Fetch every record of each named source table, sorted by record id
    (Airtable's own order is not trusted). Text fields are trimmed: white space
    at either end is significant in no Airtable data (owner, 2026-12-11)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for name in tables:
        records = api.table(base_id, config.AIRTABLE_TABLES[name]).all()
        out[name] = sorted((_trimmed(r) for r in records), key=lambda r: r["id"])
    return out
