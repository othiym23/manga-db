import psycopg
import pytest

from db import retry_serializable


def test_retry_serializable_retries_40001():
    calls = []

    def work():
        calls.append(1)
        if len(calls) == 1:
            raise psycopg.errors.SerializationFailure()
        return "ok"

    assert retry_serializable(work) == "ok" and len(calls) == 2


def test_retry_gives_up_after_four():
    calls = []

    def work():
        calls.append(1)
        raise psycopg.errors.SerializationFailure()

    with pytest.raises(psycopg.errors.SerializationFailure):
        retry_serializable(work)
    assert len(calls) == 4


def test_other_errors_are_not_retried():
    calls = []

    def work():
        calls.append(1)
        raise psycopg.errors.UniqueViolation()

    with pytest.raises(psycopg.errors.UniqueViolation):
        retry_serializable(work)
    assert len(calls) == 1


@pytest.mark.docker
def test_migrated_db_gives_each_test_a_fresh_database(migrated_db):
    with psycopg.connect(migrated_db) as c:
        assert c.execute("SELECT to_regclass('ingest.load_target')").fetchone()[0]
        c.execute("CREATE TABLE scratch (x int)")


@pytest.mark.docker
def test_retry_recovers_from_a_real_serialization_failure(migrated_db):
    import db

    with psycopg.connect(migrated_db, autocommit=True) as setup:
        setup.execute("CREATE TABLE t (id int PRIMARY KEY, n int)")
        setup.execute("INSERT INTO t VALUES (1, 0)")
    a = db.connect(migrated_db)
    b = db.connect(migrated_db)
    for c in (a, b):
        c.isolation_level = psycopg.IsolationLevel.SERIALIZABLE
    attempts = []

    def work():
        attempts.append(1)
        a.execute("SELECT sum(n) FROM t").fetchone()
        if len(attempts) == 1:
            b.execute("UPDATE t SET n = n + 1")
            b.commit()
        a.execute("UPDATE t SET n = n + 10")
        a.commit()
        return "ok"

    assert db.retry_serializable(work, on_retry=a.rollback) == "ok"
    assert len(attempts) == 2
    a.close()
    b.close()
    with psycopg.connect(migrated_db) as c:
        assert c.execute("SELECT n FROM t").fetchone()[0] == 11
