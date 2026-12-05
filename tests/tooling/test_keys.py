"""Keys and normal form: the harness's natural-key and FD checks (need Docker).

Each test applies the real migrations plus one case migration and runs only the
harness file, so the real exemption lists apply (spec tooling/schema-tests,
requirement "Keys and normal form"; ADR-006 §2).
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MIGRATIONS = REPO / "supabase" / "migrations"
HARNESS = REPO / "supabase" / "tests" / "000_harness.test.sql"
EXEMPTIONS = "INSERT INTO key_exemption (table_name, reason) VALUES\n"
FD_EXEMPTIONS = "INSERT INTO fd_exemption (table_name, dependency, reason) VALUES\n"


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


def run_case(tmp_path, case_sql, extra_exemption=None, extra_fd_exemption=None):
    """Run the harness against the real migrations plus case_sql."""
    mig = tmp_path / "migrations"
    tst = tmp_path / "tests"
    mig.mkdir()
    tst.mkdir()
    for f in sorted(MIGRATIONS.glob("*.sql")):
        shutil.copy(f, mig / f.name)
    (mig / "29991231000000_case.sql").write_text(case_sql)
    harness = HARNESS.read_text()
    for marker, row in (
        (EXEMPTIONS, extra_exemption),
        (FD_EXEMPTIONS, extra_fd_exemption),
    ):
        if row is not None:
            assert marker in harness
            harness = harness.replace(marker, marker + row + ",\n")
    (tst / HARNESS.name).write_text(harness)
    done = subprocess.run(
        ["mise", "run", "db:test", "--migrations", str(mig), "--tests", str(tst)],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    return done, done.stdout + done.stderr


def failed(out, description):
    """True when the assertion with this description is reported not ok."""
    return re.search(rf"^not ok \d+ - {re.escape(description)}$", out, re.M) is not None


def record(out, table, *parts):
    """True when a failure record names table (and contains each part)."""
    for line in out.splitlines():
        if re.match(rf"^#\s+\({re.escape(table)}[,)]", line) and all(
            p in line for p in parts
        ):
            return True
    return False


KEY_CHECK = "every surrogate-keyed table declares an alternate key"
KEY_STALE = (
    "Every natural-key exemption names a surrogate-keyed table that still lacks a key"
)
FD_CHECK = "Declared dependency on a non-key fails the run"
FD_STALE = "Every FD exemption names a declared dependency"
NOT_SUPERKEY = "determinant is not a superkey"


def test_surrogate_key_without_a_natural_key_fails_the_run(tmp_path):
    # Scenario: Surrogate key without a natural key fails the run
    done, out = run_case(
        tmp_path,
        """
        CREATE TABLE keyless_serial (id serial PRIMARY KEY, name text NOT NULL);
        CREATE TABLE keyless_identity (
            id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY, name text NOT NULL
        );
        -- Not natural keys: a nullable UNIQUE, a partial unique index, a key
        -- that includes id, NULLS NOT DISTINCT with no NOT NULL column, and
        -- keys on another serial or a generated column.
        CREATE TABLE keyless_nullable (id serial PRIMARY KEY, code text UNIQUE);
        CREATE TABLE keyless_partial (id serial PRIMARY KEY, code text NOT NULL, main boolean NOT NULL);
        CREATE UNIQUE INDEX keyless_partial_idx ON keyless_partial (code) WHERE main;
        CREATE TABLE keyless_with_id (id serial PRIMARY KEY, code text NOT NULL, UNIQUE (id, code));
        CREATE TABLE nnd_lone (id serial PRIMARY KEY, notes text, UNIQUE NULLS NOT DISTINCT (notes));
        CREATE TABLE nnd_pair_only (
            id serial PRIMARY KEY, a integer, b integer,
            UNIQUE NULLS NOT DISTINCT (a, b),
            CHECK (num_nonnulls(a, b) = 1)
        );
        CREATE TABLE second_serial (id serial PRIMARY KEY, seq serial UNIQUE);
        CREATE TABLE generated_key (
            id serial PRIMARY KEY,
            a integer NOT NULL,
            b integer NOT NULL GENERATED ALWAYS AS (a * 2) STORED UNIQUE
        );
        -- These have one. INCLUDE columns are not key columns.
        CREATE TABLE keyed_plain (id serial PRIMARY KEY, code text NOT NULL UNIQUE);
        CREATE TABLE keyed_pair (
            id serial PRIMARY KEY, a integer, b integer, n integer NOT NULL,
            UNIQUE NULLS NOT DISTINCT (a, b, n),
            CHECK (num_nonnulls(a, b) = 1)
        );
        CREATE TABLE keyed_include_nullable (
            id serial PRIMARY KEY, code text NOT NULL, note text, UNIQUE (code) INCLUDE (note)
        );
        CREATE TABLE keyed_include_id (
            id serial PRIMARY KEY, code text NOT NULL, UNIQUE (code) INCLUDE (id)
        );
        CREATE TABLE not_surrogate (id integer PRIMARY KEY);
        """,
    )
    assert done.returncode != 0
    assert failed(out, KEY_CHECK)
    for name in (
        "keyless_serial",
        "keyless_identity",
        "keyless_nullable",
        "keyless_partial",
        "keyless_with_id",
        "nnd_lone",
        "nnd_pair_only",
        "second_serial",
        "generated_key",
    ):
        assert record(out, name), name
    for name in (
        "keyed_plain",
        "keyed_pair",
        "keyed_include_nullable",
        "keyed_include_id",
        "not_surrogate",
    ):
        assert not record(out, name), name


def test_declared_dependency_on_a_non_key_fails_the_run(tmp_path):
    # Scenario: Declared dependency on a non-key fails the run
    done, out = run_case(
        tmp_path,
        """
        CREATE TABLE fd_case (
            id serial PRIMARY KEY,
            code text NOT NULL UNIQUE,
            a text NOT NULL,
            b text NOT NULL,
            c text NOT NULL
        );
        COMMENT ON TABLE fd_case IS 'A case.
        FD: a -> b
        FD: code -> a, b
        FD: code, c -> b
        FD: id -> c
        FD: code -> missing_column
        3NF: fd_case.c -> other.c = fd_case.c';
        """,
    )
    assert done.returncode != 0
    assert failed(out, FD_CHECK)
    assert record(out, "fd_case", '"FD: a -> b"', NOT_SUPERKEY)
    assert record(
        out, "fd_case", "missing_column", "names a column the table does not have"
    )
    # Superkey determinants (a unique key, the primary key) pass; 3NF: lines
    # are printed, not checked.
    assert not record(out, "fd_case", '"FD: code -> a, b"')
    assert not record(out, "fd_case", '"FD: code, c -> b"')
    assert not record(out, "fd_case", '"FD: id -> c"')
    assert "3NF: fd_case.c -> other.c = fd_case.c" in out


def test_fd_lines_are_parsed_loosely_and_garbled_lines_fail(tmp_path):
    # Tab indent and lower case are still FD lines; a nullable UNIQUE is no
    # superkey; any other line with -> is malformed.
    done, out = run_case(
        tmp_path,
        """
        CREATE TABLE fd_loose (
            id serial PRIMARY KEY,
            code text NOT NULL UNIQUE,
            maybe text UNIQUE,
            a text NOT NULL,
            b text NOT NULL
        );
        COMMENT ON TABLE fd_loose IS 'A case.
