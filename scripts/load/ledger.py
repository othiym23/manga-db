"""The ledger writer: every loader inserts, updates or keeps rows through apply.

What the loaders wrote lives in the database (schema ingest), so a re-run can
tell a row the owner edited in Postgres from one Airtable changed (spec
ingestion/airtable-loaders, "Re-runs keep edits made in Postgres"; design
decision 1). apply never commits: the caller owns the transaction.

Values are compared in JSON form. Row values are read through Postgres's own
jsonb rendering; Airtable values pass through to_json, which renders dates as
ISO strings, Decimals as numbers and tuples as lists, as jsonb does.
"""

import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from report import Kind, Report

SCHEMA = "public"

# Leaf tables that join two loaded entities: withdraw may delete their rows, as
# nothing references them (test_link_tables_are_leaves; airtable-coverage-check
# D8).
LINK_TABLES = frozenset(
    {
        "個人と個人との関連",
        "個人_サークル",
        "publisher_relationships",
        "著作間の関連",
        "関連",
        "体現形_シリーズ",
        "同人誌_サークル",
        "同人誌_関連",
        "同人誌_即売会_回次",
        "同人誌_著作",
        "著作_雑誌コード",
        "付与",
    }
)

type Key = dict[str, Any]
type SourceRef = tuple[str, str, str, str]


@dataclass(frozen=True)
class Desired:
    """One target row as Airtable says it should be."""

    source_table: str  # Airtable table name, e.g. "紙単行本"
    source_record: str  # "rec…"
    target_table: str  # e.g. "体現形"
    part: str  # "" unless one record yields several rows of target_table
    natural: dict[str, Any]  # natural-key columns -> values, to find a row
    values: dict[str, Any]  # every managed column -> value (includes natural)
    # Written once only, then the owner's: never updated, and an edit to one
    # in Postgres does not make the row KEPT_EDITED.
    sticky: frozenset[str] = field(default=frozenset())
    # Columns a None from the plan clears even once written; every other
    # column keeps the never-blank rule (a credit moving target, D9.1).
    clearable: frozenset[str] = field(default=frozenset())
    # Columns whose edit in Postgres is taken as written once it equals what
    # this run desires: derived values only, never an order the owner set
    # (doujinshi-loads D7 amendment: a 同人誌's access point).
    adoptable: frozenset[str] = field(default=frozenset())


def _default(value: Any) -> Any:
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, set | frozenset):
        return sorted(value)
    raise TypeError(f"not JSON-serializable: {value!r}")


def to_json(value: Any) -> Any:
    """value as it reads back from jsonb: the form every comparison uses."""
    return json.loads(json.dumps(value, default=_default, ensure_ascii=False))


_pk_cache: dict[str, list[str]] = {}


def pk_columns(conn: psycopg.Connection, table: str) -> list[str]:
    """The primary-key columns of public.<table>, in key order (cached)."""
    if table not in _pk_cache:
        rows = conn.execute(
            """
            SELECT a.attname
            FROM pg_index AS i
            CROSS JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k (attnum, ord)
            INNER JOIN pg_attribute AS a
                ON a.attrelid = i.indrelid AND a.attnum = k.attnum
            WHERE i.indrelid = format('%%I.%%I', %s::text, %s::text)::regclass
                AND i.indisprimary
            ORDER BY k.ord
            """,
            (SCHEMA, table),
        ).fetchall()
        if not rows:
            raise ValueError(f"{SCHEMA}.{table} has no primary key")
        _pk_cache[table] = [r[0] for r in rows]
    return _pk_cache[table]


def _table(name: str) -> sql.Composed:
    return sql.Identifier(SCHEMA, name)


def _object(columns: Iterable[str]) -> sql.Composed:
    """jsonb_build_object('c1', "c1", …) over the given columns."""
    pairs = [
        sql.SQL("{}, {}").format(sql.Literal(c), sql.Identifier(c))
        for c in sorted(columns)
    ]
    return sql.SQL("jsonb_build_object({})").format(sql.SQL(", ").join(pairs))


def _where_key(key: Key) -> tuple[sql.Composed, list[Any]]:
    cond = sql.SQL(" AND ").join(
        sql.SQL("{} = %s").format(sql.Identifier(c)) for c in key
    )
    return cond, list(key.values())


