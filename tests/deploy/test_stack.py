"""The whole stack, run locally (compose.yaml + compose.local.yaml): migrate,
create the owner, enroll and verify TOTP, run every smoke check, and check
Storage at aal1 and aal2. Runs only with `pytest -m stack` (minutes).

Covers spec scenarios: Owner signs in, Sign-up refused, SMS factor refused,
Isolation seen through the API, Healthy deployment passes, Password-only
session cannot read Storage; and the triage page's scenarios (spec
client/triage-page) in WebKit, which needs `uv run playwright install webkit`
once (about 100 MB).

Set STACK_STATS_FILE to save `docker stats --no-stream` before teardown.
"""

import base64
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta
from urllib.parse import unquote, urlparse

import owner_mfa
import psycopg
import pytest
import requests
import smoke
from playwright.sync_api import expect
from psycopg import sql

from tests.colour import ON_PASTEL, PRIMARY, SCHEMES, THEME, contrast, rgb, style
from tests.deploy.conftest import (
    API,
    EMAIL,
    PASSWORD,
    REPO,
    compose,
    docker_available,
    expect_amazon_mark,
    fresh_code,
)

from tests.deploy.make_cover_fixtures import COVER as FIXTURE_COVER
from tests.deploy.make_cover_fixtures import PLACEHOLDER as FIXTURE_PLACEHOLDER

pytestmark = [
    pytest.mark.stack,
    pytest.mark.skipif(not docker_available(), reason="Docker is not available"),
]


def test_smoke_passes(stack, owner, capsys):
    ctx = smoke.Context(
        API,
        stack["keys"]["ANON_KEY"],
        EMAIL,
        PASSWORD,
        otp=lambda: fresh_code(owner),
        sql=smoke.sql_runner(stack["dsn"]),
    )
    # The local stack has no Tailscale sidecar to serve the pages, and the page
    # tests cover them; deploy:smoke checks the served paths on euterpe.
    skip = frozenset({"triage page served", "shop app served"})
    result = smoke.run(ctx, skip=skip)
    out = capsys.readouterr().out
    print(out)
    assert result == 0, out
    assert out.count("PASS ") == len(smoke.CHECKS) - len(skip)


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


# Run by the worker container's Python, as discovery_worker (its own DISCOVER_DSN),
# on stdin. Everything is rolled back.
WORKER_WRITES_NDL_RECORDS = """
import os
import psycopg

with psycopg.connect(os.environ["DISCOVER_DSN"]) as conn:
    (run_id,) = conn.execute(
        "INSERT INTO ndl_run (client, started_at, options) "
        "VALUES ('discover', now(), '{}') RETURNING id"
    ).fetchone()
    wrote = [
        conn.execute(
            "INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, "
            "requests, ended_by) VALUES (%s, now(), now(), now(), 0, 'done')",
            (run_id,),
        ).rowcount
    ]
    wrote.append(
        conn.execute(
            "INSERT INTO ndl_run_end (run_id, ended_at, how) "
            "VALUES (%s, now(), 'finished')",
            (run_id,),
        ).rowcount
    )
    wrote.append(
        conn.execute(
            "UPDATE ndl_pause SET refusals_in_a_row = 0 WHERE service = 'ndl'"
        ).rowcount
    )
    (own,) = conn.execute(
        "SELECT count(*) FROM ndl_run WHERE id = %s", (run_id,)
    ).fetchone()
    conn.rollback()
print("ok", *wrote, own)
"""


def test_worker_writes_ndl_records(stack):
    """The worker's role can write what its runs record at the NDL lock: a run,
    a turn, a run end and the pause row, and read its own run back (design D9).
    It needs the role's password, so it runs only when the daily run is not
    near (as test_worker_settles_title_only_add does)."""
    workdir, project = stack["workdir"], stack["project"]
    logs = compose(workdir, project, "logs", "worker", check=False).stdout
    too_close = _daily_run_too_close(logs, datetime.now().astimezone())
    if too_close:
        pytest.skip(too_close)
    with psycopg.connect(stack["dsn"]) as conn:
        # With a password the worker's 60 s add tick can log in: settle any
        # queued ISBN add (a failed teardown) so it has nothing to send to NDL.
        conn.execute(
            "SELECT keep_add(shop_add_id, 'ambiguous', 'stack test: settled before "
            "the worker test') FROM shop_add_state "
            "WHERE isbn IS NOT NULL AND state = 'queued'"
        )
        conn.execute(PUSH_MARKS)
        assert conn.execute(ISBN_ADDS_DUE).fetchone() == (0,)
    try:
        with psycopg.connect(stack["dsn"], autocommit=True) as conn:
            conn.execute(
                sql.SQL("ALTER ROLE discovery_worker PASSWORD {}").format(
                    sql.Literal(stack["worker_password"])
                )
            )
        ran = compose(
            workdir,
            project,
            "exec",
            "-T",
            "worker",
            *("uv", "run", "--no-sync", "python", "-"),
            check=False,
            input=WORKER_WRITES_NDL_RECORDS,
            timeout=120,
        )
    finally:
        with psycopg.connect(stack["dsn"], autocommit=True) as conn:
            conn.execute("ALTER ROLE discovery_worker PASSWORD NULL")
    # One row each: the turn, the run end, the pause update, then the run read back.
    assert ran.stdout.strip() == "ok 1 1 1 1", ran.stderr


# What the worker would send to NDL: adds queued with an ISBN, or kept
# not_found and due for a retry (scripts/discover/adds.py _DUE, any age), and
# 体現形 awaiting NDL whose lookup is due (adds._DUE_MARKS).
ISBN_ADDS_DUE = """
SELECT (SELECT count(*) FROM shop_add_state
        WHERE isbn IS NOT NULL
          AND (state = 'queued' OR (state = 'kept' AND reason = 'not_found')))
     + (SELECT count(*) FROM release_awaiting_ndl WHERE next_lookup_at <= now())
"""

# A mark left by another stack test (make from the book) would be looked up at
# NDL once the role has its password: push it out of reach first.
PUSH_MARKS = (
    "UPDATE release_awaiting_ndl SET next_lookup_at = now() + interval '30 days' "
    "WHERE next_lookup_at <= now()"
)


