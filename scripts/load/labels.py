"""Step レーベル: Airtable レーベル -> シリーズ.

Natural key (出版社_id, name). name is `spine text`, the シリーズ name as
printed (NCR2018 §2.10; column comment on シリーズ.name). `imprint name` is not
the name: several labels share one (BIG COMICS and BIG COMICS SPECIAL are both
"Big Comics"), and keying on it folded distinct labels together (owner,
2026-12-12). It is still read for the 版型 (config.IMPRINT_EDITION). A label
whose 出版社 is missing or was not loaded this run is UNRESOLVED; one with no
spine text is SKIPPED; two records with the same publisher and spine text are
twins (the first keeps its values, the later is FOLDED). With Images, レーベルロゴ
attachments become 結合商標 rows of the シリーズ.
"""

from typing import Any

import psycopg

import ledger
import publishers
import report as report_mod
import storage
from ledger import Desired
from report import Kind, Report

SOURCE = "レーベル"
TARGET = "シリーズ"
MARK = "結合商標"


def _name(fields: dict[str, Any]) -> str:
    """The trimmed spine text; ValueError when it is not text (issue #143)."""
    value = fields.get("spine text")
    if value and not isinstance(value, str):
        raise ValueError(f"spine text is not text ({type(value).__name__})")
    return (value or "").strip()


def plan(
    records: list[dict[str, Any]], publisher_ids: dict[str, int], report: Report
) -> list[Desired]:
    desired: list[Desired] = []
    first: dict[tuple[int, str], tuple[str, dict[str, Any]]] = {}
    for record in sorted(records, key=lambda r: r["id"]):
        fields = record["fields"]
        try:
            name = _name(fields)
        except ValueError as err:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, str(err))
            continue
        if not name:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, "no spine text")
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
                Kind.FOLDED,
                SOURCE,
                record["id"],
                TARGET,
                f"same 出版社 and name {name!r} as {owner}; "
                f"the row keeps {owner}'s values",
                candidates=owner,
            )
        else:
            first[key] = (record["id"], values)
        natural = {"出版社_id": key[0], "name": name}
        desired.append(Desired(SOURCE, record["id"], TARGET, "", natural, values))
    return desired


def publisher_ids(
    conn: psycopg.Connection, publisher_records: list[dict[str, Any]]
) -> dict[str, int]:
    """Airtable 出版社 record id -> 出版社.id, for records loaded in this run
    whose row still exists.

    A publisher that is skipped or gone stays in the ledger but must not
    resolve, so only the records publishers.plan would write count; nor does
    one deleted in Postgres (KEPT_DELETED), whose id a new row cannot
    reference.
    """
    current = {d.source_record for d in publishers.plan(publisher_records, Report())}
    alive = {
        r[0] for r in conn.execute(f'SELECT id FROM "{publishers.TARGET}"').fetchall()
    }
    return {
        record: key["id"]
        for record, key in ledger.target_keys(
            conn, publishers.SOURCE, publishers.TARGET
        ).items()
        if record in current and key["id"] in alive
    }


def _mark_rows(
    conn: psycopg.Connection,
    images: storage.Images,
    records: list[dict[str, Any]],
    desired: list[Desired],
    series: dict[ledger.SourceRef, ledger.Key],
    report: Report,
) -> list[Desired]:
    """結合商標 rows from レーベルロゴ. Records of one シリーズ (twins) pool
    their logos in record-id order: display_order counts distinct files, each a
    source of every record that has it."""
    fields = {r["id"]: r["fields"] for r in records}
    rows: list[Desired] = []
    stored: dict[str, list[storage.Stored]] = {}
    paths: dict[int, list[str]] = {}
    for d in sorted(desired, key=lambda d: d.source_record):
        found = series.get((SOURCE, d.source_record, TARGET, ""))
        if found is None:
            continue
        series_id = found["id"]
        got = images.store(
            MARK,
            series_id,
            fields[d.source_record].get("レーベルロゴ") or [],
            report,
            SOURCE,
            d.source_record,
        )
        stored[d.source_record] = got
        for s in got:
            if s.path not in paths.setdefault(series_id, []):
                paths[series_id].append(s.path)
    orders = {
        series_id: storage.assign_orders(
            listed,
            dict(
                conn.execute(
                    'SELECT image_path, display_order FROM "結合商標" '
                    'WHERE "シリーズ_id" = %s',
                    (series_id,),
                ).fetchall()
            ),
        )
        for series_id, listed in paths.items()
    }
    for d in sorted(desired, key=lambda d: d.source_record):
        found = series.get((SOURCE, d.source_record, TARGET, ""))
        if found is None:
            continue
        for s in stored[d.source_record]:
            natural = {"image_path": s.path}
            rows.append(
                Desired(
                    SOURCE,
                    d.source_record,
                    MARK,
                    storage.sha(s.path),
                    natural,
                    natural
                    | {
                        "シリーズ_id": found["id"],
                        "出版社_id": None,
                        "image_mime": s.mime,
                        "display_order": orders[found["id"]][s.path],
                    },
                    # Written at insert: never renumbered under the owner.
                    frozenset({"display_order"}),
                )
            )
    return rows


def load(
    conn: psycopg.Connection,
    records: list[dict[str, Any]],
    publisher_records: list[dict[str, Any]],
    report: Report,
    images: storage.Images | None = None,
) -> dict[str, int]:
    """Write series (and, with images, their marks); returns record id ->
    シリーズ.id."""
    ids = publisher_ids(conn, publisher_records)
    desired = plan(records, ids, report)
    series = ledger.apply(conn, desired, report)
    if images is not None:
        ledger.apply(
            conn, _mark_rows(conn, images, records, desired, series, report), report
        )
    ledger.report_gone(conn, SOURCE, {r["id"] for r in records}, report)
    return {
        record: key["id"]
        for record, key in ledger.target_keys(conn, SOURCE, TARGET).items()
    }


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: report_mod.Report,
    images: storage.Images | None = None,
) -> None:
    load(conn, all_records[SOURCE], all_records[publishers.SOURCE], report, images)
