"""Volume writing: 巻, 体現形, 体現形_シリーズ, 個別資料, 関連 (Docker)."""

import datetime as dt

import psycopg
import pytest

import labels
import ledger
import people
import publishers
import volumes
import works
from tests.load.conftest import rec
from report import FAILING, Kind, Report

pytestmark = pytest.mark.docker

JP_PUB = rec("PJ", 会社名="講談社", Country="日本")
US_PUB = rec("PU", 会社名="VIZ Media", Country="USA")
JP_LABEL = rec("LJ", **{"spine text": "アフタヌーンKC", "出版社": [JP_PUB["id"]]})
US_LABEL = rec(
    "LU",
    **{
        "imprint name": "Viz Signature",
        "spine text": "VIZ SIGNATURE",
        "出版社": [US_PUB["id"]],
    },
)
HERO = rec(
    "LH",
    **{
        "imprint name": "Hero Bunko",
        "spine text": "HERO BUNKO",
        "出版社": [JP_PUB["id"]],
    },
)


def person(suffix, name, yomi):
    return rec(suffix, **{"名前": name, "ヨミ": yomi, "romaji name": "X"})


YAMADA = person("A1", "山田太郎", "ヤマダタロウ")
SATO = person("A2", "佐藤花子", "サトウハナコ")
SUZUKI = person("A3", "鈴木一郎", "スズキイチロウ")
AMAZON = "https://www.amazon.co.jp/dp/4088820797"
ISBN = "9784088820798"


def work(suffix, title, **fields):
    return rec(suffix, **({"原題": title} | fields))


def manga(suffix, work_record, number, title="", label=JP_LABEL, **fields):
    values = {
        "単行本のタイトル": title,
        "作品": [work_record["id"]],
        "巻次": number,
        "著者": [YAMADA["id"]],
        "レーベル": [label["id"]],
        "status": "shelved",
        "read?": "日本語",
    }
    return rec(suffix, **(values | fields))


def book(suffix, work_record, title, number=None, label=HERO, **fields):
    values = {
        "単行本のタイトル": title,
        "作品": [work_record["id"]],
        "インプリント": [label["id"]],
        "作家": [SATO["id"]],
        "status": "shelved",
    }
    if number is not None:
        values["巻数"] = number
    return rec(suffix, **(values | fields))


def records(work_records, manga_records=(), book_records=()):
    return {
        "出版社": [JP_PUB, US_PUB],
        "stores": [],
        "レーベル": [JP_LABEL, US_LABEL, HERO],
        "著者": [YAMADA, SATO, SUZUKI],
        "作品": list(work_records),
        "紙単行本": list(manga_records),
        "書籍": list(book_records),
    }


def run(dsn, all_records):
    """Every step in load order, one transaction each; the volume step's
    report."""
    with psycopg.connect(dsn) as conn:
        for step in (publishers.step, labels.step, people.step, works.step):
            step(conn, all_records, Report())
            conn.commit()
        report = Report()
        volumes.step(conn, all_records, report)
        conn.commit()
    return report


def rows(dsn, query, params=()):
    with psycopg.connect(dsn) as conn:
        return conn.execute(query, params).fetchall()


def execute(dsn, query, params=()):
    with psycopg.connect(dsn) as conn:
        conn.execute(query, params)
        conn.commit()


def _delete_with_origins(dsn, tables):
    """Rows with their origins, side rows first (RESTRICT), in one transaction:
    check_origin re-checks a deleted side row's parent at commit (#302)."""
    with psycopg.connect(dsn) as conn:
        for table in tables:
            conn.execute(f'DELETE FROM "{table}"')
        conn.commit()


def delete_copies(dsn):
    """Every 個別資料, with its origin (design D22)."""
    _delete_with_origins(
        dsn, ("item_origin_airtable", "item_origin_shop_add", "item_origin", "個別資料")
    )


def delete_releases(dsn):
    """Every 体現形, with its origin (design D22)."""
    _delete_with_origins(
        dsn,
        (
            "release_origin_airtable",
            "release_origin_harvest",
            "release_origin_search",
            "release_origin_shop_add",
            "release_origin",
            "体現形",
        ),
    )


def kinds(report, kind):
    return [i for i in report.items if i.kind == kind]


VOLUME_QUERY = """
SELECT w.title, e.language::text, k.edition_type::text, k."巻次", k.title
FROM "巻" k JOIN "表現形" e ON e.id = k."表現形_id"
JOIN "著作" w ON w.id = e."著作_id" ORDER BY 1, 2, 3, 4
"""
MANIFESTATION_QUERY = """
SELECT k."巻次", t."キャリア種別"::text, p.native_name, t."版表示", t.isbn,
       t."出版者", t.release_date, t.amazon_url, t.publisher_url, t."成年コミック"
FROM "体現形" t JOIN "巻" k ON k.id = t."巻_id"
JOIN "出版社" p ON p.id = t."出版社_id" ORDER BY 1, 4, 5
"""
ITEM_QUERY = """
SELECT k."巻次", t."版表示", i.copy_number, i.status::text, i.read_status::text,
       i.purchase_date
FROM "個別資料" i JOIN "体現形" t ON t.id = i."体現形_id"
JOIN "巻" k ON k.id = t."巻_id" ORDER BY 1, 2, 3
"""
CREDIT_QUERY = """
SELECT p."優先名称", c."関連指示子", c.level::text,
       coalesce(w.title, ew.title, mw.title),
       coalesce(e.language, me.language)::text
FROM "関連" c JOIN "個人" p ON p.id = c."個人_id"
LEFT JOIN "著作" w ON w.id = c."著作_id"
LEFT JOIN "表現形" e ON e.id = c."表現形_id"
LEFT JOIN "著作" ew ON ew.id = e."著作_id"
LEFT JOIN "体現形" t ON t.id = c."体現形_id"
LEFT JOIN "巻" k ON k.id = t."巻_id"
LEFT JOIN "表現形" me ON me.id = k."表現形_id"
LEFT JOIN "著作" mw ON mw.id = me."著作_id" ORDER BY 1, 2, 3, k."巻次"
"""
# 体現形-level credits: (巻次, 個人, 関連指示子)
VOLUME_CREDIT_QUERY = """
SELECT k."巻次", p."優先名称", c."関連指示子"
FROM "関連" c JOIN "個人" p ON p.id = c."個人_id"
JOIN "体現形" t ON t.id = c."体現形_id" JOIN "巻" k ON k.id = t."巻_id"
ORDER BY 1, 2, 3
"""
# every credit a 巻次's 体現形 shows, its own and its 著作's
SHOWN_CREDITS = """
SELECT r."著者名" FROM "体現形_関連" r JOIN "巻" k ON k.id = r."巻_id"
WHERE k."巻次" = %s ORDER BY 1
"""


