"""Creating a discovered volume (design D3), connected as discovery_worker so
the grants and the pending-only policy are exercised. Needs Docker."""

from datetime import date

import psycopg
import pytest

import create
from series import Run
from tests.discover.conftest import worker_dsn

ISBN = "9784088820798"
OTHER = "9784088854083"


def seed(migrated_db, series_count=1):
    """A 表現形 with 巻 1, its 体現形 and series; return a Run."""
    with psycopg.connect(migrated_db, autocommit=True) as c:
        pid = c.execute(
            'INSERT INTO "出版社" (native_name, english_name) '
            "VALUES ('講談社', 'Kodansha') RETURNING id"
        ).fetchone()[0]
        wid = c.execute(
            'INSERT INTO "著作" (title, "連載状況", "典拠形アクセス・ポイント") '
            "VALUES ('冷たくて 柔らか', '連載中', 'x') RETURNING id"
        ).fetchone()[0]
        eid = c.execute(
            'INSERT INTO "表現形" ("著作_id", language, "典拠形アクセス・ポイント") '
            "VALUES (%s, 'ja', 'xja') RETURNING id",
            (wid,),
        ).fetchone()[0]
        c.execute(
            'INSERT INTO edition_run ("表現形_id", edition_type) VALUES (%s, %s)',
            (eid, "新装版"),
        )
        kid = c.execute(
            'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
            "VALUES (%s, '新装版', '1') RETURNING id",
            (eid,),
        ).fetchone()[0]
        tid = c.execute(
            'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "出版社_id", '
            "\"成年コミック\", \"版表示\") VALUES (%s, '冊子', %s, %s, true, '通常版') "
            "RETURNING id",
            (kid, OTHER, pid),
        ).fetchone()[0]
        sids = []
        for i in range(series_count):
            sid = c.execute(
                'INSERT INTO "シリーズ" (name, "出版社_id") VALUES (%s, %s) '
                "RETURNING id",
                (f"S{i}", pid),
            ).fetchone()[0]
            c.execute(
                'INSERT INTO "体現形_シリーズ" ("体現形_id", "シリーズ_id") '
                "VALUES (%s, %s)",
                (tid, sid),
            )
            sids.append(sid)
    return Run(
        eid, "新装版", "冷たくて 柔らか", frozenset({"1"}), tid, pid, "講談社",
        True, tuple(sids), frozenset({"新装版"}),
        publisher_names=("講談社",),
    )  # fmt: skip


@pytest.fixture
def env(migrated_db):
    run = seed(migrated_db)
    with psycopg.connect(worker_dsn(migrated_db)) as conn:
        yield migrated_db, conn, run


def q(db, sql, *args):
    with psycopg.connect(db) as c:
        return c.execute(sql, args).fetchall()


def make_run(db) -> int:
    """An ndl_run row, the way the gate's run records one; return its id."""
    return q(
        db,
        "INSERT INTO ndl_run (client, started_at, options) "
        "VALUES ('discover', now(), '{}') RETURNING id",
    )[0][0]


def worker_run(conn) -> int:
    """An ndl_run row written through the worker's own connection (it may
    insert its own runs), committed; return its id."""
    (run_id,) = conn.execute(
        "INSERT INTO ndl_run (client, started_at, options) "
        "VALUES ('discover', clock_timestamp(), '{}') RETURNING id"
    ).fetchone()
    conn.commit()
    return run_id


