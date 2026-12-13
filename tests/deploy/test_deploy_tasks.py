"""The mise tasks that reach euterpe (plan Task 9)."""

import shlex
import tomllib

from conftest import REPO

TASKS = tomllib.loads((REPO / "mise.toml").read_text())["tasks"]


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


def test_sync_sources_and_target():
    args = argv("deploy:sync")
    assert args[-6:] == [
        "deploy/",
        "app/triage",
        "scripts/deploy/backup.sh",
        "scripts/deploy/create_owner.sh",
        "scripts/deploy/restore.sh",
        "ogd@euterpe:/volume1/docker/manga-megami/",
    ]


def test_sync_copies_triage_not_config():
    args = argv("deploy:sync")
    assert "app/triage" in args
    assert "--exclude=config.js" in args  # the anon key stays off the repo's copy


def test_tunnel_forwards_loopback_postgres():
    assert argv("deploy:tunnel") == [
        "ssh",
        "-N",
        "-L",
        "15432:127.0.0.1:54322",
        "ogd@euterpe",
    ]
