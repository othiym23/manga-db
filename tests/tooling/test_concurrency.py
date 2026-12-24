"""Two-session races against the ADR-006 cross-table triggers (need Docker).

pgTAP runs in one session, so the race between a new 体現形_シリーズ row and a
concurrent change of the 体現形's 出版社 is reproduced here with psql
connections to a throwaway container: once at READ COMMITTED (the row locks,
ADR-007 §3) and once at the roles' default, SERIALIZABLE (ADR-007 §1).
"""

import json
import re
import secrets
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MIGRATIONS = REPO / "supabase" / "migrations"
IMAGE = "supabase/postgres:17.12.0.006"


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

PSQL = [
    "psql",
    "-U",
    "postgres",
    "-h",
    "localhost",
    "-X",
    "-q",
    "-v",
    "ON_ERROR_STOP=1",
]

FIXTURES = """
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(1, 'KADOKAWA', 'Kadokawa'),
(2, '一迅社', 'Ichijinsha');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (1, 1, 'MFコミックス');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (1, '競合テスト', '競合テスト');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (1, 1, 'ja', true, '競合テスト. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (1, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (1, 1, '単行本', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES (4, 1, '冊子', 1, '通常版');
"""

# Rows that break the publisher-match rule after both sessions finish.
MISMATCHED = """
SELECT count(*)
FROM 体現形_シリーズ AS m
INNER JOIN シリーズ AS s ON m.シリーズ_id = s.id
INNER JOIN 体現形 AS t ON m.体現形_id = t.id
WHERE s.出版社_id <> t.出版社_id;
"""


@pytest.fixture
def container():
    name = f"manga-db-test-{secrets.token_hex(4)}"
    subprocess.run(
        ["docker", "run", "-d", "--name", name, "-e", "POSTGRES_PASSWORD=test", IMAGE],
        check=True,
        capture_output=True,
    )
    try:
        _wait_ready(name)
        for f in sorted(MIGRATIONS.glob("*.sql")):
            _psql(name, f.read_text())
        _psql(name, FIXTURES)
        yield name
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)


def _psql(name, sql, *extra, timeout=60):
    return subprocess.run(
        ["docker", "exec", "-i", name, *PSQL, *extra],
        input=sql,
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    ).stdout


def _wait_ready(name):
    stable = 0
    for _ in range(240):
        probe = subprocess.run(
            ["docker", "exec", "-i", name, *PSQL, "-c", "SELECT 1"],
            capture_output=True,
            check=False,
        )
        stable = stable + 1 if probe.returncode == 0 else 0
        if stable >= 3:  # the image may restart postgres once while initialising
            return
        time.sleep(0.5)
    raise RuntimeError("postgres did not become ready")


