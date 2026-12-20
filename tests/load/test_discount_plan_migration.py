"""Migration 20261221000200 carries each discount's program over to its purchase.

Applies the migrations before it, records purchases through the earlier
record_purchase (named discounts, each with an optional program), then applies
the rest through scripts/deploy/migrate.py. A 購入 whose discounts were given
under two programs refuses the migration, naming it, and nothing changes; once
it is under one, each 購入 is made under the program its discounts were given
under, a 購入 with no linked discount under none, and discount_program_savings
gives the same sums (design D1, D3 of discount-plan; spec catalog/purchases,
"Earlier discounts carried over", "Two programs in one earlier purchase").
"""

import json
import secrets
import shutil
import subprocess
import uuid

import psycopg
import pytest

from tests.load.conftest import REPO, deploy_conftest

pytestmark = pytest.mark.docker

NEW = "20261221000200_discount_plan.sql"


def _record(conn: psycopg.Connection, store: int, at: str, discounts: list) -> int:
    """One purchase through the earlier record_purchase: a priced line per discount."""
    lines = [
        {
            "uncatalogued": {"kind": "magazine", "label": f"MAGAZINE {n}"},
            "price": 20.00,
            "discounts": [discount],
        }
        for n, discount in enumerate(discounts, 1)
    ]
    return conn.execute(
        "SELECT record_purchase(op_id => %s, 小売店_id => %s, purchased_at => %s, "
        "currency => 'usd', lines => %s::jsonb)",
        (uuid.uuid4(), store, at, json.dumps(lines)),
    ).fetchone()[0]


def _savings(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        "SELECT discount_program_id, year, currency::text, discounts, fees "
        "FROM discount_program_savings ORDER BY 1, 2, 3"
    ).fetchall()


def test_discounts_carried_over_to_their_purchase(tmp_path, capsys):
    if not deploy_conftest.docker_available():
        pytest.skip("Docker is not available")
    import migrate

    mig = tmp_path / "migrations"
    mig.mkdir()
    for f in sorted((REPO / "supabase" / "migrations").glob("*.sql")):
        if f.name < NEW:
            shutil.copy(f, mig / f.name)
    name = f"manga-discountplan-{secrets.token_hex(4)}"
    try:
        _, dsn = deploy_conftest.start_postgres(name)
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        with psycopg.connect(dsn, autocommit=True) as conn:
            store = conn.execute(
                "INSERT INTO 小売店 (english_name, country) "
                "VALUES ('Kinokuniya SF', 'us') RETURNING id"
            ).fetchone()[0]
            member, club = (
                conn.execute(
                    "INSERT INTO discount_program (name) VALUES (%s) RETURNING id",
                    (program,),
                ).fetchone()[0]
                for program in ("Kinokuniya member", "Book Club")
            )
            conn.execute(
                "INSERT INTO discount_program_fee "
                "(discount_program_id, period_start, period_end, currency, amount) "
                "VALUES (%s, '2026-01-01', '2026-12-31', 'usd', 25.00)",
                (member,),
            )
            named = {"name": "PROM DISC. 10%"}
            under_member = _record(
                conn,
                store,
                "2026-12-11 20:20+00",
                [
                    {**named, "amount": 1.40, "program_id": member},
                    {**named, "amount": 2.70, "program_id": member},
                ],
            )
            under_none = _record(
                conn, store, "2026-12-04 21:00+00", [{**named, "amount": 0.90}]
            )
            under_two = _record(
                conn,
                store,
                "2026-12-05 21:00+00",
                [
                    {**named, "amount": 1.00, "program_id": member},
                    {**named, "amount": 2.00, "program_id": club},
                ],
            )
            before = _savings(conn)
        for f in sorted((REPO / "supabase" / "migrations").glob("*.sql")):
            if f.name >= NEW:
                shutil.copy(f, mig / f.name)
        capsys.readouterr()

        # Two programs in one earlier purchase: refused, naming it, and
        # nothing changed.
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 1
        out = capsys.readouterr().out
        assert f"購入 {under_two} (programs {member}, {club})" in out
        with psycopg.connect(dsn, autocommit=True) as conn:
            assert conn.execute(
                "SELECT to_regclass('purchase_discount_program') IS NULL, "
                "to_regclass('purchase_line_discount_program') IS NOT NULL"
            ).fetchone() == (True, True)
            assert _savings(conn) == before
            # The owner moves the second discount to the first program.
            conn.execute(
                "UPDATE purchase_line_discount_program AS dp "
                "SET discount_program_id = %s "
                "FROM purchase_line_discount AS d, purchase_line AS l "
                "WHERE dp.purchase_line_discount_id = d.id "
                "AND d.purchase_line_id = l.id AND l.購入_id = %s "
                "AND dp.discount_program_id = %s",
                (member, under_two, club),
            )
            before = _savings(conn)

        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        # The deploy log counts the printed names dropped (D3).
        assert "dropping the printed names of 5 discounts" in capsys.readouterr().out
        with psycopg.connect(dsn) as conn:
            programs = conn.execute(
                "SELECT b.id, pp.discount_program_id FROM 購入 AS b "
                "LEFT JOIN purchase_discount_program AS pp ON pp.購入_id = b.id "
                "ORDER BY b.id"
            ).fetchall()
            # Earlier discounts carried over: the view's sums are unchanged.
            assert _savings(conn) == before
        assert programs == sorted(
            [(under_member, member), (under_none, None), (under_two, member)]
        )
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
