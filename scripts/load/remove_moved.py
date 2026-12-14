"""`load remove-moved`: delete the old rows of the four 紙単行本 records the
owner moved to 同人誌 (change doujinshi, design D17; spec
ingestion/airtable-loaders, The four records moved to 同人誌 are removed).

A dry run unless given --apply. Both modes write a CSV listing every row it
would delete, every row it keeps and why, and the Storage paths of the covers
(listed, never deleted). One-off: deleted again at the change's archive.
"""

import csv
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

import config
import db

PAPER = "紙単行本"
WORK_SOURCE = "作品"
EXPECTED = 4


class RemovalRefused(Exception):
    """The removal would not be safe: nothing was changed."""


@dataclass
class Removal:
    sources: list[str]  # the 紙単行本 record ids
    copies: list[int]
    体現形: list[int]
    巻: list[int]
    表現形: list[int]
    著作: list[int]
    kept: dict[int, str] = field(default_factory=dict)  # 著作 id -> reason
    storage_paths: list[str] = field(default_factory=list)
    # The dependent rows deleted along with the main ones: (table, key).
    hanging: list[tuple[str, dict[str, Any]]] = field(default_factory=list)


# Dependent tables: (table, column, the Removal list the column refers to).
HANGING = (
    ("体現形_シリーズ", "体現形_id", "体現形"),
    ("体現形_シリーズ_未確認", "体現形_id", "体現形"),
    ("書影", "体現形_id", "体現形"),
    ("isbn_lookup_attempt", "体現形_id", "体現形"),
    ("関連", "著作_id", "著作"),
    ("関連", "表現形_id", "表現形"),
    ("edition_run", "表現形_id", "表現形"),
)


def _ids(conn: psycopg.Connection, query: str, params: Any) -> list[int]:
    return sorted(i for (i,) in conn.execute(query, params).fetchall())


