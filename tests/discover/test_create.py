"""Creating a discovered volume (design D3), connected as discovery_worker so
the grants and the pending-only policy are exercised. Needs Docker."""

import secrets
from datetime import date

import psycopg
import pytest

import create
from series import Run

ISBN = "9784088820798"
OTHER = "9784088854083"


def worker_dsn(migrated_db):
    """Give discovery_worker a login and a random password (never printed);
    return the database's DSN for that role."""
    password = secrets.token_urlsafe(16)
    with psycopg.connect(migrated_db, autocommit=True) as admin:
        admin.execute(f"ALTER ROLE discovery_worker LOGIN PASSWORD '{password}'")
    base = psycopg.conninfo.conninfo_to_dict(migrated_db)
    base.update(user="discovery_worker", password=password)
    return psycopg.conninfo.make_conninfo(**base)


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
    )  # fmt: skip


@pytest.fixture
def env(migrated_db):
    run = seed(migrated_db)
    with psycopg.connect(worker_dsn(migrated_db)) as conn:
        yield migrated_db, conn, run


def q(db, sql, *args):
    with psycopg.connect(db) as c:
        return c.execute(sql, args).fetchall()


def test_creates_volume_manifestation_copy(env):
    db, conn, run = env
    item = create.create_volume(conn, run, "8", ISBN, "2027-01-10")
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


def test_run_without_series_copies_none(migrated_db):
    run = seed(migrated_db, series_count=0)
    with psycopg.connect(worker_dsn(migrated_db)) as conn:
        create.create_volume(conn, run, "2", ISBN, None)
    assert q(migrated_db, 'SELECT count(*) FROM "体現形_シリーズ"') == [(0,)]


@pytest.mark.parametrize("issued", ["2027-01", "2027", None])
def test_partial_date_gives_null_release_date(env, issued):
    db, conn, run = env
    create.create_volume(conn, run, "8", ISBN, issued)
    assert q(db, 'SELECT release_date FROM "体現形" WHERE isbn = %s', ISBN) == [(None,)]


def test_refused_insert_rolls_back(env):
    db, conn, run = env
    with pytest.raises(psycopg.Error):
        create.create_volume(conn, run, "8", OTHER, "2027-01-10")  # ISBN in use
    assert q(db, 'SELECT count(*) FROM "巻" WHERE "巻次" = %s', "8") == [(0,)]
    assert q(db, 'SELECT count(*) FROM "個別資料"') == [(0,)]
    assert q(db, "SELECT count(*) FROM seen_identifier") == [(0,)]


def test_record_seen_is_idempotent(env):
    db, conn, _ = env
    create.record_seen(conn, ISBN)
    create.record_seen(conn, ISBN)
    conn.commit()
    assert q(db, "SELECT source_kind, identifier FROM seen_identifier") == [
        ("ndl_search", ISBN)
    ]