def _read(conn: psycopg.Connection, table: str, key: Key, columns: set[str]):
    """The row's columns as JSON, or None if the row is gone."""
    cond, params = _where_key(key)
    found = conn.execute(
        sql.SQL("SELECT {} FROM {} WHERE {}").format(
            _object(columns), _table(table), cond
        ),
        params,
    ).fetchone()
    return None if found is None else found[0]


def _find_all(conn: psycopg.Connection, d: Desired, natural: dict[str, Any]):
    """Primary keys of the rows whose natural key is natural, lowest first."""
    if not natural:
        raise ContractError(
            f"{d.target_table}: empty natural key for {d.source_record}"
        )
    pk = pk_columns(conn, d.target_table)
    cond = sql.SQL(" AND ").join(
        sql.SQL("{} IS NOT DISTINCT FROM %s").format(sql.Identifier(c)) for c in natural
    )
    found = conn.execute(
        sql.SQL("SELECT {} FROM {} WHERE {} ORDER BY {}").format(
            _object(pk),
            _table(d.target_table),
            cond,
            sql.SQL(", ").join(sql.Identifier(c) for c in pk),
        ),
        list(natural.values()),
    ).fetchall()
    return [row[0] for row in found]


def _find(conn: psycopg.Connection, d: Desired, natural: dict[str, Any]):
    """Primary key of the row whose natural key is natural (the lowest, if
    several have it), or None."""
    found = _find_all(conn, d, natural)
    return found[0] if found else None


def _label(d: Desired, key: Key) -> str:
    return f"{d.target_table} {json.dumps(key, ensure_ascii=False, sort_keys=True)}"


def _add_source(conn: psycopg.Connection, d: Desired, key: Key) -> None:
    conn.execute(
        "INSERT INTO ingest.load_source "
        "(source_table, source_record, target_table, part, target_key) "
        "VALUES (%s, %s, %s, %s, %s)",
        (d.source_table, d.source_record, d.target_table, d.part, Jsonb(key)),
    )


def _insert(conn: psycopg.Connection, d: Desired, source: dict[str, Any]) -> Key:
    pk = pk_columns(conn, d.target_table)
    columns = list(d.values)
    key, written = conn.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING {}, {}").format(
            _table(d.target_table),
            sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            sql.SQL(", ").join(sql.Placeholder() * len(columns)),
            _object(pk),
            _object(columns),
        ),
        [d.values[c] for c in columns],
    ).fetchone()
    # written is the row as stored (after defaults and triggers), so the next
    # run's edit check compares like with like.
    conn.execute(
        "INSERT INTO ingest.load_target "
        "(target_table, target_key, from_source, written) VALUES (%s, %s, %s, %s)",
        (d.target_table, Jsonb(key), Jsonb(source), Jsonb(written)),
    )
    _add_source(conn, d, key)
    _write_origin(conn, d, key)
    return key


# target table -> (origin table, its Airtable side table, the id column)
_ORIGINS = {
    "体現形": ("release_origin", "release_origin_airtable", "体現形_id"),
    "個別資料": ("item_origin", "item_origin_airtable", "個別資料_id"),
}


def _write_origin(conn: psycopg.Connection, d: Desired, key: Key) -> None:
    """A row the loader creates records what created it (design D22): the
    origin and the Airtable record, in the row's transaction. Adopting or
    updating a row writes none: it keeps the origin it has."""
    if d.target_table not in _ORIGINS:
        return
    origin, side, column = _ORIGINS[d.target_table]
    conn.execute(
        sql.SQL(
            "INSERT INTO {} ({}, source, originated_at) "
            "VALUES (%s, 'airtable_load', now())"
        ).format(sql.Identifier(origin), sql.Identifier(column)),
        (key["id"],),
    )
    conn.execute(
        sql.SQL(
            "INSERT INTO {} ({}, source_table, airtable_record) VALUES (%s, %s, %s)"
        ).format(sql.Identifier(side), sql.Identifier(column)),
        (key["id"], d.source_table, d.source_record),
    )


def _twin_disagrees(d: Desired, key: Key, report: Report, detail: str) -> None:
    report.add(
        Kind.TWIN_DISAGREES,
        d.source_table,
        d.source_record,
        target=_label(d, key),
        detail=detail,
    )


