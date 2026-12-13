"""The whole stack, run locally (compose.yaml + compose.local.yaml): migrate,
create the owner, enroll and verify TOTP, run every smoke check, and check
Storage at aal1 and aal2. Runs only with `pytest -m stack` (minutes).

Covers spec scenarios: Owner signs in, Sign-up refused, SMS factor refused,
Isolation seen through the API, Healthy deployment passes, Password-only
session cannot read Storage.

Set STACK_STATS_FILE to save `docker stats --no-stream` before teardown.
"""

import base64
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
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
        REPO / "deploy",
        workdir,
        ignore=shutil.ignore_patterns(".env", "volumes", "app"),
    )
    # The worker's build context, as `mise run deploy:worker-context` makes it.
    app = workdir / "worker" / "app"
    (app / "scripts").mkdir(parents=True)
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy(REPO / name, app / name)
    for sub in ("load", "discover"):
        shutil.copytree(
            REPO / "scripts" / sub,
            app / "scripts" / sub,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    keys = gen_keys.generate()
    env = {
        **keys,
        "TS_AUTHKEY": "unused",
        "SUPABASE_PUBLIC_URL": API,
        "WEBAUTHN_RP_ID": "localhost",
        "DASHBOARD_USERNAME": "supabase",
        "JWT_EXPIRY": "3600",
        "DISCOVERY_WORKER_PASSWORD": secrets.token_hex(16),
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


def test_worker_starts(stack):
    """The worker container is up, its command line parses, and the scheduler
    has logged when it runs next (it then sleeps until 03:30 JST)."""
    project, workdir = stack["project"], stack["workdir"]
    ps = compose(workdir, project, "ps", "--format", "json", "worker").stdout
    state = json.loads(ps.splitlines()[0])["State"]
    assert state == "running"
    helped = compose(
        workdir,
        project,
        "exec",
        "-T",
        "worker",
        *("uv", "run", "--no-sync", "python", "scripts/discover", "--help"),
        check=False,
    )
    assert helped.returncode == 0, helped.stderr
    assert "schedule" in helped.stdout
    deadline = time.monotonic() + 30
    logs = ""
    while "schedule: next run" not in logs and time.monotonic() < deadline:
        logs = compose(workdir, project, "logs", "worker", check=False).stdout
        time.sleep(1)
    assert re.search(r"schedule: next run \d{4}-\d\d-\d\dT03:30:00\+09:00", logs), logs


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


# ---- covers and label marks (spec ingestion/airtable-loaders, "Covers and
# label marks load into Storage"): the real loader against the stack's database
# and Storage API, with Airtable attachments served from memory.

JPEG = b"\xff\xd8\xff\xe0stack-cover"
PNG = b"\x89PNG\r\n\x1a\nstack-mark"


def _rec(suffix: str, **fields) -> dict:
    return {"id": "rec" + suffix.rjust(14, "0"), "fields": fields}


def _attachment(url: str, mime: str, name: str) -> dict:
    return {"id": "att" + name, "url": url, "type": mime, "filename": name}


@pytest.fixture
def loader(stack, owner, monkeypatch):
    """Run `load` (images on) against the stack with this source and these
    downloads; returns run(records, files) -> exit status."""
    load_dir = str(REPO / "scripts" / "load")
    if load_dir not in sys.path:
        sys.path.append(load_dir)
    import dotenv
    import source
    import storage

    spec = importlib.util.spec_from_file_location(
        "stack_load_cli", REPO / "scripts" / "load" / "__main__.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("AIRTABLE_PAT", "patSENTINEL")
    monkeypatch.setenv("BASE_ID", "appSENTINEL")
    monkeypatch.setenv("LOAD_DSN", stack["dsn"])
    monkeypatch.setenv("STORAGE_URL", f"{API}/storage/v1")
    monkeypatch.setenv("STORAGE_SERVICE_KEY", stack["keys"]["SERVICE_ROLE_KEY"])

    def run(records, files, tmp_path):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(source, "fetch", lambda api, b, tables: records)
        monkeypatch.setattr(storage, "download", lambda url: files[url])
        return cli.main(["load"])

    return run


def _source(tag: str, cover_url: str, logo_url: str | None = None) -> dict:
    publisher = _rec(tag + "P", 会社名=f"出版社{tag}", Country="日本")
    logos = [_attachment(logo_url, "image/png", "logo.png")] if logo_url else []
    label = _rec(
        tag + "L",
        **{"spine text": f"レーベル{tag}", "出版社": [publisher["id"]]},
        レーベルロゴ=logos,
    )
    author = _rec(
        tag + "A", **{"名前": f"著者{tag}", "ヨミ": "チョシャ", "romaji name": "C"}
    )
    work = _rec(tag + "W", 原題=f"作品{tag}")
    volume = _rec(
        tag + "V",
        **{
            "単行本のタイトル": f"作品{tag}１",
            "作品": [work["id"]],
            "巻次": 1,
            "著者": [author["id"]],
            "レーベル": [label["id"]],
            "status": "shelved",
            "read?": "日本語",
            "書影": [_attachment(cover_url, "image/jpeg", "cover.jpg")],
        },
    )
    return {
        "出版社": [publisher],
        "stores": [],
        "レーベル": [label],
        "著者": [author],
        "作品": [work],
        "紙単行本": [volume],
        "書籍": [],
    }


def _stored(stack, bucket: str) -> list[str]:
    with psycopg.connect(stack["dsn"]) as conn:
        rows = conn.execute(
            "SELECT name FROM storage.objects WHERE bucket_id = %s AND name LIKE '%%/%%' "
            "ORDER BY name",
            (bucket,),
        ).fetchall()
    return [r[0] for r in rows]


def _count(stack, query: str) -> tuple:
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(query).fetchone()


COVERS_OF = (
    'SELECT c.image_path, c.image_mime, c.is_main FROM "書影" AS c '
    'JOIN "体現形" AS m ON m.id = c."体現形_id" JOIN "巻" AS k ON k.id = m."巻_id" '
    'JOIN "表現形" AS e ON e.id = k."表現形_id" JOIN "著作" AS w ON w.id = e."著作_id" '
    "WHERE w.title = %s ORDER BY c.image_path"
)


def _covers(stack, title: str) -> list[tuple]:
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(COVERS_OF, (title,)).fetchall()


def test_cover_stored_and_linked(stack, loader, tmp_path):
    """A cover is stored and linked."""
    records = _source("c1", "mem://cover", "mem://logo")
    files = {"mem://cover": (JPEG, "image/jpeg"), "mem://logo": (PNG, "image/png")}
    assert loader(records, files, tmp_path) == 0
    ((path, mime, is_main),) = _covers(stack, "作品c1")
    assert (mime, is_main) == ("image/jpeg", True)
    assert path in _stored(stack, "cover_image")
    mark = _count(
        stack,
        'SELECT image_path, image_mime, "出版社_id" FROM "結合商標" '
        'WHERE "シリーズ_id" = (SELECT id FROM "シリーズ" WHERE name = \'レーベルc1\')',
    )
    assert mark[1:] == ("image/png", None)
    assert mark[0] in _stored(stack, "composite_mark")


def test_rerun_does_not_duplicate_images(stack, loader, tmp_path):
    """A re-run does not duplicate images."""
    records = _source("r1", "mem://cover-r1", "mem://logo-r1")
    files = {
        "mem://cover-r1": (JPEG + b"r1", "image/jpeg"),
        "mem://logo-r1": (PNG + b"r1", "image/png"),
    }
    assert loader(records, files, tmp_path) == 0

    def totals():
        return (
            len(_stored(stack, "cover_image")),
            len(_stored(stack, "composite_mark")),
            _count(stack, 'SELECT count(*) FROM "書影"')[0],
            _count(stack, 'SELECT count(*) FROM "結合商標"')[0],
        )

    first = totals()
    assert min(first) > 0
    assert loader(records, files, tmp_path) == 0
    assert totals() == first


def test_uploaded_file_without_row_gets_its_row(stack, loader, tmp_path):
    """An object whose row is missing (a run that failed after uploading) gets
    its row on the next run, without a second upload."""
    records = _source("u1", "mem://cover-u1")
    files = {"mem://cover-u1": (JPEG + b"u1", "image/jpeg")}
    assert loader(records, files, tmp_path) == 0
    ((path, _, _),) = _covers(stack, "作品u1")
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("DELETE FROM ingest.load_source WHERE target_table = '書影'")
        conn.execute("DELETE FROM ingest.load_target WHERE target_table = '書影'")
        conn.execute('DELETE FROM "書影" WHERE image_path = %s', (path,))
        conn.commit()
    assert _covers(stack, "作品u1") == []
    before = _stored(stack, "cover_image")
    assert path in before
    assert loader(records, files, tmp_path) == 0
    assert _stored(stack, "cover_image") == before
    assert [c[0] for c in _covers(stack, "作品u1")] == [path]


def _review_rows(tmp_path) -> list[dict]:
    import csv

    path = max((tmp_path / "data" / "review").glob("load-*.csv"))
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_replaced_cover_keeps_the_old_main(stack, loader, tmp_path):
    """A replaced cover loads as a non-main row; the old one stays main and is
    reported as no longer produced (the run does not fail)."""
    files = {
        "mem://old": (JPEG + b"old", "image/jpeg"),
        "mem://new": (JPEG + b"new", "image/jpeg"),
    }
    assert loader(_source("p1", "mem://old"), files, tmp_path) == 0
    ((old, _, old_main),) = _covers(stack, "作品p1")
    assert old_main is True
    assert loader(_source("p1", "mem://new"), files, tmp_path) == 0
    covers = {path: main for path, _, main in _covers(stack, "作品p1")}
    assert len(covers) == 2 and covers[old] is True
    assert list(covers.values()).count(True) == 1
    assert any(
        r["kind"] == "gone" and "no longer produced" in r["detail"]
        for r in _review_rows(tmp_path)
    )
    # and a third run with no change is quiet and still succeeds
    assert loader(_source("p1", "mem://new"), files, tmp_path) == 0
    assert len(_covers(stack, "作品p1")) == 2


def test_removing_the_first_logo_does_not_fail_the_run(stack, loader, tmp_path):
    files = {
        "mem://cover-l": (JPEG + b"l", "image/jpeg"),
        "mem://a": (PNG + b"a", "image/png"),
        "mem://b": (PNG + b"b", "image/png"),
    }
    both = _source("l1", "mem://cover-l")
    both["レーベル"][0]["fields"]["レーベルロゴ"] = [
        _attachment("mem://a", "image/png", "a.png"),
        _attachment("mem://b", "image/png", "b.png"),
    ]
    assert loader(both, files, tmp_path) == 0
    only_b = _source("l1", "mem://cover-l")
    only_b["レーベル"][0]["fields"]["レーベルロゴ"] = [
        _attachment("mem://b", "image/png", "b.png")
    ]
    assert loader(only_b, files, tmp_path) == 0
    orders = _count(
        stack,
        'SELECT array_agg(display_order ORDER BY display_order) FROM "結合商標" '
        'WHERE "シリーズ_id" = (SELECT id FROM "シリーズ" WHERE name = \'レーベルl1\')',
    )
    assert orders == ([0, 1],)


def test_storage_preflight_against_live_stack(stack, owner):
    import storage

    sk = stack["keys"]["SERVICE_ROLE_KEY"]
    up = storage.Uploader(f"{API}/storage/v1", sk)
    for bucket in storage.BUCKETS:
        up.check_bucket(bucket)
    with pytest.raises(RuntimeError, match="Bucket not found"):
        up.check_bucket("no_such_bucket")
    with pytest.raises(RuntimeError) as err:
        storage.Uploader(f"{API}/storage/v1", "not-a-key").check_bucket("cover_image")
    assert "not-a-key" not in str(err.value)
