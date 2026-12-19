"""The seed task: classification and store layouts from TOML, re-runnable."""

import copy
import datetime

import psycopg
import pytest

import seed
from tests.seed.conftest import REPO

DATA = {
    "vocabulary": [
        {
            "name": "対象利用者",
            "maintainer": "owner",
            "authority_level": "personal",
            "role": "対象利用者",
            "source_url": "https://isbn.jpo.or.jp/doc/ISBN_jp2025.pdf",
            "retrieved_on": datetime.date(2026, 12, 14),
            "terms": ["少年", "青年", "少女", "女性"],
        },
        {
            "name": "著作の形式",
            "maintainer": "owner",
            "authority_level": "personal",
            "role": "著作の形式",
            "terms": ["百合", {"label": "4コマ", "definition": "four-panel"}],
        },
    ],
    "series_terms": [
        {
            "publisher": "一迅社",
            "series": "百合姫コミックス",
            "terms": ["女性", "百合"],
        },
    ],
    "work_overrides": [
        {"access_point": "ゆるゆり / なもり", "term": "青年", "excluded": False},
    ],
    "store": [
        {
            "english_name": "書泉ブックタワー",
            "store_location": "秋葉原",
            "section": [
                {
                    "floor_label": "7F",
                    "name": "コミック（少年・少女向け）",
                    "display_order": 1,
                    "terms": ["少年", "少女", "百合"],
                    "series": [["一迅社", "百合姫コミックス"]],
                },
                {
                    "floor_label": "6F",
                    "name": "コミック（青年・成年向け）",
                    "display_order": 2,
                    "terms": ["青年"],
                },
            ],
        },
    ],
}


def _world(dsn):
    """The rows the seed resolves against but never creates."""
    with psycopg.connect(dsn, autocommit=True) as conn:
        pub = conn.execute(
            "INSERT INTO 出版社 (native_name, english_name)"
            " VALUES ('一迅社', 'Ichijinsha') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO シリーズ (出版社_id, name) VALUES (%s, '百合姫コミックス')",
            (pub,),
        )
        conn.execute(
            "INSERT INTO 著作 (title, 典拠形アクセス・ポイント)"
            " VALUES ('ゆるゆり', 'ゆるゆり / なもり')"
        )
    return pub


def _apply(dsn, data, dry_run=False):
    with psycopg.connect(dsn) as conn:
        return seed.apply(conn, data, dry_run=dry_run)


def _count(dsn, sql, params=()):
    with psycopg.connect(dsn) as conn:
        return conn.execute(sql, params).fetchone()[0]


def test_seed_rerun_changes_nothing(migrated_db):
    _world(migrated_db)
    first = _apply(migrated_db, DATA)
    assert first.inserted > 0 and first.unresolved == []
    second = _apply(migrated_db, DATA)
    assert (second.inserted, second.updated, second.removed) == (0, 0, 0)
    assert second.unresolved == []
    # The override is the owner's (付与_出所 '所有者').
    assert (
        _count(
            migrated_db,
            "SELECT count(*) FROM 付与 WHERE source = '所有者' AND NOT excluded",
        )
        == 1
    )


def test_section_links_match_file(migrated_db):
    _world(migrated_db)
    _apply(migrated_db, DATA)
    moved = copy.deepcopy(DATA)
    first, second = moved["store"][0]["section"]
    first["terms"].remove("百合")
    second["terms"].append("百合")
    report = _apply(migrated_db, moved)
    assert (report.inserted, report.updated, report.removed) == (1, 0, 1)
    sql = (
        "SELECT s.floor_label FROM 売場_統制語 l"
        " JOIN 小売店_売場 s ON s.id = l.売場_id"
        " JOIN 統制語 t ON t.id = l.統制語_id WHERE t.label = '百合'"
    )
    assert _count(migrated_db, sql) == "6F"

    # Rename and re-floor a section: the row keeps its id and its links.
    sec_id = "SELECT id FROM 小売店_売場 WHERE floor_label = %s AND name = %s"
    old_id = _count(migrated_db, sec_id, ("6F", "コミック（青年・成年向け）"))
    second.update(floor_label="5F", name="青年", renamed_from=["6F", second["name"]])
    report = _apply(migrated_db, moved)
    assert (report.inserted, report.updated, report.removed) == (0, 1, 0)
    assert _count(migrated_db, sec_id, ("5F", "青年")) == old_id
    assert _count(migrated_db, sql) == "5F"
    report = _apply(migrated_db, moved)  # renamed_from left in: a no-op
    assert (report.inserted, report.updated, report.removed) == (0, 0, 0)

    # A position held by a section the file doesn't name is reported by name.
    with psycopg.connect(migrated_db, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO 小売店_売場 (小売店_id, floor_label, name, display_order)"
            " SELECT id, '1F', '話題書', 3 FROM 小売店"
        )
    second["display_order"] = 3
    with pytest.raises(ValueError, match="書泉ブックタワー 1F 話題書"):
        _apply(migrated_db, moved)