def _adopt(
    conn: psycopg.Connection, d: Desired, key: Key, source: dict, report: Report
) -> None:
    """Tie an existing row to this record; write nothing to the row.

    If another record already loaded the row (a twin) and gave other values,
    report it: the row keeps the first record's values.
    """
    current = _read(conn, d.target_table, key, set(d.values))
    created = conn.execute(
        "INSERT INTO ingest.load_target "
        "(target_table, target_key, from_source, written) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (target_table, target_key) DO NOTHING RETURNING true",
        (d.target_table, Jsonb(key), Jsonb(source), Jsonb(current)),
    ).fetchone()
    if created is None:
        (from_source,) = conn.execute(
            "SELECT from_source FROM ingest.load_target "
            "WHERE target_table = %s AND target_key = %s",
            (d.target_table, Jsonb(key)),
        ).fetchone()
        if from_source != source:
            _twin_disagrees(d, key, report, "another record loaded this row")
    _add_source(conn, d, key)


def _disagreeing_twins(
    conn: psycopg.Connection,
    d: Desired,
    key: Key,
    source: dict[str, Any],
    by_ref: dict[SourceRef, dict[str, Any]],
) -> list[str]:
    """Other records of this target, in this run, that want the same natural
    key as this source but other values.

    A twin wanting another natural key is not a disagreement: the row splits
    (D9.2). This source moves the row, and the twin relinks on its own turn
    (_leaves_shared_row) once the row has this source's key."""
    twins = conn.execute(
        "SELECT source_table, source_record, target_table, part "
        "FROM ingest.load_source WHERE target_table = %s AND target_key = %s "
        "AND (source_table, source_record, part) <> (%s, %s, %s) "
        "ORDER BY source_table, source_record, part",
        (d.target_table, Jsonb(key), d.source_table, d.source_record, d.part),
    ).fetchall()
    wanted = {c: source.get(c) for c in d.natural}
    return [
        f"{t[0]} {t[1]}"
        for t in twins
        if (ref := (t[0], t[1], t[2], t[3])) in by_ref
        and by_ref[ref] != source
        and {c: by_ref[ref].get(c) for c in d.natural} == wanted
    ]


def _refresh(
    conn: psycopg.Connection,
    d: Desired,
    key: Key,
    source: dict[str, Any],
    from_source: dict[str, Any],
    written: dict[str, Any],
    report: Report,
) -> Key:
    """Bring an unedited row in line with an Airtable change; returns its key.

    Primary-key columns are never rewritten (other rows may reference them, as
    巻 references edition_run): such a change is reported MOVED and the row is
    kept as it is."""
    update = {
        c: d.values[c]
        for c, v in source.items()
        if v != from_source.get(c)
        and c not in d.sticky
        and not (v is None and written.get(c) is not None and c not in d.clearable)
    }
    if pk_changed := sorted(c for c in update if c in key):
        report.add(
            Kind.MOVED,
            d.source_table,
            d.source_record,
            target=_label(d, key),
            detail="would change the primary key: " + ", ".join(pk_changed),
        )
        return key
    if any(c in d.natural for c in update):
        moved_to = {c: d.values[c] for c in d.natural}
        other = _find(conn, d, moved_to)
        if other is not None and other != key:
            report.add(
                Kind.MOVED,
                d.source_table,
                d.source_record,
                target=_label(d, key),
                detail="natural key now names another row",
                candidates=_label(d, other),
            )
            return key
    if update:
        cond, params = _where_key(key)
        columns = list(update)
        (stored,) = conn.execute(
            sql.SQL("UPDATE {} SET {} WHERE {} RETURNING {}").format(
                _table(d.target_table),
                sql.SQL(", ").join(
                    sql.SQL("{} = %s").format(sql.Identifier(c)) for c in columns
                ),
                cond,
                _object(columns),
            ),
            [update[c] for c in columns] + params,
        ).fetchone()
        written = written | stored
    conn.execute(
        "UPDATE ingest.load_target "
        "SET from_source = %s, written = %s, written_at = now() "
        "WHERE target_table = %s AND target_key = %s",
        (Jsonb(source), Jsonb(written), d.target_table, Jsonb(key)),
    )
    return key


def _apply_unlinked(
    conn: psycopg.Connection, d: Desired, source: dict[str, Any], report: Report
) -> Key:
    """A source with no row: adopt the row its natural key names, or insert."""
    found = _find_all(conn, d, d.natural)
    if not found:
        return _insert(conn, d, source)
    key = found[0]
    if len(found) > 1:
        # Adopt the lowest primary key, as before, but say so (issue #137).
        report.add(
            Kind.AMBIGUOUS_KEY,
            d.source_table,
            d.source_record,
            target=_label(d, key),
            detail=f"natural key names {len(found)} rows; adopted the first",
            candidates="; ".join(_label(d, k) for k in found),
        )
    _adopt(conn, d, key, source, report)
    return key


