"""The desk's 表紙 page (spec client/desk-covers; cover-attach D1, D2, D9) in
WebKit, against the local stack, as test_shop_stack.py drives the shop. Runs
only with `pytest -m stack` (minutes; shares the session's stack).

The page's origin is the API's, as on euterpe: /desk/** is served from
app/desk/, /shop/** from app/shop/ (the page imports the shop's auth.js,
cover.js and supabase-js; config.js holds the stack's anon key), and
everything else reaches Kong. Amazon's image host is routed in every context
(to its 1×1 placeholder unless a test routes a cover), so no test reaches it;
the page's links are only read as strings.

Test rows are titled 表紙試験…; assertions look only at those rows (the list
holds every volume the stack has with no cover).
"""

import json
import re
from urllib.parse import urlparse

import psycopg
import pytest
from playwright.sync_api import expect

from tests.deploy.conftest import (
    API,
    EMAIL,
    PASSWORD,
    REPO,
    docker_available,
    fresh_code,
)
from tests.deploy.make_cover_fixtures import PLACEHOLDER, flat_jpeg

pytestmark = [
    pytest.mark.stack,
    pytest.mark.skipif(not docker_available(), reason="Docker is not available"),
]

APPS = {
    "shop": (REPO / "app" / "shop").resolve(),
    "desk": (REPO / "app" / "desk").resolve(),
}
DESK = f"{API}/desk/covers/"
TITLE = "表紙試験"
PUBLISHER = "表紙試験社"
HOMEPAGE = "https://publisher.example.invalid/"
SERIES = f"{TITLE}レーベル"
AMAZON_URL = "https://www.amazon.co.jp/dp/4009700000"
PUBLISHER_URL = "https://publisher.example.invalid/books/1"
MIME = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".png": "image/png",
    ".wasm": "application/wasm",
}
COVER_HOST = "https://images-na.ssl-images-amazon.com"
COVER_ROUTE = f"{COVER_HOST}/**"
COVER_CORS = {"access-control-allow-origin": "*"}
CHIP_KEY = "desk.covers.chip"


def _isbn13(stem: str) -> str:
    """A valid ISBN-13 from its first 12 digits."""
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(stem))
    return stem + str(-total % 10)


def _isbn10(isbn13: str) -> str:
    """The ISBN-10 of a 978 ISBN-13 (Amazon's image code)."""
    body = isbn13[3:12]
    total = sum(int(d) * (10 - i) for i, d in enumerate(body))
    check = -total % 11
    return body + ("X" if check == 10 else str(check))


def _placeholder(route) -> None:
    route.fulfill(
        body=PLACEHOLDER.read_bytes(), content_type="image/gif", headers=COVER_CORS
    )


def _clear_world(stack) -> None:
    """Delete every row these tests made: the 著作 titled 表紙試験… with their
    volumes, copies, origin rows, covers and fetch rows; the シリーズ; the
    出版社."""
    works = "SELECT id FROM 著作 WHERE title LIKE %(like)s"
    expressions = f"SELECT id FROM 表現形 WHERE 著作_id IN ({works})"
    volumes = f"SELECT id FROM 巻 WHERE 表現形_id IN ({expressions})"
    manifestations = f"SELECT id FROM 体現形 WHERE 巻_id IN ({volumes})"
    copies = f"SELECT id FROM 個別資料 WHERE 体現形_id IN ({manifestations})"
    statements = [
        # The origin rows the inserts' triggers made, as the shop's clean-up.
        *(
            f"DELETE FROM {table} WHERE 個別資料_id IN ({copies})"
            for table in ("item_origin_shop_add", "item_origin_airtable", "item_origin")
        ),
        *(
            f"DELETE FROM {table} WHERE 体現形_id IN ({manifestations})"
            for table in (
                "release_origin_shop_add",
                "release_origin_airtable",
                "release_origin_harvest",
                "release_origin_search",
                "release_origin",
            )
        ),
        f"DELETE FROM cover_fetch WHERE 体現形_id IN ({manifestations})",
        f"DELETE FROM 個別資料 WHERE 体現形_id IN ({manifestations})",
        f"DELETE FROM 書影 WHERE 体現形_id IN ({manifestations})",
        f"DELETE FROM 体現形_シリーズ WHERE 体現形_id IN ({manifestations})",
        f"DELETE FROM 体現形 WHERE id IN ({manifestations})",
        f"DELETE FROM 巻 WHERE id IN ({volumes})",
        f"DELETE FROM edition_run WHERE 表現形_id IN ({expressions})",
        f"DELETE FROM 表現形 WHERE id IN ({expressions})",
        "DELETE FROM 著作 WHERE title LIKE %(like)s",
        "DELETE FROM シリーズ WHERE name = %(series)s",
        "DELETE FROM 出版社 WHERE native_name = %(publisher)s",
    ]
    params = {"like": f"{TITLE}%", "series": SERIES, "publisher": PUBLISHER}
    with psycopg.connect(stack["dsn"]) as conn:
        for statement in statements:
            conn.execute(statement, params)


