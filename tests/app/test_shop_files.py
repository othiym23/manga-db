"""The shopping app's static files (shopping-pwa plan Task 7; design D9).

Covers the vendored files' pins, the service worker's precache list and its
content-hash VERSION, and the loader's place in the page.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHOP = REPO / "app" / "shop"

sys.path.insert(0, str(REPO / "scripts" / "app"))
from shop_files import (  # noqa: E402  (scripts/app is not a package)
    content_version,
    precache_problems,
    vendor_problems,
)


def _copy(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    shutil.copytree(SHOP, root, ignore=shutil.ignore_patterns("config.js"))
    return root


def test_precache_matches(tmp_path):
    assert precache_problems(SHOP) == []
    root = _copy(tmp_path)
    (root / "extra.js").write_text("// not listed\n")
    assert precache_problems(root) == ["extra.js is not in PRECACHE"]


def test_vendor_pins(tmp_path):
    assert vendor_problems(SHOP) == []
    root = _copy(tmp_path)
    vendored = root / "vendor" / "supabase.js"
    data = bytearray(vendored.read_bytes())
    data[0] ^= 1
    vendored.write_bytes(bytes(data))
    problems = vendor_problems(root)
    assert len(problems) == 1
    assert "vendor/supabase.js" in problems[0]


def test_version_is_content_hash():
    sw = (SHOP / "sw.js").read_text()
    version = re.search(r'^const VERSION = "([0-9a-f]{12})";$', sw, re.MULTILINE)
    assert version, "sw.js has no 12-hex VERSION"
    assert version.group(1) == content_version(SHOP)


def test_shop_config_js_ignored():
    result = subprocess.run(
        ["git", "check-ignore", "-q", "app/shop/config.js"],
        cwd=REPO,
        check=False,
    )
    assert result.returncode == 0


def test_shop_loader_script_is_in_the_body():
    # A dynamic import in <head> can run before the body exists (#171).
    page = (SHOP / "index.html").read_text()
    assert page.index("<body>") < page.index('import("./app.js")')
    assert page.index('import("./app.js")') > page.index('id="message"')
