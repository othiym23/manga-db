"""The nightly backup (spec platform/deployment, "Nightly backup")."""

import os
import subprocess
import time
from pathlib import Path

from conftest import REPO

SCRIPT = REPO / "scripts" / "deploy" / "backup.sh"


def run(directory: Path, dump_cmd: str = "printf dump") -> subprocess.CompletedProcess:
    return subprocess.run(
        ["/bin/bash", str(SCRIPT), str(directory)],
        env={**os.environ, "DUMP_CMD": dump_cmd},
        capture_output=True,
        text=True,
        check=False,
    )


def dumps(directory: Path) -> list[str]:
    return sorted(p.name for p in directory.glob("manga-*.dump"))


def today() -> str:
    return f"manga-{time.strftime('%Y%m%d')}.dump"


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
