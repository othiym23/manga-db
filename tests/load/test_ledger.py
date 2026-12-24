"""The ledger writer: re-runs keep edits made in Postgres (spec ingestion/
airtable-loaders, "Re-runs keep edits made in Postgres"; design decision 1)."""

from datetime import UTC, date, datetime
from decimal import Decimal

import psycopg
import psycopg.errors
import pytest
from psycopg.types.json import Jsonb

import ledger
from ledger import Desired, apply, pk_columns, report_gone, target_keys
from report import Kind, Report

pytestmark = pytest.mark.docker

SRC = "出版社"
REC_A = "rec" + "A".rjust(14, "0")
REC_B = "rec" + "B".rjust(14, "0")
REC_C = "rec" + "C".rjust(14, "0")

LEDGER_TABLES = [
    ("public", "出版社"),
    ("ingest", "load_target"),
    ("ingest", "load_source"),
]


def pub(record, native, english="Shueisha", country="jp", sticky=frozenset()):
    return Desired(
        source_table=SRC,
        source_record=record,
        target_table="出版社",
        part="",
        natural={"native_name": native},
        values={"native_name": native, "english_name": english, "country": country},
        sticky=sticky,
    )


def run(dsn, desired):
    report = Report()
    with psycopg.connect(dsn) as conn:
        keys = apply(conn, desired, report)
        conn.commit()
    return keys, report


def row(dsn, native):
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            'SELECT id, native_name, english_name, country::text FROM "出版社" '
            "WHERE native_name = %s",
            (native,),
        ).fetchone()


def counters(conn, tables=LEDGER_TABLES):
    """Rows inserted, updated and deleted in this transaction, per table."""
    rows = conn.execute(
        "SELECT schemaname, relname, n_tup_ins, n_tup_upd, n_tup_del "
        "FROM pg_stat_xact_user_tables"
    ).fetchall()
    found = {(r[0], r[1]): r[2:] for r in rows}
    return {t: found.get(t, (0, 0, 0)) for t in tables}


def kinds(report):
    return [(i.kind, i.source_record) for i in report.items]


def test_rerun_without_changes_is_noop(migrated_db):
    desired = [pub(REC_A, "集英社"), pub(REC_B, "講談社", "Kodansha")]
    with psycopg.connect(migrated_db) as conn:
        first = Report()
        keys1 = apply(conn, desired, first)
        # The counters see this transaction's writes: the check below is not vacuous.
        assert counters(conn)[("public", "出版社")][0] == 2
        assert counters(conn)[("ingest", "load_target")][0] == 2
        assert counters(conn)[("ingest", "load_source")][0] == 2
        conn.commit()
    with psycopg.connect(migrated_db) as conn:
        second = Report()
        keys2 = apply(conn, desired, second)
        assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}
        conn.commit()
    assert first.items == [] and second.items == []
    assert keys1 == keys2
    assert set(keys1) == {
        (SRC, REC_A, "出版社", ""),
        (SRC, REC_B, "出版社", ""),
    }
    assert keys1[(SRC, REC_A, "出版社", "")] == {"id": row(migrated_db, "集英社")[0]}


def test_airtable_fix_reaches_untouched_row(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社", "Shueisya")])
    _, report = run(migrated_db, [pub(REC_A, "集英社", "Shueisha")])
    assert row(migrated_db, "集英社")[2] == "Shueisha"
    assert report.items == []
    # Both snapshots now hold the fix: a third run is a no-op.
    with psycopg.connect(migrated_db) as conn:
        apply(conn, [pub(REC_A, "集英社", "Shueisha")], Report())
        assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}


def test_edit_in_postgres_survives(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社", "Shueisya")])
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            """UPDATE "出版社" SET english_name = 'SHUEISHA Inc.' """
            "WHERE native_name = '集英社'"
        )
    _, report = run(migrated_db, [pub(REC_A, "集英社", "Shueisha")])
    assert row(migrated_db, "集英社")[2] == "SHUEISHA Inc."
    assert kinds(report) == [(Kind.KEPT_EDITED, REC_A)]


