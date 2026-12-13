"""Migration 20261211000100 strips pseudonyms and circle_names from the ledger.

Applies the migrations before it, seeds ingest.load_target the way the old
loader wrote it, then applies the rest through scripts/deploy/migrate.py.
"""

import json
import secrets
import shutil
import subprocess

import psycopg
import pytest

from tests.load.conftest import REPO, deploy_conftest

pytestmark = pytest.mark.docker

NEW = "20261211000100_creator_names.sql"


def test_ledger_rows_lose_the_dropped_keys(tmp_path):
    if not deploy_conftest.docker_available():
        pytest.skip("Docker is not available")
    import migrate

    mig = tmp_path / "migrations"
    mig.mkdir()
    for f in sorted((REPO / "supabase" / "migrations").glob("*.sql")):
        if f.name < NEW:
            shutil.copy(f, mig / f.name)
    name = f"manga-ledgerstrip-{secrets.token_hex(4)}"
    try:
        _, dsn = deploy_conftest.start_postgres(name)
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        old = {"優先名称": "A", "circle_names": ["c"], "pseudonyms": ["p"]}
        with psycopg.connect(dsn, autocommit=True) as conn:
            for table in ("個人", "出版社"):
                conn.execute(
                    "INSERT INTO ingest.load_target "
                    "(target_table, target_key, from_source, written) "
                    "VALUES (%s, %s::jsonb, %s::jsonb, %s::jsonb)",
                    (table, json.dumps({"id": 1}), json.dumps(old), json.dumps(old)),
                )
        shutil.copy(REPO / "supabase" / "migrations" / NEW, mig / NEW)
        assert migrate.main(["--dsn", dsn, "--dir", str(mig)]) == 0
        with psycopg.connect(dsn) as conn:
            rows = dict(
                conn.execute(
                    "SELECT target_table, (from_source ? 'pseudonyms') "
                    "OR (from_source ? 'circle_names') "
                    "OR (written ? 'pseudonyms') OR (written ? 'circle_names') "
                    "FROM ingest.load_target"
                ).fetchall()
            )
            (kept,) = conn.execute(
                "SELECT written->>'優先名称' FROM ingest.load_target "
                "WHERE target_table = '個人'"
            ).fetchone()
        assert rows == {"個人": False, "出版社": True}
        assert kept == "A"
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
