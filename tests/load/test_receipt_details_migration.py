"""Migration 20261219000100 gives existing rows the origin the database shows.

Applies the migrations before it, writes one row by each old path, in one
transaction each as the old writers did, then applies the rest through
scripts/deploy/migrate.py and reads each row's origin (change
receipt-details, design D22; spec catalog/provenance: "A discovered volume
before origins", "Twin records", "A row nothing accounts for").
"""

import json
import secrets
import shutil
import subprocess
import uuid

import psycopg
import pytest

from tests.load.conftest import REPO, deploy_conftest

pytestmark = pytest.mark.docker

NEW = "20261219000100_origins.sql"


def _isbn(stem: str) -> str:
    """The ISBN-13 of a 12-digit stem, with its check digit."""
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(stem))
    return stem + str((10 - total % 10) % 10)


DISCOVERED = _isbn("978404000001")
ADOPTED = _isbn("978404000002")
ADDED = _isbn("978404000003")
LOADED = _isbn("978404000004")


def _discover(conn: psycopg.Connection, volume: str, isbn: str) -> tuple[int, int]:
    """create_volume's inserts, in one transaction; returns (体現形, 個別資料)."""
    with conn.transaction():
        kid = conn.execute(
            "INSERT INTO 巻 (表現形_id, edition_type, 巻次) "
            "VALUES (1, '単行本', %s) RETURNING id",
            (volume,),
        ).fetchone()[0]
        tid = conn.execute(
            "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 版表示, 出版社_id) "
            "VALUES (%s, '冊子', %s, '通常版', 1) RETURNING id",
            (kid, isbn),
        ).fetchone()[0]
        cid = conn.execute(
            "INSERT INTO 個別資料 (体現形_id, status) VALUES (%s, 'pending') RETURNING id",
            (tid,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO seen_identifier (source_kind, identifier) "
            "VALUES ('ndl_search', %s) ON CONFLICT DO NOTHING",
            (isbn,),
        )
    return tid, cid


def _ledger(conn: psycopg.Connection, table: str, row_id: int, records: list[str]):
    """The loader's ledger rows naming one target row."""
    key = json.dumps({"id": row_id})
    conn.execute(
        "INSERT INTO ingest.load_target (target_table, target_key, from_source, written) "
        "VALUES (%s, %s::jsonb, '{}', '{}')",
        (table, key),
    )
    for record in records:
        conn.execute(
            "INSERT INTO ingest.load_source "
            "(source_table, source_record, target_table, target_key) "
            "VALUES ('紙単行本', %s, %s, %s::jsonb)",
            (record, table, key),
        )


def _seed_old_world(conn: psycopg.Connection) -> dict[str, int]:
    """One row by each old path; returns their ids by name."""
    ids: dict[str, int] = {}
    with conn.transaction():
        conn.execute(
            "INSERT INTO 出版社 (id, native_name, english_name) VALUES (1, '角川', 'Kadokawa')"
        )
        conn.execute(
            "INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (1, '由来', '由来')"
        )
        conn.execute(
            "INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) "
            "VALUES (1, 1, 'ja', true, '由来. ja')"
        )
        conn.execute(
            "INSERT INTO edition_run (表現形_id, edition_type) VALUES (1, '単行本')"
        )
        ids["store"] = conn.execute(
            "INSERT INTO 小売店 (title) VALUES ('とらのあな') RETURNING id"
        ).fetchone()[0]

    # A discovered volume (create_volume).
    ids["discovered_release"], ids["discovered_item"] = _discover(conn, "1", DISCOVERED)

    # A discovered volume the loader then adopted (named in the ledger).
    ids["adopted_release"], ids["adopted_item"] = _discover(conn, "2", ADOPTED)
    with conn.transaction():
        _ledger(conn, "体現形", ids["adopted_release"], ["recADOPTEDRELEASE"])
        _ledger(conn, "個別資料", ids["adopted_item"], ["recADOPTEDITEM000"])

    # A processed add (apply_add, the old function).
    with conn.transaction():
        ids["add"] = conn.execute(
            "INSERT INTO shop_add (op_id, isbn) VALUES (%s, %s) RETURNING id",
            (uuid.uuid4(), ADDED),
        ).fetchone()[0]
    with conn.transaction():
        ids["added_item"] = conn.execute(
            "SELECT apply_add(%s, %s::jsonb)",
            (ids["add"], json.dumps({"著作_id": 1, "巻次": "3", "出版社_id": 1})),
        ).fetchone()[0]
    ids["added_release"] = conn.execute(
        "SELECT 体現形_id FROM 個別資料 WHERE id = %s", (ids["added_item"],)
    ).fetchone()[0]

    # A ledger-loaded 体現形 and copy, each from twin records.
    with conn.transaction():
        kid = conn.execute(
            "INSERT INTO 巻 (表現形_id, edition_type, 巻次) "
            "VALUES (1, '単行本', '4') RETURNING id"
        ).fetchone()[0]
        ids["loaded_release"] = conn.execute(
            "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 版表示, 出版社_id) "
            "VALUES (%s, '冊子', %s, '通常版', 1) RETURNING id",
            (kid, LOADED),
        ).fetchone()[0]
        ids["loaded_item"] = conn.execute(
            "INSERT INTO 個別資料 (体現形_id, status) VALUES (%s, 'shelved') RETURNING id",
            (ids["loaded_release"],),
        ).fetchone()[0]
        _ledger(
            conn,
            "体現形",
            ids["loaded_release"],
            ["recTWINRELEASE001", "recTWINRELEASE002"],
        )
        _ledger(
            conn,
            "個別資料",
            ids["loaded_item"],
            ["recTWINITEM000001", "recTWINITEM000002"],
        )

    # A board purchase whose ISBN line made a second copy (record_purchase).
    with conn.transaction():
        conn.execute(
            "SELECT record_purchase(%s, %s, now(), %s::jsonb)",
            (
                uuid.uuid4(),
                ids["store"],
                json.dumps([{"isbn": LOADED, "price_jpy": 700}]),
            ),
        )
    ids["checkout_item"] = conn.execute(
        "SELECT id FROM 個別資料 WHERE 体現形_id = %s AND id <> %s",
        (ids["loaded_release"], ids["loaded_item"]),
    ).fetchone()[0]

    # A 体現形 made by hand.
    with conn.transaction():
        kid = conn.execute(
            "INSERT INTO 巻 (表現形_id, edition_type, 巻次) "
            "VALUES (1, '単行本', '5') RETURNING id"
        ).fetchone()[0]
        ids["hand_release"] = conn.execute(
            "INSERT INTO 体現形 (巻_id, キャリア種別, 版表示, 出版社_id) "
            "VALUES (%s, '冊子', '通常版', 1) RETURNING id",
            (kid,),
        ).fetchone()[0]
    return ids


def _origins(conn: psycopg.Connection) -> dict[tuple[str, int], tuple]:
    """Every origin as (source, side rows), keyed by (level, row id); each
    checked to be written by the migration at its row's created_at."""
    rows = conn.execute(
        """
        SELECT 'release', o.体現形_id, o.source::text,
            o.created_by = 'migration' AND o.created_via = 'migration'
                AND o.originated_at = t.created_at,
            array(SELECT a.source_table || ':' || a.airtable_record
                  FROM release_origin_airtable AS a
                  WHERE a.体現形_id = o.体現形_id ORDER BY 1),
            (SELECT s.shop_add_id FROM release_origin_shop_add AS s
             WHERE s.体現形_id = o.体現形_id),
            EXISTS (SELECT 1 FROM release_origin_harvest AS h WHERE h.体現形_id = o.体現形_id)
            OR EXISTS (SELECT 1 FROM release_origin_search AS s WHERE s.体現形_id = o.体現形_id)
        FROM release_origin AS o
        INNER JOIN 体現形 AS t ON o.体現形_id = t.id
        UNION ALL
        SELECT 'item', o.個別資料_id, o.source::text,
            o.created_by = 'migration' AND o.created_via = 'migration'
                AND o.originated_at = c.created_at,
            array(SELECT a.source_table || ':' || a.airtable_record
                  FROM item_origin_airtable AS a
                  WHERE a.個別資料_id = o.個別資料_id ORDER BY 1),
            (SELECT s.shop_add_id FROM item_origin_shop_add AS s
             WHERE s.個別資料_id = o.個別資料_id),
            false
        FROM item_origin AS o
        INNER JOIN 個別資料 AS c ON o.個別資料_id = c.id
        """
    ).fetchall()
    return {(r[0], r[1]): tuple(r[2:]) for r in rows}


def test_old_rows_carried_over(tmp_path):
    if not deploy_conftest.docker_available():
        pytest.skip("Docker is not available")
    import migrate

    mig = tmp_path / "migrations"
    mig.mkdir()
    for f in sorted((REPO / "supabase" / "migrations").glob("*.sql")):
        if f.name < NEW:
            shutil.copy(f, mig / f.name)
    name = f"manga-receiptdetails-{secrets.token_hex(4)}"
    try:
        _, dsn = deploy_conftest.start_postgres(name)
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        with psycopg.connect(dsn, autocommit=True) as conn:
            ids = _seed_old_world(conn)
        for f in sorted((REPO / "supabase" / "migrations").glob("*.sql")):
            if f.name >= NEW:
                shutil.copy(f, mig / f.name)
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        with psycopg.connect(dsn) as conn:
            origins = _origins(conn)

        twins_release = ["紙単行本:recTWINRELEASE001", "紙単行本:recTWINRELEASE002"]
        twins_item = ["紙単行本:recTWINITEM000001", "紙単行本:recTWINITEM000002"]
        assert origins == {
            # A discovered volume before origins: no run, record or lane.
            ("release", ids["discovered_release"]): (
                "discovery",
                True,
                [],
                None,
                False,
            ),
            ("item", ids["discovered_item"]): ("discovery", True, [], None, False),
            # A discovered row the loader adopted keeps discovery.
            ("release", ids["adopted_release"]): ("discovery", True, [], None, False),
            ("item", ids["adopted_item"]): ("discovery", True, [], None, False),
            # A processed add: both rows name the add.
            ("release", ids["added_release"]): (
                "shop_add",
                True,
                [],
                ids["add"],
                False,
            ),
            ("item", ids["added_item"]): ("shop_add", True, [], ids["add"], False),
            # Twin records: both named.
            ("release", ids["loaded_release"]): (
                "airtable_load",
                True,
                twins_release,
                None,
                False,
            ),
            ("item", ids["loaded_item"]): (
                "airtable_load",
                True,
                twins_item,
                None,
                False,
            ),
            # A board purchase's new copy.
            ("item", ids["checkout_item"]): ("checkout", True, [], None, False),
            # A row nothing accounts for (the hand-made 体現形) has none.
        }
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
