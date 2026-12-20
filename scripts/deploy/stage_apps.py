"""Stage the two PWAs for deploy:sync (private-app-icons D2, D3).

    uv run --locked python scripts/deploy/stage_apps.py

Copies app/shop/ and app/triage/ (no dotfiles, no config.js) into the
gitignored .app-stage/. When the owner's source for an app exists in
`icons.private_sources()`, generates that app's four icons from it over the
placeholders, then writes the staged shop's sw.js VERSION from the staged
files. Without a source the staged files are the committed files. The owner's
art is never copied: only the icons made from it land in .app-stage/, and
nothing in it is committed.
"""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import icons  # noqa: E402
import shop_files  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
STAGE = REPO / ".app-stage"


def _copy_app(src: Path, dst: Path) -> None:
    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src)
        if not path.is_file() or any(part.startswith(".") for part in rel.parts):
            continue
        if rel.as_posix() == shop_files.CONFIG:
            continue
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dst / rel)


def stage(app_root: Path, stage_root: Path, sources: Path, make=icons.make_icons):
    """Stage each app; returns {app: True if the owner's icons were made}."""
    owners = {}
    for app in icons.APPS:
        src = sources / f"{app}.png"
        problem = icons.source_problem(src) if src.exists() else None
        if problem is not None:
            raise SystemExit(problem)
        out = stage_root / app
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        _copy_app(app_root / app, out)
        owners[app] = src.exists()
        if owners[app]:
            make(src, out)
            if app == "shop":
                shop_files.write_version(out)
    return owners


def main() -> int:
    if sys.platform != "darwin":
        print("deploy:stage-apps needs macOS: it resizes with sips", file=sys.stderr)
        return 2
    sources = icons.private_sources()
    for app, owned in stage(REPO / "app", STAGE, sources).items():
        if owned:
            print(f"{app}: owner's icons from {sources}")
        else:
            print(
                f"warning: {app}: placeholder icons (no {sources / (app + '.png')})",
                file=sys.stderr,
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