def _volume(conn, title, publisher, isbn, status, series=None, **links) -> int:
    """One 著作 with one 巻, 体現形 and copy; returns the 体現形 id."""
    (work,) = conn.execute(
        "INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES (%s, %s) RETURNING id",
        (title, title),
    ).fetchone()
    (expression,) = conn.execute(
        "INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント) "
        "VALUES (%s, 'ja', true, %s) RETURNING id",
        (work, f"{title}. ja"),
    ).fetchone()
    conn.execute(
        "INSERT INTO edition_run (表現形_id, edition_type) VALUES (%s, '単行本')",
        (expression,),
    )
    (volume,) = conn.execute(
        "INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (%s, '単行本', '1') "
        "RETURNING id",
        (expression,),
    ).fetchone()
    (manifestation,) = conn.execute(
        "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示, "
        "amazon_url, publisher_url) "
        "VALUES (%s, '冊子', %s, %s, '通常版', %s, %s) RETURNING id",
        (
            volume,
            isbn,
            publisher,
            links.get("amazon_url"),
            links.get("publisher_url"),
        ),
    ).fetchone()
    if series is not None:
        conn.execute(
            "INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (%s, %s)",
            (manifestation, series),
        )
    conn.execute(
        "INSERT INTO 個別資料 (体現形_id, status) VALUES (%s, %s)",
        (manifestation, status),
    )
    return manifestation


@pytest.fixture(scope="module")
def world(stack, owner):
    """表紙試験社 (with a homepage) and its シリーズ, and one volume each:

    - want: `want`, no cover, no stored links;
    - covered: `purchased`, with a main 書影;
    - queued: `queued`, no cover;
    - linked: `want`, with a stored amazon_url and publisher_url;
    - digital: `digital-only`, a 979 ISBN (no Amazon code).

    Module-scoped: no test writes to the database. Returns the 体現形 ids by
    name, and the ISBNs."""
    _clear_world(stack)
    isbns = {
        "want": _isbn13("978400970001"),
        "covered": _isbn13("978400970002"),
        "queued": _isbn13("978400970003"),
        "linked": _isbn13("978400970004"),
        "digital": _isbn13("979100970005"),
    }
    with psycopg.connect(stack["dsn"]) as conn:
        (publisher,) = conn.execute(
            "INSERT INTO 出版社 (native_name, english_name, homepage_url) "
            "VALUES (%s, 'Hyoushi Shiken', %s) RETURNING id",
            (PUBLISHER, HOMEPAGE),
        ).fetchone()
        (series,) = conn.execute(
            "INSERT INTO シリーズ (出版社_id, name, 読み) "
            "VALUES (%s, %s, 'ヒョウシシケン') RETURNING id",
            (publisher, SERIES),
        ).fetchone()
        ids = {
            "want": _volume(
                conn, f"{TITLE}A", publisher, isbns["want"], "want", series
            ),
            "covered": _volume(
                conn, f"{TITLE}B", publisher, isbns["covered"], "purchased", series
            ),
            "queued": _volume(conn, f"{TITLE}C", publisher, isbns["queued"], "queued"),
            "linked": _volume(
                conn,
                f"{TITLE}D",
                publisher,
                isbns["linked"],
                "want",
                amazon_url=AMAZON_URL,
                publisher_url=PUBLISHER_URL,
            ),
            "digital": _volume(
                conn, f"{TITLE}E", publisher, isbns["digital"], "digital-only"
            ),
        }
        conn.execute(
            "INSERT INTO 書影 (体現形_id, image_path, image_mime, is_main) "
            "VALUES (%s, %s, 'image/png', true)",
            (ids["covered"], f"desk-test/{ids['covered']}.png"),
        )
    yield {"ids": ids, "isbns": isbns}
    _clear_world(stack)


