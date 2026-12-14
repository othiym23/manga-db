"""Migration 20261211000400 strips credited_name from the 関連 ledger rows.

Applies the migrations before it, seeds ingest.load_target the way a loader
that wrote 関連.credited_name would have, then applies the rest through
scripts/deploy/migrate.py.
"""

import json
import secrets
import shutil
import subprocess

import psycopg
import pytest

from tests.load.conftest import REPO, deploy_conftest

pytestmark = pytest.mark.docker

NEW = "20261211000400_printed_names.sql"


def test_credit_ledger_rows_lose_credited_name(tmp_path):
    if not deploy_conftest.docker_available():
        pytest.skip("Docker is not available")
    import migrate

    mig = tmp_path / "migrations"
    mig.mkdir()
    for f in sorted((REPO / "supabase" / "migrations").glob("*.sql")):
        if f.name < NEW:
            shutil.copy(f, mig / f.name)
    name = f"manga-ledgerstrip4-{secrets.token_hex(4)}"
    with_key = {"関連指示子": "著者", "credited_name": "百合ペン子"}
    without_key = {"関連指示子": "訳者"}
    rows = [
        ("関連", {"id": 1}, with_key),
        ("関連", {"id": 2}, without_key),
        ("個人", {"id": 1}, with_key),
    ]
    try:
        _, dsn = deploy_conftest.start_postgres(name)
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        with psycopg.connect(dsn, autocommit=True) as conn:
            for table, key, value in rows:
                conn.execute(
                    "INSERT INTO ingest.load_target "
                    "(target_table, target_key, from_source, written) "
                    "VALUES (%s, %s::jsonb, %s::jsonb, %s::jsonb)",
                    (table, json.dumps(key), json.dumps(value), json.dumps(value)),
                )
        shutil.copy(REPO / "supabase" / "migrations" / NEW, mig / NEW)
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        with psycopg.connect(dsn) as conn:
            after = {
                (table, key["id"]): (from_source, written)
                for table, key, from_source, written in conn.execute(
                    "SELECT target_table, target_key, from_source, written "
                    "FROM ingest.load_target"
                ).fetchall()
            }
        assert after == {
            ("関連", 1): ({"関連指示子": "著者"}, {"関連指示子": "著者"}),
            ("関連", 2): (without_key, without_key),
            ("個人", 1): (with_key, with_key),
        }
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
