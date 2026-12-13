"""The nightly backup (spec platform/deployment, "Nightly backup")."""

import os
import subprocess
import time
from pathlib import Path

from tests.deploy.conftest import REPO

SCRIPT = REPO / "scripts" / "deploy" / "backup.sh"


def run(directory: Path, dump_cmd: str = "printf dump") -> subprocess.CompletedProcess:
    return subprocess.run(
        ["/bin/bash", str(SCRIPT), str(directory)],
        env={**os.environ, "DUMP_CMD": dump_cmd, "ROLES_CMD": "printf roles"},
        capture_output=True,
        text=True,
        check=False,
    )


def dumps(directory: Path) -> list[str]:
    return sorted(p.name for p in directory.glob("manga-*.dump"))


def today() -> str:
    return f"manga-{time.strftime('%Y%m%d')}.dump"


def roles_file(dump: str) -> str:
    return dump.removesuffix(".dump") + ".roles.sql"


def seed(directory: Path, days: range) -> None:
    for d in days:
        (directory / f"manga-202611{d:02d}.dump").write_text("old")


def test_retention(tmp_path):
    seed(tmp_path, range(1, 15))  # 14 old dumps
    done = run(tmp_path)
    assert done.returncode == 0, done.stderr
    kept = dumps(tmp_path)
    assert len(kept) == 14
    assert "manga-20261101.dump" not in kept
    assert today() in kept
    assert (tmp_path / today()).read_text() == "dump"


def test_fewer_than_keep(tmp_path):
    seed(tmp_path, range(1, 4))
    assert run(tmp_path).returncode == 0
    assert len(dumps(tmp_path)) == 4


def test_ignores_other_files(tmp_path):
    seed(tmp_path, range(1, 15))
    (tmp_path / "notes.txt").write_text("keep")
    (tmp_path / "other.dump").write_text("keep")
    assert run(tmp_path).returncode == 0
    assert (tmp_path / "notes.txt").exists()
    assert (tmp_path / "other.dump").exists()


def test_failed_dump_keeps_old(tmp_path):
    seed(tmp_path, range(1, 15))
    done = run(tmp_path, dump_cmd="false")
    assert done.returncode != 0
    assert len(dumps(tmp_path)) == 14
    assert today() not in dumps(tmp_path)
    assert not list(tmp_path.glob("*.partial"))


def test_dumps_are_private(tmp_path):
    # A dump holds auth.users password hashes and the TOTP secret; Task
    # Scheduler runs as root with umask 022, which would leave it world-readable.
    directory = tmp_path / "backups"
    directory.mkdir(mode=0o755)
    done = subprocess.run(
        ["/bin/bash", str(SCRIPT), str(directory)],
        env={**os.environ, "DUMP_CMD": "printf dump", "ROLES_CMD": "printf roles"},
        capture_output=True,
        text=True,
        check=False,
        preexec_fn=lambda: os.umask(0o022),
    )
    assert done.returncode == 0, done.stderr
    assert (directory / today()).stat().st_mode & 0o777 == 0o600
    assert (directory / roles_file(today())).stat().st_mode & 0o777 == 0o600
    assert directory.stat().st_mode & 0o777 == 0o700


def test_writes_roles_beside_the_dump(tmp_path):
    # pg_dump leaves out cluster-level roles and their settings
    # (discovery_worker, ADR-007's serializable defaults); a restore into a
    # fresh cluster needs them first (restore drill, 2026-12-06).
    assert run(tmp_path).returncode == 0
    assert (tmp_path / roles_file(today())).read_text() == "roles"


def test_roles_follow_dump_retention(tmp_path):
    for d in range(1, 21):
        (tmp_path / f"manga-202611{d:02d}.dump").write_text("old")
        (tmp_path / f"manga-202611{d:02d}.roles.sql").write_text("old")
    assert run(tmp_path).returncode == 0
    kept = sorted(p.name.removesuffix(".dump") for p in tmp_path.glob("manga-*.dump"))
    roles = sorted(
        p.name.removesuffix(".roles.sql") for p in tmp_path.glob("manga-*.roles.sql")
    )
    assert len(kept) == 14 and roles == kept


def test_failed_roles_dump_keeps_old(tmp_path):
    seed(tmp_path, range(1, 3))
    done = subprocess.run(
        ["/bin/bash", str(SCRIPT), str(tmp_path)],
        env={**os.environ, "DUMP_CMD": "printf dump", "ROLES_CMD": "false"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode != 0
    assert dumps(tmp_path) == ["manga-20261101.dump", "manga-20261102.dump"]
    assert not list(tmp_path.glob("*.partial"))