def _leaves_shared_row(
    conn: psycopg.Connection,
    d: Desired,
    key: Key,
    source: dict[str, Any],
    current: dict[str, Any],
    by_ref: dict[SourceRef, dict[str, Any]],
) -> bool:
    """Whether this source now wants another natural key than its row has,
    while another source of the row, in this run, still wants the row's."""
    here = {c: current.get(c) for c in d.natural}
    if {c: source.get(c) for c in d.natural} == here:
        return False
    others = conn.execute(
        "SELECT source_table, source_record, target_table, part "
        "FROM ingest.load_source WHERE target_table = %s AND target_key = %s "
        "AND (source_table, source_record, part) <> (%s, %s, %s)",
        (d.target_table, Jsonb(key), d.source_table, d.source_record, d.part),
    ).fetchall()
    return any(
        (ref := (t[0], t[1], t[2], t[3])) in by_ref
        and {c: by_ref[ref].get(c) for c in d.natural} == here
        for t in others
    )


def _unlink(conn: psycopg.Connection, d: Desired, key: Key) -> None:
    """Drop this source's link to key, and the row's ledger entry if no source
    is left. The row itself stays."""
    conn.execute(
        "DELETE FROM ingest.load_source WHERE source_table = %s "
        "AND source_record = %s AND target_table = %s AND part = %s",
        (d.source_table, d.source_record, d.target_table, d.part),
    )
    conn.execute(
        "DELETE FROM ingest.load_target AS t "
        "WHERE t.target_table = %s AND t.target_key = %s AND NOT EXISTS ("
        "SELECT 1 FROM ingest.load_source AS s "
        "WHERE s.target_table = t.target_table AND s.target_key = t.target_key)",
        (d.target_table, Jsonb(key)),
    )


def _apply_one(
    conn: psycopg.Connection,
    d: Desired,
    source: dict[str, Any],
    by_ref: dict[SourceRef, dict[str, Any]],
    report: Report,
) -> Key | None:
    linked = conn.execute(
        "SELECT s.target_key, t.from_source, t.written "
        "FROM ingest.load_source AS s "
        "INNER JOIN ingest.load_target AS t USING (target_table, target_key) "
        "WHERE s.source_table = %s AND s.source_record = %s "
        "AND s.target_table = %s AND s.part = %s",
        (d.source_table, d.source_record, d.target_table, d.part),
    ).fetchone()

    if linked is None:
        return _apply_unlinked(conn, d, source, report)

    key, from_source, written = linked
    current = _read(conn, d.target_table, key, set(written) | set(source))
    if current is None:
        report.add(
            Kind.KEPT_DELETED,
            d.source_table,
            d.source_record,
            target=_label(d, key),
            detail="deleted in Postgres; not recreated",
        )
        return None
    if _leaves_shared_row(conn, d, key, source, current, by_ref):
        _unlink(conn, d, key)
        return _apply_unlinked(conn, d, source, report)
    # A sticky column is the owner's once written: an edit to it is not one
    # that must hold back the rest of the row.
    edited = sorted(
        c for c, v in written.items() if c not in d.sticky and current.get(c) != v
    )
    if edited and all(
        c in d.adoptable and c in source and current.get(c) == source[c] for c in edited
    ):
        # Every edit is to an adoptable column and equals what this run
        # desires (the owner set a 同人誌's access point to name its first
        # circle, doujinshi-loads D7): the ledger takes it as written, and the
        # row is not reported again.
        written = written | {c: current.get(c) for c in edited}
        from_source = from_source | {c: source[c] for c in edited}
        conn.execute(
            "UPDATE ingest.load_target SET from_source = %s, written = %s, "
            "written_at = now() WHERE target_table = %s AND target_key = %s",
            (Jsonb(from_source), Jsonb(written), d.target_table, Jsonb(key)),
        )
        edited = []
    if edited:
        report.add(
            Kind.KEPT_EDITED,
            d.source_table,
            d.source_record,
            target=_label(d, key),
            detail="edited in Postgres: " + ", ".join(edited),
        )
        return key
    if source != from_source:
        # Twins share one from_source: refreshing from one that disagrees with
        # another would flip the row on every run.
        if others := _disagreeing_twins(conn, d, key, source, by_ref):
            _twin_disagrees(d, key, report, "disagrees with " + ", ".join(others))
            return key
        return _refresh(conn, d, key, source, from_source, written, report)
    return key