def test_japanese_volume_all_five_levels(migrated_db):
    # A Japanese volume loads into all five levels
    w = work("W1", "宝石の国")
    v = manga(
        "V1",
        w,
        3,
        "宝石の国３",
        **{
            "Amazon page": AMAZON,
            "publisher page": "https://example.jp/hoseki/3",
            "発行元表記": "株式会社講談社",
            "release date": "2023-07-21",
            "購入日 (from purchase)": ["2023-08-02", "2023-08-01"],
        },
    )
    report = run(migrated_db, records([w], [v]))
    assert [i.kind for i in report.items] == [Kind.UNKNOWN_CREDIT]
    assert rows(migrated_db, VOLUME_QUERY) == [
        ("宝石の国", "ja", "単行本", "3", "宝石の国３")
    ]
    assert rows(migrated_db, MANIFESTATION_QUERY) == [
        (
            "3",
            "冊子",
            "講談社",
            "通常版",
            ISBN,
            "株式会社講談社",
            dt.date(2023, 7, 21),
            AMAZON,
            "https://example.jp/hoseki/3",
            False,
        )
    ]
    assert rows(
        migrated_db,
        'SELECT s.name FROM "体現形_シリーズ" m JOIN "シリーズ" s '
        'ON s.id = m."シリーズ_id"',
    ) == [("アフタヌーンKC",)]
    assert rows(migrated_db, ITEM_QUERY) == [
        (
            "3",
            "通常版",
            1,
            "shelved",
            "read in Japanese",
            dt.datetime(2023, 8, 1, tzinfo=dt.UTC),
        )
    ]
    assert rows(migrated_db, CREDIT_QUERY) == [
        ("山田太郎", "unknown", "著作", "宝石の国", None)
    ]
    # The 体現形 and its copy record where they came from (D22)
    assert rows(
        migrated_db,
        "SELECT 'release', o.source::text, a.source_table, a.airtable_record "
        "FROM release_origin o JOIN release_origin_airtable a USING (体現形_id) "
        "UNION ALL SELECT 'item', o.source::text, a.source_table, a.airtable_record "
        "FROM item_origin o JOIN item_origin_airtable a USING (個別資料_id) "
        "ORDER BY 1",
    ) == [
        ("item", "airtable_load", "紙単行本", v["id"]),
        ("release", "airtable_load", "紙単行本", v["id"]),
    ]


def test_english_volume_under_english_expression(migrated_db):
    # An English volume loads under the English 表現形
    w = work("W1", "めぞん一刻", **{"licensed?": True, "licensed title": "Maison"})
    v = manga("V1", w, 5, "Maison Ikkoku, Vol. 5", label=US_LABEL)
    run(migrated_db, records([w], [v]))
    assert rows(migrated_db, VOLUME_QUERY) == [
        ("めぞん一刻", "en", "単行本", "5", "Maison Ikkoku, Vol. 5")
    ]
    assert [r[2] for r in rows(migrated_db, MANIFESTATION_QUERY)] == ["VIZ Media"]


def test_twin_copies_numbered(migrated_db):
    # A `duplicate` with a twin is a second copy
    w = work("W1", "A")
    shelved = manga("V2", w, 1, "A１")
    dup = manga("V1", w, 1, "A１", status="duplicate")
    report = run(migrated_db, records([w], [dup, shelved]))
    assert rows(migrated_db, ITEM_QUERY) == [
        ("1", "通常版", 1, "shelved", "read in Japanese", None),
        ("1", "通常版", 2, "duplicate", "read in Japanese", None),
    ]
    assert [i.source_record for i in kinds(report, Kind.COPY_PAIRING)] == [dup["id"]]
    assert not kinds(report, Kind.TWIN_DISAGREES)


def test_same_isbn_is_two_copies(migrated_db):
    # Two records for the same 体現形 are two copies (the tote-bag bundle)
    w = work("W1", "A")
    a = manga("V1", w, 4, "A４", **{"Amazon page": AMAZON})
    b = manga("V2", w, 4, "A４ w/canvas tote bag", **{"Amazon page": AMAZON})
    report = run(migrated_db, records([w], [a, b]))
    assert [(r[2], r[3]) for r in rows(migrated_db, ITEM_QUERY)] == [
        (1, "shelved"),
        (2, "shelved"),
    ]
    assert rows(migrated_db, 'SELECT isbn FROM "体現形"') == [(ISBN,)]
    assert report.exit_status(False) == 0


def test_copy_with_other_values_is_reported(migrated_db):
    w = work("W1", "A")
    a = manga("V1", w, 1, "A１", **{"発行元表記": "講談社"})
    b = manga("V2", w, 1, "A１", status="duplicate", **{"発行元表記": "講談社（株）"})
    report = run(migrated_db, records([w], [a, b]))
    assert [i.source_record for i in kinds(report, Kind.TWIN_DISAGREES)] == [b["id"]]
    assert "出版者" in kinds(report, Kind.TWIN_DISAGREES)[0].detail
    assert rows(migrated_db, 'SELECT "出版者" FROM "体現形"') == [("講談社",)]


