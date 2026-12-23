"""The purchases step: Airtable 購入 -> 購入 and its lines (design D21)."""

import importlib.util
from datetime import UTC, datetime

import psycopg
import pytest

import config
import coverage
import ledger
import purchases
import stores
from purchases import StoreRow
from report import Kind, Report
from tests.load.conftest import REPO, rec
from tests.load.test_load_volumes import manga, records, run as run_volumes, work

SHINJUKU = "Kinokuniya Shinjuku Main Store"
STORE_JP = rec("S1", name=f"{SHINJUKU} (紀伊國屋書店 新宿本店)", country="日本")
STORE_US = rec("S2", name="Kinokuniya SF", country="USA")
STORE_CA = rec("S3", name="Toronto Books", country="Canada")
KS = StoreRow(1, "jp", "Asia/Tokyo", SHINJUKU, "紀伊國屋書店 新宿本店")
SF = StoreRow(2, "us", "America/Los_Angeles", "Kinokuniya SF", None)
STORES = {STORE_JP["id"]: KS, STORE_US["id"]: SF}
COPIES = {"recV1": 11, "recV2": 12, "recV3": 13}
NOON = datetime(2025, 12, 27, 3, 0, tzinfo=UTC)


def purchase(suffix, store=STORE_JP["id"], day="2025-12-27", name=None, **fields):
    fields = {"date": day, "販売店": [store] if store else [], **fields}
    fields.setdefault("name", name or f"{day} {SHINJUKU}")
    return rec(suffix, **fields)


def plan(*recs, taken=(), copies=COPIES, stores=STORES, **kwargs):
    report = Report()
    desired, lines = purchases.plan(
        list(recs), stores, copies, set(taken), report, **kwargs
    )
    return desired, lines, report


def times(desired):
    return {d.source_record: d.values["purchased_at"] for d in desired}


def test_plan_noon_in_the_store_zone():
    # "A purchase with its copies": noon in Tokyo is 03:00 UTC
    p = purchase("1", volumes=["recV3", "recV1"], **{"LN volumes": ["recV2"]})
    (d,), lines, report = plan(p)
    assert d.values["purchased_at"] == NOON
    assert d.natural == {
        "小売店_id": 1,
        "purchased_at": NOON,
        "store_transaction_id": None,
    }
    assert d.sticky == {"purchased_at"} and (d.source_table, d.target_table) == (
        "購入",
        "購入",
    )
    assert lines == {p["id"]: [11, 12, 13]}
    assert report.items == []


def test_collision_offsets():
    # "Collision offsets": by Created, then record id; a taken minute is skipped
    a = purchase("A", Created="2025-12-27T02:00:00.000Z")
    b = purchase("B", Created="2025-12-27T01:00:00.000Z")
    c = purchase("C", Created="2025-12-27T01:00:00.000Z")
    desired, _, report = plan(a, b, c)
    assert [d.source_record for d in desired] == [a["id"], b["id"], c["id"]]
    t = times(desired)
    assert [t[x["id"]].strftime("%H:%M") for x in (b, c, a)] == [
        "03:00",
        "03:01",
        "03:02",
    ]
    assert [i.kind for i in report.items] == [Kind.MOVED, Kind.MOVED]
    # a rerun keeps the minutes, and reports MOVED only for a purchase not yet
    # written (#304): C, not A
    rerun, _, report = plan(a, b, c, loaded=frozenset({a["id"], b["id"]}))
    assert times(rerun) == t
    assert [(i.kind, i.source_record) for i in report.items] == [(Kind.MOVED, c["id"])]
    # a board purchase at 12:00 and 12:02 holds those minutes
    taken = {(1, NOON), (1, NOON.replace(minute=2))}
    desired, _, _ = plan(a, b, c, taken=taken)
    t = times(desired)
    assert [t[x["id"]].strftime("%H:%M") for x in (b, c, a)] == [
        "03:01",
        "03:03",
        "03:04",
    ]


def test_order_id_keeps_noon():
    # "An order id tells purchases apart"
    a = purchase("A", **{"store order ID": "X-1"})
    b = purchase("B", **{"store order ID": "X-2"})
    c = purchase("C")
    desired, _, report = plan(a, b, c)
    assert set(times(desired).values()) == {NOON}
    assert report.items == []
    assert {d.natural["store_transaction_id"] for d in desired} == {"X-1", "X-2", None}
    # a blank order id is none, so two blank ones are not merged
    desired, _, _ = plan(c, purchase("D", **{"store order ID": " "}))
    assert [d.natural["store_transaction_id"] for d in desired] == [None, None]