class ContractError(ValueError):
    """apply was given rows that break its contract (issue #137): the step
    fails as a whole, and the CLI reports it like a database error."""


def _checked(desired: Sequence[Desired]) -> list[Desired]:
    """desired without exact repeats. ContractError for an empty natural key,
    and for two rows of one (source_table, source_record, target_table, part)
    that differ: by_ref would keep the last silently."""
    first: dict[SourceRef, Desired] = {}
    out: list[Desired] = []
    for d in desired:
        if not d.natural:
            raise ContractError(
                f"{d.target_table}: empty natural key for {d.source_record}"
            )
        ref = (d.source_table, d.source_record, d.target_table, d.part)
        if ref not in first:
            first[ref] = d
            out.append(d)
        elif first[ref] != d:
            raise ContractError(f"duplicate source/target with other values: {ref}")
    return out


def apply(
    conn: psycopg.Connection, desired: Sequence[Desired], report: Report
) -> dict[SourceRef, Key]:
    """Insert, update or keep each desired row, in the given order.

    Returns (source_table, source_record, target_table, part) -> the target's
    primary key, for every row that exists (not for rows deleted in Postgres),
    and marks each such source record loaded in report (coverage D3).

    Raises ContractError (a ValueError) for a Desired with an empty natural
    key, and for two Desired with the same (source_table, source_record,
    target_table, part) and different values; identical repeats are folded.
    A natural key that names several rows adopts the lowest primary key and
    reports AMBIGUOUS_KEY.

    Contract: callers sort desired by Airtable record id, and every source of
    one target (twin records) passes the same values. Twins that want the same
    natural key but other values are reported as TWIN_DISAGREES and the row
    keeps what it has; an Airtable fix reaches the row once every twin in this
    run agrees on it.

    A source whose natural key leaves a shared row (a copy whose 巻次 was
    fixed) is relinked when another source of the row in this run still
    wants the row's natural key: its link is dropped (with the row's ledger
    entry if no source is left) and it is resolved afresh, adopting the row
    its new natural key names or inserting one. Otherwise the source refreshes
    the row in place. So a row whose sources each want a different key splits
    (D9.2): the first of them, in record order, moves the row to its key, and
    each later one, finding the row no longer has the key it wants while that
    first source does, relinks.

    Must run inside a transaction (autocommit off): the SET LOCALs below pin
    jsonb's rendering of timestamptz, interval and float8, so that comparisons
    do not depend on the session's settings.
    """
    conn.execute("SET LOCAL TimeZone = 'UTC'")
    conn.execute("SET LOCAL IntervalStyle = 'postgres'")
    conn.execute("SET LOCAL extra_float_digits = 1")
    desired = _checked(desired)
    sources = [{c: to_json(v) for c, v in d.values.items()} for d in desired]
    by_ref = {
        (d.source_table, d.source_record, d.target_table, d.part): source
        for d, source in zip(desired, sources, strict=True)
    }
    keys: dict[SourceRef, Key] = {}
    for d, source in zip(desired, sources, strict=True):
        key = _apply_one(conn, d, source, by_ref, report)
        if key is not None:
            keys[(d.source_table, d.source_record, d.target_table, d.part)] = key
            report.mark_loaded(d.source_table, d.source_record)
    return keys


def report_gone(
    conn: psycopg.Connection, source_table: str, seen: set[str], report: Report
) -> None:
    """Report every loaded record of source_table that Airtable no longer has."""
    rows = conn.execute(
        "SELECT source_record, "
        "string_agg(target_table || ' ' || target_key::text, '; ' "
        "ORDER BY target_table, part) "
        "FROM ingest.load_source WHERE source_table = %s "
        "GROUP BY source_record ORDER BY source_record",
        (source_table,),
    ).fetchall()
    for record, targets in rows:
        if record not in seen:
            report.add(
                Kind.GONE,
                source_table,
                record,
                target=targets,
                detail="gone from Airtable; kept in Postgres",
            )


