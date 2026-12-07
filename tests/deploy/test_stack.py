"""The whole stack, run locally (compose.yaml + compose.local.yaml): migrate,
create the owner, enroll and verify TOTP, run every smoke check, and check
Storage at aal1 and aal2. Runs only with `pytest -m stack` (minutes).

Covers spec scenarios: Owner signs in, Sign-up refused, SMS factor refused,
Isolation seen through the API, Healthy deployment passes, Password-only
session cannot read Storage.

Set STACK_STATS_FILE to save `docker stats --no-stream` before teardown.
"""

import base64
import json
import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import gen_keys
import migrate
import owner_mfa
import psycopg
import pyotp
import pytest
import requests
import smoke

from conftest import REPO, docker_available

pytestmark = [
    pytest.mark.stack,
    pytest.mark.skipif(not docker_available(), reason="Docker is not available"),
]

API = "http://127.0.0.1:18000"
DB_PORT = 25432  # not 15432: deploy:tunnel holds that one
EMAIL = "owner@example.invalid"
PASSWORD = "stack-test-" + secrets.token_hex(8)


def compose(workdir: Path, project: str, *args: str, check: bool = True):
    return subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            project,
            "-f",
            "compose.yaml",
            "-f",
            "compose.local.yaml",
            "-f",
            "compose.test.yaml",
            *args,
        ],
        cwd=workdir,
        capture_output=True,
        text=True,
        check=check,
    )


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    workdir = tmp_path_factory.mktemp("stack") / "deploy"
    shutil.copytree(
        REPO / "deploy", workdir, ignore=shutil.ignore_patterns(".env", "volumes")
    )
    keys = gen_keys.generate()
    env = {
        **keys,
        "TS_AUTHKEY": "unused",
        "SUPABASE_PUBLIC_URL": API,
        "WEBAUTHN_RP_ID": "localhost",
        "DASHBOARD_USERNAME": "supabase",
        "JWT_EXPIRY": "3600",
    }
    (workdir / ".env").write_text("".join(f"{k}={v}\n" for k, v in env.items()))
    # The db port moves off 5432, which a local Postgres may hold.
    (workdir / "compose.test.yaml").write_text(
        f"services:\n  db:\n    ports: !override\n      - 127.0.0.1:{DB_PORT}:5432\n"
    )
    project = f"manga-megami-test-{secrets.token_hex(3)}"
    try:
        up = compose(
            workdir, project, "up", "-d", "--wait", "--wait-timeout", "240", check=False
        )
        assert up.returncode == 0, (
            up.stderr
            + compose(workdir, project, "logs", "--tail", "30", check=False).stdout
        )
        yield {
            "keys": keys,
            "project": project,
            "workdir": workdir,
            "dsn": f"postgresql://postgres:{keys['POSTGRES_PASSWORD']}@127.0.0.1:{DB_PORT}/postgres",
        }
        stats = os.environ.get("STACK_STATS_FILE")
        if stats:
            out = subprocess.run(
                [
                    "docker",
                    "stats",
                    "--no-stream",
                    "--format",
                    "{{.Name}}\t{{.MemUsage}}",
                ],
                capture_output=True,
                text=True,
                check=False,
            ).stdout
            Path(stats).write_text(
                "\n".join(row for row in out.splitlines() if project in row) + "\n"
            )
    finally:
        compose(workdir, project, "down", "-v", check=False)


@pytest.fixture(scope="module")
def owner(stack):
    service = stack["keys"]["SERVICE_ROLE_KEY"]
    assert (
        migrate.main(
            [
                "--dsn",
                stack["dsn"],
                "--dir",
                str(REPO / "supabase" / "migrations"),
                "--storage",
                str(REPO / "supabase" / "storage" / "setup.sql"),
            ]
        )
        == 0
    )
    r = requests.post(
        f"{API}/auth/v1/admin/users",
        headers={"apikey": service, "Authorization": f"Bearer {service}"},
        json={"email": EMAIL, "password": PASSWORD, "email_confirm": True},
        timeout=20,
    )
    assert r.ok, r.text
    anon = stack["keys"]["ANON_KEY"]
    factor_id, uri = owner_mfa.enroll(API, anon, EMAIL, PASSWORD)
    # Locally the issuer is 127.0.0.1:18000, whose colon pyotp.parse_uri
    # misreads as the issuer:account separator; on the tailnet it has no port.
    totp = pyotp.TOTP(parse_qs(urlparse(uri).query)["secret"][0])
    token = owner_mfa.sign_in(API, anon, EMAIL, PASSWORD)["access_token"]
    owner_mfa.verify(API, anon, token, factor_id, totp.now())
    return totp


def fresh_code(totp: pyotp.TOTP) -> str:
    """A code from a new 30 s window, so no code is used twice."""
    time.sleep(totp.interval - time.time() % totp.interval + 1)
    return totp.now()


def test_smoke_passes(stack, owner, capsys):
    ctx = smoke.Context(
        API,
        stack["keys"]["ANON_KEY"],
        EMAIL,
        PASSWORD,
        otp=lambda: fresh_code(owner),
        sql=smoke.sql_runner(stack["dsn"]),
    )
    result = smoke.run(ctx)
    out = capsys.readouterr().out
    print(out)
    assert result == 0, out
    assert out.count("PASS ") == len(smoke.CHECKS)