def _wait_until(name, query, what, timeout=30.0):
    """Polls a condition on the server; never a fixed sleep standing in for one."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _psql(name, query, "-tA").strip() == "1":
            return
        time.sleep(0.05)
    raise RuntimeError(f"timed out waiting for {what}")


def _waiting_on_lock(app, event=None):
    clause = f" AND wait_event = '{event}'" if event else ""
    return (
        "SELECT count(*) FROM pg_stat_activity "
        f"WHERE application_name = '{app}' AND wait_event_type = 'Lock'{clause};"
    )


def _session(container, app):
    return subprocess.Popen(
        ["docker", "exec", "-i", "-e", f"PGAPPNAME={app}", container, *PSQL],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _isolation(out):
    found = re.search(r"isolation=(\S+)", out)
    return found.group(1) if found else None


BARRIER = 7341  # advisory lock key the gate session holds while the race is set up


SERIES_INSERT = "INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (4, 1);\n"
PUBLISHER_MOVE = "UPDATE 体現形 SET 出版社_id = 2 WHERE id = 4;\n"


def _race(container, setup, first=SERIES_INSERT, second=PUBLISHER_MOVE):
    """Session 1 runs `first` (by default: adds 体現形 4 to KADOKAWA's シリーズ
    1) and stops before COMMIT; session 2 then runs `second` (by default:
    moves 体現形 4 to 一迅社) and blocks on a lock session 1 holds. Only then
    does the gate open and session 1 commit. Each step waits for the server to
    report the state the next step needs, so the interleaving is the same on
    every run. `setup` is SQL run first in both sessions (empty: the role
    default). Returns {session: (exit code, isolation, stderr, stdout)}."""
    gate = _session(container, "race-gate")
    gate.stdin.write("SELECT pg_advisory_lock(%d);\n" % BARRIER)
    gate.stdin.flush()
    _wait_until(
        container,
        "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' "
        f"AND objid = {BARRIER} AND granted;",
        "the gate to hold the barrier",
    )

    script = (
        "\\set VERBOSITY verbose\n"
        + setup
        + "BEGIN;\nSELECT 'isolation=' || replace(current_setting('transaction_isolation'), ' ', '_');\n"
    )
    session1 = _session(container, "race-s1")
    session1.stdin.write(
        script + first + f"SELECT pg_advisory_lock_shared({BARRIER});\nCOMMIT;\n"
    )
    session1.stdin.close()
    _wait_until(
        container, _waiting_on_lock("race-s1", "advisory"), "session 1 at the barrier"
    )

    session2 = _session(container, "race-s2")
    session2.stdin.write(script + second + "COMMIT;\n")
    session2.stdin.close()
    _wait_until(
        container, _waiting_on_lock("race-s2"), "session 2 to block on session 1"
    )

    gate.stdin.write(f"SELECT pg_advisory_unlock({BARRIER});\n")
    gate.stdin.close()
    out1, err1 = session1.communicate(timeout=60)
    out2, err2 = session2.communicate(timeout=60)
    gate.communicate(timeout=60)
    return {
        "session 1": (session1.returncode, _isolation(out1), err1, out1),
        "session 2": (session2.returncode, _isolation(out2), err2, out2),
    }


def test_publisher_change_racing_a_new_membership_cannot_both_commit(container):
    # ADR-007 §3: the row locks still protect a session at a weaker level.
    outcomes = _race(
        container,
        "SET SESSION CHARACTERISTICS AS TRANSACTION ISOLATION LEVEL READ COMMITTED;\n",
    )
    assert all(o[1] == "read_committed" for o in outcomes.values()), outcomes
    failed = {k: v for k, v in outcomes.items() if v[0] != 0}
    assert len(failed) == 1, outcomes
    assert "23514" in next(iter(failed.values()))[2], outcomes
    assert _psql(container, MISMATCHED, "-tA").strip() == "0"


def test_conflicting_concurrent_writes_at_the_default_isolation_level(container):
    # Scenario "Conflicting concurrent writes" (spec tooling/schema-tests).
    outcomes = _race(container, "")
    assert all(o[1] == "serializable" for o in outcomes.values()), outcomes
    failed = {k: v for k, v in outcomes.items() if v[0] != 0}
    assert len(failed) == 1, outcomes
    err = next(iter(failed.values()))[2]
    assert "40001" in err or "23514" in err, outcomes
    assert _psql(container, MISMATCHED, "-tA").strip() == "0"


# record_doujinshi (doujinshi-entry D4, D6): the sessions run as the owner at
# aal2. postgres's own default isolation (SERIALIZABLE) holds: SET ROLE does
# not apply authenticated's settings, and PostgREST's authenticator has the
# same default (ADR-007 §1).
AS_OWNER = (
    "SET ROLE authenticated;\n"
    "SELECT set_config('request.jwt.claims', "
    '\'{"role":"authenticated","aal":"aal2"}\', false);\n'
)
ENTRY_FIXTURES = """
INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
VALUES (45001, '競合亭', 'キョウゴウテイ', '競合亭');
INSERT INTO 即売会_回次 (即売会_id, 回次)
SELECT id, 109 FROM 即売会 WHERE 優先名称 = 'コミックマーケット';
"""
ENTRY = (
    '{"title": "%s", "成人指定": "指定なし", "status": "want", '
    '"circles": [{"サークル_id": 45001}], '
    '"event": {"即売会": "コミックマーケット", "回次": 109}}'
)


def _record(op, title="競合の本"):
    return f"SELECT record_doujinshi('{op}', '{ENTRY % title}')::text;\n"


def _result(out):
    # The function's reply, not set_config's echo of the claims.
    found = re.findall(r"^\s*(\{.*\"同人誌_id\".*\})\s*$", out, re.MULTILINE)
    assert len(found) == 1, out
    return json.loads(found[0])


def test_record_doujinshi_races(container):
    # Scenario "Replayed after a lost response" (catalog/doujinshi), and D6's
    # backstop: a concurrent entry is a 40001 to retry, never a 23505 (which
    # the app would send to attention).
    _psql(container, ENTRY_FIXTURES)
    op_a = "45000000-0000-4000-8000-000000000001"
    op_b = "45000000-0000-4000-8000-000000000002"
    op_c = "45000000-0000-4000-8000-000000000003"

    # The same op id twice: the second collides on doujinshi_entry_pkey.
    same = _race(container, AS_OWNER, _record(op_a), _record(op_a))
    assert all(o[1] == "serializable" for o in same.values()), same
    assert same["session 1"][0] == 0, same
    assert same["session 2"][0] != 0, same
    assert "40001" in same["session 2"][2], same
    assert "23505" not in same["session 2"][2], same
    first = _result(same["session 1"][3])
    retried = _result(_psql(container, AS_OWNER + _record(op_a), "-tA"))
    assert retried == {**first, "replayed": True}, (first, retried)

    # Two op ids, the same title, circle and event: the same access point.
    other = _race(
        container, AS_OWNER, _record(op_b, "競合の本二"), _record(op_c, "競合の本二")
    )
    assert other["session 1"][0] == 0, other
    assert other["session 2"][0] != 0, other
    assert "40001" in other["session 2"][2], other
    assert "23505" not in other["session 2"][2], other
    _psql(container, AS_OWNER + _record(op_c, "競合の本二"), "-tA")
    points = _psql(
        container,
        "SELECT d.典拠形アクセス・ポイント FROM doujinshi_entry AS e "
        "JOIN 同人誌 AS d ON d.id = e.同人誌_id "
        f"WHERE e.op_id IN ('{op_b}', '{op_c}') ORDER BY e.op_id;",
        "-tA",
    ).splitlines()
    base = "競合亭. 競合の本二 (コミックマーケット 109)"
    assert points == [base, f"{base} (2)"], points


# attach_doujinshi_cover (doujinshi-entry D18, D21): a 同人誌's first cover is
# main. The function locks the 同人誌 row (FOR UPDATE) before it reads whether
# a main cover exists, with 同人誌_書影_one_main_idx as the backstop.
def _cover_call(book, path):
    return f"SELECT attach_doujinshi_cover('{path}', 'image/jpeg', {book});\n"


def _covers(container, book):
    return [
        tuple(row.split("|"))
        for row in _psql(
            container,
            "SELECT image_path, is_main FROM 同人誌_書影 "
            f"WHERE 同人誌_id = {book} ORDER BY id;",
            "-tA",
        ).splitlines()
    ]


def test_attach_cover_first_is_main_race(container):
    # #517. Two covers attached at once to a 同人誌 with none. At READ
    # COMMITTED the row lock is what decides: session 2 waits on it, and its
    # next statement sees session 1's committed main cover, so both succeed
    # and only session 1's is main. Without the lock, session 2 would read
    # "no main", insert a second, wait on the unique index, and fail 23505.
    # At the roles' default, SERIALIZABLE, session 2's snapshot predates
    # session 1's commit, so it fails 40001 with or without the lock, and
    # the app's retry (sync.js withRetry) attaches it as not main.
    _psql(container, ENTRY_FIXTURES)
    books = []
    for i, title in enumerate(("表紙競合一", "表紙競合二"), start=1):
        op = f"45170000-0000-4000-8000-00000000000{i}"
        books.append(_result(_psql(container, AS_OWNER + _record(op, title), "-tA")))
    read_committed = (
        AS_OWNER
        + "SET SESSION CHARACTERISTICS AS TRANSACTION ISOLATION LEVEL READ COMMITTED;\n"
    )

    book = books[0]["同人誌_id"]
    first, second = f"{book}/{'a' * 64}.jpg", f"{book}/{'b' * 64}.jpg"
    rc = _race(
        container,
        read_committed,
        _cover_call(book, first),
        _cover_call(book, second),
    )
    assert all(o[1] == "read_committed" for o in rc.values()), rc
    assert rc["session 1"][0] == 0 and rc["session 2"][0] == 0, rc
    assert _covers(container, book) == [(first, "t"), (second, "f")]

    book = books[1]["同人誌_id"]
    first, second = f"{book}/{'c' * 64}.jpg", f"{book}/{'d' * 64}.jpg"
    default = _race(
        container, AS_OWNER, _cover_call(book, first), _cover_call(book, second)
    )
    assert all(o[1] == "serializable" for o in default.values()), default
    assert default["session 1"][0] == 0, default
    assert default["session 2"][0] != 0, default
    assert "40001" in default["session 2"][2], default
    assert "23505" not in default["session 2"][2], default
    _psql(container, AS_OWNER + _cover_call(book, second), "-tA")  # the retry
    assert _covers(container, book) == [(first, "t"), (second, "f")]