def find(
    conn: psycopg.Connection,
    paper_records: list[dict],
    work_records: list[dict],
) -> Removal:
    """The rows to delete. Raises RemovalRefused unless exactly four sources
    are found and none of them is still in Airtable's 紙単行本."""
    found = conn.execute(
        "SELECT s.source_record, c.id "
        "FROM ingest.load_source AS s "
        "INNER JOIN \"個別資料\" AS c ON c.id = (s.target_key ->> 'id')::integer "
        'INNER JOIN "体現形" AS m ON m.id = c."体現形_id" '
        'INNER JOIN "巻" AS v ON v.id = m."巻_id" '
        'INNER JOIN "表現形" AS e ON e.id = v."表現形_id" '
        'INNER JOIN "著作" AS w ON w.id = e."著作_id" '
        "WHERE s.source_table = %s AND s.target_table = '個別資料' "
        "AND w.title = ANY(%s) ORDER BY s.source_record",
        (PAPER, sorted(config.MOVED_TO_DOUJINSHI)),
    ).fetchall()
    sources = [r for r, _ in found]
    if len(sources) != EXPECTED:
        raise RemovalRefused(
            f"found {len(sources)} 紙単行本 sources for the moved titles, "
            f"expected {EXPECTED}: {', '.join(sources) or 'none'}"
        )
    if still := sorted({r["id"] for r in paper_records} & set(sources)):
        raise RemovalRefused("still in Airtable's 紙単行本: " + ", ".join(still))
    copies = sorted(c for _, c in found)
    manifestations = _ids(
        conn,
        'SELECT DISTINCT m.id FROM "体現形" AS m '
        'INNER JOIN "個別資料" AS c ON c."体現形_id" = m.id '
        "WHERE c.id = ANY(%(c)s) AND NOT EXISTS ("
        'SELECT 1 FROM "個別資料" AS o WHERE o."体現形_id" = m.id '
        "AND o.id <> ALL(%(c)s))",
        {"c": copies},
    )
    volumes = _ids(
        conn,
        'SELECT DISTINCT v.id FROM "巻" AS v '
        'INNER JOIN "体現形" AS m ON m."巻_id" = v.id '
        "WHERE m.id = ANY(%(m)s) AND NOT EXISTS ("
        'SELECT 1 FROM "体現形" AS o WHERE o."巻_id" = v.id AND o.id <> ALL(%(m)s))',
        {"m": manifestations},
    )
    # A 著作 goes when none of its 巻 is left, with every 表現形 under it.
    works = _ids(
        conn,
        'SELECT DISTINCT e."著作_id" FROM "表現形" AS e '
        'INNER JOIN "巻" AS v ON v."表現形_id" = e.id '
        "WHERE v.id = ANY(%(v)s) AND NOT EXISTS ("
        'SELECT 1 FROM "巻" AS o INNER JOIN "表現形" AS oe ON oe.id = o."表現形_id" '
        'WHERE oe."著作_id" = e."著作_id" AND o.id <> ALL(%(v)s))',
        {"v": volumes},
    )
    in_airtable = {r["id"] for r in work_records}
    kept: dict[int, str] = {}
    for record, key in conn.execute(
        "SELECT source_record, target_key FROM ingest.load_source "
        "WHERE source_table = %s AND target_table = '著作' AND part = ''",
        (WORK_SOURCE,),
    ).fetchall():
        if key["id"] in works and record in in_airtable:
            kept[key["id"]] = f"its 作品 record {record} is still in Airtable"
    works = [w for w in works if w not in kept]
    expressions = _ids(
        conn, 'SELECT id FROM "表現形" WHERE "著作_id" = ANY(%s)', (works,)
    )
    paths = sorted(
        p
        for (p,) in conn.execute(
            'SELECT image_path FROM "書影" WHERE "体現形_id" = ANY(%s)',
            (manifestations,),
        ).fetchall()
    )
    removal = Removal(
        sources, copies, manifestations, volumes, expressions, works, kept, paths
    )
    for table, column, attr in HANGING:
        removal.hanging += _hanging(conn, table, column, getattr(removal, attr), False)
    return removal


def _delete(conn: psycopg.Connection, table: str, column: str, ids: list[int]) -> None:
    conn.execute(f'DELETE FROM "{table}" WHERE "{column}" = ANY(%s)', (ids,))


def _apply(conn: psycopg.Connection, r: Removal) -> None:
    """Delete in dependency order (design D17 step 3); never commits. Any row
    this does not expect raises ForeignKeyViolation."""
    deleted: list[tuple[str, dict[str, int]]] = []
    _delete(conn, "個別資料", "id", r.copies)
    deleted += [("個別資料", {"id": i}) for i in r.copies]
    for table, column, attr in HANGING[:4]:
        deleted += _hanging(conn, table, column, getattr(r, attr))
    _delete(conn, "体現形", "id", r.体現形)
    deleted += [("体現形", {"id": i}) for i in r.体現形]
    _delete(conn, "巻", "id", r.巻)
    deleted += [("巻", {"id": i}) for i in r.巻]
    for table, column, attr in HANGING[4:]:
        deleted += _hanging(conn, table, column, getattr(r, attr))
    _delete(conn, "表現形", "id", r.表現形)
    deleted += [("表現形", {"id": i}) for i in r.表現形]
    _delete(conn, "著作", "id", r.著作)
    deleted += [("著作", {"id": i}) for i in r.著作]
    # The ledger: every source of the four records, every source of a row
    # deleted here, then the targets no source is left for.
    conn.execute(
        "DELETE FROM ingest.load_source "
        "WHERE source_table = %s AND source_record = ANY(%s)",
        (PAPER, r.sources),
    )
    for table, key in deleted:
        conn.execute(
            "DELETE FROM ingest.load_source WHERE target_table = %s AND target_key = %s",
            (table, Jsonb(key)),
        )
    conn.execute(
        "DELETE FROM ingest.load_target AS t WHERE NOT EXISTS ("
        "SELECT 1 FROM ingest.load_source AS s "
        "WHERE s.target_table = t.target_table AND s.target_key = t.target_key)"
    )


