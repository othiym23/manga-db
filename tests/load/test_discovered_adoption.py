"""The loader adopts volumes discovery created instead of duplicating them
(spec ingestion/airtable-loaders, "Discovered volumes are adopted, not
duplicated"; design D11, openspec/changes/discovery-workers). Docker."""

import psycopg
import pytest
from tests.load.test_load_volumes import (
    AMAZON,
    ISBN,
    ITEM_QUERY,
    MANIFESTATION_QUERY,
    kinds,
    manga,
    records,
    rows,
    run,
    work,
)

from tests.load.conftest import rec
from report import Kind

pytestmark = pytest.mark.docker

W = work("W1", "宝石の国")
V7 = manga("V7", W, 7, "宝石の国７")


def discover(dsn: str, number: str, isbn: str) -> int:
    """Add 巻 number the way scripts/discover/create.create_volume does, beside
    the loaded 巻 7: 巻, 通常版 体現形 with the ISBN, its シリーズ, a pending
    個別資料. Returns the 体現形 id."""
    with psycopg.connect(dsn) as conn:
        expr, edition, publisher, adult, latest = conn.execute(
            'SELECT k."表現形_id", k.edition_type, t."出版社_id", t."成年コミック", '
            't.id FROM "巻" k JOIN "体現形" t ON t."巻_id" = k.id '
            "WHERE k.\"巻次\" = '7'"
        ).fetchone()
        kid = conn.execute(
            'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
            "VALUES (%s, %s, %s) RETURNING id",
            (expr, edition, number),
        ).fetchone()[0]
        tid = conn.execute(
            'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "版表示", '
            '"出版社_id", "成年コミック", release_date) '
            "VALUES (%s, '冊子', %s, '通常版', %s, %s, '2027-01-10') RETURNING id",
            (kid, isbn, publisher, adult),
        ).fetchone()[0]
        conn.execute(
            'INSERT INTO "体現形_シリーズ" ("体現形_id", "シリーズ_id") '
            'SELECT %s, "シリーズ_id" FROM "体現形_シリーズ" WHERE "体現形_id" = %s',
            (tid, latest),
        )
        cid = conn.execute(
            'INSERT INTO "個別資料" ("体現形_id", status) VALUES (%s, \'pending\') '
            "RETURNING id",
            (tid,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO release_origin (体現形_id, source, originated_at) "
            "VALUES (%s, 'discovery', now())",
            (tid,),
        )
        conn.execute(
            "INSERT INTO item_origin (個別資料_id, source, originated_at) "
            "VALUES (%s, 'discovery', now())",
            (cid,),
        )
        conn.commit()
    return tid


def seeded(dsn: str) -> int:
    """巻 7 loaded from Airtable, 巻 8 (ISBN) created by discovery."""
    run(dsn, records([W], [V7]))
    return discover(dsn, "8", ISBN)


def volume_8(dsn):
    manifestations = [r for r in rows(dsn, MANIFESTATION_QUERY) if r[0] == "8"]
    items = [r for r in rows(dsn, ITEM_QUERY) if r[0] == "8"]
    return manifestations, items


def snapshot(dsn):
    return (
        rows(dsn, 'SELECT * FROM "体現形" ORDER BY id'),
        rows(dsn, 'SELECT * FROM "個別資料" ORDER BY id'),
        rows(dsn, 'SELECT * FROM "体現形_シリーズ" ORDER BY "体現形_id"'),
        rows(
            dsn,
            "SELECT source_table, source_record, target_table, part, target_key "
            "FROM ingest.load_source ORDER BY 1, 2, 3, 4",
        ),
        rows(
            dsn,
            "SELECT target_table, target_key, from_source, written "
            "FROM ingest.load_target ORDER BY 1, 2::text",
        ),
    )


def test_record_without_isbn_adopts_discovered(migrated_db):
    # Scenario: A volume entered without an ISBN adopts the discovered one
    tid = seeded(migrated_db)
    v8 = manga("V8", W, 8, "宝石の国８", status="want")
    run(migrated_db, records([W], [V7, v8]))
    manifestations, items = volume_8(migrated_db)
    assert len(manifestations) == 1
    assert manifestations[0][4] == ISBN  # the discovered ISBN is kept
    assert [(i[2], i[3]) for i in items] == [(1, "want")]
    assert rows(
        migrated_db,
        'SELECT DISTINCT "体現形_id" FROM "個別資料" i JOIN "体現形" t '
        'ON t.id = i."体現形_id" JOIN "巻" k ON k.id = t."巻_id" '
        "WHERE k.\"巻次\" = '8'",
    ) == [(tid,)]
    # The ledger now holds both rows for the record.
    assert rows(
        migrated_db,
        "SELECT target_table FROM ingest.load_source "
        "WHERE source_record = %s AND target_table IN ('体現形', '個別資料') "
        "ORDER BY 1",
        (v8["id"],),
    ) == [("体現形",), ("個別資料",)]


def test_record_with_same_isbn_adopts_discovered_copy(migrated_db):
    # Scenario: A volume entered with the same ISBN adopts the discovered one
    tid = seeded(migrated_db)
    v8 = manga("V8", W, 8, "宝石の国８", status="purchased", **{"Amazon page": AMAZON})
    run(migrated_db, records([W], [V7, v8]))
    manifestations, items = volume_8(migrated_db)
    assert len(manifestations) == 1
    assert manifestations[0][4] == ISBN
    assert [(i[2], i[3]) for i in items] == [(1, "purchased")]
    assert rows(
        migrated_db, 'SELECT count(*) FROM "個別資料" WHERE "体現形_id" = %s', (tid,)
    ) == [(1,)]
    # An adopted volume keeps discovery as its origin, and the loader adds no
    # Airtable record to it
    assert rows(
        migrated_db,
        "SELECT 'release', source::text FROM release_origin WHERE 体現形_id = %s "
        "UNION ALL SELECT 'item', o.source::text FROM item_origin o "
        "JOIN 個別資料 c ON c.id = o.個別資料_id WHERE c.体現形_id = %s ORDER BY 1",
        (tid, tid),
    ) == [("item", "discovery"), ("release", "discovery")]
    assert rows(
        migrated_db,
        "SELECT count(*) FROM release_origin_airtable WHERE 体現形_id = %s",
        (tid,),
    ) == [(0,)]


def test_different_edition_not_adopted(migrated_db):
    # Scenario: A different edition is not adopted
    tid = seeded(migrated_db)
    before = rows(migrated_db, 'SELECT * FROM "体現形" WHERE id = %s', (tid,))
    copy_before = rows(
        migrated_db, 'SELECT * FROM "個別資料" WHERE "体現形_id" = %s', (tid,)
    )
    v8 = manga("V8", W, 8, "宝石の国８（特装版）", status="want")
    report = run(migrated_db, records([W], [V7, v8]))
    manifestations, items = volume_8(migrated_db)
    assert sorted((m[3], m[4]) for m in manifestations) == [
        ("特装版", None),
        ("通常版", ISBN),
    ]
    assert sorted((i[1], i[2], i[3]) for i in items) == [
        ("特装版", 1, "want"),
        ("通常版", 1, "pending"),
    ]
    assert rows(migrated_db, 'SELECT * FROM "体現形" WHERE id = %s', (tid,)) == before
    assert (
        rows(migrated_db, 'SELECT * FROM "個別資料" WHERE "体現形_id" = %s', (tid,))
        == copy_before
    )
    assert kinds(report, Kind.ADOPTED_DISCOVERED) == []


def test_adoption_reported(migrated_db):
    tid = seeded(migrated_db)
    v8 = manga("V8", W, 8, "宝石の国８", status="want")
    report = run(migrated_db, records([W], [V7, v8]))
    adopted = kinds(report, Kind.ADOPTED_DISCOVERED)
    assert len(adopted) == 1
    item = adopted[0]
    assert (item.source_table, item.source_record) == ("紙単行本", v8["id"])
    assert item.target == f'体現形 {{"id": {tid}}}'
    assert "copy 1" in item.detail
    assert ISBN in item.detail


def test_rerun_after_adoption_changes_nothing(migrated_db):
    seeded(migrated_db)
    v8 = manga("V8", W, 8, "宝石の国８", status="want")
    all_records = records([W], [V7, v8])
    run(migrated_db, all_records)
    before = snapshot(migrated_db)
    report = run(migrated_db, all_records)
    assert snapshot(migrated_db) == before
    assert kinds(report, Kind.ADOPTED_DISCOVERED) == []


def test_two_candidates_not_adopted(migrated_db):
    # Not exactly one discovery-created 体現形 with the same 出版社 and 版表示:
    # the record gets its own, as before.
    tid = seeded(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "版表示", '
            '"出版社_id", "成年コミック") SELECT "巻_id", "キャリア種別", '
            '\'9784063886153\', "版表示", "出版社_id", "成年コミック" '
            'FROM "体現形" WHERE id = %s',
            (tid,),
        )
        conn.commit()
    v8 = manga("V8", W, 8, "宝石の国８", status="want")
    report = run(migrated_db, records([W], [V7, v8]))
    manifestations, _ = volume_8(migrated_db)
    assert len(manifestations) == 3
    assert kinds(report, Kind.ADOPTED_DISCOVERED) == []
    # Issue #125: the record is not silently left unadopted.
    (line,) = kinds(report, Kind.DISCOVERY_REVIEW)
    assert line.source_record.endswith("V8")
    assert "2 discovery-created" in line.detail
    assert report.exit_status(allow_skips=False) == 0


def test_candidate_taken_by_another_edition_reported(migrated_db):
    # Two 出版社 records with one 会社名 load into one 出版社 row, but their
    # volumes are separate editions (the group key holds the Airtable 出版社
    # id), so two editions can ask for the same 巻, 出版社 and 版表示 and the
    # one discovery-created 体現形 (issue #125).
    tid = seeded(migrated_db)
    twin_pub = rec("PJ2", 会社名="講談社", Country="日本")
    twin_label = rec("LJ2", **{"spine text": "別KC", "出版社": [twin_pub["id"]]})
    first = manga("V8", W, 8, "宝石の国８", status="want")
    second = manga("V9", W, 8, "宝石の国８ 別", status="want", label=twin_label)
    data = records([W], [V7, first, second])
    data["出版社"] = [*data["出版社"], twin_pub]
    data["レーベル"] = [*data["レーベル"], twin_label]
    report = run(migrated_db, data)
    (adopted,) = kinds(report, Kind.ADOPTED_DISCOVERED)
    assert adopted.source_record.endswith("V8")
    (line,) = kinds(report, Kind.DISCOVERY_REVIEW)
    assert line.source_record.endswith("V9")
    assert f"体現形 {tid} was adopted by another edition" in line.detail
    assert report.exit_status(allow_skips=False) == 0
    manifestations, _ = volume_8(migrated_db)
    assert len(manifestations) == 2  # the adopted one and V9's own


def test_loaded_manifestation_not_adopted(migrated_db):
    # A 体現形 with a ledger source is a loaded row, never adopted as
    # discovered: a second record for 巻 7 without an ISBN is a copy (twin)
    # by the existing rules, and nothing is reported adopted.
    run(migrated_db, records([W], [V7]))
    twin = manga("V9", W, 7, "宝石の国７", status="want")
    report = run(migrated_db, records([W], [V7, twin]))
    assert kinds(report, Kind.ADOPTED_DISCOVERED) == []


def test_later_copy_joins_adopted_manifestation(migrated_db):
    # A second record for the adopted volume, entered later without an ISBN,
    # finds the adopted 体現形 by its ISBN instead of inserting another.
    seeded(migrated_db)
    v8 = manga("V8", W, 8, "宝石の国８", status="want")
    run(migrated_db, records([W], [V7, v8]))
    v8b = manga("V8B", W, 8, "宝石の国８", status="shelved")
    run(migrated_db, records([W], [V7, v8, v8b]))
    manifestations, items = volume_8(migrated_db)
    assert [m[4] for m in manifestations] == [ISBN]
    assert [(i[2], i[3]) for i in items] == [(1, "want"), (2, "shelved")]


def test_takeover_of_a_pending_copy_on_a_loaded_manifestation_reported(migrated_db):
    # A ledger-less pending copy (here hand-made) on an already-loaded 体現形
    # is taken over by a new Airtable copy of it: every takeover is reported.
    run(migrated_db, records([W], [V7]))
    with psycopg.connect(migrated_db) as conn:
        tid, number = conn.execute(
            'INSERT INTO "個別資料" ("体現形_id", status) '
            'SELECT t.id, \'pending\' FROM "体現形" t JOIN "巻" k ON k.id = t."巻_id" '
            'WHERE k."巻次" = \'7\' RETURNING "体現形_id", copy_number'
        ).fetchone()
        conn.commit()
    twin = manga("V9", W, 7, "宝石の国７", status="want")
    report = run(migrated_db, records([W], [V7, twin]))
    (line,) = kinds(report, Kind.ADOPTED_DISCOVERED)
    assert line.source_record == twin["id"]
    assert f"pending copy {number} " in line.detail
    assert "want" in line.detail
    statuses = rows(
        migrated_db,
        'SELECT copy_number, status FROM "個別資料" WHERE "体現形_id" = %s',
        (tid,),
    )
    assert len(statuses) == 2  # taken over, not a third copy
    assert (number, "want") in statuses


def _count_7(db):
    return rows(
        db,
        'SELECT t.id, t.isbn FROM "体現形" t JOIN "巻" k ON k.id = t."巻_id" '
        "WHERE k.\"巻次\" = '7' ORDER BY t.id",
    )


def test_new_copy_after_isbn_set_does_not_insert_parallel_manifestation(migrated_db):
    # Issue #126: load:isbn (or the owner) set the ISBN after the load; a new
    # copy record without one joins that 体現形.
    run(migrated_db, records([W], [V7]))
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            'UPDATE "体現形" SET isbn = %s WHERE "巻_id" IN '
            '(SELECT id FROM "巻" WHERE "巻次" = \'7\')',
            (ISBN,),
        )
        conn.commit()
    twin = manga("V9", W, 7, "宝石の国７", status="want")
    run(migrated_db, records([W], [V7, twin]))
    assert [r[1] for r in _count_7(migrated_db)] == [ISBN]