def test_row_deleted_in_postgres_stays_deleted(migrated_db):
    _, first = run(migrated_db, [pub(REC_A, "集英社")])
    assert (SRC, REC_A) in first.loaded
    with psycopg.connect(migrated_db) as conn:
        conn.execute("""DELETE FROM "出版社" WHERE native_name = '集英社'""")
    keys, report = run(migrated_db, [pub(REC_A, "集英社")])
    assert row(migrated_db, "集英社") is None
    assert kinds(report) == [(Kind.KEPT_DELETED, REC_A)]
    assert keys == {}
    assert report.loaded == set()  # KEPT_DELETED: the row no longer exists


def test_new_record_is_inserted_on_rerun(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社")])
    keys, report = run(
        migrated_db, [pub(REC_A, "集英社"), pub(REC_B, "講談社", "Kodansha")]
    )
    assert row(migrated_db, "講談社")[2] == "Kodansha"
    assert report.items == []
    assert keys[(SRC, REC_B, "出版社", "")] == {"id": row(migrated_db, "講談社")[0]}


def test_state_lives_in_database(migrated_db, tmp_path, monkeypatch):
    run(migrated_db, [pub(REC_A, "集英社")])
    monkeypatch.chdir(tmp_path)
    with psycopg.connect(migrated_db) as conn:
        report = Report()
        apply(conn, [pub(REC_A, "集英社")], report)
        assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}
    assert report.items == []
    assert list(tmp_path.iterdir()) == []


def test_empty_airtable_value_never_blanks_written(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社", "Shueisha")])
    # A loader step sets english_name and records it in written.
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            """UPDATE "出版社" SET english_name = 'Shueisha (NDL)' """
            "WHERE native_name = '集英社'"
        )
        conn.execute(
            "UPDATE ingest.load_target SET written = written || %s "
            "WHERE target_table = '出版社'",
            (Jsonb({"english_name": "Shueisha (NDL)"}),),
        )
    _, report = run(migrated_db, [pub(REC_A, "集英社", None, "us")])
    got = row(migrated_db, "集英社")
    assert got[2] == "Shueisha (NDL)"
    assert got[3] == "us"  # the rest of the Airtable change still lands
    assert report.items == []


def test_sticky_column_never_updated(migrated_db):
    sticky = frozenset({"english_name"})
    run(migrated_db, [pub(REC_A, "集英社", "Shueisha", sticky=sticky)])
    _, report = run(migrated_db, [pub(REC_A, "集英社", "Other", sticky=sticky)])
    assert row(migrated_db, "集英社")[2] == "Shueisha"
    assert report.items == []


def test_owner_edit_of_sticky_column_is_not_kept_edited(migrated_db):
    # A sticky column is the owner's after the first write: editing it in
    # Postgres must not freeze the rest of the row as KEPT_EDITED.
    sticky = frozenset({"english_name"})
    run(migrated_db, [pub(REC_A, "集英社", "Shueisha", sticky=sticky)])
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            """UPDATE "出版社" SET english_name = 'SHUEISHA Inc.' """
            "WHERE native_name = '集英社'"
        )
    _, report = run(
        migrated_db, [pub(REC_A, "集英社", "Shueisha", "us", sticky=sticky)]
    )
    got = row(migrated_db, "集英社")
    assert got[2] == "SHUEISHA Inc."  # the owner's edit stays
    assert got[3] == "us"  # a non-sticky Airtable change still lands
    assert report.items == []


def test_two_sources_one_target(migrated_db):
    desired = [pub(REC_A, "集英社"), pub(REC_B, "集英社")]
    keys, report = run(migrated_db, desired)
    with psycopg.connect(migrated_db) as conn:
        n_rows = conn.execute('SELECT count(*) FROM "出版社"').fetchone()[0]
        n_sources = conn.execute("SELECT count(*) FROM ingest.load_source").fetchone()[
            0
        ]
        n_targets = conn.execute("SELECT count(*) FROM ingest.load_target").fetchone()[
            0
        ]
    assert (n_rows, n_sources, n_targets) == (1, 2, 1)
    assert keys[(SRC, REC_A, "出版社", "")] == keys[(SRC, REC_B, "出版社", "")]
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        apply(conn, desired, Report())
        assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}


def english(dsn, native):
    return row(dsn, native)[2]


