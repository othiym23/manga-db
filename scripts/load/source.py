"""The Airtable source: the only module that uses pyairtable."""

from collections.abc import Sequence
from typing import Any

import pyairtable

import config


def fetch(
    api: pyairtable.Api, base_id: str, tables: Sequence[str]
) -> dict[str, list[dict[str, Any]]]:
    """Fetch every record of each named source table, sorted by record id
    (Airtable's own order is not trusted)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for name in tables:
        records = api.table(base_id, config.AIRTABLE_TABLES[name]).all()
        out[name] = sorted(records, key=lambda r: r["id"])
    return out
