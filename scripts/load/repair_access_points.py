"""One-off repair of 著作 and 表現形 access points (related-works design D11).

One-off; deleted at archive once the euterpe repair is verified.

    uv run --locked python scripts/load access-points [--apply]

Access points are sticky, so earlier loads left two kinds of 著作 with a
guest-form point: every anthology (`<creator>. <title>`, where the rule is now
the title alone) and every parent of an owner link (its creator was picked
among volumes that included a 0 volume). This plans each 著作 as works.plan
would today, with nothing taken and nothing kept, then:

- group A: an `アンソロジー` 著作 whose point isn't its title-only form: rewritten;
- group B: the 記述対象 of a loader-written owner link whose point differs:
  rewritten;
- group C: any other 著作 that differs (mostly a 個人 renamed since): listed
  only;
- group "-": a loaded 著作 the fresh plan can't resolve (its creator is no
  longer loaded, or an anthology with only 巻次 0 or decimal volumes): left
  alone, listed.

works.plan already qualifies collisions inside its batch (`T (2)`), so its
points are never fed back to access_points.assign (that would give
`T (2) (2)`): the unqualified base comes from WorkPlan.bases, and is qualified
once, against every point not being rewritten. The rewritten 著作's 表現形 get
`<著作 AP>. 日本語` / `. 英語` the same way. The default is a dry run;
`--apply` writes everything in one SERIALIZABLE transaction. The table is
printed and written to data/review/access-points-<UTC>.csv.
"""

import argparse
import csv
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
import pyairtable

import access_points
import db
import people
import relations
import report as report_mod
import source
import works

REVIEW_DIR = Path("data/review")
TABLES = ("作品", "紙単行本", "書籍", "著者", "レーベル", "出版社")
REWRITTEN = ("A", "B")


@dataclass(frozen=True)
class Repair:
    work_id: int
    group: str  # "A" anthology, "B" parent, "C" listed only, "-" not planned
    old: str
    new: str
    expressions: tuple[tuple[int, str, str], ...]  # (表現形.id, old, new)


def _owner_parents(conn: psycopg.Connection) -> set[int]:
    """The 記述対象 著作 of every owner link the loader wrote (ledger part "")."""
    return {
        i
        for (i,) in conn.execute(
            f'SELECT r."記述対象_著作_id" FROM "{relations.TARGET}" AS r '
            "JOIN ingest.load_source AS s ON s.source_table = %s "
            "AND s.target_table = %s AND s.part = '' "
            "AND s.target_key = jsonb_build_object('id', r.id)",
            (works.SOURCE, relations.TARGET),
        )
    }


def _expressions(
    conn: psycopg.Connection, work_ids: set[int], new_work: dict[int, str]
) -> dict[int, tuple[tuple[int, str, str], ...]]:
    """著作.id -> its changed 表現形 (id, old, new), for the rewritten 著作."""
    rows = conn.execute(
        f'SELECT id, "著作_id", language, "{works.AP}" FROM "{works.EXPRESSION}"'
    ).fetchall()
    fixed = {ap for _, work, _, ap in rows if work not in work_ids}
    fresh = {
        str(i): f"{new_work[work]}. {works.LANGUAGE_NAMES[language]}"
        for i, work, language, _ in rows
        if work in work_ids
    }
    assigned = access_points.assign(fresh, fixed)
    found: dict[int, list[tuple[int, str, str]]] = {}
    for i, work, _, old in sorted(rows):
        if work in work_ids and assigned[str(i)] != old:
            found.setdefault(work, []).append((i, old, assigned[str(i)]))
    return {work: tuple(v) for work, v in found.items()}


