"""The record run (design D16, D21): dry runs, replays, skips, refusals, and a
receipt replacing the loaded purchases it matches. Docker; no NDL, no network."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest

import purchases
import transcripts
from psycopg.types.json import Jsonb
from openpyxl import load_workbook

from report import Kind, Report
from tests.load.conftest import rec
from tests.receipts.world import (
    FIXTURES,
    STORES,
    build,
    counts,
    fill,
    record,
    review,
    sheet_rows,
    sql,
)

pytestmark = pytest.mark.docker

RECEIPTS = {r.id: r for r in transcripts.read(FIXTURES)}
ANIMATE = "2026-01-08-animate-umeda"
MARUZEN = "2026-01-08-maruzen-junkudo-umeda"
SHOSEN = "2025-12-25-shosen-book-tower"
BOOKOFF = "2025-12-27-bookoff-akihabara"


def test_clean_printed_number_cases(migrated_db):
    # The server's cleaning, on the cases the board's cleanReceiptNumber runs
    # (tests/app/test_shop_receipt.py): board and server clean alike, which
    # the board's clash hold relies on (purchase-transaction-number D2, D8).
    cases = json.loads(
        (Path(__file__).parents[1] / "printed_number_cases.json").read_text()
    )
    got = sql(
        migrated_db,
        "SELECT array_agg(clean_printed_number(c ->> 0) ORDER BY n)"
        " FROM jsonb_array_elements(%s) WITH ORDINALITY AS e (c, n)",
        (Jsonb(cases),),
    )[0][0]
    assert got == [clean for _, clean in cases]


def isbns(rid):
    return [
        ln.code for ln in RECEIPTS[rid].lines if ln.code and ln.code.startswith("978")
    ]


@pytest.fixture
def dirs(tmp_path):
    d = tmp_path / "receipts"
    shutil.copytree(FIXTURES, d)
    return d, tmp_path / "out"


def accept_all(rid):
    return {
        (rid, ln.line, 1): ("accept", None, None)
        for ln in RECEIPTS[rid].lines
        if not ln.kind
    }


def purchase_rows(dsn):
    return sql(
        dsn,
        "SELECT label, line_count, total_differs FROM purchase_summary ORDER BY label",
    )


def test_dry_run_writes_nothing(migrated_db, dirs, monkeypatch):
    # "A record run without apply"
    d, out = dirs
    build(migrated_db, isbns(ANIMATE))
    path = review(migrated_db, monkeypatch, d, out)
    fill(path, [ANIMATE])
    before = counts(migrated_db)
    o = record(migrated_db, path, d, out, apply=False)[ANIMATE]
    assert (o.status, o.applied, o.summary["line_count"]) == ("recorded", False, 3)
    assert o.summary["label"] == "2026-01-08 16:29 animate Umeda"
    assert counts(migrated_db) == before


def test_confirmed_twice_records_once(migrated_db, dirs, monkeypatch):
    # "Confirmed twice": one 購入, three lines; the second run is a replay
    d, out = dirs
    copies = build(migrated_db, isbns(ANIMATE))
    path = review(migrated_db, monkeypatch, d, out)
    fill(path, [ANIMATE])
    first = record(migrated_db, path, d, out, apply=True)[ANIMATE]
    assert (first.status, first.applied) == ("recorded", True)
    again = record(migrated_db, path, d, out, apply=True)[ANIMATE]
    assert again.status == "replayed" and again.summary["id"] == first.summary["id"]
    assert purchase_rows(migrated_db) == [("2026-01-08 16:29 animate Umeda", 3, False)]
    # a past receipt: brought home, each owned copy keeps its status
    assert sql(
        migrated_db,
        'SELECT b.status::text, array_agg(i."個別資料_id" ORDER BY l.line_number),'
        " array_agg(c.status::text) FROM 購入 AS b JOIN purchase_line AS l ON l.購入_id = b.id"
        ' JOIN purchase_item AS i ON i.purchase_line_id = l.id JOIN "個別資料" AS c'
        ' ON c.id = i."個別資料_id" GROUP BY b.status',
    ) == [("brought home", [copies[i] for i in isbns(ANIMATE)], ["shelved"] * 3)]


def test_changed_catalogue_skips_the_receipt(migrated_db, dirs, monkeypatch):
    # "The catalogue changed since the review": the board buys line 2's copy
    d, out = dirs
    copies = build(migrated_db, isbns(ANIMATE))
    wanted = copies[isbns(ANIMATE)[1]]
    sql(migrated_db, "UPDATE \"個別資料\" SET status = 'want' WHERE id = %s", (wanted,))
    path = review(migrated_db, monkeypatch, d, out)
    fill(path, [ANIMATE], accept_all(ANIMATE))
    (store,) = sql(
        migrated_db, "SELECT id FROM 小売店 WHERE english_name = 'animate Umeda'"
    )[0]
    sql(
        migrated_db,
        "SELECT record_purchase(gen_random_uuid(), %s, now(), 'jpy',"
        " jsonb_build_array(jsonb_build_object('個別資料_id', %s::integer, 'price', 616)))",
        (store, wanted),
    )
    o = record(migrated_db, path, d, out, apply=True)[ANIMATE]
    assert o.status == "skipped"
    assert o.reason == "line 2: the proposal changed since the review"
    assert sql(migrated_db, "SELECT count(*) FROM 購入") == [(1,)]  # the board's


def test_undecided_title_line_skips(migrated_db, dirs, monkeypatch):
    # "A title line left undecided"
    d, out = dirs
    path = review(migrated_db, monkeypatch, d, out)
    fill(path, [BOOKOFF], {(BOOKOFF, 1, 1): ("leave unmatched", None, None)})
    o = record(migrated_db, path, d, out, apply=True)[BOOKOFF]
    assert o.status == "skipped"
    assert o.reason.startswith("line 2: no decision; line 3: no decision")
    assert sql(migrated_db, "SELECT count(*) FROM 購入") == [(0,)]


def test_doujinshi_copy_named(migrated_db, dirs, monkeypatch):
    # "A 同人誌 picked by the owner": line 1, code 258…, ¥2,750
    d, out = dirs
    f = d / f"{SHOSEN}.csv"
    rows = f.read_text(encoding="utf-8").splitlines()
    f.write_text("\n".join([rows[0], rows[1], rows[-1]]) + "\n", encoding="utf-8")
    build(migrated_db, [])
    (copy,) = sql(
        migrated_db,
        "WITH d AS (INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)"
        " VALUES ('試験の同人誌', '試験. 試験の同人誌', '指定なし') RETURNING id),"
        " s AS (INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント)"
        " VALUES ('試験', 'シケン', '試験') RETURNING id),"
        " l AS (INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)"
        " SELECT d.id, s.id, 1 FROM d, s)"
        ' INSERT INTO "個別資料" ("同人誌_id", status) SELECT id, \'purchased\' FROM d'
        " RETURNING id",
    )[0]
    path = review(migrated_db, monkeypatch, d, out)
    fill(path, [SHOSEN], {(SHOSEN, 1, 1): ("use copy", copy, None)})
    o = record(migrated_db, path, d, out, apply=True)[SHOSEN]
    assert o.status == "recorded", o.reason
    assert sql(
        migrated_db,
        'SELECT l.line_number, i."個別資料_id", l.price, c.status::text,'
        " EXISTS (SELECT 1 FROM purchase_line_work AS w WHERE w.purchase_line_id = l.id)"
        " FROM purchase_line AS l JOIN purchase_item AS i ON i.purchase_line_id = l.id"
        ' JOIN "個別資料" AS c ON c.id = i."個別資料_id"',
    ) == [(1, copy, 2750, "purchased", False)]
    assert sql(
        migrated_db,
        "SELECT kind::text, label, code, quantity FROM purchase_line_uncatalogued",
    ) == [("bag", "その他内税", "2570000015079", 1)]


def set_receipt_cell(path, receipt, column, value):
    wb = load_workbook(path)
    ws = wb["Receipts"]
    header = [c.value for c in ws[1]]
    for row in ws.iter_rows(min_row=2):
        if row[0].value == receipt:
            row[header.index(column)].value = value
    wb.save(path)


def _loaded(store, suffix, volumes, **fields):
    return rec(
        suffix,
        date="2025-12-25",
        販売店=[STORES[store]["id"]],
        name=f"2025-12-25 {store}",
        volumes=volumes,
        **fields,
    )


def _load(dsn, *records):
    report = Report()
    with psycopg.connect(dsn) as conn:
        purchases.load(conn, list(records), report)
        conn.commit()
    return report


def test_receipt_replaces_loaded_purchase(migrated_db, dirs, monkeypatch):
    # "A receipt replaces the loaded purchase" (an Airtable purchase split in
    # two, C9), then "The loader runs again"
    d, out = dirs
    codes = isbns(SHOSEN)
    assert len(codes) == 47
    # 40 of the receipt's copies, and three it lacks: X on PB, Y linked to PB
    # later in Airtable, Z on PC
    x, y, z = "9784088820798", "9784253009676", "9784088848242"
    copies = build(migrated_db, codes[:40] + [x, y, z])
    volume = [rec(f"M{n}")["id"] for n in range(1, 44)]
    a = _loaded(
        "Shosen Book Tower", "PA", volume[:20],
        # loaded raw (full-width, a U+3000 after): the receipt takes it cleaned
        **{"store order ID": "ＯＲＤ－１\u3000", "order page": "https://example.com/o/1",
           "notes": "first half", "status": "brought home", "total ¥": 30000,
           "Created": "2025-12-25T10:00:00.000Z"},
    )  # fmt: skip
    b = _loaded(
        "Shosen Book Tower", "PB", volume[20:41],
        **{"notes": "second half", "status": "shelved", "total ¥": 26815,
           "Created": "2025-12-25T11:00:00.000Z"},
    )  # fmt: skip
    # same store and day, no order id, created after PB, sharing no copy
    c = _loaded(
        "Shosen Book Tower", "PC", volume[42:], Created="2025-12-25T12:00:00.000Z"
    )
    moved = [(i.kind, i.source_record) for i in _load(migrated_db, a, b, c).items]
    assert moved == [(Kind.MOVED, c["id"])]  # 12:01: PB holds 12:00

    path = review(migrated_db, monkeypatch, d, out)
    receipts = {r["receipt"]: r for r in sheet_rows(load_workbook(path)["Receipts"])}
    assert receipts[SHOSEN]["leaves its purchase"] == f"copy {copies[x]}"
    assert receipts[SHOSEN]["same store and day, no shared copy"] == (
        "2025-12-25 12:01 Shosen Book Tower"
    )
    fill(path, [SHOSEN], accept_all(SHOSEN))
    # X would lose its purchase line: not without the owner's yes
    o = record(migrated_db, path, d, out, apply=True)[SHOSEN]
    assert (o.status, o.left) == ("skipped", [copies[x]])
    assert f"copy {copies[x]}" in o.reason
    assert sql(migrated_db, "SELECT count(*) FROM 購入") == [(3,)]
    # the owner overrides a replaced copy's line: that copy is left off now
    line2 = (SHOSEN, 2, 1)  # codes[0], on PA
    fill(path, [SHOSEN], {line2: ("use copy", copies[x], None)})
    o = record(migrated_db, path, d, out, apply=True)[SHOSEN]
    assert (o.status, o.left) == ("skipped", [copies[codes[0]]])
    # Leave copies was marked for the review's list, not for this one
    fill(path, [SHOSEN], leave=[SHOSEN])
    o = record(migrated_db, path, d, out, apply=True)[SHOSEN]
    assert o.status == "skipped" and "different set" in o.reason
    fill(path, [SHOSEN], {line2: ("accept", None, None)})
    # the review's list is held: a list that changed since stops the receipt
    set_receipt_cell(path, SHOSEN, "left (review)", "[]")
    o = record(migrated_db, path, d, out, apply=True)[SHOSEN]
    assert o.status == "skipped" and "changed since the review" in o.reason
    set_receipt_cell(path, SHOSEN, "left (review)", f"[{copies[x]}]")
    fill(path, [SHOSEN], leave=[SHOSEN])
    o = record(migrated_db, path, d, out, apply=True)[SHOSEN]
    assert o.status == "recorded", o.reason
    assert o.left == [copies[x]]
    assert o.replaced == ["2025-12-25 12:00 Shosen Book Tower"] * 2
    assert purchase_rows(migrated_db) == [
        ("2025-12-25 12:01 Shosen Book Tower", 1, False),
        ("2025-12-25 17:03 Shosen Book Tower", 52, False),
    ]
    (new,) = sql(
        migrated_db, "SELECT id FROM 購入 WHERE store_transaction_id IS NOT NULL"
    )[0]
    assert sql(
        migrated_db,
        "SELECT store_transaction_id, order_url, notes, status::text FROM 購入"
        " WHERE id = %s",
        (new,),
    ) == [("ORD-1", "https://example.com/o/1", "first half\nsecond half", "shelved")]
    # the loaded copies are on the receipt's lines; the 7 others are bought adds
    held = {copies[i] for i in codes[:40]}
    assert sql(
        migrated_db,
        'SELECT array_agg(i."個別資料_id" ORDER BY i."個別資料_id") FROM purchase_item AS i'
        " JOIN purchase_line AS l ON l.id = i.purchase_line_id WHERE l.購入_id = %s",
        (new,),
    ) == [(sorted(held),)]
    assert sql(migrated_db, "SELECT count(*) FROM shop_add_purchase") == [(7,)]
    # one ledger target for the receipt, both records pointing at it, written
    # refreshed
    assert sql(
        migrated_db,
        "SELECT written->>'store_transaction_id' FROM ingest.load_target"
        " WHERE target_table = '購入' AND target_key = %s",
        (Jsonb({"id": new}),),
    ) == [("ORD-1",)]
    assert sql(
        migrated_db,
        "SELECT source_record FROM ingest.load_source"
        " WHERE target_table = '購入' AND target_key = %s ORDER BY 1",
        (Jsonb({"id": new}),),
    ) == [(a["id"],), (b["id"],)]

    # "The loader runs again", PB now linking Y too: nothing written; PC keeps
    # 12:01, unreported (#304); of PB's links, X and Y, on no purchase line,
    # are reported
    b["fields"]["volumes"] = volume[20:42]

    def state():
        return counts(migrated_db), sql(
            migrated_db,
            "SELECT (SELECT array_agg(modified_at ORDER BY id) FROM 購入),"
            " (SELECT array_agg(written_at ORDER BY target_key::text)"
            "  FROM ingest.load_target WHERE target_table = '購入')",
        )

    before = state()
    again = _load(migrated_db, a, b, c)
    items = again.items
    # PA and PB, replaced, are loaded: their 購入 is the receipt's (D3)
    assert again.loaded == {(purchases.SOURCE, r["id"]) for r in (a, b, c)}
    assert [(i.kind, i.source_record) for i in items] == [
        (Kind.SUMMARY, b["id"]),
        (Kind.SUMMARY, b["id"]),
    ]
    assert [
        f"copy {copies[k]} is on no purchase line" in i.detail
        for i, k in zip(items, (x, y))
    ] == [True, True]
    assert state() == before

    # A new same-day purchase takes 12:02 (PB, replaced, still holds its
    # minute) and is reported as moved, the first time it is written; X linked
    # to its real purchase PE goes there, not to PB
    pd = _loaded("Shosen Book Tower", "PD", [], Created="2025-12-25T13:00:00.000Z")
    pe = rec("PE", date="2025-12-26", 販売店=[STORES["Shosen Book Tower"]["id"]],
             name="2025-12-26 Shosen Book Tower", volumes=[volume[40]])  # fmt: skip
    items = _load(migrated_db, a, b, c, pd, pe).items
    assert [(i.kind, i.source_record) for i in items] == [
        (Kind.MOVED, pd["id"]),
        (Kind.SUMMARY, b["id"]),  # Y only: X is on PE's line
    ]
    assert purchase_rows(migrated_db) == [
        ("2025-12-25 12:01 Shosen Book Tower", 1, False),
        ("2025-12-25 12:02 Shosen Book Tower", 0, False),
        ("2025-12-25 17:03 Shosen Book Tower", 52, False),
        ("2025-12-26 12:00 Shosen Book Tower", 1, False),
    ]


def test_same_day_no_shared_copy_left(migrated_db, dirs, monkeypatch):
    # "Same day, no shared copy": listed, left as it is
    d, out = dirs
    other = "9784088820798"
    copies = build(migrated_db, isbns(ANIMATE) + [other])
    elsewhere = rec("PX", date="2026-01-08", 販売店=[STORES["animate Umeda"]["id"]],
                    name="2026-01-08 animate Umeda", volumes=[rec("M4")["id"]])  # fmt: skip
    assert _load(migrated_db, elsewhere).items == []
    path = review(migrated_db, monkeypatch, d, out)
    receipts = {r["receipt"]: r for r in sheet_rows(load_workbook(path)["Receipts"])}
    assert receipts[ANIMATE]["same store and day, no shared copy"] == (
        "2026-01-08 12:00 animate Umeda"
    )
    assert not receipts[ANIMATE]["replaces (loaded purchases)"]
    fill(path, [ANIMATE])
    o = record(migrated_db, path, d, out, apply=True)[ANIMATE]
    assert (o.status, o.replaced) == ("recorded", [])
    assert purchase_rows(migrated_db) == [
        ("2026-01-08 12:00 animate Umeda", 1, False),
        ("2026-01-08 16:29 animate Umeda", 3, False),
    ]
    assert sql(
        migrated_db,
        'SELECT i."個別資料_id" FROM purchase_item AS i JOIN purchase_line AS l'
        " ON l.id = i.purchase_line_id JOIN purchase_summary AS s ON s.id = l.購入_id"
        " WHERE s.label LIKE '%%12:00%%'",
    ) == [(copies[other],)]


def test_same_store_and_minute_refused(migrated_db, dirs, monkeypatch):
    # Review Focus 4: an unreplaced 購入 holds the receipt's store and minute;
    # the receipt is refused with its label, and the run goes on ("The same
    # minute without numbers", purchase-transaction-number)
    d, out = dirs
    copies = build(migrated_db, isbns(ANIMATE) + isbns(MARUZEN)[3:])
    (store,) = sql(
        migrated_db, "SELECT id FROM 小売店 WHERE english_name = 'animate Umeda'"
    )[0]
    sql(
        migrated_db,
        "INSERT INTO 購入 (\"小売店_id\", purchased_at, currency) VALUES (%s, %s, 'jpy')",
        (store, datetime(2026, 1, 8, 7, 29, tzinfo=UTC)),
    )
    path = review(migrated_db, monkeypatch, d, out)
    fill(path, [ANIMATE, MARUZEN], accept_all(MARUZEN))
    outcomes = record(migrated_db, path, d, out, apply=True)
    assert outcomes[ANIMATE].status == "refused"
    assert (
        outcomes[ANIMATE].reason
        == "same store and minute as 2026-01-08 16:29 animate Umeda"
    )
    assert outcomes[MARUZEN].status == "recorded", outcomes[MARUZEN].reason
    assert sql(
        migrated_db,
        'SELECT count(*) FROM purchase_item WHERE "個別資料_id" = ANY(%s)',
        ([copies[i] for i in isbns(ANIMATE)],),
    ) == [(0,)]
    assert [r[0] for r in purchase_rows(migrated_db)] == [
        "2026-01-08 16:29 animate Umeda",
        "2026-01-08 17:23 Maruzen & Junkudo Umeda",
    ]

    # purchase-transaction-number D10, D12. "A numbered receipt clashes": the
    # receipt and the 購入 both numbered 0012 (sample numbers). Editing the
    # transcription's number between runs does not make the run skip it as
    # changed since the review (it compares lines only).
    csv = d / "receipts.csv"
    rows = csv.read_text(encoding="utf-8").splitlines()
    header = rows[0].split(",")
    at = header.index("store_transaction_id")
    for i, row in enumerate(rows):
        cells = row.split(",")
        if cells[0] == ANIMATE:
            cells[at] = "0012"
            rows[i] = ",".join(cells)
    csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
    sql(
        migrated_db,
        "UPDATE 購入 SET store_transaction_id = '0012'"
        " WHERE 小売店_id = %s AND purchased_at = %s",
        (store, datetime(2026, 1, 8, 7, 29, tzinfo=UTC)),
    )
    numbered = record(migrated_db, path, d, out, apply=True)[ANIMATE]
    assert (numbered.status, numbered.reason) == (
        "refused",
        "same store, minute and number as 2026-01-08 16:29 animate Umeda",
    )
    # "Two receipts in one minute": the 購入 renumbered 0011, the receipt
    # (0012) records beside it, with its number.
    sql(
        migrated_db,
        "UPDATE 購入 SET store_transaction_id = '0011'"
        " WHERE 小売店_id = %s AND purchased_at = %s",
        (store, datetime(2026, 1, 8, 7, 29, tzinfo=UTC)),
    )
    second = record(migrated_db, path, d, out, apply=True)[ANIMATE]
    assert second.status == "recorded", second.reason
    assert sql(
        migrated_db,
        "SELECT store_transaction_id FROM 購入 WHERE 小売店_id = %s"
        " AND purchased_at = %s ORDER BY 1",
        (store, datetime(2026, 1, 8, 7, 29, tzinfo=UTC)),
    ) == [("0011",), ("0012",)]


def test_accepted_isbn_proposal_lands_on_the_proposed_copy(
    migrated_db, dirs, monkeypatch
):
    # The review proposes the lowest-id copy; the database's own pick is the
    # lowest copy_number. With the two orders reversed, the line must still go
    # on the copy the owner confirmed (the one on the replaced purchase).
    d, out = dirs
    codes = isbns(ANIMATE)
    copies = build(migrated_db, codes)
    first = codes[0]
    a = copies[first]
    held = rec("PX", date="2026-01-08", 販売店=[STORES["animate Umeda"]["id"]],
               name="2026-01-08 animate Umeda", volumes=[rec("M1")["id"]])  # fmt: skip
    assert _load(migrated_db, held).items == []
    (b,) = sql(
        migrated_db,
        'INSERT INTO "個別資料" ("体現形_id", status) SELECT "体現形_id", \'shelved\''
        ' FROM "個別資料" WHERE id = %s RETURNING id',
        (a,),
    )[0]
    sql(migrated_db, 'UPDATE "個別資料" SET copy_number = 9 WHERE id = %s', (a,))
    sql(migrated_db, 'UPDATE "個別資料" SET copy_number = 1 WHERE id = %s', (b,))
    sql(migrated_db, 'UPDATE "個別資料" SET copy_number = 2 WHERE id = %s', (a,))
    assert b > a
    path = review(migrated_db, monkeypatch, d, out)
    fill(path, [ANIMATE], accept_all(ANIMATE))
    o = record(migrated_db, path, d, out, apply=True)[ANIMATE]
    assert o.status == "recorded", o.reason
    assert o.left == []
    # the copies the database recorded, line by line, are the proposed ones
    assert o.copies[codes.index(first)] == a
    assert b not in o.copies
    assert sql(
        migrated_db, 'SELECT count(*) FROM purchase_item WHERE "個別資料_id" = %s', (b,)
    ) == [(0,)]