def target_keys(
    conn: psycopg.Connection, source_table: str, target_table: str, part: str = ""
) -> dict[str, Key]:
    """Airtable record id -> primary key of the row it produced in target_table."""
    rows = conn.execute(
        "SELECT source_record, target_key FROM ingest.load_source "
        "WHERE source_table = %s AND target_table = %s AND part = %s",
        (source_table, target_table, part),
    ).fetchall()
    return {record: key for record, key in rows}


def unedited(
    conn: psycopg.Connection, source_table: str, target_table: str
) -> list[Key]:
    """Keys of the target_table rows with a ledger source of source_table whose
    managed columns still hold what the loaders last wrote: the rows a step
    may move. withdraw makes the same comparison. A row with no ledger entry
    (one the owner added) or one deleted in Postgres is never among them.
    (change doujinshi-loads, design D7)"""
    conn.execute("SET LOCAL TimeZone = 'UTC'")
    conn.execute("SET LOCAL IntervalStyle = 'postgres'")
    conn.execute("SET LOCAL extra_float_digits = 1")
    rows = conn.execute(
        "SELECT DISTINCT t.target_key, t.written "
        "FROM ingest.load_source AS s "
        "INNER JOIN ingest.load_target AS t USING (target_table, target_key) "
        "WHERE s.source_table = %s AND s.target_table = %s "
        "ORDER BY t.target_key",
        (source_table, target_table),
    ).fetchall()
    keys = []
    for key, written in rows:
        current = _read(conn, target_table, key, set(written))
        if current is not None and all(current.get(c) == v for c, v in written.items()):
            keys.append(key)
    return keys


def withdraw(
    conn: psycopg.Connection,
    source_table: str,
    target_table: str,
    in_scope: Callable[[str, str], bool],
    still_desired: set[tuple[str, str]],
    report: Report,
    silent: Callable[[str, str], bool] | None = None,
) -> int:
    """Withdraw the target_table rows records of this run stop giving.

    Looks at each ledger source of (source_table, target_table) for which
    in_scope(record, part) holds and whose (record, part) is not in
    still_desired. in_scope says both ends still load in this run: the
    record that holds the link list, and the record a part names, if any. A
    source out of scope (a record gone from Airtable or skipped) is never
    touched, and neither is a row with no ledger entry (one the owner added).
    For each such source:

    - another ledger source of the row remains: only this source is unlinked;
    - the row is gone (deleted in Postgres): its ledger entries are dropped;
    - the row's managed columns still hold what the loaders last wrote: the
      row is deleted, then its ledger entries, and reported LINK_REMOVED,
      unless silent(record, part) holds (a row the loader made itself, such
      as the 同人誌 stand-in circle's link, was never removed in Airtable);
    - otherwise, or when the row's modified_at is later than the ledger's
      written_at (a column no loader writes, such as notes, was edited), it
      is kept, with its ledger entries, and reported KEPT_EDITED.

    Returns the number of rows deleted. Callers run it before applying the
    new rows (a withdrawn link may block its replacement). Never commits.
    (change doujinshi, design D16; airtable-coverage-check D8)
    """
    conn.execute("SET LOCAL TimeZone = 'UTC'")
    conn.execute("SET LOCAL IntervalStyle = 'postgres'")
    conn.execute("SET LOCAL extra_float_digits = 1")
    rows = conn.execute(
        "SELECT s.source_record, s.part, s.target_key, t.written, t.written_at "
        "FROM ingest.load_source AS s "
        "INNER JOIN ingest.load_target AS t USING (target_table, target_key) "
        "WHERE s.source_table = %s AND s.target_table = %s "
        "ORDER BY s.source_record, s.part",
        (source_table, target_table),
    ).fetchall()
    (tracks_modified,) = conn.execute(
        "SELECT EXISTS (SELECT FROM information_schema.columns "
        "WHERE table_schema = %s AND table_name = %s AND column_name = 'modified_at')",
        (SCHEMA, target_table),
    ).fetchone()
    deleted = 0
    for record, part, key, written, written_at in rows:
        if (record, part) in still_desired or not in_scope(record, part):
            continue
        d = Desired(source_table, record, target_table, part, {}, {})
        # Read per source: an earlier source in this loop may have unlinked.
        (shared,) = conn.execute(
            "SELECT count(*) > 1 FROM ingest.load_source "
            "WHERE target_table = %s AND target_key = %s",
            (target_table, Jsonb(key)),
        ).fetchone()
        if shared:
            _unlink(conn, d, key)
            continue
        current = _read(conn, target_table, key, set(written))
        if current is None:
            _unlink(conn, d, key)
            continue
        edited = sorted(c for c, v in written.items() if current.get(c) != v)
        if (
            not edited
            and tracks_modified
            and _modified_since(conn, target_table, key, written_at)
        ):
            # A column no loader writes (notes) was edited: every loader
            # write sets written_at = now() in the transaction that writes
            # the row, and update_modified_at sets modified_at = now(), so
            # only a write from elsewhere leaves modified_at later.
            edited = ["modified_at"]
        if edited:
            report.add(
                Kind.KEPT_EDITED,
                source_table,
                record,
                target=_label(d, key),
                detail="withdrawn by Airtable; edited in Postgres: "
                + ", ".join(edited),
            )
            continue
        cond, params = _where_key(key)
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE {}").format(_table(target_table), cond),
            params,
        )
        _unlink(conn, d, key)
        if silent is None or not silent(record, part):
            report.add(
                Kind.LINK_REMOVED,
                source_table,
                record,
                target=_label(d, key),
                detail="removed in Airtable",
            )
        deleted += 1
    return deleted