def _daily_run_too_close(logs: str, now: datetime) -> str | None:
    """Why the role must not get its password now, or None. Reads the worker's
    own timer, the last `schedule: next run <iso>` it logged (schedule.loop
    logs it at start and after each run): a missing timer, a past one (a run
    missed while the VM slept fires on wake) or one under 10 minutes away."""
    found = re.findall(r"schedule: next run (\S+)", logs)
    if not found:
        return "the worker has not logged its next run"
    due = datetime.fromisoformat(found[-1])
    if due - now < timedelta(minutes=10):
        return f"the worker's daily run is due at {due.isoformat()}"
    return None


def test_worker_settles_title_only_add(stack, owner):
    """The real worker, its role and its 60 s tick keep a title-only add as
    title_only, with no NDL request (design D7 step 1). The role gets the
    .env's password only for this test: elsewhere the worker cannot log in, so
    no tick and no daily run can reach NDL."""
    now = datetime.now().astimezone()
    # The guard reads the last timer line; a past one is too close.
    tomorrow = f"schedule: next run {(now + timedelta(days=1)).isoformat()}"
    missed = f"schedule: next run {(now - timedelta(minutes=1)).isoformat()}"
    assert _daily_run_too_close(f"{tomorrow}\n", now) is None
    assert _daily_run_too_close(f"{tomorrow}\n{missed}\n", now) is not None
    # The daily run would query NDL once the role can log in.
    deadline = time.monotonic() + 30
    while True:
        logs = compose(
            stack["workdir"], stack["project"], "logs", "worker", check=False
        ).stdout
        if "schedule: next run" in logs or time.monotonic() > deadline:
            break
        time.sleep(1)
    too_close = _daily_run_too_close(logs, datetime.now().astimezone())
    if too_close:
        pytest.skip(too_close)
    title = "試験ワーカー題名のみ"
    with psycopg.connect(stack["dsn"]) as conn:
        # The shop tests clear their adds; settle any left (a failed teardown)
        # so the worker has nothing to look up.
        conn.execute(
            "SELECT keep_add(shop_add_id, 'ambiguous', 'stack test: settled before "
            "the worker test') FROM shop_add_state "
            "WHERE isbn IS NOT NULL AND state = 'queued'"
        )
        conn.execute(PUSH_MARKS)
        assert conn.execute(ISBN_ADDS_DUE).fetchone() == (0,)
        (add_id,) = conn.execute(
            "INSERT INTO shop_add (op_id, title) VALUES (gen_random_uuid(), %s) "
            "RETURNING id",
            (title,),
        ).fetchone()
    try:
        with psycopg.connect(stack["dsn"], autocommit=True) as conn:
            conn.execute(
                sql.SQL("ALTER ROLE discovery_worker PASSWORD {}").format(
                    sql.Literal(stack["worker_password"])
                )
            )
        deadline = time.monotonic() + 90
        while True:
            with psycopg.connect(stack["dsn"]) as conn:
                row = conn.execute(
                    "SELECT state, reason::text FROM shop_add_state "
                    "WHERE shop_add_id = %s",
                    (add_id,),
                ).fetchone()
            if row[0] != "queued" or time.monotonic() > deadline:
                break
            time.sleep(2)
        assert row == ("kept", "title_only")
        logs = compose(
            stack["workdir"], stack["project"], "logs", "worker", check=False
        ).stdout
        # Each pass's summary (adds.process) counts title-only adds and nothing
        # else: no add was looked up. Ticks before the password was set log
        # "adds: failed (OperationalError)", which is not a summary.
        summaries = re.findall(r"adds: (\d+ \w+(?:, \d+ \w+)*)$", logs, re.M)
        assert summaries, logs
        assert all(re.fullmatch(r"\d+ title_only", s) for s in summaries), summaries
    finally:
        with psycopg.connect(stack["dsn"], autocommit=True) as conn:
            conn.execute("ALTER ROLE discovery_worker PASSWORD NULL")
            # Whatever the outcome, so a failed assertion above is the one shown.
            for child in (
                "shop_add_kept_publisher",
                "shop_add_kept",
                "shop_add_added",
                "shop_add_purchase",
                "shop_add_withdrawn",
                "shop_add_publisher_choice",
                "shop_add_found",
            ):
                conn.execute(
                    sql.SQL("DELETE FROM {} WHERE shop_add_id = %s").format(
                        sql.Identifier(child)
                    ),
                    (add_id,),
                )
            conn.execute("DELETE FROM shop_add WHERE id = %s", (add_id,))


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


def _drill_isbn(stem: str) -> str:
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(stem))
    return stem + str((10 - total % 10) % 10)


def _drill_rows(dsn: str) -> dict[str, int]:
    """Two 体現形 with a copy each, as the stack's empty database lacks them
    (empty origin counts would be 0 = 0 and the drill could not fail, D3): one
    with a non-manual origin, one with an Airtable side row. Returns the ids to
    delete again, by name."""
    ids: dict[str, int] = {}
    with psycopg.connect(dsn) as c:
        ids["publisher"] = c.execute(
            "INSERT INTO 出版社 (native_name, english_name) VALUES ('ドリル社', 'Drill')"
            " RETURNING id"
        ).fetchone()[0]
        ids["work"] = c.execute(
            "INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES ('ドリル', 'ドリル')"
            " RETURNING id"
        ).fetchone()[0]
        ids["expression"] = c.execute(
            "INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント)"
            " VALUES (%s, 'ja', true, 'ドリル. ja') RETURNING id",
            (ids["work"],),
        ).fetchone()[0]
        c.execute(
            "INSERT INTO edition_run (表現形_id, edition_type) VALUES (%s, '単行本')",
            (ids["expression"],),
        )
        for n, source in ((1, "discovery"), (2, "airtable_load")):
            volume = c.execute(
                "INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (%s, '単行本', %s)"
                " RETURNING id",
                (ids["expression"], str(n)),
            ).fetchone()[0]
            release = c.execute(
                "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 版表示, 出版社_id)"
                " VALUES (%s, '冊子', %s, '通常版', %s) RETURNING id",
                (volume, _drill_isbn(f"97840400010{n}"), ids["publisher"]),
            ).fetchone()[0]
            copy = c.execute(
                "INSERT INTO 個別資料 (体現形_id, copy_number, status)"
                " VALUES (%s, 1, 'pending') RETURNING id",
                (release,),
            ).fetchone()[0]
            ids[f"release{n}"], ids[f"copy{n}"] = release, copy
            c.execute(
                "INSERT INTO release_origin (体現形_id, source, originated_at)"
                " VALUES (%s, %s, now())",
                (release, source),
            )
            c.execute(
                "INSERT INTO item_origin (個別資料_id, source, originated_at)"
                " VALUES (%s, %s, now())",
                (copy, source),
            )
        record = "recDRILL00000000A"
        c.execute(
            "INSERT INTO release_origin_airtable (体現形_id, source_table, airtable_record)"
            " VALUES (%s, '紙単行本', %s)",
            (ids["release2"], record),
        )
        c.execute(
            "INSERT INTO item_origin_airtable (個別資料_id, source_table, airtable_record)"
            " VALUES (%s, '紙単行本', %s)",
            (ids["copy2"], record),
        )
    return ids