def test_creates_volume_manifestation_copy(env):
    db, conn, run = env
    run_id = make_run(db)
    record = "oai:ndlsearch.ndl.go.jp:R100000137-I9784088820798"
    item = create.create_volume(
        conn, run, "8", ISBN, "2027-01-10", create.Origin(run_id, "harvest"), record
    )
    ((kid, expr, edition),) = q(
        db, 'SELECT id, "表現形_id", edition_type FROM "巻" WHERE "巻次" = %s', "8"
    )
    assert (expr, edition) == (run.expression_id, "新装版")
    ((tid, carrier, isbn, edi, pub, adult, released),) = q(
        db,
        'SELECT id, "キャリア種別", isbn, "版表示", "出版社_id", "成年コミック", '
        'release_date FROM "体現形" WHERE "巻_id" = %s',
        kid,
    )
    assert (carrier, isbn, edi, pub, adult) == (
        "冊子",
        ISBN,
        "通常版",
        run.publisher_id,
        True,
    )
    assert released == date(2027, 1, 10)
    assert q(
        db, 'SELECT "シリーズ_id", "シリーズ内番号" FROM "体現形_シリーズ" '
        'WHERE "体現形_id" = %s', tid,
    ) == [(run.series_ids[0], None)]  # fmt: skip
    assert q(
        db, 'SELECT id, status, copy_number FROM "個別資料" WHERE "体現形_id" = %s', tid
    ) == [(item, "pending", 1)]
    assert q(
        db, "SELECT identifier FROM seen_identifier WHERE source_kind = 'ndl_search'"
    ) == [(ISBN,)]
    # The discovery origin, its lane and the run (spec "A harvested volume").
    assert q(
        db, 'SELECT source, created_by FROM release_origin WHERE "体現形_id" = %s', tid
    ) == [("discovery", "discovery_worker")]
    assert q(
        db, 'SELECT source, created_by FROM item_origin WHERE "個別資料_id" = %s', item
    ) == [("discovery", "discovery_worker")]
    assert q(
        db,
        "SELECT ndl_run_id, record_identifier FROM release_origin_harvest "
        'WHERE "体現形_id" = %s',
        tid,
    ) == [(run_id, record)]
    # A search volume with no record identifier still has its run and source
    # (pre-flight G2: the discovery origin always has its run and lane).
    source = q(
        db,
        'INSERT INTO discovery_source ("表現形_id", kind, locator) '
        "VALUES (%s, 'ndl_search', 'title=x&publisher=y') RETURNING id",
        run.expression_id,
    )[0][0]
    create.create_volume(
        conn, run, "9", "9784088854090", None, create.Origin(run_id, "search", source)
    )
    assert q(
        db,
        "SELECT s.ndl_run_id, s.discovery_source_id, s.record_identifier "
        'FROM release_origin_search AS s JOIN "体現形" AS t ON t.id = s."体現形_id" '
        "WHERE t.isbn = %s",
        "9784088854090",
    ) == [(run_id, source, None)]


def test_run_without_series_copies_none(migrated_db):
    run = seed(migrated_db, series_count=0)
    with psycopg.connect(worker_dsn(migrated_db)) as conn:
        create.create_volume(
            conn, run, "2", ISBN, None, create.Origin(make_run(migrated_db), "harvest")
        )
    assert q(migrated_db, 'SELECT count(*) FROM "体現形_シリーズ"') == [(0,)]


@pytest.mark.parametrize("issued", ["2027-01", "2027", None])
def test_partial_date_gives_null_release_date(env, issued):
    db, conn, run = env
    create.create_volume(
        conn, run, "8", ISBN, issued, create.Origin(make_run(db), "harvest")
    )
    assert q(db, 'SELECT release_date FROM "体現形" WHERE isbn = %s', ISBN) == [(None,)]


def test_refused_insert_rolls_back(env):
    db, conn, run = env
    with pytest.raises(psycopg.Error):
        create.create_volume(  # ISBN in use
            conn, run, "8", OTHER, "2027-01-10", create.Origin(make_run(db), "harvest")
        )
    assert q(db, 'SELECT count(*) FROM "巻" WHERE "巻次" = %s', "8") == [(0,)]
    assert q(db, 'SELECT count(*) FROM "個別資料"') == [(0,)]
    assert q(db, "SELECT count(*) FROM seen_identifier") == [(0,)]
    # (the seeded 体現形 has only its own manual origin)
    assert q(db, "SELECT count(*) FROM release_origin_harvest") == [(0,)]
    assert q(db, "SELECT count(*) FROM item_origin") == [(0,)]
    assert q(db, "SELECT source FROM release_origin") == [("manual",)]


def test_record_seen_is_idempotent(env):
    db, conn, _ = env
    create.record_seen(conn, ISBN)
    create.record_seen(conn, ISBN)
    conn.commit()
    assert q(db, "SELECT source_kind, identifier FROM seen_identifier") == [
        ("ndl_search", ISBN)
    ]