def _modified_since(
    conn: psycopg.Connection, table: str, key: Key, written_at: Any
) -> bool:
    """Whether the row was modified after the loaders last wrote it
    (airtable-coverage-check, final review I1)."""
    cond, params = _where_key(key)
    found = conn.execute(
        sql.SQL("SELECT modified_at > %s FROM {} WHERE {}").format(_table(table), cond),
        [written_at, *params],
    ).fetchone()
    return found is not None and found[0] is True


def repoint(
    conn: psycopg.Connection, target_table: str, old_keys: list[Key], new_key: Key
) -> None:
    """Point the ledger rows of old_keys' rows at new_key's row instead (a
    receipt that replaced loaded purchases, change receipt-details D21).

    Every load_source row of an old key moves to the new key, so the next run
    finds its record's row. load_target keeps one row for the new key: the
    first old key's (in the order given) when the new key has none yet; the
    other old keys' rows are deleted once their sources have moved (several
    old keys collapsing onto one would collide on load_target's primary key).
    The kept row's `written` is refreshed from the new row, so the next run
    does not take the new row's values for an edit made in Postgres. Never
    commits."""
    conn.execute("SET LOCAL TimeZone = 'UTC'")
    conn.execute("SET LOCAL IntervalStyle = 'postgres'")
    conn.execute("SET LOCAL extra_float_digits = 1")
    olds = [Jsonb(k) for k in old_keys if k != new_key]
    if not olds:
        return
    targets = {
        json.dumps(key, sort_keys=True): (from_source, written)
        for key, from_source, written in conn.execute(
            "SELECT target_key, from_source, written FROM ingest.load_target"
            " WHERE target_table = %s AND target_key = ANY(%s::jsonb[])",
            (target_table, olds),
        )
    }
    kept = next(
        (
            targets[k]
            for k in (json.dumps(o, sort_keys=True) for o in old_keys)
            if k in targets
        ),
        None,
    )
    if kept is not None:
        conn.execute(
            "INSERT INTO ingest.load_target"
            " (target_table, target_key, from_source, written) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (target_table, target_key) DO NOTHING",
            (target_table, Jsonb(new_key), Jsonb(kept[0]), Jsonb(kept[1])),
        )
    conn.execute(
        "UPDATE ingest.load_source SET target_key = %s"
        " WHERE target_table = %s AND target_key = ANY(%s::jsonb[])",
        (Jsonb(new_key), target_table, olds),
    )
    conn.execute(
        "DELETE FROM ingest.load_target"
        " WHERE target_table = %s AND target_key = ANY(%s::jsonb[])",
        (target_table, olds),
    )
    found = conn.execute(
        "SELECT written FROM ingest.load_target"
        " WHERE target_table = %s AND target_key = %s",
        (target_table, Jsonb(new_key)),
    ).fetchone()
    if found is None:
        return
    current = _read(conn, target_table, new_key, set(found[0]))
    conn.execute(
        "UPDATE ingest.load_target SET written = %s, written_at = now()"
        " WHERE target_table = %s AND target_key = %s",
        (Jsonb(current), target_table, Jsonb(new_key)),
    )