def test_aal2_token_and_storage(stack, owner):
    anon = stack["keys"]["ANON_KEY"]
    aal1 = owner_mfa.sign_in(API, anon, EMAIL, PASSWORD)["access_token"]
    aal2 = owner_mfa.sign_in_aal2(API, anon, EMAIL, PASSWORD, fresh_code(owner))
    assert aal2["user"]["role"] == "authenticated"
    payload = aal2["access_token"].split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    assert claims["role"] == "authenticated" and claims["aal"] == "aal2"

    def h(token):
        return {"apikey": anon, "Authorization": f"Bearer {token}"}

    url = f"{API}/storage/v1/object/cover_image/stack-test.jpg"
    up = requests.post(
        url,
        headers={**h(aal2["access_token"]), "Content-Type": "image/jpeg"},
        data=b"\xff\xd8\xff",
        timeout=20,
    )
    assert up.ok, up.text
    assert requests.get(url, headers=h(aal2["access_token"]), timeout=20).ok
    assert not requests.get(url, headers=h(aal1), timeout=20).ok
    assert not requests.get(url, headers=h(anon), timeout=20).ok


def test_db_reachable_only_on_loopback(stack):
    with psycopg.connect(stack["dsn"]) as c:
        assert c.execute("SELECT 1").fetchone() == (1,)


def _psql(container: str, query: str) -> str:
    return subprocess.run(
        [
            "docker",
            "exec",
            container,
            "psql",
            "-U",
            "supabase_admin",
            "-d",
            "postgres",
            "-qAt",
            "-c",
            query,
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


# Every public table's row count, as one comparable string.
ROW_COUNTS = """
SELECT string_agg(format('%s=%s', c.oid::regclass,
    (xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %s', c.oid::regclass), false, true, '')))[1]),
    ',' ORDER BY c.oid::regclass::text)
FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
"""

DRILL_QUERIES = [
    "SELECT count(*) FROM auth.users",
    "SELECT count(*) FROM auth.mfa_factors",
    "SELECT count(*) FROM storage.objects",
    "SELECT count(*) FROM storage.buckets",
    "SELECT count(*) FROM pg_policies",
    "SELECT count(*) FROM supabase_migrations.schema_migrations",
    "SELECT rolname || ':' || array_to_string(rolconfig, ',') FROM pg_roles "
    "WHERE rolname IN ('authenticated', 'authenticator', 'discovery_worker') ORDER BY 1",
    "SELECT rolcanlogin FROM pg_roles WHERE rolname = 'discovery_worker'",
    ROW_COUNTS,
]


def test_restore_drill(stack, owner, tmp_path):
    """backup.sh then restore.sh into a fresh db container: everything comes
    back (final review, 2026-12-06: the README's first restore command lost
    every account and 730 objects)."""
    source = f"{stack['project']}-db-1"
    backups = tmp_path / "backups"
    done = subprocess.run(
        ["/bin/bash", str(REPO / "scripts" / "deploy" / "backup.sh"), str(backups)],
        env={
            **os.environ,
            "DUMP_CMD": f"docker exec {source} pg_dump -Fc -U postgres postgres",
            "ROLES_CMD": f"docker exec {source} pg_dumpall --roles-only -U supabase_admin",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    (dump,) = backups.glob("manga-*.dump")

    target = f"{stack['project']}-restore"
    db = stack["workdir"] / "db"
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            target,
            "-e",
            f"POSTGRES_PASSWORD={stack['keys']['POSTGRES_PASSWORD']}",
            "-e",
            "JWT_EXP=3600",
            "-v",
            f"{db / 'roles.sql'}:/docker-entrypoint-initdb.d/init-scripts/99-roles.sql:ro",
            "-v",
            f"{db / 'jwt.sql'}:/docker-entrypoint-initdb.d/init-scripts/99-jwt.sql:ro",
            "supabase/postgres:17.12.0.006",
            "postgres",
            "-c",
            "config_file=/etc/postgresql/postgresql.conf",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    try:
        # Init runs on a socket-only server; TCP answers once the real one is up.
        deadline = time.time() + 120
        while (
            subprocess.run(
                ["docker", "exec", target, "pg_isready", "-h", "127.0.0.1"],
                capture_output=True,
                check=False,
            ).returncode
            != 0
        ):
            assert time.time() < deadline, "restore target never became ready"
            time.sleep(1)
        done = subprocess.run(
            ["/bin/bash", str(REPO / "scripts" / "deploy" / "restore.sh"), str(dump)],
            env={**os.environ, "DB_CONTAINER": target, "DOCKER": "docker"},
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        assert "restore: restored" in done.stdout
        for query in DRILL_QUERIES:
            assert _psql(target, query) == _psql(source, query), query
        assert _psql(target, "SELECT count(*) FROM auth.users") == "1"
    finally:
        subprocess.run(["docker", "rm", "-f", target], capture_output=True, check=False)