def test_superseded_is_own_edition(migrated_db):
    # A `duplicate` without a twin is a superseded edition
    w = work("W1", "A", **{"licensed?": True})
    old = manga("V1", w, 5, "A 5", label=US_LABEL, status="duplicate")
    report = run(migrated_db, records([w], [old]))
    assert [i.source_record for i in kinds(report, Kind.SUPERSEDED)] == [old["id"]]
    assert rows(migrated_db, 'SELECT count(*) FROM "体現形"') == [(1,)]
    assert [r[3] for r in rows(migrated_db, ITEM_QUERY)] == ["superseded"]


def test_special_edition_shares_the_volume(migrated_db):
    # A special edition is a separate 体現形 (of the same 巻)
    w = work("W1", "宝石の国")
    a = manga("V1", w, 13, "宝石の国１３")
    b = manga("V2", w, 13, "宝石の国１３（特装版）")
    report = run(migrated_db, records([w], [b, a]))
    assert not kinds(report, Kind.TWIN_DISAGREES)
    assert rows(migrated_db, VOLUME_QUERY) == [
        ("宝石の国", "ja", "単行本", "13", "宝石の国１３")
    ]
    assert [r[3] for r in rows(migrated_db, MANIFESTATION_QUERY)] == [
        "特装版",
        "通常版",
    ]


def test_edition_in_volume_title_adds_its_run(migrated_db):
    # An edition in the volume title sets the edition type; the run the 作品
    # step does not write is written here, without 既刊
    w = work("W1", "めぞん一刻", 日本版既刊=15)
    a = manga("V1", w, 1, "めぞん一刻（ワイド版）①")
    b = manga("V2", w, 2, "めぞん一刻（ワイド版）②")
    c = manga("V3", w, 1, "めぞん一刻 1")
    records_ = records([w], [a, b, c])
    report = run(migrated_db, records_)
    assert not kinds(report, Kind.TWIN_DISAGREES)
    assert rows(
        migrated_db,
        'SELECT edition_type::text, "既刊" FROM edition_run ORDER BY 1',
    ) == [("ワイド版", None), ("単行本", 15)]
    assert [r[2:4] for r in rows(migrated_db, VOLUME_QUERY)] == [
        ("ワイド版", "1"),
        ("ワイド版", "2"),
        ("単行本", "1"),
    ]
    before = rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2")
    report = run(migrated_db, records_)
    assert [i.kind for i in report.items] == [Kind.UNKNOWN_CREDIT]
    assert rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2") == before


def test_joining_edition_volumes_go_to_the_original(migrated_db):
    # A 新装版 作品 joins its original
    x = work("W1", "X")
    x_new = work("W2", "X（新装版）")
    v = manga("V1", x_new, 1, "X 新装版 1")
    run(migrated_db, records([x, x_new], [v]))
    assert rows(migrated_db, VOLUME_QUERY) == [("X", "ja", "新装版", "1", "X 新装版 1")]


def test_credit_unknown_once(migrated_db):
    # Role-less creators load as unknown credits
    w = work("W1", "A")
    v1, v2 = manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")
    report = run(migrated_db, records([w], [v1, v2]))
    assert rows(migrated_db, CREDIT_QUERY) == [
        ("山田太郎", "unknown", "著作", "A", None)
    ]
    assert len(kinds(report, Kind.UNKNOWN_CREDIT)) == 1
    # The 著者 gone from Airtable: the credit is UNRESOLVED on V1 only, and
    # neither copy's link is withdrawn, as its 著者 did not load (D8).
    sources = (
        "SELECT source_record FROM ingest.load_source "
        "WHERE target_table = '関連' ORDER BY 1"
    )
    assert rows(migrated_db, sources) == [(v1["id"],), (v2["id"],)]
    without = records([w], [v1, v2]) | {"著者": [SATO, SUZUKI]}
    report = run(migrated_db, without)
    assert [i.source_record for i in kinds(report, Kind.UNRESOLVED)] == [v1["id"]]
    assert not kinds(report, Kind.LINK_REMOVED)
    assert rows(migrated_db, sources) == [(v1["id"],), (v2["id"],)]
    # A credit whose 著作 did not load holds every one of its sources, not
    # only the first, out of withdraw (final review M1).
    credit = volumes.Credit(
        "W",
        "P",
        "unknown",
        volumes.MANGA,
        "V1",
        ((volumes.MANGA, "V1"), (volumes.MANGA, "V2")),
    )
    report = Report()
    _, held = volumes._credit_rows(
        [credit], volumes.Ids({}, {}, {"P": 1}, {}, {}), {}, report
    )
    assert sorted(held) == [(volumes.MANGA, "V1"), (volumes.MANGA, "V2")]
    assert [i.source_record for i in report.items] == ["V1"]


def test_light_novel_credits_have_roles(migrated_db):
    # A light novel's creators load with their roles
    w = work("W1", "B")
    b = book("B1", w, "B", 1, 挿絵画家=[SUZUKI["id"]])
    report = run(migrated_db, records([w], [], [b]))
    assert not kinds(report, Kind.UNKNOWN_CREDIT)
    assert rows(migrated_db, CREDIT_QUERY) == [
        ("佐藤花子", "著者", "著作", "B", None),
        ("鈴木一郎", "挿絵者", "体現形", "B", "ja"),
    ]
    assert rows(migrated_db, VOLUME_CREDIT_QUERY) == [("1", "鈴木一郎", "挿絵者")]
    assert [r[2] for r in rows(migrated_db, VOLUME_QUERY)] == ["文庫版"]
    assert [r[4] for r in rows(migrated_db, ITEM_QUERY)] == ["unread"]


def test_author_illustrator_gets_both_credits(migrated_db):
    # A light novel's creators load with their roles: the 挿絵者 credit on
    # the 体現形, the 著者 credit on the 著作
    w = work("W1", "B")
    b = book("B1", w, "B", 1, 挿絵画家=[SATO["id"]])
    run(migrated_db, records([w], [], [b]))
    assert rows(migrated_db, CREDIT_QUERY) == [
        ("佐藤花子", "挿絵者", "体現形", "B", "ja"),
        ("佐藤花子", "著者", "著作", "B", None),
    ]


