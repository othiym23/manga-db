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

import hashlib
import json
import re
from urllib.parse import urlparse

import psycopg
import pytest
import requests
from playwright.sync_api import expect

from tests.deploy.conftest import (
    API,
    IMAGE_HOST_FILES,
    EMAIL,
    PASSWORD,
    REPO,
    compose,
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


def _clear_world(stack, title=TITLE, series=SERIES, publisher=PUBLISHER) -> None:
    """Delete every row a world made: the 著作 titled `title`… with their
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
    params = {"like": f"{title}%", "series": series, "publisher": publisher}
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


# ---- Attaching a cover (spec client/desk-covers: A cover is attached from a
# URL with its bytes unchanged, A host that blocks the browser is fetched by
# the queue, The image is checked before it is saved, A saved cover is the
# volume's main cover; cover-attach D3, D4, D6, D7). These tests write (a
# 書影, an object, cover_fetch rows), so each has its own volume, made and
# cleared by `attach_world`; the read-only `world` stays as it is.

ATTACH_TITLE = "表紙保存試験"
ATTACH_PUBLISHER = "表紙保存試験社"
ATTACH_SERIES = f"{ATTACH_TITLE}レーベル"
AMAZON_IMAGES = "https://m.media-amazon.com"


def _clear_objects(stack, ids) -> None:
    """Removes the cover_image objects saved under these 体現形 ids, through
    Storage's API (the objects table refuses a direct DELETE)."""
    service = stack["keys"]["SERVICE_ROLE_KEY"]
    headers = {"apikey": service, "Authorization": f"Bearer {service}"}
    for manifestation in ids:
        listed = requests.post(
            f"{API}/storage/v1/object/list/cover_image",
            headers=headers,
            json={"prefix": f"{manifestation}/", "limit": 100},
            timeout=20,
        )
        names = [f"{manifestation}/{o['name']}" for o in listed.json() or []]
        if names:
            requests.delete(
                f"{API}/storage/v1/object/cover_image",
                headers=headers,
                json={"prefixes": names},
                timeout=20,
            ).raise_for_status()


_attach_isbn = iter(range(1, 100))


@pytest.fixture
def attach_world(stack, owner):
    """One `want` volume with no cover, its own 出版社 and シリーズ, cleared
    afterwards with its 書影, cover_fetch rows and stored objects. Returns
    its 体現形 id."""
    _clear_world(stack, ATTACH_TITLE, ATTACH_SERIES, ATTACH_PUBLISHER)
    isbn = _isbn13(f"97840098{next(_attach_isbn):04d}")
    with psycopg.connect(stack["dsn"]) as conn:
        (publisher,) = conn.execute(
            "INSERT INTO 出版社 (native_name, english_name) "
            "VALUES (%s, 'Hyoushi Hozon Shiken') RETURNING id",
            (ATTACH_PUBLISHER,),
        ).fetchone()
        (series,) = conn.execute(
            "INSERT INTO シリーズ (出版社_id, name, 読み) "
            "VALUES (%s, %s, 'ヒョウシホゾンシケン') RETURNING id",
            (publisher, ATTACH_SERIES),
        ).fetchone()
        manifestation = _volume(
            conn, f"{ATTACH_TITLE}A", publisher, isbn, "want", series
        )
    yield manifestation
    _clear_objects(stack, [manifestation])
    _clear_world(stack, ATTACH_TITLE, ATTACH_SERIES, ATTACH_PUBLISHER)


@pytest.fixture
def attach(desk_aal2_context, attach_world):
    """A page at the list with attach_world's row drawn: (page, 体現形 id)."""
    page = desk_aal2_context.new_page()
    page.goto(DESK)
    expect(_row(page, attach_world)).to_be_visible()
    yield page, attach_world
    page.close()


def _paste(page, manifestation: int, text=None, file=False) -> None:
    """Dispatches a paste on the row's URL field: `text` as text/plain,
    and/or an image file (a clipboard image)."""
    page.evaluate(
        """([id, text, file]) => {
          const field = document.querySelector(
            `#list li.row[data-manifestation-id="${id}"] input.cover-url`);
          const data = new DataTransfer();
          if (text != null) data.setData("text/plain", text);
          if (file) data.items.add(new File([new Uint8Array([0xff, 0xd8, 0xff])],
            "image.jpg", { type: "image/jpeg" }));
          field.dispatchEvent(new ClipboardEvent("paste",
            { clipboardData: data, bubbles: true, cancelable: true }));
        }""",
        [manifestation, text, file],
    )


def _drop(page, manifestation: int, uri_list=None, file=False) -> None:
    """Dispatches a drop on the row: `uri_list` as text/uri-list (an image
    dragged from another tab), and/or a file (from Finder)."""
    page.evaluate(
        """([id, uriList, file]) => {
          const row = document.querySelector(
            `#list li.row[data-manifestation-id="${id}"]`);
          const data = new DataTransfer();
          if (uriList != null) data.setData("text/uri-list", uriList);
          if (file) data.items.add(new File([new Uint8Array([0xff, 0xd8, 0xff])],
            "image.jpg", { type: "image/jpeg" }));
          for (const type of ["dragenter", "dragover", "drop"]) {
            row.dispatchEvent(new DragEvent(type,
              { dataTransfer: data, bubbles: true, cancelable: true }));
          }
        }""",
        [manifestation, uri_list, file],
    )


def _stored_sha256(page, path: str) -> str:
    """The sha256 of the cover_image object at path, read back through
    Storage with the page's (the owner's) session."""
    return page.evaluate(
        """async (path) => {
          const { db } = await import("/shop/auth.js");
          const { data, error } = await db.storage.from("cover_image").download(path);
          if (error) throw new Error(error.message);
          const digest = await crypto.subtle.digest("SHA-256", await data.arrayBuffer());
          return [...new Uint8Array(digest)]
            .map((b) => b.toString(16).padStart(2, "0")).join("");
        }""",
        path,
    )


def _covers(stack, manifestation: int) -> list[tuple[str, str, bool]]:
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            "SELECT image_path, image_mime, is_main FROM 書影 WHERE 体現形_id = %s",
            (manifestation,),
        ).fetchall()