def test_same_order_id_same_day_merged():
    a = purchase("A", **{"store order ID": "X-1", "Created": "2025-12-27T01:00:00Z"})
    b = purchase(
        "B",
        **{
            "store order ID": "X-1",
            "Created": "2025-12-27T02:00:00Z",
            "volumes": ["recV2"],
        },
    )
    a["fields"]["volumes"] = ["recV1"]
    desired, lines, report = plan(b, a)
    assert [d.source_record for d in desired] == [a["id"]]
    assert lines == {a["id"]: [11, 12]}
    (item,) = report.items
    assert (item.kind, item.source_record, item.candidates) == (
        Kind.FOLDED,
        b["id"],
        a["id"],
    )
    assert a["id"] in item.detail
    # The twin wrote nothing of its own: it is loaded when its first twin is
    # (design D1, rule 2), so the coverage check never calls it unaccounted.
    report.mark_loaded("購入", a["id"])
    assert coverage.classify("購入", b["id"], report) is coverage.Category.LOADED


@pytest.mark.parametrize(
    ("fields", "store", "expected"),
    [
        ({"total $": 87.93}, STORE_JP["id"], ("usd", "87.93", None, None)),
        ({"total ¥": 1200}, STORE_US["id"], ("jpy", "1200", None, None)),
        (
            {"total ¥": 1200, "total $": 8.5},
            STORE_US["id"],
            ("usd", "8.5", "1200", "jpy"),
        ),
        (
            {"total ¥": 1200, "total $": 8.5},
            STORE_JP["id"],
            ("jpy", "1200", "8.5", "usd"),
        ),
        ({"shipping": 500}, STORE_US["id"], ("jpy", None, None, None)),
        ({}, STORE_US["id"], ("usd", None, None, None)),
        ({}, STORE_JP["id"], ("jpy", None, None, None)),
    ],
    ids=[
        "only-dollars",
        "only-yen-at-a-us-store",
        "both-at-a-us-store",
        "both-at-a-jp-store",
        "only-shipping",
        "neither-us",
        "neither-jp",
    ],
)
def test_currency_rules(fields, store, expected):
    # "A dollar purchase"
    ((d,), _, _) = plan(purchase("1", store=store, **fields))
    v = d.values
    amount = lambda x: None if x is None else str(x)  # noqa: E731
    assert (
        v["currency"],
        amount(v["total"]),
        amount(v["settled_amount"]),
        v["settled_currency"],
    ) == expected


def test_shipping_in_yen_on_a_dollar_receipt_goes_to_notes():
    p = purchase(
        "1",
        store=STORE_US["id"],
        name="2025-12-27 Kinokuniya SF",
        **{"total $": 20, "shipping": 500, "notes": "hi"},
    )
    (d,), _, report = plan(p)
    assert d.values["shipping"] is None
    assert d.values["notes"].startswith("hi\n") and "¥500" in d.values["notes"]
    (item,) = report.items
    assert item.kind is Kind.SUMMARY and "¥500" in item.detail
    # in yen it is the shipping
    (d,), _, _ = plan(purchase("2", **{"total ¥": 900, "shipping": 500}))
    assert str(d.values["shipping"]) == "500" and d.values["notes"] is None


def test_name_mismatch_reported():
    # "The name disagrees": loaded as dated and linked, both values named
    odd = purchase("1", name="2025-12-26 cdjapan")
    good = purchase(
        "2", name="2025-12-27 紀伊國屋書店　新宿本店", **{"store order ID": "Z"}
    )
    desired, _, report = plan(odd, good)
    assert len(desired) == 2 and times(desired)[odd["id"]] == NOON
    (item,) = report.items
    assert (item.kind, item.source_record) == (Kind.NAME_MISMATCH, odd["id"])
    assert "2025-12-26 cdjapan" in item.detail and "2025-12-27" in item.detail
    assert SHINJUKU in item.detail


def test_no_store_skipped():
    # "No store", and a store the stores step did not load: both skipped
    # with their own reason
    none = purchase("1", store=None)
    unloaded = purchase("2", store="recCA")
    desired, lines, report = plan(none, unloaded)
    assert desired == [] and lines == {}
    assert [i.kind for i in report.items] == [Kind.SKIPPED, Kind.SKIPPED]
    assert "no store link" in report.items[0].detail
    assert "recCA" in report.items[1].detail
    assert "not loaded by the stores step" in report.items[1].detail


def test_fees_reported():
    (d,), _, report = plan(purchase("1", fees=300))
    assert "fees" not in d.values
    (item,) = report.items
    assert (item.kind, item.source_record) == (Kind.SUMMARY, "rec" + "1".rjust(14, "0"))
    assert "300" in item.detail


