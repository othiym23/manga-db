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
    # build context. The prune is scoped to worker/app/ (and triage/, below):
    # never a blanket --delete over the whole stack directory.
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
    assert args[-8:] == [
        "deploy/",
        f"{STAGE}/triage",
        f"{STAGE}/shop",
        f"{STAGE}/desk",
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


def test_sync_prunes_the_moved_page_but_not_its_config():
    # unified-app: euterpe's triage/ still held the old page (triage.js,
    # vendor/supabase.js, icons), which a cached page could run. Only the
    # root-written config.js is spared (the owner deletes it, README step 29).
    assert "deploy:sync-prune-triage" in TASKS["deploy:sync"]["depends_post"]
    args = argv("deploy:sync-prune-triage")
    assert args[0] == "rsync"
    assert "--delete" in args and "--exclude=config.js" in args
    assert "--delete-excluded" not in args
    assert "--rsync-path=/usr/local/bin/rsync" in args
    assert "--iconv=utf-8-mac,utf-8" in args
    assert args[-2:] == [
        f"{STAGE}/triage/",
        "ogd@euterpe:/volume1/docker/manga-megami/triage/",
    ]


def test_sync_prunes_the_desk():
    # The desk has no root-written file, so nothing is spared (cover-attach D1).
    assert "deploy:sync-prune-desk" in TASKS["deploy:sync"]["depends_post"]
    args = argv("deploy:sync-prune-desk")
    assert args[0] == "rsync"
    assert "--delete" in args and "--delete-excluded" not in args
    assert "--rsync-path=/usr/local/bin/rsync" in args
    assert "--iconv=utf-8-mac,utf-8" in args
    assert args[-2:] == [
        f"{STAGE}/desk/",
        "ogd@euterpe:/volume1/docker/manga-megami/desk/",
    ]


def test_sync_builds_the_fetchers_context():
    # cover-attach D5: the fetcher image is built on euterpe from
    # deploy/fetcher/app/, which deploy:sync sends with deploy/.
    assert "deploy:fetcher-context" in TASKS["deploy:sync"]["depends"]
    run = TASKS["deploy:fetcher-context"]["run"]
    assert "deploy/fetcher/app" in run and "scripts/fetch" in run
    assert "pyproject.toml uv.lock" in run
    # a module deleted from scripts/fetch leaves euterpe's context too (#121)
    assert "deploy:sync-prune-fetcher" in TASKS["deploy:sync"]["depends_post"]
    assert argv("deploy:sync-prune-fetcher")[-2:] == [
        "deploy/fetcher/app/",
        "ogd@euterpe:/volume1/docker/manga-megami/fetcher/app/",
    ]
    assert "--delete" in argv("deploy:sync-prune-fetcher")


def test_sync_checks_migrations_first():
    # unified-app D20: no app reaches euterpe while its migration is missing.
    assert "deploy:migrated" in TASKS["deploy:sync"]["depends"]
    run = TASKS["deploy:migrated"]["run"]
    assert argv("deploy:migrated")[-2:] == ["scripts/deploy/migrate.py", "--check"]
    assert "postgresql://" not in run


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
