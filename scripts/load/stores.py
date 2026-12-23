"""Step stores: Airtable 販売店 (source name `stores`, ruling R2) -> 小売店.

Natural key (english_name, store_location); Airtable has no branch field, so
store_location is NULL. Airtable's one name is split into the two names (design
D9). Same-name records are twins: the first keeps its values and the later is
reported FOLDED. time_zone is not loaded: the database fills it from the
country (D10), and a country with no default zone is SKIPPED.
"""

import re
import unicodedata
from typing import Any

import psycopg

import config
import ledger
import report as report_mod
from ledger import Desired
from report import Kind, Report

SOURCE = "stores"
TARGET = "小売店"

# Kana, kanji and half-width kana: the migration's test for a Japanese part.
_JAPANESE = re.compile("[ぁ-ゟ゠-ヿ㐀-䶿一-鿿々〆ｦ-ﾟ]")
_BRACKETED = re.compile(r"(.*\S)\s*[(（](.+)[)）]")


def split_name(title: str) -> tuple[str, str | None]:
    """An Airtable store name as (english_name, japanese_name), D9's cases.

    "English (日本語)" splits at the bracket; a name with no kana or kanji is
    the English name alone; any other name is both, for the owner to correct.
    """
    title = unicodedata.normalize("NFC", title).strip()
    if (m := _BRACKETED.fullmatch(title)) and _JAPANESE.search(m[2]):
        return m[1], m[2].strip()
    if not _JAPANESE.search(title):
        return title, None
    return title, title


def _values(record: dict[str, Any]) -> dict[str, Any] | None:
    fields = record["fields"]
    title = unicodedata.normalize("NFC", fields.get("name") or "").strip()
    if not title:
        return None
    english_name, japanese_name = split_name(title)
    airtable_country = fields.get("country")
    if airtable_country is None:
        country = "jp"  # the column default
    elif airtable_country in config.COUNTRY_MAP:
        country = config.COUNTRY_MAP[airtable_country]
    else:
        raise ValueError(f"unmapped country {airtable_country!r}")
    return {
        "english_name": english_name,
        "japanese_name": japanese_name,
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
        title = values["english_name"]
        if title in first:
            owner, values = first[title]
            report.add(
                Kind.FOLDED,
                SOURCE,
                record["id"],
                TARGET,
                f"same name {title!r} as {owner}; the row keeps {owner}'s values",
                candidates=owner,
            )
        else:
            first[title] = (record["id"], values)
        natural = {"english_name": title, "store_location": None}
        desired.append(Desired(SOURCE, record["id"], TARGET, "", natural, values))
    return desired


def load(
    conn: psycopg.Connection, records: list[dict[str, Any]], report: Report
) -> dict[str, int]:
    """Write stores; returns record id -> 小売店.id."""
    desired = plan(records, report)
    # The zones come from the database, the only list there is (D7).
    zoned: dict[str, bool] = {}
    for d in desired:
        zoned.setdefault(
            d.values["country"],
            conn.execute(
                "SELECT default_time_zone(%s) IS NOT NULL", (d.values["country"],)
            ).fetchone()[0],
        )
    for d in [d for d in desired if not zoned[d.values["country"]]]:
        report.add(
            Kind.SKIPPED,
            SOURCE,
            d.source_record,
            TARGET,
            f"no default time zone for country {d.values['country']!r}:"
            " add the store in Studio with its time_zone",
        )
    desired = [d for d in desired if zoned[d.values["country"]]]
    ledger.apply(conn, desired, report)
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
