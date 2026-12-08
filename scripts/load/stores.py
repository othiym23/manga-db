"""Step stores: Airtable 販売店 (source name `stores`, ruling R2) -> 小売店.

Natural key (title, store_location); Airtable has no branch field, so
store_location is NULL. Same-name records are twins: the first keeps its
values and the later is reported MERGED.
"""

from typing import Any

import psycopg

import config
import ledger
import report as report_mod
from ledger import Desired
from report import Kind, Report

SOURCE = "stores"
TARGET = "小売店"


def _values(record: dict[str, Any]) -> dict[str, Any] | None:
    fields = record["fields"]
    title = (fields.get("name") or "").strip()
    if not title:
        return None
    airtable_country = fields.get("country")
    if airtable_country is None:
        country = "jp"  # the column default
    elif airtable_country in config.COUNTRY_MAP:
        country = config.COUNTRY_MAP[airtable_country]
    else:
        raise ValueError(f"unmapped country {airtable_country!r}")
    return {
        "title": title,
        "store_location": None,
        "homepage_url": fields.get("URL"),
        "country": country,
        "notes": fields.get("Notes"),
    }


def plan(records: list[dict[str, Any]], report: Report) -> list[Desired]:
    desired: list[Desired] = []
    first: dict[str, tuple[str, dict[str, Any]]] = {}
    for record in sorted(records, key=lambda r: r["id"]):
        try:
            values = _values(record)
        except ValueError as err:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, str(err))
            continue
        if values is None:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, "no name")
            continue
        title = values["title"]
        if title in first:
            owner, values = first[title]
            report.add(
                Kind.MERGED,
                SOURCE,
                record["id"],
                TARGET,
                f"same name {title!r} as {owner}; the row keeps {owner}'s values",
            )
        else:
            first[title] = (record["id"], values)
        natural = {"title": title, "store_location": None}
        desired.append(Desired(SOURCE, record["id"], TARGET, "", natural, values))
    return desired


def load(
    conn: psycopg.Connection, records: list[dict[str, Any]], report: Report
) -> dict[str, int]:
    """Write stores; returns record id -> 小売店.id."""
    ledger.apply(conn, plan(records, report), report)
    ledger.report_gone(conn, SOURCE, {r["id"] for r in records}, report)
    return {
        record: key["id"]
        for record, key in ledger.target_keys(conn, SOURCE, TARGET).items()
    }


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: report_mod.Report,
) -> None:
    load(conn, all_records[SOURCE], report)