def _drill_remove(dsn: str, ids: dict[str, int]) -> None:
    releases, copies = [ids["release1"], ids["release2"]], [ids["copy1"], ids["copy2"]]
    with psycopg.connect(dsn) as c:
        c.execute(
            "DELETE FROM item_origin_airtable WHERE 個別資料_id = ANY(%s)", (copies,)
        )
        c.execute(
            "DELETE FROM release_origin_airtable WHERE 体現形_id = ANY(%s)", (releases,)
        )
        c.execute("DELETE FROM item_origin WHERE 個別資料_id = ANY(%s)", (copies,))
        c.execute("DELETE FROM 個別資料 WHERE id = ANY(%s)", (copies,))
        c.execute("DELETE FROM release_origin WHERE 体現形_id = ANY(%s)", (releases,))
        c.execute("DELETE FROM 体現形 WHERE id = ANY(%s)", (releases,))
        c.execute("DELETE FROM 巻 WHERE 表現形_id = %s", (ids["expression"],))
        c.execute("DELETE FROM edition_run WHERE 表現形_id = %s", (ids["expression"],))
        c.execute("DELETE FROM 表現形 WHERE id = %s", (ids["expression"],))
        c.execute("DELETE FROM 著作 WHERE id = %s", (ids["work"],))
        c.execute("DELETE FROM 出版社 WHERE id = %s", (ids["publisher"],))


ORIGINS = (
    "SELECT string_agg(format('%s:%s:%s', t, source, n), ',' ORDER BY t, source) FROM ("
    " SELECT 'release' AS t, source::text, count(*) AS n FROM release_origin GROUP BY source"
    " UNION ALL SELECT 'item', source::text, count(*) FROM item_origin GROUP BY source) AS x"
)
SIDE_ROWS = (
    "SELECT (SELECT count(*) FROM release_origin_airtable) || '/'"
    " || (SELECT count(*) FROM item_origin_airtable)"
)
MANUAL = (
    "SELECT coalesce(string_agg(format('%s:%s', t, id), ',' ORDER BY t, id), '') FROM ("
    " SELECT 'release' AS t, 体現形_id AS id FROM release_origin WHERE source = 'manual'"
    " UNION ALL SELECT 'item', 個別資料_id FROM item_origin WHERE source = 'manual') AS x"
)


def test_restore_drill(stack, owner, tmp_path):
    """backup.sh then restore.sh into a fresh db container: everything comes
    back (final review, 2026-12-06: the README's first restore command lost
    every account and 730 objects)."""
    source = f"{stack['project']}-db-1"
    backups = tmp_path / "backups"
    drill = _drill_rows(stack["dsn"])
    try:
        _restore_drill(stack, source, backups)
    finally:
        _drill_remove(stack["dsn"], drill)


def _restore_drill(stack, source, backups):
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
    origins, side, manual = (_psql(source, q) for q in (ORIGINS, SIDE_ROWS, MANUAL))
    # the drill's own rows make these non-zero, so equal counts mean something
    assert "release:airtable_load:1" in origins and "item:discovery:1" in origins
    assert side == "1/1"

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
        # "A nightly backup restored": the origins came back as they were, and
        # the restore wrote no manual one (check_origin did not fire)
        assert _psql(target, ORIGINS) == origins
        assert _psql(target, SIDE_ROWS) == side
        assert _psql(target, MANUAL) == manual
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
        "サークル": [],
        "紙単行本": [volume],
        "書籍": [],
        "同人誌": [],
        "雑誌": [],
        "号": [],
        "購入": [],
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


# ---- the triage page (spec client/triage-page; design D7): the page from
# app/triage/ in WebKit, against the stack's API. Its own origin is the API's,
# as on euterpe, so /triage/** is served from the files and everything else
# reaches Kong. Candidates are inserted as postgres, as discovery would.

APP = (REPO / "app" / "triage").resolve()
# The page imports ../shop/cover.js, which imports ./isbn.js (pwa-amazon-covers
# D1); both folders are deployed together, so the context serves just these.
SHOP_SHARED = {"cover.js", "isbn.js"}
SHOP = (REPO / "app" / "shop").resolve()
TRIAGE = f"{API}/triage/"
TRIAGE_TITLE = "トリアージ試験"
MIME = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}


def _isbn13(stem: str) -> str:
    """A valid ISBN-13 from its first 12 digits."""
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(stem))
    return stem + str(-total % 10)


