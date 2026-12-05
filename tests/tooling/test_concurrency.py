"""Two-session races against the ADR-006 cross-table triggers (need Docker).

pgTAP runs in one session, so the race between a new 体現形_シリーズ row and a
concurrent change of the 体現形's 出版社 is reproduced here with two psql
connections to a throwaway container.
"""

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


def _wait_for_sleeping_session(name):
    query = (
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE state = 'active' AND query LIKE '%pg_sleep(4)%' AND pid <> pg_backend_pid();"
    )
    for _ in range(100):
        if _psql(name, query, "-tA").strip() == "1":
            return
        time.sleep(0.1)
    raise RuntimeError("session 1 never reached pg_sleep")


def test_publisher_change_racing_a_new_membership_cannot_both_commit(container):
    session1 = subprocess.Popen(
        ["docker", "exec", "-i", container, *PSQL],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    session1.stdin.write(
        "\\set VERBOSITY verbose\n"
        "BEGIN;\n"
        "INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (4, 1);\n"
        "SELECT pg_sleep(4);\n"
        "COMMIT;\n"
    )
    session1.stdin.close()
    _wait_for_sleeping_session(container)

    session2 = subprocess.run(
        ["docker", "exec", "-i", container, *PSQL],
        input="\\set VERBOSITY verbose\nUPDATE 体現形 SET 出版社_id = 2 WHERE id = 4;\n",
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    _, err1 = session1.communicate(timeout=60)

    outcomes = {
        "session 1": (session1.returncode, err1),
        "session 2": (session2.returncode, session2.stderr),
    }
    failed = {k: v for k, v in outcomes.items() if v[0] != 0}
    assert len(failed) == 1, outcomes
    assert "23514" in next(iter(failed.values()))[1], outcomes
    assert _psql(container, MISMATCHED, "-tA").strip() == "0"