def test_illustrators_stay_on_their_volumes(migrated_db):
    w = work("W1", "B")
    b1 = book("B1", w, "B 1", 1, 挿絵画家=[SUZUKI["id"]])
    b2 = book("B2", w, "B 2", 2, 挿絵画家=[YAMADA["id"]])
    run(migrated_db, records([w], [], [b1, b2]))
    assert rows(migrated_db, VOLUME_CREDIT_QUERY) == [
        ("1", "鈴木一郎", "挿絵者"),
        ("2", "山田太郎", "挿絵者"),
    ]
    assert rows(migrated_db, SHOWN_CREDITS, ("2",)) == [("佐藤花子",), ("山田太郎",)]


def test_anthology_credits_on_each_manifestation(migrated_db):
    # An anthology's contributors are credited on each 体現形
    w = work("W1", "A", アンソロジー=True)
    v1 = manga("V1", w, 1, "A1", 著者=[YAMADA["id"], SATO["id"]])
    v2 = manga("V2", w, 2, "A2", 著者=[SATO["id"], SUZUKI["id"]])
    report = run(migrated_db, records([w], [v1, v2]))
    assert rows(migrated_db, VOLUME_CREDIT_QUERY) == [
        ("1", "佐藤花子", "unknown"),
        ("1", "山田太郎", "unknown"),
        ("2", "佐藤花子", "unknown"),
        ("2", "鈴木一郎", "unknown"),
    ]
    assert count_where(migrated_db, '"著作_id" IS NOT NULL') == 0
    assert rows(migrated_db, SHOWN_CREDITS, ("2",)) == [("佐藤花子",), ("鈴木一郎",)]
    assert len(kinds(report, Kind.UNKNOWN_CREDIT)) == 4


def test_series_credit_reaches_volume_without_record(migrated_db):
    # A 巻 with no record (discovered) still shows its series' credits
    w = work("W1", "A")
    run(migrated_db, records([w], [manga("V1", w, 1, "A1")]))
    execute(
        migrated_db,
        'WITH k AS (INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
        'SELECT "表現形_id", edition_type, \'2\' FROM "巻" RETURNING id) '
        'INSERT INTO "体現形" ("巻_id", "キャリア種別", "出版社_id", "版表示") '
        "SELECT k.id, '冊子', t.\"出版社_id\", '通常版' FROM k, \"体現形\" t",
    )
    assert rows(migrated_db, SHOWN_CREDITS, ("2",)) == [("山田太郎",)]


def credit_targets(dsn):
    return rows(
        dsn,
        'SELECT id, "著作_id", "表現形_id", "体現形_id" FROM "関連" ORDER BY id',
    )


def manifestation_of(dsn, record):
    return rows(
        dsn,
        "SELECT (target_key ->> 'id')::int FROM ingest.load_source "
        "WHERE source_record = %s AND target_table = '体現形'",
        (record["id"],),
    )[0][0]


def test_ticking_anthology_moves_credit_in_place(migrated_db):
    w = work("W1", "A")
    v = manga("V1", w, 1, "A1")
    run(migrated_db, records([w], [v]))
    [(credit, work_id, _, _)] = credit_targets(migrated_db)
    ticked = work("W1", "A", アンソロジー=True)
    report = run(migrated_db, records([ticked], [v]))
    assert credit_targets(migrated_db) == [
        (credit, None, None, manifestation_of(migrated_db, v))
    ]
    assert work_id is not None
    assert not kinds(report, Kind.MOVED) and not kinds(report, Kind.GONE)


def test_ticking_anthology_moves_book_writer_in_place(migrated_db):
    # A 書籍's 作家 stays 著者 when its 作品 becomes an anthology: the same
    # row moves from the 著作 to the record's 体現形, and no 著作-level 著者
    # is left behind as GONE (Task 14 rehearsal, はじめての百合スタディーズ)
    w = work("W1", "B")
    b = book("B1", w, "B", 1, 作家=[SATO["id"], YAMADA["id"]])
    run(migrated_db, records([w], [], [b]))
    before = credit_targets(migrated_db)
    assert [r[1] is not None for r in before] == [True, True]
    ticked = work("W1", "B", アンソロジー=True)
    report = run(migrated_db, records([ticked], [], [b]))
    m = manifestation_of(migrated_db, b)
    assert credit_targets(migrated_db) == [(r[0], None, None, m) for r in before]
    assert rows(migrated_db, 'SELECT DISTINCT "関連指示子" FROM "関連"') == [("著者",)]
    assert not kinds(report, Kind.UNKNOWN_CREDIT)
    assert not kinds(report, Kind.MOVED) and not kinds(report, Kind.GONE)


def test_unticking_anthology_moves_credits_back(migrated_db):
    # Review Focus 3: the first volume's credit moves back to the 著作 in
    # place; the second reports MOVED, does not fail, and stays for the owner
    w = work("W1", "A", アンソロジー=True)
    v1, v2 = manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")
    run(migrated_db, records([w], [v1, v2]))
    m1, m2 = manifestation_of(migrated_db, v1), manifestation_of(migrated_db, v2)
    before = credit_targets(migrated_db)
    assert [r[3] for r in before] == [m1, m2]
    unticked = work("W1", "A")
    report = run(migrated_db, records([unticked], [v1, v2]))
    (work_id,) = rows(migrated_db, 'SELECT id FROM "著作"')[0]
    assert credit_targets(migrated_db) == [
        (before[0][0], work_id, None, None),
        (before[1][0], None, None, m2),
    ]
    assert [(i.source_record, i.detail) for i in kinds(report, Kind.MOVED)] == [
        (v2["id"], "natural key now names another row")
    ]
    assert not {i.kind for i in report.items} & FAILING