def _add_candidate(stack, volume: str, isbn: str, age: str = "0 seconds") -> int:
    """A discovered volume (表現形 → 巻 → 体現形 → pending 個別資料, created `age`
    ago) whose ISBN is seen; returns the 個別資料 id."""
    with psycopg.connect(stack["dsn"]) as conn:
        publisher = (
            conn.execute(
                "INSERT INTO 出版社 (native_name, english_name) VALUES ('試験社', 'Shiken') "
                "ON CONFLICT DO NOTHING RETURNING id"
            ).fetchone()
            or conn.execute(
                "SELECT id FROM 出版社 WHERE native_name = '試験社'"
            ).fetchone()
        )
        work = conn.execute(
            "SELECT h.id FROM 表現形 AS h JOIN 著作 AS w ON w.id = h.著作_id "
            "WHERE w.title = %s",
            (TRIAGE_TITLE,),
        ).fetchone()
        if work is None:
            (work_id,) = conn.execute(
                "INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES (%s, %s) "
                "RETURNING id",
                (TRIAGE_TITLE, TRIAGE_TITLE),
            ).fetchone()
            work = conn.execute(
                "INSERT INTO 表現形 (著作_id, language, is_original, "
                "典拠形アクセス・ポイント) VALUES (%s, 'ja', true, %s) RETURNING id",
                (work_id, f"{TRIAGE_TITLE}. ja"),
            ).fetchone()
            conn.execute(
                "INSERT INTO edition_run (表現形_id, edition_type) VALUES (%s, '単行本')",
                work,
            )
        (volume_id,) = conn.execute(
            "INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (%s, '単行本', %s) "
            "RETURNING id",
            (work[0], volume),
        ).fetchone()
        (manifestation,) = conn.execute(
            "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示) "
            "VALUES (%s, '冊子', %s, %s, '通常版') RETURNING id",
            (volume_id, isbn, publisher[0]),
        ).fetchone()
        conn.execute(
            "INSERT INTO seen_identifier (source_kind, identifier) "
            "VALUES ('ndl_search', %s) ON CONFLICT DO NOTHING",
            (isbn,),
        )
        (copy_id,) = conn.execute(
            "INSERT INTO 個別資料 (体現形_id, status, created_at) "
            "VALUES (%s, 'pending', now() - %s::interval) RETURNING id",
            (manifestation, age),
        ).fetchone()
    return copy_id


def _clear_candidates(stack) -> None:
    """Delete every copy the triage tests made, so each starts from none."""
    copies = (
        "SELECT c.id FROM 個別資料 AS c JOIN 体現形 AS t ON t.id = c.体現形_id "
        "JOIN 巻 AS k ON k.id = t.巻_id JOIN 表現形 AS h ON h.id = k.表現形_id "
        "JOIN 著作 AS w ON w.id = h.著作_id WHERE w.title = %s"
    )
    with psycopg.connect(stack["dsn"]) as conn:
        # Each copy's origin first (design D22).
        conn.execute(
            f"DELETE FROM item_origin WHERE 個別資料_id IN ({copies})", (TRIAGE_TITLE,)
        )
        conn.execute(f"DELETE FROM 個別資料 WHERE id IN ({copies})", (TRIAGE_TITLE,))


def _copy_status(stack, copy_id: int) -> str | None:
    with psycopg.connect(stack["dsn"]) as conn:
        row = conn.execute(
            "SELECT status::text FROM 個別資料 WHERE id = %s", (copy_id,)
        ).fetchone()
    return row[0] if row else None


def _triage_context(webkit, stack):
    """A browser context that serves app/triage/ at /triage/, with config.js
    holding the stack's anon key (design D2)."""
    config = f'export const anonKey = "{stack["keys"]["ANON_KEY"]}";\n'

    def serve(route):
        name = urlparse(route.request.url).path.removeprefix("/triage/")
        name = name or "index.html"
        if name == "config.js":
            route.fulfill(body=config, content_type=MIME[".js"])
            return
        path = (APP / name).resolve()
        if not path.is_file() or not path.is_relative_to(APP):
            route.fulfill(status=404, body="not found")
            return
        route.fulfill(
            body=path.read_bytes(),
            content_type=MIME.get(path.suffix, "application/octet-stream"),
        )

    def serve_shared(route):
        name = urlparse(route.request.url).path.removeprefix("/shop/")
        if name not in SHOP_SHARED:
            route.fulfill(status=404, body="not found")
            return
        route.fulfill(body=(SHOP / name).read_bytes(), content_type=MIME[".js"])

    context = webkit.new_context()
    context.route(f"{API}/triage/**", serve)
    context.route(f"{API}/shop/**", serve_shared)
    return context


def _password(page) -> None:
    page.fill("#signin input[name=email]", EMAIL)
    page.fill("#signin input[name=password]", PASSWORD)
    page.click("#signin button[type=submit]")
    expect(page.locator("#otp")).to_be_visible()


def _loaded(page) -> None:
    """Wait until the list view has loaded (#list itself has no size when
    empty, so Playwright never sees it as visible)."""
    expect(page.locator("#count")).to_have_text(re.compile(r"^\(\d+\)$"))


def _cards(page):
    return page.locator("#list article.candidate")


def _no_cards_once_settled(page, view: str) -> None:
    """Assert that no card exists, but only after the page has settled on
    `view` (a form's id) with its requests finished: before that, zero cards
    just means nothing has loaded yet."""
    expect(page.locator(view)).to_be_visible()
    expect(page.locator("#message")).to_be_hidden()
    page.wait_for_load_state("networkidle")
    expect(_cards(page)).to_have_count(0)


@pytest.fixture
def triage_page(stack, owner, webkit):
    """The page in a fresh, signed-out context."""
    _clear_candidates(stack)
    context = _triage_context(webkit, stack)
    page = context.new_page()
    page.goto(TRIAGE)
    expect(page.locator("#signin")).to_be_visible()
    yield page
    context.close()
    _clear_candidates(stack)


@pytest.fixture(scope="module")
def aal2_context(stack, owner, webkit):
    """One context signed in with the password and a TOTP code, shared by the
    tests that need aal2, so each does not wait for a new 30 s window."""
    context = _triage_context(webkit, stack)
    page = context.new_page()
    page.goto(TRIAGE)
    _password(page)
    page.fill("#otp input[name=code]", fresh_code(owner))
    page.click("#otp button[type=submit]")
    _loaded(page)
    page.close()
    yield context
    context.close()


@pytest.fixture
def signed_in(stack, aal2_context):
    """A new page in the aal2 context, with no candidates yet."""
    _clear_candidates(stack)
    page = aal2_context.new_page()
    page.goto(TRIAGE)
    _loaded(page)
    yield page
    page.close()
    _clear_candidates(stack)


