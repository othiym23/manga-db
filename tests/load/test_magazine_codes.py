"""Reading a 491 code: tests/magazine_code_cases.json through
scripts/load/magazine_codes.py and, in one query, through read_magazine_code
(shop-magazines design D4; spec catalog/magazines, "A 491 code reads as a
雑誌コード, a 月号 and a year"). isbn.js reads the same file
(tests/app/test_shop_isbn.py)."""

import datetime
import json

import psycopg
import pytest

import magazine_codes
from tests.load.conftest import REPO

CASES = json.loads((REPO / "tests" / "magazine_code_cases.json").read_text())


def _near(case: dict) -> datetime.date | None:
    return datetime.date.fromisoformat(case["near"]) if case["near"] else None


@pytest.mark.parametrize("case", CASES["read"], ids=lambda c: c["title"])
def test_read(case):
    reading = magazine_codes.read(case["code"], _near(case))
    assert (reading._asdict() if reading else None) == case["reading"]


@pytest.mark.parametrize("case", CASES["compose"], ids=lambda c: c["title"])
def test_compose(case):
    code = magazine_codes.compose(case["雑誌コード"], case["月号"], case["year"])
    assert code == case["code"]


@pytest.mark.parametrize("case", CASES["designation"], ids=lambda c: c["designation"])
def test_designation(case):
    assert magazine_codes.designation(case["year"], case["月号"]) == case["designation"]


def test_read_magazine_code_in_sql(migrated_db):
    # Every read case in one query; a NULL reading has no 雑誌コード.
    with psycopg.connect(migrated_db) as conn:
        rows = conn.execute(
            "SELECT (r).雑誌コード, (r).増刊, (r).月号, (r).year, (r).year_inferred "
            "FROM unnest(%s::text[], %s::date[]) WITH ORDINALITY AS c (code, near, n) "
            "CROSS JOIN LATERAL (SELECT read_magazine_code(c.code, c.near) AS r) AS x "
            "ORDER BY c.n",
            ([c["code"] for c in CASES["read"]], [_near(c) for c in CASES["read"]]),
        ).fetchall()
    keys = ("雑誌コード", "増刊", "月号", "year", "year_inferred")
    got = [dict(zip(keys, row)) if row[0] is not None else None for row in rows]
    assert got == [c["reading"] for c in CASES["read"]]
