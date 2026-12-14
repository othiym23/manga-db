"""restore.sh: restore a nightly backup pair into a fresh database (README,
"Restore a backup"). Unit tests with a fake docker; the real drill is
test_stack.py::test_restore_drill."""

import os
import subprocess

import pytest

from tests.deploy.conftest import REPO

SCRIPT = REPO / "scripts" / "deploy" / "restore.sh"

FAKE_DOCKER = """#!/bin/bash
printf '%s\\n' "$*" >> "$REC/calls"
case "$*" in
    *psql*-f*|*psql*ON_ERROR_STOP*) cat > "$REC/roles.in"; printf '%b' "$PSQL_ERR" >&2 ;;
    *pg_restore*) cat > "$REC/dump.in"; exit "${RESTORE_RC:-0}" ;;
    *psql*) echo 1 ;;
esac
"""


@pytest.fixture
def run(tmp_path):
    rec = tmp_path / "rec"
    rec.mkdir()
    docker = tmp_path / "docker"
    docker.write_text(FAKE_DOCKER)
    docker.chmod(0o755)
    (tmp_path / "manga-20261206.dump").write_text("DUMP")
    (tmp_path / "manga-20261206.roles.sql").write_text("ROLES")

    def go(psql_err="", restore_rc=0, prefix=None):
        done = subprocess.run(
            ["/bin/bash", str(SCRIPT), str(prefix or tmp_path / "manga-20261206")],
            capture_output=True,
            text=True,
            check=False,
            env={
                **os.environ,
                "DOCKER": str(docker),
                "REC": str(rec),
                "DB_CONTAINER": "db-x",
                "PSQL_ERR": psql_err,
                "RESTORE_RC": str(restore_rc),
            },
        )
        return done, rec

    return go


def test_roles_then_dump_as_supabase_admin(run):
    done, rec = run()
    assert done.returncode == 0, done.stderr
    calls = (rec / "calls").read_text().splitlines()
    roles_i = next(
        i for i, c in enumerate(calls) if "psql" in c and "ON_ERROR_STOP" in c
    )
    restore_i = next(i for i, c in enumerate(calls) if "pg_restore" in c)
    assert roles_i < restore_i
    restore = calls[restore_i]
    for flag in (
        "--clean",
        "--if-exists",
        "--exit-on-error",
        "--single-transaction",
        "-U supabase_admin",
    ):
        assert flag in restore, flag
    assert "exec -i db-x" in restore
    assert (rec / "roles.in").read_text() == "ROLES"
    assert (rec / "dump.in").read_text() == "DUMP"


def test_existing_roles_are_expected(run):
    done, _ = run(psql_err='psql:x:3: ERROR:  role "anon" already exists\\n')
    assert done.returncode == 0, done.stderr
    assert "already exists" not in done.stderr


def test_other_role_errors_stop_before_the_dump(run):
    done, rec = run(psql_err="psql:x:9: ERROR:  permission denied to create role\\n")
    assert done.returncode != 0
    assert "permission denied" in done.stderr
    assert not (rec / "dump.in").exists()


def test_failed_pg_restore_fails(run):
    done, _ = run(restore_rc=1)
    assert done.returncode != 0


def test_missing_pair_refused(run, tmp_path):
    (tmp_path / "manga-20261206.roles.sql").unlink()
    done, rec = run()
    assert done.returncode != 0 and "roles.sql" in done.stderr
    assert not (rec / "calls").exists()