def test_issues_and_digital_counted():
    p = purchase("1", issues=["recI1", "recI2"], 電子の巻=["recD1"])
    (d,), lines, report = plan(p)
    assert lines == {p["id"]: []}
    assert [i.detail for i in report.items] == [
        "2 issues links not loaded",
        "1 電子の巻 links not loaded",
    ]


def test_copy_on_two_purchases_earlier_keeps_it():
    later = purchase("A", day="2025-12-28", volumes=["recV1", "recV2"])
    earlier = purchase("B", volumes=["recV1"])
    desired, lines, report = plan(later, earlier)
    assert lines == {earlier["id"]: [11], later["id"]: [12]}
    (item,) = report.items
    assert (item.kind, item.source_record) == (Kind.SKIPPED, later["id"])
    assert "copy 11" in item.detail and earlier["id"] in item.detail


def test_shipping_method_without_a_row_is_left_empty():
    p = purchase("1", **{"shipping method": "Pigeon"})
    (d,), _, report = plan(p, shipping_methods=frozenset({"EMS"}))
    assert d.values["shipping_method"] is None
    assert [i.kind for i in report.items] == [Kind.UNRESOLVED]
    (d,), _, report = plan(
        purchase("2", **{"shipping method": "EMS"}), shipping_methods=frozenset({"EMS"})
    )
    assert d.values["shipping_method"] == "EMS" and report.items == []


