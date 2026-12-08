"""Step 著者: Airtable 著者 -> 個人.

Natural key and access point: the 典拠形アクセス・ポイント, which is `名前` plus a
qualifier on collision (access_points.assign). The column is sticky, so a
record keeps its access point on every re-run. A record missing 名前, ヨミ or
romaji name (all NOT NULL) or whose ヨミ is not katakana (after hiragana is converted) is SKIPPED. The URL
fields are url-typed in Airtable and stored as given.
"""

import re
from typing import Any

import psycopg

import access_points
import ledger
import report as report_mod
from ledger import Desired
from report import Kind, Report

SOURCE = "著者"
TARGET = "個人"
AP = "典拠形アクセス・ポイント"
KATAKANA = re.compile(r"^[\u30A0-\u30FF\u30FC\u30FB\s]+$")  # domain katakana_text
HIRAGANA_TO_KATAKANA = {c: c + 0x60 for c in range(0x3041, 0x3097)}
URLS = {
    "mangaupdates_url": "Baka Updates",
    "bluesky_url": "Bsky",
    "x_url": "X",
    "pixiv_url": "Pixiv",
    "booth_url": "BOOTH",
}


def _text(fields: dict[str, Any], name: str) -> str | None:
    return (fields.get(name) or "").strip() or None


def _values(record: dict[str, Any]) -> dict[str, Any]:
    """個人 columns except the access point; ValueError names what is missing."""
    fields = record["fields"]
    name = _text(fields, "名前")
    reading = _text(fields, "ヨミ")
    if reading is not None:
        reading = reading.translate(HIRAGANA_TO_KATAKANA)  # lossless
    romaji = _text(fields, "romaji name")
    if name is None:
        raise ValueError("no 名前")
    if reading is None:
        raise ValueError("no ヨミ")
    if not KATAKANA.match(reading):
        raise ValueError(f"ヨミ {reading!r} is not katakana")
    if romaji is None:
        raise ValueError("no romaji name")
    circle = _text(fields, "サークル")
    pseudonym = _text(fields, "doujinshi pseudonym")
    return {
        "優先名称": name,
        "優先名称の読み": reading,
        "優先名称_ローマ字読み形": romaji,
        "circle_names": [circle] if circle else None,
        "pseudonyms": [pseudonym] if pseudonym else None,
    } | {column: fields.get(field) or None for column, field in URLS.items()}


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
            values[record["id"]] = _values(record)
        except ValueError as err:
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, str(err))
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
    """Write people; returns record id -> 個人.id."""
    keys = ledger.target_keys(conn, SOURCE, TARGET)
    by_id = dict(
        conn.execute('SELECT id, "典拠形アクセス・ポイント" FROM "個人"').fetchall()
    )
    taken = set(by_id.values())
    existing = {r: by_id[k["id"]] for r, k in keys.items() if k["id"] in by_id}
    ledger.apply(conn, plan(records, taken, report, existing), report)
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
