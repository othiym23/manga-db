"""scripts/deploy/provenance_check.py: one world with a row of each kind the
deploy check lists (design D22, Risks 1, 7, 9). Needs Docker."""

import psycopg
import pytest

import provenance_check

pytestmark = pytest.mark.docker


def _isbn(stem: str) -> str:
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(stem))
    return stem + str((10 - total % 10) % 10)


def _volume(conn, n: int, isbn: str) -> tuple[int, int]:
    kid = conn.execute(
        "INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (1, '単行本', %s) RETURNING id",
        (str(n),),
    ).fetchone()[0]
    tid = conn.execute(
        "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 版表示, 出版社_id)"
        " VALUES (%s, '冊子', %s, '通常版', 1) RETURNING id",
        (kid, isbn),
    ).fetchone()[0]
    cid = conn.execute(
        "INSERT INTO 個別資料 (体現形_id, copy_number, status) VALUES (%s, 1, 'pending')"
        " RETURNING id",
        (tid,),
    ).fetchone()[0]
    return tid, cid


def test_report_names_each_kind(migrated_db, monkeypatch, capsys):
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            "INSERT INTO 出版社 (id, native_name, english_name) VALUES (1, '角川', 'K')"
        )
        conn.execute(
            "INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (1, '由来', '由来')"
        )
        conn.execute(
            "INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)"
            " VALUES (1, 1, 'ja', true, '由来. ja')"
        )
        conn.execute(
            "INSERT INTO edition_run (表現形_id, edition_type) VALUES (1, '単行本')"
        )
        # a manual origin written by the worker's role, which the check flags
        t1, c1 = _volume(conn, 1, _isbn("978404000001"))
        conn.execute(
            "INSERT INTO release_origin (体現形_id, source, originated_at, created_by)"
            " VALUES (%s, 'manual', now(), 'discovery_worker')",
            (t1,),
        )
        # a backfilled discovery row, edited since: ends the backfill and is listed
        t2, c2 = _volume(conn, 2, _isbn("978404000002"))
        conn.execute(
            "INSERT INTO release_origin (体現形_id, source, originated_at, created_by,"
            " created_via, created_at, modified_at) VALUES (%s, 'discovery', now(),"
            " 'migration', 'migration', now() - interval '1 day', now())",
            (t2,),
        )
        # a store named in kana, and a copy line and an add line with no prior fact
        store = conn.execute(
            "INSERT INTO 小売店 (english_name, japanese_name, country, time_zone)"
            " VALUES ('ブックス', 'ブックス', 'jp', 'Asia/Tokyo') RETURNING id"
        ).fetchone()[0]
        buy = conn.execute(
            "INSERT INTO 購入 (小売店_id, purchased_at, currency) VALUES (%s, now(), 'jpy')"
            " RETURNING id",
            (store,),
        ).fetchone()[0]
        lines = [
            conn.execute(
                "INSERT INTO purchase_line (購入_id, currency, line_number)"
                " VALUES (%s, 'jpy', %s) RETURNING id",
                (buy, n),
            ).fetchone()[0]
            for n in (1, 2)
        ]
        # an Airtable-loaded purchase's line has no prior fact, and is not listed
        loaded = conn.execute(
            "INSERT INTO 購入 (小売店_id, purchased_at, currency)"
            " VALUES (%s, now() - interval '1 day', 'jpy') RETURNING id",
            (store,),
        ).fetchone()[0]
        (loaded_line,) = conn.execute(
            "INSERT INTO purchase_line (購入_id, currency, line_number)"
            " VALUES (%s, 'jpy', 1) RETURNING id",
            (loaded,),
        ).fetchone()
        conn.execute(
            "INSERT INTO purchase_item (purchase_line_id, 個別資料_id) VALUES (%s, %s)",
            (loaded_line, c2),
        )
        conn.execute(
            "INSERT INTO ingest.load_target (target_table, target_key, from_source, written)"
            " VALUES ('購入', jsonb_build_object('id', %s::integer), '{}', '{}')",
            (loaded,),
        )
        conn.execute(
            "INSERT INTO purchase_item (purchase_line_id, 個別資料_id) VALUES (%s, %s)",
            (lines[0], c1),
        )
        add = conn.execute(
            "INSERT INTO shop_add (op_id, isbn) VALUES (gen_random_uuid(), %s) RETURNING id",
            (_isbn("978404000003"),),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) VALUES (%s, %s)",
            (add, lines[1]),
        )
        conn.commit()
        # rows written with triggers off have no origin
        conn.execute("SET session_replication_role = replica")
        t3, c3 = _volume(conn, 3, _isbn("978404000004"))
        conn.commit()
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    assert provenance_check.main([]) == 0
    out = capsys.readouterr().out
    assert (
        "stores whose english_name has kana or kanji: 1\n  %d ブックス" % store in out
    )
    assert f"purchase lines with no prior fact: 2\n  purchase_line {lines[0]}\n" in out
    assert (
        f"purchase_line_unresolved rows: 1\n  purchase_line {lines[1]} (queued)" in out
    )
    assert "release_origin per source: discovery 1, manual 1" in out
    assert f"体現形 with no origin: 1\n  体現形 {t3}" in out
    assert f"個別資料 with no origin: 1\n  個別資料 {c3}" in out
    assert "discovery_began_at: none" in out
    assert f"体現形 {t1} by discovery_worker" in out
    assert (
        f"release_origin rows edited after creation: 1\n  体現形 {t2} (discovery)"
        in out
    )
    assert f"体現形 with no origin created after the migration: 1\n  体現形 {t3}" in out
    # a connection error is 2, and the DSN is not echoed
    monkeypatch.setenv("LOAD_DSN", "postgresql://u:secretpw@127.0.0.1:1/x")
    assert provenance_check.main([]) == 2
    assert "secretpw" not in capsys.readouterr().err
