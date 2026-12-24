"""Step 著者: Airtable 著者 -> 個人.

Natural key and access point: the 典拠形アクセス・ポイント, which is `名前` plus a
qualifier on collision (access_points.assign). The column is sticky, so a
record keeps its access point on every re-run. A record missing 名前, ヨミ or
romaji name (all NOT NULL) is SKIPPED. The three names go through names.settle,
which writes them in NDL form (reading normalized, comma form derived from the
romaji where Airtable lacks it) or gives the reason to SKIP the record; each
historical-kana conversion and each derived split is reported (informational).
The `notes` rich text loads as Markdown, as given. The URL fields are url-typed
in Airtable and stored as given. Text is already trimmed by source.fetch.

Pen names: each record id in a 著者's `別名` links two 個人 as one
個人と個人との関連 (plan_aliases). Airtable mirrors the link into another field,
which is not read; a pair is linked once whichever record it was made from. The
row's ledger source is the smaller record id, `part` the other. A link to a
record not loaded in this run, or whose 個人 row was deleted in Postgres, is
UNRESOLVED (load returns only rows that exist).
"""

from typing import Any

import psycopg

import access_points
import ledger
import names
import report as report_mod
from ledger import Desired
from report import Kind, Report

SOURCE = "著者"
TARGET = "個人"
LINK = "個人と個人との関連"
AP = "典拠形アクセス・ポイント"
URLS = {
    "mangaupdates_url": "Baka Updates",
    "bluesky_url": "Bsky",
    "x_url": "X",
    "pixiv_url": "Pixiv",
    "booth_url": "BOOTH",
}


def _text(fields: dict[str, Any], name: str) -> str | None:
    """The trimmed text of a field, None when blank or absent. A value that
    is not text (a number, or a list from a lookup) skips the record with a
    message instead of aborting the run (issue #143)."""
    value = fields.get(name)
    if value and not isinstance(value, str):
        raise ValueError(f"{name} is not text ({type(value).__name__})")
    return (value or "").strip() or None


def _values(record: dict[str, Any]) -> tuple[dict[str, Any], names.Outcome]:
    """個人 columns except the access point, and the outcome of the name rules;
    ValueError says why the record is skipped."""
    fields = record["fields"]
    name = _text(fields, "名前")
    reading = _text(fields, "ヨミ")
    romaji = _text(fields, "romaji name")
    if name is None:
        raise ValueError("no 名前")
    if reading is None:
        raise ValueError("no ヨミ")
    if romaji is None:
        raise ValueError("no romaji name")
    outcome = names.settle(name, reading, romaji)
    if outcome.names is None:
        raise ValueError(outcome.skip)
    return {
        "優先名称": outcome.names.name,
        "優先名称の読み": outcome.names.reading,
        "優先名称_ローマ字読み形": outcome.names.romaji,
        "notes": _text(fields, "notes"),
    } | {column: fields.get(field) or None for column, field in URLS.items()}, outcome


def plan(
    records: list[dict[str, Any]],
    taken: set[str],
    report: Report,
    existing: dict[str, str] | None = None,
) -> list[Desired]:
    """taken: access points the database holds. existing: record id -> the
    access point its row already has; it is kept, and reserved against new
    records (the column is sticky, so the ledger would not move it anyway)."""
    existing = existing or {}
    values: dict[str, dict[str, Any]] = {}
    for record in sorted(records, key=lambda r: r["id"]):
        try:
            values[record["id"]], outcome = _values(record)
        except ValueError as err:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, str(err))
            continue
        for note in outcome.notes:
            report.add(Kind.KANA_CONVERTED, SOURCE, record["id"], TARGET, note)
        if outcome.derived:
            n = outcome.names
            detail = " | ".join((n.name, n.reading, n.romaji))
            report.add(Kind.NAME_DERIVED, SOURCE, record["id"], TARGET, detail)
    fresh = {r: v["優先名称"] for r, v in values.items() if r not in existing}
    assigned = access_points.assign(fresh, taken | set(existing.values()))
    assigned |= {r: ap for r, ap in existing.items() if r in values}
    return [
        Desired(
            SOURCE,
            record,
            TARGET,
            "",
            {AP: assigned[record]},
            values[record] | {AP: assigned[record]},
            frozenset({AP}),
        )
        for record in sorted(values)
    ]


