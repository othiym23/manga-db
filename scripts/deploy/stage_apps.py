"""Stage the two PWAs for deploy:sync (private-app-icons D2, D3).

    uv run --locked python scripts/deploy/stage_apps.py

Copies app/shop/ and app/triage/ (no dotfiles, no config.js) into a stage
folder OUTSIDE the repository: $MANGA_APP_STAGE, else app-stage/ beside the
owner's default art folder (~/projects/manga-db-private/app-stage). When the
owner's source for an app exists in `icons.private_sources()`, generates that
app's four icons from it over the placeholders. The staged shop's sw.js VERSION
is always rewritten from the staged files. The owner's art is never copied:
only the icons made from it land in the stage, and being outside the checkout
no jj snapshot at any revision can pick them up (I1, 2026-12-19).
"""

import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import icons  # noqa: E402
import shop_files  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def app_stage() -> Path:
    """The stage folder, kept between syncs: $MANGA_APP_STAGE, else app-stage/
    beside the default art folder. Never inside the repository."""
    override = os.environ.get("MANGA_APP_STAGE")
    return Path(override) if override else icons.PRIVATE_DEFAULT.parent / "app-stage"


def _copy_app(src: Path, dst: Path) -> None:
    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src)
        if not path.is_file() or any(part.startswith(".") for part in rel.parts):
            continue
        if rel.as_posix() == shop_files.CONFIG:
            continue
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dst / rel)


def stage(app_root: Path, stage_root: Path, sources: Path, make=icons.make_icons):
    """Stage each app; returns {app: True if the owner's icons were made}.
    Both sources are checked before the stage is touched."""
    owners = {}
    for app in icons.APPS:
        src = sources / f"{app}.png"
        owners[app] = src.exists()
        problem = icons.source_problem(src) if owners[app] else None
        if problem is not None:
            raise SystemExit(problem)
    for app in icons.APPS:
        src = sources / f"{app}.png"
        out = stage_root / app
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        _copy_app(app_root / app, out)
        if owners[app]:
            make(src, out)
    shop_files.write_version(stage_root / "shop")
    return owners


def main() -> int:
    sources = icons.private_sources()
    target = app_stage()
    if target.resolve().is_relative_to(REPO):
        print(f"the stage {target} is inside the repository", file=sys.stderr)
        return 2
    if any((sources / f"{app}.png").exists() for app in icons.APPS):
        if sys.platform != "darwin":
            print(
                "deploy:stage-apps needs macOS to use the owner's art: it resizes with sips",
                file=sys.stderr,
            )
            return 2
        for app in icons.APPS:
            src = sources / f"{app}.png"
            if (
                src.exists()
                and icons.source_problem(src) is None
                and icons.has_alpha(src)
            ):
                print(
                    f"warning: {src} has an alpha channel; iOS shows transparent areas black",
                    file=sys.stderr,
                )
    for app, owned in stage(REPO / "app", target, sources).items():
        if owned:
            print(f"{app}: owner's icons from {sources}")
        else:
            print(
                f"warning: {app}: placeholder icons (no {sources / (app + '.png')})",
                file=sys.stderr,
            )
    print(f"staged in {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