def test_disagreeing_twins_never_flip_the_row(migrated_db):
    # Twin records find one row by natural key but disagree on english_name.
    desired = [pub(REC_A, "集英社", "Shueisha"), pub(REC_B, "集英社", "SHUEISHA")]
    _, first = run(migrated_db, desired)
    assert english(migrated_db, "集英社") == "Shueisha"
    assert kinds(first) == [(Kind.TWIN_DISAGREES, REC_B)]
    for _ in range(2):
        with psycopg.connect(migrated_db) as conn:
            report = Report()
            apply(conn, desired, report)
            assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}
            conn.commit()
        assert english(migrated_db, "集英社") == "Shueisha"
        assert kinds(report) == [(Kind.TWIN_DISAGREES, REC_B)]


def test_agreeing_twins_take_an_airtable_fix(migrated_db):
    run(
        migrated_db,
        [pub(REC_A, "集英社", "Shueisya"), pub(REC_B, "集英社", "Shueisya")],
    )
    fixed = [pub(REC_A, "集英社", "Shueisha"), pub(REC_B, "集英社", "Shueisha")]
    _, report = run(migrated_db, fixed)
    assert english(migrated_db, "集英社") == "Shueisha"
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        apply(conn, fixed, Report())
        assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}


def test_timestamptz_compare_ignores_session_time_zone(migrated_db):
    created = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)

    def desired():
        d = pub(REC_A, "集英社")
        return [Desired(**{**d.__dict__, "values": d.values | {"created_at": created}})]

    with psycopg.connect(migrated_db) as conn:
        conn.execute("SET TimeZone = 'UTC'")
        apply(conn, desired(), Report())
        conn.commit()
    with psycopg.connect(migrated_db) as conn:
        conn.execute("SET TimeZone = 'Asia/Tokyo'")
        conn.commit()
        report = Report()
        apply(conn, desired(), report)
        assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}
    assert report.items == []


def test_existing_row_is_adopted_not_overwritten(migrated_db):
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            """INSERT INTO "出版社" (native_name, english_name) """
            "VALUES ('集英社', 'Hand-entered')"
        )
    _, report = run(migrated_db, [pub(REC_A, "集英社", "Shueisha")])
    assert row(migrated_db, "集英社")[2] == "Hand-entered"
    assert report.items == []
    # written is the row as found, so a re-run sees no edit and changes nothing.
    with psycopg.connect(migrated_db) as conn:
        report = Report()
        apply(conn, [pub(REC_A, "集英社", "Shueisha")], report)
        assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}
    assert report.items == []


def test_empty_natural_key_is_refused(migrated_db):
    # Issue #137: an SQL syntax error before.
    bare = Desired(SRC, REC_A, "出版社", "", {}, {"native_name": "集英社"})
    with pytest.raises(ledger.ContractError, match="empty natural key"):
        run(migrated_db, [bare])


def test_duplicate_refs_fold_when_equal_and_are_refused_when_they_differ(
    migrated_db,
):
    # Issue #137: the last value was kept silently.
    keys, report = run(migrated_db, [pub(REC_A, "集英社"), pub(REC_A, "集英社")])
    assert len(keys) == 1 and report.items == []
    with pytest.raises(ledger.ContractError, match="duplicate"):
        run(migrated_db, [pub(REC_A, "集英社"), pub(REC_A, "講談社")])
    assert row(migrated_db, "講談社") is None  # nothing was written


def test_ambiguous_natural_key_adopts_the_lowest_and_says_so(migrated_db):
    # Issue #137: _find took the lowest pk silently. english_name is no key
    # of 出版社, so this natural key names two rows.
    run(migrated_db, [pub(REC_A, "集英社", "Same"), pub(REC_B, "講談社", "Same")])
    twin = pub(REC_C, "集英社", "Same")
    twin = Desired(**{**twin.__dict__, "natural": {"english_name": "Same"}})
    keys, report = run(migrated_db, [twin])
    assert kinds(report) == [(Kind.AMBIGUOUS_KEY, REC_C)]
    assert keys[(SRC, REC_C, "出版社", "")] == {"id": row(migrated_db, "集英社")[0]}


