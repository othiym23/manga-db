"""The mise tasks that reach euterpe (plan Task 9)."""

import shlex
from pathlib import Path
import tomllib

from tests.deploy.conftest import REPO

TASKS = tomllib.loads((REPO / "mise.toml").read_text())["tasks"]


# the stage's default, as mise.toml spells it; the test below pins it to the script's
STAGE = "${MANGA_APP_STAGE:-$HOME/projects/manga-db-private/app-stage}"


def argv(task: str) -> list[str]:
    return shlex.split(TASKS[task]["run"])


def test_sync_uses_euterpes_rsync_and_iconv():
    args = argv("deploy:sync")
    assert args[0] == "rsync"
    assert "--rsync-path=/usr/local/bin/rsync" in args
    assert "--iconv=utf-8-mac,utf-8" in args


def test_sync_never_sends_secrets_or_state():
    args = argv("deploy:sync")
    excluded = {
        a.removeprefix("--exclude=") for a in args if a.startswith("--exclude=")
    }
    assert {".env", "tailscale/state/", "volumes/", "backups/"} <= excluded
    assert "--delete" not in args


def test_sync_removes_deleted_files_from_worker_app_only():
    # Issue #121: a module deleted from scripts/ must not stay in the image's
    # build context. The prune is scoped to worker/app/: never a blanket
    # --delete over the whole stack directory.
    assert "deploy:sync-prune" in TASKS["deploy:sync"]["depends_post"]
    args = argv("deploy:sync-prune")
    assert args[0] == "rsync"
    assert "--delete" in args
    assert "--rsync-path=/usr/local/bin/rsync" in args
    assert "--iconv=utf-8-mac,utf-8" in args
    assert args[-2:] == [
        "deploy/worker/app/",
        "ogd@euterpe:/volume1/docker/manga-megami/worker/app/",
    ]
    assert "--delete" not in argv("deploy:sync")


def test_sync_sources_and_target():
    args = argv("deploy:sync")
    assert args[-7:] == [
        "deploy/",
        f"{STAGE}/triage",
        f"{STAGE}/shop",
        "scripts/deploy/backup.sh",
        "scripts/deploy/create_owner.sh",
        "scripts/deploy/restore.sh",
        "ogd@euterpe:/volume1/docker/manga-megami/",
    ]


def test_sync_copies_apps_not_config():
    args = argv("deploy:sync")
    assert f"{STAGE}/triage" in args and f"{STAGE}/shop" in args
    assert "app/triage" not in args and "app/shop" not in args
    assert "deploy:stage-apps" in TASKS["deploy:sync"]["depends"]
    assert "--exclude=config.js" in args  # the anon key stays off the repo's copy


def test_tunnel_forwards_loopback_postgres():
    assert argv("deploy:tunnel") == [
        "ssh",
        "-N",
        "-L",
        "15432:127.0.0.1:54322",
        "ogd@euterpe",
    ]


def test_stage_default_matches_the_script(monkeypatch):
    import sys

    monkeypatch.delenv("MANGA_APP_STAGE", raising=False)
    sys.path.insert(0, str(REPO / "scripts" / "deploy"))
    sys.path.insert(0, str(REPO / "scripts" / "app"))
    import stage_apps

    default = STAGE.split(":-", 1)[1].rstrip("}").replace("$HOME", str(Path.home()))
    assert str(stage_apps.app_stage()) == default