\tFD: a -> b
fd : b -> a
  Fd: maybe -> a
FD: code -> a
FD a -> b
a, b -> code
3nf: fd_loose.a -> other.a = fd_loose.a
3NF: no arrow here';
        """,
    )
    assert done.returncode != 0
    assert failed(out, FD_CHECK)
    assert record(out, "fd_loose", "FD: a -> b", NOT_SUPERKEY)
    assert record(out, "fd_loose", "fd : b -> a", NOT_SUPERKEY)
    assert record(out, "fd_loose", "Fd: maybe -> a", NOT_SUPERKEY)
    assert record(out, "fd_loose", "FD a -> b", "malformed")
    assert record(out, "fd_loose", "a, b -> code", "malformed")
    assert record(out, "fd_loose", "3NF: no arrow here", "malformed")
    assert not record(out, "fd_loose", "FD: code -> a")
    assert not record(out, "fd_loose", "3nf: fd_loose.a")


def test_exempt_table_passes_with_its_reason(tmp_path):
    # Scenario: Exempt table passes with its reason
    reason = "Nothing identifies a row: a case for the exemption list"
    done, out = run_case(
        tmp_path,
        "CREATE TABLE exempt_case (id serial PRIMARY KEY, note text);\n",
        extra_exemption=f"('exempt_case', '{reason}')",
    )
    assert done.returncode == 0, out
    assert f"exempt_case — {reason}" in out


def test_stale_exemption_fails_the_run(tmp_path):
    done, out = run_case(
        tmp_path,
        "CREATE TABLE keyed_case (id serial PRIMARY KEY, code text NOT NULL UNIQUE);\n",
        extra_exemption="('keyed_case', 'has a key now')",
    )
    assert done.returncode != 0
    assert failed(out, KEY_STALE)
    assert record(out, "keyed_case")


def test_stale_fd_exemption_fails_the_run(tmp_path):
    done, out = run_case(
        tmp_path,
        "CREATE TABLE fd_gone (id serial PRIMARY KEY, code text NOT NULL UNIQUE);\n",
        extra_fd_exemption="('fd_gone', 'code -> id', 'no longer declared')",
    )
    assert done.returncode != 0
    assert failed(out, FD_STALE)
    assert record(out, "fd_gone", "code -> id")


def test_exempt_dependency_passes_with_its_reason(tmp_path):
    # Scenario: Exempt dependency passes with its reason
    reason = "A case for the dependency exemption list"
    done, out = run_case(
        tmp_path,
        "CREATE TABLE fd_exempt (id serial PRIMARY KEY, code text NOT NULL UNIQUE,\n"
        "    a text NOT NULL, b text NOT NULL);\n"
        "COMMENT ON TABLE fd_exempt IS 'A case.\nFD: a -> b';\n",
        extra_fd_exemption=f"('fd_exempt', 'a -> b', '{reason}')",
    )
    assert done.returncode == 0, out
    assert f"fd_exempt: a -> b — {reason}" in out
