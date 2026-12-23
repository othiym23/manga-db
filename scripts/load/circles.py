"""Step サークル: Airtable サークル -> サークル, and 著者 membership -> 個人_サークル.

Every circle loads, whether or not it has members or 同人誌: a doujinshi may
credit only its circle, a circle may be known from a creator before any of its
books, and the owner may record a circle before visiting its table at an event
(owner, 2026-12-12). Membership is read from the circle's side of the link
(`著者`); 著者.サークル is its mirror and is not read, except to spot a field
still typed as text. A circle name is one unit: no comma form is
derived. The reading is normalized (names.normalize_reading; each historical
kana conversion is reported) and checked (names.reading_problem); a
circle without Name or ヨミ, or with a bad ヨミ, is SKIPPED with the reason and
its memberships are not loaded. The 典拠形アクセス・ポイント is the 優先名称
(a circle carries no dates), qualified " (2)", … on collision as for 個人
(access_points.assign), and sticky. X, pixiv, BOOTH, メロンブックス (never
fetched), notes and romaji name load as typed. Text is already trimmed by
source.fetch.

Memberships are written after the circles, because their natural key holds the
サークル id: source 著者 record, `part` the サークル record id. A link to a 著者
that did not load as 個人 is UNRESOLVED, as is each link of a circle whose row
was deleted in Postgres (KEPT_DELETED). "Loaded" means loaded in this run with
its row still present (people.person_ids), so no link points at a missing id.
"""

from typing import Any

import psycopg

import access_points
import ledger
import names
import people
from ledger import Desired
from report import Kind, Report

SOURCE = "サークル"
MEMBER_SOURCE = "著者"
TARGET = "サークル"
MEMBERSHIP = "個人_サークル"
AP = "典拠形アクセス・ポイント"
URLS = {
    "x_url": "X",
    "pixiv_url": "pixiv",
    "booth_url": "BOOTH",
    "melonbooks_url": "メロンブックス",
}


def _text(fields: dict[str, Any], name: str) -> str | None:
    return (fields.get(name) or "").strip() or None


def _values(record: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """サークル columns except the access point, and the kana-conversion notes;
    ValueError says why the circle is skipped."""
    fields = record["fields"]
    name = _text(fields, "Name")
    reading = _text(fields, "ヨミ")
    if name is None:
        raise ValueError("no Name")
    if reading is None:
        raise ValueError("no ヨミ")
    reading, notes = names.normalize_reading(reading)
    problem = names.reading_problem(reading)
    if problem:
        raise ValueError(problem)
    return {
        "優先名称": name,
        "優先名称の読み": reading,
        "優先名称_ローマ字読み形": _text(fields, "romaji name"),
        "notes": _text(fields, "notes"),
    } | {column: fields.get(field) or None for column, field in URLS.items()}, notes


def members(record: dict[str, Any]) -> list[str]:
    """The circle's 著者 record ids, sorted, without repeats."""
    return sorted(set(record["fields"].get("著者") or []))


def text_link_field(authors: list[dict[str, Any]], report: Report) -> bool:
    """True, after one report item, when 著者.サークル still holds text."""
    bad = sorted(
        a["id"] for a in authors if isinstance(a["fields"].get("サークル"), str)
    )
    if bad:
        report.add(
            Kind.SKIPPED,
            MEMBER_SOURCE,
            bad[0],
            TARGET,
            f"著者.サークル is still a text field ({len(bad)} records): "
            "convert it to a link to サークル; no circles loaded",
        )
    return bool(bad)


def plan(
    circles: list[dict[str, Any]],
    authors: list[dict[str, Any]],
    taken: set[str],
    report: Report,
    existing: dict[str, str] | None = None,
) -> list[Desired]:
    """The サークル rows, one per circle record that has a valid name and
    reading, with or without members. Links to 著者 are planned by plan_members.
    taken: access points the database holds. existing: circle record id -> the
    access point its row already has (kept, and reserved against new circles)."""
    existing = existing or {}
    if text_link_field(authors, report):
        return []
    values: dict[str, dict[str, Any]] = {}
    for record in sorted(circles, key=lambda r: r["id"]):
        try:
            values[record["id"]], notes = _values(record)
        except ValueError as err:
            linked = members(record)
            detail = (
                f"{err}; {len(linked)} membership(s) not loaded" if linked else str(err)
            )
            report.add(Kind.SKIPPED, SOURCE, record["id"], TARGET, detail)
            continue
        for note in notes:
            report.add(Kind.KANA_CONVERTED, SOURCE, record["id"], TARGET, note)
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


def plan_members(
    circles: list[dict[str, Any]],
    person_ids: dict[str, int],
    circle_ids: dict[str, int],
    report: Report,
    deleted: frozenset[str] | set[str] = frozenset(),
) -> list[Desired]:
    """One 個人_サークル per loaded 著者 linked from a loaded circle. A link to a
    著者 that did not load is UNRESOLVED. deleted:
    circles planned this run whose row was deleted in Postgres; each of their
    著者 links is UNRESOLVED."""
    desired = []
    for record in sorted(circles, key=lambda r: r["id"]):
        if record["id"] in deleted:
            for member in members(record):
                report.add(
                    Kind.UNRESOLVED,
                    SOURCE,
                    record["id"],
                    MEMBERSHIP,
                    f"著者 link with {member}: サークル deleted in Postgres",
                )
            continue
        if record["id"] not in circle_ids:
            continue
        for member in members(record):
            if member not in person_ids:
                report.add(
                    Kind.UNRESOLVED,
                    SOURCE,
                    record["id"],
                    MEMBERSHIP,
                    f"著者 link with {member}: not loaded as 個人",
                )
                continue
            natural = {
                "個人_id": person_ids[member],
                "サークル_id": circle_ids[record["id"]],
            }
            desired.append(
                Desired(
                    MEMBER_SOURCE, member, MEMBERSHIP, record["id"], natural, natural
                )
            )
    return sorted(desired, key=lambda d: (d.source_record, d.part))


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: Report,
) -> None:
    circles = all_records[SOURCE]
    authors = all_records[MEMBER_SOURCE]
    person_ids = people.person_ids(conn, authors)
    by_id = dict(conn.execute(f'SELECT id, "{AP}" FROM "{TARGET}"').fetchall())
    keys = ledger.target_keys(conn, SOURCE, TARGET)
    existing = {r: by_id[k["id"]] for r, k in keys.items() if k["id"] in by_id}
    desired = plan(circles, authors, set(by_id.values()), report, existing)
    written = ledger.apply(conn, desired, report)
    ledger.report_gone(conn, SOURCE, {r["id"] for r in circles}, report)
    if not desired:
        return
    # Only circles loaded in this run whose row exists: one deleted in
    # Postgres (KEPT_DELETED) has no key here.
    circle_ids = {record: key["id"] for (_, record, _, _), key in written.items()}
    deleted = {d.source_record for d in desired} - set(circle_ids)
    memberships = plan_members(circles, person_ids, circle_ids, report, deleted)
    # The ledger source is the 著者 record, the part its サークル (D8, #61).
    ledger.withdraw(
        conn,
        MEMBER_SOURCE,
        MEMBERSHIP,
        lambda record, part: record in person_ids and part in circle_ids,
        {(d.source_record, d.part) for d in memberships},
        report,
    )
    ledger.apply(conn, memberships, report)