def test_moved_natural_key_is_reported(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社"), pub(REC_B, "講談社", "Kodansha")])
    # REC_A's natural key now names the row REC_B produced.
    _, report = run(
        migrated_db, [pub(REC_A, "講談社"), pub(REC_B, "講談社", "Kodansha")]
    )
    assert kinds(report) == [(Kind.MOVED, REC_A)]
    assert row(migrated_db, "集英社") is not None
    assert row(migrated_db, "講談社")[2] == "Kodansha"


def test_natural_key_change_without_clash_is_updated(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社")])
    _, report = run(migrated_db, [pub(REC_A, "株式会社集英社")])
    assert row(migrated_db, "集英社") is None
    assert row(migrated_db, "株式会社集英社") is not None
    assert report.items == []


def test_gone_record_is_reported(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社"), pub(REC_B, "講談社", "Kodansha")])
    report = Report()
    with psycopg.connect(migrated_db) as conn:
        report_gone(conn, SRC, {REC_A}, report)
    assert kinds(report) == [(Kind.GONE, REC_B)]
    assert row(migrated_db, "講談社") is not None


def test_target_keys_reads_the_ledger(migrated_db):
    keys, _ = run(
        migrated_db,
        [pub(REC_A, "集英社"), pub(REC_B, "講談社", "Kodansha")],
    )
    with psycopg.connect(migrated_db) as conn:
        got = target_keys(conn, SRC, "出版社")
        assert target_keys(conn, SRC, "出版社", part="other") == {}
        assert target_keys(conn, "stores", "出版社") == {}
    assert got == {
        REC_A: keys[(SRC, REC_A, "出版社", "")],
        REC_B: keys[(SRC, REC_B, "出版社", "")],
    }


def test_pk_columns_reads_composite_keys_in_order(migrated_db):
    with psycopg.connect(migrated_db) as conn:
        assert pk_columns(conn, "出版社") == ["id"]
        assert pk_columns(conn, "edition_run") == ["表現形_id", "edition_type"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (date(2026, 12, 7), "2026-12-07"),
        (Decimal("1.50"), 1.5),
        (Decimal("3"), 3),
        (("a", "b"), ["a", "b"]),
        (None, None),
    ],
)
def test_json_normalizes_like_postgres(migrated_db, value, expected):
    assert ledger.to_json(value) == expected
    if isinstance(value, date | Decimal):
        # Postgres's own jsonb rendering of the same value, loaded back, agrees.
        with psycopg.connect(migrated_db) as conn:
            pg = conn.execute("SELECT to_jsonb(%s)", (value,)).fetchone()[0]
        assert ledger.to_json(value) == pg


def _run_desired(dsn, edition_type, expression):
    natural = {"表現形_id": expression, "edition_type": edition_type}
    d = Desired("作品", REC_A, "edition_run", "ja", natural, natural | {"既刊": 3})
    return run(dsn, [d])


def test_primary_key_change_is_moved_not_written(migrated_db):
    # edition_run's natural key is its primary key, which other rows (巻)
    # reference: the ledger never rewrites it, it reports MOVED and keeps the row.
    with psycopg.connect(migrated_db) as conn:
        (work,) = conn.execute(
            'INSERT INTO "著作" (title, "典拠形アクセス・ポイント") '
            "VALUES ('X', 'X') RETURNING id"
        ).fetchone()
        a, b = (
            conn.execute(
                'INSERT INTO "表現形" ("著作_id", language, "典拠形アクセス・ポイント") '
                "VALUES (%s, %s, %s) RETURNING id",
                (work, lang, f"X. {lang}"),
            ).fetchone()[0]
            for lang in ("ja", "en")
        )
        conn.commit()
    _run_desired(migrated_db, "単行本", a)
    old = {"表現形_id": a, "edition_type": "単行本"}
    for _ in range(2):
        keys, report = _run_desired(migrated_db, "新装版", b)
        assert kinds(report) == [(Kind.MOVED, REC_A)]
        assert "primary key" in report.items[0].detail
        assert keys == {("作品", REC_A, "edition_run", "ja"): old}
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            'SELECT "表現形_id", edition_type::text FROM edition_run'
        ).fetchall() == [(a, "単行本")]
        assert target_keys(conn, "作品", "edition_run", "ja") == {REC_A: old}


def test_source_leaving_a_shared_row_is_relinked(migrated_db):
    # REC_B's natural key changes while REC_A still wants the shared row.
    keys, _ = run(migrated_db, [pub(REC_A, "集英社"), pub(REC_B, "集英社")])
    shared = keys[(SRC, REC_A, "出版社", "")]
    moved = [pub(REC_A, "集英社"), pub(REC_B, "講談社")]
    keys, report = run(migrated_db, moved)
    assert report.items == []
    assert keys[(SRC, REC_A, "出版社", "")] == shared
    assert keys[(SRC, REC_B, "出版社", "")] != shared
    assert row(migrated_db, "集英社") is not None
    assert row(migrated_db, "講談社") is not None
    with psycopg.connect(migrated_db) as conn:
        assert target_keys(conn, SRC, "出版社") == {
            REC_A: shared,
            REC_B: keys[(SRC, REC_B, "出版社", "")],
        }
    with psycopg.connect(migrated_db) as conn:
        report = Report()
        apply(conn, moved, report)
        assert counters(conn) == {t: (0, 0, 0) for t in LEDGER_TABLES}
    assert report.items == []


def test_relinked_source_adopts_the_row_its_key_names(migrated_db):
    run(
        migrated_db,
        [pub(REC_A, "集英社"), pub(REC_B, "集英社"), pub(REC_C, "講談社")],
    )
    keys, report = run(
        migrated_db,
        [pub(REC_A, "集英社"), pub(REC_B, "講談社"), pub(REC_C, "講談社")],
    )
    assert report.items == []
    assert keys[(SRC, REC_B, "出版社", "")] == keys[(SRC, REC_C, "出版社", "")]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute('SELECT count(*) FROM "出版社"').fetchone() == (2,)


def test_all_sources_leaving_together_refresh_in_place(migrated_db):
    keys, _ = run(migrated_db, [pub(REC_A, "集英社"), pub(REC_B, "集英社")])
    fixed = [pub(REC_A, "株式会社集英社"), pub(REC_B, "株式会社集英社")]
    new_keys, report = run(migrated_db, fixed)
    assert report.items == []
    assert new_keys == keys
    assert row(migrated_db, "集英社") is None
    assert row(migrated_db, "株式会社集英社") is not None


# ledger.withdraw: rows a record stops giving (change doujinshi, design D16).


def withdraw(dsn, seen, still_desired):
    report = Report()
    with psycopg.connect(dsn) as conn:
        deleted = ledger.withdraw(
            conn,
            SRC,
            "出版社",
            lambda record, part: record in seen,
            still_desired,
            report,
        )
        conn.commit()
    return deleted, report


def sources(dsn):
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            "SELECT source_record, part FROM ingest.load_source "
            "WHERE source_table = %s ORDER BY 1, 2",
            (SRC,),
        ).fetchall()


