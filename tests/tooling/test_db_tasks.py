"""Behaviour tests for the db:test / db:dump mise tasks (need Docker)."""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MIGRATIONS = REPO / "supabase" / "migrations"
TESTS = REPO / "supabase" / "tests"
FOUNDATION = MIGRATIONS / "20261206000000_foundation.sql"
HARNESS = TESTS / "000_harness.test.sql"


def _docker_available():
    try:
        return (
            subprocess.run(
                ["docker", "info"], capture_output=True, check=False
            ).returncode
            == 0
        )
    except FileNotFoundError:
        return False


pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not _docker_available(), reason="Docker is not available"),
]


def db_test(*args):
    return subprocess.run(
        ["mise", "run", "db:test", *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )


def leftover_containers():
    out = subprocess.run(
        ["docker", "ps", "-a", "-q", "--filter", "name=manga-db-test"],
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.split()


def dirs(tmp_path, migration_sql=None, test_sql=None):
    """Temp migrations and tests dirs holding only the given SQL."""
    mig = tmp_path / "migrations"
    tst = tmp_path / "tests"
    mig.mkdir()
    tst.mkdir()
    if migration_sql is not None:
        (mig / "20261206000001_case.sql").write_text(migration_sql)
    if test_sql is not None:
        (tst / "001_case.test.sql").write_text(test_sql)
    return mig, tst


def tap(body, plan=1, finish=True):
    """A minimal pgTAP file following the project conventions."""
    return (
        "BEGIN;\nCREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;\n"
        f"SET search_path = public, extensions;\nSELECT plan({plan});\n{body}\n"
        + ("SELECT * FROM finish(true);\n" if finish else "")
        + "ROLLBACK;\n"
    )


PASSING = tap("SELECT ok(true, 'fine');")


def out(done):
    return done.stdout + done.stderr


def test_load_error_fails(tmp_path):
    # Scenario: Schema load error fails the run
    mig, tst = dirs(tmp_path, "SELECT * FROM missing_table;\n", PASSING)
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0
    assert "missing_table" in out(done)


def test_failing_assertion_fails(tmp_path):
    # Scenario: Failing assertion fails the run
    mig, tst = dirs(
        tmp_path,
        "SELECT 1;\n",
        tap("SELECT ok(false, 'boom');"),
    )
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0
    assert "boom" in out(done)


def test_container_removed(tmp_path):
    # Scenario: Container is removed
    mig, tst = dirs(tmp_path, "SELECT 1;\n", PASSING)
    assert db_test("--migrations", str(mig), "--tests", str(tst)).returncode == 0
    assert leftover_containers() == []
    mig2 = tmp_path / "bad"
    mig2.mkdir()
    (mig2 / "20261206000001_bad.sql").write_text("SELECT * FROM missing_table;\n")
    assert db_test("--migrations", str(mig2), "--tests", str(tst)).returncode != 0
    assert leftover_containers() == []


def test_reversed_order_same_result(tmp_path):
    # Scenario: Reversed order
    mig, tst = dirs(tmp_path, "SELECT 1;\n")
    (tst / "001_a.test.sql").write_text(PASSING)
    (tst / "002_b.test.sql").write_text(PASSING)
    fwd = db_test("--migrations", str(mig), "--tests", str(tst))
    rev = db_test("--migrations", str(mig), "--tests", str(tst), "--reverse")
    assert fwd.returncode == 0 and rev.returncode == 0
    assert fwd.stdout.index("001_a.test.sql") < fwd.stdout.index("002_b.test.sql")
    assert rev.stdout.index("002_b.test.sql") < rev.stdout.index("001_a.test.sql")
    # The real suite passes both ways.
    assert db_test().returncode == 0
    assert db_test("--reverse").returncode == 0


def run_with_test_file(tmp_path, sql):
    mig, tst = dirs(tmp_path, "SELECT 1;\n", sql)
    return db_test("--migrations", str(mig), "--tests", str(tst))


def test_missing_tests_dir_fails(tmp_path):
    mig, _ = dirs(tmp_path, "SELECT 1;\n")
    done = db_test("--migrations", str(mig), "--tests", str(tmp_path / "typo"))
    assert done.returncode != 0
    assert "not found" in out(done)


def test_empty_tests_dir_fails(tmp_path):
    mig, tst = dirs(tmp_path, "SELECT 1;\n")
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0
    assert "no test files" in out(done)


def test_missing_or_empty_migrations_dir_fails(tmp_path):
    _, tst = dirs(tmp_path, None, PASSING)
    done = db_test("--migrations", str(tmp_path / "typo"), "--tests", str(tst))
    assert done.returncode != 0
    done = db_test("--migrations", str(tmp_path / "migrations"), "--tests", str(tst))
    assert done.returncode != 0
    assert "no migrations" in out(done)


def test_plan_mismatch_fails(tmp_path):
    done = run_with_test_file(tmp_path, tap("SELECT ok(true, 'only one');", plan=2))
    assert done.returncode != 0
    assert "001_case.test.sql" in done.stderr


def test_missing_finish_still_fails_on_not_ok(tmp_path):
    done = run_with_test_file(tmp_path, tap("SELECT ok(false, 'quiet');", finish=False))
    assert done.returncode != 0
    assert "001_case.test.sql" in done.stderr


def test_no_plan_fails(tmp_path):
    sql = (
        "BEGIN;\nCREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;\n"
        "SET search_path = public, extensions;\nSELECT ok(true, 'x');\nROLLBACK;\n"
    )
    done = run_with_test_file(tmp_path, sql)
    assert done.returncode != 0
    assert "001_case.test.sql" in done.stderr


def test_file_without_transaction_fails(tmp_path):
    sql = "SET search_path = public, extensions;\nSELECT plan(1);\nSELECT ok(true);\n"
    done = run_with_test_file(tmp_path, sql)
    assert done.returncode != 0
    assert "BEGIN;" in done.stderr


def test_autocommitting_test_cannot_change_snapshot(tmp_path):
    # The dump is taken before any test file runs.
    mig, tst = dirs(tmp_path, "CREATE TABLE t (id integer PRIMARY KEY);\n")
    snap = tmp_path / "snap.sql"
    subprocess.run(
        ["scripts/db/dump.sh", "--migrations", str(mig), "--out", str(snap)],
        cwd=REPO,
        check=True,
        capture_output=True,
    )
    (tst / "001_leak.test.sql").write_text(
        tap("COMMIT; CREATE TABLE leaked (id integer); SELECT ok(true);").replace(
            "ROLLBACK;", "BEGIN;\nROLLBACK;"
        )
    )
    done = db_test(
        "--migrations", str(mig), "--tests", str(tst), "--snapshot", str(snap)
    )
    assert "manga.sql is stale" not in out(done)


def test_stale_snapshot_fails(tmp_path):
    # Scenario: Stale snapshot fails the run
    stale = tmp_path / "manga.sql"
    shutil.copy(REPO / "manga.sql", stale)
    with stale.open("a") as fh:
        fh.write("-- one extra line\n")
    done = db_test("--snapshot", str(stale))
    assert done.returncode != 0
    assert "manga.sql is stale" in out(done)


def test_cascade_fk_fails(tmp_path):
    # Scenario: Foreign key without RESTRICT fails the run
    mig, tst = dirs(
        tmp_path,
        "CREATE TABLE parent (id integer PRIMARY KEY);\n"
        "CREATE TABLE child (\n"
        "    id integer PRIMARY KEY,\n"
        "    parent_id integer NOT NULL,\n"
        "    CONSTRAINT child_parent_fk FOREIGN KEY (parent_id)\n"
        "        REFERENCES parent (id) ON DELETE CASCADE\n"
        ");\n",
    )
    shutil.copy(FOUNDATION, mig / FOUNDATION.name)
    shutil.copy(HARNESS, tst / HARNESS.name)
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0
    assert "child_parent_fk" in out(done)