def test_unnamed_rows_untouched(migrated_db):
    pub = _world(migrated_db)
    with psycopg.connect(migrated_db, autocommit=True) as conn:
        conn.execute("INSERT INTO 小売店 (english_name) VALUES ('まんだらけ')")
        other = conn.execute(
            "INSERT INTO シリーズ (出版社_id, name) VALUES (%s, 'IDコミックス')"
            " RETURNING id",
            (pub,),
        ).fetchone()[0]
    _apply(migrated_db, DATA)
    with psycopg.connect(migrated_db, autocommit=True) as conn:
        term = conn.execute("SELECT id FROM 統制語 WHERE label = '青年'").fetchone()[0]
        conn.execute(
            "INSERT INTO シリーズ_統制語 (シリーズ_id, 統制語_id) VALUES (%s, %s)",
            (other, term),
        )
        # A named シリーズ's link to a term of a vocabulary the file doesn't
        # define (an import, say) is not the file's to remove.
        conn.execute(
            "WITH v AS (INSERT INTO vocabulary (name, maintainer, authority_level,"
            " role) VALUES ('genre', 'import', 'platform', '著作の形式')"
            " RETURNING id, role), t AS (INSERT INTO 統制語 (vocabulary_id, role,"
            " label) SELECT id, role, '百合' FROM v RETURNING id)"
            " INSERT INTO シリーズ_統制語 (シリーズ_id, 統制語_id)"
            " SELECT s.id, t.id FROM シリーズ s, t WHERE s.name = '百合姫コミックス'"
        )
    report = _apply(migrated_db, DATA)
    assert (report.inserted, report.updated, report.removed) == (0, 0, 0)
    assert (
        _count(
            migrated_db, "SELECT count(*) FROM 小売店 WHERE english_name = 'まんだらけ'"
        )
        == 1
    )
    assert (
        _count(
            migrated_db,
            "SELECT count(*) FROM シリーズ_統制語 WHERE シリーズ_id = %s",
            (other,),
        )
        == 1
    )
    assert (
        _count(
            migrated_db,
            "SELECT count(*) FROM シリーズ_統制語 l JOIN シリーズ s"
            " ON s.id = l.シリーズ_id WHERE s.name = '百合姫コミックス'",
        )
        == 3
    )


def test_unknown_series_reported(migrated_db):
    _world(migrated_db)
    data = copy.deepcopy(DATA)
    data["series_terms"].append(
        {"publisher": "一迅社", "series": "存在しないコミックス", "terms": ["百合"]}
    )
    data["store"][0]["section"][1]["series"] = [["一迅社", "存在しないコミックス"]]
    report = _apply(migrated_db, data)
    assert report.unresolved == ["シリーズ 一迅社/存在しないコミックス"]
    assert _count(migrated_db, "SELECT count(*) FROM シリーズ_統制語") == 2
    assert _count(migrated_db, "SELECT count(*) FROM 小売店_売場") == 2


def test_dry_run_writes_nothing(migrated_db):
    _world(migrated_db)
    report = _apply(migrated_db, DATA, dry_run=True)
    assert report.inserted > 0
    assert _count(migrated_db, "SELECT count(*) FROM 小売店") == 0
    assert _count(migrated_db, "SELECT count(*) FROM 統制語 WHERE label = '百合'") == 0


def test_seed_files_load():
    """The drafted files parse and every term they use is defined in them."""
    data = seed.merge(*(seed.load(path) for path in seed.DEFAULT_FILES))
    seed.check(data)
    assert {p.parent for p in seed.DEFAULT_FILES} == {REPO / "seed"}
    assert data["vocabulary"] and data["series_terms"] and len(data["store"]) == 6
