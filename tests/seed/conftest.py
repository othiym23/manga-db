"""Fixtures for the seed tests: scripts/seed on sys.path, and the loader tests'
database fixtures."""

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "seed"))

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
