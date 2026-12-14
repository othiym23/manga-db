"""Fixtures for the discovery tests: both script folders on sys.path, the
loader tests' database fixtures, and a discovery_worker login."""

import importlib.util
import secrets
import sys
from pathlib import Path

import psycopg

REPO = Path(__file__).resolve().parents[2]
for sub in ("load", "discover"):
    sys.path.insert(0, str(REPO / "scripts" / sub))

# tests/load/conftest.py is also named conftest: load it under its own name
# (it in turn loads tests/deploy/conftest.py).
_spec = importlib.util.spec_from_file_location(
    "load_conftest", REPO / "tests" / "load" / "conftest.py"
)
load_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(load_conftest)

# pytest needs both names visible here: migrated_db depends on _template_db.
migrated_db = load_conftest.migrated_db
_template_db = load_conftest._template_db


def worker_dsn(migrated_db):
    """Give discovery_worker a login and a random password (never printed);
    return the database's DSN for that role."""
    password = secrets.token_urlsafe(16)
    with psycopg.connect(migrated_db, autocommit=True) as admin:
        admin.execute(f"ALTER ROLE discovery_worker LOGIN PASSWORD '{password}'")
    base = psycopg.conninfo.conninfo_to_dict(migrated_db)
    base.update(user="discovery_worker", password=password)
    return psycopg.conninfo.make_conninfo(**base)