def _listed(stack, page, volume: str, isbn: str) -> tuple[int, object]:
    """Insert a candidate, reload, and return its id and card."""
    copy_id = _add_candidate(stack, volume, isbn)
    page.reload()
    card = page.locator(f'article.candidate[data-copy-id="{copy_id}"]')
    expect(card).to_be_visible()
    return copy_id, card


def test_triage_password_alone_shows_nothing(stack, triage_page):
    _add_candidate(stack, "1", _isbn13("978400000001"))
    _password(triage_page)
    _no_cards_once_settled(triage_page, "#otp")


def test_triage_aal1_session_asks_for_code(stack, triage_page):
    _add_candidate(stack, "2", _isbn13("978400000002"))
    _password(triage_page)
    triage_page.reload()
    _no_cards_once_settled(triage_page, "#otp")
    expect(triage_page.locator("#signin")).to_be_hidden()


OFFLINE_JA = "オフラインです。接続したら ⟳ で読み込み直します"


def test_triage_empty_list_says_so(stack, signed_in):
    """The list answers with no rows: other tests (and the worker) may leave
    pending copies in the module's database, so the reply is the fixture."""
    signed_in.route(
        lambda url: urlparse(url).path.endswith("/rest/v1/discovery_candidates"),
        lambda route: route.fulfill(
            status=200, content_type="application/json", body="[]"
        ),
    )
    signed_in.reload()
    _loaded(signed_in)
    expect(_cards(signed_in)).to_have_count(0)
    expect(signed_in.locator("#empty")).to_be_visible()
    expect(signed_in.locator("#empty")).to_have_text("候補はありません")


def test_triage_lists_candidates_at_aal2(stack, signed_in):
    older = _isbn13("978400000003")
    newer = _isbn13("978400000004")
    old_id = _add_candidate(stack, "3", older, "1 hour")
    new_id = _add_candidate(stack, "4", newer)
    signed_in.reload()
    _loaded(signed_in)
    expect(signed_in.locator("#empty")).to_be_hidden()
    # Other pending copies may exist: look only at this test's own cards, and
    # check their order within the whole list.
    ids = signed_in.eval_on_selector_all(
        "article.candidate", "(cards) => cards.map((c) => Number(c.dataset.copyId))"
    )
    assert new_id in ids and old_id in ids
    assert ids.index(new_id) < ids.index(old_id)
    for copy_id, volume, isbn in ((new_id, "4", newer), (old_id, "3", older)):
        card = signed_in.locator(f'article.candidate[data-copy-id="{copy_id}"]')
        expect(card).to_be_visible()
        expect(card.locator('[data-field="著作の優先タイトル"]')).to_have_text(
            TRIAGE_TITLE
        )
        expect(card.locator('[data-field="巻次"]')).to_have_text(volume)
        expect(card.locator('[data-field="isbn"]')).to_have_text(isbn)
    card = signed_in.locator(f'article.candidate[data-copy-id="{new_id}"]')
    for scheme in SCHEMES:
        signed_in.emulate_media(color_scheme=scheme)
        t = THEME[scheme]
        for locator, key, want in (
            (signed_in.locator("body"), "surface", t["bg"]),  # painted on :root
            (card, "background", t["card"]),
            (card.locator(".title dd"), "color", t["text"]),
            (card.locator("button[data-action=want]"), "background", PRIMARY),
            (card.locator("button[data-action=want]"), "color", ON_PASTEL),
            *(
                (card.locator(f"button[data-action={a}]"), "background", t["card"])
                for a in ("queued", "research", "dismiss")
            ),
        ):
            assert rgb(style(locator)[key]) == rgb(want), (scheme, key, want)
    signed_in.emulate_media(color_scheme="no-preference")


def test_triage_want_sets_status(stack, signed_in):
    copy_id, card = _listed(stack, signed_in, "5", _isbn13("978400000005"))
    card.locator("button[data-action=want]").click()
    expect(card).to_have_count(0)
    assert _copy_status(stack, copy_id) == "want"


def test_triage_queued_sets_status(stack, signed_in):
    copy_id, card = _listed(stack, signed_in, "10", _isbn13("978400000010"))
    card.locator("button[data-action=queued]").click()
    expect(card).to_have_count(0)
    assert _copy_status(stack, copy_id) == "queued"


def test_triage_dismiss_removes_candidate(stack, signed_in):
    isbn = _isbn13("978400000006")
    copy_id, card = _listed(stack, signed_in, "6", isbn)
    dialogs = []

    def accept(dialog):
        dialogs.append((dialog.type, dialog.message))
        dialog.accept()

    signed_in.once("dialog", accept)
    card.locator("button[data-action=dismiss]").click()
    expect(card).to_have_count(0)
    assert dialogs == [("confirm", f"「{TRIAGE_TITLE}」 6を見送りますか？")]
    assert _copy_status(stack, copy_id) is None
    seen = "SELECT count(*) FROM seen_identifier WHERE identifier = %s"
    with psycopg.connect(stack["dsn"]) as conn:
        assert conn.execute(seen, (isbn,)).fetchone() == (1,)


def test_triage_failed_write_keeps_candidate(stack, signed_in):
    copy_id, card = _listed(stack, signed_in, "7", _isbn13("978400000007"))

    def refuse(route):
        if route.request.method != "PATCH":
            route.fallback()
            return
        route.fulfill(
            status=500,
            content_type="application/json",
            body=json.dumps(
                {
                    "code": "XX000",
                    "message": "stack test: write refused",
                    "details": None,
                    "hint": None,
                }
            ),
        )

    signed_in.route(
        lambda url: unquote(urlparse(url).path).endswith("/rest/v1/個別資料"), refuse
    )
    card.locator("button[data-action=want]").click()
    expect(card.locator(".error")).to_have_text("stack test: write refused")
    expect(card).to_be_visible()
    for scheme in SCHEMES:
        signed_in.emulate_media(color_scheme=scheme)
        for text in (card.locator(".error"), card.locator("dt").first):
            got = style(text)
            assert contrast(got["color"], got["surface"]) >= 4.5, (scheme, got)
    signed_in.emulate_media(color_scheme="no-preference")
    assert _copy_status(stack, copy_id) == "pending"


