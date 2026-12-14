"""The shopping app (spec client/shopping-pwa; design D8, D9, D12, D15) in
WebKit, against the local stack, as test_stack.py drives the triage page.
Runs only with `pytest -m stack` (minutes; shares the session's stack).

The page's origin is the API's, as on euterpe: /shop/** is served from
app/shop/ (with a config.js holding the stack's anon key), and everything else
reaches Kong. Service workers are blocked, since Playwright routes no
service-worker request in WebKit: the routed files stand in for the precache.
Offline is `context.set_offline(True)`, which still lets the routed /shop/**
requests be fulfilled (checked in WebKit, 2026-12-14) while /rest, /auth and
/storage fail.

Test rows are titled 買物試験…; assertions look only at those rows.
"""

from urllib.parse import urlparse

import psycopg
import pytest
import smoke
from playwright.sync_api import expect

from tests.deploy.conftest import (
    API,
    EMAIL,
    PASSWORD,
    REPO,
    docker_available,
    fresh_code,
)

pytestmark = [
    pytest.mark.stack,
    pytest.mark.skipif(not docker_available(), reason="Docker is not available"),
]

APP = (REPO / "app" / "shop").resolve()
SHOP = f"{API}/shop/"
TITLE = "買物試験"
PUBLISHER = "買物試験社"
MIME = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".png": "image/png",
    ".wasm": "application/wasm",
}


def _isbn13(stem: str) -> str:
    """A valid ISBN-13 from its first 12 digits."""
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(stem))
    return stem + str(-total % 10)


def _clear_world(stack) -> None:
    """Delete every row the shop tests made (titles starting 買物試験)."""
    works = "SELECT id FROM 著作 WHERE title LIKE %s"
    expressions = f"SELECT id FROM 表現形 WHERE 著作_id IN ({works})"
    volumes = f"SELECT id FROM 巻 WHERE 表現形_id IN ({expressions})"
    manifestations = f"SELECT id FROM 体現形 WHERE 巻_id IN ({volumes})"
    like = (f"{TITLE}%",)
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            f"DELETE FROM 個別資料 WHERE 体現形_id IN ({manifestations})", like
        )
        conn.execute(f"DELETE FROM 体現形 WHERE id IN ({manifestations})", like)
        conn.execute(f"DELETE FROM 巻 WHERE id IN ({volumes})", like)
        conn.execute(
            f"DELETE FROM edition_run WHERE 表現形_id IN ({expressions})", like
        )
        conn.execute(f"DELETE FROM 表現形 WHERE id IN ({expressions})", like)
        conn.execute("DELETE FROM 著作 WHERE title LIKE %s", like)


def _world(stack) -> dict:
    """A fresh world: one 出版社 and one 著作 (買物試験A) with two volumes, each
    with a `want` copy. Returns {"want": [個別資料 ids]}; later tasks add to it."""
    _clear_world(stack)
    with psycopg.connect(stack["dsn"]) as conn:
        publisher = (
            conn.execute(
                "INSERT INTO 出版社 (native_name, english_name) VALUES (%s, 'Kaimono') "
                "ON CONFLICT DO NOTHING RETURNING id",
                (PUBLISHER,),
            ).fetchone()
            or conn.execute(
                "SELECT id FROM 出版社 WHERE native_name = %s", (PUBLISHER,)
            ).fetchone()
        )
        title = f"{TITLE}A"
        (work_id,) = conn.execute(
            "INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES (%s, %s) "
            "RETURNING id",
            (title, title),
        ).fetchone()
        (expression,) = conn.execute(
            "INSERT INTO 表現形 (著作_id, language, is_original, "
            "典拠形アクセス・ポイント) VALUES (%s, 'ja', true, %s) RETURNING id",
            (work_id, f"{title}. ja"),
        ).fetchone()
        conn.execute(
            "INSERT INTO edition_run (表現形_id, edition_type) VALUES (%s, '単行本')",
            (expression,),
        )
        want = []
        for volume in ("1", "2"):
            (volume_id,) = conn.execute(
                "INSERT INTO 巻 (表現形_id, edition_type, 巻次) "
                "VALUES (%s, '単行本', %s) RETURNING id",
                (expression, volume),
            ).fetchone()
            (manifestation,) = conn.execute(
                "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示) "
                "VALUES (%s, '冊子', %s, %s, '通常版') RETURNING id",
                (volume_id, _isbn13(f"97840099100{volume}"), publisher[0]),
            ).fetchone()
            (copy_id,) = conn.execute(
                "INSERT INTO 個別資料 (体現形_id, status) VALUES (%s, 'want') "
                "RETURNING id",
                (manifestation,),
            ).fetchone()
            want.append(copy_id)
    return {"want": want}