def test_step_is_registered():
    spec = importlib.util.spec_from_file_location(
        "load_cli_reg_purchases", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["購入"] is purchases.step
    assert config.AIRTABLE_TABLES["購入"] == "tblUYSZt2peIFw2Xa"
    assert config.PRIMARY_FIELD["購入"] == "name"
    keys = list(config.AIRTABLE_TABLES)
    assert keys.index("購入") > max(
        keys.index(k) for k in ("stores", "紙単行本", "書籍")
    )
    assert Kind.NAME_MISMATCH == "name-mismatch"


# Docker

FOLLOWED = work("W1", "宝石の国")
COLLECTED = work("W2", "完結した本", 完結=True)
M1 = manga("M1", FOLLOWED, 1, "宝石の国１")
M2 = manga("M2", FOLLOWED, 2, "宝石の国２")
M3 = manga("M3", COLLECTED, 1, "完結した本１")


def load_world(dsn, *store_records):
    """Works, three copies and the stores, loaded as the earlier steps do."""
    all_records = records([FOLLOWED, COLLECTED], [M1, M2, M3])
    all_records["stores"] = list(store_records)
    run_volumes(dsn, all_records)
    with psycopg.connect(dsn) as conn:
        stores.load(conn, all_records["stores"], Report())
        conn.commit()


def load_purchases(dsn, *recs):
    report = Report()
    with psycopg.connect(dsn) as conn:
        ids = purchases.load(conn, list(recs), report)
        conn.commit()
    return ids, report


def rows(dsn, query, params=()):
    with psycopg.connect(dsn) as conn:
        return conn.execute(query, params).fetchall()


def copy_ids(dsn):
    with psycopg.connect(dsn) as conn:
        return {
            r: k["id"]
            for r, k in ledger.target_keys(conn, "紙単行本", "個別資料").items()
        }


@pytest.mark.docker
def test_load_purchase_with_copies(migrated_db):
    load_world(migrated_db, STORE_JP, STORE_US)
    copies = copy_ids(migrated_db)
    statuses = rows(migrated_db, 'SELECT id, status FROM "個別資料" ORDER BY id')
    p = purchase(
        "P1",
        volumes=[M3["id"], M1["id"], M2["id"]],
        **{"total ¥": 1650, "store order ID": None, "status": "shelved"},
    )
    ids, report = load_purchases(migrated_db, p)
    assert report.items == []
    assert rows(
        migrated_db,
        'SELECT "小売店_id" IS NOT NULL, purchased_at, currency::text, total,'
        " status::text FROM 購入",
    ) == [(True, NOON, "jpy", 1650, "shelved")]
    # a line per copy in 個別資料 id order, no price, no prior fact, the work
    # fact as of now, no discovery fact, and no change to a copy
    assert rows(
        migrated_db,
        'SELECT l.line_number, i."個別資料_id", l.price, l.currency::text, w.work::text'
        " FROM purchase_line AS l JOIN purchase_item AS i ON i.purchase_line_id = l.id"
        " JOIN purchase_line_work AS w ON w.purchase_line_id = l.id"
        " ORDER BY l.line_number",
    ) == [
        (
            n,
            c,
            None,
            "jpy",
            "collected_work" if c == copies[M3["id"]] else "followed_series",
        )
        for n, c in enumerate(sorted(copies.values()), 1)
    ]
    for table in ("purchase_line_prior_status", "purchase_line_prior_kind"):
        assert rows(migrated_db, f"SELECT count(*) FROM {table}") == [(0,)]
    assert rows(migrated_db, "SELECT count(*) FROM purchase_line_discovery") == [(0,)]
    assert (
        rows(migrated_db, 'SELECT id, status FROM "個別資料" ORDER BY id') == statuses
    )

    # "Re-run": nothing written, nothing reported
    def state():
        return rows(
            migrated_db,
            "SELECT (SELECT array_agg(written_at ORDER BY target_key::text) FROM ingest.load_target"
            "  WHERE target_table = '購入'),"
            " (SELECT array_agg(modified_at) FROM 購入),"
            " (SELECT count(*) FROM purchase_line),"
            " (SELECT count(*) FROM purchase_item)",
        )

    before = state()
    ids2, report = load_purchases(migrated_db, p)
    assert (ids2, report.items, state()) == (ids, [], before)
    # the owner corrects the time: no second 購入, no edit reported
    with psycopg.connect(migrated_db) as conn:
        conn.execute("UPDATE 購入 SET purchased_at = purchased_at + interval '3 hours'")
        conn.commit()
    ids3, report = load_purchases(migrated_db, p)
    assert (ids3, report.items) == (ids, [])
    assert rows(migrated_db, "SELECT count(*) FROM 購入") == [(1,)]


@pytest.mark.docker
def test_copy_with_a_board_line_is_skipped(migrated_db):
    # Review Focus 3: the purchase loads without the line, and no 23505 stops it
    load_world(migrated_db, STORE_JP, STORE_US)
    copies = copy_ids(migrated_db)
    taken = copies[M2["id"]]
    with psycopg.connect(migrated_db) as conn:
        (store,) = conn.execute("SELECT id FROM 小売店 WHERE country = 'jp'").fetchone()
        (board,) = conn.execute(
            'INSERT INTO 購入 ("小売店_id", purchased_at, currency)'
            " VALUES (%s, '2025-12-01 10:00+09', 'jpy') RETURNING id",
            (store,),
        ).fetchone()
        (line,) = conn.execute(
            "INSERT INTO purchase_line (購入_id, currency, line_number)"
            " VALUES (%s, 'jpy', 1) RETURNING id",
            (board,),
        ).fetchone()
        conn.execute(
            'INSERT INTO purchase_item ("個別資料_id", purchase_line_id) VALUES (%s, %s)',
            (taken, line),
        )
        conn.commit()
    p = purchase("P1", volumes=[M1["id"], M2["id"]])
    ids, report = load_purchases(migrated_db, p)
    (item,) = report.items
    assert (item.kind, item.source_record) == (Kind.SKIPPED, p["id"])
    assert f"copy {taken}" in item.detail and f"購入 {board}" in item.detail
    assert rows(
        migrated_db,
        'SELECT l."購入_id", i."個別資料_id" FROM purchase_item AS i'
        " JOIN purchase_line AS l ON l.id = i.purchase_line_id ORDER BY 1",
    ) == [(board, taken), (ids[p["id"]], copies[M1["id"]])]


@pytest.mark.docker
def test_purchase_at_an_unloaded_store_is_skipped_with_the_reason(migrated_db):
    # Canada has no default time zone, so its store is not loaded (task 6); a
    # purchase there is named, with the store record, not lost
    load_world(migrated_db, STORE_JP, STORE_CA)
    elsewhere = purchase("P1", store=STORE_CA["id"], volumes=[M1["id"]])
    nowhere = purchase("P2", store=None)
    ids, report = load_purchases(migrated_db, elsewhere, nowhere)
    assert ids == {}
    by_record = {i.source_record: i for i in report.items}
    assert {i.kind for i in report.items} == {Kind.SKIPPED}
    assert STORE_CA["id"] in by_record[elsewhere["id"]].detail
    assert "not loaded by the stores step" in by_record[elsewhere["id"]].detail
    assert "no store link" in by_record[nowhere["id"]].detail
    assert rows(migrated_db, "SELECT count(*) FROM 購入") == [(0,)]


@pytest.mark.docker
def test_stops_when_stores_or_volumes_are_not_loaded(migrated_db):
    with pytest.raises(purchases.LedgerMissing, match="loaded first"):
        load_purchases(migrated_db, purchase("P1"))
