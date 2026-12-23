"""Fixtures for the deploy scripts: throwaway supabase/postgres containers."""

import os
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import psycopg
import pyotp
import pytest
import requests

REPO = Path(__file__).resolve().parents[2]
IMAGE = "supabase/postgres:17.12.0.006"

# The deploy scripts are plain files, not a package.
sys.path.insert(0, str(REPO / "scripts" / "deploy"))
import gen_keys  # noqa: E402
import migrate  # noqa: E402
import owner_mfa  # noqa: E402
from psycopg import sql  # noqa: E402

from tests.deploy.make_cover_fixtures import flat_jpeg  # noqa: E402


def docker_available() -> bool:
    try:
        return (
            subprocess.run(
                ["docker", "info"], capture_output=True, check=False
            ).returncode
            == 0
        )
    except FileNotFoundError:
        return False


needs_docker = [
    pytest.mark.docker,
    pytest.mark.skipif(not docker_available(), reason="Docker is not available"),
]


def _wait_for(dsn: str, seconds: float = 90) -> None:
    """Wait for a real query, twice: the image restarts postgres once on init."""
    deadline = time.monotonic() + seconds
    ok = 0
    while time.monotonic() < deadline:
        try:
            with psycopg.connect(dsn, connect_timeout=2) as conn:
                conn.execute("SELECT 1")
            ok += 1
            if ok == 2:
                return
            time.sleep(1)
        except psycopg.OperationalError:
            ok = 0
            time.sleep(0.5)
    raise TimeoutError(f"postgres did not become ready in {seconds} s")


def start_postgres(name: str, network: str | None = None) -> tuple[str, str]:
    """Start a throwaway container; return (container name, host DSN)."""
    cmd = ["docker", "run", "-d", "--name", name, "-p", "127.0.0.1::5432"]
    if network:
        cmd += ["--network", network]
    cmd += ["-e", "POSTGRES_PASSWORD=test", IMAGE]
    subprocess.run(cmd, check=True, capture_output=True)
    port = (
        subprocess.run(
            ["docker", "port", name, "5432/tcp"],
            check=True,
            capture_output=True,
            text=True,
        )
        .stdout.strip()
        .splitlines()[0]
        .rsplit(":", 1)[1]
    )
    dsn = f"postgresql://postgres:test@127.0.0.1:{port}/postgres"
    _wait_for(dsn)
    return name, dsn


@pytest.fixture
def pg_dsn():
    """A bare supabase/postgres database, removed afterwards."""
    if not docker_available():
        pytest.skip("Docker is not available")
    name = f"manga-db-test-deploy-{secrets.token_hex(4)}"
    try:
        _, dsn = start_postgres(name)
        yield dsn
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)


STORAGE_IMAGE = "supabase/storage-api:v1.98.7"


@pytest.fixture(scope="module")
def storage_db():
    """A database with Storage's schema (storage-api run once as a migrator)
    and every migration in supabase/migrations applied, as on euterpe."""
    if not docker_available():
        pytest.skip("Docker is not available")
    import migrate

    tag = secrets.token_hex(4)
    net, pg, st = (f"manga-db-test-storage-{tag}{s}" for s in ("-net", "-pg", "-st"))
    try:
        subprocess.run(
            ["docker", "network", "create", net], check=True, capture_output=True
        )
        _, dsn = start_postgres(pg, network=net)
        with psycopg.connect(dsn.replace("postgres:test", "supabase_admin:test")) as c:
            c.execute("ALTER ROLE supabase_storage_admin WITH PASSWORD 'test'")
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                st,
                "--network",
                net,
                "-e",
                "ANON_KEY=x",
                "-e",
                "SERVICE_KEY=x",
                "-e",
                "AUTH_JWT_SECRET=storage-test-secret-storage-test-secret",
                "-e",
                f"DATABASE_URL=postgres://supabase_storage_admin:test@{pg}:5432/postgres",
                "-e",
                "STORAGE_PUBLIC_URL=http://localhost",
                "-e",
                "FILE_SIZE_LIMIT=52428800",
                "-e",
                "STORAGE_BACKEND=file",
                "-e",
                "GLOBAL_S3_BUCKET=stub",
                "-e",
                "FILE_STORAGE_BACKEND_PATH=/var/lib/storage",
                "-e",
                "TENANT_ID=stub",
                "-e",
                "REGION=local",
                "-e",
                "ENABLE_IMAGE_TRANSFORMATION=false",
                STORAGE_IMAGE,
            ],
            check=True,
            capture_output=True,
        )
        deadline = time.monotonic() + 90
        with psycopg.connect(dsn) as c:
            while not c.execute(
                "SELECT to_regclass('storage.objects') IS NOT NULL"
            ).fetchone()[0]:
                if time.monotonic() > deadline:
                    raise TimeoutError("storage-api did not create storage.objects")
                time.sleep(1)
        subprocess.run(["docker", "rm", "-f", st], capture_output=True, check=False)
        assert (
            migrate.main(["--dsn", dsn, "--dir", str(REPO / "supabase" / "migrations")])
            == 0
        )
        yield dsn
    finally:
        subprocess.run(["docker", "rm", "-f", st, pg], capture_output=True, check=False)
        subprocess.run(
            ["docker", "network", "rm", net], capture_output=True, check=False
        )