def _shop_context(webkit, stack):
    """A browser context that serves app/shop/ at /shop/, with config.js
    holding the stack's anon key, and no service worker."""
    config = f'export const anonKey = "{stack["keys"]["ANON_KEY"]}";\n'

    def serve(route):
        name = urlparse(route.request.url).path.removeprefix("/shop/")
        name = name or "index.html"
        if name == "config.js":
            route.fulfill(body=config, content_type=MIME[".js"])
            return
        path = (APP / name).resolve()
        if not path.is_file() or not path.is_relative_to(APP):
            route.fulfill(status=404, body="not found")
            return
        route.fulfill(
            body=path.read_bytes(),
            content_type=MIME.get(path.suffix, "application/octet-stream"),
        )

    context = webkit.new_context(service_workers="block")
    context.route(f"{API}/shop/**", serve)
    return context


def _password(page) -> None:
    page.fill("#signin input[name=email]", EMAIL)
    page.fill("#signin input[name=password]", PASSWORD)
    page.click("#signin button[type=submit]")
    expect(page.locator("#otp")).to_be_visible()


def _cards(page):
    return page.locator("article.card")


def _card(page, copy_id: int):
    return page.locator(f'article.card[data-copy-id="{copy_id}"]')


def _app_shown(page) -> None:
    """Wait until the app view is up (the bottom bar shows only there)."""
    expect(page.locator("#bar")).to_be_visible()


@pytest.fixture
def shop_page(stack, owner, webkit):
    """The app in a fresh, signed-out context."""
    context = _shop_context(webkit, stack)
    page = context.new_page()
    page.goto(SHOP)
    expect(page.locator("#signin")).to_be_visible()
    yield page
    context.close()


@pytest.fixture(scope="module")
def shop_aal2_context(stack, owner, webkit):
    """One context signed in with the password and a TOTP code, shared by the
    tests that need aal2, so each does not wait for a new 30 s window."""
    context = _shop_context(webkit, stack)
    page = context.new_page()
    page.goto(SHOP)
    _password(page)
    page.fill("#otp input[name=code]", fresh_code(owner))
    page.click("#otp button[type=submit]")
    _app_shown(page)
    page.close()
    yield context
    context.close()


@pytest.fixture
def shop_signed_in(stack, shop_aal2_context):
    """A new page in the aal2 context, at the app view."""
    page = shop_aal2_context.new_page()
    page.goto(SHOP)
    _app_shown(page)
    yield page
    page.close()


@pytest.fixture
def world(stack):
    yield _world(stack)
    _clear_world(stack)


def test_password_alone_shows_nothing(stack, world, shop_page):
    _password(shop_page)
    expect(shop_page.locator("#message")).to_be_hidden()
    shop_page.wait_for_load_state("networkidle")
    expect(_cards(shop_page)).to_have_count(0)
    expect(shop_page.locator("#bar")).to_be_hidden()


# The stored supabase-js session (auth.storageKey "manga-megami-shop"):
# EXPIRE_SESSION backdates expires_at and returns the original for
# RESTORE_SESSION, since the aal2 context is shared across the module.
EXPIRE_SESSION = """() => {
  const saved = localStorage.getItem("manga-megami-shop");
  const session = JSON.parse(saved);
  session.expires_at = Math.floor(Date.now() / 1000) - 60;
  localStorage.setItem("manga-megami-shop", JSON.stringify(session));
  return saved;
}"""
RESTORE_SESSION = """(saved) => localStorage.setItem("manga-megami-shop", saved)"""


def test_launch_offline_shows_cache(stack, world, shop_signed_in):
    page = shop_signed_in
    page.reload()  # the world was made after the fixture's first load
    for copy_id in world["want"]:
        expect(_card(page, copy_id)).to_be_visible()
    expect(page.locator("#offline")).to_be_hidden()
    page.context.set_offline(True)
    saved = None
    try:
        page.reload()
        for copy_id in world["want"]:
            expect(_card(page, copy_id)).to_be_visible()
        expect(page.locator("#offline")).to_be_visible()
        # An hour after the last online use the access token has expired:
        # still the cache and #offline, never the sign-in form (review C1).
        saved = page.evaluate(EXPIRE_SESSION)
        page.reload()
        for copy_id in world["want"]:
            expect(_card(page, copy_id)).to_be_visible()
        expect(page.locator("#offline")).to_be_visible()
        expect(page.locator("#signin")).to_be_hidden()
    finally:
        page.context.set_offline(False)
        if saved is not None:
            page.evaluate(RESTORE_SESSION, saved)


def test_language_toggle(shop_signed_in):
    page = shop_signed_in
    bar = page.locator("#bar button[data-view]")
    expect(bar).to_have_text(["スキャン", "検索", "会計"])
    page.click("#lang")
    expect(bar).to_have_text(["Scan", "Search", "Checkout"])
    page.click("#lang")
    expect(bar).to_have_text(["スキャン", "検索", "会計"])


def test_shop_credit_line(shop_page):
    expect(shop_page.locator("#credit")).to_have_text(smoke.CREDIT)
