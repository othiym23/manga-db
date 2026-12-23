"""Fixtures for the loader tests: a template database, a fresh copy per test."""

import importlib.util
import secrets
import subprocess
import sys
from pathlib import Path

import psycopg
import pyairtable
import pytest

REPO = Path(__file__).resolve().parents[2]
for sub in ("load", "deploy"):
    sys.path.insert(0, str(REPO / "scripts" / sub))

# tests/deploy/conftest.py is also named conftest: load it under its own name.
_spec = importlib.util.spec_from_file_location(
    "deploy_conftest", REPO / "tests" / "deploy" / "conftest.py"
)
deploy_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(deploy_conftest)


@pytest.fixture(autouse=True)
def _no_live_airtable(monkeypatch):
    """Every pyairtable request goes through Api.request: refuse it, so no test
    reaches Airtable (airtable-coverage-check global constraints)."""

    def refuse(self, *args, **kwargs):
        raise AssertionError("no live Airtable request in tests")

    monkeypatch.setattr(pyairtable.Api, "request", refuse)


@pytest.fixture(scope="session")
def _template_db():
    """One container, migrations applied once into a template database."""
    if not deploy_conftest.docker_available():
        pytest.skip("Docker is not available")
    import migrate

    name = f"manga-loadtest-{secrets.token_hex(4)}"
    try:
        _, dsn = deploy_conftest.start_postgres(name)
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute("CREATE DATABASE load_template")
        template = dsn.rsplit("/", 1)[0] + "/load_template"
        rc = migrate.main(
            ["--dsn", template, "--dir", str(REPO / "supabase" / "migrations")]
        )
        assert rc == 0
        yield dsn
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


@pytest.fixture
def migrated_db(_template_db):
    """A DSN for a fresh database cloned from the migrated template."""
    db_name = f"t_{secrets.token_hex(6)}"
    with psycopg.connect(_template_db, autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {db_name} TEMPLATE load_template")
    yield _template_db.rsplit("/", 1)[0] + "/" + db_name


def rec(id_suffix: str, **fields) -> dict:
    """An Airtable record dict with a 17-character id."""
    return {"id": "rec" + id_suffix.rjust(14, "0"), "fields": fields}