# ---- the whole stack (tests/deploy/test_stack.py, test_shop_stack.py): one
# session-scoped stack and owner, shared by both files (marker `stack`).


def _free_port() -> int:
    """A loopback port nothing listens on now (the OS's pick)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# Each pytest process (each xdist worker) brings up its own stack, so the
# ports are its own: STACK_API_PORT and STACK_DB_PORT, or free ones. Two
# stacks, from two checkouts or two workers, then run side by side.
API_PORT = int(os.environ.get("STACK_API_PORT") or _free_port())
DB_PORT = int(os.environ.get("STACK_DB_PORT") or _free_port())
API = f"http://127.0.0.1:{API_PORT}"
EMAIL = "owner@example.invalid"
PASSWORD = "stack-test-" + secrets.token_hex(8)


def compose(
    workdir: Path,
    project: str,
    *args: str,
    check: bool = True,
    input: str | None = None,
    timeout: float | None = None,
):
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
        input=input,
        timeout=timeout,
    )


@pytest.fixture(scope="session")
def stack(tmp_path_factory):
    workdir = tmp_path_factory.mktemp("stack") / "deploy"
    shutil.copytree(
        REPO / "deploy",
        workdir,
        ignore=shutil.ignore_patterns(".env", "volumes", "app"),
    )
    # The worker's and the fetcher's build contexts, as
    # `mise run deploy:worker-context` and `deploy:fetcher-context` make them.
    for service, subs in (("worker", ("load", "discover")), ("fetcher", ("fetch",))):
        app = workdir / service / "app"
        (app / "scripts").mkdir(parents=True)
        for name in ("pyproject.toml", "uv.lock"):
            shutil.copy(REPO / name, app / name)
        for sub in subs:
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
        "COVER_FETCHER_PASSWORD": secrets.token_hex(16),
    }
    (workdir / ".env").write_text("".join(f"{k}={v}\n" for k, v in env.items()))
    # The published ports move to this run's own (a local Postgres may hold
    # 5432; another stack, 18000 and 8001), so stacks can run side by side.
    # The fetcher may reach the image_host fixture: a URL on 127.0.0.1 is
    # connected to the host instead, keeping its Host header (cover-attach D5;
    # never in deploy/compose.yaml, test_fetcher_no_loopback_flag).
    (workdir / "compose.test.yaml").write_text(
        "services:\n"
        "  db:\n"
        "    ports: !override\n"
        f"      - 127.0.0.1:{DB_PORT}:5432\n"
        "  api-gw:\n"
        "    ports: !override\n"
        f"      - 127.0.0.1:{API_PORT}:8000\n"
        "      - 127.0.0.1::8001\n"
        "  fetcher:\n"
        "    environment:\n"
        '      COVER_FETCH_ALLOW_LOOPBACK: "1"\n'
        "      COVER_FETCH_LOOPBACK_TO: host.docker.internal\n"
        "    extra_hosts:\n"
        '      - "host.docker.internal:host-gateway"\n'
    )
    project = f"manga-megami-test-{secrets.token_hex(3)}"
    try:
        # The fetcher starts later, in the `fetcher` fixture: its role exists
        # only once `owner` has migrated, and has no password until then.
        up = compose(
            workdir,
            project,
            *("up", "-d", "--wait", "--wait-timeout", "240", "--scale", "fetcher=0"),
            check=False,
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
            # The worker's DISCOVER_DSN password; the role has none until a
            # test sets it (test_worker_settles_title_only_add).
            "worker_password": env["DISCOVERY_WORKER_PASSWORD"],
            # COVER_FETCH_DSN's password; the `fetcher` fixture sets it on the
            # role, as deploy/README.md step 31 does on euterpe.
            "fetcher_password": env["COVER_FETCHER_PASSWORD"],
        }
        stats = os.environ.get("STACK_STATS_FILE")
        if stats and os.environ.get("PYTEST_XDIST_WORKER"):
            stats += "." + os.environ["PYTEST_XDIST_WORKER"]  # one per stack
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
        # --rmi local: the worker image this project built (`build: ./worker`)
        # goes too; down alone left one per run (#262). Pulled images stay.
        compose(workdir, project, "down", "-v", "--rmi", "local", check=False)
        left = subprocess.run(
            ["docker", "images", "-q", "--filter", f"reference={project}-*"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.split()
        assert not left, f"images left by {project}: {left}"


@pytest.fixture(scope="session")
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
    # Locally the issuer is 127.0.0.1:<port>, whose colon pyotp.parse_uri
    # misreads as the issuer:account separator; on the tailnet it has no port.
    totp = pyotp.TOTP(parse_qs(urlparse(uri).query)["secret"][0])
    token = owner_mfa.sign_in(API, anon, EMAIL, PASSWORD)["access_token"]
    owner_mfa.verify(API, anon, token, factor_id, fresh_code(totp))
    return totp


def fresh_code(totp: pyotp.TOTP) -> str:
    """A code GoTrue takes for at least the next 30 s: the next window's.

    GoTrue (v2.199.0) accepts the codes of the windows either side of the
    current one (skew 1) and does not refuse a code used before: both seen
    live on the local stack, 2026-12-22. So no test waits for a new window,
    which cost up to 31 s a sign-in (about 90 s a run). A GoTrue that began
    refusing a used code would fail the second sign-in loudly, not pass."""
    return totp.at(time.time() + totp.interval)


@pytest.fixture(scope="session")
def fetcher(stack, owner):
    """The cover fetcher, running: the migrated role cover_fetcher is given
    the .env's password, then the container starts (it built nothing before)."""
    with psycopg.connect(stack["dsn"], autocommit=True) as conn:
        conn.execute(
            sql.SQL("ALTER ROLE cover_fetcher PASSWORD {}").format(
                sql.Literal(stack["fetcher_password"])
            )
        )
    workdir, project = stack["workdir"], stack["project"]
    up = compose(
        workdir,
        project,
        "up",
        "-d",
        "--wait",
        "--wait-timeout",
        "240",
        "fetcher",
        check=False,
    )
    assert up.returncode == 0, (
        up.stderr + compose(workdir, project, "logs", "fetcher", check=False).stdout
    )
    # It reads untrusted bytes from the internet: never as root.
    uid = compose(workdir, project, "exec", "-T", "fetcher", "id", "-u").stdout
    assert uid.strip() not in ("", "0"), uid
    return stack


