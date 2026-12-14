"""`load remove-moved`: delete the four 紙単行本 records moved to 同人誌 (change
doujinshi, design D17; spec ingestion/airtable-loaders, The four records moved
to 同人誌 are removed)."""

import csv

import psycopg
import pytest

import ledger
import remove_moved
from report import Report
from tests.load.test_load_volumes import manga, records, run, work

pytestmark = pytest.mark.docker

KISS = work("W1", "彼女のくちづけ 感染するリビドー")
ANOKO = work("W2", "あのこがわたしを女にする")
OTHER = work("W3", "宝石の国")
MOVED = [
    manga("M1", KISS, "1"),
    manga("M2", KISS, "2"),
    manga("M3", KISS, "3"),
    manga("M4", ANOKO, "1"),
]
KEEP = manga("M5", OTHER, "1")
TABLES = ["個別資料", "体現形", "巻", "表現形", "著作"]


def load(dsn, moved=MOVED):
    run(dsn, records([KISS, ANOKO, OTHER], [*moved, KEEP]))


def counts(dsn):
    with psycopg.connect(dsn) as conn:
        found = {
            t: conn.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in TABLES
        }
        found["load_source"] = conn.execute(
            "SELECT count(*) FROM ingest.load_source"
        ).fetchone()[0]
    return found


def removal(dsn, paper, works, apply, tmp_path):
    """Run the removal with the given Airtable 紙単行本 and 作品 records."""
    with psycopg.connect(dsn) as conn:
        status = remove_moved.run(
            conn, {"紙単行本": paper, "作品": works}, apply, tmp_path
        )
    (path,) = tmp_path.glob("remove-moved-*.csv")
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return status, rows


def titles(dsn):
    with psycopg.connect(dsn) as conn:
        return sorted(t for (t,) in conn.execute('SELECT title FROM "著作"').fetchall())


def test_dry_run_changes_nothing(migrated_db, tmp_path):
    load(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            "INSERT INTO isbn_lookup_attempt (体現形_id, attempted_at, outcome) "
            "SELECT m.id, now(), 'no-match' FROM \"体現形\" AS m "
            "JOIN ingest.load_source AS s ON s.target_table = '体現形' "
            "AND (s.target_key ->> 'id')::integer = m.id "
            "WHERE s.source_record = %s",
            (MOVED[0]["id"],),
        )
    before = counts(migrated_db)
    status, rows = removal(migrated_db, [KEEP], [OTHER], False, tmp_path)
    assert status == 0
    assert counts(migrated_db) == before
    deletes = {(r["table"]) for r in rows if r["action"] == "delete"}
    # Every dependent row the apply deletes is listed too.
    assert {*TABLES, "関連", "edition_run", "isbn_lookup_attempt"} <= deletes
    assert (
        sum(1 for r in rows if r["action"] == "delete" and r["table"] == "個別資料")
        == 4
    )


def test_apply_removes_rows_and_ledger_entries(migrated_db, tmp_path):
    load(migrated_db)
    before = counts(migrated_db)
    status, rows = removal(migrated_db, [KEEP], [OTHER], True, tmp_path)
    assert status == 0
    after = counts(migrated_db)
    assert after["個別資料"] == before["個別資料"] - 4
    assert after["巻"] == before["巻"] - 4
    assert titles(migrated_db) == ["宝石の国"]
    moved = [m["id"] for m in MOVED]
    with psycopg.connect(migrated_db) as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM ingest.load_source WHERE source_record = ANY(%s)",
                (moved,),
            ).fetchone()[0]
            == 0
        )
        assert (
            conn.execute(
                "SELECT count(*) FROM ingest.load_target AS t WHERE NOT EXISTS ("
                "SELECT 1 FROM ingest.load_source AS s "
                "WHERE s.target_table = t.target_table AND s.target_key = t.target_key)"
            ).fetchone()[0]
            == 0
        )
        report = Report()
        ledger.report_gone(conn, "紙単行本", {KEEP["id"]}, report)
        ledger.report_gone(conn, "作品", {OTHER["id"]}, report)
    assert report.items == []
    # The rest of the collection is untouched.
    assert after["個別資料"] == 1


def test_work_still_in_airtable_is_kept(migrated_db, tmp_path):
    load(migrated_db)
    status, rows = removal(migrated_db, [KEEP], [OTHER, ANOKO], True, tmp_path)
    assert status == 0
    assert titles(migrated_db) == ["あのこがわたしを女にする", "宝石の国"]
    with psycopg.connect(migrated_db) as conn:
        assert (
            conn.execute(
                'SELECT count(*) FROM "表現形" AS e JOIN "著作" AS w ON w.id = e."著作_id" '
                "WHERE w.title = 'あのこがわたしを女にする'"
            ).fetchone()[0]
            >= 1
        )
    (keep,) = [r for r in rows if r["action"] == "keep" and r["table"] == "著作"]
    assert "still in Airtable" in keep["detail"]


def test_record_still_in_airtable_refuses(migrated_db, tmp_path):
    load(migrated_db)
    before = counts(migrated_db)
    status, rows = removal(migrated_db, [KEEP, MOVED[0]], [OTHER], True, tmp_path)
    assert status == 1
    assert counts(migrated_db) == before
    assert [r["action"] for r in rows] == ["blocked"]


def test_not_four_refuses(migrated_db, tmp_path):
    load(migrated_db, MOVED[:3])
    before = counts(migrated_db)
    status, rows = removal(migrated_db, [KEEP], [OTHER], True, tmp_path)
    assert status == 1
    assert counts(migrated_db) == before
    assert "3" in rows[0]["detail"]


def test_unexpected_reference_refuses(migrated_db, tmp_path, capsys):
    load(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        conn.execute("""INSERT INTO "小売店" (id, title) VALUES (9001, 'まんだらけ')""")
        conn.execute("""INSERT INTO "購入" (id, "小売店_id") VALUES (9001, 9001)""")
        conn.execute(
            'INSERT INTO purchase_item ("購入_id", "個別資料_id") '
            'SELECT 9001, c.id FROM "個別資料" AS c '
            "JOIN ingest.load_source AS s ON s.target_table = '個別資料' "
            "AND (s.target_key ->> 'id')::integer = c.id "
            "WHERE s.source_record = %s",
            (MOVED[0]["id"],),
        )
    before = counts(migrated_db)
    status, rows = removal(migrated_db, [KEEP], [OTHER], True, tmp_path)
    assert status == 1
    assert counts(migrated_db) == before
    (blocked,) = [r for r in rows if r["action"] == "blocked"]
    assert blocked["table"] == "purchase_item"
    assert "purchase_item" in capsys.readouterr().err