def test_replacement_record_after_isbn_set_finds_the_manifestation(migrated_db):
    # Issue #126: the loaded copy's record is gone and a new one stands in for
    # it, with no ISBN: exactly one 体現形 has its (巻, キャリア種別, 出版社,
    # 版表示), so it is that row, not a parallel one.
    run(migrated_db, records([W], [V7]))
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            'UPDATE "体現形" SET isbn = %s WHERE "巻_id" IN '
            '(SELECT id FROM "巻" WHERE "巻次" = \'7\')',
            (ISBN,),
        )
        conn.commit()
    fresh = manga("V9", W, 7, "宝石の国７", status="want")
    run(migrated_db, records([W], [fresh]))
    assert [r[1] for r in _count_7(migrated_db)] == [ISBN]


def _isbn_set_on_7(dsn):
    with psycopg.connect(dsn) as conn:
        conn.execute(
            'UPDATE "体現形" SET isbn = %s WHERE "巻_id" IN '
            '(SELECT id FROM "巻" WHERE "巻次" = \'7\')',
            (ISBN,),
        )
        conn.commit()


def _twin_publisher_records():
    """A second 出版社 record with V7's 会社名: one 出版社 row, but the
    Airtable id is part of the edition key, so its volumes are another
    edition of the same 巻, 出版社 and 版表示."""
    pub = rec("PJ2", 会社名="講談社", Country="日本")
    label = rec("LJ2", **{"spine text": "別KC", "出版社": [pub["id"]]})
    return pub, label


