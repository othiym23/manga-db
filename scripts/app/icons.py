"""Make the PWA's icons from app/icon-sources/ with macOS `sips`
(pwa-theme-and-icons D6, D7).

    mise run icons

Reads app/icon-sources/shop.png (square, at least 1024 px), writes
icon-180/192/512.png and icon-maskable-512.png into app/shop/, records the
source's sha256 in app/icon-sources/sources.json and rewrites the shop's
sw.js VERSION. The committed sources and icons are public placeholders, so CI
and euterpe need no image tool. The owner's copyrighted art is never committed:
it stays in `private_sources()`, and `deploy:sync` makes the deployed icons from
it into a stage folder outside the repository with `make_icons` (private-app-icons D1, D2).
"""

import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import shop_files

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "app"
SOURCES = APP / "icon-sources"
SHOP = APP / "shop"

# 新刊 is a view of the shop; /triage/ is a page with no icons (unified-app D7).
APPS = ("shop",)
SIZES = (180, 192, 512)
MASKABLE = 410  # inner size, padded to 512 so it sits in the 80% safe zone
PAD = "111113"
MIN_SOURCE = 1024

PRIVATE_DEFAULT = Path.home() / "projects" / "manga-db-private" / "icon-sources"

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def png_info(path: Path) -> tuple[int, int, int]:
    """Width, height and colour type from the IHDR chunk."""
    head = path.read_bytes()[:26]
    if len(head) < 26 or head[:8] != PNG_MAGIC or head[12:16] != b"IHDR":
        raise ValueError(f"{path}: not a PNG")
    width, height = struct.unpack(">II", head[16:24])
    return width, height, head[25]


def source_problem(path: Path) -> str | None:
    try:
        width, height, _ = png_info(path)
    except ValueError as err:
        return str(err)
    if width != height or width < MIN_SOURCE:
        return (
            f"{path}: {width}×{height}; needs a square PNG of at least {MIN_SOURCE} px"
        )
    return None


def has_alpha(path: Path) -> bool:
    return png_info(path)[2] in (4, 6)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_problems(sources: Path) -> list[str]:
    """Sources missing, unrecorded or changed against sources.json."""
    recorded_file = sources / "sources.json"
    recorded = json.loads(recorded_file.read_text()) if recorded_file.exists() else {}
    problems = []
    for app in APPS:
        path = sources / f"{app}.png"
        if not path.exists():
            problems.append(f"{path}: missing; run mise run icons")
        elif app not in recorded:
            problems.append(f"{path}: not recorded in sources.json; run mise run icons")
        elif recorded[app] != _sha256(path):
            problems.append(
                f"{path}: changed since its icons were made; run mise run icons"
            )
    return problems


def _sips(*args: str) -> None:
    done = subprocess.run(["sips", *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"sips failed ({done.returncode}): {done.stderr.strip()}")


def _check_output(path: Path, size: int) -> None:
    width, height, _ = png_info(path)
    if (width, height) != (size, size):
        raise ValueError(f"{path}: {width}×{height}, expected {size}×{size}")


def private_sources() -> Path:
    """The owner's art folder, outside the repository (private-app-icons D1):
    $MANGA_ICON_SOURCES, else ~/projects/manga-db-private/icon-sources."""
    override = os.environ.get("MANGA_ICON_SOURCES")
    return Path(override) if override else PRIVATE_DEFAULT


def make_icons(src: Path, out_dir: Path) -> None:
    """Write one app's four icons from `src` into `out_dir`."""
    for size in SIZES:
        dst = out_dir / f"icon-{size}.png"
        _sips(
            "-s", "format", "png", "-z", str(size), str(size), str(src),
            "--out", str(dst),
        )  # fmt: skip
        _check_output(dst, size)
    dst = out_dir / "icon-maskable-512.png"
    _sips(
        "-s", "format", "png", "-z", str(MASKABLE), str(MASKABLE), str(src),
        "--out", str(dst),
    )  # fmt: skip
    _sips("-p", "512", "512", "--padColor", PAD, str(dst))
    _check_output(dst, 512)


def main(argv: list[str] | None = None) -> int:
    if sys.platform != "darwin":
        print("mise run icons needs macOS: it resizes with sips", file=sys.stderr)
        return 2
    sources = {app: SOURCES / f"{app}.png" for app in APPS}
    problems = []
    for app, src in sources.items():
        if not src.exists():
            problems.append(f"{src}: missing")
        elif (problem := source_problem(src)) is not None:
            problems.append(problem)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    for app, src in sources.items():
        if has_alpha(src):
            print(
                f"warning: {src} has an alpha channel; iOS shows transparent areas black",
                file=sys.stderr,
            )
    for app, src in sources.items():
        make_icons(src, APP / app)
        print(f"{app}: wrote {len(SIZES) + 1} icons")
    (SOURCES / "sources.json").write_text(
        json.dumps(
            {app: _sha256(src) for app, src in sources.items()},
            sort_keys=True,
            indent=2,
        )
        + "\n"
    )
    print(shop_files.write_version(SHOP))
    return 0


if __name__ == "__main__":
    sys.exit(main())