def _fetch_rows(stack, manifestation: int) -> int:
    with psycopg.connect(stack["dsn"]) as conn:
        (count,) = conn.execute(
            "SELECT count(*) FROM cover_fetch WHERE 体現形_id = %s", (manifestation,)
        ).fetchone()
    return count


def _save_and_check(page, stack, manifestation: int, name: str, mime: str) -> None:
    """Saves the preview, then: the row leaves the list, the volume's main
    書影 is the object `<id>/<sha256>.<ext>`, and the object's bytes are the
    served file's."""
    row = _row(page, manifestation)
    row.locator(".preview button.save").click()
    expect(row).to_have_count(0)
    body = IMAGE_HOST_FILES[name][0]
    sha = hashlib.sha256(body).hexdigest()
    ext = {"image/jpeg": "jpg", "image/png": "png"}[mime]
    assert _covers(stack, manifestation) == [
        (f"{manifestation}/{sha}.{ext}", mime, True)
    ]
    assert _stored_sha256(page, f"{manifestation}/{sha}.{ext}") == sha
    assert _fetch_rows(stack, manifestation) == 0


def test_cors_url_saved_byte_for_byte(stack, image_host, attach):
    """Scenarios: Stored byte for byte; Saved and listed no more. A host that
    allows CORS (here behind a redirect) is read by the browser."""
    page, manifestation = attach
    _paste(page, manifestation, f"{image_host['base']}/redirect/cover.jpg")
    preview = _row(page, manifestation).locator(".preview")
    expect(preview.locator(".via")).to_have_text("ブラウザで取得")
    expect(preview.locator(".info")).to_contain_text("JPEG")
    expect(preview.locator(".info")).to_contain_text("700×1000")
    expect(preview.locator(".small")).to_have_count(0)
    _save_and_check(page, stack, manifestation, "cover.jpg", "image/jpeg")


def test_save_retried_after_a_race(stack, image_host, attach):
    """#467: a save that loses a race with another tab (attach_main_cover
    answers 40001) is tried once more, and the owner never sees the code.
    The error body is PostgREST's (the shape covers.js reads: code, message)."""
    page, manifestation = attach
    calls = []

    def race_once(route):
        calls.append(1)
        if len(calls) == 1:
            route.fulfill(
                status=409,
                json={
                    "code": "40001",
                    "details": None,
                    "hint": None,
                    "message": "could not serialize access due to concurrent update",
                },
            )
        else:
            route.continue_()

    page.route("**/rpc/attach_main_cover", race_once)
    _paste(page, manifestation, f"{image_host['base']}/redirect/cover.jpg")
    expect(_row(page, manifestation).locator(".preview .info")).to_contain_text("JPEG")
    _save_and_check(page, stack, manifestation, "cover.jpg", "image/jpeg")
    assert len(calls) == 2
    expect(page.locator("body")).not_to_contain_text("40001")


