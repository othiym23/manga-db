"""Fixtures for the loader tests: a template database, a fresh copy per test."""

import importlib.util
import json
import secrets
import subprocess
import sys
from collections.abc import Mapping, Sequence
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


META_TABLES = REPO / "tests" / "load" / "fixtures" / "airtable_meta_tables.json"


def fake_base(
    monkeypatch,
    extra: Mapping[str, list[dict]] = {},
    unknown: Sequence = (),
) -> list[tuple]:
    """Fake the full run's two extra reads: source.base_tables gives the
    captured table list plus `unknown` (source.BaseTable values), and
    source.fetch_titles gives each asked table's records from `extra`, [] by
    default. Returns the calls, in order: ("base_tables",) and
    ("fetch_titles", [table names])."""
    import source

    calls: list[tuple] = []
    tables = source.tables_from_meta(
        json.loads(META_TABLES.read_text(encoding="utf-8"))
    )

    def base_tables(api, base_id):
        calls.append(("base_tables",))
        return [*tables, *unknown]

    def fetch_titles(api, base_id, asked):
        calls.append(("fetch_titles", [t.name for t in asked]))
        return {t.name: list(extra.get(t.name, [])) for t in asked}

    monkeypatch.setattr(source, "base_tables", base_tables)
    monkeypatch.setattr(source, "fetch_titles", fetch_titles)
    return calls
