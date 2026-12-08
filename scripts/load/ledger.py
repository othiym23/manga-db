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
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from report import Kind, Report

SCHEMA = "public"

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
    sticky: frozenset[str] = field(default=frozenset())  # written once only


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


def _find(conn: psycopg.Connection, d: Desired, natural: dict[str, Any]):
    """Primary key of a row whose natural key is natural, or None."""
    pk = pk_columns(conn, d.target_table)
    cond = sql.SQL(" AND ").join(
        sql.SQL("{} IS NOT DISTINCT FROM %s").format(sql.Identifier(c)) for c in natural
    )
    found = conn.execute(
        sql.SQL("SELECT {} FROM {} WHERE {} ORDER BY {} LIMIT 1").format(
            _object(pk),
            _table(d.target_table),
            cond,
            sql.SQL(", ").join(sql.Identifier(c) for c in pk),
        ),
        list(natural.values()),
    ).fetchone()
    return None if found is None else found[0]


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
    return key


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
    """Other records of this target, in this run, whose values differ."""
    twins = conn.execute(
        "SELECT source_table, source_record, target_table, part "
        "FROM ingest.load_source WHERE target_table = %s AND target_key = %s "
        "AND (source_table, source_record, part) <> (%s, %s, %s) "
        "ORDER BY source_table, source_record, part",
        (d.target_table, Jsonb(key), d.source_table, d.source_record, d.part),
    ).fetchall()
    return [
        f"{t[0]} {t[1]}"
        for t in twins
        if (ref := (t[0], t[1], t[2], t[3])) in by_ref and by_ref[ref] != source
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
    """Bring an unedited row in line with an Airtable change; returns the
    row's primary key, which changes when a natural-key column is part of it
    (edition_run): the ledger then moves to the new key."""
    update = {
        c: d.values[c]
        for c, v in source.items()
        if v != from_source.get(c)
        and c not in d.sticky
        and not (v is None and written.get(c) is not None)
    }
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
        stored, new_key = conn.execute(
            sql.SQL("UPDATE {} SET {} WHERE {} RETURNING {}, {}").format(
                _table(d.target_table),
                sql.SQL(", ").join(
                    sql.SQL("{} = %s").format(sql.Identifier(c)) for c in columns
                ),
                cond,
                _object(columns),
                _object(pk_columns(conn, d.target_table)),
            ),
            [update[c] for c in columns] + params,
        ).fetchone()
        written = written | stored
        if new_key != key:
            _rekey(conn, d.target_table, key, new_key)
            key = new_key
    conn.execute(
        "UPDATE ingest.load_target "
        "SET from_source = %s, written = %s, written_at = now() "
        "WHERE target_table = %s AND target_key = %s",
        (Jsonb(source), Jsonb(written), d.target_table, Jsonb(key)),
    )
    return key


def _rekey(conn: psycopg.Connection, table: str, old: Key, new: Key) -> None:
    """Point the ledger at a row whose primary key was updated."""
    conn.execute(
        "INSERT INTO ingest.load_target "
        "(target_table, target_key, from_source, written, written_at) "
        "SELECT target_table, %s, from_source, written, written_at "
        "FROM ingest.load_target WHERE target_table = %s AND target_key = %s",
        (Jsonb(new), table, Jsonb(old)),
    )
    conn.execute(
        "UPDATE ingest.load_source SET target_key = %s "
        "WHERE target_table = %s AND target_key = %s",
        (Jsonb(new), table, Jsonb(old)),
    )
    conn.execute(
        "DELETE FROM ingest.load_target WHERE target_table = %s AND target_key = %s",
        (table, Jsonb(old)),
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
        key = _find(conn, d, d.natural)
        if key is None:
            return _insert(conn, d, source)
        _adopt(conn, d, key, source, report)
        return key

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
    edited = sorted(c for c, v in written.items() if current.get(c) != v)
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


def apply(
    conn: psycopg.Connection, desired: Sequence[Desired], report: Report
) -> dict[SourceRef, Key]:
    """Insert, update or keep each desired row, in the given order.

    Returns (source_table, source_record, target_table, part) -> the target's
    primary key, for every row that exists (not for rows deleted in Postgres).

    Contract: callers sort desired by Airtable record id, and every source of
    one target (twin records) passes the same values. Twins that disagree are
    reported as TWIN_DISAGREES and the row keeps what it has; an Airtable fix
    reaches the row once every twin in this run agrees on it.

    Must run inside a transaction (autocommit off): the SET LOCALs below pin
    jsonb's rendering of timestamptz, interval and float8, so that comparisons
    do not depend on the session's settings.
    """
    conn.execute("SET LOCAL TimeZone = 'UTC'")
    conn.execute("SET LOCAL IntervalStyle = 'postgres'")
    conn.execute("SET LOCAL extra_float_digits = 1")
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
