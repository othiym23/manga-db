"""Fixtures for the deploy scripts: throwaway supabase/postgres containers."""

import secrets
import subprocess
import sys
import time
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[2]
IMAGE = "supabase/postgres:17.12.0.006"

# The deploy scripts are plain files, not a package.
sys.path.insert(0, str(REPO / "scripts" / "deploy"))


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


def pytest_collection_modifyitems(config, items):
    """Stack tests run only when asked for with -m stack."""
    if "stack" in (config.getoption("-m") or ""):
        return
    skip = pytest.mark.skip(reason="whole-stack test; run with -m stack")
    for item in items:
        if "stack" in item.keywords:
            item.add_marker(skip)
