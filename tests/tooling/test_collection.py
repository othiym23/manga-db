"""Several test folders can be named in one pytest run (issue #78)."""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def test_several_folders_collect_in_any_order():
    for folders in (
        ["tests/load", "tests/discover"],
        ["tests/discover", "tests/load", "tests/deploy"],
        ["tests/deploy", "tests/load"],
    ):
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", *folders],
            cwd=REPO,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stdout[-2000:]