def _requests_made(stack) -> int:
    """How many cover_fetch rows were ever made: the identity's last value."""
    with psycopg.connect(stack["dsn"]) as conn:
        (last,) = conn.execute(
            "SELECT pg_sequence_last_value("
            "pg_get_serial_sequence('cover_fetch', 'id')::regclass)"
        ).fetchone()
    return last or 0


def test_blocked_url_goes_through_queue(stack, fetcher, image_host, attach):
    """Scenario: A blocked host is fetched by the queue. No CORS header, so
    the browser can't read it; the fetcher's bytes are saved, and the
    request row goes. With the fetcher stopped, the page gives up after 30 s
    and keeps the request; pasting the same URL once the fetcher is back
    reads that request's answer, so only one row is ever made (D4)."""
    page, manifestation = attach
    url = f"{image_host['base']}/plain/cover.png"
    workdir, project = stack["workdir"], stack["project"]
    made = _requests_made(stack)
    compose(workdir, project, "stop", "fetcher")
    try:
        _paste(page, manifestation, url)
        message = _row(page, manifestation).locator(".attach .message")
        expect(message).to_have_text(
            "取得サービスが応答しません。同じアドレスをもう一度貼り付けると結果を確認します",
            timeout=40_000,
        )
        assert _fetch_rows(stack, manifestation) == 1
    finally:
        compose(workdir, project, "up", "-d", "--wait", "fetcher")
    _paste(page, manifestation, url)
    preview = _row(page, manifestation).locator(".preview")
    expect(preview.locator(".via")).to_have_text("サーバーで取得", timeout=10_000)
    assert _requests_made(stack) == made + 1
    expect(preview.locator(".info")).to_contain_text("PNG")
    _save_and_check(page, stack, manifestation, "cover.png", "image/png")


def test_queue_refusal_shown(stack, fetcher, image_host, attach):
    """Scenario: Not an image (through the queue). Nothing is stored.
    Pasting the same URL again asks afresh: the refused request is replaced
    by a new one, not read again (a timeout may not recur)."""
    page, manifestation = attach
    url = f"{image_host['base']}/plain/page.html"
    _paste(page, manifestation, url)
    message = _row(page, manifestation).locator(".attach .message")
    expect(message).to_have_text("画像ではありません", timeout=10_000)
    expect(_row(page, manifestation).locator(".preview")).to_be_hidden()
    assert _covers(stack, manifestation) == []
    made = _requests_made(stack)
    _paste(page, manifestation, url)  # shows 「取得中…」 at once
    expect(message).to_have_text("画像ではありません", timeout=10_000)
    assert (_requests_made(stack), _fetch_rows(stack, manifestation)) == (made + 1, 1)


def test_clipboard_image_refused(stack, attach):
    """Scenario: Clipboard image refused. Nothing is fetched or stored."""
    page, manifestation = attach
    _paste(page, manifestation, file=True)
    message = _row(page, manifestation).locator(".attach .message")
    expect(message).to_have_text("画像のアドレスをコピーしてください")
    assert _covers(stack, manifestation) == []
    assert _fetch_rows(stack, manifestation) == 0


def test_drop_file_refused(stack, attach):
    """A drop with only a file (from Finder) is refused the same way (D3)."""
    page, manifestation = attach
    _drop(page, manifestation, file=True)
    message = _row(page, manifestation).locator(".attach .message")
    expect(message).to_have_text("画像のアドレスをコピーしてください")
    assert _covers(stack, manifestation) == []
    assert _fetch_rows(stack, manifestation) == 0


def test_drop_from_tab_uses_url(image_host, attach):
    """Scenario: Dropped from another tab: the image's URL is fetched as if
    pasted."""
    page, manifestation = attach
    _drop(page, manifestation, uri_list=f"{image_host['base']}/cors/cover.jpg")
    preview = _row(page, manifestation).locator(".preview")
    expect(preview.locator(".via")).to_have_text("ブラウザで取得")
    expect(preview.locator("img")).to_be_visible()


