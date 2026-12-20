"""The shopping app's file checks (shopping-pwa design D9).

- `precache_problems`: `PRECACHE` in `sw.js` must be exactly the folder's files
  plus `config.js` (written on euterpe, never committed), minus `sw.js` and
  `vendor/README.md`.
- `vendor_problems`: every file in `vendor/` must match the sha256 in the
  `| File | Package | Version | Source | sha256 |` table of `vendor/README.md`.
- `content_version`: the first 12 hex digits of a sha256 over the precached
  committed files (`PRECACHE` minus `config.js`), in sorted order. `sw.js`'s
  `VERSION` holds it, so any change to a precached file changes the version.

    uv run --locked python scripts/app/shop_files.py                  # print the version
    uv run --locked python scripts/app/shop_files.py --write-version  # write it into sw.js
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SHOP = Path(__file__).resolve().parents[2] / "app" / "shop"
CONFIG = "config.js"
NOT_PRECACHED = frozenset({CONFIG, "sw.js", "vendor/README.md"})
PRECACHE_RE = re.compile(r"^const PRECACHE = (\[.*?\]);$", re.MULTILINE | re.DOTALL)
VERSION_RE = re.compile(r'^const VERSION = "[0-9a-f]*";$', re.MULTILINE)
VENDOR_ROW = re.compile(r"^\| `([^`]+)` +\|.*\| `([0-9a-f]{64})` +\|$", re.MULTILINE)


def committed_files(root: Path) -> list[str]:
    """The precached files that are committed: every file under `root` as a
    POSIX path, sorted, minus dotfiles (.DS_Store), config.js, sw.js and
    vendor/README.md. The one list behind both the precache check and the
    version, so they can't disagree."""
    names = []
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if not path.is_file() or any(part.startswith(".") for part in rel.parts):
            continue
        name = rel.as_posix()
        if name not in NOT_PRECACHED:
            names.append(name)
    return sorted(names)


def precache_list(root: Path) -> list[str]:
    match = PRECACHE_RE.search((root / "sw.js").read_text())
    if not match:
        raise ValueError("sw.js has no `const PRECACHE = [...];`")
    return json.loads(match.group(1))


def precache_problems(root: Path) -> list[str]:
    listed = precache_list(root)
    expected = [*committed_files(root), CONFIG]
    problems = [f"{name} is not in PRECACHE" for name in expected if name not in listed]
    problems += [
        f"{name} is in PRECACHE but not in the folder"
        for name in listed
        if name not in expected
    ]
    problems += [
        f"{name} is in PRECACHE twice"
        for name in sorted(set(listed))
        if listed.count(name) > 1
    ]
    return problems


def vendor_problems(root: Path) -> list[str]:
    vendor = root / "vendor"
    pins = dict(VENDOR_ROW.findall((vendor / "README.md").read_text()))
    present = [
        name.removeprefix("vendor/")
        for name in committed_files(root)
        if name.startswith("vendor/")
    ]
    problems = []
    for name in present:
        if name not in pins:
            problems.append(f"vendor/{name} has no row in vendor/README.md")
            continue
        actual = hashlib.sha256((vendor / name).read_bytes()).hexdigest()
        if actual != pins[name]:
            problems.append(
                f"vendor/{name}: sha256 {actual} does not match vendor/README.md"
                f" ({pins[name]})"
            )
    problems += [
        f"vendor/README.md pins vendor/{name}, which is missing"
        for name in sorted(pins)
        if name not in present
    ]
    return problems


def content_version(root: Path) -> str:
    digest = hashlib.sha256()
    for name in committed_files(root):
        digest.update(name.encode() + b"\0")
        digest.update(hashlib.sha256((root / name).read_bytes()).digest())
    return digest.hexdigest()[:12]


def write_version(root: Path) -> str:
    sw = root / "sw.js"
    version = content_version(root)
    old = sw.read_text()
    text, count = VERSION_RE.subn(f'const VERSION = "{version}";', old)
    if count != 1:
        raise ValueError('sw.js needs exactly one `const VERSION = "...";` line')
    if text != old:  # an unchanged file keeps its mtime (rsync skips it)
        sw.write_text(text)
    return version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--write-version",
        action="store_true",
        help="write the content hash into sw.js's VERSION",
    )
    parser.add_argument("--root", type=Path, default=SHOP, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.write_version:
        print(write_version(args.root))
    else:
        print(content_version(args.root))
    problems = precache_problems(args.root) + vendor_problems(args.root)
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