def test_triage_offline_says_so_and_reloads_on_reconnect(stack, signed_in):
    """Offline, the load shows a readable line, not Safari's "TypeError: Load
    failed"; a decision fails the same way; coming back online reloads the
    candidates without a tap. The page has no cache, so the load is the
    reload button's, not a page reload."""
    copy_id, card = _listed(stack, signed_in, "31", _isbn13("978400000031"))
    context = signed_in.context
    try:
        context.set_offline(True)
        card.locator("button[data-action=want]").click()
        expect(card.locator(".error")).to_have_text(OFFLINE_JA)
        expect(card.locator(".error")).not_to_contain_text("TypeError")
        expect(card.locator("button[data-action=want]")).to_be_enabled()
        signed_in.click("#reload")
        expect(signed_in.locator("#message")).to_have_text(OFFLINE_JA, timeout=20000)
        expect(signed_in.locator("#message")).not_to_contain_text("TypeError")
    finally:
        context.set_offline(False)
    expect(
        signed_in.locator(f'article.candidate[data-copy-id="{copy_id}"]')
    ).to_be_visible()
    expect(signed_in.locator("#message")).to_be_hidden()


def test_triage_stale_copy_is_not_overwritten(stack, signed_in):
    copy_id, card = _listed(stack, signed_in, "8", _isbn13("978400000008"))
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 個別資料 SET status = 'research' WHERE id = %s", (copy_id,)
        )
    card.locator("button[data-action=want]").click()
    expect(card).to_have_count(0)
    expect(signed_in.locator("#notice")).to_have_text("他で処理済み")
    assert _copy_status(stack, copy_id) == "research"


# Amazon's cover host answers with the fixture JPEG for one ISBN-10 and the
# 1 x 1 placeholder for the rest; no test reaches it (pwa-amazon-covers D8).
AMAZON_HOST = "https://images-na.ssl-images-amazon.com"
COVERED = "9784088725093"  # ISBN-10 4088725093, which the JPEG answers
NOT_COVERED = _isbn13("978400000019")
NO_ISBN10 = _isbn13("979100000001")  # a 979 ISBN has no ISBN-10


def _isbn10(isbn13: str) -> str:
    total = sum((10 - i) * int(d) for i, d in enumerate(isbn13[3:12]))
    check = -total % 11
    return isbn13[3:12] + ("X" if check == 10 else str(check))


def test_triage_amazon_cover(stack, signed_in):
    """A 978 candidate shows Amazon's cover with the tag, a placeholder shows
    an empty box and no tag, and a 979 candidate has no box and no request
    (spec: A stand-in cover from Amazon)."""
    requests_made = []

    def host(route):
        requests_made.append((route.request.url, route.request.headers.get("referer")))
        covered = "/4088725093." in route.request.url
        route.fulfill(
            body=(FIXTURE_COVER if covered else FIXTURE_PLACEHOLDER).read_bytes(),
            content_type="image/jpeg" if covered else "image/gif",
            headers={"access-control-allow-origin": "*"},
        )

    signed_in.route(f"{AMAZON_HOST}/**", host)
    covered = _add_candidate(stack, "20", COVERED)
    blank = _add_candidate(stack, "21", NOT_COVERED)
    none = _add_candidate(stack, "22", NO_ISBN10)
    signed_in.reload()

    def card(copy_id):
        return signed_in.locator(f'article.candidate[data-copy-id="{copy_id}"]')

    expect(card(covered)).to_be_visible()
    expect(card(covered).locator(".cover-box > img")).to_have_js_property(
        "naturalWidth", 299
    )
    expect_amazon_mark(card(covered))
    # The placeholder: the box stays, the image and the tag are hidden.
    expect(card(blank).locator(".cover-box")).to_have_count(1)
    expect(card(blank).locator(".cover-box > img")).to_be_hidden()
    expect(card(blank).locator(".amazon-tag img.amazon-mark")).to_be_hidden()
    expect(card(none)).to_be_visible()
    expect(card(none).locator(".cover-box")).to_have_count(0)
    signed_in.wait_for_load_state("networkidle")
    assert {url for url, _ in requests_made} == {
        f"{AMAZON_HOST}/images/P/4088725093.09.LZZZZZZZ.jpg",
        f"{AMAZON_HOST}/images/P/{_isbn10(NOT_COVERED)}.09.LZZZZZZZ.jpg",
    }
    assert all(not referer for _, referer in requests_made)


def test_triage_credit_line(triage_page):
    expect(triage_page.locator("#credit")).to_have_text(smoke.CREDIT)


def test_triage_aal1_cannot_dismiss(stack, owner):
    """The api-access "Other roles cannot dismiss" scenario, aal1 part."""
    _clear_candidates(stack)
    copy_id = _add_candidate(stack, "9", _isbn13("978400000009"))
    anon = stack["keys"]["ANON_KEY"]
    aal1 = owner_mfa.sign_in(API, anon, EMAIL, PASSWORD)["access_token"]
    try:
        r = requests.post(
            f"{API}/rest/v1/rpc/dismiss_discovered",
            headers={"apikey": anon, "Authorization": f"Bearer {aal1}"},
            json={"p_copy_id": copy_id},
            timeout=20,
        )
        # require_second_factor raises 42501, which PostgREST answers with
        # 403 for an authenticated role; the page re-checks assurance on it.
        assert r.status_code == 403, (r.status_code, r.text)
        assert _copy_status(stack, copy_id) == "pending"
        # unified-app D10: decide_candidate is refused at aal1 the same way.
        r = requests.post(
            f"{API}/rest/v1/rpc/decide_candidate",
            headers={"apikey": anon, "Authorization": f"Bearer {aal1}"},
            json={"op_id": str(uuid.uuid4()), "copy_id": copy_id, "decision": "want"},
            timeout=20,
        )
        assert r.status_code == 403, (r.status_code, r.text)
        assert _copy_status(stack, copy_id) == "pending"
    finally:
        _clear_candidates(stack)