def test_expression_illustrator_splits_per_volume(migrated_db):
    # euterpe's shape: one 表現形 挿絵者 row for every 書籍 of the series
    w = work("W1", "B")
    plain = [book(f"B{n}", w, f"B {n}", n) for n in (1, 2, 3)]
    run(migrated_db, records([w], [], plain))
    [(person,)] = rows(
        migrated_db, 'SELECT id FROM "個人" WHERE "優先名称" = %s', ("鈴木一郎",)
    )
    [(expression,)] = rows(migrated_db, 'SELECT id FROM "表現形"')
    natural = {
        "個人_id": person,
        "関連指示子": "挿絵者",
        "著作_id": None,
        "表現形_id": expression,
        "体現形_id": None,
    }
    part = f"{SUZUKI['id']}:挿絵者"
    with psycopg.connect(migrated_db) as conn:
        ledger.apply(
            conn,
            [
                ledger.Desired("書籍", b["id"], "関連", part, natural, natural)
                for b in plain
            ],
            Report(),
        )
        conn.commit()
    illustrated = [
        book(f"B{n}", w, f"B {n}", n, 挿絵画家=[SUZUKI["id"]]) for n in (1, 2, 3)
    ]
    run(migrated_db, records([w], [], illustrated))
    after = credit_targets(migrated_db)
    assert rows(migrated_db, VOLUME_CREDIT_QUERY) == [
        (str(n), "鈴木一郎", "挿絵者") for n in (1, 2, 3)
    ]
    assert count_where(migrated_db, '"表現形_id" IS NOT NULL') == 0
    report = run(migrated_db, records([w], [], illustrated))
    assert report.items == []
    assert credit_targets(migrated_db) == after


def _moved_volume(dsn):
    """作品 X's 巻 2 record relinked to 作品 Y: (V2, rows before, report)."""
    x, y = work("W1", "X"), work("W2", "Y")
    v1, v2 = manga("V1", x, 1, "X1"), manga("V2", x, 2, "X2")
    run(dsn, records([x, y], [v1, v2]))
    query = (
        "SELECT target_table, target_key FROM ingest.load_source "
        "WHERE source_record = %s AND target_table <> '関連' ORDER BY 1"
    )
    before = rows(dsn, query, (v2["id"],))
    credits = credit_targets(dsn)
    report = run(dsn, records([x, y], [v1, manga("V2", y, 2, "X2")]))
    return v2, before, credits, rows(dsn, query, (v2["id"],)), report


def test_volume_moved_to_another_work_keeps_its_rows(migrated_db):
    v2, before, _, after, _ = _moved_volume(migrated_db)
    assert after == before
    assert rows(
        migrated_db,
        'SELECT w.title FROM "巻" k JOIN "表現形" e ON e.id = k."表現形_id" '
        'JOIN "著作" w ON w.id = e."著作_id" WHERE k."巻次" = %s',
        ("2",),
    ) == [("Y",)]


def test_shared_credit_stays_with_the_series(migrated_db):
    v2, _, credits, _, report = _moved_volume(migrated_db)
    [(series, x_id, _, _)] = credits
    after = credit_targets(migrated_db)
    assert after[0] == (series, x_id, None, None)
    assert len(after) == 2 and after[1][0] != series and after[1][1] != x_id
    assert not kinds(report, Kind.MOVED)


def test_unwritten_manifestation_gets_no_credit(migrated_db):
    # A 体現形 that isn't written (its label deleted in Postgres) gets no
    # credit, and its old credit is not reported GONE
    w = work("W1", "B")
    b1 = book("B1", w, "B 1", 1, 挿絵画家=[SUZUKI["id"]])
    run(migrated_db, records([w], [], [b1]))
    execute(migrated_db, 'DELETE FROM "体現形_シリーズ"')
    execute(migrated_db, 'DELETE FROM "シリーズ"')
    b2 = book("B2", w, "B 2", 2, 挿絵画家=[YAMADA["id"]])
    report = run(migrated_db, records([w], [], [b1, b2]))
    assert not kinds(report, Kind.GONE)
    assert sorted(
        (i.source_record, i.target, i.detail) for i in kinds(report, Kind.UNRESOLVED)
    ) == [
        (b["id"], "体現形", f"not loaded: シリーズ of label {HERO['id']}")
        for b in (b1, b2)
    ]
    # b1's credit from the first run stays; b2 gets none
    assert rows(migrated_db, VOLUME_CREDIT_QUERY) == [("1", "鈴木一郎", "挿絵者")]


def test_light_novel_publish_date_is_release_date(migrated_db):
    w = work("W1", "B")
    b = book("B1", w, "B", 1, **{"publish date": "2020-01-10"})
    run(migrated_db, records([w], [], [b]))
    assert rows(migrated_db, 'SELECT release_date FROM "体現形"') == [
        (dt.date(2020, 1, 10),)
    ]


def test_isbn_on_another_manifestation_is_a_conflict(migrated_db):
    # UNIQUE(isbn): the later record loads without it instead of failing
    w = work("W1", "A")
    a = manga("V1", w, 1, "A1", **{"Amazon page": AMAZON})
    b = manga("V2", w, 2, "A2", **{"Amazon page": AMAZON})
    records_ = records([w], [a, b])
    report = run(migrated_db, records_)
    assert [i.source_record for i in kinds(report, Kind.ISBN_CONFLICT)] == [b["id"]]
    assert rows(
        migrated_db,
        'SELECT k."巻次", t.isbn FROM "体現形" t JOIN "巻" k ON k.id = t."巻_id" '
        "ORDER BY 1",
    ) == [("1", ISBN), ("2", None)]
    before = rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2")
    report = run(migrated_db, records_)
    assert [i.source_record for i in kinds(report, Kind.ISBN_CONFLICT)] == [b["id"]]
    assert rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2") == before