def load(
    conn: psycopg.Connection, records: list[dict[str, Any]], report: Report
) -> dict[str, int]:
    """Write people; returns record id -> 個人.id, for the records loaded in
    this run whose row exists. A record skipped this run, or whose row was
    deleted in Postgres (KEPT_DELETED), is left out: a new link to it would
    reference a missing id."""
    keys = ledger.target_keys(conn, SOURCE, TARGET)
    by_id = dict(
        conn.execute('SELECT id, "典拠形アクセス・ポイント" FROM "個人"').fetchall()
    )
    taken = set(by_id.values())
    existing = {r: by_id[k["id"]] for r, k in keys.items() if k["id"] in by_id}
    written = ledger.apply(conn, plan(records, taken, report, existing), report)
    ledger.report_gone(conn, SOURCE, {r["id"] for r in records}, report)
    return {record: key["id"] for (_, record, _, _), key in written.items()}


def person_ids(
    conn: psycopg.Connection, records: list[dict[str, Any]]
) -> dict[str, int]:
    """Airtable 著者 record id -> 個人.id, for records loaded in this run whose
    row still exists (as labels.publisher_ids): a record skipped this run stays
    in the ledger, and one deleted in Postgres (KEPT_DELETED) has an id a new
    row cannot reference."""
    current = {d.source_record for d in plan(records, set(), Report())}
    alive = {r[0] for r in conn.execute(f'SELECT id FROM "{TARGET}"').fetchall()}
    return {
        record: key["id"]
        for record, key in ledger.target_keys(conn, SOURCE, TARGET).items()
        if record in current and key["id"] in alive
    }


def plan_aliases(
    records: list[dict[str, Any]],
    person_ids: dict[str, int],
    existing: set[tuple[int, int]],
    report: Report,
) -> list[Desired]:
    """One Desired per unordered pair of linked 個人. existing: pairs stored in
    the table, as (個人_id, 関連先_個人_id); a pair stored reversed keeps its
    orientation, a new pair is written smaller id first."""
    pairs: dict[tuple[str, str], None] = {}
    for record in sorted(records, key=lambda r: r["id"]):
        record_id = record["id"]
        for other in sorted(record["fields"].get("別名") or []):
            if other == record_id:
                report.add(
                    Kind.SKIPPED, SOURCE, record_id, LINK, "別名 links to itself"
                )
            elif record_id not in person_ids or other not in person_ids:
                missing = other if record_id in person_ids else record_id
                report.add(
                    Kind.UNRESOLVED,
                    SOURCE,
                    record_id,
                    LINK,
                    f"別名 link with {other}: {missing} not loaded as 個人",
                )
            else:
                pairs[(min(record_id, other), max(record_id, other))] = None
    desired = []
    for first, second in sorted(pairs):
        a, b = person_ids[first], person_ids[second]
        if (b, a) in existing or (a > b and (a, b) not in existing):
            a, b = b, a
        natural = {"個人_id": a, "関連先_個人_id": b}
        desired.append(
            Desired(
                SOURCE, first, LINK, second, natural, natural | {"関連指示子": "別名"}
            )
        )
    return desired


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: report_mod.Report,
) -> None:
    records = all_records[SOURCE]
    person_ids = load(conn, records, report)
    existing = set(
        conn.execute(
            'SELECT "個人_id", "関連先_個人_id" FROM "個人と個人との関連"'
        ).fetchall()
    )
    aliases = plan_aliases(records, person_ids, existing, report)
    # A pair removed in Airtable while both 著者 still load is deleted and
    # reported (D8, #61); report_gone in load covers only records gone from
    # Airtable, which keep their links.
    ledger.withdraw(
        conn,
        SOURCE,
        LINK,
        lambda record, part: record in person_ids and part in person_ids,
        {(d.source_record, d.part) for d in aliases},
        report,
    )
    ledger.apply(conn, aliases, report)
