"""The Storage consistency check (spec platform/deployment, "Storage
consistency check")."""

import psycopg
import pytest
import storage_check

from tests.deploy.conftest import docker_available


def test_missing_object_reported():
    missing, orphaned = storage_check.compare({("composite_mark", "a.jpg")}, set())
    assert missing == [("composite_mark", "a.jpg")]
    assert orphaned == []


def test_orphaned_object_reported():
    missing, orphaned = storage_check.compare(set(), {("cover_image", "x/b.jpg")})
    assert missing == []
    assert orphaned == [("cover_image", "x/b.jpg")]


def test_lists_are_sorted():
    missing, _ = storage_check.compare(
        {("cover_image", "b"), ("cover_image", "a")}, set()
    )
    assert missing == [("cover_image", "a"), ("cover_image", "b")]


def test_report_exit_codes(capsys):
    assert storage_check.report([], []) == 0
    assert capsys.readouterr().out.strip() == "storage: consistent"
    assert (
        storage_check.report([("composite_mark", "a.jpg")], [("cover_image", "o.jpg")])
        == 1
    )
    out = capsys.readouterr().out.splitlines()
    assert "missing composite_mark/a.jpg" in out
    assert "orphaned cover_image/o.jpg" in out


@pytest.mark.docker
@pytest.mark.skipif(not docker_available(), reason="Docker is not available")
def test_main_reads_db(storage_db, capsys):
    with psycopg.connect(storage_db, autocommit=True) as c:
        c.execute(
            "INSERT INTO storage.buckets (id, name, public) VALUES "
            "('cover_image', 'cover_image', false), ('composite_mark', 'composite_mark', false) "
            "ON CONFLICT DO NOTHING"
        )
        # An object no row names, in one of the project's buckets.
        c.execute(
            "INSERT INTO storage.objects (bucket_id, name) VALUES ('cover_image', 'stray.jpg')"
        )
        # An object outside the project's buckets is not the check's business.
        c.execute(
            "INSERT INTO storage.buckets (id, name, public) VALUES ('other', 'other', false) "
            "ON CONFLICT DO NOTHING"
        )
        c.execute(
            "INSERT INTO storage.objects (bucket_id, name) VALUES ('other', 'z.jpg')"
        )
    # storage_db is per module and only this test uses it here, so the rows
    # stay: Storage refuses direct deletes (storage.protect_delete).
    assert storage_check.main(["--dsn", storage_db]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out == ["orphaned cover_image/stray.jpg"]
