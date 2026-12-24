"""The shopping app's static files (shopping-pwa plan Task 7; design D9).

Covers the vendored files' pins, the service worker's precache list and its
content-hash VERSION, and the loader's place in the page.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHOP = REPO / "app" / "shop"

sys.path.insert(0, str(REPO / "scripts" / "app"))
from shop_files import (  # noqa: E402  (scripts/app is not a package)
    content_version,
    precache_list,
    precache_problems,
    vendor_problems,
)

sys.path.insert(0, str(REPO / "scripts" / "deploy"))
from smoke import CREDIT  # noqa: E402  (the two copies: index.html and smoke.py)


def _copy(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    shutil.copytree(SHOP, root, ignore=shutil.ignore_patterns("config.js"))
    return root


def test_precache_matches(tmp_path):
    assert precache_problems(SHOP) == []
    root = _copy(tmp_path)
    (root / "extra.js").write_text("// not listed\n")
    assert precache_problems(root) == ["extra.js is not in PRECACHE"]
    # The icons the manifest and the head name are cached for offline.
    listed = precache_list(SHOP)
    manifest = json.loads((SHOP / "manifest.json").read_text())
    named = {icon["src"] for icon in manifest["icons"]}
    html = (SHOP / "index.html").read_text()
    named |= set(
        re.findall(r'rel="(?:apple-touch-icon|icon)"[^>]*href="([^"]+)"', html)
    )
    named |= set(
        re.findall(r'href="([^"]+)"[^>]*rel="(?:apple-touch-icon|icon)"', html)
    )
    assert len(named) >= 4
    assert named <= set(listed)


def test_vendor_pins(tmp_path):
    assert vendor_problems(SHOP) == []
    names = {path.name for path in (SHOP / "vendor").iterdir()}
    assert {"supabase.js", "barcode-detector.iife.js", "zxing_reader.wasm"} <= names
    root = _copy(tmp_path)
    vendored = root / "vendor" / "supabase.js"
    data = bytearray(vendored.read_bytes())
    data[0] ^= 1
    vendored.write_bytes(bytes(data))
    problems = vendor_problems(root)
    assert len(problems) == 1
    assert "vendor/supabase.js" in problems[0]


def test_wasm_matches_zxing_sha256():
    # The wasm is the one the vendored loader was built against: its sha256 is
    # zxing-wasm's ZXING_WASM_SHA256, which the IIFE carries (design D11).
    readme = (SHOP / "vendor" / "README.md").read_text()
    pinned = re.search(r"`ZXING_WASM_SHA256` +\| `([0-9a-f]{64})`", readme)
    assert pinned, "vendor/README.md records no ZXING_WASM_SHA256"
    wasm = (SHOP / "vendor" / "zxing_reader.wasm").read_bytes()
    assert hashlib.sha256(wasm).hexdigest() == pinned.group(1)
    loader = (SHOP / "vendor" / "barcode-detector.iife.js").read_text()
    assert f"`{pinned.group(1)}`" in loader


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


class _ElementText(HTMLParser):
    """The text inside the element with the given id."""

    def __init__(self, element_id: str):
        super().__init__()
        self.element_id = element_id
        self.depth = 0
        self.text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if self.depth or ("id", self.element_id) in attrs:
            self.depth += 1

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.text.append(data)


def test_shop_page_has_credit_line():
    """Moved from test_triage_vendor.py with the triage page (unified-app)."""
    parser = _ElementText("credit")
    parser.feed((SHOP / "index.html").read_text())
    assert " ".join("".join(parser.text).split()) == CREDIT
    # In 新刊's split the credit is the page's foot, with body's bottom
    # padding gone: its margin keeps it clear of the home indicator (#500;
    # headless WebKit's inset is 0, so no stack test can show it).
    rule = re.search(
        r'html\[data-panel="triage"\] #credit \{([^}]*)\}',
        (SHOP / "shop.css").read_text(),
    )
    assert rule, "no split rule for #credit"
    assert re.search(
        r"margin:\s*0\.25rem 0 calc\(0\.25rem \+ env\(safe-area-inset-bottom\)\)",
        rule[1],
    ), rule[1]
