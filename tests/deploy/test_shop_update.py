"""The shopping app's update (shopping-pwa design D9, D17): after a deploy,
one launch runs one version, the new one, with its service worker. Runs only
with `pytest -m stack`, as the other WebKit tests do, but needs no stack: the
app is served from a copy of app/shop/ by a local HTTP server, since
Playwright routes no service-worker request in WebKit. The API calls the page
makes there fail, which leaves it at sign-in; only the files matter here.
"""

import functools
import shutil
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.sync_api import expect

from tests.deploy.conftest import REPO

sys.path.insert(0, str(REPO / "scripts" / "app"))
from shop_files import write_version  # noqa: E402  (scripts/app is not a package)

pytestmark = pytest.mark.stack

SHOP = REPO / "app" / "shop"
# What a build's index.html and app.js carry, to tell the builds apart.
BUILD_META = 'meta[name="shop-test-build"]'


class _Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def served(tmp_path):
    """app/shop/ at http://127.0.0.1:<port>/shop/, with a config.js."""
    root = tmp_path / "site"
    shop = root / "shop"
    shutil.copytree(SHOP, shop, ignore=shutil.ignore_patterns("config.js"))
    (shop / "config.js").write_text('export const anonKey = "test";\n')
    handler = functools.partial(_Handler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield shop, f"http://127.0.0.1:{server.server_address[1]}/shop/"
    server.shutdown()


def _deploy(shop, build: int) -> None:
    """A new build, as deploy:sync leaves it: index.html and app.js changed,
    and sw.js's VERSION their new content hash."""
    index = shop / "index.html"
    lines = [
        line for line in index.read_text().splitlines() if "shop-test-build" not in line
    ]
    at = lines.index('    <meta charset="utf-8" />') + 1
    lines.insert(at, f'    <meta name="shop-test-build" content="{build}" />')
    index.write_text("\n".join(lines) + "\n")
    with (shop / "app.js").open("a") as app:
        app.write(f"\nwindow.shopTestBuild = {build};\n")
    write_version(shop)


def _build(page):
    return page.evaluate(
        """() => [
          document.querySelector('meta[name="shop-test-build"]')?.content ?? null,
          window.shopTestBuild ?? null,
        ]"""
    )


# The registration has no worker installing or waiting: the update checks the
# last navigation started are over. Async, so polled with evaluate, which
# awaits it: wait_for_function takes the returned Promise as truthy and
# returns at once (#470).
SETTLED = """async () => {
  const registration = await navigator.serviceWorker.getRegistration();
  return registration.installing === null && registration.waiting === null;
}"""


def _settled(page, timeout: float = 15) -> None:
    deadline = time.monotonic() + timeout
    while not page.evaluate(SETTLED):
        assert time.monotonic() < deadline, "the update checks never settled"
        page.wait_for_timeout(50)


def _controlled(page) -> None:
    page.wait_for_function("() => navigator.serviceWorker.controller !== null")


def test_one_version_after_update(webkit, served):
    shop, url = served
    context = webkit.new_context()
    page = context.new_page()
    try:
        page.goto(url)
        _controlled(page)
        assert _build(page) == [None, None]

        # A launch after a deploy: the cached build loads first, and the new
        # worker it finds takes over; the page then reloads into the new
        # build, its HTML and its scripts alike.
        _deploy(shop, 2)
        page.reload()
        expect(page.locator(BUILD_META)).to_have_attribute(
            "content", "2", timeout=15000
        )
        page.wait_for_function("() => window.shopTestBuild === 2")
        assert _build(page) == ["2", 2]

        # Back from the background with no navigation (an iOS home-screen
        # app resumed): the update is looked for then, and taken the same way.
        _settled(page)
        page.wait_for_timeout(3000)  # WebKit's own check, after a navigation
        _deploy(shop, 3)
        page.wait_for_timeout(2000)
        assert _build(page) == ["2", 2]  # nothing looks for it by itself
        page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
        expect(page.locator(BUILD_META)).to_have_attribute(
            "content", "3", timeout=15000
        )
        page.wait_for_function("() => window.shopTestBuild === 3")
        assert _build(page) == ["3", 3]
    finally:
        context.close()