# ---- round 1 owner fixes: error surfacing, load failure, full-width TOTP.

LOAD_FAILED = "読み込めませんでした / Failed to load (config.js?)"


def test_triage_benign_errors_do_not_cover_a_working_page(stack, signed_in):
    page = signed_in
    page.evaluate(
        """() => window.dispatchEvent(new ErrorEvent("error", {message:
        "ResizeObserver loop completed with undelivered notifications"}))"""
    )
    page.evaluate(
        """() => window.dispatchEvent(new ErrorEvent("error", {message: "x"}))"""
    )  # no error object: a resource or cross-origin event
    page.wait_for_timeout(300)
    expect(page.locator("#message")).to_be_hidden()
    page.evaluate("""() => { Promise.reject(new Error("boom")); }""")
    expect(page.locator("#message")).to_have_text("boom")


def test_triage_missing_config_says_failed_to_load(stack, owner, webkit):
    context = _triage_context(webkit, stack)
    context.route(f"{API}/triage/config.js", lambda r: r.fulfill(status=404, body="no"))
    page = context.new_page()
    page.goto(TRIAGE)
    expect(page.locator("#message")).to_contain_text(LOAD_FAILED)
    context.close()


def test_triage_slow_config_still_loads(stack, owner, webkit):
    context = _triage_context(webkit, stack)
    config = f'export const anonKey = "{stack["keys"]["ANON_KEY"]}";\n'

    def slow(route):
        time.sleep(6)
        route.fulfill(body=config, content_type=MIME[".js"])

    context.route(f"{API}/triage/config.js", slow)
    # route() overwrites #message once the page loads, so a failure text shown
    # during the wait would be gone by the time the test looked: record it.
    context.add_init_script(
        """new MutationObserver(() => {
            const m = document.getElementById("message");
            if (m && m.textContent.includes("読み込めませんでした")) {
                window.sawLoadFailure = true;
            }
        }).observe(document, {subtree: true, childList: true,
                              characterData: true, attributes: true});"""
    )
    page = context.new_page()
    page.goto(TRIAGE, wait_until="commit")
    expect(page.locator("#signin")).to_be_visible(timeout=30000)
    assert page.evaluate("window.sawLoadFailure") is None
    context.close()


def test_triage_full_width_code_reaches_verify(stack, triage_page):
    _password(triage_page)
    with triage_page.expect_request(
        lambda r: r.url.endswith("/verify") and r.method == "POST"
    ) as sent:
        triage_page.fill("#otp input[name=code]", "１２３　４５６")
        triage_page.click("#otp button[type=submit]")
    assert json.loads(sent.value.post_data)["code"] == "123456"


# ---- round 2 owner fixes (issues #89-#94).


def _is_path(suffix: str):
    return lambda url: unquote(urlparse(url).path).endswith(suffix)


class _aal1_session:
    """Swap the page's stored session for a password-only (aal1) one, and put
    the aal2 one back afterwards: the context is shared by later tests."""

    def __init__(self, page):
        self.page = page

    def __enter__(self):
        page = self.page
        self.key = page.evaluate(
            "Object.keys(localStorage).find((k) => k.endsWith('-auth-token'))"
        )
        self.saved = page.evaluate("(k) => localStorage.getItem(k)", self.key)
        session = owner_mfa.sign_in(API, page.context.stack_anon, EMAIL, PASSWORD)
        page.evaluate(
            "([k, v]) => localStorage.setItem(k, v)", [self.key, json.dumps(session)]
        )
        return self

    def __exit__(self, *exc):
        self.page.evaluate(
            "([k, v]) => localStorage.setItem(k, v)", [self.key, self.saved]
        )


@pytest.fixture
def aal1_swap(stack, signed_in):
    signed_in.context.stack_anon = stack["keys"]["ANON_KEY"]
    return lambda: _aal1_session(signed_in)


def test_triage_reload_keeps_in_flight_card_disabled(stack, signed_in):
    copy_id, card = _listed(stack, signed_in, "11", _isbn13("978400000011"))
    held = []
    signed_in.route(_is_path("/rest/v1/個別資料"), lambda r: held.append(r))
    card.locator("button[data-action=want]").click()
    expect(card.locator("button[data-action=want]")).to_be_disabled()
    with signed_in.expect_response(
        lambda r: r.url.endswith("discovery_candidates?select=*&order=created_at.desc")
    ):
        signed_in.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    signed_in.wait_for_timeout(500)
    for button in card.locator("button").all():
        expect(button).to_be_disabled()
    held[0].fallback()
    expect(card).to_have_count(0)
    assert _copy_status(stack, copy_id) == "want"


def test_triage_message_follows_language_toggle(stack, signed_in):
    """#90 and #98: the toggle switches labels, buttons and a shown message."""
    copy_id, card = _listed(stack, signed_in, "12", _isbn13("978400000012"))
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 個別資料 SET status = 'research' WHERE id = %s", (copy_id,)
        )
    try:
        card.locator("button[data-action=want]").click()
        notice = signed_in.locator("#notice")
        expect(notice).to_have_text("他で処理済み")
        _add_candidate(stack, "13", _isbn13("978400000013"))
        signed_in.reload()
        card = _cards(signed_in).first
        expect(card).to_be_visible()
        signed_in.click("#lang")
        expect(signed_in.locator("#lang")).to_have_text("日本語")
        expect(signed_in.locator("h1 [data-i18n=heading]")).to_have_text(
            "New candidates"
        )
        for action, label in (
            ("want", "Want"),
            ("queued", "Later"),
            ("research", "Research"),
            ("dismiss", "Dismiss"),
        ):
            expect(card.locator(f"button[data-action={action}]")).to_have_text(label)
        expect(signed_in.locator("#signout")).to_have_text("Sign out")
        signed_in.click("#lang")
        expect(signed_in.locator("#lang")).to_have_text("EN")
        expect(card.locator("button[data-action=want]")).to_have_text("買いたい")
        # A message shown across the toggle: provoke one, then switch language.
        signed_in.evaluate("localStorage.setItem('triage.lang', 'ja')")
        stale = _add_candidate(stack, "14", _isbn13("978400000014"))
        signed_in.reload()
        stale_card = signed_in.locator(f'article.candidate[data-copy-id="{stale}"]')
        expect(stale_card).to_be_visible()
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute(
                "UPDATE 個別資料 SET status = 'research' WHERE id = %s", (stale,)
            )
        stale_card.locator("button[data-action=want]").click()
        expect(notice).to_have_text("他で処理済み")
        signed_in.click("#lang")
        expect(notice).to_have_text("Already handled elsewhere")
        signed_in.click("#lang")
        expect(notice).to_have_text("他で処理済み")
    finally:
        signed_in.evaluate("localStorage.setItem('triage.lang', 'ja')")


