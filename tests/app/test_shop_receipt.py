"""app/shop/receipt.js, run in bun (no browser, no stack): the 会計 board's
money, discounts, clocks, store names and the translation of a purchase
queued by the earlier app, and the store's default discount plan (spec
client/shopping-pwa: Checkout records the purchase; receipt-details design D9,
D13; plan Review Focus 1 and 5; discount-plan design D4, D6), and the
receipt number's cleaning, the member-number check and the clash's kind
(purchase-transaction-number design D2, D8, D9, D12). One bun
process answers every case. NaN comes back as "NaN" (JSON has none), and a
Date as its ISO string."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
RECEIPT_JS = REPO / "app" / "shop" / "receipt.js"
# D9's three name cases, shared with the migration test and the stores loader
# (pre-flight D7).
NAME_CASES = json.loads((REPO / "tests" / "store_name_cases.json").read_text())
# The receipt number's cleaning, shared with clean_printed_number's test in
# tests/receipts/test_record.py: board and server must clean alike (D2, D8).
NUMBER_CASES = json.loads((REPO / "tests" / "printed_number_cases.json").read_text())

LA = "America/Los_Angeles"

OLD_NEW_STORE = {
    "小売店_id": None,
    "new_store_title": "Manga Shinten (まんが新店)",
    "new_store_location": "神保町",
    "purchased_at": "2026-12-19T01:00:00.000Z",
    "lines": [
        {"個別資料_id": 7, "price_jpy": 660},
        {"isbn": "9784009999992", "price_jpy": None},
    ],
    "total_jpy": 1430,
    "tax_jpy": 130,
}

# A refused purchase of the earlier app, as 「ボードに戻す」 reads it from
# `attention` (pre-flight C8): a 小売店 row, no tax.
OLD_AT_STORE = {
    "小売店_id": 3,
    "purchased_at": "2026-12-14T03:04:00.000Z",
    "lines": [{"isbn": "9784009999992", "price_jpy": 770}],
    "total_jpy": None,
    "tax_jpy": None,
}

NEW_SHAPE = {
    "小売店_id": 3,
    "purchased_at": "2026-12-14T03:04:00.000Z",
    "currency": "usd",
    "lines": [{"isbn": "9784009999992", "price": 13.99}],
    "total": None,
    "taxes": [],
    "prices_exclude_tax": True,
    "tax_free": False,
}

# A purchase queued by the app before discount-plan: each discount named, the
# store's program on each (design D6 of discount-plan).
NAMED_DISCOUNTS = {
    **NEW_SHAPE,
    "lines": [
        {
            "isbn": "9784009999992",
            "price": 13.99,
            "discounts": [{"amount": 1.40, "name": "PROM DISC. 10%", "program_id": 4}],
        },
        {"isbn": "9784009999985", "price": 8.99},
        {
            "isbn": "9784009999978",
            "price": 26.99,
            "discounts": [{"amount": 2.70, "name": "PROM DISC. 10%", "program_id": 4}],
        },
    ],
}

# discount_program_store rows: program 4 alone covers store 3; 5 and 6 both
# cover store 7.
PROGRAM_STORES = [
    {"discount_program_id": 4, "小売店_id": 3},
    {"discount_program_id": 5, "小売店_id": 7},
    {"discount_program_id": 6, "小売店_id": 7},
]

# discount_program_member_number rows: program 4's card, and program 5's; 6
# has none (purchase-transaction-number D5, D9).
MEMBERS = [
    {"discount_program_id": 4, "member_number": "1234 5678"},
    {"discount_program_id": 5, "member_number": "9999 0000"},
]
NATURAL_KEY = {
    "code": "23505",
    "message": 'duplicate key value violates unique constraint "購入_natural_key"',
}

# Board lines ({price, discount}) for the tax and rate helpers.
WORKED = [{"price": 11.99, "discount": 1.20}, {"price": 8.99, "discount": 0.90}]
WORKED_BLANK = [*WORKED, {"price": None, "discount": None}]
RECEIPT_A = [
    {"price": 13.99, "discount": 1.40},
    {"price": 26.99, "discount": 2.70},
    {"price": 11.99, "discount": 1.20},
    {"price": 13.99, "discount": 1.40},
    {"price": 22.99, "discount": 2.30},
]
# 紀伊國屋書店 新宿本店's sum, as if its prices included the tax: ¥7,557.
YEN_LINES = [{"price": 7557, "discount": None}]

# (case id, function, arguments, expected result)
CASES = [
    *(
        (f"cleanReceiptNumber {raw!r}", "cleanReceiptNumber", [raw], clean)
        for raw, clean in NUMBER_CASES
    ),
    ("memberKey digits", "memberKey", ["12345678"], "12345678"),
    ("memberKey a space", "memberKey", ["1234 5678"], "12345678"),
    ("memberKey a hyphen", "memberKey", ["1234-5678"], "12345678"),
    ("memberKey full-width", "memberKey", ["１２３４－５６７８"], "12345678"),
    ("memberKey letters upper-cased", "memberKey", ["ab-12"], "AB12"),
    (
        "memberPlanFor the plan's number",
        "memberPlanFor",
        ["12345678", 4, MEMBERS],
        MEMBERS[0],
    ),
    (
        "memberPlanFor the plan as a menu value",
        "memberPlanFor",
        ["1234-5678", "4", MEMBERS],
        MEMBERS[0],
    ),
    (
        "memberPlanFor another plan's number",
        "memberPlanFor",
        ["99990000", 4, MEMBERS],
        None,
    ),
    ("memberPlanFor no plan", "memberPlanFor", ["12345678", None, MEMBERS], None),
    (
        "memberPlanFor a plan without a member number",
        "memberPlanFor",
        ["12345678", 6, MEMBERS],
        None,
    ),
    (
        "fillLabel takes a plan's name literally",
        "fillLabel",
        ["{plan} の会員番号と同じです。", "plan", "A$&B$'"],
        "A$&B$' の会員番号と同じです。",
    ),
    (
        "clashKind no number",
        "clashKind",
        [NATURAL_KEY, {"小売店_id": 3}],
        "timeClash",
    ),
    (
        "clashKind numbered",
        "clashKind",
        [NATURAL_KEY, {"小売店_id": 3, "store_transaction_id": "0123"}],
        "numberClash",
    ),
    (
        "clashKind purchase_op_pkey",
        "clashKind",
        [
            {"code": "23505", "message": 'unique constraint "purchase_op_pkey"'},
            {"store_transaction_id": "0123"},
        ],
        None,
    ),
    ("clashKind another code", "clashKind", [{"code": "23503"}, {}], None),
    ("storePlan one program covers", "storePlan", ["3", PROGRAM_STORES], 4),
    ("storePlan two cover", "storePlan", ["7", PROGRAM_STORES], None),
    ("storePlan none covers", "storePlan", ["9", PROGRAM_STORES], None),
    ("storePlan a device's store", "storePlan", ["new:x", PROGRAM_STORES], None),
    (
        "translateQueuedPurchase named discounts",
        "translateQueuedPurchase",
        [NAMED_DISCOUNTS],
        {
            **NEW_SHAPE,
            "discount_program_id": 4,
            "lines": [
                {
                    "isbn": "9784009999992",
                    "price": 13.99,
                    "discounts": [{"amount": 1.40}],
                },
                {"isbn": "9784009999985", "price": 8.99},
                {
                    "isbn": "9784009999978",
                    "price": 26.99,
                    "discounts": [{"amount": 2.70}],
                },
            ],
        },
    ),
    ("parseMoney yen commas", "parseMoney", ["1,430", "jpy"], 1430),
    ("parseMoney yen cents", "parseMoney", ["12.50", "jpy"], "NaN"),
    ("parseMoney dollars", "parseMoney", ["12.50", "usd"], 12.5),
    ("parseMoney 9 digits", "parseMoney", ["123456789", "jpy"], "NaN"),
    ("parseMoney blank", "parseMoney", ["  ", "usd"], None),
    ("formatMoney yen", "formatMoney", [1430, "jpy"], "¥1,430"),
    ("formatMoney dollars", "formatMoney", [87.93, "usd"], "$87.93"),
    # discountFor half-up (Review Focus 1). Only 4.10 at 15 separates integer
    # minor-unit arithmetic from the float form (pre-flight D2).
    ("discountFor half-up 44.99", "discountFor", [44.99, 10, "usd"], 4.5),
    ("discountFor half-up 44.95", "discountFor", [44.95, 10, "usd"], 4.5),
    ("discountFor half-up 13.99", "discountFor", [13.99, 10, "usd"], 1.4),
    ("discountFor half-up 4.10 at 15", "discountFor", [4.10, 15, "usd"], 0.62),
    ("discountFor half-up 638 yen", "discountFor", [638, 10, "jpy"], 64),
    ("discountFor half-up 635 yen", "discountFor", [635, 10, "jpy"], 64),
    (
        "boardTotal receipt A",
        "boardTotal",
        [
            [
                {"price": 13.99, "discount": 1.40},
                {"price": 26.99, "discount": 2.70},
                {"price": 11.99, "discount": 1.20},
                {"price": 13.99, "discount": 1.40},
                {"price": 22.99, "discount": 2.30},
            ],
            6.98,
            True,
            "usd",
        ],
        87.93,
    ),
    (
        "boardTotal yen with a blank line",
        "boardTotal",
        [[{"price": 660, "discount": None}, {"price": None}], 60, False, "jpy"],
        660,
    ),
    (
        "boardTotal excluded tax not entered",
        "boardTotal",
        [[{"price": 10, "discount": None}], None, True, "usd"],
        None,
    ),
    # The tax prefilled from the total, and the rate calculated from the tax
    # (receipt-details design D23). The worked example (owner, 2026-12-20):
    # $11.99 - $1.20 and $8.99 - $0.90 is $18.88; total $20.51, tax $1.63,
    # and 1.63 / 18.88 is 8.633% (San Francisco's is 8.625%).
    ("taxFromTotal worked example", "taxFromTotal", [WORKED, 20.51, True, "usd"], 1.63),
    (
        "taxFromTotal a blank price",
        "taxFromTotal",
        [WORKED_BLANK, 20.51, True, "usd"],
        None,
    ),
    (
        "taxFromTotal total below net",
        "taxFromTotal",
        [WORKED, 18.00, True, "usd"],
        None,
    ),
    (
        "taxFromTotal total equals net",
        "taxFromTotal",
        [WORKED, 18.88, True, "usd"],
        None,
    ),
    ("taxFromTotal no total", "taxFromTotal", [WORKED, None, True, "usd"], None),
    (
        "taxFromTotal prices include tax",
        "taxFromTotal",
        [YEN_LINES, 7557, False, "jpy"],
        None,
    ),
    ("rateFromTax worked example", "rateFromTax", [WORKED, 1.63, True, "usd"], 8.633),
    ("rateFromTax receipt A", "rateFromTax", [RECEIPT_A, 6.98, True, "usd"], 8.623),
    (
        "rateFromTax prices include tax",
        "rateFromTax",
        [YEN_LINES, 687, False, "jpy"],
        10,
    ),
    (
        "rateFromTax a blank price",
        "rateFromTax",
        [WORKED_BLANK, 1.63, True, "usd"],
        None,
    ),
    ("rateFromTax no tax", "rateFromTax", [WORKED, None, True, "usd"], None),
    ("rateFromTax no lines", "rateFromTax", [[], 1.63, True, "usd"], None),
    ("rateFromTax 100% or more", "rateFromTax", [WORKED, 18.88, True, "usd"], None),
    # 1 cent on 64 is 1.5625% exactly: half up gives 1.563 (half even, 1.562).
    (
        "rateFromTax half-up tie",
        "rateFromTax",
        [[{"price": 0.64}], 0.01, True, "usd"],
        1.563,
    ),
    # 1999.99 on 2000.00 is 99.9995%, which rounds to 100: no rate.
    (
        "rateFromTax 99.9995",
        "rateFromTax",
        [[{"price": 2000}], 1999.99, True, "usd"],
        None,
    ),
    (
        "rateFromTax 99.999",
        "rateFromTax",
        [[{"price": 2000}], 1999.98, True, "usd"],
        99.999,
    ),
    (
        "rateFromTax prices include, no base",
        "rateFromTax",
        [[{"price": 100}], 100, False, "jpy"],
        None,
    ),
    (
        "wallTimeToInstant",
        "wallTimeToInstant",
        ["2026-12-04T13:00", LA],
        "2026-12-04T21:00:00.000Z",
    ),
    (
        "wallTimeToInstant DST gap",
        "wallTimeToInstant",
        ["2026-03-08T02:30", LA],
        "2026-03-08T10:30:00.000Z",
    ),
    (
        "instantToWallTime",
        "instantToWallTime",
        [{"date": "2026-12-04T21:00:00.000Z"}, "Asia/Tokyo"],
        "2026-12-05T06:00",
    ),
    *(
        (
            f"splitStoreName {case['title']}",
            "splitStoreName",
            [case["title"]],
            {
                "english_name": case["english_name"],
                "japanese_name": case["japanese_name"],
            },
        )
        for case in NAME_CASES
    ),
    (
        "translateQueuedPurchase new store",
        "translateQueuedPurchase",
        [OLD_NEW_STORE],
        {
            "小売店_id": None,
            "new_store_english_name": "Manga Shinten",
            "new_store_japanese_name": "まんが新店",
            "new_store_location": "神保町",
            "purchased_at": "2026-12-19T01:00:00.000Z",
            "currency": "jpy",
            "lines": [
                {"個別資料_id": 7, "price": 660},
                {"isbn": "9784009999992", "price": None},
            ],
            "total": 1430,
            "taxes": [{"rate": 10, "tax": 130}],
            "prices_exclude_tax": False,
            "tax_free": False,
        },
    ),
    (
        "translateQueuedPurchase restored board",
        "translateQueuedPurchase",
        [OLD_AT_STORE],
        {
            "小売店_id": 3,
            "purchased_at": "2026-12-14T03:04:00.000Z",
            "currency": "jpy",
            "lines": [{"isbn": "9784009999992", "price": 770}],
            "total": None,
            "taxes": [],
            "prices_exclude_tax": False,
            "tax_free": False,
        },
    ),
    (
        "translateQueuedPurchase new shape unchanged",
        "translateQueuedPurchase",
        [NEW_SHAPE],
        NEW_SHAPE,
    ),
]


def P(start, end, amount=25, currency="usd", notes=None):
    return {
        "period_start": start,
        "period_end": end,
        "currency": currency,
        "amount": amount,
        "notes": notes,
    }


Y1 = P("2025-12-19", "2026-12-18")
Y2 = P("2026-12-19", "2027-12-18")
GAP_A = P("2025-01-01", "2025-06-30")
GAP_B = P("2025-09-01", "2025-12-31")

# Plan fees (plan-fees design D3, D4, D6; plan Task 2). A date before the
# first period is neither covered nor lapsed (beforeFirst), so the board
# shows no note for it.
PLAN_FEE_CASES = [
    (
        "periodsOf newest first, this program's only",
        "periodsOf",
        [
            [
                {**Y1, "discount_program_id": 4},
                {**Y2, "discount_program_id": 4},
                {**GAP_A, "discount_program_id": 5},
            ],
            4,
        ],
        [{**Y2, "discount_program_id": 4}, {**Y1, "discount_program_id": 4}],
    ),
    (
        "periodStatus covered by the second",
        "periodStatus",
        [[Y1, Y2], "2027-03-01"],
        {"current": Y2, "lapsedAfter": None, "beforeFirst": False},
    ),
    (
        "periodStatus first day of a period",
        "periodStatus",
        [[Y2, Y1], "2026-12-19"],
        {"current": Y2, "lapsedAfter": None, "beforeFirst": False},
    ),
    (
        "periodStatus lapsed",
        "periodStatus",
        [[Y1, Y2], "2028-01-10"],
        {"current": None, "lapsedAfter": "2027-12-18", "beforeFirst": False},
    ),
    (
        "periodStatus covered by the first",
        "periodStatus",
        [[Y1, Y2], "2026-12-04"],
        {"current": Y1, "lapsedAfter": None, "beforeFirst": False},
    ),
    (
        "periodStatus before the first period",
        "periodStatus",
        [[Y1, Y2], "2025-01-01"],
        {"current": None, "lapsedAfter": None, "beforeFirst": True},
    ),
    (
        "periodStatus no periods",
        "periodStatus",
        [[], "2026-12-04"],
        {"current": None, "lapsedAfter": None, "beforeFirst": False},
    ),
    (
        "periodStatus in a gap",
        "periodStatus",
        [[GAP_B, GAP_A], "2025-07-15"],
        {"current": None, "lapsedAfter": "2025-06-30", "beforeFirst": False},
    ),
    (
        "nextPeriod after the latest",
        "nextPeriod",
        [[Y1, Y2], "2026-12-21", "usd"],
        {
            "period_start": "2027-12-19",
            "period_end": "2028-12-18",
            "currency": "usd",
            "amount": 25,
        },
    ),
    (
        "nextPeriod out of order uses the latest start",
        "nextPeriod",
        [[Y2, Y1], "2026-12-21", "jpy"],
        {
            "period_start": "2027-12-19",
            "period_end": "2028-12-18",
            "currency": "usd",
            "amount": 25,
        },
    ),
    (
        "nextPeriod none, from today",
        "nextPeriod",
        [[], "2026-12-21", "usd"],
        {
            "period_start": "2026-12-21",
            "period_end": "2027-12-20",
            "currency": "usd",
            "amount": None,
        },
    ),
    (
        "nextPeriod starting on a leap day",
        "nextPeriod",
        [[P("2027-02-28", "2028-02-28")], "2026-12-21", "usd"],
        {
            "period_start": "2028-02-29",
            "period_end": "2029-02-28",
            "currency": "usd",
            "amount": 25,
        },
    ),
    (
        "nextPeriod ending before a leap day",
        "nextPeriod",
        [[P("2026-02-28", "2027-02-27")], "2026-12-21", "usd"],
        {
            "period_start": "2027-02-28",
            "period_end": "2028-02-27",
            "currency": "usd",
            "amount": 25,
        },
    ),
    ("periodProblem good", "periodProblem", [Y1], None),
    (
        "periodProblem end before start",
        "periodProblem",
        [P("2026-12-19", "2026-12-18")],
        "planFeeDates",
    ),
    ("periodProblem no date", "periodProblem", [P("", "2026-12-18")], "planFeeDates"),
    (
        "periodProblem no amount",
        "periodProblem",
        [P("2026-12-19", "2027-12-18", None)],
        "planFeeAmountMissing",
    ),
    (
        "periodProblem zero",
        "periodProblem",
        [P("2026-12-19", "2027-12-18", 0)],
        "planFeeAmountMissing",
    ),
    (
        "periodProblem rounds to no cents",
        "periodProblem",
        [P("2026-12-19", "2027-12-18", 0.004)],
        "planFeeAmountMissing",
    ),
    (
        "periodProblem fraction of a yen",
        "periodProblem",
        [P("2026-12-19", "2027-12-18", 1000.5, "jpy")],
        "planFeeYen",
    ),
    (
        "periodProblem yen",
        "periodProblem",
        [P("2026-12-19", "2027-12-18", 1000, "jpy")],
        None,
    ),
    (
        "periodProblem cents",
        "periodProblem",
        [P("2026-12-19", "2027-12-18", 25.5)],
        None,
    ),
    (
        "feeChanges untouched",
        "feeChanges",
        [[Y1, Y2], [{"original_start": "2025-12-19", "deleted": False, "period": Y1}]],
        [],
    ),
    (
        "feeChanges amount changed",
        "feeChanges",
        [
            [P("2025-12-19", "2026-12-18", 52)],
            [{"original_start": "2025-12-19", "deleted": False, "period": Y1}],
        ],
        [{"original_start": "2025-12-19", **Y1}],
    ),
    (
        "feeChanges blank notes are no change",
        "feeChanges",
        [
            [Y1],
            [
                {
                    "original_start": "2025-12-19",
                    "deleted": False,
                    "period": {**Y1, "notes": " "},
                }
            ],
        ],
        [],
    ),
    (
        "feeChanges deleted, changed, added in that order",
        "feeChanges",
        [
            [Y1, Y2],
            [
                {
                    "original_start": None,
                    "deleted": False,
                    "period": P("2027-12-19", "2028-12-18"),
                },
                {
                    "original_start": "2026-12-19",
                    "deleted": False,
                    "period": P("2026-12-20", "2027-12-18"),
                },
                {"original_start": "2025-12-19", "deleted": True, "period": Y1},
            ],
        ],
        [
            {"original_start": "2025-12-19", "delete": True},
            {"original_start": "2026-12-19", **P("2026-12-20", "2027-12-18")},
            P("2027-12-19", "2028-12-18"),
        ],
    ),
    (
        "feeChanges a new row deleted is nothing",
        "feeChanges",
        [[], [{"original_start": None, "deleted": True, "period": Y1}]],
        [],
    ),
]

CASES += PLAN_FEE_CASES

# {"date": iso} arguments are Dates; answers are JSON with NaN as "NaN".
SCRIPT = """
const receipt = await import(process.argv[1]);
const cases = JSON.parse(process.argv[2]);
const arg = (a) => (a && typeof a === "object" && "date" in a ? new Date(a.date) : a);
const answers = cases.map(([name, args]) => {
  const out = receipt[name](...args.map(arg));
  return out instanceof Date ? out.toISOString() : out;
});
console.log(JSON.stringify(answers, (_k, v) => (Number.isNaN(v) ? "NaN" : v)));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(RECEIPT_JS), json.dumps([c[1:3] for c in CASES])],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize("index", range(len(CASES)), ids=[c[0] for c in CASES])
def test_receipt_js(answers, index):
    assert answers[index] == CASES[index][3]