def plan_repairs(
    conn: psycopg.Connection, all_records: dict[str, list[dict[str, Any]]]
) -> list[Repair]:
    """Every 著作 whose access point differs from today's rule, by group."""
    p = works.plan(
        all_records[works.SOURCE],
        works.volumes_by_work(all_records["紙単行本"], all_records["書籍"]),
        works.creator_access_points(conn, all_records[people.SOURCE]),
        works.label_info(all_records["レーベル"], all_records["出版社"]),
        report_mod.Report(),
        taken=(),
        existing={},
    )
    ids = works.work_ids(conn, p)
    current = works._access_points(conn, works.WORK)
    parents = _owner_parents(conn)

    group: dict[int, str] = {}
    base: dict[int, str] = {}
    planned: dict[int, str] = {}  # 著作.id -> the batch-qualified point (group C)
    for d in p.著作:
        i = ids.get(works.work_key(d.source_record, d.part))
        if i is None or i not in current:
            continue
        base[i] = p.bases[(d.source_record, d.part)]
        planned[i] = d.values[works.AP]
        group[i] = "A" if d.values["アンソロジー"] else "B" if i in parents else "C"

    rewritten = {i for i, g in group.items() if g in REWRITTEN}
    fixed = {ap for i, ap in current.items() if i not in rewritten}
    qualified = access_points.assign({str(i): base[i] for i in rewritten}, fixed)
    new_work = {i: qualified[str(i)] for i in rewritten}
    expressions = _expressions(conn, rewritten, new_work)

    found = []
    # loaded 著作 the fresh plan can't resolve (a creator no longer loaded, an
    # anthology with only 巻次 0 or decimal volumes): left as they are, but
    # listed
    for i in sorted(set(current) - set(group)):
        found.append(Repair(i, "-", current[i], "", ()))
    for i in sorted(group):
        if i in rewritten:
            if new_work[i] != current[i] or i in expressions:
                found.append(
                    Repair(i, group[i], current[i], new_work[i], expressions.get(i, ()))
                )
        elif planned[i] != current[i]:
            found.append(Repair(i, "C", current[i], planned[i], ()))
    return sorted(found, key=lambda r: (r.group, r.work_id))


def apply_repairs(conn: psycopg.Connection, repairs: list[Repair]) -> int:
    """Write groups A and B (never C); returns the rows updated. Every row
    moves to a placeholder first, so two points that trade values in one run
    never meet the unique constraint half way."""
    todo: list[tuple[str, int, str]] = []  # (table, id, new)
    for r in repairs:
        if r.group not in REWRITTEN:
            continue
        if r.new != r.old:
            todo.append((works.WORK, r.work_id, r.new))
        todo.extend((works.EXPRESSION, i, new) for i, _, new in r.expressions)
    for table, i, _ in todo:
        conn.execute(
            f'UPDATE "{table}" SET "{works.AP}" = %s WHERE id = %s',
            (f"(repair) {table} {i}", i),
        )
    updated = 0
    for table, i, new in todo:
        updated += conn.execute(
            f'UPDATE "{table}" SET "{works.AP}" = %s WHERE id = %s', (new, i)
        ).rowcount
    return updated


def _lines(repairs: list[Repair]) -> list[tuple[str, str, str, str, str]]:
    """(id, group, old, new, target) for each 著作 and each of its 表現形."""
    lines = []
    for r in repairs:
        lines.append((str(r.work_id), r.group, r.old, r.new, works.WORK))
        lines.extend(
            (str(i), r.group, old, new, works.EXPRESSION)
            for i, old, new in r.expressions
        )
    return lines


def write_csv(repairs: list[Repair]) -> Path:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime(report_mod.STAMP_FORMAT)
    path = REVIEW_DIR / f"access-points-{stamp}.csv"
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "group", "old", "new", "target"])
        writer.writerows(_lines(repairs))
    return path


def run(args: argparse.Namespace) -> int:
    dsn = os.environ.get("LOAD_DSN")
    if not dsn:
        print("LOAD_DSN is required", file=sys.stderr)
        return 2
    api = pyairtable.Api(os.environ["AIRTABLE_PAT"])
    records = source.fetch(api, os.environ["BASE_ID"], TABLES)
    try:
        conn = db.connect(dsn)
    except psycopg.OperationalError:
        print("cannot connect to the database", file=sys.stderr)
        return 1

    def work() -> tuple[list[Repair], int]:
        repairs = plan_repairs(conn, records)
        written = apply_repairs(conn, repairs) if args.apply else 0
        conn.commit()
        return repairs, written

    with conn:
        try:
            repairs, written = db.retry_serializable(work, on_retry=conn.rollback)
        except psycopg.Error as err:
            conn.rollback()
            # The server's message and detail name the colliding value (an
            # access point, never the DSN).
            what = " ".join(
                filter(None, (err.diag.message_primary, err.diag.message_detail))
            )
            print(
                f"access-points: failed ({type(err).__name__}), nothing written: "
                f"{what}",
                file=sys.stderr,
            )
            return 1
    for line in _lines(repairs):
        print("\t".join(line))
    counts = {g: sum(r.group == g for r in repairs) for g in "ABC-"}
    print(
        f"A {counts['A']}, B {counts['B']}, C {counts['C']} (C is never written), "
        f"- {counts['-']} (loaded, not in today's plan: left as they are)"
    )
    print(f"csv: {write_csv(repairs)}")
    print(f"updated {written} rows" if args.apply else "dry run: nothing written")
    return 0
