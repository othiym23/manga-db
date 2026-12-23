"""Step 出版社: Airtable 出版社 -> 出版社 and publisher_relationships.

Natural key native_name (出版社_native_name_key). Two records with the same 会社名
are twins: both tie to one row, the first keeps its values, the later is
reported FOLDED. A blank 会社名 or an unmapped Country is SKIPPED.
"""

from typing import Any

import psycopg

import config
import ledger
import report as report_mod
from ledger import Desired
from report import Kind, Report

SOURCE = "出版社"
TARGET = "出版社"
RELATIONSHIPS = "publisher_relationships"
DEFAULT_RELATIONSHIP = "is owned by"


def _values(record: dict[str, Any]) -> dict[str, Any] | None:
    """出版社 columns of a record; None if blank; ValueError on a bad Country."""
    fields = record["fields"]
    native_name = (fields.get("会社名") or "").strip()
    if not native_name:
        return None
    airtable_country = fields.get("Country")
    if airtable_country is None:
        country = "jp"  # the column default
    elif airtable_country in config.COUNTRY_MAP:
        country = config.COUNTRY_MAP[airtable_country]
    else:
        raise ValueError(f"unmapped Country {airtable_country!r}")
    return {
        "native_name": native_name,
        # english_name is NOT NULL: fall back to the native name
        "english_name": fields.get("English name") or native_name,
        "country": country,
        "homepage_url": fields.get("web home"),
        "notes": fields.get("Notes"),
    }


def plan(records: list[dict[str, Any]], report: Report) -> list[Desired]:
    desired: list[Desired] = []
    first: dict[str, tuple[str, dict[str, Any]]] = {}  # native_name -> (rec, values)
    for record in sorted(records, key=lambda r: r["id"]):
        try:
            values = _values(record)
        except ValueError as err:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, str(err))
            continue
        if values is None:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, "no 会社名")
            continue
        key = values["native_name"]
        if key in first:
            owner, values = first[key]
            report.add(
                Kind.FOLDED,
                SOURCE,
                record["id"],
                TARGET,
                f"same 会社名 {key!r} as {owner}; the row keeps {owner}'s values",
                candidates=owner,
            )
        else:
            first[key] = (record["id"], values)
        desired.append(
            Desired(SOURCE, record["id"], TARGET, "", {"native_name": key}, values)
        )
    return desired


def plan_relationships(
    records: list[dict[str, Any]], ids: dict[str, int], report: Report
) -> list[Desired]:
    """One 'is owned by' edge per parent company link; part is the parent's id."""
    desired: list[Desired] = []
    for record in sorted(records, key=lambda r: r["id"]):
        child = ids.get(record["id"])
        if child is None:
            continue  # skipped or deleted: already reported
        for parent_rec in record["fields"].get("parent company", []):
            parent = ids.get(parent_rec)
            if parent is None:
                report.add(
                    Kind.UNRESOLVED,
                    SOURCE,
                    record["id"],
                    RELATIONSHIPS,
                    f"parent company {parent_rec} was not loaded",
                )
                continue
            if parent == child:
                continue  # CHECK forbids a self-relationship (merged twins)
            natural = {"出版社_id": child, "関連先_出版社_id": parent}
            desired.append(
                Desired(
                    SOURCE,
                    record["id"],
                    RELATIONSHIPS,
                    parent_rec,
                    natural,
                    natural | {"relationship": DEFAULT_RELATIONSHIP},
                )
            )
    return desired


def load(
    conn: psycopg.Connection, records: list[dict[str, Any]], report: Report
) -> dict[str, int]:
    """Write publishers, then their relationships; returns record id -> 出版社.id."""
    desired = plan(records, report)
    ledger.apply(conn, desired, report)
    current = {d.source_record for d in desired}
    # Only this run's non-skipped records resolve: a record that is gone or
    # skipped (blank 会社名) must not stay a valid parent through the ledger.
    ids = {
        record: key["id"]
        for record, key in ledger.target_keys(conn, SOURCE, TARGET).items()
        if record in current
    }
    relationships = plan_relationships(records, ids, report)
    # An edge removed in Airtable while both 出版社 still load is deleted and
    # reported (D8, #61); one whose parent was skipped stays, UNRESOLVED.
    ledger.withdraw(
        conn,
        SOURCE,
        RELATIONSHIPS,
        lambda record, part: record in ids and part in ids,
        {(d.source_record, d.part) for d in relationships},
        report,
    )
    ledger.apply(conn, relationships, report)
    ledger.report_gone(conn, SOURCE, {r["id"] for r in records}, report)
    return ids


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: report_mod.Report,
) -> None:
    load(conn, all_records[SOURCE], report)