def target_rows(dsn):
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            "SELECT count(*) FROM ingest.load_target WHERE target_table = '出版社'"
        ).fetchone()[0]


def test_withdraw_deletes_an_unedited_row(migrated_db):
    keys, _ = run(migrated_db, [pub(REC_A, "集英社"), pub(REC_B, "講談社")])
    with psycopg.connect(migrated_db) as conn:
        unedited = ledger.unedited(conn, SRC, "出版社")
    assert sorted(k["id"] for k in unedited) == sorted(k["id"] for k in keys.values())
    deleted, report = withdraw(migrated_db, {REC_A, REC_B}, {(REC_B, "")})
    assert deleted == 1
    assert row(migrated_db, "集英社") is None
    assert row(migrated_db, "講談社") is not None
    assert sources(migrated_db) == [(REC_B, "")]
    assert target_rows(migrated_db) == 1
    (item,) = report.items
    assert item.kind is Kind.LINK_REMOVED and item.source_record == REC_A
    assert item.detail == "removed in Airtable"
    assert report.exit_status(False) == 0


def test_link_tables_are_leaves(migrated_db):
    # withdraw deletes rows of these tables, so nothing may reference them
    # (airtable-coverage-check D8).
    names = sorted(ledger.LINK_TABLES)
    with psycopg.connect(migrated_db) as conn:
        found = conn.execute(
            "SELECT relname FROM pg_class "
            "WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' "
            "AND relname = ANY(%s) ORDER BY relname",
            (names,),
        ).fetchall()
        referencing = conn.execute(
            "SELECT conname FROM pg_constraint WHERE contype = 'f' AND confrelid IN "
            "(SELECT oid FROM pg_class WHERE relname = ANY(%s) "
            "AND relnamespace = 'public'::regnamespace)",
            (names,),
        ).fetchall()
    assert sorted(r[0] for r in found) == names
    assert referencing == []