def _hanging(
    conn: psycopg.Connection,
    table: str,
    column: str,
    ids: list[int],
    delete: bool = True,
) -> list[tuple[str, dict[str, Any]]]:
    """Table's rows whose column is in ids, as ledger keys; deletes them when
    delete is true (find() passes false, to list what _apply will delete)."""
    pk = conn.execute(
        "SELECT array_agg(a.attname::text ORDER BY k.ord) FROM pg_index AS i "
        "CROSS JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k (attnum, ord) "
        "INNER JOIN pg_attribute AS a ON a.attrelid = i.indrelid AND a.attnum = k.attnum "
        "WHERE i.indrelid = format('public.%%I', %s::text)::regclass AND i.indisprimary",
        (table,),
    ).fetchone()[0]
    key = "jsonb_build_object(" + ", ".join(f"'{c}', \"{c}\"" for c in pk) + ")"
    if delete:
        query = f'DELETE FROM "{table}" WHERE "{column}" = ANY(%s) RETURNING {key}'
    else:
        query = f'SELECT {key} FROM "{table}" WHERE "{column}" = ANY(%s)'
    return [(table, k) for (k,) in conn.execute(query, (ids,)).fetchall()]


def _rows(r: Removal) -> list[list[str]]:
    rows = [["delete", PAPER, s, "source record"] for s in r.sources]
    for table, ids in (
        ("個別資料", r.copies),
        ("体現形", r.体現形),
        ("巻", r.巻),
        ("表現形", r.表現形),
        ("著作", r.著作),
    ):
        rows += [["delete", table, str(i), ""] for i in ids]
    for table, key in sorted(r.hanging, key=lambda h: (h[0], str(h[1]))):
        rows.append(
            ["delete", table, ", ".join(f"{c}={v}" for c, v in key.items()), ""]
        )
    rows += [["keep", "著作", str(i), why] for i, why in sorted(r.kept.items())]
    rows += [["storage", "書影", p, "unlink in Studio"] for p in r.storage_paths]
    return rows


def _write(review_dir: Path, rows: list[list[str]]) -> Path:
    review_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    path = review_dir / f"remove-moved-{stamp}.csv"
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["action", "table", "key", "detail"])
        writer.writerows(rows)
    return path


def run(
    conn: psycopg.Connection,
    records: dict[str, list[dict]],
    apply: bool,
    review_dir: Path,
) -> int:
    """Find, report and (with apply) delete. Returns the exit status."""
    try:
        removal = find(conn, records[PAPER], records[WORK_SOURCE])
    except RemovalRefused as err:
        conn.rollback()
        path = _write(review_dir, [["blocked", PAPER, "", str(err)]])
        print(f"remove-moved refused: {err}\nreport: {path}", file=sys.stderr)
        return 1
    rows = _rows(removal)
    if not apply:
        conn.rollback()
        path = _write(review_dir, rows)
        print(f"dry run: {len(rows)} rows listed, nothing changed\nreport: {path}")
        return 0

    def work() -> None:
        _apply(conn, removal)
        conn.commit()

    try:
        db.retry_serializable(work, on_retry=conn.rollback)
    except psycopg.errors.ForeignKeyViolation as err:
        conn.rollback()
        table = err.diag.table_name or "?"
        path = _write(
            review_dir,
            rows
            + [["blocked", table, "", "refers to a row to delete; nothing changed"]],
        )
        print(
            f"remove-moved refused: {table} refers to a row it would delete; "
            f"nothing changed\nreport: {path}",
            file=sys.stderr,
        )
        return 1
    path = _write(review_dir, rows)
    print(f"removed: {len(rows)} rows listed\nreport: {path}")
    return 0
