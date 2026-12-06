"""Two-session races against the ADR-006 cross-table triggers (need Docker).

pgTAP runs in one session, so the race between a new 体現形_シリーズ row and a
concurrent change of the 体現形's 出版社 is reproduced here with psql
connections to a throwaway container: once at READ COMMITTED (the row locks,
ADR-007 §3) and once at the roles' default, SERIALIZABLE (ADR-007 §1).
"""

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
INSERT INTO edition_run (表現形_id, edition_type) VALUES (1, 'tankoubon');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (1, 1, 'tankoubon', '1');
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


def _race(container, setup):
    """Session 1 adds 体現形 4 to KADOKAWA's シリーズ 1 and stops before COMMIT;
    session 2 then moves 体現形 4 to 一迅社 and blocks on session 1's row lock.
    Only then does the gate open and session 1 commit. Each step waits for the
    server to report the state the next step needs, so the interleaving is the
    same on every run. `setup` is SQL run first in both sessions (empty: the
    role default). Returns {session: (exit code, isolation, stderr)}."""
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
        script + "INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (4, 1);\n"
        f"SELECT pg_advisory_lock_shared({BARRIER});\n"
        "COMMIT;\n"
    )
    session1.stdin.close()
    _wait_until(
        container, _waiting_on_lock("race-s1", "advisory"), "session 1 at the barrier"
    )

    session2 = _session(container, "race-s2")
    session2.stdin.write(
        script + "UPDATE 体現形 SET 出版社_id = 2 WHERE id = 4;\nCOMMIT;\n"
    )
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
        "session 1": (session1.returncode, _isolation(out1), err1),
        "session 2": (session2.returncode, _isolation(out2), err2),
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