def test_url_isbn_conflict_reported_once(migrated_db):
    w = work("W1", "A")
    v = manga(
        "V1",
        w,
        1,
        "A1",
        **{
            "Amazon page": AMAZON,
            "publisher page": "https://example.jp/9784088854083",
        },
    )
    report = run(migrated_db, records([w], [v]))
    assert [i.source_record for i in kinds(report, Kind.ISBN_CONFLICT)] == [v["id"]]
    assert rows(migrated_db, 'SELECT isbn FROM "体現形"') == [(None,)]


def test_airtable_title_fix_reaches_work(migrated_db):
    # An Airtable fix reaches an untouched row
    v_work = work("W1", "宝石の國")
    v = manga("V1", v_work, 1, "宝石の国１")
    run(migrated_db, records([v_work], [v]))
    fixed = work("W1", "宝石の国")
    run(migrated_db, records([fixed], [v]))
    assert rows(migrated_db, 'SELECT title FROM "著作"') == [("宝石の国",)]
    assert rows(migrated_db, 'SELECT count(*) FROM "巻"') == [(1,)]


def test_status_edit_survives(migrated_db):
    # An edit in the app survives a re-run
    w = work("W1", "A")
    v = manga("V1", w, 1, "A1", status="ordered")
    run(migrated_db, records([w], [v]))
    execute(migrated_db, "UPDATE \"個別資料\" SET status = 'boxed'")
    report = run(migrated_db, records([w], [manga("V1", w, 1, "A1")]))
    assert rows(migrated_db, 'SELECT status::text FROM "個別資料"') == [("boxed",)]
    edited = kinds(report, Kind.KEPT_EDITED)
    assert [(i.source_record, i.target.split()[0]) for i in edited] == [
        (v["id"], "個別資料")
    ]


def test_new_volume_on_rerun(migrated_db):
    # A new Airtable record is added on re-run
    w = work("W1", "A")
    first = manga("V1", w, 1, "A1")
    run(migrated_db, records([w], [first]))
    report = run(migrated_db, records([w], [first, manga("V2", w, 2, "A2")]))
    assert [i.kind for i in report.items] == [Kind.UNKNOWN_CREDIT]
    assert [r[3] for r in rows(migrated_db, VOLUME_QUERY)] == ["1", "2"]
    assert rows(migrated_db, 'SELECT count(*) FROM "体現形"') == [(2,)]
    assert rows(migrated_db, 'SELECT count(*) FROM "個別資料"') == [(2,)]


def test_deleted_copy_stays_deleted(migrated_db):
    # A row deleted in the app stays deleted
    w = work("W1", "A")
    v = manga("V1", w, 1, "A1")
    run(migrated_db, records([w], [v]))
    delete_copies(migrated_db)
    report = run(migrated_db, records([w], [v]))
    assert rows(migrated_db, 'SELECT count(*) FROM "個別資料"') == [(0,)]
    assert [i.source_record for i in kinds(report, Kind.KEPT_DELETED)] == [v["id"]]


def test_airtable_deletion_reported(migrated_db):
    # A record deleted from Airtable is reported, not deleted
    w = work("W1", "A")
    a, b = manga("V1", w, 1, "A1"), manga("V2", w, 2, "A2")
    run(migrated_db, records([w], [a, b]))
    report = run(migrated_db, records([w], [a]))
    gone = kinds(report, Kind.GONE)
    assert [(i.source_table, i.source_record) for i in gone] == [("紙単行本", b["id"])]
    assert rows(migrated_db, 'SELECT count(*) FROM "個別資料"') == [(2,)]


def test_unloaded_label_is_unresolved(migrated_db):
    w = work("W1", "A")
    nameless = rec("LX", **{"出版社": [JP_PUB["id"]]})  # SKIPPED by レーベル
    v = manga("V1", w, 1, "A1", label=nameless)
    all_records = records([w], [v])
    all_records["レーベル"].append(nameless)
    report = run(migrated_db, all_records)
    assert [i.source_record for i in kinds(report, Kind.UNRESOLVED)] == [v["id"]]
    assert rows(migrated_db, 'SELECT count(*) FROM "体現形"') == [(0,)]


