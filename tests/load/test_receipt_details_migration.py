"""Migrations 20261219000100 and 0200 carry existing rows over.

Applies the migrations before them, writes one row by each old path, in one
transaction each as the old writers did, then applies the rest through
scripts/deploy/migrate.py. 0100 gives each row the origin the database shows
(design D22; spec catalog/provenance: "A discovered volume before origins",
"Twin records", "A row nothing accounts for"). 0200 refuses fees_jpy and a
store with no default zone, naming them, then carries purchases, lines, tax
and store names over (design D1, D9, D10; spec catalog/purchases).
"""

import json
import secrets
import shutil
import subprocess
import uuid
from decimal import Decimal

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
UNKNOWN_1 = _isbn("978404000005")
UNKNOWN_2 = _isbn("978404000006")
STORE_CASES = json.loads((REPO / "tests" / "store_name_cases.json").read_text())


def _store_record(case: dict) -> dict:
    """The Airtable record the old loader read the store's title from."""
    digest = f"{STORE_CASES.index(case):09d}"
    country = "USA" if case["title"] == "Kinokuniya SF" else "日本"
    return {
        "id": "recSTORE" + digest,
        "fields": {"name": case["title"], "country": country},
    }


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

    # A board purchase (record_purchase): a copy line, an ISBN line that made
    # a second copy, and two unknown ISBNs, the second processed by the old
    # apply_add, which priced its own purchase_item.
    with conn.transaction():
        ids["board"] = conn.execute(
            "SELECT record_purchase(%s, %s, now(), %s::jsonb, 2660, 180)",
            (
                uuid.uuid4(),
                ids["store"],
                json.dumps(
                    [
                        {"個別資料_id": ids["discovered_item"], "price_jpy": 660},
                        {"isbn": LOADED, "price_jpy": 700},
                        {"isbn": UNKNOWN_1, "price_jpy": 500},
                        {"isbn": UNKNOWN_2, "price_jpy": 800},
                    ]
                ),
            ),
        ).fetchone()[0]
    ids["checkout_item"] = conn.execute(
        "SELECT id FROM 個別資料 WHERE 体現形_id = %s AND id <> %s",
        (ids["loaded_release"], ids["loaded_item"]),
    ).fetchone()[0]
    # The copy line with the lower copy id is the later one, so the lines'
    # order shows created_at before the copy id (D1).
    assert ids["discovered_item"] < ids["checkout_item"]
    with conn.transaction():
        conn.execute(
            "UPDATE purchase_item SET created_at = created_at + interval '1 minute' "
            "WHERE 個別資料_id = %s",
            (ids["discovered_item"],),
        )
    for name, isbn in (("add_1", UNKNOWN_1), ("add_2", UNKNOWN_2)):
        ids[name] = conn.execute(
            "SELECT id FROM shop_add WHERE isbn = %s", (isbn,)
        ).fetchone()[0]
    with conn.transaction():
        ids["add_2_item"] = conn.execute(
            "SELECT apply_add(%s, %s::jsonb)",
            (ids["add_2"], json.dumps({"著作_id": 1, "巻次": "6", "出版社_id": 1})),
        ).fetchone()[0]
    ids["add_2_release"] = conn.execute(
        "SELECT 体現形_id FROM 個別資料 WHERE id = %s", (ids["add_2_item"],)
    ).fetchone()[0]

    # Stores the loader wrote, named the old way, with their ledger rows.
    with conn.transaction():
        for case in STORE_CASES:
            country = "us" if case["title"] == "Kinokuniya SF" else "jp"
            sid = conn.execute(
                "INSERT INTO 小売店 (title, country) VALUES (%s, %s) RETURNING id",
                (case["title"], country),
            ).fetchone()[0]
            ids[case["title"]] = sid
            record = json.dumps(
                {
                    "title": case["title"],
                    "store_location": None,
                    "homepage_url": None,
                    "country": country,
                    "notes": None,
                }
            )
            conn.execute(
                "INSERT INTO ingest.load_target "
                "(target_table, target_key, from_source, written) "
                "VALUES ('小売店', %s::jsonb, %s::jsonb, %s::jsonb)",
                (json.dumps({"id": sid}), record, record),
            )
            conn.execute(
                "INSERT INTO ingest.load_source "
                "(source_table, source_record, target_table, part, target_key) "
                "VALUES ('stores', %s, '小売店', '', %s::jsonb)",
                (_store_record(case)["id"], json.dumps({"id": sid})),
            )

    # A purchase with both totals (yen, settled in dollars), and one in
    # dollars only.
    with conn.transaction():
        ids["settled"] = conn.execute(
            "INSERT INTO 購入 (小売店_id, purchased_at, total_jpy, total_usd) "
            "VALUES (%s, '2026-12-01 12:00+09', 7557, 48.37) RETURNING id",
            (ids["store"],),
        ).fetchone()[0]
        ids["dollars"] = conn.execute(
            "INSERT INTO 購入 (小売店_id, purchased_at, total_usd, shipping_jpy) "
            "VALUES (%s, '2026-12-02 12:00-08', 12.50, NULL) RETURNING id",
            (ids["Kinokuniya SF"],),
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

    # A copy on the dollar purchase, priced in dollars (its line's price is
    # price_usd), entered after the copy was made.
    with conn.transaction():
        ids["dollar_item"] = conn.execute(
            "INSERT INTO 個別資料 (体現形_id, status) VALUES (%s, 'purchased') RETURNING id",
            (ids["hand_release"],),
        ).fetchone()[0]
    with conn.transaction():
        conn.execute(
            "INSERT INTO purchase_item (購入_id, 個別資料_id, price_usd) "
            "VALUES (%s, %s, 13.99)",
            (ids["dollars"], ids["dollar_item"]),
        )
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


def _lines(conn: psycopg.Connection, purchase: int) -> list[tuple]:
    return conn.execute(
        """
        SELECT l.line_number, l.price, l.currency::text, i.個別資料_id, a.shop_add_id,
            k.kind::text, w.work::text
        FROM purchase_line AS l
        LEFT JOIN purchase_item AS i ON l.id = i.purchase_line_id
        LEFT JOIN shop_add_purchase AS a ON l.id = a.purchase_line_id
        LEFT JOIN purchase_line_prior_kind AS k ON l.id = k.purchase_line_id
        LEFT JOIN purchase_line_work AS w ON l.id = w.purchase_line_id
        WHERE l.購入_id = %s
        ORDER BY l.line_number
        """,
        (purchase,),
    ).fetchall()


def test_old_rows_carried_over(tmp_path, capsys):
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
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute(
                "UPDATE 購入 SET fees_jpy = 100 WHERE id = %s", (ids["board"],)
            )
            # Amounts in the other currency: a tax and shipping in yen on
            # the dollar purchase, a yen price on its line, a dollar price on
            # a yen one's line, and an add moved onto it with its yen price;
            # and a processed add whose copy's price differs from the add's.
            conn.execute(
                "UPDATE 購入 SET tax_jpy = 5, shipping_jpy = 3 WHERE id = %s",
                (ids["dollars"],),
            )
            conn.execute(
                "UPDATE purchase_item SET price_jpy = 1400 WHERE 個別資料_id = %s",
                (ids["dollar_item"],),
            )
            conn.execute(
                "UPDATE purchase_item SET price_usd = 4.40 WHERE 個別資料_id = %s",
                (ids["discovered_item"],),
            )
            conn.execute(
                "UPDATE shop_add_purchase SET 購入_id = %s WHERE shop_add_id = %s",
                (ids["dollars"], ids["add_1"]),
            )
            conn.execute(
                "UPDATE purchase_item SET price_jpy = 801 WHERE 個別資料_id = %s",
                (ids["add_2_item"],),
            )
            ids["toronto"] = conn.execute(
                "INSERT INTO 小売店 (title, country) VALUES ('Toronto Books', 'ca') "
                "RETURNING id"
            ).fetchone()[0]
        capsys.readouterr()

        # Guards: fees_jpy has no home, an amount in the other currency
        # would be dropped, and ca has no default zone. Each stops the
        # migration, naming the rows.
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 1
        out = capsys.readouterr().out
        assert "fees_jpy" in out and f"購入 {ids['board']} (fees_jpy 100" in out
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute("UPDATE 購入 SET fees_jpy = NULL")
            # And the moved add processed into the dollar line's copy, whose
            # price_usd is set: arm 5 on a usd 購入. Written now, after the
            # origins backfill (0100) has committed, so it reads no add here.
            conn.execute(
                "INSERT INTO shop_add_added (shop_add_id, 個別資料_id) VALUES (%s, %s)",
                (ids["add_1"], ids["dollar_item"]),
            )
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 1
        out = capsys.readouterr().out
        for label in (
            f"購入 {ids['dollars']} (usd, tax_jpy 5)",
            f"購入 {ids['dollars']} (usd, shipping_jpy 3)",
            f"purchase_item 購入 {ids['dollars']} 個別資料 {ids['dollar_item']} "
            "(usd, price_jpy 1400)",
            f"purchase_item 購入 {ids['board']} 個別資料 {ids['discovered_item']} "
            "(jpy, price_usd 4.40)",
            f"shop_add_purchase 購入 {ids['dollars']} shop_add {ids['add_1']} "
            "(usd, price_jpy 500)",
            f"purchase_item 購入 {ids['board']} 個別資料 {ids['add_2_item']} "
            f"(bought by shop_add {ids['add_2']} at 800, priced 801)",
            f"purchase_item 購入 {ids['dollars']} 個別資料 {ids['dollar_item']} "
            f"(bought by shop_add {ids['add_1']} at 500, priced 13.99)",
        ):
            assert label in out
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute(
                "DELETE FROM shop_add_added WHERE shop_add_id = %s", (ids["add_1"],)
            )
            conn.execute(
                "UPDATE 購入 SET tax_jpy = NULL, shipping_jpy = NULL WHERE id = %s",
                (ids["dollars"],),
            )
            conn.execute(
                "UPDATE purchase_item SET price_jpy = NULL WHERE 個別資料_id = %s",
                (ids["dollar_item"],),
            )
            conn.execute(
                "UPDATE purchase_item SET price_usd = NULL WHERE 個別資料_id = %s",
                (ids["discovered_item"],),
            )
            conn.execute(
                "UPDATE shop_add_purchase SET 購入_id = %s WHERE shop_add_id = %s",
                (ids["board"], ids["add_1"]),
            )
            conn.execute(
                "UPDATE purchase_item SET price_jpy = 800 WHERE 個別資料_id = %s",
                (ids["add_2_item"],),
            )
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 1
        out = capsys.readouterr().out
        assert f"小売店 {ids['toronto']} Toronto Books (ca)" in out
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute("DELETE FROM 小売店 WHERE id = %s", (ids["toronto"],))

        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        with psycopg.connect(dsn) as conn:
            origins = _origins(conn)
            purchases = conn.execute(
                "SELECT id, currency::text, total, settled_amount, "
                "settled_currency::text FROM 購入 ORDER BY id"
            ).fetchall()
            taxes = conn.execute(
                "SELECT 購入_id, rate, currency::text, tax FROM purchase_tax"
            ).fetchall()
            board_lines = _lines(conn, ids["board"])
            dollar_lines = _lines(conn, ids["dollars"])
            prior_status = conn.execute(
                "SELECT count(*) FROM purchase_line_prior_status"
            ).fetchone()[0]
            stores = conn.execute(
                "SELECT id, english_name, japanese_name, time_zone FROM 小売店"
            ).fetchall()
            ledger = conn.execute(
                "SELECT target_key, from_source, written FROM ingest.load_target "
                "WHERE target_table = '小売店'"
            ).fetchall()

        # The board wrote yen; both totals is yen settled in dollars; a
        # dollar total alone is a dollar purchase.
        assert purchases == [
            (ids["board"], "jpy", 2660, None, None),
            (ids["settled"], "jpy", 7557, Decimal("48.37"), "usd"),
            (ids["dollars"], "usd", Decimal("12.50"), None, None),
        ]
        assert taxes == [(ids["board"], 10, "jpy", 180)]
        # Copy lines first, by created_at (the copy entered later is line 2,
        # though its id is lower), then the adds; the processed add is one
        # line, the add's, with its copy; no line has a prior status (not
        # captured).
        assert board_lines == [
            (1, 700, "jpy", ids["checkout_item"], None, None, "followed_series"),
            (2, 660, "jpy", ids["discovered_item"], None, None, "followed_series"),
            (3, 500, "jpy", None, ids["add_1"], "isbn_not_in_database", None),
            (
                4,
                800,
                "jpy",
                ids["add_2_item"],
                ids["add_2"],
                "isbn_not_in_database",
                None,
            ),
        ]
        assert prior_status == 0
        # A dollar purchase's line is priced from price_usd.
        assert dollar_lines == [
            (
                1,
                Decimal("13.99"),
                "usd",
                ids["dollar_item"],
                None,
                None,
                "followed_series",
            )
        ]
        # Store names split, zones from the country, and the ledger alike.
        expected_stores = {
            ids["store"]: ("とらのあな", "とらのあな", "Asia/Tokyo"),
        }
        for case in STORE_CASES:
            zone = (
                "America/Los_Angeles"
                if case["title"] == "Kinokuniya SF"
                else "Asia/Tokyo"
            )
            expected_stores[ids[case["title"]]] = (
                case["english_name"],
                case["japanese_name"],
                zone,
            )
        assert {r[0]: r[1:] for r in stores} == expected_stores
        assert len(ledger) == len(STORE_CASES)
        for key, from_source, written in ledger:
            english, japanese, _ = expected_stores[key["id"]]
            for record in (from_source, written):
                assert "title" not in record
                assert (record["english_name"], record["japanese_name"]) == (
                    english,
                    japanese,
                )

        # Re-run after the split: the loader reads the same records and
        # changes nothing (no row updated, none reported KEPT_EDITED)
        import stores
        from report import Report

        with psycopg.connect(dsn) as conn:
            before = conn.execute(
                "SELECT t.*, l.written_at FROM 小売店 t "
                "JOIN ingest.load_target l ON l.target_key = jsonb_build_object('id', t.id) "
                "AND l.target_table = '小売店' ORDER BY t.id"
            ).fetchall()
            report = Report()
            stores.load(conn, [_store_record(c) for c in STORE_CASES], report)
            conn.commit()
            after = conn.execute(
                "SELECT t.*, l.written_at FROM 小売店 t "
                "JOIN ingest.load_target l ON l.target_key = jsonb_build_object('id', t.id) "
                "AND l.target_table = '小売店' ORDER BY t.id"
            ).fetchall()
        assert report.items == []
        assert after == before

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
            # A bought add the old apply_add processed: both rows name it.
            ("release", ids["add_2_release"]): (
                "shop_add",
                True,
                [],
                ids["add_2"],
                False,
            ),
            ("item", ids["add_2_item"]): ("shop_add", True, [], ids["add_2"], False),
            # A row nothing accounts for (the hand-made 体現形) has none.
        }
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
