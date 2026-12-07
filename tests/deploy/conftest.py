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