def test_small_image_warned(stack, image_host, attach):
    """Scenario: Small image warned. 300×450 is warned about, and still
    saved."""
    page, manifestation = attach
    _paste(page, manifestation, f"{image_host['base']}/cors/small.jpg")
    preview = _row(page, manifestation).locator(".preview")
    expect(preview.locator(".info")).to_contain_text("300×450")
    expect(preview.locator(".small")).to_have_text("小さい画像です（1000px未満）")
    _save_and_check(page, stack, manifestation, "small.jpg", "image/jpeg")


def test_amazon_size_code_dropped(attach):
    """Scenario: Amazon size code. Amazon's image host is routed (no request
    leaves): the URL with `._SL500_` serves the 300×450 JPEG, the URL
    without it the 700×1000 one, which is offered."""
    page, manifestation = attach
    seen = []

    def amazon(route):
        url = route.request.url
        seen.append(url)
        name = "small.jpg" if "._SL500_" in url else "cover.jpg"
        route.fulfill(
            body=IMAGE_HOST_FILES[name][0],
            content_type="image/jpeg",
            headers=COVER_CORS,
        )

    page.route(f"{AMAZON_IMAGES}/**", amazon)
    _paste(page, manifestation, f"{AMAZON_IMAGES}/images/I/81abc._SL500_.jpg")
    preview = _row(page, manifestation).locator(".preview")
    expect(preview.locator(".stripped")).to_have_text(
        "サイズ指定を外した画像（700×1000）"
    )
    expect(preview.locator(".info")).to_contain_text("700×1000")
    assert f"{AMAZON_IMAGES}/images/I/81abc.jpg" in seen
    # Scenario: Same size without the code. Both URLs serve the same image,
    # so the pasted one is offered, with no note.
    page.unroute(f"{AMAZON_IMAGES}/**")
    page.route(
        f"{AMAZON_IMAGES}/**",
        lambda route: (
            seen.append(route.request.url),
            route.fulfill(
                body=IMAGE_HOST_FILES["cover.jpg"][0],
                content_type="image/jpeg",
                headers=COVER_CORS,
            ),
        ),
    )
    _paste(page, manifestation, f"{AMAZON_IMAGES}/images/I/82xyz._SL500_.jpg")
    expect(preview.locator(".info")).to_contain_text("700×1000")
    expect(preview.locator(".stripped")).to_have_count(0)
    assert f"{AMAZON_IMAGES}/images/I/82xyz.jpg" in seen


def test_saved_cover_reaches_shop(stack, image_host, attach):
    """Scenario: Shown in the shop. Once saved for a wanted volume,
    shop_copy (what the shop syncs) gives its copy that cover_path. The
    object is already in the bucket (a save whose 書影 call failed, D7), so
    the upload's "already exists" answer must count as success."""
    page, manifestation = attach
    body = IMAGE_HOST_FILES["cover.jpg"][0]
    service = stack["keys"]["SERVICE_ROLE_KEY"]
    path = f"{manifestation}/{hashlib.sha256(body).hexdigest()}.jpg"
    requests.post(
        f"{API}/storage/v1/object/cover_image/{path}",
        headers={
            "apikey": service,
            "Authorization": f"Bearer {service}",
            "Content-Type": "image/jpeg",
        },
        data=body,
        timeout=20,
    ).raise_for_status()
    uploads = []
    page.on(
        "response",
        lambda r: (
            uploads.append(r.status)
            if "/storage/v1/object/cover_image/" in r.url and r.request.method == "POST"
            else None
        ),
    )
    _paste(page, manifestation, f"{image_host['base']}/cors/cover.jpg")
    row = _row(page, manifestation)
    expect(row.locator(".preview .via")).to_have_text("ブラウザで取得")
    row.locator(".preview button.save").click()
    expect(row).to_have_count(0)
    sha = hashlib.sha256(IMAGE_HOST_FILES["cover.jpg"][0]).hexdigest()
    with psycopg.connect(stack["dsn"]) as conn:
        paths = conn.execute(
            "SELECT status, cover_path FROM shop_copy WHERE 体現形_id = %s",
            (manifestation,),
        ).fetchall()
    assert paths == [("want", f"{manifestation}/{sha}.jpg")]
    # The upload was refused as a duplicate, and the save went on.
    assert uploads and uploads[0] >= 400, uploads