def _desk_context(webkit, stack):
    """A browser context that serves app/desk/ at /desk/ and app/shop/ at
    /shop/ (config.js holding the stack's anon key), with Amazon's image host
    answering its placeholder."""
    config = f'export const anonKey = "{stack["keys"]["ANON_KEY"]}";\n'

    def serve(route):
        app, _, name = urlparse(route.request.url).path.lstrip("/").partition("/")
        if name.endswith("/") or not name:
            name += "index.html"
        if app == "shop" and name == "config.js":
            route.fulfill(body=config, content_type=MIME[".js"])
            return
        root = APPS[app]
        path = (root / name).resolve()
        if not path.is_file() or not path.is_relative_to(root):
            route.fulfill(status=404, body="not found")
            return
        route.fulfill(
            body=path.read_bytes(),
            content_type=MIME.get(path.suffix, "application/octet-stream"),
        )

    context = webkit.new_context(
        service_workers="block", viewport={"width": 1280, "height": 900}
    )
    context.route(f"{API}/shop/**", serve)
    context.route(f"{API}/desk/**", serve)
    context.route(COVER_ROUTE, _placeholder)
    return context


def _password(page) -> None:
    page.fill("#signin input[name=email]", EMAIL)
    page.fill("#signin input[name=password]", PASSWORD)
    page.click("#signin button[type=submit]")
    expect(page.locator("#otp")).to_be_visible()


def _row(page, manifestation: int):
    return page.locator(f'#list li.row[data-manifestation-id="{manifestation}"]')


def _chip(page, group: str):
    return page.locator(f'#chips button[data-group="{group}"]')


@pytest.fixture(scope="module")
def desk_aal2_context(stack, owner, webkit):
    """One context signed in on the desk with the password and a TOTP code."""
    context = _desk_context(webkit, stack)
    page = context.new_page()
    page.goto(DESK)
    _password(page)
    page.fill("#otp input[name=code]", fresh_code(owner))
    page.click("#otp button[type=submit]")
    expect(page.locator("#chips")).to_be_visible()
    page.close()
    yield context
    context.close()


@pytest.fixture
def desk(desk_aal2_context, world):
    """A new page in the aal2 context, at the list, with the world drawn.
    The chip choice is cleared afterwards."""
    page = desk_aal2_context.new_page()
    page.goto(DESK)
    expect(_row(page, world["ids"]["want"])).to_be_visible()
    yield page
    page.evaluate(f"localStorage.removeItem({json.dumps(CHIP_KEY)})")
    page.close()


def test_desk_lists_want_without_cover(world, desk):
    """Scenario: A volume with no cover is listed (with 「欲しい」)."""
    row = _row(desk, world["ids"]["want"])
    expect(row.locator(".title")).to_contain_text(f"{TITLE}A")
    expect(row.locator(".title .volume")).to_have_text("1")
    expect(row.locator(".where")).to_have_text(f"{PUBLISHER} › {SERIES}")
    expect(row.locator(".isbn")).to_contain_text(world["isbns"]["want"])
    expect(row.locator(".groups")).to_have_text("欲しい")
    expect(row.locator("input.cover-url")).to_be_visible()
    # Under its 出版社 › シリーズ heading.
    mark = desk.locator(f'li.row[data-manifestation-id="{world["ids"]["want"]}"]')
    heading = desk.locator("#list section", has=mark).locator("h2")
    expect(heading).to_have_text(f"{PUBLISHER} › {SERIES}")


def test_desk_hides_volume_with_cover(world, desk):
    """Scenario: A volume with a cover is not listed."""
    expect(_row(desk, world["ids"]["queued"])).to_be_visible()
    expect(_row(desk, world["ids"]["covered"])).to_have_count(0)