def test_row_owned_by_a_live_record_is_shared_not_paralleled(migrated_db):
    # Issue #126: the 体現形 with the ISBN is loaded from V7, still in
    # Airtable. V9 (ISBN-less, another edition of the same row's key) is a
    # twin of V7, as it was before the ISBN was set (ledger._adopt): it
    # shares the row, and no parallel 体現形 is inserted.
    run(migrated_db, records([W], [V7]))
    _isbn_set_on_7(migrated_db)
    pub, label = _twin_publisher_records()
    twin = manga("V9", W, 7, "宝石の国７ 別", status="want", label=label)
    data = records([W], [V7, twin])
    data["出版社"] = [*data["出版社"], pub]
    data["レーベル"] = [*data["レーベル"], label]
    run(migrated_db, data)
    assert [r[1] for r in _count_7(migrated_db)] == [ISBN]
    linked = rows(
        migrated_db,
        "SELECT source_record, target_key->>'id' FROM ingest.load_source "
        "WHERE target_table = '体現形' ORDER BY 1",
    )
    assert len({r[1] for r in linked if r[0].endswith(("V7", "V9"))}) == 1
    assert len(linked) == 2


def test_row_whose_record_is_gone_is_taken_by_the_replacement(migrated_db):
    # Issue #126: V7 is gone from Airtable (GONE, kept in Postgres); the new
    # ISBN-less record takes its 体現形, now the row's only live source.
    run(migrated_db, records([W], [V7]))
    _isbn_set_on_7(migrated_db)
    fresh = manga("V9", W, 7, "宝石の国７ 別", status="want")
    report = run(migrated_db, records([W], [fresh]))
    assert [r[1] for r in _count_7(migrated_db)] == [ISBN]
    assert [r.source_record for r in kinds(report, Kind.GONE)]
    linked = rows(
        migrated_db,
        "SELECT source_record FROM ingest.load_source "
        "WHERE target_table = '体現形' ORDER BY 1",
    )
    assert [r[0] for r in linked if r[0].endswith("V9")]