def test_withdraw_keeps_an_edited_row_and_reports_kept_edited(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社")])
    with psycopg.connect(migrated_db) as conn:
        conn.execute("""UPDATE "出版社" SET english_name = 'SHUEISHA'""")
    with psycopg.connect(migrated_db) as conn:
        # An edited row is fixed, not movable (doujinshi-loads D7).
        assert ledger.unedited(conn, SRC, "出版社") == []
    # Airtable now gives the edited value: a column that has not opted in to
    # adoption is still an edit (doujinshi-loads, fix round 1).
    _, report = run(migrated_db, [pub(REC_A, "集英社", english="SHUEISHA")])
    assert [i.kind for i in report.items] == [Kind.KEPT_EDITED]
    deleted, report = withdraw(migrated_db, {REC_A}, set())
    assert deleted == 0
    assert row(migrated_db, "集英社") is not None
    assert sources(migrated_db) == [(REC_A, "")]
    (item,) = report.items
    assert item.kind is Kind.KEPT_EDITED and item.source_record == REC_A
    assert item.detail == "withdrawn by Airtable; edited in Postgres: english_name"


def test_withdraw_ignores_a_record_not_seen(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社")])
    deleted, report = withdraw(migrated_db, set(), set())
    assert deleted == 0
    assert row(migrated_db, "集英社") is not None
    assert sources(migrated_db) == [(REC_A, "")]
    assert report.items == []


def test_withdraw_never_touches_a_row_without_ledger_entry(migrated_db):
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            """INSERT INTO "出版社" (native_name, english_name, country) """
            "VALUES ('小学館', 'Shogakukan', 'jp')"
        )
    deleted, report = withdraw(migrated_db, {REC_A}, set())
    assert deleted == 0
    assert row(migrated_db, "小学館") is not None
    assert report.items == []


def test_withdraw_keeps_a_row_another_source_still_gives(migrated_db):
    # Twins: two records load the same row.
    run(migrated_db, [pub(REC_A, "集英社"), pub(REC_B, "集英社")])
    deleted, report = withdraw(migrated_db, {REC_A, REC_B}, {(REC_B, "")})
    assert deleted == 0
    assert row(migrated_db, "集英社") is not None
    assert sources(migrated_db) == [(REC_B, "")]
    assert target_rows(migrated_db) == 1
    assert report.items == []


def test_withdraw_drops_entries_of_a_row_deleted_in_postgres(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社")])
    with psycopg.connect(migrated_db) as conn:
        conn.execute("""DELETE FROM "出版社" """)
    deleted, report = withdraw(migrated_db, {REC_A}, set())
    assert deleted == 0
    assert sources(migrated_db) == []
    assert target_rows(migrated_db) == 0
    assert report.items == []


def test_withdraw_looks_only_at_its_own_target_table(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社")])
    report = Report()
    with psycopg.connect(migrated_db) as conn:
        assert ledger.withdraw(conn, SRC, "シリーズ", {REC_A}, set(), report) == 0
        conn.commit()
    assert row(migrated_db, "集英社") is not None


def test_withdraw_deletes_a_row_all_its_sources_stop_giving(migrated_db):
    run(migrated_db, [pub(REC_A, "集英社"), pub(REC_B, "集英社")])
    deleted, report = withdraw(migrated_db, {REC_A, REC_B}, set())
    assert deleted == 1
    assert row(migrated_db, "集英社") is None
    assert sources(migrated_db) == []
    assert target_rows(migrated_db) == 0


def _credit_targets(dsn):
    """One 著作 with a ja 表現形 and three 巻, each with a 体現形 (M1-M3), plus
    a 個人: the targets a 関連 credit can move between."""
    with psycopg.connect(dsn) as conn:
        publisher = conn.execute(
            """INSERT INTO "出版社" (native_name, english_name) """
            "VALUES ('集英社', 'Shueisha') RETURNING id"
        ).fetchone()[0]
        work = conn.execute(
            'INSERT INTO "著作" (title, "典拠形アクセス・ポイント") '
            "VALUES ('X', 'X') RETURNING id"
        ).fetchone()[0]
        expr = conn.execute(
            'INSERT INTO "表現形" ("著作_id", language, "典拠形アクセス・ポイント") '
            "VALUES (%s, 'ja', 'X. ja') RETURNING id",
            (work,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO edition_run (\"表現形_id\", edition_type) VALUES (%s, '単行本')",
            (expr,),
        )
        manifestations = []
        for n in range(1, 4):
            volume = conn.execute(
                'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
                "VALUES (%s, '単行本', %s) RETURNING id",
                (expr, str(n)),
            ).fetchone()[0]
            manifestations.append(
                conn.execute(
                    'INSERT INTO "体現形" ("巻_id", "キャリア種別", "版表示", "出版社_id") '
                    "VALUES (%s, '冊子', '通常版', %s) RETURNING id",
                    (volume, publisher),
                ).fetchone()[0]
            )
        person = conn.execute(
            'INSERT INTO "個人" ("優先名称", "優先名称の読み", '
            '"優先名称_ローマ字読み形", "典拠形アクセス・ポイント") '
            "VALUES ('山田太郎', 'ヤマダタロウ', 'Yamada Taro', '山田太郎') RETURNING id"
        ).fetchone()[0]
        conn.commit()
    m1, m2, m3 = manifestations
    return {"work": work, "expr": expr, "person": person, "M1": m1, "M2": m2, "M3": m3}


def _credit(ids, clearable, **target):
    natural = {
        "個人_id": ids["person"],
        "関連指示子": "unknown",
        "著作_id": None,
        "表現形_id": None,
        "体現形_id": None,
    } | target
    return Desired(
        "作品", REC_A, "関連", f"{REC_A}:unknown", natural, natural, clearable=clearable
    )


CREDIT_TARGETS = frozenset({"著作_id", "表現形_id", "体現形_id"})


def _credit_rows(dsn):
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            'SELECT id, level::text, "著作_id", "体現形_id" FROM "関連"'
        ).fetchall()


def test_clearable_column_moves_credit_in_place(migrated_db):
    ids = _credit_targets(migrated_db)
    run(migrated_db, [_credit(ids, CREDIT_TARGETS, 著作_id=ids["work"])])
    (before,) = _credit_rows(migrated_db)
    _, report = run(migrated_db, [_credit(ids, CREDIT_TARGETS, 体現形_id=ids["M1"])])
    assert _credit_rows(migrated_db) == [(before[0], "体現形", None, ids["M1"])]
    assert report.items == []


def test_clearable_is_opt_in(migrated_db):
    # Without the flag the None never blanks 著作_id, so the UPDATE sets a
    # second target and 関連_target_check rejects it.
    ids = _credit_targets(migrated_db)
    run(migrated_db, [_credit(ids, frozenset(), 著作_id=ids["work"])])
    with pytest.raises(psycopg.errors.CheckViolation):
        run(migrated_db, [_credit(ids, frozenset(), 体現形_id=ids["M1"])])


CREDIT_TABLES = [("public", "関連"), *LEDGER_TABLES[1:]]


def _illustrator(ids, record, designator="挿絵者", notes=None, **target):
    """record's credit of ids["person"] on one target (D9.2's split cases)."""
    natural = {
        "個人_id": ids["person"],
        "関連指示子": designator,
        "著作_id": None,
        "表現形_id": None,
        "体現形_id": None,
    } | target
    return Desired(
        "作品",
        record,
        "関連",
        designator,
        natural,
        natural | {"notes": notes},
        clearable=CREDIT_TARGETS,
    )


def _split_rows(dsn):
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            'SELECT id, "表現形_id", "体現形_id" FROM "関連" ORDER BY "体現形_id"'
        ).fetchall()


def _assert_settled(dsn, desired):
    """A further apply reports nothing and writes nothing."""
    with psycopg.connect(dsn) as conn:
        report = Report()
        apply(conn, desired, report)
        assert counters(conn, CREDIT_TABLES) == {t: (0, 0, 0) for t in CREDIT_TABLES}
    assert report.items == []


def test_row_splits_when_sources_want_different_keys(migrated_db):
    ids = _credit_targets(migrated_db)
    records = (REC_A, REC_B, REC_C)
    run(migrated_db, [_illustrator(ids, r, 表現形_id=ids["expr"]) for r in records])
    ((original, _, _),) = _split_rows(migrated_db)
    split = [
        _illustrator(ids, r, 体現形_id=ids[m])
        for r, m in zip(records, ("M1", "M2", "M3"), strict=True)
    ]
    keys, report = run(migrated_db, split)
    assert report.items == []
    rows = _split_rows(migrated_db)
    assert [(e, m) for _, e, m in rows] == [
        (None, ids["M1"]),
        (None, ids["M2"]),
        (None, ids["M3"]),
    ]
    assert rows[0][0] == original
    assert keys[("作品", REC_A, "関連", "挿絵者")] == {"id": original}
    _assert_settled(migrated_db, split)


def test_split_with_copies_of_one_manifestation(migrated_db):
    # Review Focus 1: REC_A and REC_C are two copies of 巻 1, REC_B is 巻 2.
    ids = _credit_targets(migrated_db)
    records = (REC_A, REC_B, REC_C)
    run(migrated_db, [_illustrator(ids, r, 表現形_id=ids["expr"]) for r in records])
    split = [
        _illustrator(ids, r, 体現形_id=ids[m])
        for r, m in zip(records, ("M1", "M2", "M1"), strict=True)
    ]
    keys, report = run(migrated_db, split)
    assert report.items == []
    assert [(e, m) for _, e, m in _split_rows(migrated_db)] == [
        (None, ids["M1"]),
        (None, ids["M2"]),
    ]
    assert (
        keys[("作品", REC_A, "関連", "挿絵者")]
        == keys[("作品", REC_C, "関連", "挿絵者")]
        != keys[("作品", REC_B, "関連", "挿絵者")]
    )
    _assert_settled(migrated_db, split)


def test_twins_differing_only_in_values_still_disagree(migrated_db):
    ids = _credit_targets(migrated_db)
    run(
        migrated_db,
        [_illustrator(ids, r, 表現形_id=ids["expr"]) for r in (REC_A, REC_B)],
    )
    before = _split_rows(migrated_db)
    _, report = run(
        migrated_db,
        [
            _illustrator(ids, REC_A, notes="a", 体現形_id=ids["M1"]),
            _illustrator(ids, REC_B, notes="b", 体現形_id=ids["M1"]),
        ],
    )
    assert kinds(report) == [
        (Kind.TWIN_DISAGREES, REC_A),
        (Kind.TWIN_DISAGREES, REC_B),
    ]
    assert _split_rows(migrated_db) == before


def test_anthology_guest_moves_and_splits(migrated_db):
    # A guest's 著作 credit from 巻 1 (REC_A) and 巻 2 (REC_B) moves to each
    # volume's 体現形 once アンソロジー is ticked.
    ids = _credit_targets(migrated_db)
    run(
        migrated_db,
        [
            _illustrator(ids, r, designator="unknown", 著作_id=ids["work"])
            for r in (REC_A, REC_B)
        ],
    )
    ((original, _, _),) = _split_rows(migrated_db)
    guest = [
        _illustrator(ids, REC_A, designator="unknown", 体現形_id=ids["M1"]),
        _illustrator(ids, REC_B, designator="unknown", 体現形_id=ids["M2"]),
    ]
    keys, report = run(migrated_db, guest)
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            'SELECT id, level::text, "著作_id", "体現形_id" FROM "関連" ORDER BY id'
        ).fetchall() == [
            (original, "体現形", None, ids["M1"]),
            (keys[("作品", REC_B, "関連", "unknown")]["id"], "体現形", None, ids["M2"]),
        ]
    assert keys[("作品", REC_B, "関連", "unknown")]["id"] > original
