"""The fetch queue against a throwaway database with every migration applied,
connected as cover_fetcher so its grants are exercised (cover-attach D4, D5)."""

import contextlib
import os
import subprocess
import sys
import threading
import time

import psycopg
import pytest

from fetch import guard
from fetch import queue as fetch_queue

from .conftest import PNG, REPO, fetcher_dsn, serve_bytes

pytestmark = pytest.mark.docker


# The smallest world with a 体現形 (as in pgTAP 420).
WORLD = """
INSERT INTO 出版社 (id, native_name, english_name) VALUES (1, '試験出版', 'Test Pub');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (1, '表紙試験', '表紙試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (1, 1, 'ja', true, '表紙試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (1, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (1, 1, '単行本', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES (1, 1, '冊子', 1, '通常版');
"""


@pytest.fixture
def db(migrated_db):
    """(admin DSN, cover_fetcher DSN, a 体現形 id) in a fresh database."""
    with psycopg.connect(migrated_db, autocommit=True) as admin:
        admin.execute(WORLD)
    return migrated_db, fetcher_dsn(migrated_db), 1


def _add(admin_dsn, tid, url, **cols) -> int:
    names = ["体現形_id", "url", *cols]
    values = [tid, url, *cols.values()]
    sql = (
        f"INSERT INTO cover_fetch ({', '.join(names)}) "
        f"VALUES ({', '.join(['%s'] * len(values))}) RETURNING id"
    )
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        return admin.execute(sql, values).fetchone()[0]


def _row(admin_dsn, id_):
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        return admin.execute(
            "SELECT state::text, refusal::text, http_status, bytes, mime, byte_size,"
            " final_url, claimed_at IS NOT NULL, finished_at IS NOT NULL"
            " FROM cover_fetch WHERE id = %s",
            [id_],
        ).fetchone()


def test_claim_takes_oldest_pending(db):
    admin, fetcher, tid = db
    first = _add(admin, tid, "http://a.test/1.png")
    _add(admin, tid, "http://a.test/2.png")
    with psycopg.connect(fetcher, autocommit=True) as conn:
        assert fetch_queue.claim(conn) == (first, "http://a.test/1.png")
    assert _row(admin, first)[0] == "fetching"
    assert _row(admin, first)[7] is True


def test_stale_fetching_reclaimed(db):
    admin, fetcher, tid = db
    stale = _add(admin, tid, "http://a.test/stale.png")
    fresh = _add(admin, tid, "http://a.test/fresh.png")
    with psycopg.connect(admin, autocommit=True) as a:
        a.execute(
            "UPDATE cover_fetch SET state = 'fetching', claimed_at = now() - interval '3 minutes'"
            " WHERE id = %s",
            [stale],
        )
        a.execute(
            "UPDATE cover_fetch SET state = 'fetching', claimed_at = now() - interval '1 minute'"
            " WHERE id = %s",
            [fresh],
        )
    with psycopg.connect(fetcher, autocommit=True) as conn:
        assert fetch_queue.claim(conn) == (stale, "http://a.test/stale.png")
        assert fetch_queue.claim(conn) is None


def test_finish_done_and_refused(db):
    admin, fetcher, tid = db
    done = _add(admin, tid, "http://a.test/ok.png")
    refused = _add(admin, tid, "http://a.test/no.png")
    with psycopg.connect(fetcher, autocommit=True) as conn:
        fetch_queue.claim(conn)
        fetch_queue.claim(conn)
        fetch_queue.finish(
            conn, done, guard.Fetched(PNG, "image/png", "http://a.test/final.png")
        )
        fetch_queue.finish(conn, refused, guard.Refused("not_found", 403))
    assert _row(admin, done) == (
        "done",
        None,
        None,
        PNG,
        "image/png",
        len(PNG),
        "http://a.test/final.png",
        True,
        True,
    )
    assert _row(admin, refused)[:3] == ("refused", "not_found", 403)
    assert _row(admin, refused)[3] is None
    assert _row(admin, refused)[8] is True


def test_clean_deletes_day_old_finished(db):
    admin, fetcher, tid = db
    old = _add(admin, tid, "http://a.test/old.png")
    recent = _add(admin, tid, "http://a.test/recent.png")
    waiting = _add(admin, tid, "http://a.test/waiting.png")
    with psycopg.connect(admin, autocommit=True) as a:
        a.execute(
            "UPDATE cover_fetch SET state = 'refused', refusal = 'timeout',"
            " finished_at = now() - interval '25 hours' WHERE id = %s",
            [old],
        )
        a.execute(
            "UPDATE cover_fetch SET state = 'refused', refusal = 'timeout',"
            " finished_at = now() - interval '23 hours' WHERE id = %s",
            [recent],
        )
        a.execute(
            "UPDATE cover_fetch SET requested_at = now() - interval '30 days'"
            " WHERE id = %s",
            [waiting],
        )
    with psycopg.connect(fetcher, autocommit=True) as conn:
        assert fetch_queue.clean(conn) == 1
    assert _row(admin, old) is None
    assert _row(admin, recent)[0] == "refused"
    assert _row(admin, waiting)[0] == "pending"


def test_serve_wakes_on_notify(db, image_server):
    """A row queued before serve starts is fetched by its first pass. Once it
    is idle again, a new insert is done within 3 s: well inside the 30 s wait,
    so it was the notification that woke it."""
    admin, fetcher, tid = db
    image_server.routes["/a.png"] = serve_bytes(PNG)
    early = _add(admin, tid, image_server.url("/a.png"))
    thread = threading.Thread(target=_serve_until_cut, args=(fetcher,), daemon=True)
    thread.start()
    _wait_done(admin, early, 10)
    deadline = time.monotonic() + 5
    with psycopg.connect(admin, autocommit=True) as a:
        while not a.execute(
            "SELECT EXISTS (SELECT FROM pg_stat_activity WHERE usename = 'cover_fetcher'"
            " AND datname = current_database() AND state = 'idle')"
        ).fetchone()[0]:
            assert time.monotonic() < deadline, "serve never went idle"
            time.sleep(0.05)
    id_ = _add(admin, tid, image_server.url("/a.png"))
    _wait_done(admin, id_, 3)
    assert _row(admin, id_)[3] == PNG
    with psycopg.connect(admin, autocommit=True) as a:
        a.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
            " WHERE usename = 'cover_fetcher' AND datname = current_database()"
        )
    thread.join(5)
    assert not thread.is_alive()


def _serve_until_cut(dsn):
    """serve() never returns: the test ends it by cutting its connection."""
    with contextlib.suppress(psycopg.OperationalError):
        fetch_queue.serve(dsn, allow_loopback=True)


def _wait_done(admin, id_, seconds):
    deadline = time.monotonic() + seconds
    while (state := _row(admin, id_)[0]) != "done":
        assert time.monotonic() < deadline, f"still {state} after {seconds} s"
        time.sleep(0.05)


def test_cli_needs_dsn():
    """Run as a script, the package imports (its queue.py must not shadow the
    standard library's queue) and refuses to start without COVER_FETCH_DSN."""
    env = {k: v for k, v in os.environ.items() if k != "COVER_FETCH_DSN"}
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "fetch"), "serve"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 2, proc.stderr
    assert "COVER_FETCH_DSN" in proc.stderr