def test_desk_chip_queued_only(world, desk):
    """Scenario: Narrowed to queued. Every chip starts on, each with a count;
    the choice is kept in localStorage across a reload. With every chip off,
    the page says no group is chosen (not that every volume has a cover)."""
    ids = world["ids"]
    for group in ("owned", "wanted", "queued", "digital"):
        expect(_chip(desk, group)).to_have_attribute("aria-pressed", "true")
        expect(_chip(desk, group).locator(".count")).to_have_text(re.compile(r"^\d+$"))
    expect(_chip(desk, "queued")).to_contain_text("後で")
    for group in ("owned", "wanted", "digital"):
        _chip(desk, group).click()
    expect(_row(desk, ids["queued"])).to_be_visible()
    for name in ("want", "linked", "digital"):
        expect(_row(desk, ids[name])).to_be_hidden()
    assert json.loads(
        desk.evaluate(f"localStorage.getItem({json.dumps(CHIP_KEY)})")
    ) == ["queued"]
    desk.reload()
    expect(_row(desk, ids["queued"])).to_be_visible()
    expect(_row(desk, ids["want"])).to_be_hidden()
    expect(_chip(desk, "wanted")).to_have_attribute("aria-pressed", "false")
    expect(desk.locator("#empty")).to_be_hidden()
    _chip(desk, "queued").click()
    expect(desk.locator("#empty")).to_have_text("表示する区分がありません")


def test_desk_links(world, desk):
    """Scenarios: Stored links, and No stored Amazon link (the ISBN search,
    and the 出版社's homepage). Each opens in a new tab."""
    ids, isbns = world["ids"], world["isbns"]
    expected = {
        "linked": (AMAZON_URL, PUBLISHER_URL),
        "want": (f"https://www.amazon.co.jp/s?k={isbns['want']}", HOMEPAGE),
    }
    for name, (amazon, publisher) in expected.items():
        row = _row(desk, ids[name])
        for cls, href in (("amazon", amazon), ("publisher", publisher)):
            link = row.locator(f"a.{cls}")
            expect(link).to_have_attribute("href", href)
            expect(link).to_have_attribute("target", "_blank")
            expect(link).to_have_attribute("rel", "noopener noreferrer")


def test_desk_not_signed_in_lists_nothing(stack, owner, webkit, world):
    """Scenario: Not signed in. Signed out, and then with the password alone
    (aal1), the page shows the sign-in and lists nothing."""
    context = _desk_context(webkit, stack)
    try:
        page = context.new_page()
        page.goto(DESK)
        expect(page.locator("#signin")).to_be_visible()
        expect(page.locator("#app")).to_be_hidden()
        _password(page)
        expect(page.locator("#app")).to_be_hidden()
        expect(page.locator("#list li.row")).to_have_count(0)
    finally:
        context.close()


def test_desk_stand_in_label(world, desk):
    """Stand-in or nothing (D2): Amazon's 1×1 GIF reads 「表紙なし」, a real
    image 「Amazonの仮表紙」, and an ISBN with no Amazon code 「表紙なし」
    with no image, so no request. Amazon's image host is routed in every
    context, so nothing reaches it; this test's route serves each code."""
    ids, isbns = world["ids"], world["isbns"]
    jpeg = flat_jpeg(10, 15)
    seen = []

    def cover(route):
        seen.append(route.request.url)
        if _isbn10(isbns["queued"]) in route.request.url:
            route.fulfill(body=jpeg, content_type="image/jpeg", headers=COVER_CORS)
        else:
            _placeholder(route)

    desk.route(COVER_ROUTE, cover)
    desk.reload()
    expected = {"want": "表紙なし", "queued": "Amazonの仮表紙", "digital": "表紙なし"}
    for name, label in expected.items():
        row = _row(desk, ids[name])
        row.scroll_into_view_if_needed()
        expect(row.locator(".stand-in")).to_have_text(label)
    assert any(_isbn10(isbns["queued"]) in url for url in seen)
    assert any(_isbn10(isbns["want"]) in url for url in seen)
    expect(_row(desk, ids["digital"]).locator("img")).to_have_count(0)
