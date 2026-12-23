"""The Airtable source: the only module that uses pyairtable."""

from collections.abc import Sequence
from typing import Any, NamedTuple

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


class BaseTable(NamedTuple):
    """A table of the base, as its metadata reply names it."""

    id: str
    name: str
    primary_field: str


class MetaShapeError(Exception):
    """The metadata API's reply is not the shape this client knows."""


def tables_from_meta(reply: dict[str, Any]) -> list[BaseTable]:
    """The base's tables from a reply of Airtable's metadata API
    (GET /v0/meta/bases/{baseId}/tables).

    The reply's shape comes from Airtable's documentation, not yet from a live
    reply (design D2; plan Task 2 Step 7 captures one), so anything this client
    doesn't recognise is refused rather than guessed at: a missing or mistyped
    key, a primary field that isn't among the table's fields, or an `offset`
    (the documented reply isn't paged, so a page would silently drop tables).
    Unknown keys are ignored."""
    if not isinstance(reply, dict):
        raise MetaShapeError("the reply is not an object")
    if "offset" in reply:
        raise MetaShapeError("the reply has an offset: a paged table list")
    tables = reply.get("tables")
    if not isinstance(tables, list):
        raise MetaShapeError("tables is not a list")
    out: list[BaseTable] = []
    for i, table in enumerate(tables):
        if not isinstance(table, dict):
            raise MetaShapeError(f"table {i} is not an object")
        for key in ("id", "name", "primaryFieldId"):
            if not isinstance(table.get(key), str):
                raise MetaShapeError(f"table {i} has no string {key}")
        fields = table.get("fields")
        if not isinstance(fields, list):
            raise MetaShapeError(f"table {table['name']}: fields is not a list")
        primary = [
            f
            for f in fields
            if isinstance(f, dict) and f.get("id") == table["primaryFieldId"]
        ]
        if len(primary) != 1 or not isinstance(primary[0].get("name"), str):
            raise MetaShapeError(
                f"table {table['name']}: its primary field is not among its fields"
            )
        out.append(BaseTable(table["id"], table["name"], primary[0]["name"]))
    return out


def base_tables(api: pyairtable.Api, base_id: str) -> list[BaseTable]:
    """The base's tables, one read-only metadata request. HTTP errors
    propagate; a reply of an unknown shape raises MetaShapeError."""
    return tables_from_meta(api.get(api.base(base_id).urls.tables))


def fetch_titles(
    api: pyairtable.Api, base_id: str, tables: Sequence[BaseTable]
) -> dict[str, list[dict[str, Any]]]:
    """Fetch each table's records with only their primary field, keyed by table
    name, trimmed and sorted by record id as `fetch` does: enough to account
    for a table nobody loads (design D2)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for t in tables:
        records = api.table(base_id, t.id).all(fields=[t.primary_field])
        out[t.name] = sorted((_trimmed(r) for r in records), key=lambda r: r["id"])
    return out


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