def test_triage_action_auth_error_returns_to_code_prompt(stack, signed_in, aal1_swap):
    """#93 and #91: a 403 on an action, once the session is below aal2, leaves
    the list for the code prompt, and the cards leave the DOM."""
    copy_id, card = _listed(stack, signed_in, "15", _isbn13("978400000015"))
    signed_in.route(
        _is_path("/rest/v1/個別資料"),
        lambda r: r.fulfill(
            status=403,
            content_type="application/json",
            body=json.dumps({"code": "42501", "message": "denied"}),
        ),
    )
    with aal1_swap():
        card.locator("button[data-action=want]").click()
        expect(signed_in.locator("#otp")).to_be_visible()
        expect(signed_in.locator("#list")).to_be_hidden()
        assert signed_in.locator("article.candidate").count() == 0
    assert _copy_status(stack, copy_id) == "pending"


def test_triage_list_is_cleared_when_session_drops(stack, signed_in, aal1_swap):
    _listed(stack, signed_in, "16", _isbn13("978400000016"))
    with aal1_swap():
        signed_in.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(signed_in.locator("#otp")).to_be_visible()
        assert signed_in.locator("article.candidate").count() == 0
        assert signed_in.locator("#list").inner_html().strip() == ""


def test_triage_signin_submit_disabled_while_running(stack, triage_page):
    posts = []
    triage_page.on(
        "request",
        lambda r: posts.append(r.url) if "/auth/v1/token" in r.url else None,
    )
    triage_page.fill("#signin input[name=email]", EMAIL)
    triage_page.fill("#signin input[name=password]", PASSWORD)
    triage_page.evaluate(
        """() => {
            const b = document.querySelector("#signin button[type=submit]");
            b.click();
            b.click();
        }"""
    )
    expect(triage_page.locator("#otp")).to_be_visible()
    assert len(posts) == 1, posts
    expect(triage_page.locator("#signin button[type=submit]")).to_be_enabled()


def test_triage_code_submit_disabled_while_running(stack, triage_page):
    _password(triage_page)
    challenges = []
    triage_page.on(
        "request",
        lambda r: challenges.append(r.url) if r.url.endswith("/challenge") else None,
    )
    triage_page.fill("#otp input[name=code]", "000000")
    triage_page.evaluate(
        """() => {
            const b = document.querySelector("#otp button[type=submit]");
            b.click();
            b.click();
        }"""
    )
    expect(triage_page.locator("#otp .error")).not_to_be_empty()
    assert len(challenges) == 1, challenges
    expect(triage_page.locator("#otp button[type=submit]")).to_be_enabled()


def test_triage_action_buttons_fit_a_narrow_phone(stack, signed_in):
    _listed(stack, signed_in, "17", _isbn13("978400000017"))
    signed_in.set_viewport_size({"width": 390, "height": 844})
    overflow = """() => [...document.querySelectorAll(".actions button")]
        .filter((b) => b.scrollWidth > b.clientWidth)
        .map((b) => b.textContent.trim())"""
    try:
        assert signed_in.evaluate(overflow) == []
        signed_in.click("#lang")
        expect(signed_in.locator("#lang")).to_have_text("日本語")
        assert signed_in.evaluate(overflow) == []
        # two rows of two
        tops = signed_in.evaluate(
            """() => [...document.querySelectorAll(".actions button")]
                .map((b) => Math.round(b.getBoundingClientRect().top))"""
        )
        assert len(set(tops)) == 2, tops
    finally:
        signed_in.evaluate("localStorage.setItem('triage.lang', 'ja')")
        signed_in.set_viewport_size({"width": 1280, "height": 720})


# ---- round 3 (issues #174, #175, #176).


def test_triage_script_error_after_render_is_shown(stack, signed_in):
    signed_in.evaluate(
        """() => window.dispatchEvent(new ErrorEvent("error",
            {message: "boom", error: new Error("real failure")}))"""
    )
    expect(signed_in.locator("#message")).to_have_text("real failure")


def test_triage_dismiss_with_records_keeps_card_and_says_why(stack, signed_in):
    copy_id, card = _listed(stack, signed_in, "18", _isbn13("978400000018"))
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "INSERT INTO physical_item_details (個別資料_id) VALUES (%s)", (copy_id,)
        )
    try:
        signed_in.once("dialog", lambda dialog: dialog.accept())
        card.locator("button[data-action=dismiss]").click()
        error = card.locator(".error")
        expect(error).to_have_text("購入記録があるため見送りできません")
        expect(card).to_be_visible()
        expect(card.locator("button[data-action=want]")).to_be_enabled()
        assert _copy_status(stack, copy_id) == "pending"
        signed_in.click("#lang")  # the card's message follows the toggle too
        expect(error).to_have_text("Has purchase records; can't dismiss")
    finally:
        signed_in.evaluate("localStorage.setItem('triage.lang', 'ja')")
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute(
                "DELETE FROM physical_item_details WHERE 個別資料_id = %s", (copy_id,)
            )


def test_triage_code_format_error_follows_language(stack, triage_page):
    _password(triage_page)
    triage_page.fill("#otp input[name=code]", "12")
    triage_page.click("#otp button[type=submit]")
    error = triage_page.locator("#otp .error")
    try:
        expect(error).to_have_text("6桁の数字を入力してください")
        triage_page.click("#lang")
        expect(error).to_have_text("Enter the 6-digit code")
    finally:
        triage_page.evaluate("localStorage.setItem('triage.lang', 'ja')")
