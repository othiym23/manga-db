"""Step レーベル: Airtable レーベル -> シリーズ.

Natural key (出版社_id, name). name is `imprint name`, else `spine text`. A
label whose 出版社 is missing or was not loaded this run is UNRESOLVED; one with
no name is SKIPPED; two records with the same publisher and name are twins (the
first keeps its values, the later is MERGED). レーベルロゴ is Task 11's.
"""

from typing import Any

import psycopg

import ledger
import publishers
import report as report_mod
from ledger import Desired
from report import Kind, Report

SOURCE = "レーベル"
TARGET = "シリーズ"


def _name(fields: dict[str, Any]) -> str:
    return (fields.get("imprint name") or fields.get("spine text") or "").strip()


def plan(
    records: list[dict[str, Any]], publisher_ids: dict[str, int], report: Report
) -> list[Desired]:
    desired: list[Desired] = []
    first: dict[tuple[int, str], tuple[str, dict[str, Any]]] = {}
    for record in sorted(records, key=lambda r: r["id"]):
        fields = record["fields"]
        name = _name(fields)
        if not name:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, "no name")
            continue
        links = fields.get("出版社", [])
        if len(links) != 1:
            why = (
                f"links {len(links)} 出版社: {', '.join(sorted(links))}"
                if links
                else "no 出版社"
            )
            report.add(Kind.UNRESOLVED, SOURCE, record["id"], TARGET, why)
            continue
        if links[0] not in publisher_ids:
            report.add(
                Kind.UNRESOLVED,
                SOURCE,
                record["id"],
                TARGET,
                f"出版社 {links[0]} was not loaded",
            )
            continue
        linked = links
        key = (publisher_ids[linked[0]], name)
        values = {
            "出版社_id": key[0],
            "name": name,
            "homepage_url": fields.get("web home"),
            "notes": fields.get("Notes"),
        }
        if key in first:
            owner, values = first[key]
            report.add(
                Kind.MERGED,
                SOURCE,
                record["id"],
                TARGET,
                f"same 出版社 and name {name!r} as {owner}; "
                f"the row keeps {owner}'s values",
            )
        else:
            first[key] = (record["id"], values)
        natural = {"出版社_id": key[0], "name": name}
        desired.append(Desired(SOURCE, record["id"], TARGET, "", natural, values))
    return desired


def publisher_ids(
    conn: psycopg.Connection, publisher_records: list[dict[str, Any]]
) -> dict[str, int]:
    """Airtable 出版社 record id -> 出版社.id, for records loaded in this run.

    A publisher that is skipped or gone stays in the ledger but must not
    resolve, so only the records publishers.plan would write count.
    """
    current = {d.source_record for d in publishers.plan(publisher_records, Report())}
    return {
        record: key["id"]
        for record, key in ledger.target_keys(
            conn, publishers.SOURCE, publishers.TARGET
        ).items()
        if record in current
    }


def load(
    conn: psycopg.Connection,
    records: list[dict[str, Any]],
    publisher_records: list[dict[str, Any]],
    report: Report,
) -> dict[str, int]:
    """Write series; returns record id -> シリーズ.id."""
    ids = publisher_ids(conn, publisher_records)
    ledger.apply(conn, plan(records, ids, report), report)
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
    load(conn, all_records[SOURCE], all_records[publishers.SOURCE], report)