def test_step_is_registered_for_both_tables():
    import importlib.util

    from tests.load.conftest import REPO

    spec = importlib.util.spec_from_file_location(
        "load_cli_reg_volumes", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["紙単行本"] is volumes.step
    assert module.STEPS["書籍"] is volumes.step


COPIES = """
SELECT s.source_record, i.copy_number FROM ingest.load_source s
JOIN "個別資料" i ON i.id = (s.target_key ->> 'id')::int
WHERE s.target_table = '個別資料' ORDER BY 1
"""


def test_copy_numbers_stay_when_a_copy_is_added(migrated_db):
    w = work("W1", "A")
    v5, v7 = manga("V5", w, 1, "A1"), manga("V7", w, 1, "A1")
    run(migrated_db, records([w], [v5, v7]))
    assert rows(migrated_db, COPIES) == [(v5["id"], 1), (v7["id"], 2)]
    v3 = manga("V3", w, 1, "A1")  # sorts first: the new primary
    for _ in range(2):  # the second re-run changes nothing
        report = run(migrated_db, records([w], [v3, v5, v7]))
        assert not kinds(report, Kind.TWIN_DISAGREES)
        assert not kinds(report, Kind.MOVED)
        assert not kinds(report, Kind.GONE)
        assert rows(migrated_db, COPIES) == [
            (v3["id"], 3),
            (v5["id"], 1),
            (v7["id"], 2),
        ]
    assert rows(migrated_db, 'SELECT count(*) FROM "個別資料"') == [(3,)]
    assert rows(migrated_db, 'SELECT count(*) FROM "体現形"') == [(1,)]


def test_deleting_copy_one_keeps_copy_two(migrated_db):
    w = work("W1", "A")
    v1, v2 = manga("V1", w, 1, "A1"), manga("V2", w, 1, "A1")
    run(migrated_db, records([w], [v1, v2]))
    for _ in range(2):
        report = run(migrated_db, records([w], [v2]))
        assert [
            (i.kind, i.source_record)
            for i in report.items
            if i.kind != Kind.UNKNOWN_CREDIT
        ] == [(Kind.GONE, v1["id"])]
        assert rows(migrated_db, COPIES) == [(v1["id"], 1), (v2["id"], 2)]


def test_role_change_removes_the_old_credit(migrated_db):
    w = work("W1", "B")
    run(migrated_db, records([w], [], [book("B1", w, "B", 1, 挿絵画家=[SUZUKI["id"]])]))
    changed = book("B1", w, "B", 1, 作家=[SATO["id"], SUZUKI["id"]])
    report = run(migrated_db, records([w], [], [changed]))
    assert not kinds(report, Kind.GONE)
    removed = kinds(report, Kind.LINK_REMOVED)
    assert [i.source_record for i in removed] == [changed["id"]]
    assert removed[0].target.startswith("関連 ")
    assert len(rows(migrated_db, CREDIT_QUERY)) == 2  # the old credit is gone
    # A dropped credit edited in Postgres is kept, reported KEPT_EDITED by
    # withdraw only, not also GONE (link tables are left to withdraw, D8).
    execute(
        migrated_db,
        'UPDATE "関連" SET "個人_id" = (SELECT id FROM "個人" WHERE "優先名称" = %s) '
        'WHERE "個人_id" = (SELECT id FROM "個人" WHERE "優先名称" = %s)',
        ("山田太郎", "鈴木一郎"),
    )
    report = run(migrated_db, records([w], [], [book("B1", w, "B", 1)]))
    assert [(i.kind, i.target.split()[0]) for i in report.items] == [
        (Kind.KEPT_EDITED, "関連")
    ]
    assert len(rows(migrated_db, CREDIT_QUERY)) == 2


def test_volume_title_drops_the_edition_marker(migrated_db):
    w = work("W1", "宝石の国")
    run(migrated_db, records([w], [manga("V1", w, 13, "宝石の国１３（特装版）")]))
    assert [r[4] for r in rows(migrated_db, VOLUME_QUERY)] == ["宝石の国１３"]


ITEMS_BY_RECORD = """
SELECT s.source_record, k."巻次", t."版表示", t.isbn, i.copy_number
FROM ingest.load_source s
JOIN "個別資料" i ON i.id = (s.target_key ->> 'id')::int
JOIN "体現形" t ON t.id = i."体現形_id" JOIN "巻" k ON k.id = t."巻_id"
WHERE s.target_table = '個別資料' ORDER BY 1
"""


def count(dsn, table):
    return rows(dsn, f'SELECT count(*) FROM "{table}"')[0][0]


def count_where(dsn, condition):
    return rows(dsn, f'SELECT count(*) FROM "関連" WHERE {condition}')[0][0]


@pytest.mark.parametrize("leaving", ["V7", "V5"])  # a copy, or the primary
def test_copy_leaving_its_edition_by_巻次(migrated_db, leaving):
    w = work("W1", "A")
    v5, v7 = manga("V5", w, 1, "A"), manga("V7", w, 1, "A")
    run(migrated_db, records([w], [v5, v7]))
    stays = v7 if leaving == "V5" else v5
    left = manga(leaving, w, 2, "A")
    for _ in range(2):
        report = run(migrated_db, records([w], [stays, left]))
        assert not kinds(report, Kind.TWIN_DISAGREES)
        assert not kinds(report, Kind.MOVED)
        assert (count(migrated_db, "巻"), count(migrated_db, "体現形")) == (2, 2)
        by_record = {r[0]: r[1:] for r in rows(migrated_db, ITEMS_BY_RECORD)}
        assert by_record[left["id"]] == ("2", "通常版", None, 1)
        assert by_record[stays["id"]][0] == "1"
        # Each 体現形 keeps one シリーズ membership: the copy's link follows it
        # and is not withdrawn (D8).
        assert count(migrated_db, "体現形_シリーズ") == 2
        assert not kinds(report, Kind.LINK_REMOVED)


def test_copy_leaving_its_edition_by_版表示(migrated_db):
    w = work("W1", "A")
    v5, v7 = manga("V5", w, 1, "A1"), manga("V7", w, 1, "A1")
    run(migrated_db, records([w], [v5, v7]))
    special = manga("V7", w, 1, "A1（特装版）")
    for _ in range(2):
        report = run(migrated_db, records([w], [v5, special]))
        assert not kinds(report, Kind.TWIN_DISAGREES)
        assert (count(migrated_db, "巻"), count(migrated_db, "体現形")) == (1, 2)
        by_record = {r[0]: r[1:] for r in rows(migrated_db, ITEMS_BY_RECORD)}
        assert by_record[special["id"]] == ("1", "特装版", None, 1)
        assert by_record[v5["id"]] == ("1", "通常版", None, 1)


def test_copy_leaving_its_edition_by_isbn(migrated_db):
    w = work("W1", "A")
    v5 = manga("V5", w, 1, "A1", **{"Amazon page": AMAZON})
    v7 = manga("V7", w, 1, "A1", **{"Amazon page": AMAZON})
    run(migrated_db, records([w], [v5, v7]))
    other = manga("V7", w, 1, "A1", **{"publisher page": "https://x.jp/9784088854083"})
    for _ in range(2):
        report = run(migrated_db, records([w], [v5, other]))
        assert not kinds(report, Kind.TWIN_DISAGREES)
        assert (count(migrated_db, "巻"), count(migrated_db, "体現形")) == (1, 2)
        by_record = {r[0]: r[1:] for r in rows(migrated_db, ITEMS_BY_RECORD)}
        assert by_record[other["id"]] == ("1", "通常版", "9784088854083", 1)
        assert by_record[v5["id"]] == ("1", "通常版", ISBN, 1)


def test_deleted_manifestation_is_only_kept_deleted(migrated_db):
    w = work("W1", "A")
    v = manga("V1", w, 1, "A1")
    run(migrated_db, records([w], [v]))
    execute(migrated_db, 'DELETE FROM "体現形_シリーズ"')
    delete_copies(migrated_db)
    delete_releases(migrated_db)
    for _ in range(2):
        report = run(migrated_db, records([w], [v]))
        assert [
            (i.kind, i.target.split()[0])
            for i in report.items
            if i.kind != Kind.UNKNOWN_CREDIT
        ] == [(Kind.KEPT_DELETED, "体現形")]
    # Blocked below its 体現形, the copy keeps the 著作 credit Airtable dropped
    # (D8): withdraw leaves a blocked table alone.
    report = run(
        migrated_db, records([w], [manga("V1", w, 1, "A1", 著者=[SATO["id"]])])
    )
    assert not kinds(report, Kind.LINK_REMOVED)
    assert ("山田太郎", "unknown", "著作", "A", None) in rows(migrated_db, CREDIT_QUERY)


def test_gap_run_follows_its_record_to_another_expression(migrated_db):
    # A gap run's ledger part names its 表現形 (ruling T7 I-a): a record that
    # moves to another 表現形 gets a new run, and the old one is reported, not
    # MOVED onto the new 表現形 (which would leave the edition UNRESOLVED).
    w = work("W1", "めぞん一刻", **{"licensed?": True, "licensed title": "Maison"})
    wide = manga("V1", w, 1, "めぞん一刻（ワイド版）①")
    plain = manga("V2", w, 1, "めぞん一刻 1")
    run(migrated_db, records([w], [wide, plain]))
    moved = manga("V1", w, 1, "Maison Ikkoku (ワイド版) 1", label=US_LABEL)
    for _ in range(2):
        report = run(migrated_db, records([w], [moved, plain]))
        assert not kinds(report, Kind.MOVED)
        assert not kinds(report, Kind.UNRESOLVED)
        gone = kinds(report, Kind.GONE)
        assert [(i.source_record, i.detail.split(" part ")[0]) for i in gone] == [
            (moved["id"], "no longer produced: edition_run")
        ]
        assert rows(
            migrated_db,
            'SELECT e.language::text FROM edition_run r JOIN "表現形" e '
            "ON e.id = r.\"表現形_id\" WHERE r.edition_type = 'ワイド版' ORDER BY 1",
        ) == [("en",), ("ja",)]
        assert (
            "めぞん一刻",
            "en",
            "ワイド版",
            "1",
            "Maison Ikkoku (ワイド版) 1",
        ) in rows(migrated_db, VOLUME_QUERY)


class _Bucket:
    """A stand-in Storage: every upload succeeds."""

    def exists(self, bucket, path):
        return False

    def upload(self, bucket, path, data, mime):
        pass


def test_owner_switching_the_main_cover_is_not_kept_edited(migrated_db):
    # is_main is sticky (the owner picks the main cover): switching it in
    # Postgres must not report KEPT_EDITED or hold back the rest of the row.
    import storage

    files = {"u1": (b"\xff\xd8one", "image/jpeg"), "u2": (b"\xff\xd8two", "image/jpeg")}
    images = storage.Images(_Bucket(), fetch=lambda url: files[url])
    covers = [
        {"url": u, "type": "image/jpeg", "filename": f"{u}.jpg"} for u in ("u1", "u2")
    ]
    w = work("W1", "A")
    v = manga("V1", w, 1, "A1", 書影=covers)

    def load_with_images():
        run(migrated_db, records([w], [v]))  # every step; covers below
        with psycopg.connect(migrated_db) as conn:
            report = Report()
            volumes.step(conn, records([w], [v]), report, images)
            conn.commit()
        return report

    load_with_images()
    mains = 'SELECT image_path, is_main FROM "書影" ORDER BY image_path'
    first = rows(migrated_db, mains)
    assert sorted(m for _, m in first) == [False, True]
    other = next(path for path, main in first if not main)
    with psycopg.connect(migrated_db) as conn:
        conn.execute('UPDATE "書影" SET is_main = false')
        conn.execute('UPDATE "書影" SET is_main = true WHERE image_path = %s', (other,))
    report = load_with_images()
    assert not kinds(report, Kind.KEPT_EDITED)
    assert rows(migrated_db, mains) == [(path, not main) for path, main in first]


def test_volume_of_publisher_deleted_in_postgres_is_unresolved(migrated_db):
    # labels.publisher_ids leaves out a 出版社 deleted in the app: its label
    # and volumes are UNRESOLVED, with no FK violation.
    w = work("W1", "A")
    v = manga("V1", w, 1, "A1")
    with psycopg.connect(migrated_db) as conn:
        publishers.step(conn, records([w]), Report())
        conn.commit()
        conn.execute('DELETE FROM "出版社" WHERE native_name = %s', ("講談社",))
        conn.commit()
    report = run(migrated_db, records([w], [v]))
    assert [i.source_record for i in kinds(report, Kind.UNRESOLVED)] == [v["id"]]
    assert count(migrated_db, "体現形") == 0


def test_studio_proteus_tpb_gets_its_own_english_run(migrated_db):
    w = work("W1", "攻殻機動隊", **{"licensed?": True, "licensed title": "GitS"})
    plain = manga("V1", w, 1, "Ghost in the Shell", label=US_LABEL)
    tpb = manga("V2", w, 1, "Ghost in the Shell [Studio Proteus TPB]", label=US_LABEL)
    report = run(migrated_db, records([w], [plain, tpb]))
    assert not kinds(report, Kind.MERGED)
    assert rows(
        migrated_db,
        "SELECT e.language::text, r.edition_type::text FROM edition_run r "
        'JOIN "表現形" e ON e.id = r."表現形_id" '
        "WHERE e.language = 'en' ORDER BY 1, 2",
    ) == [("en", "ワイド版"), ("en", "単行本")]
    assert [r[2:5] for r in rows(migrated_db, VOLUME_QUERY)] == [
        ("ワイド版", "1", "Ghost in the Shell [Studio Proteus TPB]"),
        ("単行本", "1", "Ghost in the Shell"),
    ]
