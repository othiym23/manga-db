"""Storage setup (supabase/storage/setup.sql): private buckets, and objects
reachable only by an aal2 session (spec platform/api-access, "Password-only
session cannot read Storage")."""

import json
import re

import migrate
import psycopg
import pytest
from storage_buckets import BUCKETS

from tests.deploy.conftest import REPO, needs_docker

pytestmark = needs_docker
SETUP = REPO / "supabase" / "storage" / "setup.sql"


@pytest.fixture(scope="module")
def storage(storage_db):
    assert (
        migrate.main(
            [
                "--dsn",
                storage_db,
                "--dir",
                str(REPO / "supabase" / "migrations"),
                "--storage",
                str(SETUP),
            ]
        )
        == 0
    )
    with psycopg.connect(storage_db, autocommit=True) as c:
        c.execute(
            "INSERT INTO storage.objects (bucket_id, name) VALUES (%s, %s) "
            "ON CONFLICT DO NOTHING",
            [BUCKETS[0], "fixture/cover.jpg"],
        )
    return storage_db


def visible(dsn: str, role: str, claims: dict | None) -> int:
    """Rows of the fixture object visible to role with the given claims."""
    with psycopg.connect(dsn) as c:
        c.execute(
            "SELECT set_config('request.jwt.claims', %s, true)",
            [json.dumps(claims) if claims is not None else ""],
        )
        c.execute(f"SET LOCAL ROLE {role}")
        try:
            return c.execute(
                "SELECT count(*) FROM storage.objects WHERE name = 'fixture/cover.jpg'"
            ).fetchone()[0]
        except psycopg.errors.InsufficientPrivilege:
            return 0


def test_buckets_exist_private(storage):
    with psycopg.connect(storage) as c:
        rows = c.execute(
            "SELECT id, public FROM storage.buckets WHERE id = ANY(%s) ORDER BY id",
            [list(BUCKETS)],
        ).fetchall()
    assert rows == sorted((b, False) for b in BUCKETS)


def test_aal1_cannot_read_objects(storage):
    assert (
        visible(storage, "authenticated", {"role": "authenticated", "aal": "aal1"}) == 0
    )
    assert (
        visible(storage, "authenticated", {"role": "authenticated", "aal": "aal2"}) == 1
    )


def test_no_claims_cannot_read_objects(storage):
    assert visible(storage, "authenticated", None) == 0


def test_anon_cannot_read_objects(storage):
    assert visible(storage, "anon", {"role": "anon"}) == 0


def test_setup_is_idempotent(storage):
    for _ in range(2):
        assert (
            migrate.main(
                [
                    "--dsn",
                    storage,
                    "--dir",
                    str(REPO / "supabase" / "migrations"),
                    "--storage",
                    str(SETUP),
                ]
            )
            == 0
        )


# storage-api v1.98.7, src/storage/limits.ts VALID_BUCKET_NAME: ASCII only.
# The stack test (Task 8) found 書影 refused with InvalidBucketName.
STORAGE_API_BUCKET_NAME = re.compile(r"^[A-Za-z0-9_!.*'() &$=@;:+,?-]*$")


def test_bucket_names_pass_storage_api_check():
    for bucket in BUCKETS:
        assert 0 < len(bucket) < 101 and STORAGE_API_BUCKET_NAME.match(bucket), bucket


def test_setup_sql_lists_exactly_the_buckets():
    sql = (REPO / "supabase" / "storage" / "setup.sql").read_text()
    inserted = re.findall(r"\('([^']+)', '\1', false\)", sql)
    assert sorted(inserted) == sorted(BUCKETS)
    for in_list in re.findall(r"bucket_id IN \(([^)]*)\)", sql):
        assert sorted(re.findall(r"'([^']+)'", in_list)) == sorted(BUCKETS)
