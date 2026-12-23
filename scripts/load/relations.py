"""Relations between 著作 (著作間の関連) from the 作品 links 関連作品 / 関連の種類.

An owner link says "this 作品 is a <関連の種類> of the linked one": the linked
作品's 著作 is the 記述対象 (the parent), this one the 関連先. A split
novelization gets an automatic 小説化 relation from its manga's 著作.

`import works` stays plain: works.load calls this module, which uses
works.WorkPlan and works.work_key (annotations are deferred in Python 3.14).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import psycopg

import works
from ledger import Desired, apply, withdraw
from report import Kind, Report

TARGET = "著作間の関連"
NOVELIZATION = "小説化"
VOCABULARY = "著作間の関連_関連指示子"


@dataclass(frozen=True)
class Relation:
    subject: str  # work key of the 記述対象 (the parent)
    related: str  # work key of the 関連先
    designator: str
    source_record: str  # 作品 id
    part: str  # "" (owner link) or "novel:<title>" (automatic)


def vocabulary(conn: psycopg.Connection) -> frozenset[str]:
    return frozenset(
        name for (name,) in conn.execute(f'SELECT name FROM "{VOCABULARY}"')
    )


def _single(value: Any) -> str:
    if isinstance(value, list):
        value = value[0] if value else ""
    return (value or "").strip() if isinstance(value, str) else ""


def _owner_links(
    work_records: list[dict[str, Any]],
    p: "works.WorkPlan",
    vocabulary: frozenset[str],
    report: Report,
) -> list[Relation]:
    found: list[Relation] = []
    for record in sorted(work_records, key=lambda r: r["id"]):
        record_id, fields = record["id"], record["fields"]
        links = fields.get("関連作品") or []
        category = _single(fields.get("関連の種類"))
        if not links and not category:
            continue

        def skip(detail: str) -> None:
            report.add(Kind.SKIPPED, works.SOURCE, record_id, TARGET, detail)

        if len(links) > 1:
            skip(f"{len(links)} 関連作品; a relation has one 記述対象")
        elif not links:
            skip(f"関連の種類 {category} without a 関連作品")
        elif not category:
            skip("関連作品 without 関連の種類: every link needs a type (#200)")
        elif category not in vocabulary:
            skip(f"関連の種類 {category!r} is not in the vocabulary")
        else:
            linked = links[0]
            subject, related = p.work_key.get(linked), p.work_key.get(record_id)
            if subject is None or related is None:
                missing = linked if subject is None else record_id
                report.add(
                    Kind.UNRESOLVED,
                    works.SOURCE,
                    record_id,
                    TARGET,
                    f"作品 {missing} was not loaded",
                )
            elif subject == related:
                skip(f"関連作品 {linked} is the same 著作")
            else:
                found.append(Relation(subject, related, category, record_id, ""))
    return found


def _automatic(p: "works.WorkPlan") -> list[Relation]:
    return [
        Relation(
            p.work_key[record], works.work_key(record, part), NOVELIZATION, record, part
        )
        for record, part in p.novels
        if record in p.work_key
    ]


def plan(
    work_records: list[dict[str, Any]],
    p: "works.WorkPlan",
    vocabulary: frozenset[str],
    report: Report,
) -> list[Relation]:
    """The relations to write, sorted by (source_record, part).

    One unordered pair gets one relation: an owner link beats the automatic
    one, and the lower record id beats a later owner link. Each loser is
    reported RELATION_KEPT."""
    candidates = _owner_links(work_records, p, vocabulary, report) + _automatic(p)
    candidates.sort(key=lambda r: (r.part != "", r.source_record, r.part))
    winners: dict[frozenset[str], Relation] = {}
    for r in candidates:
        pair = frozenset((r.subject, r.related))
        if (kept := winners.get(pair)) is None:
            winners[pair] = r
            continue
        report.add(
            Kind.RELATION_KEPT,
            works.SOURCE,
            r.source_record,
            TARGET,
            f"{r.designator} {r.subject} -> {r.related} not loaded: "
            f"{kept.designator} from {kept.source_record} "
            f"{'(owner link)' if kept.part == '' else '(automatic)'} already relates the pair",
        )
    return sorted(winners.values(), key=lambda r: (r.source_record, r.part))


def rows(
    relations: list[Relation], work_ids: Mapping[str, int], report: Report
) -> list[Desired]:
    """著作間の関連 rows for the planned relations; an end whose 著作 was not
    loaded is UNRESOLVED."""
    desired = []
    for r in relations:
        ends = {"記述対象_著作_id": r.subject, "関連先_著作_id": r.related}
        if missing := [key for key in ends.values() if key not in work_ids]:
            report.add(
                Kind.UNRESOLVED,
                works.SOURCE,
                r.source_record,
                TARGET,
                f"著作 {missing[0]} was not loaded",
            )
            continue
        natural = {column: work_ids[key] for column, key in ends.items()}
        desired.append(
            Desired(
                works.SOURCE,
                r.source_record,
                TARGET,
                r.part,
                natural,
                natural | {"関連指示子": r.designator},
            )
        )
    return desired


def _owner_wins(
    conn: psycopg.Connection, desired: list[Desired], report: Report
) -> list[Desired]:
    """The rows whose pair no other source's row already relates.

    Postgres keeps one relation per unordered pair. A row for the pair that
    this row's own source isn't linked to (one the owner entered in the app, or
    another 作品 loaded) wins: this row is dropped and reported RELATION_KEPT
    (D10)."""
    kept = []
    for d in desired:
        a, b = d.natural["記述対象_著作_id"], d.natural["関連先_著作_id"]
        found = conn.execute(
            'SELECT r.id, r."関連指示子", EXISTS ('
            "SELECT 1 FROM ingest.load_source AS s "
            "WHERE s.source_table = %s AND s.source_record = %s "
            "AND s.target_table = %s AND s.part = %s "
            "AND s.target_key = jsonb_build_object('id', r.id)) "
            f'FROM "{TARGET}" AS r '
            "WHERE least(r.記述対象_著作_id, r.関連先_著作_id) = least(%s, %s) "
            "AND greatest(r.記述対象_著作_id, r.関連先_著作_id) = greatest(%s, %s)",
            (d.source_table, d.source_record, TARGET, d.part, a, b, a, b),
        ).fetchone()
        if found is None or found[2]:
            kept.append(d)
            continue
        report.add(
            Kind.RELATION_KEPT,
            d.source_table,
            d.source_record,
            TARGET,
            f"{d.values['関連指示子']} not loaded: relation {found[0]} "
            f"({found[1]}) already relates the pair",
        )
    return kept


def load(
    conn: psycopg.Connection,
    relations: list[Relation],
    work_ids: Mapping[str, int],
    report: Report,
) -> None:
    """Write the relations.

    A relation of a 作品 that loaded and no longer gives it is withdrawn first
    (deleted and reported, D8). Still desired are the planned rows before
    _owner_wins, so a relation lost to another row is never withdrawn; a 作品
    whose link was skipped, unresolved or lost (report.flagged) keeps its row."""
    planned = rows(relations, work_ids, report)
    flagged = report.flagged(works.SOURCE, TARGET)
    withdraw(
        conn,
        works.SOURCE,
        TARGET,
        lambda record, part: (
            (works.SOURCE, record) in report.loaded and record not in flagged
        ),
        {(d.source_record, d.part) for d in planned},
        report,
    )
    desired = _owner_wins(conn, planned, report)
    apply(conn, desired, report)