def _png(width: int, height: int) -> bytes:
    """A flat grey 8-bit greyscale PNG."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body))
            + kind
            + body
            + struct.pack(">I", zlib.crc32(kind + body))
        )

    rows = b"".join(b"\x00" + b"\x80" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


# What image_host serves, by name: a cover over the 1000 px long edge as JPEG
# and as PNG, a small 300 × 450 JPEG, and a page that is not an image.
IMAGE_HOST_FILES = {
    "cover.jpg": (flat_jpeg(700, 1000), "image/jpeg"),
    "cover.png": (_png(640, 1000), "image/png"),
    "small.jpg": (flat_jpeg(300, 450), "image/jpeg"),
    "page.html": ("<!doctype html><title>x</title>".encode(), "text/html"),
}


class _ImageHost(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 (http.server's name)
        _, kind, name = (self.path.split("?", 1)[0].split("/", 2) + ["", ""])[:3]
        if name not in IMAGE_HOST_FILES or kind not in ("cors", "plain", "redirect"):
            self.send_error(404)
            return
        if kind == "redirect":
            self.send_response(302)
            self.send_header("Location", f"/cors/{name}")
            self.send_header("Content-Length", "0")
            # A browser's CORS fetch checks the redirect too (WebKit refuses a
            # 302 without it), so the page reads /redirect/ itself.
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            return
        body, mime = IMAGE_HOST_FILES[name]
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        if kind == "cors":
            self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def image_host():
    """A local image host for the desk's stack tests (cover-attach D9):
    /cors/<name> with Access-Control-Allow-Origin: *, /plain/<name> without,
    and /redirect/<name>, a 302 to /cors/<name> (with the header too). It listens on every address,
    since the fetcher's container reaches it through host-gateway (the
    bridge's address on Linux), but the URL is 127.0.0.1's: the browser uses
    it as is, and the stack's fetcher connects it to host.docker.internal.
    Returns {"base": "http://127.0.0.1:<port>", "files": {name: bytes}}."""
    server = ThreadingHTTPServer(("0.0.0.0", 0), _ImageHost)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "base": f"http://127.0.0.1:{server.server_address[1]}",
            "files": {name: body for name, (body, _) in IMAGE_HOST_FILES.items()},
        }
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(scope="session")
def webkit(playwright):
    browser = playwright.webkit.launch()
    yield browser
    browser.close()


def pytest_collection_modifyitems(config, items):
    """Stack tests run only when asked for with -m stack."""
    if "stack" in (config.getoption("-m") or ""):
        return
    skip = pytest.mark.skip(reason="whole-stack test; run with -m stack")
    for item in items:
        if "stack" in item.keywords:
            item.add_marker(skip)


def expect_amazon_mark(card) -> None:
    """The card's Amazon mark shows: an img with alt "Amazon", drawn 16×16
    (pwa-amazon-covers)."""
    from playwright.sync_api import expect

    mark = card.locator(".amazon-tag img.amazon-mark")
    expect(mark).to_be_visible()
    expect(mark).to_have_attribute("alt", "Amazon")
    box = mark.bounding_box()
    assert box is not None and (round(box["width"]), round(box["height"])) == (16, 16)


# ---- discovery candidates (test_stack.py's triage page, test_shop_stack.py's
# triage kind): inserted as postgres, as discovery would.

TRIAGE_TITLE = "トリアージ試験"


def add_candidate(
    stack,
    volume: str,
    isbn: str,
    age: str = "0 seconds",
    released: bool = False,
    *,
    work: str = TRIAGE_TITLE,
    publisher: str = "試験社",
    series: str | None = None,
    release_date: str | None = None,
) -> int:
    """A discovered volume (表現形 → 巻 → 体現形 → pending 個別資料, created `age`
    ago) whose ISBN is seen; returns the 個別資料 id. The 著作 `work`, the
    出版社 `publisher` and, when given, the シリーズ `series` of that 出版社
    are made when missing, and the 体現形 is put in the シリーズ and given
    `release_date` (YYYY-MM-DD). `released` also gives the copy its
    item_origin and the 体現形 its release_origin (both discovery:
    check_origin wants the pair), and sets the 体現形's release_date to
    yesterday in Japan, so release_pending_copies would take it."""
    english = {"試験社": "Shiken"}.get(publisher, publisher)
    with psycopg.connect(stack["dsn"]) as conn:
        publisher_id = (
            conn.execute(
                "INSERT INTO 出版社 (native_name, english_name) VALUES (%s, %s) "
                "ON CONFLICT DO NOTHING RETURNING id",
                (publisher, english),
            ).fetchone()
            or conn.execute(
                "SELECT id FROM 出版社 WHERE native_name = %s", (publisher,)
            ).fetchone()
        )
        work_title = work
        work = conn.execute(
            "SELECT h.id FROM 表現形 AS h JOIN 著作 AS w ON w.id = h.著作_id "
            "WHERE w.title = %s",
            (work_title,),
        ).fetchone()
        if work is None:
            (work_id,) = conn.execute(
                "INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES (%s, %s) "
                "RETURNING id",
                (work_title, work_title),
            ).fetchone()
            work = conn.execute(
                "INSERT INTO 表現形 (著作_id, language, is_original, "
                "典拠形アクセス・ポイント) VALUES (%s, 'ja', true, %s) RETURNING id",
                (work_id, f"{work_title}. ja"),
            ).fetchone()
            conn.execute(
                "INSERT INTO edition_run (表現形_id, edition_type) VALUES (%s, '単行本')",
                work,
            )
        # clear_candidates leaves the 巻, so a 巻次 used earlier in the session
        # is reused rather than inserted again (its natural key is unique).
        (volume_id,) = (
            conn.execute(
                "SELECT id FROM 巻 WHERE 表現形_id = %s AND edition_type = '単行本' "
                "AND 巻次 = %s",
                (work[0], volume),
            ).fetchone()
            or conn.execute(
                "INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (%s, '単行本', %s) "
                "RETURNING id",
                (work[0], volume),
            ).fetchone()
        )
        (manifestation,) = conn.execute(
            "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示, release_date) "
            "VALUES (%s, '冊子', %s, %s, '通常版', %s) RETURNING id",
            (volume_id, isbn, publisher_id[0], release_date),
        ).fetchone()
        if series is not None:
            series_id = (
                conn.execute(
                    "SELECT id FROM シリーズ WHERE 出版社_id = %s AND name = %s",
                    (publisher_id[0], series),
                ).fetchone()
                or conn.execute(
                    "INSERT INTO シリーズ (出版社_id, name) VALUES (%s, %s) RETURNING id",
                    (publisher_id[0], series),
                ).fetchone()
            )
            conn.execute(
                "INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (%s, %s)",
                (manifestation, series_id[0]),
            )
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
        if released:
            conn.execute(
                "INSERT INTO release_origin (体現形_id, source, originated_at) "
                "VALUES (%s, 'discovery', now())",
                (manifestation,),
            )
            conn.execute(
                "INSERT INTO item_origin (個別資料_id, source, originated_at) "
                "VALUES (%s, 'discovery', now())",
                (copy_id,),
            )
            conn.execute(
                "UPDATE 体現形 SET release_date = "
                "(now() AT TIME ZONE 'Asia/Tokyo')::date - 1 WHERE id = %s",
                (manifestation,),
            )
    return copy_id


def clear_candidates(stack) -> None:
    """Delete every copy the triage tests made (their 著作 titled
    TRIAGE_TITLE…), so each starts from none, and the default terms of their
    シリーズ (titled so too), so a shop world's terms can go."""
    copies = (
        "SELECT c.id FROM 個別資料 AS c JOIN 体現形 AS t ON t.id = c.体現形_id "
        "JOIN 巻 AS k ON k.id = t.巻_id JOIN 表現形 AS h ON h.id = k.表現形_id "
        "JOIN 著作 AS w ON w.id = h.著作_id WHERE w.title LIKE %s || '%%'"
    )
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "DELETE FROM シリーズ_統制語 WHERE シリーズ_id IN "
            "(SELECT id FROM シリーズ WHERE name LIKE %s || '%%')",
            (TRIAGE_TITLE,),
        )
        # Each copy's release and origin first (unified-app D18; design D22).
        conn.execute(
            f"DELETE FROM copy_release WHERE 個別資料_id IN ({copies})", (TRIAGE_TITLE,)
        )
        conn.execute(
            f"DELETE FROM item_origin WHERE 個別資料_id IN ({copies})", (TRIAGE_TITLE,)
        )
        conn.execute(f"DELETE FROM 個別資料 WHERE id IN ({copies})", (TRIAGE_TITLE,))
