"""app/shop/purchase-rows.js, run in bun (no browser, no stack): the purchase
list's rows and their order (spec client/shopping-pwa: Recorded purchases are
listed on their own view, Purchases waiting to be sent are listed as queued, A
refused purchase is shown in the list; change shop-purchase-list, design D5,
D7). One bun process answers every case. Each row is projected to
[kind, id or op id, wall time, tax, discounts, status, differs]."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ROWS_JS = REPO / "app" / "shop" / "purchase-rows.js"

SF = {"id": 1, "english_name": "Example Books SF", "country": "us", "time_zone": None}
TOKYO = {
    "id": 2,
    "english_name": "Example Books Tokyo",
    "country": "jp",
    "time_zone": None,
}
STORES = [SF, TOKYO]


def recorded(id, store, local, **extra):
    return {
        "id": id,
        "小売店_id": store["id"],
        "local_purchased_at": local,
        "status": "in luggage",
        "currency": "usd" if store is SF else "jpy",
        "total": 10,
        "tax": 0,
        "discounts": 0,
        "total_differs": False,
        **extra,
    }


def entry(op_id, at, **payload):
    return {
        "op_id": op_id,
        "kind": "purchase",
        "created_at": at,
        "payload": {
            "小売店_id": TOKYO["id"],
            "purchased_at": at,
            "currency": "jpy",
            "lines": [{"isbn": "9784000000002", "price": 500}],
            "total": None,
            "taxes": [],
            **payload,
        },
    }


# Every group at once: the refused, then the queued, then the sent, then the
# recorded, each group newest first, whatever the times across groups.
GROUPS = {
    "recorded": [recorded(9, TOKYO, "2026-12-30T10:00:00")],
    "queued": [
        entry("q-old", "2026-12-20T01:00:00.000Z", brought_home=True),
        entry("q-new", "2026-12-21T01:00:00.000Z", brought_home=False),
    ],
    "sent": [entry("s-1", "2026-12-19T01:00:00.000Z")],
    "refused": [entry("r-1", "2026-12-18T01:00:00.000Z")],
    "stores": STORES,
}

CASES = [
    ("nothing: no rows, the empty state", {}, []),
    (
        "groups in order, each newest first; a queued status from brought_home",
        GROUPS,
        [
            ["refused", "r-1", "2026-12-18T10:00", None, None, None, False],
            ["queued", "q-new", "2026-12-21T10:00", None, None, "in luggage", False],
            ["queued", "q-old", "2026-12-20T10:00", None, None, "brought home", False],
            ["sent", "s-1", "2026-12-19T10:00", None, None, None, False],
            ["recorded", 9, "2026-12-30T10:00", None, None, "in luggage", False],
        ],
    ),
    (
        "a US and a Japanese purchase on one day, by instant not local time",
        {
            "recorded": [
                recorded(1, TOKYO, "2026-12-11T13:00:00"),
                recorded(2, SF, "2026-12-11T12:20:00"),
            ],
            "stores": STORES,
        },
        [
            ["recorded", 2, "2026-12-11T12:20", None, None, "in luggage", False],
            ["recorded", 1, "2026-12-11T13:00", None, None, "in luggage", False],
        ],
    ),
    (
        "no time goes last, below a purchase of 2019; ties by id, descending",
        {
            "recorded": [
                recorded(3, TOKYO, None),
                recorded(4, TOKYO, "2019-05-03T12:00:00"),
                recorded(5, TOKYO, None),
            ],
            "stores": STORES,
        },
        [
            ["recorded", 4, "2019-05-03T12:00", None, None, "in luggage", False],
            ["recorded", 5, None, None, None, "in luggage", False],
            ["recorded", 3, None, None, None, "in luggage", False],
        ],
    ),
    (
        "tax and discounts shown when not zero, on recorded and queued rows",
        {
            "recorded": [recorded(6, SF, "2026-12-11T12:20:00", tax=6.98, discounts=9)],
            "queued": [
                entry(
                    "q-1",
                    "2026-12-21T01:00:00.000Z",
                    lines=[
                        {
                            "isbn": "9784000000002",
                            "price": 500,
                            "discounts": [{"amount": 50}],
                        },
                        {
                            "isbn": "9784000000019",
                            "price": 700,
                            "discounts": [{"amount": 70}],
                        },
                    ],
                    taxes=[{"rate": 10, "tax": 108}],
                )
            ],
            "stores": STORES,
        },
        [
            ["queued", "q-1", "2026-12-21T10:00", 108, 120, None, False],
            ["recorded", 6, "2026-12-11T12:20", 6.98, 9, "in luggage", False],
        ],
    ),
    (
        "total_differs flagged",
        {
            "recorded": [recorded(7, TOKYO, "2019-05-03T12:00:00", total_differs=True)],
            "stores": STORES,
        },
        [["recorded", 7, "2019-05-03T12:00", None, None, "in luggage", True]],
    ),
]

SCRIPT = """
const { purchaseRows } = await import(process.argv[1]);
const cases = JSON.parse(process.argv[2]);
const answers = cases.map((input) =>
  purchaseRows(input).map((r) => [
    r.kind, r.id ?? r.opId, r.wall, r.tax, r.discounts, r.status, r.differs,
  ]),
);
console.log(JSON.stringify(answers));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(ROWS_JS), json.dumps([c[1] for c in CASES])],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize("index", range(len(CASES)), ids=[c[0] for c in CASES])
def test_purchase_rows(answers, index):
    assert answers[index] == CASES[index][2]
