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

import base64
import json
import re
import struct
import time
import warnings
import zlib
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, unquote, urlparse
from zoneinfo import ZoneInfo

import owner_mfa
import psycopg
import pytest
import requests
import smoke
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from psycopg.rows import dict_row

from tests.colour import (
    ON_PASTEL,
    PRIMARY,
    SCHEMES,
    SECONDARY,
    THEME,
    contrast,
    rgb,
    style,
)
from tests.deploy.conftest import (
    API,
    EMAIL,
    PASSWORD,
    REPO,
    TRIAGE_TITLE,
    add_candidate,
    clear_candidates,
    docker_available,
    expect_amazon_mark,
    fresh_code,
)
from tests.deploy.make_barcode_fixture import FIXTURE as FIXTURE_PNG
from tests.deploy.make_barcode_fixture import ISBN as FIXTURE_ISBN
from tests.deploy.make_barcode_fixture import PRICE_CODE
from tests.deploy.make_cover_fixtures import COVER as FIXTURE_COVER
from tests.deploy.make_cover_fixtures import PLACEHOLDER as FIXTURE_PLACEHOLDER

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


# Amazon's cover host (shop-adds-polish D13). No test reaches it: every
# context answers it with the placeholder fixture, and a test that wants a
# cover routes its own page. The fixtures stand in for the live replies the
# owner checked with curl on 2026-12-20 (tests/deploy/make_cover_fixtures.py):
# …/P/4088725093.09.LZZZZZZZ.jpg gave 200, image/jpeg, 61608 bytes, 299 × 475
# px, no redirect; …/P/4825101210.09.LZZZZZZZ.jpg and a made-up ISBN-10's
# gave 200, image/gif, 43 bytes, 1 × 1, the host's "no image" placeholder.
# CORS (pwa-amazon-covers task 1.1, measured 2026-12-20 with `-H 'Origin:
# https://shop.invalid'`): the jpeg answered `cache-control: max-age=86400,
# public` and `access-control-allow-origin: *`; the placeholder answered
# `cache-control: max-age=300,public` and `access-control-allow-origin: *`;
# neither sent `vary`. So the routes below answer with the same header, and
# the app may read the bytes with a CORS `fetch` (design D3 A).
COVER_HOST = "https://images-na.ssl-images-amazon.com"
COVER_ROUTE = f"{COVER_HOST}/**"
COVER_CORS = {"access-control-allow-origin": "*"}


def _placeholder(route) -> None:
    route.fulfill(
        body=FIXTURE_PLACEHOLDER.read_bytes(),
        content_type="image/gif",
        headers=COVER_CORS,
    )


def _isbn13(stem: str) -> str:
    """A valid ISBN-13 from its first 12 digits."""
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(stem))
    return stem + str(-total % 10)


def _png(width: int = 8, height: int = 12) -> bytes:
    """A valid RGB PNG, built with zlib (imgproxy must be able to read it)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    rows = b"".join(b"\x00" + b"\xc0\x40\x40" * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">'
    b'<rect width="20" height="20" fill="#e8c46a"/></svg>'
)


def _upload(stack, bucket: str, path: str, body: bytes, mime: str) -> None:
    """Puts an object into Storage with the service key (overwriting)."""
    service = stack["keys"]["SERVICE_ROLE_KEY"]
    r = requests.post(
        f"{API}/storage/v1/object/{bucket}/{path}",
        headers={
            "apikey": service,
            "Authorization": f"Bearer {service}",
            "Content-Type": mime,
            "x-upsert": "true",
        },
        data=body,
        timeout=20,
    )
    assert r.ok, r.text


def _clear_world(stack) -> None:
    """Delete every row the shop tests made: 著作 titled 買物試験…, their
    volumes, copies, covers and terms; the 買物試験 シリーズ and their marks;
    the 買物試験 小売店 (and Manga Shinten, the store added at checkout), its
    sections, discount programs and the purchases made there; the 買物試験
    vocabularies; the adds the tests sent, by title or by ISBN
    (an ISBN-only add has no title; every test ISBN is in 97840099…, but
    COVERED, a real ISBN the cover fixture answers); and
    the 同人誌 titled 買物試験… with their links, copies, covers and entry op rows,
    the サークル 試験サークル and those named 試験… (made by the entry
    tests) with their placements and client keys, the 即売会_回次 the tests
    made (notes 買物試験) with their schedules; the test magazines' codes and details; and the 出版社
    name variants the kept-add tests made
    (named 買物試験… or in TEST_VARIANTS), with the 出版社 in
    TEST_PUBLISHERS; and the sample imprint IMPRINT (ui-audit-rules)."""
    adds = (
        "SELECT id FROM shop_add "
        "WHERE title LIKE %(like)s OR isbn LIKE %(isbns)s OR isbn = %(covered)s"
    )
    works = "SELECT id FROM 著作 WHERE title LIKE %(like)s"
    expressions = f"SELECT id FROM 表現形 WHERE 著作_id IN ({works})"
    volumes = f"SELECT id FROM 巻 WHERE 表現形_id IN ({expressions})"
    manifestations = f"SELECT id FROM 体現形 WHERE 巻_id IN ({volumes})"
    series = "SELECT id FROM シリーズ WHERE name LIKE %(like)s OR name = %(imprint)s"
    stores = (
        "SELECT id FROM 小売店 "
        "WHERE english_name LIKE %(like)s OR english_name = ANY (%(stores)s)"
    )
    sections = f"SELECT id FROM 小売店_売場 WHERE 小売店_id IN ({stores})"
    vocabularies = "SELECT id FROM vocabulary WHERE name LIKE %(like)s"
    terms = f"SELECT id FROM 統制語 WHERE vocabulary_id IN ({vocabularies})"
    purchases = f"SELECT id FROM 購入 WHERE 小売店_id IN ({stores})"
    lines = f"SELECT id FROM purchase_line WHERE 購入_id IN ({purchases})"
    doujinshi = "SELECT id FROM 同人誌 WHERE title LIKE %(like)s"
    # The circles the entry tests make are named 試験… (doujinshi-entry).
    circles = (
        "SELECT id FROM サークル "
        "WHERE 典拠形アクセス・ポイント = %(circle)s OR 優先名称 LIKE %(circles)s"
    )
    iterations = "SELECT id FROM 即売会_回次 WHERE notes LIKE %(like)s"
    variants = (
        "SELECT id FROM publisher_variant "
        "WHERE name LIKE %(like)s OR name = ANY (%(variants)s)"
    )
    copies = (
        f"SELECT id FROM 個別資料 WHERE 体現形_id IN ({manifestations}) "
        f"OR 同人誌_id IN ({doujinshi})"
    )
    statements = [
        # An entered 同人誌's op row names its copy and the 同人誌
        # (doujinshi-entry D4), so it goes before both.
        f"DELETE FROM doujinshi_entry WHERE 同人誌_id IN ({doujinshi})",
        # Origins first (design D22): their side rows refer to the adds.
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
        f"DELETE FROM shop_add_purchase WHERE shop_add_id IN ({adds}) "
        f"OR purchase_line_id IN ({lines})",
        f"DELETE FROM shop_add_kept_publisher WHERE shop_add_id IN ({adds})",
        # kept-add-actions (preflight F22): the variant a kept add names, its
        # warnings and work choices, before the add and the 著作 they name.
        f"DELETE FROM shop_add_kept_variant WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_warning WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_separate_work WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_new_work WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_run_volume WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_run_choice WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_kept WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_added WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_withdrawn WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_publisher_choice WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add_found WHERE shop_add_id IN ({adds})",
        f"DELETE FROM shop_add WHERE id IN ({adds})",
        # A purchase's lines and their side rows (receipt-details D3 to D8).
        f"DELETE FROM purchase_item WHERE purchase_line_id IN ({lines})",
        *(
            f"DELETE FROM {table} WHERE purchase_line_id IN ({lines})"
            for table in (
                "purchase_line_discount",
                "purchase_line_uncatalogued",
                "purchase_line_prior_status",
                "purchase_line_prior_kind",
                "purchase_line_work",
            )
        ),
        f"DELETE FROM purchase_line WHERE id IN ({lines})",
        f"DELETE FROM purchase_tax_base WHERE 購入_id IN ({purchases})",
        f"DELETE FROM purchase_tax WHERE 購入_id IN ({purchases})",
        f"DELETE FROM purchase_discount_program WHERE 購入_id IN ({purchases})",
        f"DELETE FROM purchase_op WHERE 購入_id IN ({purchases})",
        f"DELETE FROM 購入 WHERE id IN ({purchases})",
        f"DELETE FROM 個別資料 WHERE 体現形_id IN ({manifestations})",
        f"DELETE FROM 書影 WHERE 体現形_id IN ({manifestations})",
        f"DELETE FROM 体現形_シリーズ WHERE 体現形_id IN ({manifestations})",
        # A volume made from the book: its シリーズ unconfirmed, awaiting NDL.
        f"DELETE FROM 体現形_シリーズ_未確認 WHERE 体現形_id IN ({manifestations})",
        f"DELETE FROM release_awaiting_ndl WHERE 体現形_id IN ({manifestations})",
        f"DELETE FROM 体現形 WHERE id IN ({manifestations})",
        f"DELETE FROM 巻 WHERE id IN ({volumes})",
        f"DELETE FROM edition_run WHERE 表現形_id IN ({expressions})",
        f"DELETE FROM 表現形 WHERE id IN ({expressions})",
        f"DELETE FROM 付与 WHERE 著作_id IN ({works})",
        f"DELETE FROM 関連 WHERE 著作_id IN ({works})",
        # The test magazines (shop-magazines): their codes, then the details.
        f"DELETE FROM 著作_雑誌コード WHERE 著作_id IN ({works})",
        f"DELETE FROM magazine_details WHERE 著作_id IN ({works})",
        "DELETE FROM 著作 WHERE title LIKE %(like)s",
        f"DELETE FROM 結合商標 WHERE シリーズ_id IN ({series})",
        f"DELETE FROM シリーズ WHERE id IN ({series})",
        f"DELETE FROM 売場_統制語 WHERE 売場_id IN ({sections})",
        f"DELETE FROM 売場_シリーズ WHERE 売場_id IN ({sections})",
        f"DELETE FROM 小売店_売場 WHERE id IN ({sections})",
        f"DELETE FROM discount_program_store WHERE 小売店_id IN ({stores})",
        "DELETE FROM discount_program_rate WHERE discount_program_id IN "
        "(SELECT id FROM discount_program WHERE name LIKE %(like)s)",
        "DELETE FROM discount_program_member_number WHERE discount_program_id IN "
        "(SELECT id FROM discount_program WHERE name LIKE %(like)s)",
        "DELETE FROM discount_program_fee WHERE discount_program_id IN "
        "(SELECT id FROM discount_program WHERE name LIKE %(like)s)",
        "DELETE FROM discount_program WHERE name LIKE %(like)s",
        f"DELETE FROM 小売店 WHERE id IN ({stores})",
        f"DELETE FROM 統制語 WHERE id IN ({terms})",
        "DELETE FROM vocabulary WHERE name LIKE %(like)s",
        f"DELETE FROM 個別資料 WHERE 同人誌_id IN ({doujinshi})",
        f"DELETE FROM 同人誌_サークル WHERE 同人誌_id IN ({doujinshi})",
        f"DELETE FROM 同人誌_即売会_回次 WHERE 同人誌_id IN ({doujinshi})",
        f"DELETE FROM 同人誌_成人指定_未確認 WHERE 同人誌_id IN ({doujinshi})",
        # The covers the photo tests attached (doujinshi-entry D21).
        f"DELETE FROM 同人誌_書影 WHERE 同人誌_id IN ({doujinshi})",
        "DELETE FROM 同人誌 WHERE title LIKE %(like)s",
        f"DELETE FROM サークル_即売会_回次 WHERE サークル_id IN ({circles})",
        f"DELETE FROM doujinshi_entry_circle WHERE サークル_id IN ({circles})",
        f"DELETE FROM サークル WHERE id IN ({circles})",
        f"DELETE FROM 即売会_回次_開催 WHERE 即売会_回次_id IN ({iterations})",
        "DELETE FROM 即売会_回次 WHERE notes LIKE %(like)s",
        # The test 出版社 name variants, their links and suggestions, then
        # the 出版社 only the kept-add tests make (角川書店, 新星社).
        *(
            f"DELETE FROM {table} WHERE variant_id IN ({variants})"
            for table in (
                "shop_add_kept_variant",
                "publisher_variant_link",
                "publisher_variant_suggestion",
            )
        ),
        f"DELETE FROM publisher_variant WHERE id IN ({variants})",
        "DELETE FROM 出版社 WHERE native_name = ANY (%(publishers)s)",
    ]
    params = {
        "like": f"{TITLE}%",
        "isbns": "97840099%",
        "covered": COVERED,
        "circle": CIRCLE,
        "circles": "試験%",
        "stores": [NEW_STORE],
        "variants": TEST_VARIANTS,
        "publishers": [*TEST_PUBLISHERS, IMPRINT[0]],
        "imprint": IMPRINT[1],
    }
    # The page may still be syncing when a test ends (a purchase it just
    # recorded, a refresh), and the stack runs SERIALIZABLE, so the clean-up
    # can be cancelled as a pivot (40001). It is one transaction of deletes:
    # retry it (CI, 2026-12-20, after test_checkout_scan_adds_line).
    for attempt in range(5):
        try:
            with psycopg.connect(stack["dsn"]) as conn:
                for statement in statements:
                    conn.execute(statement, params)
            return
        except psycopg.errors.SerializationFailure:
            if attempt == 4:
                raise
            time.sleep(0.5 * (attempt + 1))


def _publisher(conn, native: str, english: str) -> int:
    row = (
        conn.execute(
            "INSERT INTO 出版社 (native_name, english_name) VALUES (%s, %s) "
            "ON CONFLICT DO NOTHING RETURNING id",
            (native, english),
        ).fetchone()
        or conn.execute(
            "SELECT id FROM 出版社 WHERE native_name = %s", (native,)
        ).fetchone()
    )
    return row[0]


class _Builder:
    """Inserts test 著作, volumes and copies; numbers the ISBNs."""

    def __init__(self, conn):
        self.conn = conn
        self.isbns = 0

    def work(self, title: str, terms: tuple[int, ...] = ()) -> int:
        conn = self.conn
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
        for term in terms:
            conn.execute(
                "INSERT INTO 付与 (統制語_id, 著作_id, source) VALUES (%s, %s, '所有者')",
                (term, work_id),
            )
        return expression

    def copy(
        self, expression: int, volume: str, publisher: int, status: str, series=None
    ) -> tuple[int, int]:
        """One 巻, 体現形 and copy; returns (個別資料 id, 体現形 id)."""
        conn = self.conn
        (volume_id,) = conn.execute(
            "INSERT INTO 巻 (表現形_id, edition_type, 巻次) "
            "VALUES (%s, '単行本', %s) RETURNING id",
            (expression, volume),
        ).fetchone()
        self.isbns += 1
        (manifestation,) = conn.execute(
            "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示) "
            "VALUES (%s, '冊子', %s, %s, '通常版') RETURNING id",
            (volume_id, _isbn13(f"97840099{self.isbns:04d}"), publisher),
        ).fetchone()
        if series is not None:
            conn.execute(
                "INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (%s, %s)",
                (manifestation, series),
            )
        (copy_id,) = conn.execute(
            "INSERT INTO 個別資料 (体現形_id, status) VALUES (%s, %s) RETURNING id",
            (manifestation, status),
        ).fetchone()
        return copy_id, manifestation


CIRCLE = "試験サークル"
CIRCLE_ROMAJI = "Shiken Circle"
DOUJINSHI_OWNED = f"{TITLE}同人誌・所蔵"
DOUJINSHI_WANT = f"{TITLE}同人誌・欲しい"
DOUJINSHI_PENDING = f"{TITLE}同人誌・未定"
MARKET = "コミックマーケット"
SERIES_1 = f"{TITLE}レーベル一"
SERIES_2 = f"{TITLE}レーベル二"
PUBLISHER_B = f"{PUBLISHER}B"
STORE = f"{TITLE} 書泉ブックタワー"
LONG_TITLE = f"{TITLE}F" + "とても長いタイトルの例、" * 8


def _world(stack) -> dict:
    """A fresh world (shopping-pwa plan Tasks 7 and 8):

    - 出版社 A (買物試験社): 著作 A (青年) vols 1 and 2 in シリーズ 一 (a PNG
      mark; vol 1 has a PNG cover), 著作 B vols 25.10 and 25.2 in シリーズ 二
      (an SVG mark); all `want`.
    - 出版社 B (買物試験社B), no シリーズ: 著作 C (青年) with a copy in every
      status; 著作 D (百合), E (少年) and F (a long title), one `want` each.
    - 小売店 買物試験 書泉ブックタワー: sections 8F 百合 and 3F 少年.

    Returns copy ids by name; "want" is 著作 A's two copies."""
    _clear_world(stack)
    with psycopg.connect(stack["dsn"]) as conn:
        a = _publisher(conn, PUBLISHER, "Kaimono")
        b = _publisher(conn, PUBLISHER_B, "Kaimono B")
        (s1,) = conn.execute(
            "INSERT INTO シリーズ (出版社_id, name, 読み) "
            "VALUES (%s, %s, 'カイモノイチ') RETURNING id",
            (a, SERIES_1),
        ).fetchone()
        (s2,) = conn.execute(
            "INSERT INTO シリーズ (出版社_id, name, 読み) "
            "VALUES (%s, %s, 'カイモノニ') RETURNING id",
            (a, SERIES_2),
        ).fetchone()
        terms = {}
        for role, labels in (
            ("著作の形式", ("百合",)),
            ("対象利用者", ("少年", "青年")),
        ):
            (vocabulary,) = conn.execute(
                "INSERT INTO vocabulary (name, maintainer, authority_level, role) "
                "VALUES (%s, 'owner', 'personal', %s) RETURNING id",
                (f"{TITLE} {role}", role),
            ).fetchone()
            for label in labels:
                (terms[label],) = conn.execute(
                    "INSERT INTO 統制語 (vocabulary_id, role, label) "
                    "VALUES (%s, %s, %s) RETURNING id",
                    (vocabulary, role, label),
                ).fetchone()
        (store,) = conn.execute(
            "INSERT INTO 小売店 (english_name) VALUES (%s) RETURNING id", (STORE,)
        ).fetchone()
        for order, (floor, label, role) in enumerate(
            (("8F", "百合", "著作の形式"), ("3F", "少年", "対象利用者"))
        ):
            (section,) = conn.execute(
                "INSERT INTO 小売店_売場 (小売店_id, floor_label, name, display_order) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (store, floor, label, order),
            ).fetchone()
            conn.execute(
                "INSERT INTO 売場_統制語 (売場_id, 統制語_id, role) VALUES (%s, %s, %s)",
                (section, terms[label], role),
            )

        build = _Builder(conn)
        work_a = build.work(f"{TITLE}A", (terms["青年"],))
        a1, a1_manifestation = build.copy(work_a, "1", a, "want", s1)
        a2, _ = build.copy(work_a, "2", a, "want", s1)
        work_b = build.work(f"{TITLE}B")
        b10, _ = build.copy(work_b, "25.10", a, "want", s2)
        b2, _ = build.copy(work_b, "25.2", a, "want", s2)
        work_c = build.work(f"{TITLE}C", (terms["青年"],))
        c = {}
        statuses = (
            "want",
            "proxy request",
            "ordered",
            "queued",
            "research",
            "out of print",
            "in cart",
        )
        for number, status in enumerate(statuses, 1):
            c[status], _ = build.copy(work_c, str(number), b, status)
        d, _ = build.copy(build.work(f"{TITLE}D", (terms["百合"],)), "1", b, "want")
        e, _ = build.copy(build.work(f"{TITLE}E", (terms["少年"],)), "1", b, "want")
        f, _ = build.copy(build.work(LONG_TITLE), "1", b, "want")

        cover = f"shop-test/{a1_manifestation}.png"
        _upload(stack, "cover_image", cover, _png(), "image/png")
        conn.execute(
            "INSERT INTO 書影 (体現形_id, image_path, image_mime, is_main) "
            "VALUES (%s, %s, 'image/png', true)",
            (a1_manifestation, cover),
        )
        for series, path, body, mime in (
            (s1, f"shop-test/{s1}.png", _png(16, 16), "image/png"),
            (s2, f"shop-test/{s2}.svg", SVG, "image/svg+xml"),
        ):
            _upload(stack, "composite_mark", path, body, mime)
            conn.execute(
                "INSERT INTO 結合商標 (シリーズ_id, image_path, image_mime) "
                "VALUES (%s, %s, %s)",
                (series, path, mime),
            )
    return {
        "want": [a1, a2],
        "a1": a1,
        "a2": a2,
        "b2": b2,
        "b10": b10,
        "c": c,
        "d": d,
        "e": e,
        "f": f,
    }


# The iPad's portrait size: below the split width (1100 px), so 新刊 stays in
# one column by default, with the same 640 px column as 1280 px. A split test
# passes SPLIT_VIEWPORT (ipad-triage-split).
SHOP_VIEWPORT = {"width": 1024, "height": 768}
SPLIT_VIEWPORT = {"width": 1180, "height": 820}


def _shop_context(webkit, stack, **options):
    """A browser context that serves app/shop/ at /shop/, with config.js
    holding the stack's anon key, and no service worker. `options` go to
    new_context (a stored session, a time zone)."""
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

    viewport = options.pop("viewport", SHOP_VIEWPORT)
    context = webkit.new_context(service_workers="block", viewport=viewport, **options)
    context.route(f"{API}/shop/**", serve)
    context.route(COVER_ROUTE, _placeholder)
    return context


def _password(page) -> None:
    page.fill("#signin input[name=email]", EMAIL)
    page.fill("#signin input[name=password]", PASSWORD)
    page.click("#signin button[type=submit]")
    expect(page.locator("#otp")).to_be_visible()


def _cards(page):
    return page.locator("article.card")


def _card(page, copy_id: int):
    """The copy's card on the list (scan and search results show cards too)."""
    return page.locator(f'#list article.card[data-copy-id="{copy_id}"]')


def _cart_from_result(page, stack, result, copy_id: int) -> None:
    """Puts the copy in the cart from its card in a scan or search result
    (#268); the result's card and the list's then agree."""
    button = result.locator(f'article.card[data-copy-id="{copy_id}"] button.cart')
    expect(button).to_have_text("カゴに入れる")
    button.click()
    _await_status(page, stack, copy_id, "in cart")
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(_cart_button(page, copy_id)).to_have_attribute("aria-pressed", "true")


def _app_shown(page) -> None:
    """Wait until the app view is up (the scan button shows only there)."""
    expect(page.locator("#scan-fab")).to_be_visible()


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
    # The preset, filter, queue and cart are kept on the device; the next
    # test starts from the want list with no filter and nothing queued. Reset
    # from a page of the same origin with no app running (config.js), so no
    # booting app writes a record back after the reset.
    if not page.is_closed():
        page.close()
    page = shop_aal2_context.new_page()
    page.goto(f"{SHOP}config.js")
    page.evaluate(RESET_DEVICE)
    page.close()


RESET_DEVICE = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const stores = ["prefs", "outbox", "attention", "cart", "adds", "images", "photos"];
    const t = open.result.transaction(stores, "readwrite");
    t.objectStore("prefs").delete("preset");
    t.objectStore("prefs").delete("filter");
    t.objectStore("prefs").delete("newStores");
    t.objectStore("prefs").delete("view"); // the remembered view (D14), as kept before
    localStorage.removeItem("shop.view"); // and now (triage-robustness D4)
    localStorage.removeItem("shop.triageChoice"); // the split's chosen candidate
    t.objectStore("prefs").delete("board"); // the receipt being entered (till-safety D2)
    t.objectStore("prefs").delete("addsOpen"); // 追加した資料 open (triage-layout D3)
    t.objectStore("prefs").delete("triageSort"); // 新刊's sort (triage-layout D7)
    t.objectStore("prefs").delete("coversSaving"); // 表紙を保存 (triage-layout D9)
    t.objectStore("prefs").delete("lang"); // a test that failed in English
    // The 同人誌 entry form's memory (doujinshi-entry D13–D15).
    t.objectStore("prefs").delete("lastEvent");
    t.objectStore("prefs").delete("entryDraft");
    t.objectStore("prefs").delete("localIds");
    // Amazon's images and its "no image" records: each test asks again.
    t.objectStore("prefs").delete("amazonNone");
    t.objectStore("prefs").delete("amazonFailed");
    const images = t.objectStore("images").openKeyCursor();
    images.onsuccess = () => {
      const cursor = images.result;
      if (!cursor) return;
      if (String(cursor.key).startsWith("amazon/")) t.objectStore("images").delete(cursor.key);
      cursor.continue();
    };
    for (const name of ["outbox", "attention", "cart", "adds", "photos"]) t.objectStore(name).clear();
    t.oncomplete = () => { open.result.close(); resolve(); };
    // Closed on a failure too, so no connection outlives the reset page.
    t.onerror = () => { open.result.close(); reject(t.error); };
    t.onabort = () => { open.result.close(); reject(t.error); };
  };
})"""


@pytest.fixture
def world(stack):
    yield _world(stack)
    _clear_world(stack)


def test_password_alone_shows_nothing(stack, world, shop_page):
    """After the password alone (aal1) no candidate is listed, and a reload
    still asks for the code (D16: folds the triage page's aal1 tests). A
    candidate exists, so an app that listed at aal1 would show a card."""
    clear_candidates(stack)
    add_candidate(stack, "80", _isbn13("978400000080"))
    # The sign-in view (spec client/shopping-pwa: The header names the view):
    # the bar reads 「漫画女神」 on the sign-in form and on the code form.
    title = shop_page.locator("header h1")
    expect(title).to_have_text("漫画女神")
    try:
        _password(shop_page)
        expect(title).to_have_text("漫画女神")
        expect(shop_page.locator("#message")).to_be_hidden()
        shop_page.wait_for_load_state("networkidle")
        expect(_cards(shop_page)).to_have_count(0)
        expect(shop_page.locator("article.candidate")).to_have_count(0)
        expect(shop_page.locator("#scan-fab")).to_be_hidden()
        shop_page.reload()
        expect(shop_page.locator("#otp")).to_be_visible()
        expect(shop_page.locator("#signin")).to_be_hidden()
        expect(shop_page.locator("#message")).to_be_hidden()
        shop_page.wait_for_load_state("networkidle")
        expect(shop_page.locator("article.candidate")).to_have_count(0)
        expect(_cards(shop_page)).to_have_count(0)
    finally:
        clear_candidates(stack)


LOAD_FAILED = "読み込めませんでした / Failed to load (config.js?)"


def test_loader_failure_and_slow_config(stack, owner, webkit):
    """A missing /shop/config.js says "Failed to load"; a slow one still
    loads, and the failure text is never shown while it is awaited (D16:
    retargeted from the triage page's two loader tests)."""
    config = f'export const anonKey = "{stack["keys"]["ANON_KEY"]}";\n'
    missing = _shop_context(webkit, stack)
    try:
        missing.route(f"{SHOP}config.js", lambda r: r.fulfill(status=404, body="no"))
        page = missing.new_page()
        page.goto(SHOP)
        expect(page.locator("#message")).to_contain_text(LOAD_FAILED)
    finally:
        missing.close()

    slow = _shop_context(webkit, stack)
    try:

        def late(route):
            time.sleep(6)
            route.fulfill(body=config, content_type=MIME[".js"])

        slow.route(f"{SHOP}config.js", late)
        # #message is overwritten once the page loads, so a failure text shown
        # during the wait would be gone when the test looked: record it.
        slow.add_init_script(
            """new MutationObserver(() => {
                const m = document.getElementById("message");
                if (m && m.textContent.includes("読み込めませんでした")) {
                    window.sawLoadFailure = true;
                }
            }).observe(document, {subtree: true, childList: true,
                                  characterData: true, attributes: true});"""
        )
        page = slow.new_page()
        page.goto(SHOP, wait_until="commit")
        expect(page.locator("#signin")).to_be_visible(timeout=30000)
        assert page.evaluate("window.sawLoadFailure") is None
    finally:
        slow.close()


def test_otp_full_width_and_format(stack, world, shop_page):
    """A full-width code reaches /verify as ASCII digits; a short one shows the
    6-digit error, which follows English from ☰ (D16: retargeted from the
    triage page's two #otp tests)."""
    page = shop_page
    _password(page)
    with page.expect_request(
        lambda r: r.url.endswith("/verify") and r.method == "POST"
    ) as sent:
        page.fill("#otp input[name=code]", "１２３　４５６")
        page.click("#otp button[type=submit]")
    assert json.loads(sent.value.post_data)["code"] == "123456"
    expect(page.locator("#otp button[type=submit]")).to_be_enabled()
    page.fill("#otp input[name=code]", "12")
    page.click("#otp button[type=submit]")
    error = page.locator("#otp .error")
    expect(error).to_have_text("6桁の数字を入力してください")
    _from_menu(page, '[data-lang="en"]')
    expect(error).to_have_text("Enter the 6-digit code")


def test_submit_buttons_disabled_while_running(stack, world, shop_page):
    """A double click on each submit sends one request, and the button is
    enabled again afterwards (D16: retargeted from the triage page's two
    submit tests)."""
    page = shop_page
    tokens, challenges = [], []
    page.on(
        "request",
        lambda r: tokens.append(r.url) if "/auth/v1/token" in r.url else None,
    )
    page.on(
        "request",
        lambda r: challenges.append(r.url) if r.url.endswith("/challenge") else None,
    )
    page.fill("#signin input[name=email]", EMAIL)
    page.fill("#signin input[name=password]", PASSWORD)
    page.evaluate(
        """() => {
            const b = document.querySelector("#signin button[type=submit]");
            b.click();
            b.click();
        }"""
    )
    expect(page.locator("#otp")).to_be_visible()
    assert len(tokens) == 1, tokens
    expect(page.locator("#signin button[type=submit]")).to_be_enabled()
    page.fill("#otp input[name=code]", "000000")
    page.evaluate(
        """() => {
            const b = document.querySelector("#otp button[type=submit]");
            b.click();
            b.click();
        }"""
    )
    expect(page.locator("#otp .error")).not_to_be_empty()
    assert len(challenges) == 1, challenges
    expect(page.locator("#otp button[type=submit]")).to_be_enabled()


def test_error_handlers_after_render(stack, world, shop_signed_in):
    """After the app view shows, browser noise leaves #message alone and a
    real error is shown (D16: retargeted from the triage page's two handler
    tests)."""
    page = shop_signed_in
    page.evaluate(
        """() => window.dispatchEvent(new ErrorEvent("error", {message:
        "ResizeObserver loop completed with undelivered notifications"}))"""
    )
    page.evaluate(
        """() => window.dispatchEvent(new ErrorEvent("error", {message: "x"}))"""
    )  # no error object: a resource or cross-origin event
    page.wait_for_timeout(300)
    expect(page.locator("#message")).to_be_hidden()
    page.evaluate(
        """() => window.dispatchEvent(new ErrorEvent("error",
            {message: "boom", error: new Error("real failure")}))"""
    )
    expect(page.locator("#message")).to_have_text("real failure")
    page.evaluate("""() => { Promise.reject(new Error("boom")); }""")
    expect(page.locator("#message")).to_have_text("boom")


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


def _schemes(page):
    """Each colour scheme in turn, set on the test's own page."""
    for scheme in SCHEMES:
        page.emulate_media(color_scheme=scheme)
        yield scheme, THEME[scheme]


def _paints(locator, **expected) -> None:
    """The element's computed colours (style's keys) equal `expected`."""
    got = style(locator)
    for key, want in expected.items():
        assert rgb(got[key]) == rgb(want), (key, got[key], want)


def _shadow(locator) -> tuple[str, str]:
    """The element's box-shadow as (colour, the rest), or ("none", "")."""
    text = style(locator)["shadow"]
    if text == "none":
        return "none", ""
    colour, rest = re.match(r"(rgba?\([^)]*\))\s*(.*)", text).groups()
    return colour, rest


def test_launch_offline_shows_cache(stack, world, shop_signed_in):
    page = shop_signed_in
    page.reload()  # the world was made after the fixture's first load
    for copy_id in world["want"]:
        expect(_card(page, copy_id)).to_be_visible()
    expect(_offline(page)).to_be_hidden()
    page.context.set_offline(True)
    saved = None
    try:
        page.reload()
        for copy_id in world["want"]:
            expect(_card(page, copy_id)).to_be_visible()
        expect(_offline(page)).to_be_visible()
        _check_theme_offline(page, world)
        # An hour after the last online use the access token has expired:
        # still the cache and the offline pill, never the sign-in form
        # (review C1).
        saved = page.evaluate(EXPIRE_SESSION)
        page.reload()
        for copy_id in world["want"]:
            expect(_card(page, copy_id)).to_be_visible()
        expect(_offline(page)).to_be_visible()
        expect(page.locator("#signin")).to_be_hidden()
    finally:
        page.context.set_offline(False)
        if saved is not None:
            page.evaluate(RESTORE_SESSION, saved)


def _check_theme_offline(page, world) -> None:
    """The cached list, the offline pill and the menu's highlights follow the
    scheme (pwa-theme-and-icons D1, D3), and サインアウト is in the error
    colour (shop-native-chrome D3)."""
    card = _card(page, world["want"][0])
    # A status the list shows: 購入保留中 on the used bookstore list (the
    # want list shows none, shop-native-chrome D9).
    _preset(page, "used")
    status = _card(page, world["c"]["queued"]).locator(".status")
    heading = page.locator("#list h2").first
    expect(heading).to_be_visible()
    shown = (heading, status, _offline(page))
    for scheme, t in _schemes(page):
        _paints(page.locator("body"), surface=t["bg"])  # painted on :root
        _paints(card, background=t["card"])
        _paints(card.locator(".title"), color=t["text"])
        for element in shown:
            _paints(element, color=t["accent-text"])
            if scheme == "light":
                colour = style(element)["color"]
                assert contrast(colour, "#ffffff") >= 2.5
                assert contrast(colour, "#f6f5f2") >= 2.3
    # The menu's current view and language are highlighted in the accent
    # text colour (owner, Gate 4: the active language highlighted), and the
    # scan button is a pastel accent (shop-purchase-list, Gate 4 changes).
    page.locator("#menu-button").click()
    current = page.locator('#menu [data-menu="list"]')
    active = page.locator('#menu [data-lang="ja"]')
    for scheme, t in _schemes(page):
        _paints(current, color=t["accent-text"])
        _paints(active, color=t["accent-text"])
        _paints(page.locator('#menu [data-lang="en"]'), color=t["text"])
        _paints(page.locator("#signout"), color=t["error"])
        _paints(page.locator("#scan-fab"), background=PRIMARY)
    page.keyboard.press("Escape")
    page.emulate_media(color_scheme="no-preference")


# Records, from now on, each show and hide of #menu (with a stack) and each
# focusout and click, the last 40 kept: what closed the menu if an entry
# can't be chosen (#453 item 7: once on CI, ☰ left #send hidden for 30 s).
MENU_TRACE = """() => {
  if (window.__menuTrace) {
    window.__menuTrace.length = 0;
    return;
  }
  const trace = (window.__menuTrace = []);
  const note = (...entry) => {
    trace.push([Math.round(performance.now()), ...entry]);
    if (trace.length > 40) trace.shift();
  };
  const name = (el) => el instanceof Element
    ? el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") : String(el);
  const hidden = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "hidden");
  Object.defineProperty(document.querySelector("#menu"), "hidden", {
    configurable: true,
    get() { return hidden.get.call(this); },
    set(value) {
      if (value !== hidden.get.call(this)) note(value ? "hide" : "show", new Error().stack);
      hidden.set.call(this, value);
    },
  });
  document.addEventListener("focusout",
    (e) => note("focusout", name(e.target), name(e.relatedTarget)), true);
  document.addEventListener("click", (e) => note("click", name(e.target)), true);
}"""


def _from_menu(page, selector: str) -> None:
    """Chooses an entry of the header menu (☰), opening it first: the
    language toggle, sign-out and the views live there (shop-purchase-list
    D8). The menu must show once ☰ is tapped; if it doesn't, or the entry
    can't be chosen, the failure says what the menu saw (MENU_TRACE)."""
    button = page.locator("#menu-button")
    menu = page.locator("#menu")
    page.evaluate(MENU_TRACE)
    try:
        if button.get_attribute("aria-expanded") != "true":
            button.click()
        expect(menu).to_be_visible()
        menu.locator(selector).click()
    except (AssertionError, PlaywrightTimeoutError) as error:
        try:
            trace = page.evaluate("() => window.__menuTrace")
        except PlaywrightError:
            trace = "(the page went)"
        raise AssertionError(f"menu, choosing {selector}: {trace}") from error


def test_language_toggle(shop_signed_in):
    """The language entries, and the header menu that holds them and the
    views (spec client/shopping-pwa: A header menu reaches the purchase list;
    Scanning starts from a floating button; Japanese first; scenarios Opening
    the list, Views from the menu, Scan from the floating button, Language
    toggle, Back to Japanese; shop-purchase-list D8, Gate 4 changes)."""
    page = shop_signed_in
    expect(page.locator("#bar")).to_have_count(0)  # no bottom bar (Gate 4)
    fab = page.locator("#scan-fab")
    expect(fab).to_be_visible()
    expect(fab).to_have_attribute("aria-label", "スキャン")
    # The menu: a disclosure button, closed, then open with focus on its
    # first entry; Escape closes it and focus returns to the button.
    button, menu = page.locator("#menu-button"), page.locator("#menu")
    views = menu.locator("[data-menu]")
    langs = menu.locator("[data-lang]")
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(menu).to_be_hidden()
    button.click()
    expect(button).to_have_attribute("aria-expanded", "true")
    expect(menu).to_be_visible()
    expect(views).to_have_text(["買い物リスト", "検索", "会計", "購入履歴", "新刊"])
    expect(langs).to_have_text(["日本語", "English"])
    expect(menu.locator('[data-menu="list"]')).to_be_focused()
    expect(menu.locator('[data-menu="list"]')).to_have_attribute("aria-current", "page")
    expect(menu.locator('[data-lang="ja"]')).to_have_attribute("aria-current", "true")
    expect(menu.locator('[data-lang="en"]')).not_to_have_attribute(
        "aria-current", "true"
    )
    # The menu's sections (shop-native-chrome D3): the views, 同期 and the
    # language, each after the first under its heading; the language a
    # segmented control, its two segments on one row; サインアウト last.
    expect(menu.locator("h2")).to_have_text(["同期", "言語"])
    expect(menu.locator(".segmented [data-lang]")).to_have_count(2)
    tops = langs.evaluate_all(
        "(bs) => bs.map((b) => Math.round(b.getBoundingClientRect().top))"
    )
    assert len(set(tops)) == 1, tops
    expect(menu.locator("button:visible").last).to_have_id("signout")
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(button).to_be_focused()
    # English from the menu: the menu closes, its entries and the scan
    # button's label are English, and each language entry keeps its own.
    _from_menu(page, '[data-lang="en"]')
    expect(menu).to_be_hidden()
    expect(fab).to_have_attribute("aria-label", "Scan")
    expect(views).to_have_text(
        ["Shopping list", "Search", "Checkout", "Purchases", "Newly published"]
    )
    expect(langs).to_have_text(["日本語", "English"])
    expect(menu.locator('[data-lang="en"]')).to_have_attribute("aria-current", "true")
    expect(menu.locator('[data-lang="ja"]')).not_to_have_attribute(
        "aria-current", "true"
    )
    expect(menu.locator('[data-lang="en"]')).to_have_attribute("lang", "en")
    expect(menu.locator('[data-lang="ja"]')).to_have_attribute("lang", "ja")
    expect(button).to_have_attribute("aria-label", "Menu")
    # The receipt number field (purchase-transaction-number, "Label in
    # English").
    expect(page.locator('#board [data-i18n="receiptNumber"]')).to_have_text(
        "Receipt no. (optional)"
    )
    # Choosing the active language again changes nothing; back to Japanese.
    _from_menu(page, '[data-lang="en"]')
    expect(fab).to_have_attribute("aria-label", "Scan")
    _from_menu(page, '[data-lang="ja"]')
    expect(menu).to_be_hidden()
    expect(fab).to_have_attribute("aria-label", "スキャン")
    expect(views).to_have_text(["買い物リスト", "検索", "会計", "購入履歴", "新刊"])
    expect(menu.locator('[data-lang="ja"]')).to_have_attribute("aria-current", "true")
    # 購入履歴 shows its own view and closes the menu.
    _from_menu(page, '[data-menu="purchases"]')
    expect(menu).to_be_hidden()
    expect(page.locator("#view-purchases")).to_be_visible()
    expect(page.locator("#view-purchases h2")).to_be_focused()  # not <body>
    expect(page.locator("#view-list")).to_be_hidden()
    button.click()
    expect(menu.locator('[data-menu="purchases"]')).to_have_attribute(
        "aria-current", "page"
    )
    expect(menu.locator('[data-menu="list"]')).not_to_have_attribute(
        "aria-current", "page"
    )
    # The open menu paints above the scan button where they overlap (a low
    # viewport, as in landscape): the button's centre is the menu's (review
    # I2).
    viewport = page.viewport_size
    page.set_viewport_size({"width": 390, "height": 320})
    try:
        on_top = page.evaluate(
            """() => {
              const r = document.querySelector("#scan-fab").getBoundingClientRect();
              const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
              return el?.closest("#menu, #scan-fab")?.id ?? null;
            }"""
        )
    finally:
        page.set_viewport_size(viewport)
    assert on_top == "menu", on_top
    # The scan button closes an open menu and opens the scan view, where it
    # is hidden; focus goes to the view's heading, not <body> (review M7).
    fab.click()
    expect(menu).to_be_hidden()
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#view-scan")).to_be_visible()
    expect(fab).to_be_hidden()
    expect(page.locator("#view-scan h2")).to_be_focused()
    # 検索 and 会計 from the menu (Gate 4), each marked current; the scan
    # button is back off the scan view.
    for name, view in (("search", "#view-search"), ("checkout", "#view-checkout")):
        _from_menu(page, f'[data-menu="{name}"]')
        expect(page.locator(view)).to_be_visible()
        expect(fab).to_be_visible()
        expect(menu.locator(f'[data-menu="{name}"]')).to_have_attribute(
            "aria-current", "page"
        )
    # A tap outside closes it too.
    button.click()
    expect(menu).to_be_visible()
    page.locator("h1").click()
    expect(menu).to_be_hidden()
    # 買い物リスト goes back to the list.
    _from_menu(page, '[data-menu="list"]')
    expect(page.locator("#view-list")).to_be_visible()
    # An add waiting for the worker, in English (#329): an add's state never
    # shares its label with a copy status, in either language.
    labels = page.evaluate(
        """async () => {
          const i18n = await import(new URL("i18n.js", location.href));
          const was = i18n.currentLang();
          const out = {};
          for (const lang of ["ja", "en"]) {
            i18n.setLang(lang);
            out[lang] = [i18n.t("addState.queued"), i18n.t("status.queued")];
          }
          i18n.setLang("en");
          out.choice = ["want", "queued", "research"].map((s) => i18n.t(`status.${s}`));
          i18n.setLang(was);
          return out;
        }"""
    )
    choice = labels.pop("choice")
    for lang, (add_state, status) in labels.items():
        assert add_state != status, (lang, add_state)
    assert labels["en"][0] == "Waiting for lookup"
    assert choice == ["Want", "Queued", "Research"]


# The header (shop-native-chrome) ------------------------------------------

VIEW_NAMES = {
    "ja": {
        "list": "買い物リスト",
        "search": "検索",
        "checkout": "会計",
        "purchases": "購入履歴",
        "triage": "新刊",
        "scan": "スキャン",
        "doujinshi": "同人誌を登録",
    },
    "en": {
        "list": "Shopping list",
        "search": "Search",
        "checkout": "Checkout",
        "purchases": "Purchases",
        "triage": "Newly published",
        "scan": "Scan",
        "doujinshi": "Add doujinshi",
    },
}

# The headings outside the header that read `name` (or `name` and a count)
# and are drawn: a box larger than a pixel, as a visually hidden one is not.
DRAWN_HEADINGS = """(name) => [...document.querySelectorAll(
    "main h1, main h2, main h3, main h4")]
  .filter((h) => h.getClientRects().length > 0)
  .filter((h) => {
    const text = h.textContent.replace(/\\s+/g, " ").trim();
    return text === name || text.startsWith(`${name} `);
  })
  .filter((h) => { const r = h.getBoundingClientRect(); return r.width > 1 || r.height > 1; })
  .map((h) => h.outerHTML.slice(0, 80))"""


def _pill(page):
    return page.locator("#status-pill")


# An element's width, and body's one-column cap (40rem; the root's font is
# 17 px, so 680 px less body's side padding leaves a 646 px column).
COLUMN_WIDTH = """(selector) => ({
  width: document.querySelector(selector).getBoundingClientRect().width,
  cap: parseFloat(getComputedStyle(document.documentElement).fontSize) * 40,
})"""


def test_header_names_the_view(stack, no_candidates, shop_signed_in):
    """Scenarios The bar follows the view and The entry form's name
    (client/shopping-pwa: The header names the view; The sign-in view is in
    test_password_alone_shows_nothing): every view's name in the bar, the
    entry form's reached from the market preset's 「同人誌を登録」, 320, 390
    and 1180 px wide, in Japanese and in English, 新刊 with its count; each
    view's own heading stays in the page but is not drawn. At 1180, 買い物リスト
    keeps its one column (ipad-triage-split, scenario Other views keep one
    column): the split is 新刊's alone."""
    page = shop_signed_in
    add_candidate(stack, "82", _isbn13("978400000082"))
    title = page.locator("header h1")
    fab = page.locator("#scan-fab")
    try:
        for width in (320, 390, 1180):
            page.set_viewport_size({"width": width, "height": 844})
            for lang, names in VIEW_NAMES.items():
                _from_menu(page, f'[data-lang="{lang}"]')
                for view, name in names.items():
                    if view == "scan":
                        _from_menu(page, '[data-menu="list"]')
                        fab.click()
                    elif view == "doujinshi":
                        _from_menu(page, '[data-menu="list"]')
                        _preset(page, "market")
                        page.click("#add-doujinshi")
                    else:
                        _from_menu(page, f'[data-menu="{view}"]')
                    if view == "triage":
                        candidates = page.locator("#view-triage article.candidate")
                        expect(candidates).to_have_count(1)
                        expect(title).to_have_text(f"{name} 1", use_inner_text=True)
                    else:
                        expect(title).to_have_text(name, use_inner_text=True)
                    where = (width, lang, view)
                    assert page.evaluate(DRAWN_HEADINGS, name) == [], where
                    if view == "list":
                        # Within body's 40rem column, as at 390 px (the
                        # 1180 case).
                        wide = page.evaluate(COLUMN_WIDTH, "#list")
                        assert 0 < wide["width"] <= wide["cap"], (where, wide)
                    # Kept for assistive technology: in the page, not removed.
                    if view != "list":
                        panel = page.locator(f'[data-view-panel="{view}"]')
                        expect(panel.locator("h2.visually-hidden")).to_have_count(1)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


# True once no sync pass holds or waits for the sync lock (sync.js
# lockedPass), and none of this page's passes is still at its redraws,
# 新刊's reload or its image run, which come after the lock is let go (#app
# data-passes, triage-robustness D5). Each replaces cards, moving what a test
# measures or scrolls. (A press that spans one is safe: a redraw waits while
# a press is in progress, cart-tap-race D1.)
# Async (navigator.locks.query), so polled with evaluate, which awaits it:
# wait_for_function doesn't await a returned Promise and takes it as truthy,
# so a wait_for_function(SYNC_IDLE) returned at once (till-safety, PR #463).
SYNC_IDLE = """async () => {
  const { held, pending } = await navigator.locks.query();
  if ([...held, ...pending].some((lock) => lock.name === "shop-sync")) return false;
  return Number(document.querySelector("#app")?.dataset.passes ?? 0) === 0;
}"""


def _poll_async(page, script: str, what: str, timeout: float = 15) -> None:
    """Waits until an async page function answers true: polled with evaluate,
    which awaits it (see SYNC_IDLE). Never time.sleep, as _await_status."""
    deadline = time.monotonic() + timeout
    while not page.evaluate(script):
        assert time.monotonic() < deadline, what
        page.wait_for_timeout(50)


def _sync_idle(page, timeout: float = 15) -> None:
    """Waits until no sync pass, or its redraws and image run, is running."""
    _poll_async(page, SYNC_IDLE, "sync never went idle", timeout)


# Records each text the status pill shows, from now on.
PILL_SEEN = """() => {
  window.__pillSeen = [];
  const pill = document.querySelector("#status-pill");
  const note = () => {
    if (pill && !pill.hidden) window.__pillSeen.push(pill.textContent.trim());
  };
  new MutationObserver(note).observe(pill ?? document.body,
    {attributes: true, childList: true, subtree: true, characterData: true});
  note();
}"""


def test_status_pill(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: A status pill shows only what needs
    the owner): Nothing waiting; A quick send shows nothing; a write held
    past two seconds (送信待ち); Offline with writes waiting; A refused write
    comes first (its colour in both themes)."""
    page = shop_signed_in
    _fresh(page)
    a1, a2 = world["want"]
    pill = _pill(page)
    expect(_card(page, a1)).to_be_visible()
    expect(pill).to_have_count(1)
    expect(pill).to_be_hidden()  # online, nothing waiting, nothing refused
    # A quick send: into the cart and out again, each sent at once; no pill
    # at any time, also past the two seconds.
    page.evaluate(PILL_SEEN)
    _cart_button(page, a1).click()
    _await_status(page, stack, a1, "in cart")
    expect(_cart_button(page, a1)).to_have_attribute("aria-pressed", "true")
    _cart_button(page, a1).click()
    _await_status(page, stack, a1, "want")
    page.wait_for_timeout(2500)
    assert page.evaluate("window.__pillSeen") == []
    # A write held past two seconds: 「送信待ち 1」, then nothing once sent.
    held = []

    def hold(route):
        if _is_copy_patch(route.request):
            held.append(route)
            return
        route.continue_()

    page.route(COPY_ROUTE, hold)
    try:
        _cart_button(page, a2).click()
        expect(pill).to_have_text("送信待ち 1")
        assert held, "the write was not held"
    finally:
        page.unroute(COPY_ROUTE, hold)
        for route in held:
            try:
                route.continue_()
            except Exception:
                pass  # the page gave up on it already
    _await_status(page, stack, a2, "in cart")
    expect(pill).to_be_hidden()
    page.context.set_offline(True)
    try:
        _cart_button(page, a1).click()
        expect(_cart_button(page, a1)).to_have_attribute("aria-pressed", "true")
        _cart_button(page, a2).click()
        expect(pill).to_have_text("オフライン · 2")
        pill.click()
        expect(page.locator("#menu")).to_be_visible()
        expect(page.locator("#menu-button")).to_have_attribute("aria-expanded", "true")
        page.keyboard.press("Escape")
        expect(page.locator("#menu")).to_be_hidden()
        page.evaluate(
            INJECT_ATTENTION,
            [
                _refused(
                    "00000000-0000-4000-8000-000000000003",
                    "status",
                    {"id": world["b2"], "from": "want", "to": "in cart", "label": "b2"},
                )
            ],
        )
        page.evaluate("() => document.dispatchEvent(new Event('shop:queue'))")
        expect(pill).to_have_text("要確認 1")
        for _, t in _schemes(page):
            _paints(pill, color=t["error"])
        page.emulate_media(color_scheme="no-preference")
    finally:
        page.context.set_offline(False)


def test_shop_credit_line(shop_page):
    expect(shop_page.locator("#credit")).to_have_text(smoke.CREDIT)


# Presets, the store filter, cards and images (plan Task 8) ----------------


def _fresh(page) -> None:
    """Reload after the world was made (the fixture's first load predates
    it), and wait until the app view is up again. Callers' expect() calls
    wait for the refreshed list themselves."""
    page.reload()
    _app_shown(page)


def _preset(page, name: str) -> None:
    """Choose a preset; aria-pressed is set when its list has rendered."""
    button = page.locator(f'#presets button[data-preset="{name}"]')
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")


def _shows(page, shown, hidden=()) -> None:
    """The cards in `shown` are listed and those in `hidden` are not. The
    shown ones are awaited first, so a stale list can't pass for hidden."""
    for copy_id in shown:
        expect(_card(page, copy_id)).to_be_visible()
    for copy_id in hidden:
        expect(_card(page, copy_id)).to_have_count(0)


def _chip(page, kind: str, label: str):
    return page.locator(f'#free [data-kind="{kind}"]').get_by_role(
        "button", name=label, exact=True
    )


def test_presets_hide_committed(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    c = world["c"]
    for preset in ("want", "used"):
        _preset(page, preset)
        _shows(page, [c["want"]], [c["proxy request"], c["ordered"]])
    # The market lists no book but the cart's; none of the committed ones.
    _preset(page, "market")
    _shows(page, [c["in cart"]], [c["want"], c["proxy request"], c["ordered"]])


# Where a group's heading is drawn, with 出版社B's group scrolled so that
# its last card is in view: the header's bottom, the group's first and last
# cards, the heading's top and whether it is what shows at its own place.
STUCK = """([first, last, name]) => {
  const box = (el) => el.getBoundingClientRect();
  const card = (id) => box(document.querySelector(
    `#list article.card[data-copy-id="${id}"]`));
  const heading = [...document.querySelectorAll("#list h2")]
    .find((h) => h.textContent.includes(name));
  const h = box(heading);
  const hit = document.elementFromPoint(h.left + 4, (h.top + h.bottom) / 2);
  return {header: box(document.querySelector("header")).bottom,
    first: card(first).bottom, last: [card(last).top, card(last).bottom],
    viewport: innerHeight, top: h.top, shown: heading.contains(hit)};
}"""


def test_want_list_order(stack, world, shop_signed_in):
    """Shelf order, and scenarios (client/shopping-pwa: The want list's
    sections stay in view) One heading per シリーズ, two シリーズ of one
    出版社 and a 出版社 with none, and The heading sticks, 390 px in Japanese
    and 320 px in English. On the used bookstore list the heading is the
    出版社. Scenario (Cards show every value in full) Under its section
    heading: a 通常版 copy's card names neither its 出版社, its シリーズ nor
    「通常版」."""
    page = shop_signed_in
    _fresh(page)
    _shows(page, [world["a1"]])
    ids = {str(world[k]) for k in ("a1", "a2", "b2", "b10")}
    sequence = page.evaluate(
        """() => [...document.querySelectorAll("#list h2, #list h3, #list article.card")]
          .map((el) => el.matches("article.card") ? el.dataset.copyId
            : el.tagName.toLowerCase() + ":"
              + el.textContent.replace(/\\s+/g, " ").trim())"""
    )
    items = [
        item
        for item in sequence
        if item in ids or (":" in item and item.split(":", 1)[1].startswith(TITLE))
    ]
    assert items[:7] == [
        f"h2:{PUBLISHER} › {SERIES_1}",
        str(world["a1"]),
        str(world["a2"]),
        f"h2:{PUBLISHER} › {SERIES_2}",
        str(world["b2"]),
        str(world["b10"]),
        f"h2:{PUBLISHER_B} › レーベルなし",
    ]
    # One heading per シリーズ, none naming the 出版社 alone.
    headings = [item for item in sequence if ":" in item]
    assert all(item.startswith("h2:") and " › " in item for item in headings), headings
    assert page.locator("#list h2.group-series", has_text=PUBLISHER_B).count() == 1
    plain = _card(page, world["a2"])
    text = plain.text_content() or ""
    for named in (PUBLISHER, SERIES_1, "通常版"):
        assert named not in text, (named, text)
    expect(plain.locator(".imprint, .edition")).to_have_count(0)
    # The heading sticks under the header while its last card is in view.
    first, last = world["c"]["want"], world["f"]
    try:
        for width, lang, none in (
            (390, "ja", "レーベルなし"),
            (320, "en", "No imprint"),
        ):
            page.set_viewport_size({"width": width, "height": 400})
            _from_menu(page, f'[data-lang="{lang}"]')
            # Drawn in the language before it is scrolled.
            expect(
                page.locator("#list h2.group-series", has_text=PUBLISHER_B)
            ).to_have_text(f"{PUBLISHER_B} › {none}")
            _sync_idle(page)
            _card(page, last).evaluate("(c) => c.scrollIntoView({block: 'end'})")
            got = page.evaluate(STUCK, [first, last, PUBLISHER_B])
            where = (width, lang, got)
            assert got["first"] < 0, where  # the first card above the viewport
            assert got["last"][0] < got["viewport"], where
            assert got["last"][1] <= got["viewport"] + 1, where
            assert abs(got["top"] - got["header"]) <= 1, where
            assert got["shown"], where
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)
    # The used bookstore list: one heading per 出版社.
    _preset(page, "used")
    used = page.locator("#list h2.group-publisher")
    expect(used.filter(has_text=PUBLISHER_B)).to_have_text(PUBLISHER_B)
    texts = used.all_text_contents()
    assert PUBLISHER in [t.strip() for t in texts], texts
    assert not any("›" in t for t in texts), texts


def test_out_of_print_used_bookstore(stack, world, shop_signed_in):
    """Scenario Out of print at the used bookstore."""
    page = shop_signed_in
    _fresh(page)
    out_of_print = world["c"]["out of print"]
    _shows(page, [world["c"]["want"]], [out_of_print])
    _preset(page, "used")
    _shows(page, [world["c"]["want"], out_of_print])
    expect(_card(page, out_of_print).locator(".status")).to_have_text("長期品切れ")
    _preset(page, "market")
    _shows(page, [world["c"]["in cart"]], [out_of_print])


def test_queued_used_bookstore_only(stack, world, shop_signed_in):
    """Also scenario (client/shopping-pwa: Buttons share one size; statuses
    are labels) No status where every copy is wanted; and on the used
    bookstore list a card keeps its シリーズ, not the 出版社 its heading
    names."""
    page = shop_signed_in
    _fresh(page)
    queued = world["c"]["queued"]
    _shows(page, [world["c"]["want"]], [queued])
    _preset(page, "used")
    _shows(page, [queued, world["c"]["research"]])
    expect(_card(page, world["c"]["want"]).locator(".status")).to_have_count(0)
    expect(_card(page, queued).locator(".status")).to_have_text("購入保留中")
    imprint = _card(page, world["a1"]).locator(".imprint")
    expect(imprint).to_have_text(SERIES_1)
    _preset(page, "market")
    _shows(page, [world["c"]["in cart"]], [world["c"]["want"], queued])


def test_store_section_filter(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    others = [world["a1"], world["b2"], world["c"]["want"], world["e"], world["f"]]
    _shows(page, [world["d"], *others])
    page.select_option("#store", label=STORE)
    page.select_option("#section", label="8F 百合")
    _shows(page, [world["d"]], others)


def test_free_filter(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    _preset(page, "used")
    c = world["c"]
    both = [c["want"], c["queued"], c["research"], c["in cart"]]
    others = [world["a1"], world["a2"], world["d"], world["e"], world["f"]]
    _shows(page, [*both, *others])
    page.click("#free summary")
    _chip(page, "terms", "青年").click()
    _chip(page, "publishers", PUBLISHER_B).click()
    expect(_chip(page, "publishers", PUBLISHER_B)).to_have_attribute(
        "aria-pressed", "true"
    )
    _shows(page, both, others)


def test_clear_filter(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    _preset(page, "used")
    c = world["c"]
    used = [world["a1"], world["a2"], world["b2"], world["b10"], world["d"]]
    used += [world["e"], world["f"], c["want"], c["queued"], c["research"]]
    used += [c["in cart"]]
    _shows(page, used)
    page.select_option("#store", label=STORE)
    page.select_option("#section", label="3F 少年")
    _shows(page, [world["e"]], [world["d"]])
    page.click("#clear-filter")
    _shows(page, used)
    expect(page.locator("#store")).to_have_value("")


# Each shown element's box, as [top, bottom, left, right, height].
BOXES = """(selector) => [...document.querySelectorAll(selector)]
  .filter((el) => el.getClientRects().length > 0)
  .map((el) => { const r = el.getBoundingClientRect();
    return [r.top, r.bottom, r.left, r.right, r.height]; })"""


def test_list_controls_fit(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: The list's controls fit the first
    screen) The first screen and Presets on one row at 320 px, and (Buttons
    share one size; statuses are labels) One height per row, for the
    presets. 小売店 and 絞り込み share one row, 320 and 390 px wide, in
    Japanese and in English."""
    page = shop_signed_in
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        _fresh(page)
        _shows(page, [world["a1"]])
        _sync_idle(page)
        expect(_pill(page)).to_be_hidden()  # nothing waiting
        _settled(page, "#list article.card")
        first = page.locator("#list article.card").first
        top = first.evaluate("(card) => card.getBoundingClientRect().top")
        assert top < 300, top
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            for lang in ("ja", "en"):
                _from_menu(page, f'[data-lang="{lang}"]')
                where = (width, lang)
                expect(page.locator("#presets button")).to_have_count(3)
                boxes = page.evaluate(BOXES, "#presets button")
                assert len(boxes) == 3, (where, boxes)
                assert len({round(box[0]) for box in boxes}) == 1, (where, boxes)
                assert len({box[4] for box in boxes}) == 1, (where, boxes)
                assert boxes[0][4] >= 43.5, (where, boxes)
                # Within the column: the nav's own box, not the viewport.
                nav = page.evaluate(
                    """() => { const n = document.querySelector("#presets");
                      return [n.scrollWidth, n.clientWidth,
                        n.getBoundingClientRect().right]; }"""
                )
                assert nav[0] <= nav[1], (where, nav)
                assert max(box[3] for box in boxes) <= nav[2] + 0.5, (where, boxes, nav)
                # The control's accessible name (M6), in the language shown.
                expect(page.locator("#presets")).to_have_attribute(
                    "aria-label", {"ja": "リストの種類", "en": "List type"}[lang]
                )
                _one_line(page, "#presets button", where)
                expect(page.locator('#presets [aria-pressed="true"]')).to_have_count(1)
                expect(page.locator('#presets [data-preset="want"]')).to_have_attribute(
                    "aria-pressed", "true"
                )
                picker, refine = page.evaluate(BOXES, "#store, #free summary")
                assert picker[0] < (refine[0] + refine[1]) / 2 < picker[1], (
                    where,
                    picker,
                    refine,
                )
                _one_line(page, "#free summary", where)
        # Choosing another segment moves the mark (320 px, English).
        _preset(page, "used")
        expect(page.locator('#presets [aria-pressed="true"]')).to_have_count(1)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


def _credit(stack, copy_id: int, people) -> None:
    """Credits the copy's 著作 with `people`, (優先名称, 読み) in order
    (show-creators). A 個人 is made once a session and left there."""
    with psycopg.connect(stack["dsn"]) as conn:
        (work,) = conn.execute(
            "SELECT h.著作_id FROM 個別資料 AS c JOIN 体現形 AS t ON t.id = c.体現形_id "
            "JOIN 巻 AS k ON k.id = t.巻_id JOIN 表現形 AS h ON h.id = k.表現形_id "
            "WHERE c.id = %s",
            (copy_id,),
        ).fetchone()
        for name, reading in people:
            (person,) = (
                conn.execute(
                    "SELECT id FROM 個人 WHERE 典拠形アクセス・ポイント = %s", (name,)
                ).fetchone()
                or conn.execute(
                    "INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, "
                    "典拠形アクセス・ポイント) VALUES (%s, %s, %s, %s) RETURNING id",
                    (name, reading, "Shi, Ken" if ", " in name else "Shiken", name),
                ).fetchone()
            )
            conn.execute(
                "INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (%s, '著者', %s)",
                (person, work),
            )


ONE_CREATOR = [("試験谷, 鳰", "シケンタニ, ニオ")]
ONE_SHOWN = "試験谷鳰（シケンタニ ニオ）"
TWO_CREATORS = [("試験原, 一", "シケンハラ, ハジメ"), ("試験画, 二", "シケンガ, ツグ")]
TWO_SHOWN = "試験原一（シケンハラ ハジメ）、試験画二（シケンガ ツグ）"
TWELVE = [(f"寄稿者, {n}号", f"キコウシャ, {n}ゴウ") for n in range(1, 13)]
TWELVE_SHOWN = [f"寄稿者{n}号（キコウシャ {n}ゴウ）" for n in range(1, 13)]


def test_creators_on_cards(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: Volume listings name their creators)
    Name and reading on the want list; Two creators; A kana name; A Latin
    name; An anthology; All in the sheet; Offline; No creators recorded; and
    (Cards show every value in full) Creators whole on a narrow screen."""
    page = shop_signed_in
    _credit(stack, world["a1"], ONE_CREATOR)
    _credit(stack, world["b2"], TWO_CREATORS)
    _credit(stack, world["d"], [("しけんしろ", "シケンシロ")])
    _credit(stack, world["e"], [("U35試", "ウミコ"), ("U35", "ウミコ")])
    _credit(stack, world["f"], TWELVE)
    _fresh(page)
    line = {name: _card(page, world[name]).locator(".creators") for name in "def"}
    expect(_card(page, world["a1"]).locator(".creators")).to_have_text(ONE_SHOWN)
    expect(_card(page, world["b2"]).locator(".creators")).to_have_text(TWO_SHOWN)
    expect(line["d"]).to_have_text("しけんしろ")
    expect(line["e"]).to_have_text("U35試（ウミコ）、U35（ウミコ）")
    # No creators recorded: no line, and the card is otherwise whole.
    none = _card(page, world["c"]["want"])
    expect(none.locator(".title")).to_have_text(f"{TITLE}C 1")
    expect(none.locator(".creators")).to_have_count(0)
    # The line is after the title.
    assert line["d"].evaluate("(el) => el.previousElementSibling.matches('.title')")

    # Offline: the names are in the snapshot.
    page.context.set_offline(True)
    try:
        page.evaluate("() => document.querySelector('#list').replaceChildren()")
        _preset(page, "used")
        _preset(page, "want")
        expect(_card(page, world["a1"]).locator(".creators")).to_have_text(ONE_SHOWN)

        # An anthology: three and 「ほか9名」, a 44 px tap area; the tap opens
        # the rest in place, not the editor, and a redraw keeps them open.
        card = _card(page, world["f"])
        more = card.locator(".more-creators")
        expect(more).to_have_text("ほか9名")
        expect(line["f"].locator(".creator")).to_have_count(3)
        assert "".join(line["f"].locator(".creator").all_text_contents()) == "、".join(
            TWELVE_SHOWN[:3]
        )
        _tap_44(page, ".more-creators", "ほか9名", "#list")
        # The sheet names everyone while the card is folded.
        card.locator(".title").click()
        expect(_sheet(page)).to_be_visible()
        expect(_sheet(page).locator(".creators")).to_have_text("、".join(TWELVE_SHOWN))
        _sheet(page).locator("button.cancel").click()
        expect(_sheet(page)).to_be_hidden()
        more.click()
        expect(line["f"]).to_have_text("、".join(TWELVE_SHOWN))
        expect(_sheet(page)).to_be_hidden()
        _preset(page, "used")
        _preset(page, "want")
        expect(line["f"]).to_have_text("、".join(TWELVE_SHOWN))
    finally:
        page.context.set_offline(False)

    # Whole at 320 px: nothing clipped, and no line starts with 「、」.
    page.set_viewport_size({"width": 320, "height": 844})
    for shown in (line["f"], _card(page, world["b2"]).locator(".creators")):
        found = shown.evaluate(CREATOR_LINES)
        assert not found["clipped"], found
        assert not [one for one in found["starts"] if one == "、"], found
        assert len(found["starts"]) > 1, found


# Whether the line or a part of it overflows, and the first character of each
# of its laid-out lines.
CREATOR_LINES = """(line) => {
  const parts = [line, ...line.querySelectorAll("span")];
  const clipped = parts.some((el) => el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0)
    || line.getBoundingClientRect().right > line.closest(".card").getBoundingClientRect().right;
  const starts = [];
  let bottom = -Infinity;
  const walker = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    for (let i = 0; i < node.length; i += 1) {
      const range = document.createRange();
      range.setStart(node, i);
      range.setEnd(node, i + 1);
      const box = range.getBoundingClientRect();
      if (box.width === 0) continue;
      if (box.top >= bottom - 2) starts.push(node.data[i]);
      bottom = Math.max(bottom, box.bottom);
    }
  }
  return { clipped, starts };
}"""


def test_creators_searched_and_scanned(stack, world, shop_signed_in):
    """Scenario (client/shopping-pwa: Volume listings name their creators)
    Searched and scanned: an owned volume's 検索 match, and its scan result
    online and offline; and a pending copy's card from an online scan."""
    page = shop_signed_in
    owned = world["d"]
    pending = world["e"]
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'shelved' WHERE id = %s", (owned,))
        conn.execute("UPDATE 個別資料 SET status = 'pending' WHERE id = %s", (pending,))
        isbns = dict(
            conn.execute(
                "SELECT c.id, t.isbn FROM 体現形 AS t "
                "JOIN 個別資料 AS c ON c.体現形_id = t.id WHERE c.id = ANY (%s)",
                ([owned, pending],),
            ).fetchall()
        )
    _credit(stack, owned, TWO_CREATORS)
    _credit(stack, pending, ONE_CREATOR)
    _fresh(page)
    _shows(page, [world["a1"]], [owned, pending])
    _open_search(page)
    page.fill("#search-input", f"{TITLE}D")
    match = page.locator('#search-results li[data-source="owned"]')
    expect(match.locator(".creators")).to_have_text(TWO_SHOWN)
    _open_scan(page)
    result = page.locator("#scan-result")
    with page.expect_request(re.compile(r"/rest/v1/rpc/isbn_lookup")):
        _type_isbn(page, isbns[owned])
    expect(result).to_have_attribute("data-kind", "owned")
    expect(result.locator(".creators")).to_have_text(TWO_SHOWN)
    _type_isbn(page, isbns[pending])
    expect(result.locator("article.card .creators")).to_have_text(ONE_SHOWN)
    page.context.set_offline(True)
    try:
        _type_isbn(page, isbns[owned])
        expect(result).to_have_attribute("data-kind", "owned")
        expect(result.locator(".creators")).to_have_text(TWO_SHOWN)
    finally:
        page.context.set_offline(False)


def test_triage_creators(stack, no_candidates, shop_signed_in):
    """Scenarios (client/triage-page: Candidates name their creators) A new
    volume of a known series; A folded series; In the detail pane; A new 著作
    without credits."""
    page = shop_signed_in
    isbn = iter(_isbn13(f"9784776{n:05d}") for n in range(50))
    known, plain, four = (
        add_candidate(stack, "1", next(isbn), work=f"{TRIAGE_TITLE}作者{name}")
        for name in ("既知", "不明", "四人")
    )
    folded = [
        add_candidate(
            stack, str(n), next(isbn), work=f"{TRIAGE_TITLE}作者連載", series="作者試験"
        )
        for n in range(1, 42)
    ]
    _credit(stack, known, ONE_CREATOR)
    _credit(stack, four, TWELVE[:4])
    _credit(stack, folded[0], TWO_CREATORS)
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        _open_triage(page)
        expect(_candidate_card(page, known).locator(".creators")).to_have_text(
            ONE_SHOWN
        )
        bare = _candidate_card(page, plain)
        expect(bare.locator(".title")).to_contain_text("作者不明")
        expect(bare.locator(".isbn")).to_be_visible()
        expect(bare.locator(".creators")).to_have_count(0)
        fold = page.locator("#triage-list details.fold", has_text="作者連載")
        expect(fold.locator("summary .creators")).to_have_text(TWO_SHOWN)
        expect(_candidate_card(page, four).locator(".more-creators")).to_have_text(
            "ほか1名"
        )
        page.set_viewport_size(SPLIT_VIEWPORT)
        _candidate_card(page, four).locator(".title").click()
        pane = page.locator("#triage-detail article.candidate-detail")
        expect(pane).to_have_attribute("data-copy-id", str(four))
        expect(pane.locator(".creators")).to_have_text("、".join(TWELVE_SHOWN[:4]))
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


def test_isbn_not_truncated_320px(stack, world, shop_signed_in):
    page = shop_signed_in
    page.set_viewport_size({"width": 320, "height": 640})
    _fresh(page)
    card = _card(page, world["f"])
    expect(card).to_be_visible()
    expect(card).to_contain_text(LONG_TITLE)
    with psycopg.connect(stack["dsn"]) as conn:
        (isbn,) = conn.execute(
            "SELECT isbn FROM shop_copy WHERE 個別資料_id = %s", (world["f"],)
        ).fetchone()
    assert (card.text_content() or "").replace("-", "").count(isbn) == 1
    # On one line (spec client/shopping-pwa, modified by ui-audit-rules),
    # also on a card narrowed by both a cover and a mark (著作 A vol 1).
    flanked = _card(page, world["a1"])
    expect(flanked.locator("img.cover")).to_be_visible()
    expect(flanked.locator("img.mark")).to_be_visible()
    for shown in (card.locator(".isbn"), flanked.locator(".isbn")):
        (whole,) = _text_ranges(shown, [(0, len(shown.text_content() or ""))])
        assert len(whole["lines"]) == 1, whole
    problems = card.evaluate(
        """(card) => [card, ...card.querySelectorAll("*")]
          .filter((el) => el.scrollWidth > el.clientWidth
            || getComputedStyle(el).textOverflow === "ellipsis")
          .map((el) => el.outerHTML.slice(0, 80))"""
    )
    assert problems == []
    width = page.evaluate("document.documentElement.scrollWidth")
    assert width <= 320
    # The floating scan button (spec client/shopping-pwa: Scanning starts from
    # a floating button; scenario Clear of the content's end): a round barcode
    # icon at least 56 px across, whole inside the viewport, and at the page's
    # end over no card.
    fab = page.locator("#scan-fab")
    expect(fab.locator("svg")).to_have_count(1)
    page.evaluate("() => window.scrollTo(0, document.scrollingElement.scrollHeight)")
    geometry = page.evaluate(
        """() => {
          const fab = document.querySelector("#scan-fab");
          const r = fab.getBoundingClientRect();
          const over = [...document.querySelectorAll("#list article.card")]
            .map((c) => c.getBoundingClientRect())
            .filter((c) => c.bottom > r.top && c.top < r.bottom
              && c.right > r.left && c.left < r.right);
          return {width: r.width, height: r.height, right: r.right,
            bottom: r.bottom, viewport: innerHeight, over: over.length,
            round: getComputedStyle(fab).borderRadius};
        }"""
    )
    assert geometry["width"] >= 56 and geometry["height"] >= 56, geometry
    assert geometry["right"] <= 320 and geometry["bottom"] <= geometry["viewport"], (
        geometry
    )
    assert geometry["over"] == 0, geometry
    assert geometry["round"] == "50%", geometry
    # On the 会計 board, scrolled to its end, its last control is clear of the
    # button, which stays shown there (owner, Gate 4: the page scrolls far
    # enough to uncover what the button floats over).
    _open_board(page)
    expect(fab).to_be_visible()
    # Hidden while typing; A picker is not typing (same requirement,
    # shop-native-chrome D5): レシート番号 takes the keyboard, 小売店 opens
    # the system picker.
    number = page.locator('#board input[name="store_transaction_id"]')
    number.focus()
    expect(fab).to_be_hidden()
    number.blur()
    expect(fab).to_be_visible()
    page.locator("#board-store").focus()
    expect(fab).to_be_visible()
    page.locator("#board-store").blur()
    # A focused price whose line is taken out of the cart: the field is
    # removed with no focusout, and the button comes back. The tap is
    # dispatched, as Safari's leaves focus where it was (it does not focus
    # a button), where Playwright's click would move it to the button.
    line = _board_line(page, world["c"]["in cart"])
    line.locator("input.price").focus()
    expect(fab).to_be_hidden()
    line.locator("button.remove").dispatch_event("click")
    expect(line).to_have_count(0)
    expect(fab).to_be_visible()
    page.evaluate("() => window.scrollTo(0, document.scrollingElement.scrollHeight)")
    clash = page.evaluate(
        """() => {
          const r = document.querySelector("#scan-fab").getBoundingClientRect();
          const hits = (el) => {
            const c = el.getBoundingClientRect();
            return c.bottom > r.top && c.top < r.bottom && c.right > r.left
              && c.left < r.right;
          };
          const controls = [...document.querySelectorAll(
            "#view-checkout button, #view-checkout input, #view-checkout select")]
            .filter((el) => el.getClientRects().length > 0);
          const last = controls.reduce((a, b) =>
            b.getBoundingClientRect().bottom > a.getBoundingClientRect().bottom ? b : a);
          // The page's last content, below every view: the credit line.
          const credit = document.querySelector("#credit");
          return {last: last.outerHTML.slice(0, 60), control: hits(last),
            credit: hits(credit)};
        }"""
    )
    assert not clash["control"] and not clash["credit"], clash
    _from_menu(page, '[data-menu="list"]')
    page.evaluate("() => window.scrollTo(0, 0)")
    # At 320 px, one height per row (#333): the scan view's ISBN row's
    # buttons. The outbox row (#328) is gone: its lines are in the menu's 同期
    # section, one line each (test_labels_and_tap_areas, scenario The header
    # at 320 px), and the kept add that filled it is no longer needed here.
    _open_scan(page)
    expect(page.locator("#scan-fab")).to_be_hidden()  # not over the scanner
    heights = page.locator("#isbn-form button:visible").evaluate_all(
        "(bs) => bs.map((b) => b.getBoundingClientRect().height)"
    )
    assert len(heights) >= 2 and len(set(heights)) == 1, heights
    control = set(heights)
    # The header's ☰ menu button (shop-purchase-list D8): a full touch
    # target, at least as high as that row's buttons, and whole inside the
    # 320 px viewport.
    menu = page.locator("#menu-wrap #menu-button")
    expect(menu).to_be_visible()
    box = menu.evaluate(
        """(b) => { const r = b.getBoundingClientRect();
          return {top: r.top, left: r.left, right: r.right, height: r.height}; }"""
    )
    assert box["height"] >= max(control), (box, control)
    assert box["top"] >= 0 and box["left"] >= 0 and box["right"] <= 320, box


STORAGE_ROUTE = f"{API}/storage/v1/**"


def test_cover_and_mark(stack, world, shop_signed_in):
    """Also scenarios (client/shopping-pwa: Image saving is shown) Progress
    while saving and Done, then hidden, and (Storage status is shown)
    Persistent and used: the header's bar and the menu's 同期 section."""
    page = shop_signed_in
    # The world's images are new to the device. Their downloads are held, so
    # the run is seen before its first image is stored.
    held = []

    def hold(route):
        held.append(route)

    page.route(STORAGE_ROUTE, hold)
    _fresh(page)
    bar, images = page.locator("#image-bar"), page.locator("#images")
    expect(bar).to_be_visible()
    expect(bar).to_have_attribute("aria-valuenow", "0")
    total = bar.get_attribute("aria-valuemax")
    assert int(total) > 0, total
    assert bar.evaluate("(b) => b.closest('header') !== null")
    _open_menu(page)
    expect(images).to_be_visible()
    expect(images).to_have_text(f"画像を保存中 0 / {total}")
    deadline = time.monotonic() + 15
    while not held:
        assert time.monotonic() < deadline, "no image download was held"
        page.wait_for_timeout(100)
    page.unroute(STORAGE_ROUTE, hold)
    for route in held:
        try:
            route.continue_()
        except Exception:
            pass  # the page gave up on it already
    # The count rises as each image is stored, then the menu says all are
    # saved, and the line and the bar hide (#259).
    expect(images).to_have_text(re.compile(rf"^画像をすべて保存しました（{total}）$"))
    expect(bar).to_be_hidden()
    expect(images).to_be_hidden(timeout=10_000)
    # The menu's storage line has a persistence word and a used-MB value
    # (WebKit headless may say either; the shape is what is pinned).
    storage = page.locator("#storage")
    expect(storage).to_be_visible()
    expect(storage).to_have_text(
        re.compile(r"^保存領域: 永続(でない)? · 使用 \d+(\.\d)? MB$")
    )
    page.keyboard.press("Escape")
    card = _card(page, world["a1"])
    expect(card.locator("img.cover")).to_have_count(1)
    expect(card.locator("img.mark")).to_have_count(1)
    assert card.evaluate("(c) => c.firstElementChild.matches('img.cover')")
    assert card.evaluate("(c) => c.lastElementChild.matches('img.mark')")
    card.locator("img.cover").click()
    expect(page.locator("#full")).to_be_visible()
    expect(page.locator("#full img")).to_have_attribute("src", re.compile("^blob:"))
    page.locator("#full").click()
    expect(page.locator("#full")).to_be_hidden()


def test_no_cover_no_placeholder(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    card = _card(page, world["a2"])
    # Its シリーズ mark shows once the images are cached; by then a cover
    # would have shown too.
    expect(card.locator("img.mark")).to_have_count(1)
    expect(card.locator("img.cover")).to_have_count(0)
    assert card.evaluate("(c) => c.firstElementChild.matches('.body')")


# Amazon's cover on a card (pwa-amazon-covers D5, D8) ----------------------

# Storage that is not persistent, and, with sessionStorage "quota" set,
# full: storing an image is refused for quota (cache.js stops the run).
SHORT_STORAGE = """(() => {
  // On the prototype: WebKit ignores a method set on navigator.storage itself.
  if (self.StorageManager) StorageManager.prototype.persisted = async () => false;
  if (sessionStorage.getItem("quota") !== "full") return;
  const put = IDBObjectStore.prototype.put;
  IDBObjectStore.prototype.put = function (...args) {
    if (this.name === "images") throw new DOMException("full", "QuotaExceededError");
    return put.apply(this, args);
  };
})()"""


def test_images_short_and_storage(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: Image saving is shown) Some images not
    downloaded and Storage full stays; (Storage status is shown) Not
    persistent, in the warning colour in both themes."""
    page = shop_signed_in
    page.add_init_script(SHORT_STORAGE)
    pill, images = _pill(page), page.locator("#images")

    def fail(route):
        route.fulfill(status=500, body="")

    page.route(STORAGE_ROUTE, fail)
    try:
        _fresh(page)
        # The page reads the patched answer, not WebKit's own (fix round 1).
        assert page.evaluate(
            "() => navigator.storage.persisted === StorageManager.prototype.persisted"
            " && navigator.storage.persisted.toString().includes('false')"
        )
        _open_menu(page)
        expect(images).to_have_text(
            re.compile(r"^画像 \d+ / \d+ を保存（残りは次の同期で）$"), timeout=15_000
        )
        expect(pill).to_be_hidden()  # the menu alone says so
        storage = page.locator("#storage")
        expect(storage).to_have_text(re.compile(r"^保存領域: 永続でない · 使用 "))
        for _, t in _schemes(page):
            _paints(storage, color=t["error"])
        page.emulate_media(color_scheme="no-preference")
        page.keyboard.press("Escape")
    finally:
        page.unroute(STORAGE_ROUTE, fail)
    page.evaluate("() => sessionStorage.setItem('quota', 'full')")
    try:
        _fresh(page)
        expect(pill).to_have_text("容量不足", timeout=15_000)
        _open_menu(page)
        expect(images).to_have_text(re.compile(r"^容量不足：画像 \d+ / \d+ を保存$"))
        page.keyboard.press("Escape")
    finally:
        page.evaluate("() => sessionStorage.removeItem('quota')")


IMAGE_KEYS = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const request = open.result.transaction("images").objectStore("images").getAllKeys();
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      open.result.close();
      resolve(request.result);
    };
  };
})"""

# An ISBN-10 the fixture JPEG answers (4088725093), as a listed copy's ISBN.
AMAZON_ISBN = "9784088725093"
NO_ISBN10 = _isbn13("979100000001")  # a 979 ISBN has no ISBN-10


def _isbn10(isbn13: str) -> str:
    body = isbn13[3:12]
    total = sum((10 - i) * int(d) for i, d in enumerate(body))
    check = -total % 11
    return body + ("X" if check == 10 else str(check))


def _amazon_url(isbn13: str) -> str:
    return f"{COVER_HOST}/images/P/{_isbn10(isbn13)}.09.LZZZZZZZ.jpg"


def _amazon_world(stack, page, world) -> tuple[list[str], list]:
    """Sets the covered copy (a2) and a 979 copy (d), routes the host on this
    page (the fixture JPEG for AMAZON_ISBN, the placeholder for the rest), and
    returns the ISBN-13s of the copies that get a request (every listed copy
    but a1, which has a stored cover, and d) and the list the page's host
    requests are recorded in (url, referer)."""
    _set_isbn(stack, world["a2"], AMAZON_ISBN)
    _set_isbn(stack, world["d"], NO_ISBN10)
    # shop_copy leaves out the copies being proxied or ordered.
    unlisted = ("proxy request", "ordered")
    asked = [world[name] for name in ("a2", "b10", "b2", "e", "f")] + [
        copy_id for status, copy_id in world["c"].items() if status not in unlisted
    ]
    isbns = [_isbn_of(stack, copy_id) for copy_id in asked]
    requests = []

    def host(route):
        request = route.request
        requests.append((request.url, request.headers.get("referer")))
        if request.url == _amazon_url(AMAZON_ISBN):
            route.fulfill(
                body=FIXTURE_COVER.read_bytes(),
                content_type="image/jpeg",
                headers=COVER_CORS,
            )
        else:
            _placeholder(route)

    page.route(COVER_ROUTE, host)
    return isbns, requests


def test_amazon_cover_on_cards(stack, world, shop_signed_in):
    """A listed copy with no 書影 and a 978 ISBN shows Amazon's cover, tagged;
    the placeholder shows nothing; a stored 書影 and a 979 ISBN make no request
    (spec: A stand-in cover from Amazon)."""
    page = shop_signed_in
    isbns, requests = _amazon_world(stack, page, world)
    _fresh(page)
    # 1 stored cover, 2 marks, and every Amazon entry (the placeholder ones
    # count as done).
    images = page.locator("#images")
    expect(images).to_have_text(
        re.compile(rf"^\s*画像をすべて保存しました（{3 + len(isbns)}）\s*$")
    )

    covered = _card(page, world["a2"])
    expect(covered.locator("img.cover")).to_have_count(1)
    expect(covered.locator("img.cover")).to_have_js_property("naturalWidth", 299)
    expect(covered).to_have_attribute("data-cover-source", "amazon")
    expect_amazon_mark(covered)

    blank = _card(page, world["b2"])
    expect(blank.locator("img.mark")).to_have_count(1)  # the images are cached
    expect(blank.locator("img.cover")).to_have_count(0)
    expect(blank.locator(".amazon-tag")).to_have_count(0)
    assert blank.get_attribute("data-cover-source") is None
    assert blank.evaluate("(c) => c.firstElementChild.matches('.body')")

    stored = _card(page, world["a1"])
    expect(stored.locator("img.cover")).to_have_count(1)
    expect(stored.locator(".amazon-tag")).to_have_count(0)
    assert stored.get_attribute("data-cover-source") is None
    expect(_card(page, world["d"]).locator("img.cover")).to_have_count(0)

    urls = {url for url, _ in requests}
    assert _amazon_url(AMAZON_ISBN) in urls
    assert _amazon_url(_isbn_of(stack, world["a1"])) not in urls
    assert not any(_isbn10(NO_ISBN10) in url for url in urls)
    assert urls <= {_amazon_url(isbn) for isbn in isbns}, urls
    assert [url for url, referer in requests if referer] == []

    covered.locator("img.cover").click()
    expect(page.locator("#full")).to_be_visible()
    expect(page.locator("#full img")).to_have_attribute("src", re.compile("^blob:"))
    page.locator("#full").click()
    expect(page.locator("#full")).to_be_hidden()


def test_amazon_cover_offline(stack, world, shop_signed_in):
    """Saved Amazon images show with no network, a placeholder is not asked
    about again the same day, and an image is dropped when its copy leaves the
    list or was never listed (spec: Amazon images are kept for offline use)."""
    page = shop_signed_in
    isbns, requests = _amazon_world(stack, page, world)
    _fresh(page)
    expect(page.locator("#images")).to_have_text(re.compile("画像をすべて保存しました"))
    covered = _card(page, world["a2"])
    expect(covered.locator("img.cover")).to_have_count(1)

    requests.clear()
    page.context.set_offline(True)
    try:
        page.reload()
        expect(_offline(page)).to_be_visible()
        expect(covered.locator("img.cover")).to_have_count(1)
        expect(covered.locator("img.cover")).to_have_js_property("naturalWidth", 299)
        expect_amazon_mark(covered)
        # precached, so it loads with no network
        expect(covered.locator("img.amazon-mark")).not_to_have_js_property(
            "naturalWidth", 0
        )
    finally:
        page.context.set_offline(False)
    assert requests == []

    # An add is not listed: its ISBN-10 gets no key. A copy taken off the list
    # loses its key. The poll on the key is the signal that this refresh has
    # finished, so the requests seen by then are all it made.
    _add_scanned(page, UNTRACKED)
    _await_server_adds(page, stack, UNTRACKED)
    gone = f"amazon/{_isbn10(AMAZON_ISBN)}"
    assert gone in page.evaluate(IMAGE_KEYS)
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 個別資料 SET status = 'shelved' WHERE id = %s", (world["a2"],)
        )
    requests.clear()
    _from_menu(page, "#send")
    deadline = time.monotonic() + 20
    while gone in (keys := page.evaluate(IMAGE_KEYS)):
        assert time.monotonic() < deadline, keys
        page.wait_for_timeout(200)
    # Every other ISBN got the placeholder, which is never kept.
    assert [key for key in keys if key.startswith("amazon/")] == []
    # The second refresh asked nothing for them (the add card's own cover
    # excepted).
    assert [url for url, _ in requests if url != _amazon_url(UNTRACKED)] == []


def test_svg_mark_shown_untransformed(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    mark = _card(page, world["b2"]).locator("img.mark")
    expect(mark).to_have_attribute("src", re.compile("^blob:"))
    page.wait_for_function(
        "(img) => img.complete && img.naturalWidth > 0", arg=mark.element_handle()
    )


# The outbox and the cart (plan Task 9) -----------------------------------


READ_QUEUES = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const db = open.result;
    const all = (name) => new Promise((done, fail) => {
      const request = db.transaction(name).objectStore(name).getAll();
      request.onerror = () => fail(request.error);
      request.onsuccess = () => done(request.result);
    });
    Promise.all([all("outbox"), all("attention")]).then(([outbox, attention]) => {
      db.close();
      resolve({ outbox, attention });
    }, reject);
  };
})"""


def _status(stack, copy_id: int) -> str:
    with psycopg.connect(stack["dsn"]) as conn:
        row = conn.execute(
            "SELECT status::text FROM 個別資料 WHERE id = %s", (copy_id,)
        ).fetchone()
    return row[0]


def _device_queues(page) -> dict:
    """The device's outbox (writes not yet sent) and attention list (writes
    refused), for a timeout's message: unsent and refused look alike from the
    database."""
    try:
        return page.evaluate(READ_QUEUES)
    except Exception as error:  # the page may be closed or mid-navigation
        return {"unreadable": repr(error)}


def _await_status(page, stack, copy_id: int, status: str, timeout: float = 15) -> None:
    """Polls the database until the copy has `status`. Waits through the page,
    never time.sleep, which would stall the test's route handlers."""
    deadline = time.monotonic() + timeout
    while (got := _status(stack, copy_id)) != status:
        assert time.monotonic() < deadline, (
            copy_id,
            got,
            status,
            _device_queues(page),
        )
        page.wait_for_timeout(200)


def _cart_button(page, copy_id: int):
    return _card(page, copy_id).locator("button.cart")


def _pending(page):
    return page.locator("#pending .count")


def _offline(page):
    """The status pill while it says offline (spec client/shopping-pwa: A
    status pill shows only what needs the owner), in place of the header's
    former offline badge."""
    return page.locator('#status-pill[data-state="offline"]')


def _open_menu(page) -> None:
    """Opens the header menu (☰), where the 同期 section's lines are
    (shop-native-chrome D3); Escape closes it again."""
    button = page.locator("#menu-button")
    if button.get_attribute("aria-expanded") != "true":
        button.click()
    expect(page.locator("#menu")).to_be_visible()


# The queued status writes' copy ids, in replay order (created_at, op id).
READ_OUTBOX = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const request = open.result.transaction("outbox").objectStore("outbox").getAll();
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      open.result.close();
      const key = (e) => [e.created_at, e.op_id];
      resolve(request.result
        .sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0))
        .map((entry) => entry.payload.id));
    };
  };
})"""


def _is_copy_patch(request) -> bool:
    path = unquote(urlparse(request.url).path)
    return request.method == "PATCH" and path.endswith("/rest/v1/個別資料")


def _patched_id(request) -> int:
    (eq,) = parse_qs(urlparse(request.url).query)["id"]
    return int(eq.removeprefix("eq."))


COPY_ROUTE = re.compile(r".*/rest/v1/.*")


# The controls on the cards `selector` matches that paint a background.
FILLED_CONTROLS = """(selector) => [...document.querySelectorAll(selector)]
  .flatMap((card) => [...card.querySelectorAll("button, select, input, summary")])
  .filter((el) => !["rgba(0, 0, 0, 0)", "transparent"]
    .includes(getComputedStyle(el).backgroundColor))
  .map((el) => el.className || el.tagName)"""


def test_cart_add(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: The cart button is tinted until the
    copy is in the cart) Before and after, in both themes, and (Buttons
    share one size; statuses are labels) In the cart, said once. The card's
    ISBN is muted, in regular weight (shop-native-chrome D9)."""
    page = shop_signed_in
    _fresh(page)
    button = _cart_button(page, world["a1"])
    expect(button).to_have_text("カゴに入れる")
    expect(button).to_have_attribute("aria-pressed", "false")
    isbn = _card(page, world["a1"]).locator(".isbn")
    expect(isbn).to_have_css("font-weight", "400")
    # No control on a list card is filled, but the cart button of a copy in
    # the cart (world c's): a1's is outlined before the tap.
    filled = page.evaluate(
        FILLED_CONTROLS, '#list article.card:not([data-status="in cart"])'
    )
    assert filled == [], filled
    for _, t in _schemes(page):  # outlined in the accent: no fill
        got = style(button)
        assert got["background"] == "rgba(0, 0, 0, 0)", got
        _paints(button, border=t["accent-text"], color=t["accent-text"])
        _paints(isbn, color=t["muted"])
    button.click()
    _await_status(page, stack, world["a1"], "in cart")
    button = _cart_button(page, world["a1"])
    expect(button).to_have_text("カゴの中 ✓")
    expect(button).to_have_attribute("aria-pressed", "true")
    for _, _t in _schemes(page):  # pressed: pink fill, no outline shadow
        _paints(button, background=SECONDARY, color=ON_PASTEL)
        assert _shadow(button) == ("none", "")
    page.emulate_media(color_scheme="no-preference")
    card = _card(page, world["a1"])
    expect(card.locator(".status")).to_have_count(0)
    assert (card.text_content() or "").count("カゴの中") == 1
    # The filled ones are the cart buttons of copies in the cart, a1's now
    # among them, and only those (spec: No other control on a list card SHALL
    # be filled).
    filled = page.evaluate(
        FILLED_CONTROLS, '#list article.card:not([data-status="in cart"])'
    )
    assert filled == [], filled
    in_cart = page.evaluate(
        FILLED_CONTROLS, '#list article.card[data-status="in cart"]'
    )
    assert in_cart and set(in_cart) == {"cart"}, in_cart
    expect(_pending(page)).to_have_text("0")


# The card editor (shop-card-edit plan Task 2) ------------------------------

# Each element in the editor sheet that is wider than its box (scrollWidth
# past clientWidth), as "tag.class: scroll > client": none should be.
SHEET_OVERFLOW = """() => [...document.querySelectorAll("#edit-sheet, #edit-sheet *")]
  .filter((el) => el.getClientRects().length > 0 && el.scrollWidth > el.clientWidth)
  .map((el) => `${el.tagName}.${el.className}: ${el.scrollWidth} > ${el.clientWidth}`)"""

# A greyed status row's text colour and the background it is painted on
# (its own, else the nearest ancestor's that isn't transparent).
OFF_ROW_PAINT = """() => {
  const row = document.querySelector("#edit-sheet .row.off");
  const clear = ["rgba(0, 0, 0, 0)", "transparent"];
  let el = row;
  while (el && clear.includes(getComputedStyle(el).backgroundColor)) el = el.parentElement;
  return { color: getComputedStyle(row).color,
           background: el ? getComputedStyle(el).backgroundColor : null };
}"""

# The editor's first shown line, below its header: the full title.
FIRST_LINE = """() => [...document.querySelector("#edit-sheet .scroll").children]
  .find((el) => el.getClientRects().length > 0)
  ?.contains(document.getElementById("edit-sheet-title"))"""


def _sheet(page):
    return page.locator("#edit-sheet")


def _status_row(page, status: str):
    return page.locator(f'#edit-sheet input[name="status"][value="{status}"]')


def test_card_editor_opens_and_sets_status(stack, world, doujinshi, shop_signed_in):
    """Scenarios (client/shopping-pwa: A tap on a card opens its editor) A
    tap opens the editor; Closed without a change; The cover still opens
    full size; The cart button keeps its action; (The editor changes a
    copy's status) Queued to want; Changed offline; Out of print is for
    books. Also #457: a click that lands on another copy than its press
    began on opens nothing; and (Gate 3) the header reads 「編集」, the full
    title is the body's first line, no line overflows at 320 px in English,
    and a greyed row is legible in dark mode."""
    page = shop_signed_in
    context = page.context
    _fresh(page)
    a1 = world["a1"]
    sheet = _sheet(page)
    # A tap on the title opens the editor, showing 買いたい checked.
    _card(page, a1).locator(".title").click()
    expect(sheet).to_be_visible()
    expect(sheet.locator(".head h2")).to_have_text("編集")
    expect(page.locator("#edit-sheet-title")).to_have_text(f"{TITLE}A 1")
    assert page.evaluate(FIRST_LINE), "the title isn't the sheet's first line"
    expect(_status_row(page, "want")).to_be_checked()
    expect(sheet.locator("button.save")).to_be_disabled()
    sheet.locator("button.cancel").click()
    expect(sheet).to_be_hidden()
    expect(_pending(page)).to_have_text("0")
    # A copy in the cart, at 320 px in English: the greyed row and its reason
    # fit; in dark mode its text stands out from its background.
    page.set_viewport_size({"width": 320, "height": 640})
    _from_menu(page, '[data-lang="en"]')
    try:
        _card(page, world["c"]["in cart"]).locator(".title").click()
        expect(sheet).to_be_visible()
        off = sheet.locator(".row.off")
        expect(off).to_contain_text("In cart")
        expect(off).to_contain_text("Take it out of the cart to change this")
        expect(sheet.locator('input[name="status"]')).to_have_count(0)
        assert page.evaluate(SHEET_OVERFLOW) == []
        page.emulate_media(color_scheme="dark")
        paint = page.evaluate(OFF_ROW_PAINT)
        assert paint["color"] != paint["background"], paint
        page.emulate_media(color_scheme="no-preference")
        page.keyboard.press("Escape")
        expect(sheet).to_be_hidden()
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)
        _from_menu(page, '[data-lang="ja"]')
    # The cover opens full size, not the editor.
    _card(page, a1).locator("img.cover").click()
    expect(page.locator("#full")).to_be_visible()
    expect(sheet).to_be_hidden()
    page.locator("#full").click()
    expect(page.locator("#full")).to_be_hidden()
    # The cart button keeps its action, and opens nothing.
    _cart_button(page, a1).click()
    _await_status(page, stack, a1, "in cart")
    expect(sheet).to_be_hidden()
    _cart_button(page, a1).click()
    _await_status(page, stack, a1, "want")
    expect(sheet).to_be_hidden()
    # Queued to want, on 古本屋.
    queued = world["c"]["queued"]
    _preset(page, "used")
    _card(page, queued).locator(".title").click()
    expect(_status_row(page, "queued")).to_be_checked()
    _status_row(page, "want").check()
    sheet.locator("button.save").click()
    expect(sheet).to_be_hidden()
    _await_status(page, stack, queued, "want")
    # Changed offline: queued, then sent once the network returns.
    _preset(page, "want")
    _sync_idle(page)
    context.set_offline(True)
    try:
        _card(page, a1).locator(".title").click()
        _status_row(page, "queued").check()
        sheet.locator("button.save").click()
        expect(sheet).to_be_hidden()
        expect(_pending(page)).to_have_text("1")
    finally:
        context.set_offline(False)
    _from_menu(page, "#send")
    _await_status(page, stack, a1, "queued")
    expect(_pending(page)).to_have_text("0")
    # A 同人誌's editor offers no 長期品切れ.
    _preset(page, "market")
    _card(page, doujinshi["want"]).locator(".title").click()
    expect(_status_row(page, "want")).to_be_checked()
    expect(_status_row(page, "out of print")).to_have_count(0)
    sheet.locator("button.cancel").click()
    expect(sheet).to_be_hidden()
    # #457: a press on one card, the list redrawn, then a click on another
    # copy's card opens nothing.
    _preset(page, "want")
    a2 = world["a2"]
    expect(_card(page, a2)).to_be_visible()
    _sync_idle(page)
    _card(page, world["b2"]).locator(".title").dispatch_event("pointerdown")
    page.locator("#list").dispatch_event("pointerup")
    page.evaluate(WATCH_REDRAW)
    # A sync pass redraws the list with no click of its own.
    page.evaluate("() => window.dispatchEvent(new Event('online'))")
    page.wait_for_function("() => window.__redrawn")
    _card(page, a2).locator(".title").dispatch_event("click")
    page.wait_for_timeout(500)
    expect(sheet).to_be_hidden()


def test_card_editor_conflict(stack, world, shop_signed_in):
    """Scenario (client/shopping-pwa: The editor changes a copy's status)
    A status changed elsewhere: the copy, bought elsewhere after its editor opened,
    stays `purchased`, and the write is listed in 要確認."""
    page = shop_signed_in
    _fresh(page)
    a1 = world["a1"]
    sheet = _sheet(page)
    _sync_idle(page)
    _card(page, a1).locator(".title").click()
    expect(_status_row(page, "want")).to_be_checked()
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'purchased' WHERE id = %s", (a1,))
    _status_row(page, "queued").check()
    sheet.locator("button.save").click()
    expect(sheet).to_be_hidden()
    item = page.locator("#attention li", has_text=f"{TITLE}A")
    expect(item).to_contain_text("買いたい → 購入保留中")
    expect(item).to_contain_text("購入済み")
    assert _status(stack, a1) == "purchased"
    expect(_pending(page)).to_have_text("0")


def test_card_editor_cart(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: Some statuses are shown but not changed
    in the editor) A copy in the cart; Out of the cart from the editor. Also a
    touch-scroll's press, cancelled, doesn't swallow the next press-less
    click (VoiceOver) on another card."""
    page = shop_signed_in
    _fresh(page)
    queued = world["c"]["queued"]
    sheet = _sheet(page)
    _preset(page, "used")
    _cart_button(page, queued).click()
    _await_status(page, stack, queued, "in cart")
    _sync_idle(page)
    # A press on another card that the browser cancels (a scroll), then a
    # click with no press: it opens the clicked card's editor.
    _card(page, world["c"]["research"]).locator(".title").dispatch_event("pointerdown")
    page.locator("#list").dispatch_event("pointercancel")
    _card(page, queued).locator(".title").dispatch_event("click")
    expect(sheet).to_be_visible()
    off = sheet.locator(".row.off")
    expect(off).to_contain_text("カゴの中")
    expect(off).to_contain_text("カゴから出してから変更できます")
    expect(sheet.locator('input[name="status"]:enabled')).to_have_count(0)
    # メモ isn't shut by the cart.
    expect(sheet.locator("fieldset.note")).to_be_visible()
    expect(page.locator("#edit-note")).to_be_editable()
    out = sheet.get_by_role("button", name="カゴから出す", exact=True)
    out.click()
    _await_status(page, stack, queued, "queued")
    expect(sheet).to_be_visible()
    expect(_status_row(page, "queued")).to_be_checked()
    expect(sheet.locator('input[name="status"]')).to_have_count(4)
    expect(sheet.locator('input[name="status"]:disabled')).to_have_count(0)
    expect(sheet.locator(".row.off")).to_have_count(0)
    expect(out).to_have_count(0)
    expect(sheet.locator("button.save")).to_be_disabled()
    sheet.locator("button.cancel").click()
    expect(sheet).to_be_hidden()
    expect(_cart_button(page, queued)).to_have_attribute("aria-pressed", "false")


NOTE = "初版帯付きを探す"

# The sheet against the visual viewport (once the page is resized, the
# on-screen keyboard's stand-in): its height, its bottom edge and 保存's
# edges, and whether the sheet is no taller than the viewport, its bottom
# not below the viewport's (behind the keyboard), with 保存 inside it.
SHEET_FIT = """() => {
  const viewport = window.visualViewport;
  const top = viewport.offsetTop;
  const bottom = top + viewport.height;
  const sheet = document.getElementById("edit-sheet").getBoundingClientRect();
  const save = document.querySelector("#edit-sheet button.save").getBoundingClientRect();
  return {
    viewport: viewport.height,
    viewportBottom: bottom,
    sheet: sheet.height,
    sheetBottom: sheet.bottom,
    saveTop: save.top,
    saveBottom: save.bottom,
    fits: sheet.height <= viewport.height + 0.5 && sheet.bottom <= bottom + 0.5
      && save.top >= top - 0.5 && save.bottom <= bottom + 0.5,
  };
}"""


# iOS's on-screen keyboard, as the page sees it: the visual viewport 500 px
# tall, `top` px down the layout viewport (iOS pans it to keep the focused
# field in view), announced by its `resize`; and gone.
KEYBOARD_UP = """(top) => {
  const viewport = window.visualViewport;
  Object.defineProperty(viewport, "height", { configurable: true, get: () => 500 });
  Object.defineProperty(viewport, "offsetTop", { configurable: true, get: () => top });
  viewport.dispatchEvent(new Event("resize"));
}"""
KEYBOARD_DOWN = """() => {
  const viewport = window.visualViewport;
  delete viewport.height;
  delete viewport.offsetTop;
  viewport.dispatchEvent(new Event("resize"));
}"""


def _sheet_fits(page) -> None:
    """The sheet is no taller than the visual viewport, and 保存 is inside
    it; on a timeout the assertion says what the sheet measured."""
    try:
        page.wait_for_function(f"() => ({SHEET_FIT})().fits", timeout=5000)
    except PlaywrightTimeoutError:
        pass
    fit = page.evaluate(SHEET_FIT)
    assert fit["fits"], fit


def _notes(stack, copy_id: int) -> str | None:
    with psycopg.connect(stack["dsn"]) as conn:
        row = conn.execute(
            "SELECT notes FROM 個別資料 WHERE id = %s", (copy_id,)
        ).fetchone()
    return row[0]


def _await_notes(
    page, stack, copy_id: int, notes: str | None, timeout: float = 15
) -> None:
    """Polls the database until the copy's メモ is `notes`, through the page
    (as _await_status)."""
    deadline = time.monotonic() + timeout
    while (got := _notes(stack, copy_id)) != notes:
        assert time.monotonic() < deadline, (copy_id, got, notes, _device_queues(page))
        page.wait_for_timeout(200)


def test_card_editor_note(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: The editor changes a copy's メモ) A note
    is added; A note is cleared; A note changed elsewhere. Also (Gate 3 fix 3,
    Review Focus 5) with メモ focused and the viewport shrunk as the keyboard
    shrinks it, the sheet is no taller than the visual viewport, and 保存 is
    inside it."""
    page = shop_signed_in
    context = page.context
    _fresh(page)
    a1 = world["a1"]
    sheet = _sheet(page)
    note = page.locator("#edit-note")
    card = _card(page, a1)
    # A note is added: on the server, and on the card in muted text.
    card.locator(".title").click()
    expect(note).to_be_editable()
    expect(note).to_have_value("")
    note.fill(NOTE)
    sheet.locator("button.save").click()
    expect(sheet).to_be_hidden()
    expect(card.locator(".note")).to_have_text(NOTE)
    _await_notes(page, stack, a1, NOTE)
    # Read once the card's redraw after the pass is over: a detached card
    # reports no colour, so the muted colour is retried and the note's
    # compared with expect's retries.
    muted = ""
    for _ in range(50):
        muted = card.locator(".isbn").evaluate("(el) => getComputedStyle(el).color")
        if muted:
            break
        page.wait_for_timeout(100)
    expect(card.locator(".note")).to_have_css("color", muted)
    # A note is cleared: NULL on the server, and no note on the card.
    card.locator(".title").click()
    expect(note).to_have_value(NOTE)
    note.fill("")
    sheet.locator("button.save").click()
    expect(sheet).to_be_hidden()
    _await_notes(page, stack, a1, None)
    expect(card.locator(".note")).to_have_count(0)
    # A note changed elsewhere: written offline and changed on the server
    # before it is sent. The server's is kept, and the write is in 要確認.
    _sync_idle(page)
    context.set_offline(True)
    try:
        card.locator(".title").click()
        expect(note).to_have_value("")
        note.fill("A")
        sheet.locator("button.save").click()
        expect(sheet).to_be_hidden()
        expect(_pending(page)).to_have_text("1")
        expect(card.locator(".note")).to_have_text("A")
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute("UPDATE 個別資料 SET notes = 'B' WHERE id = %s", (a1,))
    finally:
        context.set_offline(False)
    _from_menu(page, "#send")
    item = page.locator("#attention li", has_text=f"{TITLE}A")
    expect(item).to_contain_text("メモ：— → A")
    expect(item).to_contain_text("B")
    expect(_pending(page)).to_have_text("0")
    assert _notes(stack, a1) == "B"
    # The keyboard: メモ focused on a phone. As iOS's keyboard does, the
    # visual viewport shrinks to 500 px while the layout viewport (and `vh`)
    # stays 844 px, at its top and then panned 100 px down; then the page
    # itself is resized to 500 px.
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        card.locator(".title").click()
        expect(sheet).to_be_visible()
        note.focus()
        page.evaluate(KEYBOARD_UP, 0)
        _sheet_fits(page)
        page.evaluate(KEYBOARD_UP, 100)
        _sheet_fits(page)
        page.evaluate(KEYBOARD_DOWN)
        page.set_viewport_size({"width": 390, "height": 500})
        _sheet_fits(page)
        expect(note).to_be_focused()
        page.keyboard.press("Escape")
        expect(sheet).to_be_hidden()
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


# Marks a copy's 体現形 as loaded from Airtable (ingest's ledger has a source
# for it), so decide_candidate refuses it as not a discovery candidate: a
# shop-world copy set to pending is otherwise accepted as one.
LOADED_SOURCE = "recShopEditTest01"


def _mark_loaded(conn, copy_id: int) -> None:
    (manifestation,) = conn.execute(
        "SELECT 体現形_id FROM 個別資料 WHERE id = %s", (copy_id,)
    ).fetchone()
    key = json.dumps({"id": manifestation})
    conn.execute(
        "INSERT INTO ingest.load_target (target_table, target_key, from_source, written) "
        "VALUES ('体現形', %s::jsonb, '{}', '{}')",
        (key,),
    )
    conn.execute(
        "INSERT INTO ingest.load_source "
        "(source_table, source_record, target_table, target_key) "
        "VALUES ('資料', %s, '体現形', %s::jsonb)",
        (LOADED_SOURCE, key),
    )


def _unmark_loaded(stack) -> None:
    with psycopg.connect(stack["dsn"]) as conn:
        keys = conn.execute(
            "DELETE FROM ingest.load_source WHERE source_record = %s RETURNING target_key",
            (LOADED_SOURCE,),
        ).fetchall()
        for (key,) in keys:
            conn.execute(
                "DELETE FROM ingest.load_target WHERE target_table = '体現形' "
                "AND target_key = %s::jsonb",
                (json.dumps(key),),
            )


def _rating(stack, book_id: int) -> tuple[str, bool]:
    """A 同人誌's 成人指定, and whether it is still marked unchecked."""
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            "SELECT d.成人指定, EXISTS (SELECT 1 FROM 同人誌_成人指定_未確認 m "
            "WHERE m.同人誌_id = d.id) FROM 同人誌 d WHERE d.id = %s",
            (book_id,),
        ).fetchone()


def _await_rating(
    page, stack, book_id: int, expected: tuple[str, bool], timeout: float = 15
) -> None:
    """Polls the database until the 同人誌's (成人指定, unchecked) is
    `expected`, through the page (as _await_status)."""
    deadline = time.monotonic() + timeout
    while (got := _rating(stack, book_id)) != expected:
        assert time.monotonic() < deadline, (
            book_id,
            got,
            expected,
            _device_queues(page),
        )
        page.wait_for_timeout(200)


def test_card_editor_rating(stack, world, doujinshi, shop_signed_in):
    """Scenario (client/shopping-pwa: The editor changes a 同人誌's 成人指定)
    Marked adult: an unchecked All ages 同人誌 set to R-18 is 成人向け（性）
    on the server and no longer unchecked, and its market card's cover is
    blurred without a reload. Also Gate 2's confirm rule: an unchecked
    成人指定 shows 「未確認」 and 保存 (reading 「確認」, Gate 3) is enabled
    with no change; saved unchanged, it is no longer unchecked."""
    page = shop_signed_in
    _doujinshi_covers(stack, doujinshi)  # want: All ages; pending: R-18
    want, pending = doujinshi["want"], doujinshi["pending"]
    with psycopg.connect(stack["dsn"]) as conn:
        for book in (doujinshi["want_book"], doujinshi["pending_book"]):
            conn.execute(
                "INSERT INTO 同人誌_成人指定_未確認 (同人誌_id) VALUES (%s)", (book,)
            )
    _fresh(page)
    _preset(page, "market")
    sheet = _sheet(page)
    rating = sheet.locator("fieldset.rating")
    save = sheet.locator("button.save")
    card = _card(page, want)
    expect(card.locator("img.cover")).to_be_visible()
    assert not _blurred(page, card)
    # Unchecked: 「未確認」, the four ratings by their labels, All ages chosen,
    # and 保存 enabled as 「確認」 with nothing changed.
    card.locator(".title").click()
    expect(sheet).to_be_visible()
    expect(rating).to_be_visible()
    expect(rating.locator(".tag")).to_have_text("未確認")
    buttons = rating.locator(".ratings button")
    r18 = rating.locator(f'button[data-rating="{R18}"]')
    all_ages = rating.locator('button[data-rating="指定なし"]')
    expect(buttons).to_have_text(["All ages", "R-15", "R-18", "R-18G"])
    expect(all_ages).to_have_attribute("aria-pressed", "true")
    expect(save).to_be_enabled()
    expect(save).to_have_text("確認")
    thumb = sheet.locator(".who img.cover")
    expect(thumb).not_to_have_class(re.compile(r"\bblurred\b"))
    # Marked adult: R-18 chosen, 保存 reads 保存, and the cover blurs at once,
    # the sheet's thumbnail as soon as it is chosen.
    r18.click()
    expect(r18).to_have_attribute("aria-pressed", "true")
    expect(all_ages).to_have_attribute("aria-pressed", "false")
    expect(save).to_have_text("保存")
    expect(thumb).to_have_class(re.compile(r"\bblurred\b"))
    save.click()
    expect(sheet).to_be_hidden()
    expect(
        card.locator('button.cover-blur[aria-pressed="false"] img.cover')
    ).to_be_visible()
    assert _blurred(page, card)
    _await_rating(page, stack, doujinshi["want_book"], (R18, False))
    # Reopened: checked now, so no 「未確認」 and nothing to save; R-18 chosen.
    card.locator(".title").click()
    expect(sheet).to_be_visible()
    expect(rating.locator(".tag")).to_be_hidden()
    expect(r18).to_have_attribute("aria-pressed", "true")
    expect(save).to_be_disabled()
    expect(save).to_have_text("保存")
    sheet.locator("button.cancel").click()
    expect(sheet).to_be_hidden()
    # A second unchecked 同人誌 (R-18), confirmed with no change: no longer
    # unchecked, 成人指定 unchanged.
    _card(page, pending).locator(".title").click()
    expect(sheet).to_be_visible()
    expect(rating.locator(".tag")).to_be_visible()
    expect(r18).to_have_attribute("aria-pressed", "true")
    expect(save).to_have_text("確認")
    save.click()
    expect(sheet).to_be_hidden()
    _await_rating(page, stack, doujinshi["pending_book"], (R18, False))
    expect(_pending(page)).to_have_text("0")
    # A reveal (D8, #539): a cover tapped clear stays clear in its sheet,
    # opened over the list (no view change), even with R-18 chosen there.
    blur = card.locator("button.cover-blur")
    blur.click()
    expect(blur).to_have_attribute("aria-pressed", "true")
    card.locator(".title").click()
    expect(sheet).to_be_visible()
    all_ages.click()
    r18.click()
    expect(r18).to_have_attribute("aria-pressed", "true")
    expect(thumb).not_to_have_class(re.compile(r"\bblurred\b"))
    sheet.locator("button.cancel").click()
    expect(sheet).to_be_hidden()


def test_card_editor_pending(stack, world, no_candidates, shop_signed_in):
    """Scenarios (client/shopping-pwa: A discovered pending copy's status is a
    新刊 decision) Decided from a scan result; A loaded pending copy. The
    loaded copy reaches decide_candidate's real refusal, and the replay falls
    back to the status write. Also: focus returns to 検索's results when the
    opener's card has gone from them."""
    page = shop_signed_in
    sheet = _sheet(page)
    isbn = _isbn13("978400000092")
    found = add_candidate(stack, "92", isbn)
    loaded = world["e"]
    refusals = []

    def note_refusal(response):
        if "/rpc/decide_candidate" in response.url and response.status >= 400:
            refusals.append(response.text())

    page.on("response", note_refusal)
    try:
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute(
                "UPDATE 個別資料 SET status = 'pending' WHERE id = %s", (loaded,)
            )
            _mark_loaded(conn, loaded)
        _fresh(page)
        # A discovered candidate, from its scan result: 「未定（新刊）」 above
        # three rows, none checked.
        _open_scan(page)
        _type_isbn(page, isbn)
        result = page.locator("#scan-result")
        expect(result).to_have_attribute("data-status", "pending")
        result.locator(f'article.card[data-copy-id="{found}"] .title').click()
        expect(sheet).to_be_visible()
        lead = sheet.locator("fieldset.status .lead")
        expect(lead).to_have_text("未定（新刊）")
        expect(sheet.locator('input[name="status"]')).to_have_count(3)
        expect(sheet.locator('input[name="status"]:enabled')).to_have_count(3)
        expect(sheet.locator('input[name="status"]:checked')).to_have_count(0)
        lead_box = lead.bounding_box()
        rows_box = sheet.locator("fieldset.status .rows").bounding_box()
        assert lead_box and rows_box
        assert lead_box["y"] + lead_box["height"] <= rows_box["y"], (lead_box, rows_box)
        _status_row(page, "queued").check()
        sheet.locator("button.save").click()
        expect(sheet).to_be_hidden()
        _await_status(page, stack, found, "queued")
        with psycopg.connect(stack["dsn"]) as conn:
            decisions = conn.execute(
                "SELECT decision FROM candidate_decision WHERE copy_id = %s", (found,)
            ).fetchall()
        assert decisions == [("queued",)], decisions
        # A decision has no undo (design D9): the bar only says the new
        # status and where the copy is shown (D10).
        bar = page.locator("#undo-bar")
        expect(bar.locator('[role="status"] .done')).to_have_text(
            "購入保留中にしました（古本屋で表示されます）"
        )
        expect(bar.get_by_text("元に戻す")).to_be_hidden()
        assert refusals == [], refusals
        # Decided elsewhere while its sheet is open: 要確認 says so as 新刊
        # does (pending_status's attention wording).
        moved_isbn = _isbn13("978400000093")
        moved = add_candidate(stack, "93", moved_isbn)
        _type_isbn(page, moved_isbn)  # still on the scan view
        result.locator(f'article.card[data-copy-id="{moved}"] .title').click()
        expect(sheet).to_be_visible()
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute(
                "UPDATE 個別資料 SET status = 'research' WHERE id = %s", (moved,)
            )
        _status_row(page, "want").check()
        sheet.locator("button.save").click()
        expect(sheet).to_be_hidden()
        handled = page.locator('#attention li[data-kind="pending_status"]')
        expect(handled).to_contain_text(
            f"{TRIAGE_TITLE} 93: 他で処理済み（現在 調査中）"
        )
        _open_triage(page)
        expect(_candidate_card(page, found)).to_have_count(0)
        # A loaded pending copy, from 検索.
        _open_search(page)
        page.fill("#search-input", f"{TITLE}E")
        card = page.locator(f'#search-results article.card[data-copy-id="{loaded}"]')
        card.locator(".title").click()
        expect(sheet).to_be_visible()
        expect(sheet.locator("fieldset.status .lead")).to_be_visible()
        # Its card leaves the results while the sheet is open: キャンセル
        # returns focus to the results, not to the hidden list.
        page.evaluate(
            """() => {
              const input = document.getElementById("search-input");
              input.value = "どこにもない";
              input.dispatchEvent(new Event("input", { bubbles: true }));
            }"""
        )
        expect(card).to_have_count(0)
        sheet.locator("button.cancel").click()
        expect(sheet).to_be_hidden()
        page.wait_for_function("() => document.activeElement?.id === 'search-results'")
        page.fill("#search-input", f"{TITLE}E")
        card.locator(".title").click()
        expect(sheet).to_be_visible()
        _status_row(page, "want").check()
        sheet.locator("button.save").click()
        expect(sheet).to_be_hidden()
        _await_status(page, stack, loaded, "want")
        _sync_idle(page)
        assert any("is not a discovery candidate" in body for body in refusals), (
            refusals
        )
        # Only the decision made elsewhere waits in 要確認.
        expect(page.locator("#attention li")).to_have_count(1)
        expect(handled).to_have_count(1)
        with psycopg.connect(stack["dsn"]) as conn:
            (count,) = conn.execute(
                "SELECT count(*) FROM candidate_decision WHERE copy_id = %s", (loaded,)
            ).fetchone()
        assert count == 0
    finally:
        _unmark_loaded(stack)


def _undo_bar(page):
    """The undo bar, its status's announcement (the `.done` line) and its
    「元に戻す」 button (shop-card-edit D9, D10)."""
    bar = page.locator("#undo-bar")
    return (
        bar,
        bar.locator('[role="status"] .done'),
        bar.get_by_role("button", name="元に戻す", exact=True),
    )


def test_card_editor_leaves_list(stack, world, doujinshi, shop_signed_in):
    """Scenario (client/shopping-pwa: A card that leaves its list says where
    it went) A 同人誌 set to queued leaves the market; then 「元に戻す」
    returns it, and 検索 finds it and opens its editor from its row (D4a).
    Also D9 (Gate 3 fix 2): the bar names what changed (メモ alone; status
    and メモ together, both undone), and an undo after a change elsewhere is
    a compare-and-set listed in 要確認 (Review Focus 4)."""
    page = shop_signed_in
    _fresh(page)
    sheet = _sheet(page)
    save = sheet.locator("button.save")
    bar, said, undo = _undo_bar(page)
    want, a1 = doujinshi["want"], world["a1"]
    note = page.locator("#edit-note")
    # A 同人誌 set to queued leaves the market, and the bar says where it is.
    _preset(page, "market")
    card = _card(page, want)
    card.locator(".title").click()
    expect(sheet).to_be_visible()
    _status_row(page, "queued").check()
    save.click()
    expect(sheet).to_be_hidden()
    expect(card).to_have_count(0)
    expect(bar).to_be_visible()
    expect(said).to_have_text("購入保留中にしました（検索で表示されます）")
    # 「元に戻す」: want again, and back on the market.
    undo.click()
    expect(bar).to_be_hidden()
    expect(card).to_be_visible()
    _await_status(page, stack, want, "want")
    # Queued once more, then found in 検索 and changed from its row.
    card.locator(".title").click()
    expect(sheet).to_be_visible()
    expect(sheet.locator(".gone")).to_be_hidden()
    expect(_status_row(page, "want")).to_be_checked()
    _status_row(page, "queued").check()
    expect(_status_row(page, "queued")).to_be_checked()
    save.click()
    expect(card).to_have_count(0)
    _await_status(page, stack, want, "queued")
    _open_search(page)
    page.fill("#search-input", DOUJINSHI_WANT)
    row = page.locator(f'#search-results li[data-edit-copy="{want}"]')
    row.locator(".title").click()
    expect(sheet).to_be_visible()
    expect(_status_row(page, "queued")).to_be_checked()
    _status_row(page, "want").check()
    save.click()
    expect(sheet).to_be_hidden()
    _await_status(page, stack, want, "want")
    # メモ alone: 「メモを変更しました」.
    _from_menu(page, '[data-menu="list"]')
    _preset(page, "used")
    a1_card = _card(page, a1)
    a1_card.locator(".title").click()
    note.fill("A")
    save.click()
    expect(said).to_have_text("メモを変更しました")
    expect(undo).to_be_visible()
    _await_notes(page, stack, a1, "A")
    # Status and メモ: 「変更しました」, and 「元に戻す」 undoes both.
    a1_card.locator(".title").click()
    _status_row(page, "research").check()
    note.fill("B")
    save.click()
    expect(said).to_have_text("変更しました")
    undo.click()
    expect(bar).to_be_hidden()
    _await_status(page, stack, a1, "want")
    _await_notes(page, stack, a1, "A")
    # Undo after a change elsewhere: the reverse write finds `purchased`, so
    # a1 stays purchased and 要確認 lists it. Focus holds the bar meanwhile.
    _sync_idle(page)
    a1_card.locator(".title").click()
    _status_row(page, "queued").check()
    save.click()
    expect(said).to_have_text("状態を変更しました")
    undo.focus()
    _await_status(page, stack, a1, "queued")
    _sync_idle(page)
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'purchased' WHERE id = %s", (a1,))
    undo.click()
    item = page.locator("#attention li", has_text=f"{TITLE}A")
    expect(item).to_contain_text("購入保留中 → 買いたい")
    expect(item).to_contain_text("購入済み")
    assert _status(stack, a1) == "purchased"
    expect(_pending(page)).to_have_text("0")


def test_card_editor_copy_gone(stack, world, shop_signed_in):
    """Scenario (client/shopping-pwa: A tap on a card opens its editor) The
    copy changes elsewhere while its editor is open: bought elsewhere, then a
    sync; the sheet stays open, 保存 is disabled, and a line says why (D11)."""
    page = shop_signed_in
    _fresh(page)
    a1 = world["a1"]
    sheet = _sheet(page)
    save = sheet.locator("button.save")
    gone = sheet.locator(".gone")
    _sync_idle(page)
    _card(page, a1).locator(".title").click()
    expect(sheet).to_be_visible()
    expect(gone).to_be_hidden()
    _status_row(page, "queued").check()
    expect(save).to_be_enabled()
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'purchased' WHERE id = %s", (a1,))
    page.evaluate("() => window.dispatchEvent(new Event('online'))")
    expect(gone).to_have_text("この資料は変更されたため保存できません")
    expect(gone).to_be_visible()
    expect(save).to_be_disabled()
    expect(sheet).to_be_visible()
    sheet.locator("button.cancel").click()
    expect(sheet).to_be_hidden()
    expect(_pending(page)).to_have_text("0")


def test_cart_undo_restores_status(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    _preset(page, "used")
    queued = world["c"]["queued"]
    _cart_button(page, queued).click()
    _await_status(page, stack, queued, "in cart")
    expect(_cart_button(page, queued)).to_have_attribute("aria-pressed", "true")
    _cart_button(page, queued).click()
    _await_status(page, stack, queued, "queued")
    expect(_cart_button(page, queued)).to_have_attribute("aria-pressed", "false")


def test_cart_undo_unknown_earlier_status_returns_want(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    in_cart = world["c"]["in cart"]  # put in the cart elsewhere; none saved here
    expect(_cart_button(page, in_cart)).to_have_attribute("aria-pressed", "true")
    _cart_button(page, in_cart).click()
    _await_status(page, stack, in_cart, "want")


def test_cart_conflict_needs_attention(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    a1 = world["a1"]
    expect(_card(page, a1)).to_have_attribute("data-status", "want")
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'purchased' WHERE id = %s", (a1,))
    _cart_button(page, a1).click()
    item = page.locator("#attention li", has_text=f"{TITLE}A")
    expect(item).to_contain_text("買いたい → カゴの中")
    expect(item).to_contain_text("購入済み")
    assert _status(stack, a1) == "purchased"
    expect(_pending(page)).to_have_text("0")


def test_queue_survives_relaunch(stack, world, shop_signed_in):
    page = shop_signed_in
    context = page.context
    _fresh(page)
    copies = [world["a1"], world["a2"]]
    expect(_card(page, copies[0])).to_be_visible()  # this world, before offline
    context.set_offline(True)
    try:
        for copy_id in copies:
            _cart_button(page, copy_id).click()
            expect(_cart_button(page, copy_id)).to_have_attribute(
                "aria-pressed", "true"
            )
        expect(_pending(page)).to_have_text("2")
        page.close()
    finally:
        context.set_offline(False)
    assert [_status(stack, c) for c in copies] == ["want", "want"]
    relaunched = context.new_page()
    try:
        relaunched.goto(SHOP)
        _app_shown(relaunched)
        for copy_id in copies:
            _await_status(relaunched, stack, copy_id, "in cart")
        expect(_pending(relaunched)).to_have_text("0")
    finally:
        relaunched.close()


# From now on, holds open each transaction that reads shop_copy from the
# device's snapshot, until window.__release is set, by chaining reads on it
# (window.__held counts them). Only those reads wait: a readwrite hold would
# hold every write too, since WebKit runs one readwrite transaction at a time.
HOLD_SHOP_COPY = """() => {
  window.__release = false;
  window.__held = 0;
  const get = IDBObjectStore.prototype.get;
  IDBObjectStore.prototype.get = function (key) {
    const request = get.call(this, key);
    if (this.name === "snapshot" && key === "shop_copy" && !window.__release) {
      window.__held += 1;
      const store = this;
      const spin = () => {
        if (!window.__release) get.call(store, key).onsuccess = spin;
      };
      spin();
    }
    return request;
  };
}"""

# As HOLD_SHOP_COPY, but armed only once a purchase's transaction commits:
# a read held earlier (a sync's redraw) would keep its read-only transaction
# on `snapshot` open and block the purchase's own (till-safety D4). Only a
# read-only read is held (the redraw's): a sync's snapshot refresh reads
# shop_copy in a read-write transaction that spans prefs, and holding it
# would block every later write to prefs. With `fail`, the first such read
# throws instead, once.
HOLD_AFTER_PURCHASE = """(fail = false) => {
  window.__release = false;
  window.__held = 0;
  let queued = false;
  const add = IDBObjectStore.prototype.add;
  IDBObjectStore.prototype.add = function (value, key) {
    if (this.name === "outbox" && value?.kind === "purchase") {
      this.transaction.addEventListener("complete", () => { queued = true; });
    }
    return add.call(this, value, key);
  };
  const get = IDBObjectStore.prototype.get;
  IDBObjectStore.prototype.get = function (key) {
    const request = get.call(this, key);
    const redraw = this.transaction.mode === "readonly";
    if (queued && redraw && this.name === "snapshot" && key === "shop_copy" && !window.__release) {
      if (fail) {
        window.__release = true;
        throw new DOMException("held read failed", "UnknownError");
      }
      window.__held += 1;
      const store = this;
      const spin = () => {
        if (!window.__release) get.call(store, key).onsuccess = spin;
      };
      spin();
    }
    return request;
  };
}"""

# Notes, from now on, when the list is redrawn (its cards replaced) or a
# redraw is put off because a press is in progress (#list aria-busy).
WATCH_REDRAW = """() => {
  window.__redrawn = false;
  new MutationObserver(() => { window.__redrawn = true; })
    .observe(document.querySelector("#list"), {childList: true});
}"""
REDRAWN_OR_OWED = """() => window.__redrawn
  || document.querySelector("#list").getAttribute("aria-busy") === "true"
"""


def test_cart_tap_spans_redraw(stack, world, shop_signed_in):
    """Scenario (client/shopping-pwa: Putting a copy in the cart): A tap that
    spans a redraw. A redraw starts and its reads are held; the owner presses
    a1's 「カゴに入れる」; the reads go on, and the redraw comes due while the
    press is held; the press ends: the copy is in the cart (#295: the redraw
    replaced the pressed button, and WebKit sent no click)."""
    page = shop_signed_in
    _fresh(page)
    a1 = world["a1"]
    expect(_card(page, a1)).to_have_attribute("data-status", "want")
    _sync_idle(page)  # no pass's redraw but the one started below
    box = _cart_button(page, a1).bounding_box()
    assert box
    page.evaluate(WATCH_REDRAW)
    page.evaluate(HOLD_SHOP_COPY)
    try:
        # A redraw with no pointer: 「欲しい」 again, from the keyboard.
        page.locator('#presets button[data-preset="want"]').focus()
        page.keyboard.press("Enter")
        page.wait_for_function("() => window.__held > 0")  # its reads wait
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        assert not page.evaluate("window.__redrawn"), "the redraw was not held"
    finally:
        page.evaluate("() => { window.__release = true; }")
    page.wait_for_function(REDRAWN_OR_OWED)  # the redraw has come due
    page.mouse.up()
    expect(_cart_button(page, a1)).to_have_attribute("aria-pressed", "true")
    _await_status(page, stack, a1, "in cart")


def test_partial_replay(stack, world, shop_signed_in):
    page = shop_signed_in
    context = page.context
    _fresh(page)
    first, second, third = world["a1"], world["a2"], world["b2"]
    patches: dict[int, int] = {}
    blocked = {"on": True}

    def handle(route):
        request = route.request
        if not _is_copy_patch(request):
            route.continue_()
            return
        copy_id = _patched_id(request)
        if copy_id == second and blocked["on"]:
            route.abort()  # the network fails after the first is sent
            return
        patches[copy_id] = patches.get(copy_id, 0) + 1
        route.continue_()

    expect(_card(page, first)).to_be_visible()  # this world, before offline
    context.set_offline(True)
    try:
        for copy_id in (first, second, third):
            _cart_button(page, copy_id).click()
        expect(_pending(page)).to_have_text("3")
        # Routed before the network returns: `online` starts a sync.
        page.route(COPY_ROUTE, handle)
    finally:
        context.set_offline(False)
    try:
        _from_menu(page, "#send")
        _await_status(page, stack, first, "in cart")
        expect(_pending(page)).to_have_text("2")
        assert page.evaluate(READ_OUTBOX) == [second, third]
        assert _status(stack, second) == "want"
        assert _status(stack, third) == "want"
        blocked["on"] = False
        _from_menu(page, "#send")
        _await_status(page, stack, second, "in cart")
        _await_status(page, stack, third, "in cart")
        expect(_pending(page)).to_have_text("0")
        assert patches[first] == 1
    finally:
        page.unroute(COPY_ROUTE, handle)


def test_40001_retried(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    a1 = world["a1"]
    patches = {"faked": 0, "sent": 0}

    def handle(route):
        if not _is_copy_patch(route.request):
            route.continue_()
            return
        if patches["faked"] == 0:
            patches["faked"] += 1
            route.fulfill(
                status=400,
                json={"code": "40001", "message": "could not serialize access"},
            )
            return
        patches["sent"] += 1
        route.continue_()

    page.route(COPY_ROUTE, handle)
    try:
        _cart_button(page, a1).click()
        _await_status(page, stack, a1, "in cart")
        expect(_pending(page)).to_have_text("0")
        assert patches == {"faked": 1, "sent": 1}
        expect(page.locator("#attention li")).to_have_count(0)
    finally:
        page.unroute(COPY_ROUTE, handle)


def test_hung_snapshot_ends_offline(stack, world, shop_signed_in):
    """A snapshot page that never answers ends the pass offline at the 15 s
    request bound and lets go of the sync, so the next pass runs (review I3)."""
    page = shop_signed_in
    _fresh(page)
    held = []

    def handle(route):
        path = unquote(urlparse(route.request.url).path)
        if route.request.method == "GET" and path.endswith("/rest/v1/小売店"):
            held.append(route)  # never answered
            return
        route.continue_()

    page.route(COPY_ROUTE, handle)
    try:
        _from_menu(page, "#send")
        expect(_offline(page)).to_be_visible(timeout=25_000)
    finally:
        page.unroute(COPY_ROUTE, handle)
        for route in held:
            try:
                route.abort()
            except Exception:
                pass  # the page gave up on it already
    _from_menu(page, "#send")
    expect(_offline(page)).to_be_hidden()


# Every API request (REST and auth), not /shop/**: what fails on the phone
# while Tailscale reconnects after a wake (#425). navigator.onLine stays true
# and no `online` event comes, as on iOS.
API_ROUTE = re.compile(r".*/(rest|auth)/v1/.*")

HIDE_PAGE = """() => {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
  document.dispatchEvent(new Event("visibilitychange"));
}"""
SHOW_PAGE = """() => {
  delete document.visibilityState;
  document.dispatchEvent(new Event("visibilitychange"));
}"""
# navigator.onLine, false while this tab's sessionStorage holds test-offline.
FAKE_ONLINE = """Object.defineProperty(Navigator.prototype, "onLine", {
  configurable: true,
  get: () => sessionStorage.getItem("test-offline") === null,
});"""


def _run_until(page, done, most_ms: int, step_ms: int = 250) -> int:
    """Advances the page's installed clock in steps until `done()`; returns the
    clock time it took. Each step lets the page's async work (IndexedDB, the
    route handlers) run in real time before the next."""
    ran = 0
    while not done():
        assert ran < most_ms, f"not done after {ran} ms of page time"
        page.clock.run_for(step_ms)
        ran += step_ms
        page.wait_for_timeout(30)
    return ran


def _run_for(page, ms: int, step_ms: int = 500) -> None:
    """Advances the page's installed clock by `ms` in steps, letting the
    page's async work run between them, so a pass a timer starts can set the
    next timer before the clock passes it."""
    for _ in range(ms // step_ms):
        page.clock.run_for(step_ms)
        page.wait_for_timeout(30)


# sync.js RETRY_DELAYS_MS (offline-retry D2).
RETRY_DELAYS_MS = [2000, 5000, 15000, 30000]


def test_offline_retried_without_a_tap(stack, world, shop_signed_in):
    """A pass that ends offline is retried by itself (offline-retry, #425):
    after a launch whose first requests fail, after a return to the
    foreground whose pass fails, and after a launch that found no network
    (route()'s offline branch). Hidden, nothing is retried; with every
    request failing the retries come after 2, 5, 15 and 30 s, then stop. The
    page's timers run on Playwright's clock, so no test time is spent waiting
    for them."""
    page = shop_signed_in
    a1 = world["a1"]
    # オフライン in the status pill (shop-native-chrome D2); gone, the pill
    # holds no offline state (nothing else is waiting or refused here).
    offline = page.locator('#status-pill[data-state="offline"]')
    _fresh(page)
    expect(_card(page, a1)).to_have_attribute("data-status", "want")
    failing = {"on": True}
    failed = []

    def handle(route):
        if failing["on"]:
            failed.append(route.request.url)
            route.abort()
            return
        route.continue_()

    def probes() -> int:
        return sum("/rpc/transaction_isolation" in url for url in failed)

    def set_a1(status: str) -> None:
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute("UPDATE 個別資料 SET status = %s WHERE id = %s", (status, a1))

    page.clock.install()
    page.route(API_ROUTE, handle)
    try:
        # Launch: the first pass and the first retry (2 s on) fail; the
        # second (5 s after that) reaches the server.
        set_a1("in cart")
        page.reload()
        expect(offline).to_have_text("オフライン")
        _run_until(page, lambda: probes() == 2, 4000)
        failing["on"] = False
        _run_until(page, offline.is_hidden, 8000)
        expect(_card(page, a1)).to_have_attribute("data-status", "in cart")

        # Back to the foreground: the pass fails, and hidden nothing retries.
        failing["on"] = True
        failed.clear()
        set_a1("want")
        page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
        expect(offline).to_be_visible()
        page.evaluate(HIDE_PAGE)
        failed.clear()
        _run_for(page, 60_000)
        assert failed == []
        page.evaluate(SHOW_PAGE)  # its own pass fails too
        _run_until(page, lambda: probes() == 1, 1000)
        failing["on"] = False
        _run_until(page, offline.is_hidden, 4000)
        expect(_card(page, a1)).to_have_attribute("data-status", "want")

        # Every request failing: one pass, a retry after each delay, then
        # nothing for a minute.
        failing["on"] = True
        failed.clear()
        page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
        _run_until(page, lambda: probes() == 1, 1000)
        for n, delay in enumerate(RETRY_DELAYS_MS, start=2):
            took = _run_until(page, lambda n=n: probes() == n, delay + 2000)
            assert took >= delay - 250, (n, took)
        _run_for(page, 60_000)
        assert probes() == 1 + len(RETRY_DELAYS_MS)

        # A launch that found no network: route()'s offline branch. It is
        # reached at once only with navigator.onLine false (an expired token
        # reaches it after supabase-js's 30 s of refresh retries); the retry
        # waits while it reads false, and then runs with no `online` event.
        failing["on"] = False
        page.add_init_script(FAKE_ONLINE)
        page.evaluate("() => sessionStorage.setItem('test-offline', '1')")
        page.reload()
        expect(offline).to_be_visible()
        _run_for(page, 60_000)  # every retry delay, spent waiting
        page.evaluate("() => sessionStorage.removeItem('test-offline')")
        _run_until(page, offline.is_hidden, 4000)
    finally:
        failing["on"] = False
        page.unroute(API_ROUTE, handle)
        page.evaluate("() => sessionStorage.removeItem('test-offline')")


def test_refused_write_attention(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    a1 = world["a1"]
    message = "invalid input value for enum item_status"

    def handle(route):
        if not _is_copy_patch(route.request):
            route.continue_()
            return
        route.fulfill(status=400, json={"code": "22P02", "message": message})

    page.route(COPY_ROUTE, handle)
    try:
        _cart_button(page, a1).click()
        item = page.locator("#attention li", has_text=f"{TITLE}A")
        expect(item).to_contain_text(message)
        for _, _t in _schemes(page):  # the heading and the muted ISBN line
            for text in (
                page.locator("#attention h2"),
                _card(page, a1).locator(".isbn"),
            ):
                got = style(text)
                assert contrast(got["color"], got["surface"]) >= 4.5, got
        page.emulate_media(color_scheme="no-preference")
        expect(_pending(page)).to_have_text("0")
        assert page.evaluate(READ_OUTBOX) == []
        assert _status(stack, a1) == "want"
    finally:
        page.unroute(COPY_ROUTE, handle)


def test_sign_out_keeps_queue(stack, owner, world, shop_signed_in):
    """Signing out keeps the queue. Scenarios (client/triage-page: 新刊 needs
    the network) Signed in again on 新刊, and Launched onto 新刊 while another
    page holds the sync: with the sync lock held by another page, 新刊 loads
    as the app view comes up, not when the pass ends (#415;
    triage-robustness D3)."""
    page = shop_signed_in
    context = page.context
    _fresh(page)
    a1 = world["a1"]
    expect(_card(page, a1)).to_be_visible()  # this world, before offline
    # Signed out from 買い物リスト, a #triage arriving on the sign-in form
    # shows 新刊 once the owner is in (Task 5 review). This comes first,
    # so the test still ends on a finished pass (the shared context's next
    # test must not meet one cut off by the page closing).
    _from_menu(page, "#signout")
    expect(page.locator("#signin")).to_be_visible()
    page.evaluate('() => { location.hash = "#triage"; }')
    _password(page)
    page.fill("#otp input[name=code]", fresh_code(owner))
    page.click("#otp button[type=submit]")
    expect(page.locator("#view-triage")).to_be_visible()
    expect(page.locator("#triage-count")).to_have_text(re.compile(r"^\(\d+\)$"))
    _from_menu(page, '[data-menu="list"]')
    expect(_card(page, a1)).to_be_visible()
    dialogs = []

    def accept(dialog):
        dialogs.append(dialog.type)
        dialog.accept()

    context.set_offline(True)
    try:
        _cart_button(page, a1).click()
        expect(_pending(page)).to_have_text("1")
        # Signed out from 新刊: its list is cleared behind the form.
        _from_menu(page, '[data-menu="triage"]')
        expect(page.locator("#view-triage")).to_be_visible()
        page.once("dialog", accept)
        _from_menu(page, "#signout")
        expect(page.locator("#signin")).to_be_visible()
    finally:
        context.set_offline(False)
    assert dialogs == ["confirm"]
    assert _status(stack, a1) == "want"
    # Signing in again leaves the shared context at aal2 for later tests.
    # Another page holds the sync lock meanwhile, so no pass ends.
    holder = context.new_page()
    try:
        holder.goto(f"{SHOP}manifest.json")
        holder.evaluate(HOLD_SYNC_LOCK)
        _password(page)
        page.fill("#otp input[name=code]", fresh_code(owner))
        page.click("#otp button[type=submit]")
        # Back in the app on 新刊, its list loads again (Task 5 review), with
        # no pass ended. (Until it does, 新刊 shows nothing at all.)
        loaded = re.compile(r"^\(\d+\)$")
        expect(page.locator("#triage-count")).to_have_text(loaded)
        expect(page.locator("#view-triage")).to_be_visible()
        # Launched again onto 新刊: the cached list shows first (D12), so
        # boot shows 新刊 before the app view is up. The precondition: a
        # cached list with a1 on it.
        page.reload()
        expect(_card(page, a1)).to_have_count(1)
        expect(page.locator("#triage-count")).to_have_text(loaded)
        expect(page.locator("#view-triage")).to_be_visible()
        expect(page.locator("#triage-status")).to_be_hidden()
    finally:
        holder.evaluate("() => window.releaseSyncLock?.()")
        holder.close()
    _await_status(page, stack, a1, "in cart")
    expect(_pending(page)).to_have_text("0")


# A live reply: POST /rest/v1/rpc/no_such_function against the local test
# stack (PostgREST in deploy/compose.yaml), captured 2026-12-14 — the shape a
# client ahead of `deploy:migrate`, or a stale schema cache, gets.
FUNCTION_NOT_FOUND = {
    "code": "PGRST202",
    "details": "Searched for the function public.no_such_function without "
    "parameters or with a single unnamed json/jsonb parameter, but no matches "
    "were found in the schema cache.",
    "hint": None,
    "message": "Could not find the function public.no_such_function without "
    "parameters in the schema cache",
}


def test_error_classes(shop_signed_in):
    classes = shop_signed_in.evaluate(
        """async (notFound) => {
          const { classifyError } = await import(new URL("sync.js", location.href));
          const unique = (name) => ({
            code: "23505",
            message: `duplicate key value violates unique constraint "${name}"`,
          });
          return [
            classifyError({ code: "40001", message: "could not serialize" }, 400),
            classifyError(unique("purchase_op_pkey"), 409),
            classifyError(unique("購入_natural_key"), 409),
            classifyError({ code: "PGRST301", message: "JWT expired" }, 401),
            classifyError(new TypeError("Load failed")),
            classifyError({ code: "", message: "Service Unavailable" }, 503),
            classifyError(notFound, 404),
            classifyError({ code: "55000", message: "not buyable" }, 400),
            classifyError({ code: "P0002", message: "no add" }, 400),
            classifyError(unique("candidate_decision_pkey"), 409),
            classifyError(unique("doujinshi_entry_pkey"), 409),
          ];
        }""",
        FUNCTION_NOT_FOUND,
    )
    assert classes == [
        "retry",
        "replayed",
        "attention",
        "auth",
        "stop",
        "stop",
        "stop",
        "attention",
        "attention",
        "replayed",
        "replayed",  # an entry recorded under this op id (doujinshi-entry D4)
    ]


# Writes needing attention, put straight into the device's `attention` store.
INJECT_ATTENTION = """(items) => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const t = open.result.transaction("attention", "readwrite");
    for (const item of items) t.objectStore("attention").put(item);
    t.oncomplete = () => { open.result.close(); resolve(); };
    t.onerror = () => reject(t.error);
  };
})"""


# Sets a copy's status in the device's shop_copy snapshot only, as a recorded
# purchase does before it is sent.
MARK_PURCHASED_LOCALLY = """(id) => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const t = open.result.transaction("snapshot", "readwrite");
    const store = t.objectStore("snapshot");
    const request = store.get("shop_copy");
    request.onsuccess = () => {
      const entry = request.result;
      for (const row of entry.rows) {
        if (row["個別資料_id"] === id) row.status = "purchased";
      }
      store.put(entry, "shop_copy");
    };
    t.oncomplete = () => { open.result.close(); resolve(); };
    t.onerror = () => reject(t.error);
  };
})"""


CLEAR_ATTENTION = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const t = open.result.transaction("attention", "readwrite");
    t.objectStore("attention").clear();
    t.oncomplete = () => { open.result.close(); resolve(); };
    t.onerror = () => reject(t.error);
  };
})"""


def _refused(op_id: str, kind: str, payload: dict) -> dict:
    return {
        "op_id": op_id,
        "kind": kind,
        "payload": payload,
        "created_at": f"2026-12-14T00:00:0{op_id[-1]}.000Z",
        "attempts": 0,
        "last_error": None,
        "reason": {"code": "22P02", "message": "refused"},
        "refused_at": "2026-12-14T00:00:10.000Z",
    }


def _attention_item(page, op_id: str):
    return page.locator(f'#attention li[data-op-id="{op_id}"]')


def test_attention_auto_clears(stack, world, shop_signed_in):
    """A refused status write that took effect another way leaves the list
    after the next refresh; one that didn't stays."""
    page = shop_signed_in
    _fresh(page)
    done, still = (
        "00000000-0000-4000-8000-000000000001",
        "00000000-0000-4000-8000-000000000002",
    )
    page.evaluate(
        INJECT_ATTENTION,
        [
            _refused(
                done,
                "status",
                {"id": world["a1"], "from": "want", "to": "in cart", "label": "a1"},
            ),
            _refused(
                still,
                "status",
                {"id": world["a2"], "from": "want", "to": "in cart", "label": "a2"},
            ),
        ],
    )
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 個別資料 SET status = 'in cart' WHERE id = %s", (world["a1"],)
        )
    _from_menu(page, "#send")
    expect(_attention_item(page, still)).to_have_count(1)
    expect(_attention_item(page, done)).to_have_count(0)


def test_attention_dismiss(stack, world, shop_signed_in):
    """Each item can be dismissed; a purchase only after a confirm. A refused
    purchase shows its receipt, and 「ボードに戻す」 puts it on the board, even
    a copy still shown `purchased` (the refresh after the refusal failed). A
    line that can't go back keeps the item, and the board names it. The
    receipt was queued before discount-plan, with a named discount under a
    program: it shows and comes back under that plan (discount-plan D3, D6)."""
    page = shop_signed_in
    _fresh(page)
    status, purchase, receipt, gone, numbered = (
        "00000000-0000-4000-8000-000000000003",
        "00000000-0000-4000-8000-000000000004",
        "00000000-0000-4000-8000-000000000005",
        "00000000-0000-4000-8000-000000000006",
        "00000000-0000-4000-8000-000000000007",
    )
    with psycopg.connect(stack["dsn"]) as conn:
        (store,) = conn.execute(
            "SELECT id FROM 小売店 WHERE english_name = %s", (STORE,)
        ).fetchone()
        # A program covering no store, so only the receipt can choose it.
        (program,) = conn.execute(
            "INSERT INTO discount_program (name) VALUES (%s) RETURNING id",
            (f"{TITLE} 会員",),
        ).fetchone()
    in_cart, want = world["c"]["in cart"], world["a2"]
    page.evaluate(
        INJECT_ATTENTION,
        [
            _refused(
                status,
                "status",
                {"id": -1, "from": "want", "to": "in cart", "label": "x"},
            ),
            _refused(purchase, "purchase", {"lines": []}),
            {
                **_refused(
                    receipt,
                    "purchase",
                    {
                        "小売店_id": store,
                        "purchased_at": "2026-12-14T03:04:00.000Z",
                        "currency": "jpy",
                        # The ISBN-only line first: put back, it stays
                        # first (D29), above the copies.
                        "lines": [
                            {"isbn": UNTRACKED, "price": 770},
                            {
                                "個別資料_id": in_cart,
                                "price": 660,
                                "discounts": [
                                    {
                                        "amount": 66,
                                        "name": "会員割引",
                                        "program_id": program,
                                    }
                                ],
                            },
                            {"個別資料_id": want, "price": None},
                        ],
                        "total": 1430,
                        "taxes": [],
                        "prices_exclude_tax": False,
                        "tax_free": False,
                    },
                ),
                # Another receipt at this store and time is recorded (#307).
                "reason": {
                    "code": "23505",
                    "message": 'duplicate key value violates unique constraint "購入_natural_key"',
                },
            },
            {
                **_refused(
                    gone,
                    "purchase",
                    {
                        "小売店_id": store,
                        "purchased_at": "2026-12-14T03:05:00.000Z",
                        "lines": [{"個別資料_id": 2_000_000_000, "price_jpy": 500}],
                    },
                ),
                "meta": {"store": STORE, "titles": {"2000000000": "消えた本"}},
            },
            {
                # A numbered receipt refused for the same store, time and
                # number (purchase-transaction-number D8).
                **_refused(
                    numbered,
                    "purchase",
                    {
                        "小売店_id": store,
                        "purchased_at": "2026-12-14T03:06:00.000Z",
                        "currency": "jpy",
                        "lines": [{"isbn": UNTRACKED, "price": 770}],
                        "total": None,
                        "taxes": [],
                        "prices_exclude_tax": False,
                        "tax_free": False,
                        "store_transaction_id": "0123",
                    },
                ),
                "reason": {
                    "code": "23505",
                    "message": 'duplicate key value violates unique constraint "購入_natural_key"',
                },
            },
        ],
    )
    _from_menu(page, "#send")  # a pass redraws the list
    lines = _attention_item(page, receipt).locator(".receipt-line")
    expect(_attention_item(page, receipt).locator(".receipt")).to_contain_text(STORE)
    expect(_attention_item(page, receipt).locator(".receipt p").first).to_contain_text(
        f"割引プラン: {TITLE} 会員"
    )
    expect(lines).to_have_text(
        [f"{UNTRACKED} ¥770", f"{TITLE}C 7 ¥660 割引 −¥66", f"{TITLE}A 2 価格未入力"]
    )
    expect(_attention_item(page, receipt).locator("span").first).to_contain_text(
        "同じ店・同じ日時"
    )
    # With no number, it asks for the receipt's number (purchase-transaction-
    # number D8); one numbered says it may be recorded already.
    expect(_attention_item(page, receipt).locator("span").first).to_contain_text(
        "レシート番号を入力"
    )
    expect(_attention_item(page, numbered).locator("span").first).to_contain_text(
        "記録済みかもしれません"
    )
    expect(_attention_item(page, numbered).locator(".receipt p").first).to_contain_text(
        "No. 0123"
    )
    # The refused purchases are the purchase list's 「要確認」 rows, at its
    # top, and #attention is hidden on that view (D9; spec client/shopping-
    # pwa: A refused purchase is shown in the list).
    _from_menu(page, '[data-menu="purchases"]')
    expect(page.locator("#attention")).to_be_hidden()
    refused_rows = page.locator("#purchase-list > li.refused")
    expect(refused_rows).to_have_count(4)
    expect(refused_rows.locator(".mark")).to_have_text(["要確認"] * 4)
    expect(refused_rows.locator("button.back")).to_have_text(["ボードに戻す"] * 4)
    expect(refused_rows.locator("button.dismiss")).to_have_text(["消去"] * 4)
    kinds = page.locator("#purchase-list > li").evaluate_all(
        "els => els.map(e => e.classList.contains('refused'))"
    )
    assert kinds[:4] == [True] * 4 and True not in kinds[4:], kinds
    _from_menu(page, '[data-menu="list"]')
    expect(page.locator("#attention")).to_be_visible()
    _attention_item(page, status).locator("button.dismiss").click()
    expect(_attention_item(page, status)).to_have_count(0)
    dialogs = []
    page.once("dialog", lambda d: (dialogs.append(d.type), d.dismiss()))
    _attention_item(page, purchase).locator("button.dismiss").click()
    page.wait_for_timeout(300)
    expect(_attention_item(page, purchase)).to_have_count(1)
    page.once("dialog", lambda d: (dialogs.append(d.type), d.accept()))
    _attention_item(page, purchase).locator("button.dismiss").click()
    expect(_attention_item(page, purchase)).to_have_count(0)
    assert dialogs == ["confirm", "confirm"]
    # Dismissed in the attention list, it is gone from the purchase list.
    _from_menu(page, '[data-menu="purchases"]')
    expect(refused_rows).to_have_count(3)
    expect(page.locator(f'#purchase-list li[data-op-id="{purchase}"]')).to_have_count(0)
    _from_menu(page, '[data-menu="list"]')

    page.evaluate(MARK_PURCHASED_LOCALLY, in_cart)  # refusal, then no refresh
    _attention_item(page, receipt).locator("button.back").click()
    expect(_attention_item(page, receipt)).to_have_count(0)
    expect(page.locator("#board")).to_be_visible()
    expect(_price(page, in_cart)).to_have_value("¥660")
    expect(_board_line(page, in_cart).locator("input.discount")).to_have_value("¥66")
    # Back in the receipt's line order (D29): not the shelf's (A 2 before C),
    # nor with C first for having no time in the cart (it was only unmarked).
    assert _board_order(page) == [
        f"isbn:{UNTRACKED}",
        f"copy:{in_cart}",
        f"copy:{want}",
    ]
    expect(page.locator("#board-plan")).to_have_value(str(program))
    # 「新しいプラン…」 then キャンセル puts the restored plan back.
    page.select_option("#board-plan", "new")
    page.click("#cancel-plan")
    expect(page.locator("#board-plan")).to_have_value(str(program))
    expect(_price(page, want)).to_have_value("")
    isbn_line = page.locator(f'#board-lines li[data-isbn="{UNTRACKED}"]')
    expect(isbn_line.locator("input.price")).to_have_value("¥770")
    expect(page.locator("#receipt")).to_have_value("¥1,430")
    expect(page.locator("#board-store option:checked")).to_have_text(STORE)
    _await_status(page, stack, want, "in cart")
    # The refused time comes back, but can't be sent again until changed
    # (#307): the board names the clash, and a second later can be recorded.
    when = page.locator("#board input[name=purchased_at]")
    submit = page.locator("#board button[type=submit]")
    number = page.locator("#board input[name=store_transaction_id]")
    expect(when).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#board-notice")).to_contain_text("同じ店・同じ日時")
    expect(page.locator("#board-notice")).to_contain_text("レシート番号を入力")
    expect(submit).to_be_disabled()
    # A number releases the hold at the same time; blank again, it holds.
    expect(number).to_have_value("")
    number.fill("0124")
    expect(when).to_have_attribute("aria-invalid", "false")
    expect(submit).to_be_enabled()
    number.fill("")
    expect(when).to_have_attribute("aria-invalid", "true")
    when.fill(when.input_value()[:-2] + "01")
    expect(when).to_have_attribute("aria-invalid", "false")
    expect(submit).to_be_enabled()

    page.once("dialog", lambda d: (dialogs.append(d.type), d.accept()))
    _attention_item(page, gone).locator("button.back").click()  # the board is set
    expect(page.locator("#board-notice")).to_contain_text("消えた本 ¥500")
    expect(_attention_item(page, gone)).to_have_count(1)
    assert dialogs == ["confirm", "confirm", "confirm"]

    # The numbered one, from the purchase list's row: back with its number,
    # time and number held together; another number releases both.
    _from_menu(page, '[data-menu="purchases"]')
    page.once("dialog", lambda d: d.accept())
    page.locator(f'#purchase-list li[data-op-id="{numbered}"] button.back').click()
    expect(page.locator("#board")).to_be_visible()
    expect(page.locator("#attention")).to_be_visible()  # off the list's view
    expect(_attention_item(page, numbered)).to_have_count(0)
    expect(number).to_have_value("0123")
    expect(when).to_have_attribute("aria-invalid", "true")
    expect(number).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#board-notice")).to_contain_text("記録済みかもしれません")
    number.fill("0124")
    expect(when).to_have_attribute("aria-invalid", "false")
    expect(number).to_have_attribute("aria-invalid", "false")
    # 「消去」 on the list's row asks first, as #attention's does, and the item
    # leaves both lists.
    _from_menu(page, '[data-menu="purchases"]')
    page.once("dialog", lambda d: (dialogs.append(d.type), d.accept()))
    page.locator(f'#purchase-list li[data-op-id="{gone}"] button.dismiss').click()
    expect(page.locator(f'#purchase-list li[data-op-id="{gone}"]')).to_have_count(0)
    expect(_attention_item(page, gone)).to_have_count(0)
    assert dialogs == ["confirm", "confirm", "confirm", "confirm"]


# The triage kind (unified-app D10, D11, D13) -------------------------------

DECIDE_ROUTE = "**/rest/v1/rpc/decide_candidate"

# Queues a decision on a candidate as 新刊 will, applied locally at once.
ENQUEUE_DECISION = """async ([copyId, decision, label, row]) => {
  const { applyDecision, enqueue } = await import(new URL("sync.js", location.href));
  return enqueue(
    "triage",
    { copy_id: copyId, decision },
    (t, e) => applyDecision(t, e.payload, e),
    { label, row },
  );
}"""

# Runs a pass, or waits for the one running and the one queued after it.
SYNC_NOW = """async () => {
  const { syncNow } = await import(new URL("sync.js", location.href));
  return syncNow();
}"""

# The device's snapshot, for the copies `ids`: shop_copy's status by id, and
# which of them shop_pending_copy holds.
READ_SNAPSHOT = """(ids) => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const store = open.result.transaction("snapshot").objectStore("snapshot");
    const copies = store.get("shop_copy");
    const pending = store.get("shop_pending_copy");
    pending.onerror = () => reject(pending.error);
    pending.onsuccess = () => {
      open.result.close();
      const mine = (entry) => (entry?.rows ?? []).filter((r) => ids.includes(r["個別資料_id"]));
      resolve({
        copy: Object.fromEntries(mine(copies.result).map((r) => [r["個別資料_id"], r.status])),
        pending: mine(pending.result).map((r) => r["個別資料_id"]),
      });
    };
  };
})"""


def _candidate(stack, copy_id: int) -> dict:
    """The copy's discovery_candidates row, as the page would read it."""
    with psycopg.connect(stack["dsn"], row_factory=dict_row) as conn:
        row = conn.execute(
            "SELECT * FROM discovery_candidates WHERE 個別資料_id = %s", (copy_id,)
        ).fetchone()
    assert row is not None, copy_id
    return json.loads(json.dumps(row, default=str))


def _decide(page, stack, copy_id: int, decision: str, volume: str, row=None) -> str:
    row = row or _candidate(stack, copy_id)
    return page.evaluate(
        ENQUEUE_DECISION, [copy_id, decision, f"{TRIAGE_TITLE} {volume}", row]
    )


def test_triage_kind_in_the_queue(stack, world, shop_signed_in):
    """Decisions queue, apply at once, survive a refresh while queued (the
    insert joins the cart toggle's change: D11's hazard), replay, and their
    refusals read as D13 says; a kept decision's item clears when the copy
    reaches it elsewhere, a dismissal's never does."""
    page = shop_signed_in
    context = page.context
    volumes = {"a": "50", "b": "51", "c": "52", "d": "53"}
    clear_candidates(stack)
    try:
        ids = {
            key: add_candidate(stack, volume, _isbn13(f"9784000000{volume}"))
            for key, volume in volumes.items()
            if key != "d"
        }
        a, b, c = ids["a"], ids["b"], ids["c"]
        rows = {key: _candidate(stack, copy_id) for key, copy_id in ids.items()}
        hits = {"n": 0}

        def serialize_failure(route):
            hits["n"] += 1
            route.fulfill(
                status=400,
                json={"code": "40001", "message": "could not serialize access"},
            )

        # 1. Offline: 買いたい for A and 見送り for B; A shows on the want
        # list at once, and goes in the cart.
        context.set_offline(True)
        try:
            _decide(page, stack, a, "want", volumes["a"], rows["a"])
            _decide(page, stack, b, "dismiss", volumes["b"], rows["b"])
            _preset(page, "want")
            # 買いたい: on the want list, with no status line (D9).
            expect(_card(page, a)).to_have_attribute("data-status", "want")
            expect(_card(page, a).locator(".status")).to_have_count(0)
            _cart_button(page, a).click()
            expect(_cart_button(page, a)).to_have_attribute("aria-pressed", "true")
            expect(_pending(page)).to_have_text("3")
            page.route(DECIDE_ROUTE, serialize_failure)
        finally:
            context.set_offline(False)

        # 2. Each send fails with 40001: all three stay queued, and the
        # refresh re-applies them over the server's rows.
        try:
            _from_menu(page, "#send")
            result = page.evaluate(SYNC_NOW)
            assert result["left"] == 3, result
            assert hits["n"] >= 4  # withRetry's three retries
            expect(_pending(page)).to_have_text("3")
            local = page.evaluate(READ_SNAPSHOT, [a, b])
            assert local == {"copy": {str(a): "in cart"}, "pending": []}, local
            expect(_cart_button(page, a)).to_have_attribute("aria-pressed", "true")
            assert _status(stack, a) == "pending"
        finally:
            page.unroute(DECIDE_ROUTE, serialize_failure)

        # 3. Sent: A is want, then in cart; B is gone.
        _from_menu(page, "#send")
        page.evaluate(SYNC_NOW)
        expect(_pending(page)).to_have_text("0")
        assert _status(stack, a) == "in cart"
        with psycopg.connect(stack["dsn"]) as conn:
            assert (
                conn.execute("SELECT 1 FROM 個別資料 WHERE id = %s", (b,)).fetchone()
                is None
            )
        expect(page.locator("#attention li")).to_have_count(0)

        # 4. C was dismissed elsewhere: this device's 見送り needs attention.
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute("SELECT dismiss_discovered(%s)", (c,))
        dismissed = _decide(page, stack, c, "dismiss", volumes["c"], rows["c"])
        _from_menu(page, "#send")
        page.evaluate(SYNC_NOW)
        expect(page.locator("#attention li")).to_have_count(1)
        expect(_attention_item(page, dismissed)).to_contain_text(
            f"{TRIAGE_TITLE} {volumes['c']}: 他で処理済み（見送り済み）"
        )

        # 5. D was set to 調査中 elsewhere: 買いたい needs attention, until D
        # is 買いたい elsewhere too.
        d = add_candidate(stack, volumes["d"], _isbn13(f"9784000000{volumes['d']}"))
        row_d = _candidate(stack, d)
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute("UPDATE 個別資料 SET status = 'research' WHERE id = %s", (d,))
        wanted = _decide(page, stack, d, "want", volumes["d"], row_d)
        _from_menu(page, "#send")
        page.evaluate(SYNC_NOW)
        expect(page.locator("#attention li")).to_have_count(2)
        expect(_attention_item(page, wanted)).to_contain_text(
            f"{TRIAGE_TITLE} {volumes['d']}: 他で処理済み（現在 調査中）"
        )
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute("UPDATE 個別資料 SET status = 'want' WHERE id = %s", (d,))
        _from_menu(page, "#send")
        page.evaluate(SYNC_NOW)
        expect(_attention_item(page, wanted)).to_have_count(0)
        expect(_attention_item(page, dismissed)).to_have_count(1)
    finally:
        clear_candidates(stack)


# 新刊, a view of the app (unified-app D2, D4, D12; moved from
# test_stack.py's triage page, D16). Candidates use 巻次 60 and up, each with
# its own ISBN: clear_candidates keeps the 体現形, whose ISBN is unique.

TRIAGE_OFFLINE = "オフラインです。接続すると読み込みます"


@pytest.fixture
def no_candidates(stack):
    clear_candidates(stack)
    yield
    clear_candidates(stack)


def _open_triage(page) -> None:
    """☰ → 新刊, then wait until the list has loaded."""
    _from_menu(page, '[data-menu="triage"]')
    expect(page.locator("#triage-count")).to_have_text(re.compile(r"^\(\d+\)$"))


def _candidate_card(page, copy_id: int):
    return page.locator(
        f'#triage-list-pane article.candidate[data-copy-id="{copy_id}"]'
    )


def _listed_candidate(stack, page, volume: str, isbn: str) -> tuple[int, Locator]:
    """Adds a candidate, opens 新刊 again, and returns its id and card."""
    copy_id = add_candidate(stack, volume, isbn)
    _open_triage(page)
    card = _candidate_card(page, copy_id)
    expect(card).to_be_visible()
    return copy_id, card


def test_triage_lists_candidates_at_aal2(stack, no_candidates, shop_signed_in):
    """Signed in, 新刊 lists the candidates newest first, each with its
    title, 巻次 and ISBN, in the app's palette, under the credit line."""
    page = shop_signed_in
    older, newer = _isbn13("978400000060"), _isbn13("978400000061")
    old_id = add_candidate(stack, "60", older, "1 hour")
    new_id = add_candidate(stack, "61", newer)
    _open_triage(page)
    expect(page.locator("#triage-empty")).to_be_hidden()
    expect(page.locator("#signin")).to_be_hidden()
    expect(page.locator("#otp")).to_be_hidden()
    expect(page.locator("#credit")).to_be_visible()
    expect(page.locator("#credit")).to_have_text(smoke.CREDIT)
    # Other pending copies may exist: look only at this test's own cards, and
    # check their order within the whole list.
    ids = page.eval_on_selector_all(
        "#view-triage article.candidate",
        "(cards) => cards.map((c) => Number(c.dataset.copyId))",
    )
    assert new_id in ids and old_id in ids
    assert ids.index(new_id) < ids.index(old_id)
    for copy_id, volume, isbn in ((new_id, "61", newer), (old_id, "60", older)):
        card = _candidate_card(page, copy_id)
        expect(card).to_be_visible()
        # The title with its 巻次, as a shop card draws it (triage-layout D4).
        expect(card.locator(".title")).to_have_text(f"{TRIAGE_TITLE} {volume}")
        expect(card.locator('[data-field="巻次"]')).to_have_text(volume)
        expect(card.locator('[data-field="isbn"]')).to_have_text(isbn)
    card = _candidate_card(page, new_id)
    for scheme in SCHEMES:
        page.emulate_media(color_scheme=scheme)
        t = THEME[scheme]
        for locator, key, want in (
            (page.locator("body"), "surface", t["bg"]),  # painted on :root
            (card, "background", t["card"]),
            (card.locator(".title"), "color", t["text"]),
            (card.locator("button[data-action=want]"), "background", PRIMARY),
            (card.locator("button[data-action=want]"), "color", ON_PASTEL),
            *(
                (card.locator(f"button[data-action={a}]"), "background", t["card"])
                for a in ("queued", "research")
            ),
            # 見送り: error-coloured text (triage-layout D4).
            (card.locator("button[data-action=dismiss]"), "color", t["error"]),
        ):
            assert rgb(style(locator)[key]) == rgb(want), (scheme, key, want)
    page.emulate_media(color_scheme="no-preference")


def test_triage_empty_list_says_so(stack, no_candidates, shop_signed_in):
    """The list answers with no rows: other tests (and the worker) may leave
    pending copies in the module's database, so the reply is the fixture."""
    page = shop_signed_in
    page.route(
        lambda url: urlparse(url).path.endswith("/rest/v1/discovery_candidates"),
        lambda route: route.fulfill(
            status=200, content_type="application/json", body="[]"
        ),
    )
    _open_triage(page)
    expect(page.locator("#view-triage article.candidate")).to_have_count(0)
    expect(page.locator("#triage-empty")).to_be_visible()
    expect(page.locator("#triage-empty")).to_have_text("候補はもうありません")
    # Nothing listed, in the split: the detail pane says so too.
    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        _open_triage(page)
        empty = page.locator("#triage-detail .detail-empty")
        expect(empty).to_be_visible()
        expect(empty).to_have_text("候補はもうありません")
        # A load the server refuses says so in the pane (#497); 新刊 shown
        # again, its load held, the pane says 「読み込み中…」 until the answer,
        # not the old error.
        failure = "試験の読み込み失敗"

        def refuse(route):
            route.fulfill(status=400, json={"code": "XX000", "message": failure})

        page.route(CANDIDATES_ROUTE, refuse)
        try:
            _from_menu(page, '[data-menu="triage"]')
            expect(empty).to_have_text(failure)
        finally:
            page.unroute(CANDIDATES_ROUTE, refuse)
        held = []
        page.route(CANDIDATES_ROUTE, held.append)
        try:
            _from_menu(page, '[data-menu="triage"]')
            expect(empty).to_have_text("読み込み中…")
        finally:
            for route in held:
                route.continue_()
            page.unroute(CANDIDATES_ROUTE, held.append)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


def test_triage_menu_entry(stack, no_candidates, shop_signed_in):
    """D16 new test 1 (Opening 新刊 from the menu; Back to shopping from
    the menu): from 会計, 新刊 is listed, marked current, with the menu
    closed, no scan button and no sign-in form; 買い物リスト brings the scan
    button back; a copy discovered meanwhile is listed when 新刊 opens."""
    page = shop_signed_in
    menu, fab = page.locator("#menu"), page.locator("#scan-fab")
    _from_menu(page, '[data-menu="checkout"]')
    expect(page.locator("#view-checkout")).to_be_visible()
    _open_triage(page)
    expect(page.locator("#view-triage")).to_be_visible()
    expect(page.locator("#view-checkout")).to_be_hidden()
    expect(menu.locator('[data-menu="triage"]')).to_have_attribute(
        "aria-current", "page"
    )
    expect(menu.locator('[data-menu="checkout"]')).not_to_have_attribute(
        "aria-current", "page"
    )
    expect(menu).to_be_hidden()
    expect(fab).to_be_hidden()
    expect(page.locator("#signin")).to_be_hidden()
    expect(page.locator("#otp")).to_be_hidden()
    _from_menu(page, '[data-menu="list"]')
    expect(menu).to_be_hidden()
    expect(page.locator("#view-list")).to_be_visible()
    expect(page.locator("#view-triage")).to_be_hidden()
    expect(menu.locator('[data-menu="list"]')).to_have_attribute("aria-current", "page")
    expect(fab).to_be_visible()
    _listed_candidate(stack, page, "62", _isbn13("978400000062"))


# Keeps a readwrite transaction on the images store open, by chaining reads
# on it, until the page goes: WebKit runs one readwrite transaction at a
# time, across stores, so every other write waits behind it.
HOLD_IMAGES_RW = """() => new Promise((held) => {
  const open = indexedDB.open("shop");
  open.onsuccess = () => {
    const store = open.result.transaction("images", "readwrite").objectStore("images");
    const spin = () => { store.get("nothing").onsuccess = spin; };
    spin();
    held();
  };
})"""


def test_triage_reopen_rule(stack, no_candidates, shop_signed_in):
    """D16 new test 2 (Reopening on 新刊; Opening at /shop/#triage): the
    app reopens on the view last shown (the first showPanel("list") at module
    load must not overwrite it before boot reads it), `#triage` opens 新刊
    from a real launch and is cleared, a hash change while running does the
    same, and any other last view reopens on 買い物リスト. Scenario
    (client/shopping-pwa: The app reopens on 新刊 when it was shown last)
    Closed straight after choosing a view: the page goes at once while
    another write holds the device's store, and the choice is kept
    (triage-robustness D4; #453)."""
    page = shop_signed_in
    menu = page.locator("#menu")
    _open_triage(page)
    page.reload()
    expect(page.locator("#view-triage")).to_be_visible()
    expect(page.locator("#view-list")).to_be_hidden()
    expect(menu.locator('[data-menu="triage"]')).to_have_attribute(
        "aria-current", "page"
    )
    # A launch at /shop/#triage (not a same-document hash change).
    _from_menu(page, '[data-menu="list"]')
    page.goto("about:blank")
    page.goto(f"{SHOP}#triage")
    expect(page.locator("#view-triage")).to_be_visible()
    assert page.url == SHOP
    # The hashchange listener, while the app runs.
    _from_menu(page, '[data-menu="list"]')
    expect(page.locator("#view-list")).to_be_visible()
    page.evaluate('() => { location.hash = "#triage"; }')
    expect(page.locator("#view-triage")).to_be_visible()
    assert page.url == SHOP
    # Any other last view reopens on the list, also when chosen while
    # another write holds the store and the page goes at once.
    page.evaluate(HOLD_IMAGES_RW)
    _from_menu(page, '[data-menu="checkout"]')
    page.goto("about:blank")
    page.goto(SHOP)
    expect(page.locator("#view-list")).to_be_visible()
    expect(page.locator("#view-triage")).to_be_hidden()


MOVED = (REPO / "app" / "triage").resolve()
# supabase-js's default session key on the old page (unified-app D6).
OLD_SESSION_KEY = f"sb-{urlparse(API).hostname.split('.')[0]}-auth-token"
STANDALONE = """
Object.defineProperty(Navigator.prototype, "standalone", {
  get: () => true,
  configurable: true,
});
localStorage.setItem("triage.lang", "en");
localStorage.setItem(%s, "{}");
window.readKeys = [];
const getItem = Storage.prototype.getItem;
Storage.prototype.getItem = function (key) {
  window.readKeys.push(key);
  return getItem.call(this, key);
};
""" % json.dumps(OLD_SESSION_KEY)


def test_moved_page(stack, webkit, shop_aal2_context):
    """D16 new test 6 (In a browser tab; From the old Home Screen icon):
    /triage/ in a tab goes to /shop/#triage, which opens 新刊; installed, it
    stays, says where 新刊 went, links nowhere, asks the server nothing, and
    removes the old page's language and session keys without reading them."""

    def serve(route):
        name = urlparse(route.request.url).path.removeprefix("/triage/")
        path = (MOVED / (name or "index.html")).resolve()
        if not path.is_file() or not path.is_relative_to(MOVED):
            route.fulfill(status=404, body="not found")
            return
        route.fulfill(
            body=path.read_bytes(),
            content_type=MIME.get(path.suffix, "application/octet-stream"),
        )

    context = _shop_context(
        webkit, stack, storage_state=shop_aal2_context.storage_state()
    )
    context.route(f"{API}/triage/**", serve)
    try:
        tab = context.new_page()
        seen = []
        tab.on(
            "framenavigated",
            lambda frame: seen.append(frame.url) if frame == tab.main_frame else None,
        )
        tab.goto(f"{API}/triage/", wait_until="commit")
        expect(tab.locator("#view-triage")).to_be_visible()
        assert f"{API}/shop/#triage" in seen
        tab.close()

        installed = context.new_page()
        installed.add_init_script(STANDALONE)
        asked = []
        installed.on("request", lambda r: asked.append(urlparse(r.url).path))
        installed.goto(f"{API}/triage/")
        body = installed.locator("body")
        expect(body).to_contain_text("漫画女神に移りました")
        expect(body).to_contain_text("削除できます")
        installed.wait_for_load_state("load")
        assert installed.url == f"{API}/triage/"
        expect(installed.locator("a")).to_have_count(0)
        assert not [p for p in asked if p.startswith(("/rest", "/auth"))], asked
        assert installed.evaluate("() => window.readKeys") == []
        left = installed.evaluate(
            "(keys) => keys.map((k) => localStorage.getItem(k))",
            ["triage.lang", OLD_SESSION_KEY],
        )
        assert left == [None, None]
        installed.close()
    finally:
        context.close()


def test_triage_amazon_cover(stack, no_candidates, shop_signed_in):
    """A 978 candidate shows Amazon's cover with the tag (the app's mark), a
    placeholder shows an empty box and no tag, and a 979 candidate has no box
    and no request (spec: A stand-in cover from Amazon)."""
    page = shop_signed_in
    covered_isbn = _isbn13("978400000063")
    blank_isbn = _isbn13("978400000064")
    requests_made = []

    def host(route):
        requests_made.append((route.request.url, route.request.headers.get("referer")))
        covered = route.request.url == _amazon_url(covered_isbn)
        route.fulfill(
            body=(FIXTURE_COVER if covered else FIXTURE_PLACEHOLDER).read_bytes(),
            content_type="image/jpeg" if covered else "image/gif",
            headers=COVER_CORS,
        )

    page.route(COVER_ROUTE, host)
    covered = add_candidate(stack, "63", covered_isbn)
    blank = add_candidate(stack, "64", blank_isbn)
    # Its own 著作, so the three don't fold (triage-layout D6).
    none = add_candidate(stack, "65", _isbn13("979100000065"), work=f"{TRIAGE_TITLE}洋")
    _open_triage(page)

    def card(copy_id):
        return _candidate_card(page, copy_id)

    expect(card(covered)).to_be_visible()
    expect(card(covered).locator(".cover-box > img")).to_have_js_property(
        "naturalWidth", 299
    )
    expect_amazon_mark(card(covered))
    expect(card(covered).locator(".amazon-tag img.amazon-mark")).to_have_js_property(
        "src", f"{SHOP}amazon-mark.png"
    )
    # The placeholder: the box stays, the image and the tag are hidden.
    expect(card(blank).locator(".cover-box")).to_have_count(1)
    expect(card(blank).locator(".cover-box > img")).to_be_hidden()
    expect(card(blank).locator(".amazon-tag img.amazon-mark")).to_be_hidden()
    expect(card(none)).to_be_visible()
    expect(card(none).locator(".cover-box")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    urls = {url for url, _ in requests_made}
    assert {_amazon_url(covered_isbn), _amazon_url(blank_isbn)} <= urls
    assert all(not referer for _, referer in requests_made)


def test_triage_english_from_menu(stack, no_candidates, shop_signed_in):
    """English from the app's menu: a listed card's buttons and edition read
    in English (D2: the app's labels). A card has no field labels, and shows
    its edition only when it is not 単行本 (triage-layout D4)."""
    page = shop_signed_in
    bunko = add_candidate(
        stack, "69", _isbn13("978400000069"), work=f"{TRIAGE_TITLE}文庫"
    )
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "INSERT INTO edition_run (表現形_id, edition_type) "
            "SELECT k.表現形_id, '文庫版' FROM 巻 AS k JOIN 体現形 AS t ON t.巻_id = k.id "
            "JOIN 個別資料 AS c ON c.体現形_id = t.id WHERE c.id = %s "
            "ON CONFLICT DO NOTHING",
            (bunko,),
        )
        conn.execute(
            "UPDATE 巻 SET edition_type = '文庫版' WHERE id = (SELECT t.巻_id "
            "FROM 体現形 AS t JOIN 個別資料 AS c ON c.体現形_id = t.id WHERE c.id = %s)",
            (bunko,),
        )
    _, card = _listed_candidate(stack, page, "66", _isbn13("978400000066"))
    bunko_card = _candidate_card(page, bunko)
    expect(card.locator('[data-field="edition_type"]')).to_have_count(0)
    expect(bunko_card.locator('[data-field="edition_type"]')).to_have_text("文庫版")
    expect(page.locator("#view-triage .candidate dt")).to_have_count(0)
    _from_menu(page, '[data-lang="en"]')
    expect(page.locator('#view-triage h2 [data-i18n="menuTriage"]')).to_have_text(
        "Newly published"
    )
    for action, label in (
        ("want", "Want"),
        ("queued", "Later"),
        ("research", "Research"),
        ("dismiss", "Dismiss"),
    ):
        expect(card.locator(f"button[data-action={action}]")).to_have_text(label)
    expect(bunko_card.locator('[data-field="edition_type"]')).to_have_text(
        "Bunko edition"
    )


def test_triage_action_buttons_fit_a_narrow_phone(stack, no_candidates, shop_signed_in):
    """At 390 and 320 px, in Japanese and then English from ☰, no action
    button's label is wider than the button, and each is a 44 px tap area
    (D12: the row wraps whole buttons)."""
    page = shop_signed_in
    _listed_candidate(stack, page, "67", _isbn13("978400000067"))
    measure = """() => [...document.querySelectorAll("#view-triage .candidate .actions button")]
        .map((b) => {
          const r = b.getBoundingClientRect();
          return [b.textContent.trim(), b.scrollWidth > b.clientWidth, r.width, r.height];
        })"""
    try:
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            for lang in ("ja", "en"):
                _from_menu(page, f'[data-lang="{lang}"]')
                buttons = page.evaluate(measure)
                assert buttons, (width, lang)
                for label, overflows, w, h in buttons:
                    assert not overflows, (width, lang, label)
                    assert w >= 44 and h >= 44, (width, lang, label, w, h)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


def test_triage_offline_says_so_and_reloads_on_reconnect(
    stack, world, no_candidates, shop_signed_in
):
    """Offline, the list says so in words, not Safari's "TypeError: Load
    failed", and lists nothing; the network back reloads it without a tap
    (the `online` sync)."""
    page = shop_signed_in
    # In the split, whose detail pane says what the list says (Review Focus
    # 4), not 「候補はもうありません」.
    # With an unlinked 出版社 name in 要確認, the candidate chosen stays the
    # choice through the offline load and after it (review, Important 2).
    with psycopg.connect(stack["dsn"]) as conn:
        variant = _variant(conn, f"{TITLE}分割社")
    _fresh(page)
    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        copy_id, card = _listed_candidate(stack, page, "68", _isbn13("978400000068"))
        name = page.locator(
            f'#triage-list-pane #variants li[data-variant-id="{variant}"]'
        )
        expect(name).to_be_visible()
        card.click()
        _split_chosen(page, copy_id, f"{TRIAGE_TITLE} 68")
        status = page.locator("#triage-status")
        empty = page.locator("#triage-detail .detail-empty")
        context = page.context
        try:
            context.set_offline(True)
            _from_menu(page, '[data-menu="triage"]')
            expect(status).to_have_text(TRIAGE_OFFLINE, timeout=20000)
            expect(status).not_to_contain_text("TypeError")
            expect(page.locator("#view-triage article.candidate")).to_have_count(0)
            expect(empty).to_be_visible()
            expect(empty).to_have_text(TRIAGE_OFFLINE)
            expect(name).not_to_have_attribute("aria-current", "true")
        finally:
            context.set_offline(False)
        expect(_candidate_card(page, copy_id)).to_be_visible()
        expect(status).to_be_hidden()
        expect(empty).to_be_hidden()
        _split_chosen(page, copy_id, f"{TRIAGE_TITLE} 68")
        # A load the server refuses (not offline), the candidate still held:
        # the pane says what the status line says, not 「候補はもうありません」
        # (#497).
        failure = "試験の読み込み失敗"
        page.route(
            CANDIDATES_ROUTE,
            lambda route: route.fulfill(
                status=400, json={"code": "XX000", "message": failure}
            ),
        )
        try:
            _from_menu(page, '[data-menu="triage"]')
            expect(status).to_have_text(failure)
            expect(empty).to_be_visible()
            expect(empty).to_have_text(failure)
        finally:
            page.unroute(CANDIDATES_ROUTE)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


# Decisions from the cards (unified-app D3, D11, D13, D16): a tap queues the
# decision in the outbox, the card leaves at once, and the pass sends it.
# Candidates use 巻次 40–42 (the worker's release: no other test's 巻 lies
# between them) and 70 and up, each with its own ISBN.


def _choose(card, action: str) -> None:
    """Taps one of a candidate card's actions."""
    card.locator(f"button[data-action={action}]").click()


def _gone(stack, copy_id: int) -> bool:
    with psycopg.connect(stack["dsn"]) as conn:
        return (
            conn.execute("SELECT 1 FROM 個別資料 WHERE id = %s", (copy_id,)).fetchone()
            is None
        )


def _await_gone(page, stack, copy_id: int, timeout: float = 15) -> None:
    """Polls the database until the copy is deleted (a dismissal)."""
    deadline = time.monotonic() + timeout
    while not _gone(stack, copy_id):
        assert time.monotonic() < deadline, (copy_id, _device_queues(page))
        page.wait_for_timeout(200)


def _redrawn(page, act) -> None:
    """Runs `act` (which reads the list again) and waits until the list has
    been drawn anew: #triage-count holds a marker until then."""
    page.evaluate("document.querySelector('#triage-count').textContent = 'stale'")
    act()
    expect(page.locator("#triage-count")).to_have_text(re.compile(r"^\(\d+\)$"))


# The queued decisions: [kind, copy id, decision] in the outbox.
READ_DECISIONS = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const request = open.result.transaction("outbox").objectStore("outbox").getAll();
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      open.result.close();
      resolve(request.result.map((e) => [e.kind, e.payload.copy_id, e.payload.decision]));
    };
  };
})"""


# From now on, holds open each transaction that reads 統制語 from the
# device's snapshot (新刊's load reads it after the server and the outbox,
# triage.js readSort), as HOLD_SHOP_COPY does for shop_copy.
HOLD_TERMS = HOLD_SHOP_COPY.replace('key === "shop_copy"', 'key === "統制語"')

# Counts, from now on, each time the card of copy `id` is drawn into 新刊.
WATCH_CARD_DRAWN = """(id) => {
  window.__drawn = 0;
  new MutationObserver((records) => {
    for (const record of records) {
      for (const node of record.addedNodes) {
        if (node.matches?.(`article.candidate[data-copy-id="${id}"]`)
          || node.querySelector?.(`article.candidate[data-copy-id="${id}"]`)) {
          window.__drawn += 1;
        }
      }
    }
  }).observe(document.querySelector("#triage-list"), {childList: true, subtree: true});
}"""

# Notes, from now on, when 新刊's list is redrawn or a redraw is put off
# because a press is in progress (#triage-list aria-busy, D1).
WATCH_TRIAGE_REDRAW = """() => {
  window.__redrawn = false;
  new MutationObserver(() => { window.__redrawn = true; })
    .observe(document.querySelector("#triage-list"), {childList: true});
}"""
TRIAGE_REDRAWN_OR_OWED = """() => window.__redrawn
  || document.querySelector("#triage-list").getAttribute("aria-busy") === "true"
"""
CANDIDATES_ROUTE = re.compile(r".*/rest/v1/discovery_candidates.*")
# The same for the split's detail pane (#triage-detail, ipad-triage-split D5).
WATCH_PANE_REDRAW = """() => {
  window.__paneRedrawn = false;
  new MutationObserver(() => { window.__paneRedrawn = true; })
    .observe(document.querySelector("#triage-detail .detail-body"), {childList: true});
}"""
PANE_REDRAWN_OR_OWED = """() => window.__paneRedrawn
  || document.querySelector("#triage-detail").getAttribute("aria-busy") === "true"
"""
# 要確認 is drawn again on each `shop:queue` and after each sync pass (app.js
# renderQueue): these hold both from now on (the event stopped, the shop-sync
# Web Lock taken, as HOLD_SYNC_LOCK does), then let them go with one redraw,
# so a test can see what a tap did before 要確認 is drawn again.
HOLD_CHECK_REDRAWS = """() => new Promise((held) => {
  window.__holdQueue = (event) => event.stopImmediatePropagation();
  window.addEventListener("shop:queue", window.__holdQueue, true);
  navigator.locks.request("shop-sync", () => {
    held();
    return new Promise((release) => { window.__releaseChecks = release; });
  });
})"""
RELEASE_CHECK_REDRAWS = """() => {
  window.removeEventListener("shop:queue", window.__holdQueue, true);
  window.__releaseChecks();
  document.dispatchEvent(new CustomEvent("shop:queue"));
}"""


def _pane_settled(page) -> None:
    """The split's pane takes presses again: the 350 ms after an action moved
    the choice are over (ipad-triage-split D6). A raw mouse press doesn't
    wait for it as a click does."""
    expect(page.locator("#triage-detail")).not_to_have_attribute(
        "aria-disabled", "true"
    )


def _press_across_reload(page, decide, decided, button) -> None:
    """`decide()` reloads 新刊 by its sync; that reload's request is held,
    `button` is pressed, the reload comes due and redraws (or is owed), then
    the press ends (#453; triage-robustness D1, D2)."""
    held, holding = [], {"on": True}

    def hold(route):
        if holding["on"]:
            held.append(route)
        else:
            route.continue_()

    page.route(CANDIDATES_ROUTE, hold)
    try:
        decide()
        expect(decided).to_have_count(0)
        page.evaluate(WATCH_TRIAGE_REDRAW)
        deadline = time.monotonic() + 15
        while not held:
            assert time.monotonic() < deadline, "the decision asked for no reload"
            page.wait_for_timeout(50)
        button.scroll_into_view_if_needed()
        _pane_settled(page)
        box = button.bounding_box()
        assert box
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        assert not page.evaluate("window.__redrawn"), "the reload was not held"
        holding["on"] = False
        for route in held:
            route.continue_()
        page.wait_for_function(TRIAGE_REDRAWN_OR_OWED)
        page.mouse.up()
    finally:
        holding["on"] = False
        page.unroute(CANDIDATES_ROUTE, hold)


def test_triage_decisions_set_status(stack, no_candidates, shop_signed_in):
    """買いたい, 後で and 見送り (asked first, in the old wording): each card
    leaves at once, and the sync sets want and queued, and deletes the
    dismissed copy while its ISBN stays seen. Scenarios (client/triage-page:
    A candidate can be kept or dismissed) A load already on its way does not
    bring the card back: 「79」 decided while a load is between its read and
    its draw is never drawn again; and A tap that spans a reload: 後で on
    「71」 pressed while 「70」's reload is held, released once that reload
    is due, still counts (#453; triage-robustness D1, D2)."""
    page = shop_signed_in
    isbns = {v: _isbn13(f"9784000000{v}") for v in ("70", "71", "72", "78", "79")}
    # 「70」 and 「79」 in 著作 of their own, so none fold (triage-layout D6).
    ids = {
        v: add_candidate(
            stack,
            v,
            isbn,
            work=TRIAGE_TITLE if v in ("71", "72") else f"{TRIAGE_TITLE}{v}",
        )
        for v, isbn in isbns.items()
    }
    _open_triage(page)
    cards = {v: _candidate_card(page, copy_id) for v, copy_id in ids.items()}
    for card in cards.values():
        expect(card).to_be_visible()
    _sync_idle(page)
    # A load of 新刊 (☰ → 新刊, no sync) held after it read the server and
    # the outbox; 後で on 「79」 meanwhile; then the load goes on.
    page.evaluate(WATCH_CARD_DRAWN, ids["79"])
    page.evaluate(HOLD_TERMS)
    try:
        _from_menu(page, '[data-menu="triage"]')
        page.wait_for_function("() => window.__held > 0")
        _choose(cards["79"], "queued")
    finally:
        page.evaluate("() => { window.__release = true; }")
    _await_status(page, stack, ids["79"], "queued")
    _sync_idle(page)  # the decision's own pass, and its reload, are over
    assert page.evaluate("window.__drawn") == 0, "the decided card was drawn again"
    expect(cards["79"]).to_have_count(0)
    # ☰ → 新刊 with its request held, 後で on 「78」 in one column, then the
    # window widened to the split while the request (and the decision's
    # reload) are still held (#499): the list the decision left counts as
    # drawn, so the pane shows a candidate, not 「読み込み中…」.
    held = []
    page.route(CANDIDATES_ROUTE, held.append)
    try:
        _from_menu(page, '[data-menu="triage"]')
        deadline = time.monotonic() + 15
        while not held:
            assert time.monotonic() < deadline, "新刊 asked for no load"
            page.wait_for_timeout(50)
        _choose(cards["78"], "queued")
        expect(cards["78"]).to_have_count(0)
        page.set_viewport_size(SPLIT_VIEWPORT)
        try:
            expect(
                page.locator("#triage-detail article.candidate-detail")
            ).to_have_count(1)
        finally:
            page.set_viewport_size(SHOP_VIEWPORT)
    finally:
        for route in held:
            route.continue_()
        page.unroute(CANDIDATES_ROUTE, held.append)
    _await_status(page, stack, ids["78"], "queued")
    _sync_idle(page)
    # 「70」's decision reloads 新刊; its request is held, 後で on 「71」 is
    # pressed, the reload comes due, then the press ends.
    _press_across_reload(
        page,
        lambda: _choose(cards["70"], "want"),
        cards["70"],
        cards["71"].locator("button[data-action=queued]"),
    )
    expect(cards["71"]).to_have_count(0)
    # The same at 1180, pressing 後で in the detail pane (spec: A pane tap
    # that spans a reload; design D5): 「86」's decision chooses 「88」, and
    # 後で on 「88」 is held across 「86」's reload. Added once 「71」's pass is
    # over (a write during it can fail to serialize).
    _sync_idle(page)
    split = {
        v: add_candidate(
            stack,
            v,
            _isbn13(f"9784000000{v}"),
            work=f"{TRIAGE_TITLE}{v}",
            release_date=f"2027-05-0{9 - int(v) % 10}",
        )
        for v in ("86", "88")
    }
    detail = page.locator("#triage-detail")
    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        _open_triage(page)
        _candidate_card(page, split["86"]).click()
        expect(detail.locator("article")).to_have_attribute(
            "data-copy-id", str(split["86"])
        )
        _press_across_reload(
            page,
            lambda: detail.locator("button[data-action=want]").click(),
            _candidate_card(page, split["86"]),
            detail.locator(
                f'article[data-copy-id="{split["88"]}"] button[data-action=queued]'
            ),
        )
        expect(_candidate_card(page, split["88"])).to_have_count(0)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)
    expect(cards["71"]).to_have_count(0)
    dialogs = []

    def accept(dialog):
        dialogs.append((dialog.type, dialog.message))
        dialog.accept()

    page.once("dialog", accept)
    _choose(cards["72"], "dismiss")
    expect(cards["72"]).to_have_count(0)
    assert dialogs == [("confirm", f"「{TRIAGE_TITLE}」 72を見送りますか？")]
    _await_status(page, stack, ids["70"], "want")
    _await_status(page, stack, ids["71"], "queued")
    _await_status(page, stack, split["86"], "want")
    _await_status(page, stack, split["88"], "queued")
    _await_gone(page, stack, ids["72"])
    with psycopg.connect(stack["dsn"]) as conn:
        assert conn.execute(
            "SELECT count(*) FROM seen_identifier WHERE identifier = %s",
            (isbns["72"],),
        ).fetchone() == (1,)
    expect(_pending(page)).to_have_text("0")


def test_triage_stale_cards(stack, no_candidates, shop_signed_in):
    """Handled elsewhere reaches 要確認, and the owner's choice beats the
    worker's release (D16 new test 5, D18): 後で on a card set to 買いたい
    elsewhere needs attention, and the shopping list shows 買いたい; 後で on a
    card the worker released overrides the release."""
    page = shop_signed_in
    owned = add_candidate(stack, "40", _isbn13("978400000040"))
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'shelved' WHERE id = %s", (owned,))
    elsewhere = add_candidate(stack, "42", _isbn13("978400000042"))
    released = add_candidate(stack, "41", _isbn13("978400000041"), released=True)
    _open_triage(page)
    cards = {
        copy_id: _candidate_card(page, copy_id) for copy_id in (elsewhere, released)
    }
    for card in cards.values():
        expect(card).to_be_visible()
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'want' WHERE id = %s", (elsewhere,))
        moved = conn.execute(
            "SELECT 個別資料_id, 巻次, status::text FROM release_pending_copies()"
        ).fetchall()
    # The precondition: the worker released 「41」 to want, as 「40」 is owned.
    assert moved == [(released, "41", "want")], moved
    assert _status(stack, released) == "want"
    # Both taps in one task: the first decision's sync reloads the list, and
    # 「41」, no longer pending on the server, would leave it before a second
    # click could land.
    page.evaluate(
        """(ids) => {
          for (const id of ids) {
            document
              .querySelector(`#view-triage article[data-copy-id="${id}"] button[data-action=queued]`)
              .click();
          }
        }""",
        [elsewhere, released],
    )
    for card in cards.values():
        expect(card).to_have_count(0)
    _await_status(page, stack, released, "queued")
    expect(page.locator("#attention li")).to_have_count(1)
    expect(page.locator("#attention li")).to_contain_text(
        f"{TRIAGE_TITLE} 42: 他で処理済み（現在 買いたい）"
    )
    expect(page.locator("#attention li", has_text=f"{TRIAGE_TITLE} 41")).to_have_count(
        0
    )
    assert _status(stack, elsewhere) == "want"
    _from_menu(page, '[data-menu="list"]')
    _preset(page, "want")
    expect(_card(page, elsewhere)).to_have_attribute("data-status", "want")
    expect(_card(page, elsewhere).locator(".status")).to_have_count(0)


def test_triage_refused_dismissal_reaches_attention(
    stack, no_candidates, shop_signed_in
):
    """A failed write keeps the candidate: a dismissal refused for purchase
    records says so in 要確認 (in English too, from ☰), and the copy, still
    pending, is listed again."""
    page = shop_signed_in
    copy_id, card = _listed_candidate(stack, page, "73", _isbn13("978400000073"))
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "INSERT INTO physical_item_details (個別資料_id) VALUES (%s)", (copy_id,)
        )
    try:
        page.once("dialog", lambda dialog: dialog.accept())
        _choose(card, "dismiss")
        item = page.locator("#attention li")
        expect(item).to_have_count(1)
        expect(item).to_contain_text(
            f"{TRIAGE_TITLE} 73: 購入記録があるため見送りできません"
        )
        expect(_candidate_card(page, copy_id)).to_be_visible()
        assert _status(stack, copy_id) == "pending"
        _from_menu(page, '[data-lang="en"]')
        expect(item).to_contain_text(
            f"{TRIAGE_TITLE} 73: Has purchase records; can't dismiss"
        )
    finally:
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute(
                "DELETE FROM physical_item_details WHERE 個別資料_id = %s", (copy_id,)
            )


def test_triage_offline_decision_queued(stack, no_candidates, shop_signed_in):
    """D16 new test 3: offline, decisions queue and the cards leave; the
    shopping list shows the kept copy at once; a queued decision's candidate
    is not listed again while it waits, even after a reload from the server
    (Review Focus 4); once sent, the database has them."""
    page = shop_signed_in
    context = page.context
    later = add_candidate(stack, "74", _isbn13("978400000074"))
    wanted = add_candidate(stack, "75", _isbn13("978400000075"))
    _open_triage(page)
    cards = {copy_id: _candidate_card(page, copy_id) for copy_id in (later, wanted)}
    for card in cards.values():
        expect(card).to_be_visible()

    def serialize_failure(route):
        route.fulfill(
            status=400, json={"code": "40001", "message": "could not serialize access"}
        )

    context.set_offline(True)
    try:
        _choose(cards[later], "queued")
        expect(cards[later]).to_have_count(0)
        _choose(cards[wanted], "want")
        expect(cards[wanted]).to_have_count(0)
        expect(_pending(page)).to_have_text("2")
        _from_menu(page, '[data-menu="list"]')
        _preset(page, "want")
        expect(_card(page, wanted)).to_have_attribute("data-status", "want")
        expect(_card(page, wanted).locator(".status")).to_have_count(0)
        page.route(DECIDE_ROUTE, serialize_failure)
    finally:
        context.set_offline(False)
    try:
        _redrawn(page, lambda: _from_menu(page, '[data-menu="triage"]'))
        for card in cards.values():
            expect(card).to_have_count(0)
        _redrawn(page, lambda: _from_menu(page, "#send"))
        for card in cards.values():
            expect(card).to_have_count(0)
        assert _status(stack, later) == "pending"
        expect(_pending(page)).to_have_text("2")
    finally:
        page.unroute(DECIDE_ROUTE, serialize_failure)
    _from_menu(page, "#send")
    _await_status(page, stack, later, "queued")
    _await_status(page, stack, wanted, "want")
    expect(_pending(page)).to_have_text("0")


def test_triage_replay_is_not_a_conflict(stack, no_candidates, shop_signed_in):
    """D16 new test 4: a decision that reached the server but whose answer was
    lost stays queued; its replay is read as done, not as handled elsewhere."""
    page = shop_signed_in
    copy_id, card = _listed_candidate(stack, page, "76", _isbn13("978400000076"))
    first = {"done": False}

    def lose_answer(route):
        if first["done"]:
            route.fallback()
            return
        first["done"] = True
        route.fetch()
        route.abort()

    page.route(DECIDE_ROUTE, lose_answer)
    _choose(card, "want")
    expect(card).to_have_count(0)
    _await_status(page, stack, copy_id, "want")
    assert first["done"]
    # Moved on since: only the op's own record (step 1) passes the replay; as
    # a fresh decision it would be refused as handled elsewhere (step 7), not
    # recorded as already at the decision (step 5).
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'in cart' WHERE id = %s", (copy_id,))
    expect(_pending(page)).to_have_text("1")
    _from_menu(page, "#send")
    expect(_pending(page)).to_have_text("0")
    expect(page.locator("#attention li")).to_have_count(0)
    assert _status(stack, copy_id) == "in cart"


class _aal1_session:
    """Swaps the page's stored session (auth.storageKey "manga-megami-shop")
    for a password-only (aal1) one, and puts the aal2 one back afterwards: the
    context is shared by later tests."""

    KEY = "manga-megami-shop"

    def __init__(self, page, anon: str):
        self.page = page
        self.anon = anon

    def __enter__(self):
        self.saved = self.page.evaluate("(k) => localStorage.getItem(k)", self.KEY)
        session = owner_mfa.sign_in(API, self.anon, EMAIL, PASSWORD)
        self.page.evaluate(
            "([k, v]) => localStorage.setItem(k, v)", [self.KEY, json.dumps(session)]
        )
        return self

    def __exit__(self, *exc):
        self.page.evaluate(
            "([k, v]) => localStorage.setItem(k, v)", [self.KEY, self.saved]
        )


# 新刊's groups, folds and order (triage-layout Tasks 5 and 6) --------------

YURI_SERIES = f"{TRIAGE_TITLE}百合レーベル"
PLAIN_SERIES = f"{TRIAGE_TITLE}レーベル"


def _candidate_world(stack, stem: str) -> dict:
    """46 candidates (triage-layout plan Task 5), their ISBNs 9784<stem>…:
    試験社 with シリーズ YURI_SERIES (default term 百合, the shop world's; a
    PNG mark) and PLAIN_SERIES, and 試験社二 with none. 長編 1–41 in
    PLAIN_SERIES, released from 2026-11-01 a day apart; 短編 1–2 in
    YURI_SERIES (2027-01-10, 01-17); 単発 in 試験社 with no シリーズ
    (2027-01-20); 他社 1 (2027-01-25) and 2 (no date) in 試験社二. Returns
    their ids by 著作 name, a list in 巻次 order."""
    isbn = iter(_isbn13(f"9784{stem}{n:05d}") for n in range(100))
    ids: dict[str, list[int]] = {}

    def make(name, volume, **kw):
        work = f"{TRIAGE_TITLE}{name}"
        ids.setdefault(name, []).append(
            add_candidate(stack, volume, next(isbn), work=work, **kw)
        )

    first = date(2026, 11, 1)
    for n in range(41):
        make(
            "長編",
            str(n + 1),
            series=PLAIN_SERIES,
            release_date=(first + timedelta(days=n)).isoformat(),
        )
    for n, day in ((1, "2027-01-10"), (2, "2027-01-17")):
        make("短編", str(n), series=YURI_SERIES, release_date=day)
    make("単発", "1", release_date="2027-01-20")
    make("他社", "1", publisher="試験社二", release_date="2027-01-25")
    make("他社", "2", publisher="試験社二")
    with psycopg.connect(stack["dsn"]) as conn:
        (series,) = conn.execute(
            "SELECT id FROM シリーズ WHERE name = %s", (YURI_SERIES,)
        ).fetchone()
        (yuri,) = conn.execute(
            "SELECT u.id FROM 統制語 AS u JOIN vocabulary AS v ON v.id = u.vocabulary_id "
            "WHERE u.label = '百合' AND v.name LIKE %s",
            (f"{TITLE}%",),
        ).fetchone()
        conn.execute(
            "INSERT INTO シリーズ_統制語 (シリーズ_id, 統制語_id) VALUES (%s, %s) "
            "ON CONFLICT DO NOTHING",
            (series, yuri),
        )
        if not conn.execute(
            "SELECT 1 FROM 結合商標 WHERE シリーズ_id = %s", (series,)
        ).fetchone():
            path = f"shop-test/triage-{series}.png"
            _upload(stack, "composite_mark", path, _png(16, 16), "image/png")
            conn.execute(
                "INSERT INTO 結合商標 (シリーズ_id, image_path, image_mime) "
                "VALUES (%s, %s, 'image/png')",
                (series, path),
            )
    return ids


SET_TRIAGE_SORT = """(sort) => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const t = open.result.transaction("prefs", "readwrite");
    t.objectStore("prefs").put(sort, "triageSort");
    t.oncomplete = () => { open.result.close(); resolve(); };
    t.onerror = () => reject(t.error);
  };
})"""

# The group headings of 候補, in order, as their text.
GROUP_HEADINGS = """() => [...document.querySelectorAll("#triage-list section.group > h2")]
  .map((h) => h.textContent.replace(/\\s+/g, " ").trim())"""


def test_triage_groups_and_folds(stack, world, no_candidates, shop_signed_in):
    """Candidates as the shop's cards, grouped by 出版社 › シリーズ and folded
    at 3 or more (spec client/triage-page: Two シリーズ of one 出版社; A short
    run doesn't fold; A candidate looks like the shop's card; A long series
    folds; Deciding inside a fold; The heading says which group; Review Focus
    5). 百合を先に off."""
    page = shop_signed_in
    ids = _candidate_world(stack, "771")
    # 三巻 1–3, in 試験社's no-シリーズ group, released before the rest: a
    # fold that keeps folding with two left (ruling, fix round 1).
    trio = [
        add_candidate(
            stack,
            str(n),
            _isbn13(f"9784771{90 + n:05d}"),
            work=f"{TRIAGE_TITLE}三巻",
            release_date=f"2026-10-0{n}",
        )
        for n in (1, 2, 3)
    ]
    (pending,) = _query(stack, "SELECT count(*) FROM discovery_candidates")
    assert pending >= 49, pending
    page.evaluate(SET_TRIAGE_SORT, {"newest": True, "yuriFirst": False})
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        _open_triage(page)
        # Two シリーズ of one 出版社, its no-シリーズ group last.
        assert page.evaluate(GROUP_HEADINGS) == [
            "試験社二 › レーベルなし",
            f"試験社 › {YURI_SERIES}",
            f"試験社 › {PLAIN_SERIES}",
            "試験社 › レーベルなし",
        ]
        # A short run doesn't fold; a candidate looks like the shop's card.
        short = [_candidate_card(page, copy_id) for copy_id in ids["短編"]]
        for card in short:
            expect(card).to_be_visible()
            expect(card.locator("xpath=ancestor::details")).to_have_count(0)
        card = short[1]  # 01-17, the newer
        expect(card.locator(".imprint span")).to_have_text(["試験社", YURI_SERIES])
        expect(card.locator("img.mark")).to_be_visible()
        assert card.evaluate("(c) => c.lastElementChild.matches('img.mark')")
        expect(card.locator(".edition")).to_have_count(0)
        expect(card.locator("dt")).to_have_count(0)
        expect(card.locator(".release")).to_have_text("2027年1月17日")
        # A long series folds: one closed row, with no card in it yet.
        expect(page.locator("#triage-list details.fold")).to_have_count(2)
        fold = page.locator("#triage-list details.fold", has_text=f"{TRIAGE_TITLE}長編")
        expect(fold).to_have_count(1)
        expect(fold).not_to_have_attribute("open", "")
        expect(fold.locator("summary")).to_contain_text(f"{TRIAGE_TITLE}長編")
        expect(fold.locator(".fold-range")).to_have_text("1–41巻")
        expect(fold.locator(".fold-count")).to_have_text("41冊")
        expect(fold.locator("article.candidate")).to_have_count(0)
        # Deciding inside a fold: the summary and both counts follow.
        count = page.locator("#triage-candidates > .section-head .count")
        expect(count).to_have_text(str(pending))
        fold.locator("summary").click()
        expect(fold.locator("article.candidate")).to_have_count(41)
        last = _candidate_card(page, ids["長編"][40])
        last.locator("button[data-action=want]").click()
        expect(last).to_have_count(0)
        expect(fold.locator(".fold-range")).to_have_text("1–40巻")
        expect(fold.locator(".fold-count")).to_have_text("40冊")
        expect(count).to_have_text(str(pending - 1))
        expect(page.locator("#title-count")).to_have_text(str(pending - 1))
        # The heading says which group: scrolled into the fold, 候補's
        # heading sits under the header and the group's under it.
        _candidate_card(page, ids["長編"][19]).evaluate(
            "(el) => el.scrollIntoView({ block: 'center' })"
        )
        page.wait_for_function(TRIAGE_STUCK, arg=ids["長編"][19])
        tops = page.evaluate(
            """(id) => {
              const box = (el) => el.getBoundingClientRect();
              const card = document.querySelector(`article.candidate[data-copy-id="${id}"]`);
              return {
                header: box(document.querySelector("header")).bottom,
                head: box(document.querySelector("#triage-candidates > .section-head")),
                group: box(card.closest("section.group").querySelector("h2")).top,
                section: box(document.querySelector("#triage-candidates")).top,
              };
            }""",
            ids["長編"][19],
        )
        assert tops["section"] < tops["header"], tops  # scrolled past its top
        assert abs(tops["head"]["top"] - tops["header"]) <= 1, tops
        assert abs(tops["group"] - tops["head"]["bottom"]) <= 1, tops
        # Deciding deep in an open fold: after the sync's redraw the fold is
        # still open and the page hasn't moved (ruling, fix round 1).
        scroll = page.evaluate("() => scrollY")
        assert scroll > 0, scroll
        _mark_list_stale(page)
        deep = _candidate_card(page, ids["長編"][19])
        deep.locator("button[data-action=want]").click()
        expect(deep).to_have_count(0)
        _await_status(page, stack, ids["長編"][19], "want")
        _await_redraw(page)
        expect(fold).to_have_attribute("open", "")
        expect(fold.locator("article.candidate")).to_have_count(39)
        assert abs(page.evaluate("() => scrollY") - scroll) <= 1
        landed = page.evaluate("() => window.__redrawScroll")
        assert landed and all(abs(y - scroll) <= 1 for y in landed), (scroll, landed)
        # A fold stays a fold until 新刊 is shown again, even with two left.
        three = page.locator(
            "#triage-list details.fold", has_text=f"{TRIAGE_TITLE}三巻"
        )
        expect(three.locator(".fold-count")).to_have_text("3冊")
        three.locator("summary").click()
        _mark_list_stale(page)
        first = _candidate_card(page, trio[0])
        first.locator("button[data-action=want]").click()
        expect(first).to_have_count(0)
        _await_status(page, stack, trio[0], "want")
        _await_redraw(page)
        expect(three).to_have_count(1)
        expect(three.locator(".fold-count")).to_have_text("2冊")
        expect(three.locator("article.candidate")).to_have_count(2)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


# 候補's heading under the bar, and the group's under it (sticky settled).
TRIAGE_STUCK = """(id) => {
  const box = (el) => el.getBoundingClientRect();
  const card = document.querySelector(`article.candidate[data-copy-id="${id}"]`);
  const header = box(document.querySelector("header")).bottom;
  const head = box(document.querySelector("#triage-candidates > .section-head"));
  const group = box(card.closest("section.group").querySelector("h2")).top;
  return Math.abs(head.top - header) <= 1 && Math.abs(group - head.bottom) <= 1;
}"""


def _mark_list_stale(page) -> None:
    """Marks 候補's groups, so _await_redraw can see them replaced, and
    records scrollY as each redraw lands (window.__redrawScroll), in the
    observer's microtask: before any later task (a fold's toggle event)
    could fill the page back in, so a redraw that shrinks it shows."""
    page.evaluate(
        """() => {
          const list = document.getElementById("triage-list");
          list.querySelectorAll("section.group").forEach((g) => { g.dataset.stale = "1"; });
          window.__redrawScroll = [];
          window.__redrawObserver?.disconnect();
          window.__redrawObserver = new MutationObserver(() => window.__redrawScroll.push(scrollY));
          window.__redrawObserver.observe(list, { childList: true });
        }"""
    )


def _await_redraw(page) -> None:
    """Waits until 候補 has been drawn anew (a sync's loadCandidates)."""
    page.wait_for_function(
        "() => document.querySelector('#triage-list section.group')"
        " && !document.querySelector('#triage-list [data-stale]')"
    )


def _sort_choose(page, choice: str) -> None:
    """Opens the sort menu (並べ替え) and chooses `choice` (data-sort)."""
    page.locator("#sort-button").click()
    expect(page.locator("#sort-menu")).to_be_visible()
    page.locator(f'#sort-menu button[data-sort="{choice}"]').click()


# 候補's heading row: the h3 and the sort button, each one line, side by side.
HEADING_ROW = """() => {
  const head = document.querySelector("#triage-candidates > .section-head");
  const h3 = head.querySelector("h3");
  const button = document.querySelector("#sort-button");
  const range = document.createRange();
  range.selectNodeContents(h3);
  const lines = new Set([...range.getClientRects()].map((r) => Math.round(r.top)));
  const a = h3.getBoundingClientRect();
  const b = button.getBoundingClientRect();
  return { lines: lines.size, centres: Math.abs((a.top + a.bottom) / 2 - (b.top + b.bottom) / 2),
           buttonFits: button.scrollWidth <= button.clientWidth, buttonHeight: b.height,
           overlap: a.right > b.left + 1 };
}"""


def test_triage_sort_menu(stack, world, no_candidates, shop_signed_in):
    """The sort menu (spec client/triage-page: A yuri シリーズ comes first; One
    出版社 in both passes; The heading keeps one line; Oldest first; Unchecked;
    triage-layout D7): 新しい順 and 百合を先に by default, remembered on the
    device."""
    page = shop_signed_in
    ids = _candidate_world(stack, "772")
    button, menu = page.locator("#sort-button"), page.locator("#sort-menu")
    pressed = {
        k: page.locator(f'#sort-menu button[data-sort="{k}"]')
        for k in ("newest", "oldest", "yuri")
    }
    try:
        _open_triage(page)
        # Defaults: newest first, 百合を先に checked; the 百合 group leads, and
        # 試験社's other groups follow 試験社二's.
        expect(pressed["newest"]).to_have_attribute("aria-pressed", "true")
        expect(pressed["oldest"]).to_have_attribute("aria-pressed", "false")
        expect(pressed["yuri"]).to_have_attribute("aria-pressed", "true")
        assert page.evaluate(GROUP_HEADINGS) == [
            f"試験社 › {YURI_SERIES}",
            "試験社二 › レーベルなし",
            f"試験社 › {PLAIN_SERIES}",
            "試験社 › レーベルなし",
        ]
        # The heading keeps one line, at 320 and 390 px, in both languages.
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            for lang in ("ja", "en"):
                _from_menu(page, f'[data-lang="{lang}"]')
                row = page.evaluate(HEADING_ROW)
                assert row["lines"] == 1, (width, lang, row)
                assert row["centres"] <= 2, (width, lang, row)
                assert row["buttonFits"] and row["buttonHeight"] <= 45, (
                    width,
                    lang,
                    row,
                )
                assert not row["overlap"], (width, lang, row)
        _from_menu(page, '[data-lang="ja"]')
        page.set_viewport_size({"width": 390, "height": 844})
        # Oldest first: the menu closes, focus returns to its button, and
        # 長編's fold opens on 巻次 1; so again after a reload.
        _sort_choose(page, "oldest")
        expect(menu).to_be_hidden()
        expect(button).to_be_focused()
        expect(button).to_have_attribute("aria-expanded", "false")
        fold = page.locator("#triage-list details.fold")
        fold.locator("summary").click()
        first = fold.locator("article.candidate").first
        expect(first).to_have_attribute("data-copy-id", str(ids["長編"][0]))
        page.reload()  # back on 新刊, the view last shown
        expect(page.locator("#triage-count")).to_have_text(re.compile(r"^\(\d+\)$"))
        expect(pressed["oldest"]).to_have_attribute("aria-pressed", "true")
        expect(pressed["newest"]).to_have_attribute("aria-pressed", "false")
        fold.locator("summary").click()
        expect(first).to_have_attribute("data-copy-id", str(ids["長編"][0]))
        # Unchecked: the one-pass order alone, also after a reload.
        _sort_choose(page, "yuri")
        expect(pressed["yuri"]).to_have_attribute("aria-pressed", "false")
        one_pass = [
            f"試験社 › {PLAIN_SERIES}",
            f"試験社 › {YURI_SERIES}",
            "試験社 › レーベルなし",
            "試験社二 › レーベルなし",
        ]
        assert page.evaluate(GROUP_HEADINGS) == one_pass
        page.reload()
        expect(page.locator("#triage-count")).to_have_text(re.compile(r"^\(\d+\)$"))
        expect(pressed["yuri"]).to_have_attribute("aria-pressed", "false")
        assert page.evaluate(GROUP_HEADINGS) == one_pass
        # Escape closes the menu, focus back on its button.
        button.click()
        expect(menu).to_be_visible()
        expect(pressed["newest"]).to_be_focused()
        page.keyboard.press("Escape")
        expect(menu).to_be_hidden()
        expect(button).to_be_focused()
        # A tap outside closes it.
        button.click()
        expect(menu).to_be_visible()
        page.locator("#triage-candidates > .section-head h3").click()
        expect(menu).to_be_hidden()
        # Chosen from the keyboard: ↓ to 新しい順's neighbour and back, Enter.
        button.click()
        expect(pressed["newest"]).to_be_focused()
        page.keyboard.press("ArrowDown")
        expect(pressed["oldest"]).to_be_focused()
        page.keyboard.press("ArrowUp")
        expect(pressed["newest"]).to_be_focused()
        page.keyboard.press("Enter")
        expect(menu).to_be_hidden()
        expect(pressed["newest"]).to_have_attribute("aria-pressed", "true")
        expect(button).to_be_focused()
        # Focus moving out of the menu (as Tab does) closes it.
        button.click()
        expect(menu).to_be_visible()
        page.locator("#triage-list details.fold > summary").first.focus()
        expect(menu).to_be_hidden()
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


# 新刊 split in two at 1100 px (ipad-triage-split) --------------------------

SPLIT_TITLE = f"{TRIAGE_TITLE}分割"
SPLIT_SERIES = f"{TRIAGE_TITLE}分割レーベル"


def _set_edition(stack, copy_id: int, edition: str) -> None:
    """Moves the candidate's 巻 to the edition_type `edition`."""
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "INSERT INTO edition_run (表現形_id, edition_type) "
            "SELECT k.表現形_id, %s FROM 巻 AS k JOIN 体現形 AS t ON t.巻_id = k.id "
            "JOIN 個別資料 AS c ON c.体現形_id = t.id WHERE c.id = %s "
            "ON CONFLICT DO NOTHING",
            (edition, copy_id),
        )
        conn.execute(
            "UPDATE 巻 SET edition_type = %s WHERE id = (SELECT t.巻_id "
            "FROM 体現形 AS t JOIN 個別資料 AS c ON c.体現形_id = t.id WHERE c.id = %s)",
            (edition, copy_id),
        )


# The list pane's drawn rows (a candidate card, a fold's summary, a 要確認
# item): each one's height, its text as drawn, how many lines its title and
# its sub-line (the edition and the date) take, and the sub-line as read
# (the separator after the edition is the stylesheet's).
# A 200 × 300 img.cover put in a card in place of its .cover-box, as a
# stored 書影 is drawn; its drawn size, before the card is put back.
STORED_COVER = """(card) => {
  const img = document.createElement("img");
  img.className = "cover";
  img.width = 200;
  img.height = 300;
  const box = card.querySelector(".cover-box");
  if (box) box.replaceWith(img);
  else card.prepend(img);
  const { width, height } = img.getBoundingClientRect();
  if (box) img.replaceWith(box);
  else img.remove();
  return { width: Math.round(width), height: Math.round(height) };
}"""


SPLIT_ROWS = """() => {
  const lines = (els) => {
    const tops = new Set();
    for (const el of els) {
      const range = document.createRange();
      range.selectNodeContents(el);
      for (const r of range.getClientRects()) if (r.width > 0) tops.add(Math.round(r.top));
    }
    return tops.size;
  };
  const pane = document.querySelector("#triage-list-pane");
  return [...pane.querySelectorAll(
    "article.candidate, details.fold > summary, #variants > li, #kept > li",
  )]
    .filter((row) => row.getClientRects().length > 0)
    .map((row) => ({
      id: row.dataset.copyId ?? null,
      height: row.getBoundingClientRect().height,
      text: row.innerText.replace(/\\s+/g, " ").trim(),
      title: row.matches("article") ? lines(row.querySelectorAll(".title")) : null,
      sub: row.matches("article") ? lines(row.querySelectorAll(".edition, .release")) : null,
      subText: [...row.querySelectorAll(".edition, .release")]
        .filter((el) => el.getClientRects().length > 0)
        .map((el) => {
          const after = getComputedStyle(el, "::after").content;
          return el.textContent + (after.startsWith('"') ? JSON.parse(after) : "");
        })
        .join(""),
    }));
}"""


# A pull begun on the element `selector`, moved down 100 px and not let go
# (as PULL, whose events start on #app); then a touchcancel, which ends it.
PULL_FROM = """([selector, cancel]) => {
  const target = document.querySelector(selector);
  const fire = (type, y, down) => {
    const event = new Event(type, { bubbles: true });
    const touch = { identifier: 1, target, clientX: 100, clientY: y };
    Object.defineProperty(event, "touches", { value: down ? [touch] : [] });
    Object.defineProperty(event, "changedTouches", { value: [touch] });
    target.dispatchEvent(event);
  };
  if (cancel) {
    fire("touchcancel", 120, false);
    return;
  }
  fire("touchstart", 20, true);
  for (let y = 30; y <= 120; y += 10) fire("touchmove", y, true);
}"""


def _split_chosen(page, copy_id: int, title: str) -> None:
    """The candidate `copy_id` is the split's choice (design D3): its row,
    and no other, is marked in the list pane, and the detail pane shows its
    title with its 巻次."""
    marked = page.locator('#triage-list-pane [aria-current="true"]')
    expect(marked).to_have_count(1)
    expect(marked).to_have_attribute("data-copy-id", str(copy_id))
    detail = page.locator("#triage-detail article.candidate-detail")
    expect(detail).to_have_attribute("data-copy-id", str(copy_id))
    expect(detail.locator(".title")).to_have_text(title)


def test_triage_split_layout(stack, no_candidates, shop_signed_in):
    """新刊 in two panes at 1100 px and wider, one column below (spec
    client/triage-page: An iPad held landscape; A row's edition and missing
    date; An iPad held portrait). Five candidates, one 新装版 released
    2027年1月24日 and one 単行本 with no date, and a 著作 with four in one
    シリーズ (a fold). In the split the document itself doesn't scroll
    (design D1), and the NDL credit stays in view under the panes."""
    page = shop_signed_in
    isbn = iter(_isbn13(f"9784773{n:05d}") for n in range(20))
    special = add_candidate(
        stack,
        "1",
        next(isbn),
        work=f"{SPLIT_TITLE}新装",
        series=SPLIT_SERIES,
        release_date="2027-01-24",
    )
    _set_edition(stack, special, "新装版")
    # The 新装版's cover is a real image (the others placeholders), so the
    # pane's cover can be tapped.
    special_isbn = _candidate(stack, special)["isbn"]
    page.route(
        COVER_ROUTE,
        lambda route: route.fulfill(
            body=(
                FIXTURE_COVER
                if route.request.url == _amazon_url(special_isbn)
                else FIXTURE_PLACEHOLDER
            ).read_bytes(),
            content_type="image/jpeg",
            headers=COVER_CORS,
        ),
    )
    undated = add_candidate(stack, "1", next(isbn), work=f"{SPLIT_TITLE}未定")
    singles = [special, undated] + [
        add_candidate(
            stack,
            "1",
            next(isbn),
            work=f"{SPLIT_TITLE}単発{n}",
            release_date=f"2027-02-0{n}",
        )
        for n in (1, 2, 3)
    ]
    # The fold is another 出版社's, released earlier, so it comes after the
    # five cards (candidates.js onePass): [新装, 単発3, 単発2, 単発1, 未定].
    serial = [
        add_candidate(
            stack,
            str(n),
            next(isbn),
            work=f"{SPLIT_TITLE}連載",
            publisher="試験社二",
            series=SPLIT_SERIES,
            release_date=f"2026-12-0{n}",
        )
        for n in (1, 2, 3, 4)
    ]
    pane = page.locator("#triage-detail")
    list_pane = page.locator("#triage-list-pane")
    cards = [
        list_pane.locator(f'article.candidate[data-copy-id="{c}"]') for c in singles
    ]
    list_buttons = list_pane.locator("article.candidate button[data-action]")

    def split_shown(where) -> None:
        expect(pane).to_be_visible()
        # The document doesn't scroll in the split (design D1), and the
        # NDL credit is still drawn, under the panes.
        fits = page.evaluate(
            "() => document.scrollingElement.scrollHeight <= innerHeight"
        )
        assert fits, where
        expect(page.locator("#credit")).to_be_in_viewport()
        expect(list_buttons).to_have_count(
            4 * list_pane.locator("article.candidate").count()
        )
        hidden = list_buttons.evaluate_all(
            "(all) => all.every((b) => b.getClientRects().length === 0)"
        )
        assert hidden, where

    def column_shown(where) -> None:
        expect(pane).to_be_hidden()
        for card in cards:
            for action in ("want", "queued", "research", "dismiss"):
                expect(card.locator(f"button[data-action={action}]")).to_be_visible()

    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        _open_triage(page)
        for card in cards:
            expect(card).to_be_visible()
        expect(list_pane.locator("details.fold")).to_have_count(1)
        split_shown("1180")
        order = list_pane.locator("article.candidate").evaluate_all(
            "(all) => all.map((c) => Number(c.dataset.copyId))"
        )
        assert order == [special, *singles[:1:-1], undated], order
        # Shown with nothing chosen (design D3): the first item is chosen.
        _split_chosen(page, special, f"{SPLIT_TITLE}新装 1")
        rows = page.evaluate(SPLIT_ROWS)
        by_id = {row["id"]: row for row in rows}
        assert by_id[str(special)]["subText"] == "新装版 · 2027年1月24日", rows
        assert by_id[str(undated)]["subText"] == "発売日未定", rows
        expect(cards[1].locator(".edition")).to_have_count(0)
        assert "単行本" not in by_id[str(undated)]["text"], rows
        assert len(rows) == len(singles) + 1, rows  # the cards and the fold
        assert all(row["height"] >= 44 for row in rows), rows
        # A stored 書影 (an img.cover in the card, with no .cover-box;
        # triage.js addImages) takes the thumbnail's box (D2), so its row
        # can't grow when it loads.
        stored = list_pane.locator(
            f'article.candidate[data-copy-id="{undated}"]'
        ).evaluate(STORED_COVER)
        assert stored == {"width": 36, "height": 51}, stored
        # Pull to sync in the split (design D1): only from the list pane,
        # and only at its top; a drag in the detail pane never syncs.
        strip = page.locator("#pull")
        page.evaluate(PULL_FROM, ["#triage-detail", False])
        expect(strip).to_be_hidden()
        page.evaluate(PULL_FROM, ["#triage-detail", True])
        page.evaluate(PULL_FROM, ["#triage-list-pane .section-head", False])
        expect(strip).to_have_text("離して同期")
        page.evaluate(PULL_FROM, ["#triage-list-pane .section-head", True])
        expect(strip).to_be_hidden()
        page.set_viewport_size({"width": 1180, "height": 400})  # the pane scrolls
        split_shown("1180 × 400")
        list_pane.evaluate("(pane) => { pane.scrollTop = 40; }")
        assert list_pane.evaluate("(pane) => pane.scrollTop") > 0
        assert page.evaluate("() => document.scrollingElement.scrollTop") == 0
        page.evaluate(PULL_FROM, ["#triage-list-pane article.candidate", False])
        expect(strip).to_be_hidden()
        page.evaluate(PULL_FROM, ["#triage-list-pane article.candidate", True])
        list_pane.evaluate("(pane) => { pane.scrollTop = 0; }")
        # The width rule, read from the window (design D7): 1099 is one
        # column, 1100 the split.
        page.set_viewport_size({"width": 1099, "height": 820})
        column_shown("1099")
        page.set_viewport_size({"width": 1100, "height": 820})
        split_shown("1100")
        # Portrait: one column of cards with their actions, as on main.
        page.set_viewport_size({"width": 1024, "height": 768})
        column_shown("1024")
        wide = page.evaluate(COLUMN_WIDTH, "#triage-list")
        assert 0 < wide["width"] <= wide["cap"], wide
        # English and dark at 1180: each row's title and sub-line on one
        # line (client/app-design: A label stays on one line), and 候補's
        # heading row too.
        page.set_viewport_size(SPLIT_VIEWPORT)
        _from_menu(page, '[data-lang="en"]')
        for scheme, chosen in (("dark", "#1f3440"), ("light", "#e3f5fd")):
            page.emulate_media(color_scheme=scheme)
            split_shown(scheme)
            rows = page.evaluate(SPLIT_ROWS)
            by_id = {row["id"]: row for row in rows}
            assert by_id[str(special)]["subText"] == "New edition · Jan 24, 2027", rows
            assert by_id[str(undated)]["subText"] == "No date", rows
            for row in rows:
                if row["id"] is not None:
                    assert row["title"] == 1 and row["sub"] == 1, (scheme, row)
                assert row["height"] >= 44, (scheme, row)
            heading = page.evaluate(HEADING_ROW)
            assert heading["lines"] == 1 and not heading["overlap"], (scheme, heading)
            assert heading["buttonFits"], (scheme, heading)
            # The chosen row is tinted (design D2).
            marked = list_pane.locator('[aria-current="true"]')
            assert rgb(style(marked)["background"]) == rgb(chosen), scheme
            # The language switched with an item in the pane (Review Focus
            # 5): its labels and its date follow.
            expect(pane.locator(".bar button")).to_have_text(
                ["Want", "Later", "Research", "Dismiss"]
            )
            expect(pane.locator(".release")).to_have_text(
                re.compile(r"^\s*Release date\s+Jan 24, 2027\s*$")
            )
            expect(pane.locator(".hint")).to_have_text(
                "Deciding moves to the next candidate."
            )
        page.emulate_media(color_scheme="no-preference")
        _from_menu(page, '[data-lang="ja"]')
        # A tap shows a candidate (design D4): first the undated one, then
        # the 新装版.
        cards[1].click()
        _split_chosen(page, undated, f"{SPLIT_TITLE}未定 1")
        expect(pane.locator(".release")).to_have_text(re.compile(r"^\s*発売日未定\s*$"))
        cards[0].click()
        _split_chosen(page, special, f"{SPLIT_TITLE}新装 1")
        detail = pane.locator("article.candidate-detail")
        expect(detail.locator(".edition")).to_have_text("新装版")
        expect(detail.locator(".release")).to_have_text(
            re.compile(r"^\s*発売日\s+2027年1月24日\s*$")
        )
        expect(detail.locator(".imprint")).to_have_text(
            re.compile(rf"^\s*試験社\s+{SPLIT_SERIES}\s*$")
        )
        expect(detail.locator(".isbn")).to_have_text(_candidate(stack, special)["isbn"])
        expect(detail.locator(".hint")).to_have_text("判断すると次の候補が選ばれます。")
        expect(detail.locator(".bar button")).to_have_text(
            ["買いたい", "後で", "調べる", "見送り"]
        )
        assert detail.locator(".bar button").evaluate_all(
            "(all) => all.map((b) => b.dataset.action)"
        ) == ["want", "queued", "research", "dismiss"]
        expect(detail.locator(".bar button.primary")).to_have_attribute(
            "data-action", "want"
        )
        # The pane's cover shows full size when tapped (client/shopping-pwa:
        # Tapping either image SHALL show it full size).
        detail.locator(".cover-box > img").click()
        expect(page.locator("#full")).to_be_visible()
        page.locator("#full").click()
        expect(page.locator("#full")).to_be_hidden()
        # A folded work chosen by a tap: it opens, and its first card (the
        # newest, 4) is chosen.
        fold = list_pane.locator("details.fold")
        fold.locator("summary").click()
        expect(fold).to_have_attribute("open", "")
        expect(fold.locator("article.candidate")).to_have_count(4)
        _split_chosen(page, serial[3], f"{SPLIT_TITLE}連載 4")
        # Turned while a candidate is chosen: the fifth, at 1366 × 1024; in
        # one column its card is in view, and back in the split it is the
        # choice again.
        page.set_viewport_size({"width": 1366, "height": 1024})
        cards[1].click()
        _split_chosen(page, undated, f"{SPLIT_TITLE}未定 1")
        page.set_viewport_size({"width": 1024, "height": 768})
        column_shown("1024, turned")
        expect(cards[1]).to_be_in_viewport(ratio=1)
        page.set_viewport_size({"width": 1366, "height": 1024})
        expect(pane).to_be_visible()
        _split_chosen(page, undated, f"{SPLIT_TITLE}未定 1")
        # A sync keeps the choice and the place (design D3): the list pane
        # scrolled, a candidate listed above the chosen one, then 同期.
        page.set_viewport_size({"width": 1180, "height": 400})
        cards[1].evaluate("(row) => row.scrollIntoView({ block: 'center' })")
        assert list_pane.evaluate("(pane) => pane.scrollTop") > 0
        # The row's place within the list pane: 同期's strip (#pull) moves
        # both panes while it shows.
        top = (
            "(row) => row.getBoundingClientRect().top"
            " - row.closest('#triage-list-pane').getBoundingClientRect().top"
        )
        before = cards[1].evaluate(top)
        newer = add_candidate(
            stack, "1", next(isbn), work=f"{SPLIT_TITLE}新着", release_date="2027-02-10"
        )
        # An unlinked 出版社 name too, so 要確認 grows above the list (#498).
        with psycopg.connect(stack["dsn"]) as conn:
            check_name = _variant(conn, f"{TITLE}分割要確認")
        _redrawn(page, lambda: _from_menu(page, "#send"))
        expect(
            list_pane.locator(f'article.candidate[data-copy-id="{newer}"]')
        ).to_have_count(1)
        expect(
            list_pane.locator(f'#variants li[data-variant-id="{check_name}"]')
        ).to_be_attached()
        _split_chosen(page, undated, f"{SPLIT_TITLE}未定 1")
        after = cards[1].evaluate(top)
        assert abs(after - before) <= 2, (before, after)
        # Still there once the covers have loaded (a placeholder's box
        # empties): a row's height doesn't depend on its cover.
        page.wait_for_timeout(1000)
        assert abs(cards[1].evaluate(top) - before) <= 2, before
    finally:
        page.emulate_media(color_scheme="no-preference")
        _from_menu(page, '[data-lang="ja"]')
        page.set_viewport_size(SHOP_VIEWPORT)
        # The cleanup's own failure must not hide the test's.
        try:
            with psycopg.connect(stack["dsn"]) as conn:
                conn.execute(
                    "DELETE FROM publisher_variant WHERE name = %s",
                    (f"{TITLE}分割要確認",),
                )
        except psycopg.Error as error:
            warnings.warn(f"the 要確認 name was not deleted: {error}", stacklevel=1)


def _reopened(page) -> None:
    """Reloads the app, which reopens on 新刊 (shop.view), and waits until
    the list has loaded."""
    page.reload()
    expect(page.locator("#view-triage")).to_be_visible()
    expect(page.locator("#triage-count")).to_have_text(re.compile(r"^\(\d+\)$"))


def test_triage_split_choice(stack, no_candidates, shop_signed_in):
    """Deciding from the pane chooses the next item, and the choice survives
    a reload (spec client/triage-page: Deciding from the pane; 見送り asks
    first in the pane; The next one is chosen; The next item is a closed fold;
    Inside an open fold; The last one decided; Touch alone; Chosen again after
    a relaunch; Decided elsewhere meanwhile; design D3, D4). The world: cards
    A, B and C, then a fold of 巻次 1–4, then a fold of 巻次 7–9, then D last.
    The taps first; then the keys (_split_keys)."""
    page = shop_signed_in
    isbn = iter(_isbn13(f"9784774{n:05d}") for n in range(20))
    cards = {
        name: add_candidate(
            stack,
            "1",
            next(isbn),
            work=f"{SPLIT_TITLE}選択{name}",
            release_date=f"2027-03-0{3 - n}",
        )
        for n, name in enumerate("ABC")
    }
    # 試験社二's シリーズ group comes before its no-シリーズ group (D5), and
    # in each fold the newest is first: 巻次 1, and 巻次 7.
    first_fold = {
        n: add_candidate(
            stack,
            str(n),
            next(isbn),
            work=f"{SPLIT_TITLE}選択連載",
            publisher="試験社二",
            series=SPLIT_SERIES,
            release_date=f"2027-01-0{5 - n}",
        )
        for n in (1, 2, 3, 4)
    }
    second_fold = {
        n: add_candidate(
            stack,
            str(n),
            next(isbn),
            work=f"{SPLIT_TITLE}選択続刊",
            publisher="試験社二",
            release_date=f"2026-12-{20 - n:02d}",
        )
        for n in (7, 8, 9)
    }
    last = add_candidate(
        stack,
        "1",
        next(isbn),
        work=f"{SPLIT_TITLE}選択D",
        publisher="試験社二",
        release_date="2026-11-01",
    )
    list_pane = page.locator("#triage-list-pane")
    detail = page.locator("#triage-detail")
    statuses = {}

    def row(copy_id):
        return list_pane.locator(f'article.candidate[data-copy-id="{copy_id}"]')

    def tap(action, copy_id, status):
        detail.locator(f"button[data-action={action}]").click()
        expect(row(copy_id)).to_have_count(0)
        statuses[copy_id] = status

    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        _open_triage(page)
        _split_chosen(page, cards["A"], f"{SPLIT_TITLE}選択A 1")
        tap("want", cards["A"], "want")
        _split_chosen(page, cards["B"], f"{SPLIT_TITLE}選択B 1")
        # 見送り, the question cancelled: B is still listed and chosen, and
        # nothing is queued for it.
        dialogs = []

        def cancel(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        page.once("dialog", cancel)
        detail.locator("button[data-action=dismiss]").click()
        assert dialogs == [f"「{SPLIT_TITLE}選択B」 1を見送りますか？"]
        expect(row(cards["B"])).to_be_visible()
        _split_chosen(page, cards["B"], f"{SPLIT_TITLE}選択B 1")
        expect(detail.locator("button[data-action=dismiss]")).to_be_enabled()
        assert [d for d in page.evaluate(READ_DECISIONS) if d[1] == cards["B"]] == []
        tap("queued", cards["B"], "queued")
        _split_chosen(page, cards["C"], f"{SPLIT_TITLE}選択C 1")
        # The next item is the closed fold: it opens to its first candidate.
        tap("want", cards["C"], "want")
        folds = list_pane.locator("details.fold")
        expect(folds.nth(0)).to_have_attribute("open", "")
        _split_chosen(page, first_fold[1], f"{SPLIT_TITLE}選択連載 1")
        # Inside an open fold, the next candidate in it.
        folds.nth(1).locator("summary").click()
        row(second_fold[7]).click()
        _split_chosen(page, second_fold[7], f"{SPLIT_TITLE}選択続刊 7")
        tap("queued", second_fold[7], "queued")
        _split_chosen(page, second_fold[8], f"{SPLIT_TITLE}選択続刊 8")
        # The last one decided: the item before it.
        row(last).click()
        _split_chosen(page, last, f"{SPLIT_TITLE}選択D 1")
        tap("queued", last, "queued")
        _split_chosen(page, second_fold[9], f"{SPLIT_TITLE}選択続刊 9")
        # Touch alone: chosen by a tap, 調べる tapped.
        row(first_fold[2]).click()
        _split_chosen(page, first_fold[2], f"{SPLIT_TITLE}選択連載 2")
        tap("research", first_fold[2], "research")
        _split_chosen(page, first_fold[3], f"{SPLIT_TITLE}選択連載 3")
        _from_menu(page, "#send")
        for copy_id, status in statuses.items():
            _await_status(page, stack, copy_id, status)
        _sync_idle(page)
        # 巻次 3, chosen inside its fold, is chosen again after a reload, its
        # fold opened (folds start closed when 新刊 is shown).
        _reopened(page)
        expect(folds.nth(0)).to_have_attribute("open", "")
        expect(row(first_fold[3])).to_be_visible()
        _split_chosen(page, first_fold[3], f"{SPLIT_TITLE}選択連載 3")
        # 巻次 8 and 9, two left, are cards after the reload. 8, chosen, then
        # set to want on another device: after a reload the item now at its
        # place, 9, is chosen; and chosen again after another.
        row(second_fold[8]).click()
        _split_chosen(page, second_fold[8], f"{SPLIT_TITLE}選択続刊 8")
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute(
                "UPDATE 個別資料 SET status = 'want' WHERE id = %s", (second_fold[8],)
            )
        _reopened(page)
        expect(row(second_fold[8])).to_have_count(0)
        _split_chosen(page, second_fold[9], f"{SPLIT_TITLE}選択続刊 9")
        _reopened(page)
        _split_chosen(page, second_fold[9], f"{SPLIT_TITLE}選択続刊 9")
        _split_keys(page, stack, isbn)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


def _split_keys(page, stack, isbn) -> None:
    """The keyboard in the split (spec client/triage-page: ↓ moves the
    choice; A key decides; A held key decides once; design D6; Review Focus
    1 and 2), on a fresh A, B and C, then a closed fold of 巻次 1–3, in a
    group of their own that sorts first (the newest dates)."""
    keyed = {
        name: add_candidate(
            stack,
            "1",
            next(isbn),
            work=f"{SPLIT_TITLE}鍵{name}",
            publisher="試験社三",
            release_date=f"2027-06-0{3 - n}",
        )
        for n, name in enumerate("ABC")
    }
    fold = {
        n: add_candidate(
            stack,
            str(n),
            next(isbn),
            work=f"{SPLIT_TITLE}鍵連載",
            publisher="試験社三",
            release_date=f"2027-05-0{4 - n}",
        )
        for n in (1, 2, 3)
    }
    list_pane = page.locator("#triage-list-pane")

    def row(copy_id):
        return list_pane.locator(f'article.candidate[data-copy-id="{copy_id}"]')

    _reopened(page)
    row(keyed["A"]).click()
    _split_chosen(page, keyed["A"], f"{SPLIT_TITLE}鍵A 1")
    # ↓ twice and ↑ once: B.
    for key in ("ArrowDown", "ArrowDown", "ArrowUp"):
        page.keyboard.press(key)
    _split_chosen(page, keyed["B"], f"{SPLIT_TITLE}鍵B 1")
    # vi's J and K move it the same way: J to C, K back to B.
    page.keyboard.press("j")
    _split_chosen(page, keyed["C"], f"{SPLIT_TITLE}鍵C 1")
    page.keyboard.press("k")
    _split_chosen(page, keyed["B"], f"{SPLIT_TITLE}鍵B 1")
    # L (後で): B leaves, and C is chosen.
    page.keyboard.press("l")
    expect(row(keyed["B"])).to_have_count(0)
    _split_chosen(page, keyed["C"], f"{SPLIT_TITLE}鍵C 1")
    # L held on A: A leaves and C is chosen; the key's repeat (Playwright's
    # second down sends repeat: true) decides nothing more. C is still
    # listed, and ↓ then opens the fold onto its first card (a C decided
    # would have chosen it already, and ↓ would go to 巻次 2).
    row(keyed["A"]).click()
    _split_chosen(page, keyed["A"], f"{SPLIT_TITLE}鍵A 1")
    page.keyboard.down("l")
    expect(row(keyed["A"])).to_have_count(0)
    _split_chosen(page, keyed["C"], f"{SPLIT_TITLE}鍵C 1")
    page.keyboard.down("l")
    page.keyboard.up("l")
    expect(row(keyed["C"])).to_be_visible()
    folds = list_pane.locator("details.fold")
    expect(folds.first).not_to_have_attribute("open", "")
    page.keyboard.press("ArrowDown")
    expect(folds.first).to_have_attribute("open", "")
    _split_chosen(page, fold[1], f"{SPLIT_TITLE}鍵連載 1")
    expect(row(keyed["C"])).to_be_visible()
    # ⌘L and ⌃D are Safari's and iPadOS's (Review Focus 1): nothing.
    page.keyboard.press("Meta+l")
    page.keyboard.press("Control+d")
    # A key that belongs to an IME's composition (Japanese input): nothing.
    page.evaluate(
        """() => document.body.dispatchEvent(new KeyboardEvent("keydown",
          { code: "KeyL", key: "Process", keyCode: 229, isComposing: true,
            bubbles: true }))"""
    )
    # ☰ open, then 並べ替え open (Review Focus 2): ↓ and W do nothing.
    page.locator("#menu-button").click()
    expect(page.locator("#menu")).to_be_visible()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("w")
    page.locator("#menu-button").click()
    expect(page.locator("#menu")).to_be_hidden()
    page.locator("#sort-button").click()
    expect(page.locator("#sort-menu")).to_be_visible()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("w")
    page.keyboard.press("Escape")
    expect(page.locator("#sort-menu")).to_be_hidden()
    _split_chosen(page, fold[1], f"{SPLIT_TITLE}鍵連載 1")
    # At 1024 px, one column: no row is marked current, as on main (for
    # VoiceOver), and W does nothing.
    page.set_viewport_size(SHOP_VIEWPORT)
    expect(list_pane.locator('[aria-current="true"]')).to_have_count(0)
    page.keyboard.press("w")
    page.set_viewport_size(SPLIT_VIEWPORT)
    _split_chosen(page, fold[1], f"{SPLIT_TITLE}鍵連載 1")
    expect(row(keyed["C"])).to_be_visible()
    # A decision is sent at once (online), so the server tells what was
    # decided: A and B, and not C or 巻次 1.
    _from_menu(page, "#send")
    for copy_id in (keyed["A"], keyed["B"]):
        _await_status(page, stack, copy_id, "queued")
    _sync_idle(page)
    assert _status(stack, keyed["C"]) == "pending"
    assert _status(stack, fold[1]) == "pending"
    # A bouncing key and a fast double tap (design D6): a press within
    # 350 ms of an action moving the choice does nothing, and one after it
    # acts. The page's clock is Playwright's, paused ahead of the page's own
    # time (as test_undo_bar does), so only run_for moves it.
    detail = page.locator("#triage-detail")
    page.clock.install()
    _reopened(page)
    _split_chosen(page, fold[1], f"{SPLIT_TITLE}鍵連載 1")
    page.clock.pause_at((page.evaluate("Date.now()") + 5_000) / 1000)
    # L down, up, down, with no repeat: 巻次 1 only.
    page.keyboard.down("l")
    page.keyboard.up("l")
    expect(row(fold[1])).to_have_count(0)
    _split_chosen(page, fold[2], f"{SPLIT_TITLE}鍵連載 2")
    page.clock.run_for(30)
    page.keyboard.down("l")
    page.keyboard.up("l")
    # After the window, the pane's 調べる decides 巻次 2; a second tap 50 ms
    # later, on 巻次 3's 調べる, does nothing. The pane is aria-disabled
    # meanwhile, which Playwright's click would wait out: force taps anyway.
    page.clock.run_for(400)
    detail.locator("button[data-action=research]").click()
    expect(row(fold[2])).to_have_count(0)
    page.clock.run_for(50)
    _split_chosen(page, fold[3], f"{SPLIT_TITLE}鍵連載 3")
    expect(detail).to_have_attribute("aria-disabled", "true")
    detail.locator("button[data-action=research]").click(force=True)
    page.clock.run_for(50)
    _split_chosen(page, fold[3], f"{SPLIT_TITLE}鍵連載 3")
    # After the window, W decides 巻次 3.
    page.clock.run_for(400)
    expect(detail).not_to_have_attribute("aria-disabled", "true")
    page.keyboard.press("w")
    expect(row(fold[3])).to_have_count(0)
    page.clock.resume()
    _from_menu(page, "#send")
    for copy_id, status in (
        (fold[1], "queued"),
        (fold[2], "research"),
        (fold[3], "want"),
    ):
        _await_status(page, stack, copy_id, status)
    _sync_idle(page)
    assert _status(stack, keyed["C"]) == "pending"


def test_triage_list_cleared_when_session_drops(stack, no_candidates, shop_signed_in):
    """#93 and #91: a decision sent once the session is below aal2 leaves 新刊
    for the code prompt, with the cards out of the DOM; the decision waits on
    the device, unsent."""
    page = shop_signed_in
    # In the split, so the detail pane shows the candidate when the session
    # drops: it must empty with the list (Review Focus 3).
    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        copy_id, _ = _listed_candidate(stack, page, "77", _isbn13("978400000077"))
        detail = page.locator("#triage-detail")
        expect(detail.locator("article.candidate-detail")).to_have_attribute(
            "data-copy-id", str(copy_id)
        )
        with _aal1_session(page, stack["keys"]["ANON_KEY"]):
            # No route: the pass's own aal2 probe is refused at aal1, and that
            # refusal is what leads to #otp. In the split the decision is the
            # pane's.
            detail.locator("button[data-action=want]").click()
            expect(page.locator("#otp")).to_be_visible()
            assert page.locator("#triage-list").inner_html().strip() == ""
            assert page.locator("article.candidate").count() == 0
            expect(detail.locator("article")).to_have_count(0)
            expect(detail.locator("button")).to_have_count(0)
            assert _status(stack, copy_id) == "pending"
            assert page.evaluate(READ_DECISIONS) == [["triage", copy_id, "want"]]
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


# The purchase list (shop-purchase-list D3, D6, D7) ------------------------

BAG = "レジ袋（小）"


def _record(conn, at, lines: list, **options) -> int:
    """One 購入 at the test store, through record_purchase, as the app sends
    it; `options` are its other named arguments."""
    (store,) = conn.execute(
        "SELECT id FROM 小売店 WHERE english_name = %s", (STORE,)
    ).fetchone()
    names = ", ".join(f"{name} => %({name})s" for name in options)
    (purchase,) = conn.execute(
        "SELECT record_purchase(op_id => gen_random_uuid(), 小売店_id => %(store)s, "
        "purchased_at => %(at)s, currency => 'jpy', lines => %(lines)s"
        + (f", {names}" if names else "")
        + ")",
        {"store": store, "at": at, "lines": json.dumps(lines), **options},
    ).fetchone()
    return purchase


def _assert_two_lines(summary, where) -> None:
    """A purchase row's summary (Gate 4 item 1): the date and the total on one
    line, and the tax, discounts and status present on one line below it;
    each summary line is one line high and nothing in it overflows (review
    M6), and the status is shown whole."""
    boxes = summary.evaluate(
        """(s) => Object.fromEntries(
          [".when", ".total", ".tax", ".discounts", ".status"]
            .map((sel) => [sel, s.querySelector(sel)])
            .filter(([, el]) => el)
            .map(([sel, el]) => {
              const r = el.getBoundingClientRect();
              return [sel, [r.top, r.bottom]];
            }))"""
    )
    first = [boxes.pop(".when"), boxes.pop(".total")]
    second = list(boxes.values())

    def same_line(a, b):
        return a[0] < b[1] and b[0] < a[1]

    assert same_line(*first), (where, first)
    if second:
        assert all(same_line(second[0], box) for box in second), (where, second)
        assert min(top for top, _ in second) >= max(b for _, b in first) - 1, (
            where,
            first,
            second,
        )
    tall = summary.evaluate(
        """(s) => [...s.querySelectorAll(".summary-line.first, .summary-line.second")]
          .map((line) => {
            const lh = parseFloat(getComputedStyle(line).lineHeight);
            return [line.className, line.getBoundingClientRect().height,
              lh, line.scrollWidth, line.clientWidth];
          })
          .filter(([, high, lh, scroll, client]) =>
            high >= 1.5 * lh || scroll > client + 1)"""
    )
    assert tall == [], (where, tall)
    # The status is never shortened: 持ち帰り中 and 持ち帰り済み differ only at
    # the end, so an ellipsis would hide which one it is (Gate 4 re-review).
    status = summary.evaluate(
        """(s) => { const el = s.querySelector(".status");
          return el && [el.textContent, el.scrollWidth, el.clientWidth]; }"""
    )
    if status:
        assert status[1] <= status[2], (where, status)


# test_purchase_list's redraw: whether each row (by key) is the same element
# after two redraws, as a sync makes, whether each is open, and the open
# row's line count.
REDRAW_KEEPS = """async (keys) => {
  const { renderPurchases } = await import(new URL("purchases.js", location.href));
  const list = document.querySelector("#purchase-list");
  const row = (key) => list.querySelector(`li[data-key="${key}"]`);
  const before = keys.map(row);
  await Promise.all([renderPurchases(list), renderPurchases(list)]);
  // A row that leaves (a 同期待ち row its recorded row replaces, here one
  // made up at the top): the kept rows below it stay attached (review M3).
  const gone = document.createElement("li");
  gone.dataset.key = "op:gone";
  list.prepend(gone);
  const removed = [];
  const watch = new MutationObserver((records) => {
    for (const r of records) removed.push(...r.removedNodes);
  });
  watch.observe(list, { childList: true });
  await renderPurchases(list);
  watch.takeRecords().forEach((r) => removed.push(...r.removedNodes));
  watch.disconnect();
  const after = keys.map(row);
  return {
    detached: before.filter((li) => removed.includes(li)).length,
    same: keys.map((_, i) => before[i] === after[i]),
    open: after.map((li) => li.querySelector("details").open),
    lines: after[1].querySelectorAll(".purchase-line").length,
  };
}"""


def _purchase_row(page, purchase_id: int):
    return page.locator(f'#purchase-list > li[data-key="p:{purchase_id}"]')


def test_purchase_list(stack, world, shop_signed_in):
    """Recorded purchases on their own view, newest first, each opening to
    its lines, and offline from the snapshot (spec client/shopping-pwa:
    Recorded purchases are listed on their own view; A purchase's lines are
    shown on tap; The purchase list works offline from the snapshot; Gate 4
    scenarios Every row laid out alike, A line with no title, An open
    purchase set off, A tap during a sync)."""
    page = shop_signed_in
    tokyo = ZoneInfo("Asia/Tokyo")
    now = datetime.now(tokyo).replace(second=0, microsecond=0) - timedelta(minutes=5)
    with psycopg.connect(stack["dsn"]) as conn:
        recent = _record(
            conn,
            now,
            [
                {"個別資料_id": world["a1"], "price": 10748},
                {
                    "個別資料_id": world["a2"],
                    "price": 1990,
                    "discounts": [{"amount": 1099}],
                },
                {"uncatalogued": {"kind": "bag", "label": BAG}, "price": 5},
                # An ISBN-only line, its title not yet known (Gate 4 item 6).
                {"isbn": UNTRACKED, "price": 770},
            ],
            total=12414,
            taxes=json.dumps([{"rate": 10, "tax": 1122}]),
            brought_home=False,
        )
        past = _record(
            conn,
            datetime(2019, 5, 3, 12, 0, tzinfo=tokyo),
            [{"個別資料_id": world["b2"], "price": 600}],
            total=700,
            past_receipt=True,
        )
        # Loaded from Airtable: no status captured at recording.
        conn.execute(
            "DELETE FROM purchase_line_prior_status WHERE purchase_line_id IN "
            "(SELECT id FROM purchase_line WHERE 購入_id = %s)",
            (past,),
        )
        # A receipt with no status, tax, discount or warning: its summary
        # reads the same in both languages (review I1).
        bare = _record(
            conn,
            datetime(2018, 4, 1, 12, 0, tzinfo=tokyo),
            [{"uncatalogued": {"kind": "bag", "label": BAG}, "price": 5}],
            total=5,
            past_receipt=True,
        )
        conn.execute("UPDATE 購入 SET status = NULL WHERE id = %s", (bare,))
        # Brought home, with four-digit tax and discount: 持ち帰り済み, the
        # longer status, on the line with them (Gate 4 re-review).
        home = _record(
            conn,
            datetime(2020, 8, 15, 12, 0, tzinfo=tokyo),
            [
                {
                    "uncatalogued": {"kind": "goods", "label": "タペストリー"},
                    "price": 12980,
                    "discounts": [{"amount": 1298}],
                }
            ],
            total=12850,
            taxes=json.dumps([{"rate": 10, "tax": 1168}]),
            past_receipt=True,
        )
    _fresh(page)
    expect(_card(page, world["d"])).to_be_visible()  # this world's snapshot
    _from_menu(page, '[data-menu="purchases"]')
    rows = page.locator("#purchase-list > li")
    # The recent one first: the store, the time on the store's clock, the
    # total in yen, the tax, the discount and the status.
    first = rows.first.locator("summary")
    expect(rows.first).to_have_attribute("data-key", f"p:{recent}")
    expect(first.locator(".store")).to_have_text(STORE)
    expect(first.locator(".when")).to_have_text(
        f"{now.year}/{now.month}/{now.day} {now:%H:%M}"
    )
    expect(first.locator(".total")).to_have_text("¥12,414")
    expect(first.locator(".tax")).to_have_text("消費税 ¥1,122")
    expect(first.locator(".tax")).to_have_attribute("title", "消費税 ¥1,122")
    expect(first.locator(".discounts")).to_have_text("割引 −¥1,099")
    expect(first.locator(".status")).to_have_text("持ち帰り中")
    expect(first.locator(".differs")).to_have_count(0)
    # The 2019 one below, with the warning; no tax or discount to show.
    old = _purchase_row(page, past)
    summary = old.locator("summary")
    expect(summary.locator(".when")).to_have_text("2019/5/3 12:00")
    expect(summary.locator(".total")).to_have_text("¥700")
    expect(summary.locator(".tax")).to_have_count(0)
    expect(summary.locator(".discounts")).to_have_count(0)
    expect(summary.locator(".status")).to_have_text("持ち帰り済み")
    expect(summary.locator(".differs")).to_have_text("⚠ 明細の合計と違います")
    keys = rows.evaluate_all("(lis) => lis.map((li) => li.dataset.key)")
    assert keys.index(f"p:{recent}") < keys.index(f"p:{past}")
    # Every row laid out alike (Gate 4 item 1), at 320 and 390 px, in both
    # languages: the date and the total on one line, the tax, discount and
    # status on the next.
    viewport = page.viewport_size
    try:
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 700})
            for lang in ("en", "ja"):
                _from_menu(page, f'[data-lang="{lang}"]')
                expect(first.locator(".status")).to_have_text(
                    "In luggage" if lang == "en" else "持ち帰り中"
                )
                home_row = _purchase_row(page, home).locator("summary")
                expect(home_row.locator(".status")).to_have_text(
                    "Already home" if lang == "en" else "持ち帰り済み"
                )
                for row in (first, summary, home_row):
                    _assert_two_lines(row, (width, lang))
    finally:
        page.set_viewport_size(viewport)

    def lines_of(row):
        row.locator("summary").click()
        return row.locator(".purchase-line")

    # Tapped, the recent one's lines in receipt order.
    lines = lines_of(rows.first)
    expect(lines).to_have_count(4)
    copy, discounted, bag, isbn_only = (lines.nth(i) for i in range(4))
    expect(copy.locator(".title")).to_have_text(f"{TITLE}A 1")
    expect(copy.locator(".publisher")).to_have_text(PUBLISHER)
    expect(copy.locator(".price")).to_have_text("¥10,748")
    expect(copy.locator(".discount")).to_have_count(0)
    expect(copy.locator(".isbn")).to_have_text(f"ISBN {_isbn_of(stack, world['a1'])}")
    # One status line, with no 記録時 or 現在 (shop-checkout-polish: One
    # status line).
    expect(copy.locator(".statuses")).to_have_text("買いたい → 購入済み")
    expect(discounted.locator(".title")).to_have_text(f"{TITLE}A 2")
    expect(discounted.locator(".price")).to_have_text("¥1,990")
    expect(discounted.locator(".discount")).to_have_text("割引 −¥1,099")
    expect(bag.locator(".title")).to_have_text(f"{BAG} ×1")
    expect(bag.locator(".price")).to_have_text("¥5")
    expect(bag.locator(".isbn")).to_have_count(0)
    expect(bag.locator(".statuses")).to_have_count(0)
    # No title yet: 「-」, and the ISBN once (Gate 4 item 6).
    expect(isbn_only.locator(".title")).to_have_text("-")
    expect(isbn_only.locator(".isbn")).to_have_text(f"ISBN {UNTRACKED}")
    assert (isbn_only.text_content() or "").count(UNTRACKED) == 1
    totals = rows.first.locator(".purchase-totals")
    expect(totals).to_contain_text("レシートの合計 ¥12,414")
    expect(totals).not_to_contain_text("明細から計算")
    # The tax as 「消費税」, not 「うち消費税」 (Gate 4 item 8).
    expect(totals).to_contain_text("消費税 ¥1,122")
    expect(totals).not_to_contain_text("うち")
    # An open purchase's lines are set off from the list (Gate 4 item 4).
    detail = rows.first.locator(".purchase-detail")
    # Its lines keep a background of their own, with no border around them,
    # and 持ち帰り中 and 持ち帰り済み are muted text, not the accent
    # (shop-checkout-polish: An open purchase without a box; Statuses don't
    # look like links).
    home_status = _purchase_row(page, home).locator("summary .status")
    for _, t in _schemes(page):
        _paints(detail, background=t["card"])
        assert rgb(style(detail)["background"]) != rgb(t["bg"])
        for status in (first.locator(".status"), home_status):
            _paints(status, color=t["muted"])
    assert detail.evaluate("(el) => getComputedStyle(el).borderTopWidth") == "0px"
    page.emulate_media(color_scheme="no-preference")
    # The 2019 one: its line, and both totals. Its copy had no status at
    # recording, so only the status now (No status captured at recording).
    lines = lines_of(old)
    expect(lines).to_have_count(1)
    expect(lines.first.locator(".title")).to_have_text(f"{TITLE}B 25.2")
    expect(lines.first.locator(".price")).to_have_text("¥600")
    expect(lines.first.locator(".statuses")).to_have_text("購入済み")
    totals = old.locator(".purchase-totals")
    expect(totals).to_contain_text("レシートの合計 ¥700")
    expect(totals).to_contain_text("明細から計算 ¥600")
    expect(lines_of(_purchase_row(page, bare))).to_have_count(1)
    expect(_purchase_row(page, bare).locator(".purchase-totals")).to_contain_text(
        "レシートの合計 ¥5"
    )
    # In English, the open row is redrawn and stays open.
    _from_menu(page, '[data-lang="en"]')
    expect(old.locator("summary .status")).to_have_text("Already home")
    expect(old.locator(".purchase-totals")).to_contain_text("From the lines ¥600")
    expect(rows.first.locator(".purchase-totals")).to_contain_text("Tax ¥1,122")
    # A row whose summary is the same in both languages is redrawn too: its
    # open detail follows the language (review I1).
    expect(_purchase_row(page, bare).locator(".purchase-totals")).to_contain_text(
        "Receipt total ¥5"
    )
    _from_menu(page, '[data-lang="ja"]')

    # A sync's redraw keeps the rows it does not change (Gate 4 item 2): the
    # row under the owner's finger is the same element before and after, so a
    # tap that spans the redraw lands on it; an open row stays open. (A row
    # whose text changes is redrawn and stays open: the English check above.)
    rows.first.locator("summary").click()  # closed
    expect(rows.first.locator("details")).not_to_have_attribute("open", "")
    kept = page.evaluate(REDRAW_KEEPS, [f"p:{recent}", f"p:{past}"])
    assert kept == {
        "detached": 0,
        "same": [True, True],
        "open": [False, True],
        "lines": 1,
    }, kept

    # Offline after the sync: a reload, and the same row opens from the
    # snapshot, with the time of the last sync.
    page.context.set_offline(True)
    try:
        page.reload()
        _app_shown(page)
        expect(_offline(page)).to_be_visible()
        _from_menu(page, '[data-menu="purchases"]')
        expect(rows.first).to_have_attribute("data-key", f"p:{recent}")
        lines = lines_of(rows.first)
        expect(lines).to_have_count(4)
        expect(lines.nth(2).locator(".title")).to_have_text(f"{BAG} ×1")
        _open_menu(page)  # 最終同期 is in the menu's 同期 section
        expect(page.locator("#last-sync")).to_be_visible()
        page.keyboard.press("Escape")
    finally:
        page.context.set_offline(False)


# The 会計 board (plan Task 10) -------------------------------------------


def _open_board(page) -> None:
    _from_menu(page, '[data-menu="checkout"]')
    expect(page.locator("#board")).to_be_visible()


def _board_line(page, copy_id: int):
    return page.locator(f'#board-lines li[data-copy-id="{copy_id}"]')


def _price(page, copy_id: int):
    return _board_line(page, copy_id).locator("input.price")


def _cart_of_two(stack, world, page) -> tuple[int, int]:
    """著作 A vol 1 put in the cart elsewhere, beside 著作 C's `in cart`
    copy; returns once the page shows this world, not the cached last one
    (whose 小売店 has another id)."""
    first, second = world["a1"], world["c"]["in cart"]
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'in cart' WHERE id = %s", (first,))
    _fresh(page)
    expect(_card(page, first)).to_have_attribute("data-status", "in cart")
    return first, second


def _purchases(stack, store: str = STORE) -> list[tuple]:
    """The 購入 at the test store (or the 小売店 with the English name
    `store`): (id, total, tax, op rows, items), items as {個別資料_id: its
    line's price}."""
    with psycopg.connect(stack["dsn"]) as conn:
        rows = conn.execute(
            "SELECT b.id, b.total, tax(b), "
            "(SELECT count(*) FROM purchase_op AS o WHERE o.購入_id = b.id) "
            "FROM 購入 AS b JOIN 小売店 AS s ON b.小売店_id = s.id "
            "WHERE s.english_name = %s ORDER BY b.id",
            (store,),
        ).fetchall()
        out = []
        for purchase_id, total, tax, ops in rows:
            items = conn.execute(
                "SELECT i.個別資料_id, l.price FROM purchase_line AS l "
                "JOIN purchase_item AS i ON i.purchase_line_id = l.id "
                "WHERE l.購入_id = %s",
                (purchase_id,),
            ).fetchall()
            out.append((purchase_id, total, tax, ops, dict(items)))
    return out


def test_checkout_blank_prices(stack, world, shop_signed_in):
    page = shop_signed_in
    first, second = _cart_of_two(stack, world, page)
    _open_board(page)
    expect(page.locator("#board-lines li")).to_have_count(2)
    record = page.locator("#board button[type=submit]")
    expect(record).to_have_text("購入を記録")
    expect(record).to_be_disabled()  # no store yet
    _price(page, first).fill("660")
    page.select_option("#board-store", label=STORE)
    expect(record).to_be_enabled()
    # A tax with no rate, and a blank price to calculate none from, doesn't
    # block recording: the tax isn't recorded, and the board says so (D23).
    page.fill("#tax", "60")
    page.fill("#tax-rate", "")
    page.locator("#tax-rate").blur()
    expect(page.locator("#tax-rate")).to_have_value("")
    expect(page.locator("#rate-note")).to_have_text("税率なし：税額は記録しません")
    expect(record).to_be_enabled()
    record.click()
    _await_status(page, stack, first, "purchased")
    _await_status(page, stack, second, "purchased")
    ((_, total, tax, ops, items),) = _purchases(stack)
    assert (total, tax, ops) == (None, None, 1)
    assert items == {first: 660, second: None}
    expect(page.locator("#board-lines li")).to_have_count(0)
    expect(_pending(page)).to_have_text("0")


def test_checkout_totals(stack, world, shop_signed_in):
    page = shop_signed_in
    first, second = _cart_of_two(stack, world, page)
    page.select_option("#store", label=STORE)  # the board prefills from it
    _open_board(page)
    _price(page, first).fill("660")
    _price(page, second).fill("７７０")
    receipt = page.locator("#receipt")
    receipt.fill("¥1,430")
    expect(page.locator("#lines-sum")).to_have_text("¥1,430")
    expect(receipt).to_have_value("¥1,430")
    expect(page.locator("#board-totals")).to_contain_text("明細の合計")
    expect(page.locator("#board-totals")).to_contain_text("レシートの合計")
    expect(page.locator("#board-totals")).to_contain_text("うち消費税")
    _price(page, second).blur()
    expect(_price(page, second)).to_have_value("¥770")
    page.locator("#tax").fill("123456789")  # past numeric(10,2)
    expect(page.locator("#tax")).to_have_attribute("aria-invalid", "true")
    page.locator("#tax").fill("１３０")
    for _, _t in _schemes(page):
        _paints(
            page.locator("#board button[type=submit]"),
            background=PRIMARY,
            color=ON_PASTEL,
        )
    page.emulate_media(color_scheme="no-preference")
    page.click("#board button[type=submit]")  # the store came from the filter
    _await_status(page, stack, first, "purchased")
    ((_, total, tax, _ops, items),) = _purchases(stack)
    assert (total, tax) == (1430, 130)
    assert items == {first: 660, second: 770}


# The store added at checkout (spec: New store at checkout, offline). Not
# 買物試験…, so _clear_world names it.
NEW_STORE = "Manga Shinten"
NEW_STORE_JA = "まんが新店"

# Puts an entry straight into the device's outbox, as an earlier version of
# the app queued it.
INJECT_OUTBOX = """(entry) => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const t = open.result.transaction("outbox", "readwrite");
    t.objectStore("outbox").put(entry);
    t.oncomplete = () => { open.result.close(); resolve(); };
    t.onerror = () => reject(t.error);
  };
})"""


def test_checkout_offline_once(stack, world, shop_signed_in):
    # Offline, at a store added on the board (「新しい店…」, design D16):
    # listed at once, and two purchases there make one 小売店 once sent. A
    # purchase the earlier app queued there, in yen and in its old shape, is
    # shown waiting and recorded with them (receipt-details D13, C8).
    page = shop_signed_in
    context = page.context

    def abort_summary(route):
        path = unquote(urlparse(route.request.url).path)
        if route.request.method == "GET" and path.endswith("/rest/v1/purchase_summary"):
            route.abort()
            return
        route.continue_()

    first, second = _cart_of_two(stack, world, page)
    wanted, old = world["e"], world["d"]
    isbn = _isbn_of(stack, wanted)
    label = f"{NEW_STORE} ({NEW_STORE_JA}) 神保町"
    page.select_option("#store", label=STORE)  # the board prefills from it
    _open_board(page)
    board_store = page.locator("#board-store")
    context.set_offline(True)
    try:
        page.select_option("#board-store", label="新しい店…")
        # Enter on キャンセル cancels: it must not add the typed name (#243),
        # and the store chosen before is back, as untouched as it was (#244).
        page.fill("#new-store input[name=new_store_english]", "Cancelled")
        page.focus("#cancel-store")
        page.keyboard.press("Enter")
        expect(page.locator("#new-store")).to_be_hidden()
        expect(page.locator("#board-store option", has_text="Cancelled")).to_have_count(
            0
        )
        expect(page.locator("#board-store option:checked")).to_have_text(STORE)
        expect(board_store).not_to_have_attribute("data-touched", "1")
        page.select_option("#board-store", label="新しい店…")
        page.fill("#new-store input[name=new_store_english]", f" {NEW_STORE} ")
        page.fill("#new-store input[name=new_store_japanese]", NEW_STORE_JA)
        page.fill("#new-store input[name=new_store_location]", "神保町")
        page.click("#add-store")
        expect(page.locator("#new-store")).to_be_hidden()
        expect(page.locator("#board-store option:checked")).to_have_text(label)
        expect(page.locator("#store option", has_text=label)).to_have_count(1)
        # The receipt's number, as typed: cleaned (purchase-transaction-number
        # D2, D3), and blank again for the next receipt.
        number = page.locator("#board input[name=store_transaction_id]")
        number.fill(" ０１２３")
        page.click("#board button[type=submit]")
        expect(_pending(page)).to_have_text("1")
        expect(number).to_have_value("")
        # Queued, with the API out of reach: the board says so (D25).
        expect(page.locator("#board-recorded")).to_have_text("送信待ちに入れました")
        expect(page.locator("#board-lines li")).to_have_count(0)
        # A second purchase there, the store chosen again from the menu.
        _scan_to_board(page, isbn)
        page.select_option("#board-store", label=label)
        page.fill("#board input[name=purchased_at]", "2026-12-20T10:00:00")
        page.click("#board button[type=submit]")
        # The scan put the want copy in the cart (D26): its write, then the
        # purchase.
        expect(_pending(page)).to_have_text("3")
        # Scanned again before the refresh: the copy just bought (purchased on
        # the device) is never carted again (D26); an ISBN-only line instead.
        _scan_to_board(page, isbn)
        again = page.locator(f'#board-lines li[data-isbn="{isbn}"]')
        expect(again).to_have_count(1)
        expect(_board_line(page, wanted)).to_have_count(0)
        expect(_pending(page)).to_have_text("3")
        again.locator("button.remove").click()
        expect(again).to_have_count(0)
        # The earlier app's purchase, queued before the update.
        page.evaluate(
            INJECT_OUTBOX,
            {
                "op_id": "00000000-0000-4000-8000-0000000000a1",
                "kind": "purchase",
                "payload": {
                    "小売店_id": None,
                    "new_store_title": f"{NEW_STORE} ({NEW_STORE_JA})",
                    "new_store_location": "神保町",
                    "purchased_at": "2026-12-19T01:00:00.000Z",
                    "lines": [{"個別資料_id": old, "price_jpy": 1300}],
                    "total_jpy": 1430,
                    "tax_jpy": 130,
                },
                "created_at": "2026-12-19T01:00:00.000Z",
                "attempts": 0,
                "last_error": None,
            },
        )
        page.evaluate("document.dispatchEvent(new CustomEvent('shop:queue'))")
        expect(_pending(page)).to_have_text("4")
        _open_menu(page)  # the count is in the menu's 同期 section
        expect(page.locator("#pending-purchases")).not_to_be_visible()  # closed
        page.click("#pending summary")
        expect(page.locator("#pending-purchases")).to_contain_text(
            "レシートの合計 ¥1,430"
        )
        expect(page.locator("#pending-purchases")).to_contain_text("No. 0123")
        assert _purchases(stack, NEW_STORE) == []
        # The purchase list shows the three at once, 「送信待ち」, newest
        # first, each with its store, time and lines (spec client/shopping-
        # pwa: Purchases waiting to be sent are listed as queued).
        _from_menu(page, '[data-menu="purchases"]')
        queued_rows = page.locator("#purchase-list > li.queued")
        expect(queued_rows).to_have_count(3)
        expect(queued_rows.locator(".mark")).to_have_text(["送信待ち"] * 3)
        # The 持ち帰り status shows beside the mark, for the two the board
        # recorded; the earlier app's has none to show.
        expect(queued_rows.locator(".status")).to_have_text(["持ち帰り中"] * 2)
        expect(queued_rows.nth(2).locator(".status")).to_have_count(0)
        expect(queued_rows.locator(".store")).to_have_text([re.compile(NEW_STORE)] * 3)
        expect(queued_rows.locator("time.when").nth(1)).to_have_text("2026/12/20 10:00")
        expect(queued_rows.locator("time.when").nth(2)).to_have_text("2026/12/19 10:00")
        # A queued row's mark and status at 320 px, in English (review M6).
        viewport = page.viewport_size
        page.set_viewport_size({"width": 320, "height": 640})
        _from_menu(page, '[data-lang="en"]')
        # Measured once the language's redraw has drawn the three anew.
        expect(queued_rows.locator(".mark")).to_have_text(["Waiting to send"] * 3)
        for i in range(3):
            _assert_two_lines(queued_rows.nth(i).locator("summary"), ("queued", i))
        _from_menu(page, '[data-lang="ja"]')
        page.set_viewport_size(viewport)
        for i in range(3):
            queued_rows.nth(i).locator("summary").click()
        for i, count in enumerate((2, 1, 1)):
            expect(queued_rows.nth(i).locator(".receipt-line")).to_have_count(count)
        expect(queued_rows.nth(2).locator(".receipt-line")).to_contain_text("¥1,300")
        _open_board(page)
        # Routed before the network returns (`online` starts a sync): the
        # sends are accepted, but the snapshot's purchase_summary fails.
        page.route(COPY_ROUTE, abort_summary)
    finally:
        context.set_offline(False)
    try:
        _from_menu(page, "#send")
        # Accepted while the board is open: the confirmation follows (D25).
        expect(page.locator("#board-recorded")).to_contain_text(
            f"記録しました：{label}"
        )
        _await_status(page, stack, first, "purchased")
        _await_status(page, stack, wanted, "purchased")
        _await_status(page, stack, old, "purchased")
        expect(_offline(page)).to_be_visible()
        # Sent, not yet in the snapshot: listed once each, 「同期待ち」 (D4).
        _from_menu(page, '[data-menu="purchases"]')
        expect(page.locator("#purchase-list > li.sent")).to_have_count(3)
        expect(page.locator("#purchase-list > li.sent .mark")).to_have_text(
            ["同期待ち"] * 3
        )
        expect(page.locator("#purchase-list > li", has_text=NEW_STORE)).to_have_count(3)
    finally:
        page.unroute(COPY_ROUTE, abort_summary)
    _from_menu(page, "#send")  # a second sync sends nothing again
    expect(_pending(page)).to_have_text("0")
    expect(page.locator("#pending-purchases")).to_have_js_property("hidden", True)
    # Refreshed: each is listed once, recorded, and no queued or sent row is
    # left.
    expect(
        page.locator("#purchase-list > li.recorded", has_text=NEW_STORE)
    ).to_have_count(3)
    expect(page.locator("#purchase-list > li", has_text=NEW_STORE)).to_have_count(3)
    expect(
        page.locator("#purchase-list > li.queued, #purchase-list > li.sent")
    ).to_have_count(0)
    with psycopg.connect(stack["dsn"]) as conn:
        stores = conn.execute(
            "SELECT japanese_name, store_location FROM 小売店 WHERE english_name = %s",
            (NEW_STORE,),
        ).fetchall()
        currencies = conn.execute(
            "SELECT b.currency::text, b.status::text FROM 購入 AS b "
            "JOIN 小売店 AS s ON b.小売店_id = s.id "
            "WHERE s.english_name = %s ORDER BY b.id",
            (NEW_STORE,),
        ).fetchall()
    assert stores == [(NEW_STORE_JA, "神保町")]
    # Yen on the board defaults to in luggage, and the earlier app's purchase,
    # with no brought_home, stays in luggage (D24).
    assert currencies == [("jpy", "in luggage")] * 3
    bought = _purchases(stack, NEW_STORE)
    assert [ops for (_, _total, _tax, ops, _items) in bought] == [1, 1, 1]
    assert {frozenset(items) for (*_, items) in bought} == {
        frozenset({first, second}),
        frozenset({wanted}),
        frozenset({old}),
    }
    ((total, tax, items),) = [(t, x, i) for (_, t, x, _o, i) in bought if old in i]
    assert (total, tax, items) == (1430, 130, {old: 1300})
    # Numbered offline: only the first, 0123; the blank one and the earlier
    # app's have none.
    with psycopg.connect(stack["dsn"]) as conn:
        numbers = dict(
            conn.execute(
                "SELECT b.id, b.store_transaction_id FROM 購入 AS b "
                "JOIN 小売店 AS s ON b.小売店_id = s.id WHERE s.english_name = %s",
                (NEW_STORE,),
            ).fetchall()
        )
    assert {frozenset(i): numbers[b] for (b, *_, i) in bought} == {
        frozenset({first, second}): "0123",
        frozenset({wanted}): None,
        frozenset({old}): None,
    }
    # The snapshot's row has replaced the device's store: listed once, by id.
    for menu in ("#board-store", "#store"):
        option = page.locator(f"{menu} option", has_text=label)
        expect(option).to_have_count(1)
        expect(option).to_have_attribute("value", re.compile(r"^[0-9]+$"))


# A store in the United States (receipt-details D10, D13), and a discount
# program at 10% that covers it (discount-plan D2, D4).
US_STORE = f"{TITLE} Kinokuniya SF"
PROGRAM = f"{TITLE} Kinokuniya Rewards"


def test_checkout_dollar_receipt(stack, world, shop_aal2_context, webkit):
    """Receipt A on a phone set to Japan time: the board is in dollars at a US
    store, its plan is the store's program, whose 10% goes on every line, the
    tax is added (its rate calculated, then typed), the purchase is brought
    home, a confirmation follows, and the time is read on the store's clock. Then, at a store
    in Japan, the board is in yen with no plan, switched to dollars for one
    receipt, recorded at the US store with the plan set to none by hand; and a
    bag goes beside a book with a discount typed by hand."""
    with psycopg.connect(stack["dsn"]) as conn:
        (us_store,) = conn.execute(
            "INSERT INTO 小売店 (english_name, country) VALUES (%s, 'us') RETURNING id",
            (US_STORE,),
        ).fetchone()
        (program,) = conn.execute(
            "INSERT INTO discount_program (name) VALUES (%s) RETURNING id", (PROGRAM,)
        ).fetchone()
        conn.execute(
            "INSERT INTO discount_program_store (discount_program_id, 小売店_id) "
            "VALUES (%s, %s)",
            (program, us_store),
        )
        conn.execute(
            "INSERT INTO discount_program_rate (discount_program_id, rate) "
            "VALUES (%s, 10)",
            (program,),
        )
        # The program's member number (a sample), in full-width digits: the
        # trigger cleans it (purchase-transaction-number D4).
        conn.execute(
            "INSERT INTO discount_program_member_number "
            "(discount_program_id, member_number) VALUES (%s, %s)",
            (program, "１２３４\u3000５６７８"),
        )
        five = [world["a1"], world["a2"], world["b2"], world["b10"]]
        conn.execute(
            "UPDATE 個別資料 SET status = 'in cart' WHERE id = ANY (%s)", (five,)
        )
    five.append(world["c"]["in cart"])
    # The aal2 session, in a context whose clock is Japan's.
    context = _shop_context(
        webkit,
        stack,
        storage_state=shop_aal2_context.storage_state(),
        timezone_id="Asia/Tokyo",
    )
    try:
        page = context.new_page()
        page.goto(SHOP)
        _app_shown(page)
        zone = page.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone")
        assert zone == "Asia/Tokyo"
        expect(_card(page, world["a1"])).to_have_attribute("data-status", "in cart")
        _open_board(page)
        # A total typed in yen is re-read when the store makes it dollars.
        page.fill("#receipt", "1430")
        page.locator("#receipt").blur()
        expect(page.locator("#receipt")).to_have_value("¥1,430")
        page.select_option("#board-store", label=US_STORE)
        currency = page.locator("#board-currency")
        expect(currency).to_have_value("usd")
        expect(page.locator("#receipt")).to_have_value("$1,430.00")
        # Discount on every line: the plan is the store's one program, and
        # its rate is the percentage.
        plan = page.locator("#board-plan")
        expect(plan).to_have_value(str(program))
        expect(plan.locator("option:checked")).to_have_text(f"{PROGRAM} (10%)")
        # The plan's member number, under the plan (D6).
        member = page.locator("#board-member")
        expect(member).to_be_visible()
        expect(member).to_have_text("会員番号 1234 5678")
        percent = page.locator("#discount-all input[name=discount_all_percent]")
        expect(percent).to_have_value("10")
        for copy in five:
            expect(_price(page, copy)).to_have_attribute("placeholder", "$")
        for field in ("#receipt", "#tax"):
            expect(page.locator(field)).to_have_attribute("placeholder", "$")
        for copy, price in zip(five, ["13.99", "26.99", "11.99", "13.99", "22.99"]):
            _price(page, copy).fill(price)
        page.click("#apply-discount")
        discounts = [_board_line(page, copy).locator("input.discount") for copy in five]
        for discount, amount in zip(
            discounts, ["$1.40", "$2.70", "$1.20", "$1.40", "$2.30"]
        ):
            expect(discount).to_have_value(amount)
        # A discount is an amount, with no name (D3).
        expect(page.locator("#board [data-field=discount_name]")).to_have_count(0)
        expect(page.locator("#board input[name=prices_exclude_tax]")).to_be_checked()
        # Dollars: bought at home, not in luggage, by default (D24).
        home = page.locator("#board input[name=brought_home]")
        expect(home).to_be_checked()
        # With no rate typed, the tax gives one, marked 計算値 (D23); a rate
        # typed replaces it, unmarked.
        rate = page.locator("#tax-rate")
        note = page.locator("#rate-note")
        expect(rate).to_have_value("")
        page.fill("#tax", "6.98")
        expect(rate).to_have_value("8.623")
        expect(note).to_have_text("計算値")
        page.fill("#tax-rate", "8.625")
        expect(note).to_be_hidden()
        page.fill("#receipt", "87.93")
        lines_sum = page.locator("#lines-sum")
        expect(lines_sum).to_have_text("$87.93")
        # Each discount stays editable.
        discounts[0].fill("1.00")
        expect(lines_sum).to_have_text("$88.33")
        discounts[0].fill("1.40")
        expect(lines_sum).to_have_text("$87.93")
        page.fill("#board input[name=purchased_at]", "2026-12-04T13:00")
        # The member number typed as the receipt number, offline: the board
        # asks, and 「番号を直す」 queues nothing and returns to the field
        # (purchase-transaction-number D9).
        number = page.locator("#board input[name=store_transaction_id]")
        check = page.locator("#member-check")
        context.set_offline(True)
        try:
            waiting = _pending(page).inner_text()
            number.fill("12345678")
            page.click("#board button[type=submit]")
            expect(check).to_be_visible()
            expect(check).to_contain_text("会員番号ではありませんか？")
            expect(check).to_contain_text(PROGRAM)
            check.locator("button[value=fix]").click()
            expect(check).to_be_hidden()
            expect(number).to_be_focused()
            expect(_pending(page)).to_have_text(waiting)
            expect(number).to_have_value("12345678")
        finally:
            context.set_offline(False)
        number.fill("")
        page.click("#board button[type=submit]")
        # The confirmation, once the server has it (D25).
        recorded_note = page.locator("#board-recorded")
        expect(recorded_note).to_have_text(
            f"記録しました：{US_STORE} 12/4 13:00 · $87.93"
        )
        expect(recorded_note).to_have_attribute("role", "status")
        for copy in five:
            _await_status(page, stack, copy, "purchased")
        with psycopg.connect(stack["dsn"]) as conn:
            recorded = conn.execute(
                "SELECT b.status::text, "
                "(SELECT row(t.rate, t.rate_calculated)::text FROM purchase_tax AS t "
                " WHERE t.購入_id = b.id), "
                "b.currency::text, b.total, tax(b), b.prices_exclude_tax, "
                "b.purchased_at = '2026-12-04 21:00+00', label(b), "
                "(SELECT sum(l.price) FROM purchase_line AS l WHERE l.購入_id = b.id), "
                "(SELECT sum(d.amount) FROM purchase_line_discount AS d "
                " JOIN purchase_line AS l ON d.purchase_line_id = l.id "
                " WHERE l.購入_id = b.id), "
                "(SELECT p.discount_program_id FROM purchase_discount_program AS p "
                " WHERE p.購入_id = b.id) "
                "FROM 購入 AS b WHERE b.小売店_id = %s",
                (us_store,),
            ).fetchall()
        assert recorded == [
            (
                "brought home",
                "(8.625,f)",
                "usd",
                Decimal("87.93"),
                Decimal("6.98"),
                True,
                True,
                f"2026-12-04 13:00 {US_STORE}",
                Decimal("89.95"),
                Decimal("9.00"),
                program,
            )
        ]
        expect(recorded_note).to_be_hidden(timeout=15_000)  # it goes away

        # A store in Japan, which no program covers: yen and no plan, until
        # switched to dollars for one receipt.
        page.select_option("#board-store", label=STORE)
        expect(currency).to_have_value("jpy")
        expect(plan).to_have_value("")
        expect(percent).to_have_value("")
        expect(page.locator("#receipt")).to_have_attribute("placeholder", "¥")
        _scan_to_board(page, _isbn_of(stack, world["e"]))  # its want copy (D26)
        page.select_option("#board-currency", "usd")
        expect(_price(page, world["e"])).to_have_attribute("placeholder", "$")
        _from_menu(page, "#send")  # a sync redraws the board
        # The plan chosen by hand: none at the US store stays none when the
        # date and the store change.
        page.select_option("#board-store", label=US_STORE)
        expect(plan).to_have_value(str(program))
        page.select_option("#board-plan", "")
        home.uncheck()  # in luggage, by hand
        page.fill("#board input[name=purchased_at]", "2026-12-05T10:00")
        page.select_option("#board-store", label=STORE)
        page.select_option("#board-store", label=US_STORE)
        expect(plan).to_have_value("")
        expect(currency).to_have_value("usd")
        expect(home).not_to_be_checked()
        # The worked example (owner, 2026-12-20): $11.99 - $1.20 and
        # $8.99 - $0.90, total $20.51, no rate printed. The tax is prefilled;
        # the store's remembered rate, cleared, gives way to 8.633 calculated.
        _price(page, world["e"]).fill("11.99")
        _board_line(page, world["e"]).locator("input.discount").fill("1.20")
        page.click("#add-other")
        other = page.locator("#board-lines li[data-other]")
        other.locator('[data-field="label"]').fill("BOOK")
        other.locator("input.price").fill("8.99")
        other.locator("input.discount").fill("0.90")
        expect(rate).to_have_value("8.625")  # the store's last typed rate
        expect(note).to_be_hidden()
        page.fill("#receipt", "20.51")
        expect(page.locator("#tax")).to_have_value("$1.63")
        page.fill("#tax-rate", "")
        rate.blur()
        expect(rate).to_have_value("8.633")
        expect(note).to_have_text("計算値")
        # Scenario (client/shopping-pwa: The 会計 board is kept across a
        # reload): Calculated fields stay calculated. The board reopens with
        # the tax and rate still calculated, so the tax follows the total.
        # The hand-set plan, time and luggage are checked once recorded.
        page.reload()
        _app_shown(page)
        expect(page.locator("#tax")).to_have_value("$1.63")
        expect(rate).to_have_value("8.633")
        expect(note).to_have_text("計算値")
        page.fill("#receipt", "21.51")
        expect(page.locator("#tax")).to_have_value("$2.63")
        page.fill("#receipt", "20.51")
        expect(page.locator("#tax")).to_have_value("$1.63")
        expect(lines_sum).to_have_text("$20.51")
        page.click("#board button[type=submit]")
        _await_status(page, stack, world["e"], "purchased")
        expect(currency).to_have_value("jpy")
        # A calculated rate is not remembered for the store.
        page.select_option("#board-store", label=US_STORE)
        expect(rate).to_have_value("8.625")
        expect(note).to_be_hidden()
        with psycopg.connect(stack["dsn"]) as conn:
            by_hand = conn.execute(
                "SELECT b.currency::text, b.purchased_at = '2026-12-05 18:00+00', "
                "EXISTS (SELECT 1 FROM purchase_discount_program AS p "
                "        WHERE p.購入_id = b.id), b.status::text, "
                "(SELECT row(t.rate, t.tax, t.rate_calculated)::text FROM purchase_tax AS t "
                " WHERE t.購入_id = b.id), b.total "
                "FROM 購入 AS b JOIN purchase_line AS l ON l.購入_id = b.id "
                "JOIN purchase_item AS i ON i.purchase_line_id = l.id "
                "WHERE i.個別資料_id = %s",
                (world["e"],),
            ).fetchall()
        assert by_hand == [
            ("usd", True, False, "in luggage", "(8.633,1.63,t)", Decimal("20.51"))
        ]

        # A book at ¥660 and a bag at ¥11.
        book = _isbn_of(stack, world["f"])
        page.select_option("#board-store", label=STORE)
        _scan_to_board(page, book)  # its want copy (D26)
        _price(page, world["f"]).fill("660")
        # No program covers the store: with the percentage blank, 「適用」
        # changes no line and asks for it; a discount is typed by hand.
        expect(plan).to_have_value("")
        page.click("#apply-discount")
        expect(percent).to_have_attribute("aria-invalid", "true")
        expect(percent).to_be_focused()
        book_discount = _board_line(page, world["f"]).locator("input.discount")
        expect(book_discount).to_have_value("")
        book_discount.fill("64")
        page.click("#add-other")
        bag = page.locator("#board-lines li[data-other]")
        bag.locator('[data-field="kind"]').select_option("bag")
        bag.locator('[data-field="label"]').fill("レジ袋（中）")
        bag.locator("input.price").fill("11")
        # Its own time: the board's "now" is to the second, and these steps can
        # run within the second of the last purchase here (購入_natural_key).
        page.fill("#board input[name=purchased_at]", "2026-12-04T15:00:00")
        expect(lines_sum).to_have_text("¥607")
        expect(home).not_to_be_checked()  # yen: in luggage by default
        # Numbered, with no plan: no ask (purchase-transaction-number D9).
        expect(member).to_be_hidden()
        number.fill("0123")
        page.click("#board button[type=submit]")
        expect(check).to_be_hidden()
        _await_status(page, stack, world["f"], "purchased")
        # "Two receipts in one second": a second bag at the same second,
        # numbered 0124, records too.
        page.select_option("#board-store", label=STORE)
        page.click("#add-other")
        twin = page.locator("#board-lines li[data-other]")
        twin.locator('[data-field="kind"]').select_option("bag")
        twin.locator('[data-field="label"]').fill("レジ袋（中）")
        twin.locator("input.price").fill("11")
        page.fill("#board input[name=purchased_at]", "2026-12-04T15:00:00")
        number.fill("0124")
        page.click("#board button[type=submit]")
        expect(check).to_be_hidden()
        # Its own confirmation, written once a sync finds it sent (D25). The
        # count of writes waiting already read 0 before the tap, so it can't
        # tell a sent receipt from one not yet counted.
        expect(page.locator("#board-recorded")).to_have_text(
            f"記録しました：{STORE} 12/4 15:00 · ¥11", timeout=15_000
        )
        expect(_pending(page)).to_have_text("0")
        with psycopg.connect(stack["dsn"]) as conn:
            numbered = conn.execute(
                "SELECT b.store_transaction_id FROM 購入 AS b "
                "JOIN 小売店 AS s ON b.小売店_id = s.id "
                "WHERE s.english_name = %s AND b.purchased_at = '2026-12-04 06:00+00' "
                "ORDER BY 1",
                (STORE,),
            ).fetchall()
        assert numbered == [("0123",), ("0124",)]
        with psycopg.connect(stack["dsn"]) as conn:
            at_store = conn.execute(
                "SELECT b.status::text, b.currency::text, l.line_number, l.price, "
                "i.個別資料_id IS NOT NULL, "
                "u.kind::text, u.label, u.quantity, "
                "(SELECT sum(d.amount) FROM purchase_line_discount AS d "
                " WHERE d.purchase_line_id = l.id), "
                "EXISTS (SELECT 1 FROM purchase_discount_program AS p "
                "        WHERE p.購入_id = b.id) "
                "FROM 購入 AS b JOIN 小売店 AS s ON b.小売店_id = s.id "
                "JOIN purchase_line AS l ON l.購入_id = b.id "
                "LEFT JOIN purchase_item AS i ON i.purchase_line_id = l.id "
                "LEFT JOIN purchase_line_uncatalogued AS u ON u.purchase_line_id = l.id "
                "WHERE s.english_name = %s ORDER BY b.id, l.line_number",
                (STORE,),
            ).fetchall()
        assert at_store == [
            (
                "in luggage",
                "jpy",
                1,
                Decimal("660.00"),
                True,
                None,
                None,
                None,
                Decimal("64.00"),
                False,
            ),
            (
                "in luggage",
                "jpy",
                2,
                Decimal("11.00"),
                False,
                "bag",
                "レジ袋（中）",
                1,
                None,
                False,
            ),
            # The twin bag, numbered 0124.
            (
                "in luggage",
                "jpy",
                1,
                Decimal("11.00"),
                False,
                "bag",
                "レジ袋（中）",
                1,
                None,
                False,
            ),
        ]
    finally:
        context.close()


OLD_CARD = f"{TITLE} Old card"
PLAN = f"{TITLE} Kinokuniya member"


def _assert_board_fits(page, form: str) -> None:
    """Phone widths (the owner's iPhone, 2026-12-20): every control of the open
    `form` inside its fieldset, the store menu wide enough to read, and nothing
    in the board wider than the viewport."""
    original = page.viewport_size
    try:
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 800})
            out = page.evaluate(
                """([form, width]) => {
                  const box = document.querySelector(form).getBoundingClientRect();
                  const outside = [...document.querySelectorAll(
                    `${form} input, ${form} select`)]
                    .filter((el) => el.getBoundingClientRect().right > box.right + 1)
                    .map((el) => el.name || el.id);
                  const board = document.querySelector("#board");
                  const wide = [board, ...board.querySelectorAll("*")]
                    .filter((el) => el.getBoundingClientRect().width > width)
                    .map((el) => el.outerHTML.slice(0, 60));
                  const store = document.querySelector("#board-store")
                    .getBoundingClientRect().width;
                  const time = document.querySelector("#board-when")
                    .getBoundingClientRect();
                  const currency = document.querySelector("#board-currency")
                    .getBoundingClientRect();
                  return {outside, wide, store, board: board.getBoundingClientRect().width,
                          timeRight: time.right, currencyLeft: currency.left};
                }""",
                [form, width],
            )
            names = page.eval_on_selector_all(
                f"{form} input, {form} select",
                "(els) => els.map((el) => el.getAttribute('name') ?? '')",
            )
            # iOS offers AutoFill Contact on a field whose name says "name".
            assert [n for n in names if "name" in n.lower()] == [], (form, names)
            assert out["outside"] == [], (form, width, out)
            assert out["wide"] == [], (form, width, out)
            # A store name needs most of a row, not a share beside the time.
            assert out["store"] >= 0.6 * out["board"], (form, width, out)
            # The time sits clear of the currency. On the owner's iPhone the
            # native control spilled under it (2026-12-20); the board now
            # shows the time as text (shop-checkout-polish D2), measured here.
            assert out["timeRight"] <= out["currencyLeft"], (form, width, out)
    finally:
        page.set_viewport_size(original)


def test_plan_form(stack, world, shop_signed_in):
    """Plans saved at the board, online, through save_discount_program
    (discount-plan D5): a new plan covering the board's store becomes its plan
    with its rate prefilled; a plan's rate set by 「編集」; a name already used
    is refused with the values kept; offline, nothing is saved."""
    page = shop_signed_in
    with psycopg.connect(stack["dsn"]) as conn:
        (us_store,) = conn.execute(
            "INSERT INTO 小売店 (english_name, country) VALUES (%s, 'us') RETURNING id",
            (US_STORE,),
        ).fetchone()
        (old,) = conn.execute(
            "INSERT INTO discount_program (name) VALUES (%s) RETURNING id", (OLD_CARD,)
        ).fetchone()
        conn.execute(
            "UPDATE 個別資料 SET status = 'in cart' WHERE id = %s", (world["a1"],)
        )
    _fresh(page)
    _open_board(page)
    page.select_option("#board-store", label=US_STORE)
    # A line's two money fields are captioned, not only aria-labelled
    # (2026-12-20): 価格 and 割引, and Price and Discount in English.
    line = _board_line(page, world["a1"])
    expect(line.locator("label.money-field span")).to_have_text(["価格", "割引"])
    _from_menu(page, '[data-lang="en"]')
    expect(line.locator("label.money-field span")).to_have_text(["Price", "Discount"])
    _from_menu(page, '[data-lang="ja"]')
    plan = page.locator("#board-plan")
    percent = page.locator("#discount-all input[name=discount_all_percent]")
    expect(plan).to_have_value("")

    # The two forms and the store menu fit a phone's width (2026-12-20).
    page.select_option("#board-store", label="新しい店…")
    expect(page.locator("#new-store")).to_be_visible()
    _assert_board_fits(page, "#new-store")
    page.click("#cancel-store")
    expect(page.locator("#board-store option:checked")).to_have_text(US_STORE)

    # A plan created at the board, in a sheet over the board, which stays in
    # place behind it (shop-checkout-polish: The sheet leaves the board in
    # place), with three lines on the board.
    form = page.locator("#plan-form")
    sheet = page.locator("#plan-sheet")
    name, rate = form.locator("[name=plan_title]"), form.locator("[name=plan_rate]")
    page.click("#add-other")
    page.click("#add-other")
    expect(page.locator("#board-lines > li")).to_have_count(3)
    # The line's place on the page, not in the viewport: a new line's focus
    # may scroll the page meanwhile. A sync's redraw may replace the line
    # between finding it and measuring it (a detached node measures 0 × 0):
    # measured again then.
    first_line = page.locator("#board-lines > li").first
    place = """(li) => { const r = li.getBoundingClientRect();
      return li.isConnected && r.width > 0
        ? [r.left + scrollX, r.top + scrollY, r.width, r.height] : null; }"""

    def placed():
        for _ in range(20):
            if (got := first_line.evaluate(place)) is not None:
                return got
            page.wait_for_timeout(100)
        raise AssertionError("the first line was never measured")

    before = placed()
    page.select_option("#board-plan", "new")
    expect(form).to_be_visible()
    assert sheet.evaluate("(d) => d.open && d.matches(':modal')")
    assert placed() == before
    # 「空欄で保存すると削除」 once, for every field it applies to (One
    # deletion note).
    expect(form.get_by_text("空欄で保存すると削除")).to_have_count(1)
    page.click("#plan-stores summary")  # opened, so the boxes are measured
    _assert_board_fits(page, "#plan-form")
    page.click("#plan-stores summary")
    name.fill(PLAN)
    rate.fill("10")
    # The stores are checkboxes under a summary that counts them (2026-12-20).
    summary = form.locator("#plan-stores summary")
    expect(summary).to_have_text("対象の店：なし")
    form.locator("#plan-stores summary").click()
    boxes = form.locator("#plan-stores input[type=checkbox]")
    assert boxes.count() >= 2
    boxes.nth(0).check()
    boxes.nth(1).check()
    expect(summary).to_have_text("対象の店：2店")
    boxes.nth(1).uncheck()
    expect(summary).to_have_text("対象の店：1店")
    boxes.nth(1).check()
    boxes.nth(0).uncheck()
    boxes.nth(1).uncheck()
    expect(summary).to_have_text("対象の店：なし")
    form.locator("#plan-stores label", has_text=US_STORE).locator("input").check()
    expect(summary).to_have_text("対象の店：1店")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    expect(plan.locator("option:checked")).to_have_text(f"{PLAN} (10%)")
    expect(percent).to_have_value("10")
    # The summary in English: the menu is behind the sheet, so the language
    # is changed with the sheet closed.
    _from_menu(page, '[data-lang="en"]')
    page.click("#edit-plan")
    expect(summary).to_have_text("Stores it covers: 1 store")
    form.locator("#plan-stores input[type=checkbox]:not(:checked)").first.check()
    expect(summary).to_have_text("Stores it covers: 2 stores")
    page.click("#cancel-plan")
    expect(form).to_be_hidden()
    _from_menu(page, '[data-lang="ja"]')

    # A plan's rate set: the old card, with no rate, chosen and edited; its
    # member number too (purchase-transaction-number D6), saved cleaned.
    page.select_option("#board-plan", label=OLD_CARD)
    expect(percent).to_have_value("")
    member = page.locator("#board-member")
    expect(member).to_be_hidden()
    # Closing keeps the board: a typed total stays through 「キャンセル」,
    # Escape and a tap outside the sheet.
    page.fill("#receipt", "1000")
    for close in ("cancel", "escape", "backdrop"):
        page.click("#edit-plan")
        expect(form).to_be_visible()
        if close == "cancel":
            page.click("#cancel-plan")
        elif close == "escape":
            page.keyboard.press("Escape")
        else:  # a tap outside the sheet
            box = sheet.bounding_box()
            page.mouse.click(box["x"] / 2, box["y"] + box["height"] / 2)
        expect(form).to_be_hidden()
        assert not sheet.evaluate("(d) => d.open")
        expect(page.locator("#receipt")).to_have_value(re.compile(r"1,000"))
    page.click("#edit-plan")
    expect(name).to_have_value(OLD_CARD)
    expect(rate).to_have_value("")
    card = form.locator("[name=plan_member]")
    expect(card).to_have_value("")
    rate.fill("8")
    card.fill("１２３４\u3000５６７８")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    expect(plan).to_have_value(str(old))
    expect(percent).to_have_value("8")
    expect(member).to_have_text("会員番号 1234 5678")

    def member_numbers():
        with psycopg.connect(stack["dsn"]) as conn:
            return conn.execute(
                "SELECT member_number FROM discount_program_member_number "
                "WHERE discount_program_id = %s",
                (old,),
            ).fetchall()

    assert member_numbers() == [("1234 5678",)]
    page.click("#edit-plan")
    expect(card).to_have_value("1234 5678")
    card.fill("")  # cleared: removed
    page.click("#save-plan")
    expect(form).to_be_hidden()
    expect(member).to_be_hidden()
    assert member_numbers() == []

    # A plan's notes entered (plan-fees D5): saved, shown again, and removed
    # when saved blank (the app always sends a string).
    def notes():
        with psycopg.connect(stack["dsn"]) as conn:
            return conn.execute(
                "SELECT notes FROM discount_program WHERE id = %s", (old,)
            ).fetchone()[0]

    page.click("#edit-plan")
    memo = form.locator("[name=plan_notes]")
    expect(memo).to_have_value("")
    memo.fill("card in wallet")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    assert notes() == "card in wallet"
    page.click("#edit-plan")
    expect(memo).to_have_value("card in wallet")
    memo.fill("")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    assert notes() is None

    # A plan name already used: refused, the values kept.
    page.select_option("#board-plan", "new")
    expect(name).to_have_value("")
    name.fill(PLAN)
    rate.fill("5")
    page.click("#save-plan")
    message = page.locator("#plan-message")
    expect(message).to_have_text("この名前のプランはもうあります")
    expect(name).to_have_value(PLAN)
    expect(rate).to_have_value("5")

    # Saving a plan offline: the form says so, and nothing is saved.
    page.context.set_offline(True)
    try:
        name.fill(f"{TITLE} Offline")
        page.click("#save-plan")
        expect(message).to_have_text("保存にはネットワークが必要です")
        expect(form).to_be_visible()
    finally:
        page.context.set_offline(False)
    page.click("#cancel-plan")
    expect(form).to_be_hidden()
    expect(plan).to_have_value(str(old))

    with psycopg.connect(stack["dsn"]) as conn:
        saved = conn.execute(
            "SELECT p.name, r.rate, array_agg(s.小売店_id ORDER BY s.小売店_id) "
            "FILTER (WHERE s.小売店_id IS NOT NULL) "
            "FROM discount_program AS p "
            "LEFT JOIN discount_program_rate AS r ON r.discount_program_id = p.id "
            "LEFT JOIN discount_program_store AS s ON s.discount_program_id = p.id "
            "WHERE p.name LIKE %s GROUP BY p.name, r.rate ORDER BY p.name",
            (f"{TITLE}%",),
        ).fetchall()
    assert saved == [
        (PLAN, Decimal("10.000"), [us_store]),
        (OLD_CARD, Decimal("8.000"), None),
    ]


FEE_PLAN = f"{TITLE} Kinokuniya fees"
LAPSED_PLAN = f"{TITLE} Lapsed card"
NO_FEE_PLAN = f"{TITLE} New card"


def _year_on(start: date) -> date:
    """The last day of a period starting `start`: one year on, less a day
    (plan-fees D3: a 02-29 start ends 02-28)."""
    try:
        end = start.replace(year=start.year + 1)
    except ValueError:
        end = date(start.year + 1, 3, 1)
    return end - timedelta(days=1)


def _slash(day: date) -> str:
    return day.strftime("%Y/%m/%d")


def _fees(stack, program: int) -> list[tuple]:
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            "SELECT period_start, period_end, currency::text, amount "
            "FROM discount_program_fee WHERE discount_program_id = %s "
            "ORDER BY period_start",
            (program,),
        ).fetchall()


def test_plan_fees(stack, world, shop_signed_in):
    """A plan's paid periods in the plan form (plan-fees D5): listed newest
    first under the current period's end, corrected, deleted, refused when
    they overlap (the row marked, the values kept), refused offline with no
    request, refused when changed on another device, and the first period
    added to a plan with none."""
    page = shop_signed_in
    today = date.today()
    day = lambda n: today + timedelta(days=n)  # noqa: E731
    with psycopg.connect(stack["dsn"]) as conn:
        (us_store,) = conn.execute(
            "INSERT INTO 小売店 (english_name, country) VALUES (%s, 'us') RETURNING id",
            (US_STORE,),
        ).fetchone()
        (store,) = conn.execute(
            "SELECT id FROM 小売店 WHERE english_name = %s", (STORE,)
        ).fetchone()
        programs = {}
        for name, covers in (
            (FEE_PLAN, us_store),
            (LAPSED_PLAN, store),
            (NO_FEE_PLAN, None),
        ):
            (programs[name],) = conn.execute(
                "INSERT INTO discount_program (name) VALUES (%s) RETURNING id", (name,)
            ).fetchone()
            if covers:
                conn.execute(
                    "INSERT INTO discount_program_store (discount_program_id, 小売店_id) "
                    "VALUES (%s, %s)",
                    (programs[name], covers),
                )
        conn.cursor().executemany(
            "INSERT INTO discount_program_fee "
            "(discount_program_id, period_start, period_end, currency, amount) "
            "VALUES (%s, %s, %s, %s, %s)",
            [
                (programs[FEE_PLAN], day(-400), day(-35), "usd", 52),
                (programs[FEE_PLAN], day(-34), day(330), "usd", 25),
                (programs[LAPSED_PLAN], day(-365), day(-1), "jpy", 1000),
            ],
        )
    fees, lapsed, none = (
        programs[FEE_PLAN],
        programs[LAPSED_PLAN],
        programs[NO_FEE_PLAN],
    )
    _fresh(page)
    _open_board(page)
    plan = page.locator("#board-plan")
    # The reload draws the cached snapshot first, whose 買物試験 Kinokuniya SF
    # is the last test's (another id, covered by its plan); the refresh then
    # drops it, and the store chosen with it. This world's plans are drawn in
    # the same pass as its stores, so wait for them before choosing one.
    expect(plan.locator(f'option[value="{fees}"]')).to_have_count(1)
    page.select_option("#board-store", label=US_STORE)
    expect(plan).to_have_value(str(fees))
    note = page.locator("#board-lapsed")
    expect(note).to_be_hidden()

    # The yen store's plan ended yesterday: the board notes it, keeps the plan
    # chosen and the percentage prefilled (D4), and follows the purchase date
    # (a date before the plan's first period shows nothing: "A purchase dated
    # before the first period").
    page.select_option("#board-store", label=STORE)
    expect(plan).to_have_value(str(lapsed))
    expect(note).to_have_text(f"会員期限切れ（{_slash(day(-1))}まで）")
    _assert_board_fits(page, "#board")
    expect(
        page.locator("#discount-all input[name=discount_all_percent]")
    ).to_have_value("")
    stamp = page.locator("#board [name=purchased_at]")
    stamped = stamp.input_value()
    stamp.fill(f"{day(-10).isoformat()}T12:00")
    expect(note).to_be_hidden()
    stamp.fill(f"{day(-400).isoformat()}T12:00")
    expect(note).to_be_hidden()
    stamp.fill(stamped)
    expect(note).to_be_visible()
    _from_menu(page, '[data-lang="en"]')
    expect(note).to_have_text(f"Membership lapsed (ended {_slash(day(-1))})")
    _from_menu(page, '[data-lang="ja"]')
    page.select_option("#board-plan", str(none))
    expect(note).to_be_hidden()
    page.select_option("#board-plan", str(lapsed))
    expect(note).to_be_visible()
    page.select_option("#board-store", label=US_STORE)
    page.select_option("#board-plan", str(fees))
    expect(note).to_be_hidden()

    # The periods listed, newest first, with the current one's end.
    form = page.locator("#plan-form")
    section = form.locator("#plan-fees")
    status = section.locator("#plan-fee-status")
    rows = section.locator("#plan-fee-list > li")
    periods = rows.locator(".period")
    page.click("#edit-plan")
    expect(section).to_be_visible()
    expect(status).to_have_text(f"有効期限 {_slash(day(330))}")
    expect(periods).to_have_text(
        [
            f"{_slash(day(-34))}〜{_slash(day(330))}　$25.00",
            f"{_slash(day(-400))}〜{_slash(day(-35))}　$52.00",
        ]
    )
    # The menu is behind the sheet: the language is changed with it closed.
    page.click("#cancel-plan")
    _from_menu(page, '[data-lang="en"]')
    page.click("#edit-plan")
    expect(status).to_have_text(f"Valid until {_slash(day(330))}")
    expect(rows.nth(0).locator("button.change")).to_have_text("Change")
    page.click("#cancel-plan")
    _from_menu(page, '[data-lang="ja"]')
    page.click("#edit-plan")

    # A mistaken period edited: $52.00 to $25.00. The form, with a row in
    # fields, fits a phone.
    older = rows.nth(1)
    older.locator("button.change").click()
    amount = older.locator("[name=fee_amount]")
    expect(amount).to_have_value("52.00")
    _assert_board_fits(page, "#plan-form")
    amount.fill("25")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    assert _fees(stack, fees) == [
        (day(-400), day(-35), "usd", Decimal("25.00")),
        (day(-34), day(330), "usd", Decimal("25.00")),
    ]

    # A mistaken period deleted.
    page.click("#edit-plan")
    older.locator("button.delete").click()
    expect(older).to_have_class(re.compile(r"\bdeleted\b"))
    expect(older.locator("button.delete")).to_have_text("削除を取り消す")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    assert _fees(stack, fees) == [(day(-34), day(330), "usd", Decimal("25.00"))]
    page.click("#edit-plan")
    expect(periods).to_have_count(1)

    # An overlapping period refused in the form: the row marked, its values
    # kept, nothing saved.
    section.locator("#add-plan-fee").click()
    added = rows.nth(0)
    start, end = added.locator("[name=fee_start]"), added.locator("[name=fee_end]")
    expect(start).to_have_value(day(331).isoformat())
    expect(end).to_have_value(_year_on(day(331)).isoformat())
    expect(added.locator("[name=fee_amount]")).to_have_value("25.00")
    start.fill(today.isoformat())
    end.fill(_year_on(today).isoformat())
    page.click("#save-plan")
    expect(added.locator(".fee-problem")).to_have_text("ほかの期間と重なっています")
    expect(start).to_have_attribute("aria-invalid", "true")
    expect(start).to_have_value(today.isoformat())
    expect(form).to_be_visible()
    assert _fees(stack, fees) == [(day(-34), day(330), "usd", Decimal("25.00"))]
    page.click("#cancel-plan")

    # Periods offline: listed, and an added one refused with no request.
    sent = []

    def count(route):
        sent.append(route.request.url)
        route.continue_()

    page.route("**/rest/v1/rpc/save_discount_program", count)
    page.context.set_offline(True)
    try:
        page.click("#edit-plan")
        expect(periods).to_have_count(1)
        section.locator("#add-plan-fee").click()
        page.click("#save-plan")
        expect(page.locator("#plan-message")).to_have_text(
            "保存にはネットワークが必要です"
        )
        expect(form).to_be_visible()
    finally:
        page.context.set_offline(False)
        page.unroute("**/rest/v1/rpc/save_discount_program", count)
    assert sent == []
    page.click("#cancel-plan")

    # A period changed on another device (here deleted behind the form's
    # back): the change is refused, and nothing is written.
    page.click("#edit-plan")
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "DELETE FROM discount_program_fee WHERE discount_program_id = %s", (fees,)
        )
    current = rows.nth(0)
    current.locator("button.change").click()
    current.locator("[name=fee_amount]").fill("30")
    page.click("#save-plan")
    expect(current.locator(".fee-problem")).to_have_text("ほかの端末で変更されました")
    expect(form).to_be_visible()
    assert _fees(stack, fees) == []
    page.click("#cancel-plan")
    page.click("#edit-plan")  # reopened from a fresh read
    expect(periods).to_have_count(0)
    expect(status).to_be_hidden()
    page.click("#cancel-plan")

    # A lapsed membership in the form: the yen store's plan, ended yesterday.
    page.select_option("#board-store", label=STORE)
    page.select_option("#board-plan", str(lapsed))
    page.click("#edit-plan")
    expect(status).to_have_text(f"会員期限切れ（{_slash(day(-1))}まで）")
    # Renewed: the next period, the same amount; the note goes and the plan
    # stays chosen.
    section.locator("#add-plan-fee").click()
    renewal = rows.nth(0)
    expect(renewal.locator("[name=fee_start]")).to_have_value(today.isoformat())
    expect(renewal.locator("[name=fee_end]")).to_have_value(_year_on(today).isoformat())
    expect(renewal.locator("[name=fee_amount]")).to_have_value("1000")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    expect(note).to_be_hidden()
    expect(plan).to_have_value(str(lapsed))

    # The first period: today to a year on, in the board's currency, no
    # amount; typed in full-width digits. Then changed to yen, typed with a
    # full-width comma.
    page.select_option("#board-store", label=US_STORE)
    page.select_option("#board-plan", str(none))
    page.click("#edit-plan")
    expect(status).to_be_hidden()
    expect(periods).to_have_count(0)
    section.locator("#add-plan-fee").click()
    first = rows.nth(0)
    expect(first.locator("[name=fee_start]")).to_have_value(today.isoformat())
    expect(first.locator("[name=fee_end]")).to_have_value(_year_on(today).isoformat())
    expect(first.locator("[name=fee_currency]")).to_have_value("usd")
    expect(first.locator("[name=fee_amount]")).to_have_value("")
    first.locator("[name=fee_amount]").fill("２５")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    assert _fees(stack, none) == [(today, _year_on(today), "usd", Decimal("25.00"))]
    page.click("#edit-plan")
    first.locator("button.change").click()
    first.locator("[name=fee_currency]").select_option("jpy")
    first.locator("[name=fee_amount]").fill("１，０００")
    page.click("#save-plan")
    expect(form).to_be_hidden()
    assert _fees(stack, none) == [(today, _year_on(today), "jpy", Decimal("1000.00"))]


# A phone (shop-checkout-polish), and the board's 日時 at a store in Japan.
PHONE = {"width": 390, "height": 844}
BOARD_OPENED = datetime(2026, 12, 24, 22, 21, 11, tzinfo=ZoneInfo("Asia/Tokyo"))


def test_board_reads_at_a_glance(
    stack, world, shop_signed_in, shop_aal2_context, webkit
):
    """The 会計 board at 390 px (spec client/shopping-pwa: The 会計 board reads
    at a glance): レシート番号 beside 割引プラン, 日時 as text in the app's
    language with the picker behind it, 「編集」 only with a saved plan, a
    copy's line drawn like its card, an ISBN-only line with Amazon's cover,
    and 「カゴから外す」 as an outlined button."""
    page = shop_signed_in
    with psycopg.connect(stack["dsn"]) as conn:
        (program,) = conn.execute(
            "INSERT INTO discount_program (name) VALUES (%s) RETURNING id", (PLAN,)
        ).fetchone()
        # 著作 A vol 1: a stored 書影 and シリーズ 一's 結合商標.
        conn.execute(
            "UPDATE 個別資料 SET status = 'in cart' WHERE id = %s", (world["a1"],)
        )
    page.set_viewport_size(PHONE)
    _fresh(page)
    expect(_card(page, world["a1"])).to_have_attribute("data-status", "in cart")
    _open_board(page)
    _scan_to_board(page, UNTRACKED)
    page.select_option("#board-store", label=STORE)

    # Receipt number and plan share a row, as 日時 and 通貨 do.
    boxes = page.evaluate(
        """() => Object.fromEntries(
          [["number", ".board-head label.receipt-number"], ["plan", ".board-head .plan"],
           ["when", ".board-head > .when"], ["currency", "#board-currency"]]
            .map(([k, sel]) => {
              const r = document.querySelector(sel).getBoundingClientRect();
              return [k, {top: r.top, bottom: r.bottom, left: r.left, right: r.right}];
            }))"""
    )

    def one_row(a, b):
        return (
            a["top"] < b["bottom"]
            and b["top"] < a["bottom"]
            and a["right"] <= b["left"]
        )

    assert one_row(boxes["when"], boxes["currency"]), boxes
    assert one_row(boxes["number"], boxes["plan"]), boxes

    # No plan, no 編集; a saved plan chosen shows it, enabled. Its place is
    # kept, so the plan menu keeps its width (D3).
    edit = page.locator("#edit-plan")
    menu_width = "(el) => el.getBoundingClientRect().width"
    page.select_option("#board-plan", "")
    expect(edit).to_be_hidden()
    without = page.locator("#board-plan").evaluate(menu_width)
    page.select_option("#board-plan", str(program))
    expect(edit).to_be_visible()
    expect(edit).to_be_enabled()
    assert page.locator("#board-plan").evaluate(menu_width) == without
    page.select_option("#board-plan", "")
    expect(edit).to_be_hidden()

    # A line reads like a card: the stored 書影 (not Amazon's image) and the
    # 結合商標, the title above the ISBN, in smaller and lighter type.
    line = _board_line(page, world["a1"])
    cover, mark = line.locator("img.cover"), line.locator("img.mark")
    expect(cover).to_have_count(1)
    expect(mark).to_have_count(1)
    expect(cover).to_have_attribute("src", re.compile(r"^blob:"))
    expect(line.locator(".amazon-tag")).to_have_count(0)
    expect(mark).to_have_attribute("src", re.compile(r"^blob:"))
    type_ = line.evaluate(
        """(li) => Object.fromEntries([".title", ".isbn"].map((sel) => {
          const el = li.querySelector(sel);
          const s = getComputedStyle(el);
          return [sel, {top: el.getBoundingClientRect().top,
                        size: parseFloat(s.fontSize), weight: Number(s.fontWeight)}];
        }))"""
    )
    assert type_[".title"]["top"] < type_[".isbn"]["top"], type_
    assert type_[".isbn"]["size"] < type_[".title"]["size"], type_
    assert type_[".isbn"]["weight"] < type_[".title"]["weight"], type_

    # An ISBN-only line the device has no 書影 for keeps Amazon's cover.
    isbn_line = page.locator(f'#board-lines li[data-isbn="{UNTRACKED}"]')
    expect(isbn_line.locator(".cover img")).to_have_attribute(
        "src", _amazon_url(UNTRACKED)
    )

    # An ISBN-only line whose ISBN the device holds a cached 書影 for (#525)
    # draws it with no request to Amazon's image: a second copy of a1's
    # volume, whose carted copy a1 has the stored cover.
    held = _isbn_of(stack, world["a1"])
    amazon_asked = []
    page.on(
        "request",
        lambda r: amazon_asked.append(r.url) if r.url == _amazon_url(held) else None,
    )
    # The fetched image is lazy and may be gone before the browser asks, so
    # also watch for the fetch node itself being drawn into the line.
    page.evaluate(
        """(isbn) => {
          window.__fetchedNodes = 0;
          new MutationObserver((records) => {
            for (const r of records) for (const n of r.addedNodes) {
              const li = n.matches?.(`li[data-isbn="${isbn}"]`) ? n : null;
              if (li?.querySelector("div.cover")) window.__fetchedNodes += 1;
            }
          }).observe(document.getElementById("board-lines"), {childList: true});
        }""",
        held,
    )
    _answering(page, accept=True)
    _scan_to_board(page, held)
    cached = page.locator(f'#board-lines li[data-isbn="{held}"]')
    expect(cached.locator("img.cover")).to_have_attribute("src", re.compile(r"^blob:"))
    expect(cached.locator("div.cover")).to_have_count(0)
    page.wait_for_timeout(300)
    assert amazon_asked == []
    assert page.evaluate("window.__fetchedNodes") == 0

    # The remove button: a visible border, and no underline.
    remove = line.locator("button.remove")
    expect(remove).to_have_text("カゴから外す")
    drawn = remove.evaluate(
        """(b) => { const s = getComputedStyle(b);
          return [parseFloat(s.borderTopWidth), s.borderTopStyle, s.textDecorationLine]; }"""
    )
    assert drawn[0] > 0 and drawn[1] != "none" and drawn[2] == "none", drawn

    # A time chosen in the picker: the native input lies over the text,
    # transparent and the text's size, so a tap on 「日時」 lands on the
    # control itself and opens its picker (D2); set here as the picker would.
    # Then the text follows, and the purchase is recorded at that time on the
    # store's clock.
    when = page.locator("#board-when")
    overlay = when.evaluate(
        """(out) => { const r = out.getBoundingClientRect();
          const input = document.querySelector("#board [name=purchased_at]");
          const i = input.getBoundingClientRect();
          const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          return {hit: hit === input, opacity: getComputedStyle(input).opacity,
                  same: [r.left, r.top, r.width, r.height].join() ===
                        [i.left, i.top, i.width, i.height].join()}; }"""
    )
    assert overlay == {"hit": True, "opacity": "0", "same": True}, overlay
    page.locator("#board [name=purchased_at]").focus()
    assert (
        when.evaluate("(out) => getComputedStyle(out).outlineStyle") != "none"
    )  # the focus shows on the text
    page.locator("#board [name=purchased_at]").evaluate(
        """(el) => { el.value = "2026-12-23T18:05";
          el.dispatchEvent(new Event("input", {bubbles: true}));
          el.dispatchEvent(new Event("change", {bubbles: true})); }"""
    )
    expect(when).to_have_text("12月23日（水）18:05")
    page.click("#board button[type=submit]")
    expect(page.locator("#board-recorded")).to_be_visible()
    _await_status(page, stack, world["a1"], "purchased")
    with psycopg.connect(stack["dsn"]) as conn:
        (at,) = conn.execute(
            "SELECT b.purchased_at FROM 購入 AS b JOIN 小売店 AS s ON s.id = b.小売店_id "
            "WHERE s.english_name = %s",
            (STORE,),
        ).fetchone()
    assert at == datetime(2026, 12, 23, 18, 5, tzinfo=ZoneInfo("Asia/Tokyo")), at

    # The date reads in the app's language: the board opened on 2026-12-24 at
    # 22:21:11 at the store in Japan. Its own context, so the fixed clock
    # stays out of the shared one; it never refreshes the shared session.
    context = _shop_context(
        webkit, stack, storage_state=shop_aal2_context.storage_state(), viewport=PHONE
    )
    try:
        clocked = context.new_page()
        clocked.goto(SHOP)
        _app_shown(clocked)
        expect(_card(clocked, world["d"])).to_be_visible()
        _open_board(clocked)
        context.route("**/auth/v1/token**", lambda route: route.abort())
        clocked.clock.set_fixed_time(BOARD_OPENED)
        clocked.select_option("#board-store", label=STORE)
        shown = clocked.locator("#board-when")
        expect(shown).to_have_text("12月24日（木）22:21")
        _from_menu(clocked, '[data-lang="en"]')
        expect(shown).to_have_text("Thu, Dec 24, 10:21 PM")
    finally:
        context.close()


def test_checkout_remove_line(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    _preset(page, "used")
    queued = world["c"]["queued"]
    _cart_button(page, queued).click()
    _await_status(page, stack, queued, "in cart")
    _open_board(page)
    line = _board_line(page, queued)
    expect(line).to_have_count(1)
    expect(line.locator("button.remove")).to_have_text("カゴから外す")
    line.locator("button.remove").click()
    expect(line).to_have_count(0)
    expect(_board_line(page, world["c"]["in cart"])).to_have_count(1)
    _await_status(page, stack, queued, "queued")
    # 「会計をクリア」 (D28): asks first; cancel keeps the board, OK empties
    # it and keeps the store and the plan.
    page.select_option("#board-store", label=STORE)
    page.select_option("#board-plan", "")
    _scan_to_board(page, UNTRACKED)
    page.click("#add-other")
    page.fill("#receipt", "1,000")
    page.fill("#tax", "90")
    page.locator("#board input[name=brought_home]").check()
    lines = page.locator("#board-lines li")
    expect(lines).to_have_count(3)
    asked = "入力中の会計をクリアしますか？カゴの本は元の状態に戻ります。"
    clear = page.get_by_role("button", name="会計をクリア")
    cancelled = _answering(page, accept=False)
    clear.click()
    page.wait_for_timeout(300)
    assert cancelled == [asked]
    expect(lines).to_have_count(3)
    expect(page.locator("#tax")).to_have_value("¥90")
    confirmed = _answering(page, accept=True)
    clear.click()
    expect(lines).to_have_count(0)
    assert confirmed == [asked]
    for field in ("#receipt", "#tax"):
        expect(page.locator(field)).to_have_value("")
    expect(page.locator("#board input[name=brought_home]")).not_to_be_checked()
    expect(page.locator("#board-store option:checked")).to_have_text(STORE)
    expect(page.locator("#board-plan")).to_have_attribute("data-touched", "1")
    expect(page.locator("#board-recorded")).to_be_hidden()
    _await_status(page, stack, world["c"]["in cart"], "want")


# Scan (plan Task 11) ------------------------------------------------------

# The fixture PNG (make_barcode_fixture.py) holds FIXTURE_ISBN's EAN-13 above
# a 192 price code; the tests put FIXTURE_ISBN on a world 体現形.
UNTRACKED = _isbn13("978400998888")  # no 体現形 or add has it
# A 日本図書コード as printed on a back cover (shop-read-printed-isbn).
PRINTED = "ISBN978-4-949999-16-8 C3000 ¥2000E"
PRINTED_ISBN = "9784949999168"

SCAN = """async ([name, args]) => (await import("/shop/scan.js"))[name](...args)"""
DETECT_FIXTURE = """async (b64) => {
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const bitmap = await createImageBitmap(new Blob([bytes], { type: "image/png" }));
  return (await import("/shop/scan.js")).detectFrame(bitmap);
}"""


def _scan(page, name: str, *args):
    return page.evaluate(SCAN, [name, list(args)])


def _open_scan(page) -> None:
    # The keyboard closed first: the scan button hides while a text field has
    # focus (spec client/shopping-pwa: Scanning starts from a floating button).
    page.evaluate("() => document.activeElement?.blur()")
    page.click("#scan-fab")
    expect(page.locator("#isbn-input")).to_be_visible()


def _set_isbn(stack, copy_id: int, isbn: str) -> str:
    """Gives the copy's 体現形 `isbn`; returns it."""
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 体現形 SET isbn = %s "
            "WHERE id = (SELECT 体現形_id FROM 個別資料 WHERE id = %s)",
            (isbn, copy_id),
        )
    return isbn


# The ISBN field's selection, as [start, end].
CARET = """() => {
  const el = document.getElementById("isbn-input");
  return [el.selectionStart, el.selectionEnd];
}"""


def _type_isbn(page, text: str) -> None:
    page.fill("#isbn-input", text)
    page.press("#isbn-input", "Enter")


def test_scan_wanted_online(stack, world, shop_signed_in):
    """Also scenario (client/shopping-pwa: Cards show every value in full)
    Standing alone: the scan result's card for a 特装版 copy names its
    出版社, its シリーズ and 「特装版」; and once in the cart, its card says so
    on the button only."""
    page = shop_signed_in
    requested = []
    page.on("request", lambda request: requested.append(request.url))
    _set_isbn(stack, world["a1"], FIXTURE_ISBN)
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 体現形 SET 版表示 = '特装版' "
            "WHERE id = (SELECT 体現形_id FROM 個別資料 WHERE id = %s)",
            (world["a1"],),
        )
    _fresh(page)  # the snapshot's shop_copy has the ISBN
    _open_scan(page)
    png = base64.b64encode(FIXTURE_PNG.read_bytes()).decode()
    # Both codes are in the frame; only the 978 one comes back.
    assert PRICE_CODE.startswith("192")
    # WebKit has no native BarcodeDetector: the ponyfill reads the vendored
    # wasm, never jsDelivr's.
    with page.expect_request(f"{SHOP}vendor/zxing_reader.wasm"):
        assert page.evaluate(DETECT_FIXTURE, png) == [FIXTURE_ISBN]
    with page.expect_request(re.compile(r"/rest/v1/rpc/isbn_lookup")):
        _scan(page, "handleCodes", [FIXTURE_ISBN])
        _scan(page, "handleCodes", [FIXTURE_ISBN])
    result = page.locator("#scan-result")
    expect(result).to_have_attribute("data-kind", "listed")
    expect(result).to_have_attribute("data-status", "want")
    expect(page.locator("#message")).to_be_hidden()  # no camera is no error
    # One ISBN on a scan result: the card's. The band names 買いたい, so the
    # card doesn't (shop-scan-verdict D4; a card's status as text, with no
    # border or background, is test_scan_verdicts'); 「カゴに入れる」 is the
    # button (#333).
    expect(result.locator("article.card")).to_have_count(1)
    assert (result.text_content() or "").replace("-", "").count(FIXTURE_ISBN) == 1
    expect(result.locator(".verdict")).to_have_text("買いたい")
    expect(result.locator("article.card .status")).to_have_count(0)
    assert (result.text_content() or "").count("買いたい") == 1
    alone = result.locator("article.card")
    expect(alone.locator(".edition")).to_have_text("特装版")
    expect(alone.locator(".imprint")).to_contain_text(PUBLISHER)
    expect(alone.locator(".imprint")).to_contain_text(SERIES_1)
    # Scanning loads no text recognition (shop-read-printed-isbn): its
    # control is offered, its panel stays hidden, nothing of it was fetched.
    expect(page.get_by_role("button", name="文字で読む")).to_be_visible()
    expect(page.locator("#text-read")).to_be_attached()
    expect(page.locator("#text-read")).to_be_hidden()
    assert not [url for url in requested if "/vendor/ocr/" in url]
    _cart_from_result(page, stack, result, world["a1"])
    expect(alone.locator(".status")).to_have_count(0)  # in the cart: the button says it


# The owned copies' line (shop-scan-verdict D3), by language.
OWNED_COPIES = {"ja": "本棚 ×2 · 箱詰", "en": "Shelved ×2 · Boxed"}


def _owned_copies(page, lang: str) -> None:
    """The owned result's copies line under its band, whole on one line, at
    320 and 390 px."""
    result = page.locator("#scan-result")
    copies = result.locator(".owned-copies")
    expect(copies).to_have_text(OWNED_COPIES[lang])
    children = result.evaluate(RESULT_CHILDREN)
    assert children[0] == "verdict" and "owned-copies" in children, children
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 844})
        (box,) = _controls(page, ".owned-copies", "#scan-result")
        assert box["lines"] == 1 and not box["wide"], (width, lang, box)
    page.set_viewport_size(SHOP_VIEWPORT)


# Owned results' images (triage-layout D9) -----------------------------------

SERIES_3 = f"{TITLE}レーベル三"

# navigator.storage.persist() calls, counted in sessionStorage "persisted".
# On the prototype: WebKit ignores a method set on navigator.storage itself
# (checked 2026-12-22).
PERSIST_SPY = """(() => {
  if (!self.StorageManager) return;
  StorageManager.prototype.persist = async () => {
    sessionStorage.setItem("persisted", String(Number(sessionStorage.getItem("persisted") ?? 0) + 1));
    return true;
  };
})()"""

# An estimate with no room left (spec: Not enough room).
NO_ROOM = """(() => {
  if (self.StorageManager) {
    StorageManager.prototype.estimate = async () => ({ quota: 1000, usage: 1000 });
  }
})()"""


def _owned_with_images(stack) -> dict:
    """著作 G in a new シリーズ 三 (a PNG mark), volumes 1 and 2, each with a
    main 書影 (a PNG) and one shelved copy. Cleaned by _clear_world (its
    titles are TITLE…). Returns each volume's ISBN and the image keys."""
    with psycopg.connect(stack["dsn"]) as conn:
        publisher = _publisher(conn, PUBLISHER, "Kaimono")
        (series,) = conn.execute(
            "INSERT INTO シリーズ (出版社_id, name, 読み) "
            "VALUES (%s, %s, 'カイモノサン') RETURNING id",
            (publisher, SERIES_3),
        ).fetchone()
        build = _Builder(conn)
        build.isbns = 900  # clear of the world's 97840099…
        work = build.work(f"{TITLE}G")
        out = {}
        for volume in ("1", "2"):
            copy_id, manifestation = build.copy(
                work, volume, publisher, "shelved", series
            )
            cover = f"shop-test/G-{manifestation}.png"
            _upload(stack, "cover_image", cover, _png(), "image/png")
            conn.execute(
                "INSERT INTO 書影 (体現形_id, image_path, image_mime, is_main) "
                "VALUES (%s, %s, 'image/png', true)",
                (manifestation, cover),
            )
            out[f"isbn{volume}"] = _isbn_of_manifestation(conn, manifestation)
            out[f"cover{volume}"] = cover
        mark = f"shop-test/{series}.png"
        _upload(stack, "composite_mark", mark, _png(16, 16), "image/png")
        conn.execute(
            "INSERT INTO 結合商標 (シリーズ_id, image_path, image_mime) "
            "VALUES (%s, %s, 'image/png')",
            (series, mark),
        )
        out["mark"] = mark
    return out


def _isbn_of_manifestation(conn, manifestation: int) -> str:
    return conn.execute(
        "SELECT isbn FROM 体現形 WHERE id = %s", (manifestation,)
    ).fetchone()[0]


# Every text the image line shows, in order, from the page's start (fix
# round 1: the owner sees the fill count up and end).
IMAGES_SEEN = """(() => {
  window.__imagesSeen = [];
  document.addEventListener("DOMContentLoaded", () => {
    const line = document.getElementById("images");
    new MutationObserver(() => {
      if (!line.hidden) window.__imagesSeen.push(line.textContent);
    }).observe(line, { childList: true, characterData: true, subtree: true, attributes: true });
  });
})()"""


def _images_run(page) -> None:
    """Taps 同期 and waits until a whole images run, owned pass included, has
    ended (app.js counts them on #images' data-runs)."""
    runs = page.evaluate(
        "() => Number(document.getElementById('images').dataset.runs ?? 0)"
    )
    _from_menu(page, "#send")
    page.wait_for_function(
        "(n) => Number(document.getElementById('images').dataset.runs ?? 0) > n",
        arg=runs,
    )


def _held(page):
    return page.locator("#scan-result article.card.held")


def _await_keys(page, wanted, timeout_s: float = 20) -> list:
    """IMAGE_KEYS once every key in `wanted` is in it."""
    deadline = time.monotonic() + timeout_s
    while True:
        keys = page.evaluate(IMAGE_KEYS)
        if set(wanted) <= set(keys) or time.monotonic() > deadline:
            return keys
        page.wait_for_timeout(250)


def test_owned_result_images(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: An owned result shows its cover and
    mark) Owned, online; Owned, offline, not saved; Owned, offline, saved;
    (Owned covers are kept on the device) Not started by itself; Saved after
    a sync; Resumed after a reload. And shop-doujinshi-covers' (検索's owned
    and add matches show a cover) Owned match, online; Owned match, offline,
    not saved; Add match, online; Add match, offline."""
    page = shop_signed_in
    page.add_init_script(PERSIST_SPY)
    page.add_init_script(IMAGES_SEEN)
    g = _owned_with_images(stack)
    early = []  # every request, from before the first load of this world
    page.on("request", lambda request: early.append(request.url))
    keys = {name: f"cover_image/{g[name]}" for name in ("cover1", "cover2")}
    keys["mark"] = f"composite_mark/{g['mark']}"
    result = page.locator("#scan-result")
    _fresh(page)
    # 1. Online: the cover first, the mark last, in a card under the band.
    _open_scan(page)
    _type_isbn(page, g["isbn1"])
    expect(result).to_have_attribute("data-kind", "owned")
    held = _held(page)
    expect(held.locator("img.cover")).to_have_count(1)
    expect(held.locator("img.mark")).to_have_count(1)
    assert held.evaluate("(c) => c.firstElementChild.matches('img.cover')")
    assert held.evaluate("(c) => c.lastElementChild.matches('img.mark')")
    assert result.evaluate("(r) => r.firstElementChild.matches('.verdict')")
    held.locator("img.cover").click()
    expect(page.locator("#full")).to_be_visible()
    page.locator("#full").click()
    expect(page.locator("#full")).to_be_hidden()
    # Not started by itself: after a whole images run, no owned cover is
    # stored, and G2's, never shown, was never asked for.
    _images_run(page)
    stored = page.evaluate(IMAGE_KEYS)
    assert f"cover_image/shop-test/{_a1_manifestation(stack, world)}.png" in stored
    assert not {keys["cover1"], keys["cover2"]} & set(stored), stored
    assert not [u for u in early if g["cover2"] in u], early
    # shop-doujinshi-covers: 検索's matches. Owned match, online: G1's cover
    # on the left, the mark on the right, neither saved. Add match, online: a
    # queued add with a 978 ISBN shows Amazon's image (the host routed here).
    # An owned match with no stored 書影 (D, shelved here) shows Amazon's,
    # sized as on a card (review I1).
    hosted = []
    bare_isbn = _isbn_of(stack, world["d"])

    def host(route):
        hosted.append(route.request.url)
        if route.request.url in (_amazon_url(COVERED), _amazon_url(bare_isbn)):
            route.fulfill(
                body=FIXTURE_COVER.read_bytes(),
                content_type="image/jpeg",
                headers=COVER_CORS,
            )
        else:
            _placeholder(route)

    page.route(COVER_ROUTE, host)
    with psycopg.connect(stack["dsn"]) as conn:
        (add_op,) = conn.execute(
            "INSERT INTO shop_add (op_id, isbn, title) VALUES (gen_random_uuid(), %s, %s) "
            "RETURNING op_id",
            (COVERED, f"{TITLE}G追加"),
        ).fetchone()
        conn.execute(
            "UPDATE 個別資料 SET status = 'shelved' WHERE id = %s", (world["d"],)
        )
    _images_run(page)  # the snapshot now holds the add and D's holding
    _open_search(page)
    page.fill("#search-input", f"{TITLE}G")
    owned_match = page.locator(
        '#search-results li[data-source="owned"]', has_text=f"{TITLE}G 1"
    )
    expect(owned_match).to_be_visible()
    expect(owned_match.locator("img.cover")).to_have_count(1)
    expect(owned_match.locator("img.mark")).to_have_count(1)
    assert owned_match.evaluate("(li) => li.firstElementChild.matches('img.cover')")
    assert owned_match.evaluate("(li) => li.lastElementChild.matches('img.mark')")
    status_online = owned_match.locator(".status").text_content()
    page.fill("#search-input", f"{TITLE}D")
    bare = page.locator('#search-results li[data-source="owned"]', has_text=f"{TITLE}D")
    box = bare.locator(".cover-box")
    expect(box.locator("img.cover")).to_be_visible()
    expect(box.locator("img.amazon-mark")).to_be_visible()
    width = "(el) => el.getBoundingClientRect().width"
    assert box.evaluate(width) == 52
    assert box.locator("img.amazon-mark").evaluate(width) == 16
    box.locator("img.cover").click()
    expect(page.locator("#full")).to_be_visible()
    page.locator("#full").click()
    expect(page.locator("#full")).to_be_hidden()
    page.fill("#search-input", f"{TITLE}G")
    add_match = page.locator(f'#search-results li[data-op-id="{add_op}"]')
    expect(add_match).to_be_visible()
    expect(add_match.locator(".cover img")).to_be_visible()
    for _ in range(50):  # the img is shown before its request is routed
        if _amazon_url(COVERED) in hosted:
            break
        page.wait_for_timeout(100)
    assert _amazon_url(COVERED) in hosted
    assert not {keys["cover1"], keys["mark"]} & set(page.evaluate(IMAGE_KEYS))
    _open_scan(page)
    # 2. Offline, not saved: no image, no placeholder; band, title and ISBN.
    page.context.set_offline(True)
    try:
        _type_isbn(page, UNTRACKED)
        expect(result).to_have_attribute("data-isbn", UNTRACKED)
        _type_isbn(page, g["isbn1"])
        expect(result).to_have_attribute("data-kind", "owned")
        expect(result.locator(".verdict")).to_have_text("所蔵済み")
        expect(held.locator(".title")).to_have_text(f"{TITLE}G 1")
        expect(held.locator(".isbn")).to_have_count(1)
        expect(held).to_have_attribute("data-images", "settled")
        expect(result.locator("img")).to_have_count(0)
        assert held.evaluate("(c) => [...c.children].map((e) => e.className)") == [
            "body"
        ]
        # Owned match, offline, not saved; Add match, offline: no image, no
        # placeholder on the owned match, its title and status as online; no
        # request for the add's image, and no image in its box.
        asked_before = len(hosted)
        _open_search(page)
        page.fill("#search-input", "")
        page.fill("#search-input", f"{TITLE}G")
        expect(owned_match.locator(".title")).to_have_text(f"{TITLE}G 1")
        expect(owned_match.locator(".status")).to_have_text(status_online)
        expect(add_match).to_be_visible()
        expect(owned_match.locator("img, .cover")).to_have_count(0)
        expect(add_match.locator("img")).to_have_count(0)
        page.wait_for_timeout(500)
        assert len(hosted) == asked_before, hosted
        _open_scan(page)
    finally:
        page.context.set_offline(False)
    page.unroute(COVER_ROUTE, host)
    # 3. 表紙を保存, with G2's cover failing: persist() asked; G1's cover and
    # the mark saved, not G2's.
    fail_g2 = re.compile(rf"/storage/v1/.*/cover_image/{re.escape(g['cover2'])}")

    def fail(route):
        route.fulfill(status=500, body="")

    persisted = "() => Number(sessionStorage.getItem('persisted') ?? 0)"
    before = page.evaluate(persisted)  # boot asks once already
    page.route(fail_g2, fail)
    start = page.evaluate("() => window.__imagesSeen.length")
    try:
        _from_menu(page, "#save-covers")
        stored = _await_keys(page, [keys["cover1"], keys["mark"]])
        assert {keys["cover1"], keys["mark"]} <= set(stored), stored
        assert keys["cover2"] not in stored
        assert page.evaluate(persisted) == before + 1
        # The image line counted up, then said one is left for the next sync.
        # (Other tests' marks the snapshot names may be among them.) This
        # run's own line, the first such after the tap: a later run, such as
        # the `online` sync's from step 2, sets 「画像 0 / 1 …」 with only
        # G2's cover left (#453).
        partial = re.compile(r"^画像 (\d+) / (\d+) を保存（残りは次の同期で）$")
        page.wait_for_function(
            """([start, pattern]) => window.__imagesSeen.slice(start)
              .some((text) => new RegExp(pattern).test(text))""",
            arg=[start, partial.pattern],
        )
        seen = page.evaluate("(start) => window.__imagesSeen.slice(start)", start)
        line = next(text for text in seen if partial.match(text))
        saved, total = map(int, partial.match(line).groups())
        assert saved == total - 1 >= 2, (saved, total)
        assert f"画像を保存中 0 / {total}" in seen, seen
        assert f"画像を保存中 {saved} / {total}" in seen, seen
    finally:
        page.unroute(fail_g2, fail)
    # Resumed after a reload; saved after a sync: G2's cover, and no second
    # request for G1's cover or the mark.
    asked = []
    page.on("request", lambda request: asked.append(request.url))
    page.reload()
    _app_shown(page)
    _images_run(page)
    stored = page.evaluate(IMAGE_KEYS)
    assert keys["cover2"] in stored, stored
    # Saving, then done: the owner can leave Wi-Fi.
    seen = page.evaluate("() => window.__imagesSeen")
    assert "画像を保存中 0 / 1" in seen, seen
    assert seen.index("画像をすべて保存しました（1）") > seen.index(
        "画像を保存中 0 / 1"
    ), seen
    assert not [u for u in asked if g["cover1"] in u or g["mark"] in u], asked
    # 4. Offline, saved: both from the device.
    page.context.set_offline(True)
    try:
        _open_scan(page)
        _type_isbn(page, g["isbn1"])
        expect(result).to_have_attribute("data-kind", "owned")
        for kind in ("cover", "mark"):
            expect(held.locator(f"img.{kind}")).to_have_attribute(
                "src", re.compile("^blob:")
            )
    finally:
        page.context.set_offline(False)


def _a1_manifestation(stack, world) -> int:
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            "SELECT 体現形_id FROM 個別資料 WHERE id = %s", (world["a1"],)
        ).fetchone()[0]


def test_owned_covers_no_room(stack, world, shop_signed_in):
    """Scenario (client/shopping-pwa: Owned covers are kept on the device) Not
    enough room: nothing saved, the storage line says so in the error colour,
    and the result's cover comes from the network."""
    page = shop_signed_in
    page.add_init_script(NO_ROOM)
    g = _owned_with_images(stack)
    _fresh(page)
    _from_menu(page, "#save-covers")
    _open_menu(page)
    storage = page.locator("#storage")
    expect(storage).to_have_text(re.compile(r" · 空き容量が足りません$"))
    for _, t in _schemes(page):
        _paints(storage, color=t["error"])
    page.emulate_media(color_scheme="no-preference")
    page.keyboard.press("Escape")
    stored = page.evaluate(IMAGE_KEYS)
    assert not [k for k in stored if "/shop-test/G-" in k], stored
    _open_scan(page)
    _type_isbn(page, g["isbn1"])
    expect(_held(page).locator("img.cover")).to_have_attribute(
        "src", re.compile("^blob:")
    )
    assert not [k for k in page.evaluate(IMAGE_KEYS) if "/shop-test/G-" in k]


def test_typed_isbn_owned_offline(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: An owned result says what is owned)
    Two on the shelf, one in a box (online, in Japanese); Owned copies offline (the same
    ISBN typed with no network, in Japanese and in English)."""
    page = shop_signed_in
    shelved = world["d"]
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'shelved' WHERE id = %s", (shelved,))
        (isbn,) = conn.execute(
            "SELECT t.isbn FROM 体現形 AS t JOIN 個別資料 AS c ON c.体現形_id = t.id "
            "WHERE c.id = %s",
            (shelved,),
        ).fetchone()
    _add_copy(stack, shelved, "boxed")
    _add_copy(stack, shelved, "shelved")
    _fresh(page)
    _shows(page, [world["e"]], [shelved])  # the snapshot holds this world
    # Full-width digits, hyphenated as printed: ９７８-４-００９９-…
    wide = "".join(chr(ord(d) + 0xFEE0) for d in isbn)
    typed = f"{wide[:3]}-{wide[3]}-{wide[4:8]}-{wide[8:12]}-{wide[12]}"
    result = page.locator("#scan-result")
    _open_scan(page)
    with page.expect_request(re.compile(r"/rest/v1/rpc/isbn_lookup")):
        _type_isbn(page, isbn)
    expect(result).to_have_attribute("data-kind", "owned")
    _owned_copies(page, "ja")
    page.context.set_offline(True)
    try:
        # Another result first, so the owned one is drawn offline anew.
        _type_isbn(page, UNTRACKED)
        expect(result).to_have_attribute("data-isbn", UNTRACKED)
        _type_isbn(page, typed)
        expect(result).to_have_attribute("data-isbn", isbn)
        expect(result).to_have_attribute("data-kind", "owned")
        _owned_copies(page, "ja")
        _from_menu(page, '[data-lang="en"]')
        _from_menu(page, '[data-menu="list"]')
        _open_scan(page)
        _type_isbn(page, typed)
        _owned_copies(page, "en")
        _from_menu(page, '[data-lang="ja"]')
        _from_menu(page, '[data-menu="list"]')
        _open_scan(page)
        _type_isbn(page, typed)
        expect(result.locator("button.cart")).to_have_count(0)
        expect(result.locator("button.cart-owned")).to_have_count(1)
        for _, t in _schemes(page):  # outlined in the accent, as a card's (D5)
            owned_cart = result.locator("button.cart-owned")
            assert style(owned_cart)["background"] == "rgba(0, 0, 0, 0)"
            _paints(owned_cart, border=t["accent-text"], color=t["accent-text"])
        page.emulate_media(color_scheme="no-preference")
        # A 日本図書コード pasted (or put by Live Text) into the field while it
        # holds just 9784: one insertion replaces the 9784, and the ISBN is
        # found in the text (shop-read-printed-isbn D3).
        field = page.locator("#isbn-input")
        expect(field).to_have_value("9784")
        field.focus()
        page.keyboard.insert_text(PRINTED)
        expect(field).to_have_value(PRINTED)
        field.press("Enter")
        expect(result).to_have_attribute("data-isbn", PRINTED_ISBN)
        # Only an insertion outside a composition replaces the 9784: an undo
        # and an IME's marked text are left as they are (review, Minors 3, 4).
        assert page.evaluate(NOT_INSERTIONS) == ["978412", "978412"]
    finally:
        page.context.set_offline(False)


def test_price_barcode_hint(shop_signed_in):
    page = shop_signed_in
    _open_scan(page)
    _scan(page, "handleCodes", ["1920979006001"])
    _scan(page, "handleCodes", ["1920979006001"])
    expect(page.locator("#scan-hint")).to_have_text(
        "上段のバーコードをスキャンしてください"
    )
    expect(page.locator("#scan-result")).to_have_count(0)


# The add's statuses (shop-scan-verdict D5), by language.
ADD_STATUSES = {
    "ja": ["買いたい", "購入保留中", "調査中"],
    "en": ["Want", "Queued", "Research"],
}


def test_untracked_offers_add(shop_signed_in):
    """Scenario (client/shopping-pwa: An add's status is a segmented
    control) The choice and the add, at 320 and 390 px, in Japanese and in
    English."""
    page = shop_signed_in
    _open_scan(page)
    field = page.locator("#isbn-input")
    # #279: the field starts as 9784, the caret after it.
    expect(field).to_have_value("9784")
    field.focus()
    assert page.evaluate(CARET) == [4, 4]
    assert UNTRACKED.startswith("9784")
    field.press_sequentially(UNTRACKED[4:])
    field.press("Enter")
    result = page.locator("#scan-result")
    expect(result).to_have_attribute("data-kind", "untracked")
    expect(result.get_by_role("button", name="追加", exact=True)).to_be_visible()
    # Ready for the next ISBN: 9784 again, the caret after it.
    expect(field).to_have_value("9784")
    assert page.evaluate(CARET) == [4, 4]
    # The × empties it, for a 979 ISBN or a magazine code.
    page.get_by_role("button", name="ISBNを消す").click()
    expect(field).to_have_value("")
    expect(field).to_be_focused()
    choice = result.locator(".add-status")
    try:
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            for lang in ("ja", "en"):
                where = (width, lang)
                _from_menu(page, f'[data-lang="{lang}"]')
                _from_menu(page, '[data-menu="list"]')
                _open_scan(page)
                _type_isbn(page, UNTRACKED)
                expect(result).to_have_attribute("data-kind", "untracked")
                expect(choice).to_have_count(1)
                expect(choice).to_have_class(re.compile(r"\bsegmented\b"))
                statuses = choice.locator("button")
                expect(statuses).to_have_text(ADD_STATUSES[lang])
                expect(choice.locator('button[aria-pressed="true"]')).to_have_attribute(
                    "data-status", "want"
                )
                # One row, each on one line.
                boxes = page.evaluate(BOXES, "#scan-result .add-status button")
                assert len({round(box[0]) for box in boxes}) == 1, (where, boxes)
                _one_line(page, "button", where, "#scan-result .add-status")
                # 「追加」 the only filled control, the result's width.
                filled = page.evaluate(FILLED_CONTROLS, "#scan-result")
                assert filled == ["add primary"], (where, filled)
                add, row = (
                    page.evaluate(BOXES, sel)[0]
                    for sel in ("#scan-result button.add", "#scan-result .add-status")
                )
                assert abs((add[3] - add[2]) - (row[3] - row[2])) < 1, (where, add, row)
    finally:
        _from_menu(page, '[data-lang="ja"]')
        page.set_viewport_size(SHOP_VIEWPORT)


def _add_copy(stack, copy_id: int, status: str) -> int:
    """A new copy of `copy_id`'s 体現形 with `status`; returns its id."""
    with psycopg.connect(stack["dsn"]) as conn:
        (new,) = conn.execute(
            "INSERT INTO 個別資料 (体現形_id, status) "
            "SELECT 体現形_id, %s FROM 個別資料 WHERE id = %s RETURNING id",
            (status, copy_id),
        ).fetchone()
    return new


# --fill, the grey verdict bands' fill (shop.css; pinned by test_app_theme).
FILL = {"light": "#efeeea", "dark": "#2c2c31"}
# --sheet, the scan result's sheet (D7): the card's white in light; in dark,
# lighter than the page and the cards (owner, Gate 4, 2026-12-22).
SHEET = {"light": "#ffffff", "dark": "#242428"}

# The result's children, by class (the card's is "card").
# A no-card result's lines are inside its card (article.card.held .body,
# triage-layout D9), and are read as the result's own.
RESULT_CHILDREN = """(r) => [...r.children]
  .flatMap((c) => (c.matches("article.card.held") ? [...c.querySelector(".body").children] : [c]))
  .map((c) => c.classList[0] ?? c.tagName)"""

# Each verdict's word by language (the app's labels).
VERDICTS = {
    "ja": {
        "owned": "所蔵済み",
        "want": "買いたい",
        "cart": "カゴの中",
        "untracked": "未登録",
        "known": "記録あり（リスト外）",
    },
    "en": {
        "owned": "Owned",
        "want": "Want",
        "cart": "In cart",
        "untracked": "Not tracked",
        "known": "In the database, not on a list",
    },
}

# A verdict word drawn up to 8% wider, as a fallback font (Linux's) may draw
# it: the longest, English knownOnly at 320 px, fits SF by about 4 px (review
# I1).
WIDER_WORD = "#scan-result > .verdict span { letter-spacing: 0.08em; }"

# Whether the band's word is drawn whole: inside the band, which overflows
# nothing (the sheet clips what does).
WORD_WHOLE = """(b) => {
  const word = b.querySelector("span").getBoundingClientRect();
  const band = b.getBoundingClientRect();
  return word.right <= band.right + 0.5 && b.scrollWidth <= b.clientWidth;
}"""


def test_scan_verdicts(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: A scan's result leads with its
    verdict) Owned; Wanted; In the cart at the till; Untracked; Told apart
    without colour; and (Buttons share one size; statuses are labels) A
    card's status and its cart button. At 320 and 390 px, in Japanese and in
    English; the bands' fills, and the sheet's (lighter in dark: owner, Gate
    4), in both themes. One world: an owned volume, a
    volume with a `want` and a `queued` copy, one with a copy in the cart and
    a `want` one, a 体現形 with no copy (記録あり（リスト外）, the longest
    word, never clipped: review I1), and an untracked ISBN."""
    page = shop_signed_in
    owned, wanted, carted = world["d"], world["a1"], world["c"]["in cart"]
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'shelved' WHERE id = %s", (owned,))
    queued = _add_copy(stack, wanted, "queued")
    cart_want = _add_copy(stack, carted, "want")
    known = _isbn13("978400997001")
    with psycopg.connect(stack["dsn"]) as conn:  # a second 体現形 of E 1, no copy
        conn.execute(
            "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示) "
            "SELECT 巻_id, キャリア種別, %s, 出版社_id, 版表示 FROM 体現形 "
            "WHERE id = (SELECT 体現形_id FROM 個別資料 WHERE id = %s)",
            (known, world["e"]),
        )
    isbns = {
        "owned": _isbn_of(stack, owned),
        "want": _isbn_of(stack, wanted),
        "cart": _isbn_of(stack, carted),
        "untracked": UNTRACKED,
        "known": known,
    }
    _fresh(page)
    _shows(page, [wanted, cart_want], [owned])  # the snapshot holds this world
    result = page.locator("#scan-result")
    band = result.locator(".verdict")
    try:
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            for lang in ("ja", "en"):
                _from_menu(page, f'[data-lang="{lang}"]')
                _from_menu(page, '[data-menu="list"]')  # the scan button shows there
                _open_scan(page)
                for case, isbn in isbns.items():
                    where = (width, lang, case)
                    _type_isbn(page, isbn)
                    expect(result).to_have_attribute("data-isbn", isbn)
                    # The band first, with its icon, its word drawn whole;
                    # one line, 44 px, but for the longest word, which may
                    # wrap and grow the band.
                    expect(band).to_have_count(1)
                    expect(band).to_have_text(VERDICTS[lang][case])
                    expect(band.locator("svg")).to_have_count(1)
                    children = result.evaluate(RESULT_CHILDREN)
                    assert children[0] == "verdict", (where, children)
                    assert band.evaluate(WORD_WHOLE), where
                    height = band.evaluate("(b) => b.getBoundingClientRect().height")
                    if case == "known":
                        assert children[1:3] == ["title", "isbn"], (where, children)
                        assert height >= 43.5, (where, height)
                        wider = page.add_style_tag(content=WIDER_WORD)
                        assert band.evaluate(WORD_WHOLE), (where, "8% wider")
                        wider.evaluate("(el) => el.remove()")
                        continue
                    (box,) = _controls(page, ".verdict", "#scan-result")
                    assert box["lines"] == 1 and not box["wide"], (where, box)
                    assert 43.5 <= height <= 45, (where, height)
                    assert (
                        result.locator(":scope > .kind, :scope > .status").count() == 0
                    ), where
                    if case == "owned":
                        # The title, then the ISBN in regular weight.
                        assert children[1:3] == ["title", "isbn"], (where, children)
                        expect(result.locator(".title")).to_have_text(f"{TITLE}D 1")
                        # In its card (triage-layout D9).
                        expect(result.locator(".held .isbn")).to_have_css(
                            "font-weight", "400"
                        )
                    elif case == "untracked":
                        assert children[1] == "isbn", (where, children)
                        expect(result.locator(":scope > .isbn")).to_have_text(UNTRACKED)
                    elif case == "want":
                        # A card's status and its cart button: the band says
                        # 買いたい, the want card nothing, the queued card its
                        # status as text; each card's cart button a button.
                        assert children[1:] == ["card", "card"], (where, children)
                        want_card = result.locator(
                            f'article.card[data-copy-id="{wanted}"]'
                        )
                        queued_card = result.locator(
                            f'article.card[data-copy-id="{queued}"]'
                        )
                        expect(want_card.locator(".status")).to_have_count(0)
                        status = queued_card.locator(".status")
                        expect(status).to_have_text(
                            "購入保留中" if lang == "ja" else "Queued"
                        )
                        expect(status).to_have_css("border-top-width", "0px")
                        expect(status).to_have_css(
                            "background-color", "rgba(0, 0, 0, 0)"
                        )
                        for card in (want_card, queued_card):
                            expect(
                                card.get_by_role(
                                    "button",
                                    name=re.compile("カゴに入れる|Add to cart"),
                                )
                            ).to_have_count(1)
                    else:
                        assert children[1:] == ["card", "card"], (where, children)
        # Told apart without colour: each band's icon unlike the other
        # three's; the owned, wanted and untracked bands' fills unlike each
        # other's, in each theme (design D2).
        icons, fills = {}, {scheme: {} for scheme in SCHEMES}
        for case, isbn in isbns.items():
            if case == "known":
                continue
            _type_isbn(page, isbn)
            expect(result).to_have_attribute("data-isbn", isbn)
            icons[case] = band.locator("svg").evaluate("(s) => s.innerHTML")
            for scheme, t in _schemes(page):
                got = style(band)
                fills[scheme][case] = (got["background"], got["border"], got["color"])
                if case == "owned":  # ink: the text colour, the card's as text
                    _paints(band, background=t["text"], color=t["card"])
                    _paints(result, background=SHEET[scheme])  # the sheet (D7)
                elif case == "want":
                    _paints(band, background=PRIMARY, color=ON_PASTEL)
                elif case == "cart":
                    _paints(band, background=SECONDARY, color=ON_PASTEL)
                else:  # outlined: no fill, its border unlike the sheet
                    assert got["background"] == "rgba(0, 0, 0, 0)", got
                    _paints(band, color=t["text"])
                    assert rgb(got["border"]) != rgb(SHEET[scheme]), got
        page.emulate_media(color_scheme="no-preference")
        assert len(set(icons.values())) == 4, icons
        for scheme, cases in fills.items():
            backgrounds = {cases[c][0] for c in ("owned", "want", "untracked")}
            assert len(backgrounds) == 3, (scheme, cases)
    finally:
        page.emulate_media(color_scheme="no-preference")
        _from_menu(page, '[data-lang="ja"]')
        _from_menu(page, '[data-menu="list"]')
        page.set_viewport_size(SHOP_VIEWPORT)


def test_pending_copy_into_cart_from_scan(stack, world, shop_signed_in):
    # #278: a pending copy (not in shop_copy) is shown as a card on its scan
    # result and can be put in the cart; the list then shows it there. Online
    # the card comes from isbn_lookup; offline from the shop_pending_copy
    # snapshot (D17), and the write waits in the outbox.
    page = shop_signed_in
    pending, offline = world["e"], world["f"]
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 個別資料 SET status = 'pending' WHERE id = ANY(%s)",
            ([pending, offline],),
        )
    _fresh(page)
    _shows(page, [world["d"]], [pending, offline])  # pending is on no list
    _open_scan(page)
    _type_isbn(page, _isbn_of(stack, pending))
    result = page.locator("#scan-result")
    expect(result).to_have_attribute("data-status", "pending")
    _cart_from_result(page, stack, result, pending)
    isbn = _isbn_of(stack, offline)
    page.context.set_offline(True)
    try:
        _type_isbn(page, isbn)
        expect(result).to_have_attribute("data-isbn", isbn)
        expect(result).to_have_attribute("data-status", "pending")
        button = result.locator(f'article.card[data-copy-id="{offline}"] button.cart')
        expect(button).to_have_text("カゴに入れる")
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        expect(_cart_button(page, offline)).to_have_attribute("aria-pressed", "true")
        expect(_pending(page)).to_have_text("1")
        assert _status(stack, offline) == "pending"
    finally:
        page.context.set_offline(False)
    _await_status(page, stack, offline, "in cart")


def test_checkout_scan_adds_line(stack, world, shop_signed_in):
    page = shop_signed_in
    pending = world["d"]  # a new volume of a followed series, on no list
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'pending' WHERE id = %s", (pending,))
    _fresh(page)
    _shows(page, [world["c"]["in cart"]], [pending])  # the snapshot holds this world
    _open_board(page)
    # An uncatalogued line on the board first: drawing it once threw in
    # markDuplicates, which left the ISBN-only lines unlabelled and showed
    # the error at the top of the page (owner, 2026-12-20).
    page.click("#add-other")
    page.locator('#board-lines li[data-other] [data-field="label"]').fill("袋")
    with psycopg.connect(stack["dsn"]) as conn:  # absent, not known with no copy
        assert not conn.execute(
            "SELECT 1 FROM isbn_holding WHERE replace(isbn, '-', '') = %s", (UNTRACKED,)
        ).fetchone()
    _scan_to_board(page, UNTRACKED)
    line = page.locator(f'#board-lines li[data-isbn="{UNTRACKED}"]')
    expect(line).to_have_count(1)
    expect(line.locator(".isbn")).to_have_text(UNTRACKED)
    # An ISBN-only line shows what is known (D27): nothing but 新規 here.
    expect(line.locator(".title")).to_be_hidden()
    expect(line.locator(".kind")).to_have_text("新規")
    expect(line.locator("input.price")).to_have_value("")
    known = _isbn_of(stack, pending)
    _scan_to_board(page, known)
    series_new = page.locator(f'#board-lines li[data-isbn="{known}"]')
    expect(series_new.locator(".title")).to_have_text(f"{TITLE}D 1")
    expect(series_new.locator(".kind")).to_have_text("シリーズ新刊")
    # Amazon's cover by ISBN-10; the host's 1 × 1 placeholder is hidden.
    cover = series_new.locator(".cover img")
    expect(cover).to_have_attribute(
        "src", re.compile(rf"/images/P/{known[3:12]}[0-9X]\.09\.")
    )
    expect(cover).to_be_hidden()
    # The line goes to record_purchase as an ISBN-only line.
    page.select_option("#board-store", label=STORE)
    board = page.evaluate('async () => (await import("/shop/cart.js")).readBoard()')
    assert {"isbn": UNTRACKED, "price": None} in board["lines"]
    expect(page.locator("#board-notice")).to_be_hidden()
    # Recorded, the board empties with no error shown.
    page.click("#board button[type=submit]")
    expect(page.locator("#board-lines li")).to_have_count(0)
    expect(page.locator("#board-empty")).to_be_visible()
    expect(page.locator("#message")).to_be_hidden()


def _isbn_of(stack, copy_id: int) -> str:
    with psycopg.connect(stack["dsn"]) as conn:
        (isbn,) = conn.execute(
            "SELECT t.isbn FROM 体現形 AS t JOIN 個別資料 AS c ON c.体現形_id = t.id "
            "WHERE c.id = %s",
            (copy_id,),
        ).fetchone()
    return isbn


def _scan_to_board(page, isbn: str) -> None:
    page.get_by_role("button", name="＋ スキャンして追加").click()
    _type_isbn(page, isbn)
    expect(page.locator("#board")).to_be_visible()


def _answering(page, accept: bool) -> list[str]:
    """Answers the next dialog; the list gains its message."""
    seen: list[str] = []

    def answer(dialog):
        seen.append(dialog.message)
        dialog.accept() if accept else dialog.dismiss()

    page.once("dialog", answer)
    return seen


def _no_dialog(page):
    """Collects every dialog message from here on, dismissing each; returns
    the messages and the handler, for `page.remove_listener`."""
    seen: list[str] = []
    handler = lambda d: (seen.append(d.message), d.dismiss())  # noqa: E731
    page.on("dialog", handler)
    return seen, handler


def test_checkout_same_isbn_twice(stack, world, shop_signed_in):
    # A second copy of an ISBN on one receipt asks first (D13): the first
    # time nothing, then a dialog naming the count; cancel adds nothing.
    page = shop_signed_in
    wanted = world["e"]
    isbn = _isbn_of(stack, wanted)
    _fresh(page)
    _shows(page, [wanted, world["c"]["in cart"]])
    _open_board(page)
    seen, handler = _no_dialog(page)
    _scan_to_board(page, isbn)
    assert seen == []  # A first copy of an ISBN asks nothing
    # A listed volume goes on as its want copy, put in the cart as
    # 「カゴに入れる」 would (D26), not as an ISBN-only line.
    carted = _board_line(page, wanted)
    expect(carted).to_have_count(1)
    expect(carted.locator(".title")).to_have_text(f"{TITLE}E 1")
    expect(carted.locator("p.mark")).to_be_hidden()
    lines = page.locator(f'#board-lines li[data-isbn="{isbn}"]')
    expect(lines).to_have_count(0)
    _await_status(page, stack, wanted, "in cart")
    expect(page.locator("#board-notice")).to_be_hidden()
    page.remove_listener("dialog", handler)
    asked = "このISBNは、この購入にすでに1冊あります。同じ購入に複数冊を記録しますか？"
    cancelled = _answering(page, accept=False)
    _scan_to_board(page, isbn)
    assert cancelled == [asked]  # A second copy of an ISBN asks first
    expect(lines).to_have_count(0)
    confirmed = _answering(page, accept=True)
    _scan_to_board(page, isbn)
    assert confirmed == [asked]
    # No listed copy is left to cart, so the second is an ISBN-only line.
    expect(lines).to_have_count(1)
    expect(lines.locator("p.mark")).to_be_visible()
    # A carted copy counts: this copy of 著作 C is `in cart`, so its ISBN asks.
    in_cart = _isbn_of(stack, world["c"]["in cart"])
    carted = _answering(page, accept=False)
    _scan_to_board(page, in_cart)
    assert carted == [asked]
    # Every line in the order it was put on the board (D29), whatever its
    # kind: 著作 D sorts before E on the shelf but goes on after E's lines,
    # and the uncatalogued line last. 著作 C's copy, carted before the board
    # kept times, comes first.
    earlier = world["d"]
    _scan_to_board(page, _isbn_of(stack, earlier))
    _await_status(page, stack, earlier, "in cart")
    page.click("#add-other")
    page.locator('#board-lines li[data-other] [data-field="label"]').fill("袋")
    expect(page.locator("#board-lines li")).to_have_count(5)
    c_copy = world["c"]["in cart"]
    placed = [
        f"copy:{c_copy}",
        f"copy:{wanted}",
        f"isbn:{isbn}",
        f"copy:{earlier}",
        "other",
    ]
    assert _board_order(page) == placed
    _assert_one_line_layout(page)
    other = page.locator("#board-lines li[data-other]")
    for caption in ("種類", "数量", "品名", "コード（任意）"):
        expect(other.get_by_label(caption)).to_have_count(1)
    page.select_option("#board-store", label=STORE)
    page.click("#board button[type=submit]")
    _await_status(page, stack, wanted, "purchased")
    expect(page.locator("#board-lines li")).to_have_count(0)
    # 著作 C's `in cart` copy; the want copy, carted by the first scan; a new
    # copy made for the ISBN-only line, which is the duplicate; 著作 D's copy;
    # and the bag, numbered as the board showed them.
    ((purchase, _total, _tax, ops, items),) = _purchases(stack)
    assert ops == 1
    assert len(items) == 4
    known = {wanted, c_copy, earlier}
    assert known <= set(items)
    assert _statuses(stack, items) == {
        wanted: "purchased",
        c_copy: "purchased",
        earlier: "purchased",
    } | {copy: "duplicate" for copy in set(items) - known}
    (made,) = set(items) - known
    assert _line_order(stack, purchase) == [c_copy, wanted, made, earlier, "袋"]


# Each board line measured (D30): the price's left edge, whether its ISBN
# wraps, and an uncatalogued line's fields (inside the line, overlapping
# nothing, each with a visible caption); and the two add buttons' heights.
MEASURE_LINES = """() => {
  const rect = (el) => el.getBoundingClientRect();
  const visible = (el) => { const r = rect(el); return r.width > 0 && r.height > 0; };
  const overlap = (a, b) => a.left < b.right - 1 && b.left < a.right - 1
    && a.top < b.bottom - 1 && b.top < a.bottom - 1;
  const rows = (el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
  };
  const lines = [...document.querySelectorAll("#board-lines li")];
  const other = document.querySelector("#board-lines li[data-other]");
  const fields = [...other.querySelectorAll(".other select, .other input")];
  const money = [...other.querySelectorAll("input.money")];
  const box = rect(other);
  return {
    priceLefts: lines.map((li) => Math.round(rect(li.querySelector("input.price")).left)),
    wrapped: [...document.querySelectorAll("#board-lines .isbn")]
      .filter((el) => visible(el) && rows(el) > 1).map((el) => el.textContent),
    adds: ["#scan-to-board", "#add-other"].map((id) => Math.round(rect(document.querySelector(id)).height)),
    outside: fields.filter((el) => { const r = rect(el);
      return r.left < box.left || r.right > box.right || r.top < box.top || r.bottom > box.bottom; })
      .map((el) => el.dataset.field),
    overlapping: fields.flatMap((a, i) => [...fields.slice(i + 1), ...money]
      .filter((b) => overlap(rect(a), rect(b)))
      .map((b) => `${a.dataset.field}/${b.dataset.field}`)),
    uncaptioned: fields.filter((el) => {
      const caption = el.closest("label")?.querySelector("span");
      return !caption || !visible(caption) || caption.textContent.trim() === "";
    }).map((el) => el.dataset.field),
  };
}"""


def _assert_one_line_layout(page) -> None:
    """At phone widths (the owner's iPhone, 2026-12-20; D30), every board
    line has one layout: prices in one column, no ISBN wrapped, and an
    uncatalogued line's fields captioned, inside the line and clear of each
    other and of the prices; the two add buttons are one height."""
    original = page.viewport_size
    try:
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 800})
            out = page.evaluate(MEASURE_LINES)
            assert len(set(out["priceLefts"])) == 1, (width, out)
            assert out["wrapped"] == [], (width, out)
            assert out["adds"][0] == out["adds"][1], (width, out)
            assert out["outside"] == [], (width, out)
            assert out["overlapping"] == [], (width, out)
            assert out["uncaptioned"] == [], (width, out)
    finally:
        page.set_viewport_size(original)


def _board_order(page) -> list[str]:
    """The board's lines, top to bottom: copy:<id>, isbn:<ISBN> or other."""
    return page.eval_on_selector_all(
        "#board-lines li",
        """els => els.map((e) => e.dataset.copyId ? `copy:${e.dataset.copyId}`
          : e.dataset.isbn ? `isbn:${e.dataset.isbn}` : "other")""",
    )


def _line_order(stack, purchase: int) -> list:
    """The purchase's lines by line number: each its copy's id, or an
    uncatalogued line's label."""
    with psycopg.connect(stack["dsn"]) as conn:
        rows = conn.execute(
            "SELECT i.個別資料_id, u.label FROM purchase_line AS l "
            "LEFT JOIN purchase_item AS i ON i.purchase_line_id = l.id "
            "LEFT JOIN purchase_line_uncatalogued AS u ON u.purchase_line_id = l.id "
            "WHERE l.購入_id = %s ORDER BY l.line_number",
            (purchase,),
        ).fetchall()
    return [copy if copy is not None else label for copy, label in rows]


def _statuses(stack, ids) -> dict[int, str]:
    with psycopg.connect(stack["dsn"]) as conn:
        return dict(
            conn.execute(
                "SELECT id, status::text FROM 個別資料 WHERE id = ANY (%s)",
                (list(ids),),
            ).fetchall()
        )


def test_cart_owned_from_lookup(stack, world, shop_signed_in):
    # An owned volume is carted from the lookup after one dialog (D13), and a
    # second purchase of it records `duplicate`; the owned copy is untouched.
    page = shop_signed_in
    shelved = world["d"]
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'shelved' WHERE id = %s", (shelved,))
    isbn = _isbn_of(stack, shelved)
    _fresh(page)
    _shows(page, [world["e"]], [shelved])
    _open_board(page)
    seen, handler = _no_dialog(page)
    _scan_to_board(page, isbn)  # An owned volume is marked 複本, with no dialog
    assert seen == []
    page.remove_listener("dialog", handler)
    lines = page.locator(f'#board-lines li[data-isbn="{isbn}"]')
    expect(lines).to_have_count(1)
    expect(lines.locator("p.mark")).to_be_visible()
    # Its catalogue title (D27); 複本 is the mark, so no second label.
    expect(lines.locator(".title")).to_have_text(f"{TITLE}D 1")
    expect(lines.locator(".kind")).to_be_hidden()
    _open_scan(page)
    _type_isbn(page, isbn)
    cart = page.locator("#scan-result button.cart-owned")
    expect(page.locator("#scan-result")).to_have_attribute("data-kind", "owned")
    cancelled = _answering(page, accept=False)
    cart.click()
    page.wait_for_timeout(300)
    assert cancelled == [
        "この巻はすでに持っています。もう一冊カゴに入れますか？\n"
        "このISBNは、この購入にすでに1冊あります。同じ購入に複数冊を記録しますか？"
    ]
    expect(page.locator("#scan-result")).to_be_visible()  # the lookup, unchanged
    assert _board_isbns(page) == [isbn]
    confirmed = _answering(page, accept=True)
    cart.click()
    expect(page.locator("#board")).to_be_visible()
    assert confirmed == cancelled
    expect(lines).to_have_count(2)
    page.select_option("#board-store", label=STORE)
    page.click("#board button[type=submit]")
    page.wait_for_function(
        "() => document.querySelectorAll('#board-lines li').length === 0"
    )
    carted = world["c"]["in cart"]
    _await_status(page, stack, carted, "purchased")
    ((_, _total, _tax, _ops, items),) = _purchases(stack)
    copies = sorted(set(items) - {carted})
    assert len(copies) == 2
    assert set(_statuses(stack, copies).values()) == {"duplicate"}
    assert _statuses(stack, [shelved]) == {shelved: "shelved"}


def _board_isbns(page) -> list[str]:
    return page.eval_on_selector_all(
        "#board-lines li[data-isbn]", "els => els.map(e => e.dataset.isbn)"
    )


# A camera for WebKit: getUserMedia refuses the first (ideal) constraints as
# OverconstrainedError, as a camera short of 1920 px might, then gives a
# canvas stream. Every track made is kept in window.__tracks.
FAKE_CAMERA = """(() => {
  window.__tracks = [];
  window.__asked = [];
  // On the prototype: WebKit can hand the page a MediaDevices object other
  // than the one an init script sees.
  MediaDevices.prototype.getUserMedia = async (constraints) => {
    window.__asked.push(constraints);
    if (window.__asked.length === 1) {
      throw Object.assign(new Error("overconstrained"), { name: "OverconstrainedError" });
    }
    const canvas = document.createElement("canvas");
    canvas.width = 320;
    canvas.height = 240;
    canvas.getContext("2d").fillRect(0, 0, 320, 240);
    const stream = canvas.captureStream(5);
    window.__tracks.push(...stream.getTracks());
    return stream;
  };
})()"""


LIVE_ENABLED = (
    "() => window.__tracks.length > 0 && window.__tracks.every("
    "(t) => t.readyState === 'live' && t.enabled)"
)


def test_camera_off_away_from_scan(shop_signed_in):
    # #332 (replacing #277's one stream per launch): iOS keeps the camera light
    # on while the app holds a stream, even with its tracks disabled. So
    # leaving the scan view stops every track at once, and opening it again
    # asks for the camera again, with a new getUserMedia call.
    page = shop_signed_in
    page.add_init_script(FAKE_CAMERA)
    page.reload()
    _app_shown(page)
    _open_scan(page)
    page.wait_for_function(LIVE_ENABLED)
    expect(page.locator("#camera-note")).to_be_hidden()
    # The fallback asked for the rear camera alone, with no width.
    asked = page.evaluate("() => window.__asked")
    assert asked[1] == {"audio": False, "video": {"facingMode": "environment"}}
    assert "min" not in json.dumps(asked)
    _from_menu(page, '[data-menu="checkout"]')
    # Right after leaving: no wait, every track has ended.
    assert page.evaluate("() => window.__tracks.every((t) => t.readyState === 'ended')")
    _open_scan(page)
    page.wait_for_function(
        "() => window.__asked.length === 3 && window.__tracks.some("
        "(t) => t.readyState === 'live' && t.enabled)"
    )


# Text put into the untouched ISBN field by an undo, and by an IME's
# composition: [the value after each].
NOT_INSERTIONS = """() => {
  const field = document.getElementById("isbn-input");
  const put = (init) => {
    field.value = "9784";
    field.focus();
    field.setSelectionRange(4, 4);
    field.dispatchEvent(new InputEvent("beforeinput", init));
    field.value = "978412";
    field.dispatchEvent(new InputEvent("input", init));
    return field.value;
  };
  const values = [
    put({ inputType: "historyUndo" }),
    put({ inputType: "insertCompositionText", isComposing: true }),
  ];
  field.value = "9784";
  return values;
}"""

# More text arriving in the 「文字で読む」 field as an IME composition, then
# the composition ending: [a result still shown after the composing input,
# one shown right after compositionend] (a lookup clears it at once).
COMPOSING = """() => {
  const field = document.getElementById("text-input");
  const shown = () => document.getElementById("scan-result") !== null;
  field.value += " 12345";
  field.dispatchEvent(
    new InputEvent("input", { inputType: "insertCompositionText", isComposing: true }),
  );
  const kept = shown();
  field.dispatchEvent(new CompositionEvent("compositionend"));
  return [kept, shown()];
}"""

# A camera grant that takes half a second.
SLOW_CAMERA = """() => {
  const ask = MediaDevices.prototype.getUserMedia;
  MediaDevices.prototype.getUserMedia = function (constraints) {
    return new Promise((r) => setTimeout(r, 500)).then(() => ask.call(this, constraints));
  };
}"""


# The fake camera's picture drawn as tall as the scan view lets the camera
# be (40vh), as a phone's upright picture is: the most it can push the result
# down. (The canvas stream gives WebKit's video no frame size of its own.)
TALLEST_CAMERA = "#camera { height: 100vh; }"

# The boxes of the camera, 「文字で読む」, the ISBN field's caption, the
# result's band, its one card and the card's cart button, as {top, bottom,
# left, right, height, width}; with the viewport's height and the scroll.
IN_VIEW = """() => {
  const box = (el) => { if (!el) return null; const r = el.getBoundingClientRect();
    return {top: r.top, bottom: r.bottom, left: r.left, right: r.right,
      height: r.height, width: r.width}; };
  const $ = (s) => document.querySelector(s);
  return {
    camera: box($("#camera")), read: box($("#read-text")),
    caption: box($("#isbn-form label > span")),
    band: box($("#scan-result .verdict")), card: box($("#scan-result article.card")),
    cart: box($("#scan-result article.card button.cart")),
    viewport: window.innerHeight, scroll: window.scrollY,
  };
}"""


def test_read_printed_isbn(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: The result follows the ISBN row) A
    wanted volume's result in view (390 × 844, the camera shown, in Japanese
    and in English); Reading text. Also shop-read-printed-isbn D4, D5:
    「文字で読む」 gives the camera up for iOS Live Text and offers a plain
    field; text put into it at once (as Live Text inserts) is looked up as a
    scan would be."""
    page = shop_signed_in
    _set_isbn(stack, world["a1"], PRINTED_ISBN)
    page.add_init_script(FAKE_CAMERA)
    _fresh(page)  # the snapshot's shop_copy has the ISBN
    result = page.locator("#scan-result")
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        page.add_style_tag(content=TALLEST_CAMERA)
        for lang in ("ja", "en"):
            _from_menu(page, f'[data-lang="{lang}"]')
            _from_menu(page, '[data-menu="list"]')
            _open_scan(page)
            # The camera asked for anew (leaving the view ended the last one).
            page.wait_for_function(
                "() => window.__tracks.some((t) => t.readyState === 'live' && t.enabled)"
            )
            _type_isbn(page, PRINTED_ISBN)
            expect(result.locator("article.card")).to_have_count(1)
            _settled(page, "#scan-result, #camera")
            # The ISBN field still named by its caption, which isn't drawn.
            expect(page.get_by_role("textbox", name="ISBN")).to_be_visible()
            got = page.evaluate(IN_VIEW)
            camera, read = got["camera"], got["read"]
            assert camera["height"] > 300, got  # 40vh: the camera at its tallest
            # 「文字で読む」 on the camera, 44 px tall.
            assert 43.5 <= read["height"] <= 45, got
            assert (
                camera["top"] <= read["top"] and read["bottom"] <= camera["bottom"]
            ), got
            assert (
                camera["left"] <= read["left"] and read["right"] <= camera["right"]
            ), got
            assert got["caption"]["width"] <= 1 and got["caption"]["height"] <= 1, got
            # The band, the card and its 「カゴに入れる」 inside the viewport,
            # without scrolling.
            assert got["scroll"] == 0, got
            for part in ("band", "card", "cart"):
                assert got[part] is not None, (lang, part, got)
                assert (
                    0 <= got[part]["top"] and got[part]["bottom"] <= got["viewport"]
                ), (
                    lang,
                    part,
                    got,
                )
    finally:
        _from_menu(page, '[data-lang="ja"]')
        _from_menu(page, '[data-menu="list"]')  # the view a reload restores
        page.set_viewport_size(SHOP_VIEWPORT)
    _fresh(page)  # the fake camera's record of asks and tracks starts anew
    _open_scan(page)
    page.wait_for_function(LIVE_ENABLED)
    page.get_by_role("button", name="文字で読む").click()
    # Right after the tap: every track has ended, so Live Text has the camera.
    assert page.evaluate("() => window.__tracks.every((t) => t.readyState === 'ended')")
    panel, field = page.locator("#text-read"), page.locator("#text-input")
    expect(panel).to_be_visible()
    expect(page.locator("#isbn-form")).to_be_hidden()
    # Reading text: the camera and its control hidden, the text field shown.
    expect(page.locator("#camera")).to_be_hidden()
    expect(page.locator("#read-text")).to_be_hidden()
    expect(field).to_be_focused()
    expect(panel).to_contain_text("自動入力 → テキストをスキャン")
    result = page.locator("#scan-result")
    retry = page.get_by_role("button", name="もう一度")
    # A printed ISBN read: the listed copy's card, as a scan shows it.
    page.keyboard.insert_text(PRINTED)
    expect(result).to_have_attribute("data-isbn", PRINTED_ISBN)
    expect(
        result.locator(f'article.card[data-copy-id="{world["a1"]}"]')
    ).to_be_visible()
    # Checked together at the end (review, Minors 3, 5, 6): the field lets go
    # of the keyboard after a read; a composition is looked up once it ends.
    probes = {"focus after read": page.evaluate("() => document.activeElement?.id")}
    probes["composing"] = page.evaluate(COMPOSING)
    expect(result).to_have_attribute("data-isbn", PRINTED_ISBN)
    # Two ISBNs read: the owner chooses one.
    retry.click()
    expect(field).to_have_value("")
    expect(field).to_be_focused()
    page.keyboard.insert_text(f"{PRINTED} / ISBN4-06-546079-4")
    choices = page.locator("#scan-choice button")
    expect(choices).to_have_text([PRINTED_ISBN, "9784065460795"])
    probes["focus at choice"] = page.evaluate("() => document.activeElement?.id")
    choices.nth(1).click()
    expect(result).to_have_attribute("data-isbn", "9784065460795")
    # Nothing read: it says so, and offers another try and the typed field.
    retry.click()
    page.keyboard.insert_text("ISBN978-4-949999-16-0")
    expect(page.locator("#scan-hint")).to_have_text("ISBNが見つかりません")
    expect(result).to_have_count(0)
    expect(field).to_be_focused()  # for another try
    expect(retry).to_be_visible()
    back = page.get_by_role("button", name="バーコードに戻る")
    expect(back).to_be_visible()
    # Offline: the result from the snapshot.
    page.context.set_offline(True)
    try:
        retry.click()
        page.keyboard.insert_text(PRINTED)
        expect(result).to_have_attribute("data-isbn", PRINTED_ISBN)
        expect(result).to_have_attribute("data-kind", "listed")
    finally:
        page.context.set_offline(False)
    # Back to barcodes: the camera is asked for again, and a barcode read
    # twice shows its result.
    back.click()
    expect(panel).to_be_hidden()
    expect(page.locator("#isbn-form")).to_be_visible()
    page.wait_for_function(
        "() => window.__asked.length === 3 && window.__tracks.some("
        "(t) => t.readyState === 'live' && t.enabled)"
    )
    expect(page.locator("#camera")).to_be_visible()
    _scan(page, "handleCodes", [UNTRACKED])
    _scan(page, "handleCodes", [UNTRACKED])
    expect(result).to_have_attribute("data-isbn", UNTRACKED)
    # Text reading again, then away and back: the scan view opens on barcodes.
    page.get_by_role("button", name="文字で読む").click()
    expect(panel).to_be_visible()
    _from_menu(page, '[data-menu="checkout"]')
    _open_scan(page)
    expect(panel).to_be_hidden()
    # A camera grant that arrives while text is read is given up, and the
    # empty video stays hidden under the panel.
    _from_menu(page, '[data-menu="checkout"]')
    page.evaluate(SLOW_CAMERA)
    tracks = page.evaluate("() => window.__tracks.length")
    page.click("#scan-fab")
    page.get_by_role("button", name="文字で読む").click()
    page.wait_for_function(
        f"() => window.__tracks.length > {tracks} && "
        "window.__tracks.every((t) => t.readyState === 'ended')"
    )
    probes["video, note hidden"] = page.evaluate(
        "() => [document.getElementById('camera').hidden, "
        "document.getElementById('camera-note').hidden]"
    )
    assert probes == {
        "focus after read": "",
        "composing": [True, False],
        "focus at choice": "",
        "video, note hidden": [True, True],
    }


# Title search and adds (plan Task 12) -------------------------------------


def _open_search(page) -> None:
    _from_menu(page, '[data-menu="search"]')
    expect(page.locator("#search-input")).to_be_visible()


def _open_owner_lists(page) -> None:
    """☰ → 新刊, where the adds and the unlinked 出版社 names are listed
    above the candidates (unified-app D19)."""
    _from_menu(page, '[data-menu="triage"]')
    expect(page.locator("#view-triage")).to_be_visible()


def _settled_box(page, locator, timeout: float = 15) -> dict:
    """`locator`'s box, polled until a redraw leaves it in place (#362)."""
    deadline = time.monotonic() + timeout
    while (box := locator.bounding_box()) is None:
        assert time.monotonic() < deadline, locator
        page.wait_for_timeout(100)
    return box


def _unsent_adds(page):
    return page.locator("#unsent-adds")


def _server_adds(stack, isbn: str) -> list[tuple]:
    """The adds of `isbn` on the server, as (id, state, copy_status)."""
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            "SELECT shop_add_id, state, copy_status FROM shop_add_state WHERE isbn = %s "
            "ORDER BY shop_add_id",
            (isbn,),
        ).fetchall()


def _await_server_adds(page, stack, isbn: str, timeout: float = 15) -> list[tuple]:
    """Polls until the server has an add of `isbn`; returns them all."""
    deadline = time.monotonic() + timeout
    while not (adds := _server_adds(stack, isbn)):
        assert time.monotonic() < deadline, isbn
        page.wait_for_timeout(200)
    return adds


def _add_scanned(page, isbn: str, status: str | None = None) -> None:
    """Types an untracked ISBN on the scan view, taps the status `status`
    (its label) if given, and taps 「追加」."""
    _open_scan(page)
    _type_isbn(page, isbn)
    result = page.locator("#scan-result")
    expect(result).to_have_attribute("data-kind", "untracked")
    if status:
        result.get_by_role("button", name=status, exact=True).click()
    result.get_by_role("button", name="追加", exact=True).click()


def test_title_search_found(stack, world, shop_signed_in):
    page = shop_signed_in
    # A pending copy (on no list) is found too, from the shop_pending_copy
    # snapshot, as a card that can go in the cart (D17).
    pending = world["c"]["research"]
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'pending' WHERE id = %s", (pending,))
    _fresh(page)
    _shows(page, [world["c"]["want"]], [pending])  # the snapshot holds this world
    _open_search(page)
    page.fill("#search-input", "試験Ｃ")  # full-width, upper case: NFKC, folded
    queued = page.locator(f'#search-results li[data-copy-id="{world["c"]["queued"]}"]')
    expect(queued).to_have_attribute("data-status", "queued")
    expect(queued).to_contain_text("購入保留中")
    expect(page.locator("#add-form")).to_be_hidden()
    _cart_from_result(page, stack, queued, world["c"]["queued"])
    # Offline, as in a shop with no signal: the copy is in the cart on the
    # device, shown once (its pending row is still in the snapshot).
    found = page.locator(f'#search-results li[data-copy-id="{pending}"]')
    expect(found).to_have_attribute("data-status", "pending")
    page.context.set_offline(True)
    try:
        button = found.locator("button.cart")
        expect(button).to_have_text("カゴに入れる")
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        expect(found).to_have_count(1)
        expect(_cart_button(page, pending)).to_have_attribute("aria-pressed", "true")
    finally:
        page.context.set_offline(False)
    _await_status(page, stack, pending, "in cart")


def test_title_search_offers_add(stack, world, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    _open_search(page)
    title = f"{TITLE}どこにもない本"
    page.fill("#search-input", title)
    expect(page.locator("#search-results li")).to_have_count(0)
    form = page.locator("#add-form")
    expect(form.locator("input[name=title]")).to_have_value(title)
    form.get_by_role("button", name="調査中").click()
    form.get_by_role("button", name="追加", exact=True).click()
    # A title-only add for research: the server has it, queued.
    deadline = time.monotonic() + 15
    while True:
        with psycopg.connect(stack["dsn"]) as conn:
            rows = conn.execute(
                "SELECT isbn, state, copy_status FROM shop_add_state WHERE title = %s",
                (title,),
            ).fetchall()
        if rows:
            break
        assert time.monotonic() < deadline
        page.wait_for_timeout(200)
    assert rows == [(None, "queued", "research")]
    expect(_unsent_adds(page)).to_have_text("0")
    _open_owner_lists(page)
    _open_adds(page)
    item = page.locator("#view-triage #adds li", has_text=title)
    expect(item).to_have_attribute("data-copy-status", "research")
    expect(item.get_by_role("button", name="調査中")).to_have_attribute(
        "aria-pressed", "true"
    )


# The open menu's entries and 同期 lines in order, each as its text, leaving
# out the section headings and the image line (a run may be under way).
MENU_ENTRIES = """() => [...document.querySelectorAll(
    "#menu [data-menu], #menu-sync > :not(h2, #images), #menu [data-lang], #signout")]
  .filter((el) => el.getClientRects().length > 0)
  .map((el) => (el.matches("details") ? el.querySelector("summary") : el)
    .textContent.replace(/\\s+/g, " ").trim())"""


def test_add_offline_sent_online(stack, world, shop_signed_in):
    page = shop_signed_in
    context = page.context
    context.set_offline(True)
    try:
        _add_scanned(page, UNTRACKED, "購入保留中")
        expect(_unsent_adds(page)).to_have_text("1")
        expect(page.locator("#scan-result")).to_have_attribute("data-kind", "waiting")
        # The menu's sections (spec client/shopping-pwa: A header menu reaches
        # the purchase list): after the views, 「未送信の追加 1」, 最終同期, the
        # storage line, 表紙を保存 (triage-layout D9) and 同期, no 「送信待ち
        # 0」, then 日本語 | English, and サインアウト last.
        _open_menu(page)
        shown = page.evaluate(MENU_ENTRIES)
        page.keyboard.press("Escape")
        expected = [
            "買い物リスト",
            "検索",
            "会計",
            "購入履歴",
            "新刊",
            "未送信の追加 1",
            re.compile(r"^最終同期 \S+"),
            re.compile(r"^保存領域: "),
            "表紙を保存",
            "同期",
            "日本語",
            "English",
            "サインアウト",
        ]
        assert len(shown) == len(expected), shown
        for got, want in zip(shown, expected, strict=True):
            assert want.match(got) if isinstance(want, re.Pattern) else got == want, (
                shown
            )
        # Checked while still offline: going online fires the page's `online`
        # handler, which syncs the outbox (#303).
        assert _server_adds(stack, UNTRACKED) == []
    finally:
        context.set_offline(False)
    page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
    adds = _await_server_adds(page, stack, UNTRACKED)
    assert [(state, status) for _, state, status in adds] == [("queued", "queued")]
    expect(_unsent_adds(page)).to_have_text("0")


def test_add_online_sent(stack, world, shop_signed_in):
    page = shop_signed_in
    _add_scanned(page, UNTRACKED)
    adds = _await_server_adds(page, stack, UNTRACKED)
    assert [(state, status) for _, state, status in adds] == [("queued", "want")]
    expect(_unsent_adds(page)).to_have_text("0")
    # An add queued by the earlier app has no copy_status: it is sent, as want.
    # Queued before it, a status for an add the server never had (its insert
    # was refused) goes to attention (P0002), and the queue moves on.
    old = _isbn13("978400998879")
    orphan = "00000000-0000-4000-8000-0000000000a1"
    page.evaluate(
        INJECT_OUTBOX,
        {
            "op_id": orphan,
            "kind": "add_status",
            "payload": {
                "add_op_id": "00000000-0000-4000-8000-0000000000af",
                "status": "research",
            },
            "meta": {"label": "orphan"},
            "created_at": "2026-12-19T00:59:00.000Z",
            "attempts": 0,
            "last_error": None,
        },
    )
    page.evaluate(
        INJECT_OUTBOX,
        {
            "op_id": "00000000-0000-4000-8000-0000000000a2",
            "kind": "add",
            "payload": {"isbn": old, "title": None, "note": None},
            "created_at": "2026-12-19T01:00:00.000Z",
            "attempts": 0,
            "last_error": None,
        },
    )
    _from_menu(page, "#send")
    ((_, _, status),) = _await_server_adds(page, stack, old)
    assert status == "want"
    expect(_attention_item(page, orphan)).to_have_attribute("data-kind", "add_status")


PULLED = _isbn13("978400998886")  # a second untracked ISBN

# A pull made of synthetic touch events: a touch at y 20, moved down `distance`
# px in 10 px steps, and let go if `release`. Playwright's WebKit has TouchEvent
# and Touch, but both constructors throw (checked 2026-12-20, has_touch), so
# each is an Event of the touch type carrying touches and changedTouches.
PULL = """([distance, release]) => {
  const target = document.querySelector("#app");
  const fire = (type, y, down) => {
    const event = new Event(type, { bubbles: true });
    const touch = { identifier: 1, target, clientX: 100, clientY: y };
    Object.defineProperty(event, "touches", { value: down ? [touch] : [] });
    Object.defineProperty(event, "changedTouches", { value: [touch] });
    target.dispatchEvent(event);
  };
  if (distance >= 0) {
    fire("touchstart", 20, true);
    for (let y = 30; y <= 20 + distance; y += 10) fire("touchmove", y, true);
  }
  if (release) fire("touchend", 20 + Math.max(distance, 0), false);
}"""


# Takes the shop-sync Web Lock and keeps it until releaseSyncLock() (#314).
HOLD_SYNC_LOCK = """() => new Promise((held) => {
  navigator.locks.request("shop-sync", () => {
    held();
    return new Promise((release) => { window.releaseSyncLock = release; });
  });
})"""

# Every text #pull is given, in order: it is aria-live, so a write is spoken
# even when the text is unchanged (shop-adds-polish D15).
RECORD_PULL = """() => {
  const strip = document.querySelector("#pull");
  window.pullTexts = [];
  // One callback may carry several writes: each write adds a text node.
  new MutationObserver((records) => {
    for (const record of records) {
      for (const node of record.addedNodes) window.pullTexts.push(node.textContent);
    }
  }).observe(strip, { childList: true });
}"""


def _pull_texts(page) -> list[str]:
    """The texts #pull was given since RECORD_PULL, once it has closed."""
    expect(page.locator("#pull")).to_be_hidden()
    texts = page.evaluate("() => window.pullTexts.splice(0)")
    return texts


def test_manual_sync(stack, world, shop_aal2_context, webkit):
    """同期 sends an add whose first send failed; so does a pull on the list,
    but not one on the scan view (shop-adds-polish D7, #325). Each shows
    同期中… then 同期しました in #pull, and the outbox row the last sync's
    time (in the menu since shop-native-chrome D3), kept across a reload;
    offline, the strip says the sync failed (D15).
    The aal2 session, in a context with touch."""
    context = _shop_context(
        webkit, stack, storage_state=shop_aal2_context.storage_state(), has_touch=True
    )
    page = context.new_page()
    page.goto(SHOP)
    _app_shown(page)
    posts = {"n": 0}
    offline = {"on": False}

    def handle(route):
        request = route.request
        if offline["on"]:
            route.abort()  # no answer from the API: the sync reads offline
            return
        path = unquote(urlparse(request.url).path)
        if request.method == "POST" and path.endswith("/rest/v1/shop_add"):
            posts["n"] += 1
            if posts["n"] in (1, 3):
                route.abort()  # the first send of each add fails
                return
        route.continue_()

    def await_posts(n: int) -> None:
        deadline = time.monotonic() + 15
        while posts["n"] < n:
            assert time.monotonic() < deadline
            page.wait_for_timeout(100)

    page.route(COPY_ROUTE, handle)
    try:
        _add_scanned(page, UNTRACKED)
        await_posts(1)
        expect(_unsent_adds(page)).to_have_text("1")
        expect(_offline(page)).to_be_visible()
        assert _server_adds(stack, UNTRACKED) == []
        # Another page's pass holds the sync lock: 同期 waits for it to end,
        # then runs, rather than being skipped (#314).
        # Released whatever happens, or every later pass in the shared
        # context would wait on it (#391).
        holder = context.new_page()
        try:
            holder.goto(f"{SHOP}manifest.json")  # same origin, without the app
            holder.evaluate(HOLD_SYNC_LOCK)
            page.evaluate(RECORD_PULL)
            _from_menu(page, "#send")
            page.wait_for_timeout(500)
            assert posts["n"] == 1  # not sent while the lock is held
        finally:
            holder.evaluate("() => window.releaseSyncLock?.()")
            holder.close()
        adds = _await_server_adds(page, stack, UNTRACKED)
        assert [state for _, state, _ in adds] == ["queued"]
        expect(_unsent_adds(page)).to_have_text("0")
        assert posts["n"] == 2
        # Feedback after 同期: the strip opens, then closes (D15).
        assert _pull_texts(page) == ["同期中…", "同期しました"]
        last_sync = page.locator("#last-sync")
        expect(last_sync).to_have_text(re.compile(r"^最終同期 \d\d:\d\d$"))
        # Not on the scan view: a second add fails to send, and a pull there
        # sends nothing.
        _from_menu(page, '[data-menu="list"]')  # off the scan view
        _add_scanned(page, PULLED)
        await_posts(3)
        expect(_unsent_adds(page)).to_have_text("1")
        page.evaluate(PULL, [100, True])
        page.wait_for_timeout(1000)
        expect(_unsent_adds(page)).to_have_text("1")
        assert posts["n"] == 3
        assert _server_adds(stack, PULLED) == []
        # Pulled on the list: past 64 px the strip says to let go, and letting
        # go sends the add.
        _from_menu(page, '[data-menu="list"]')  # back to the list
        expect(page.locator("#view-list")).to_be_visible()
        page.evaluate("() => window.scrollTo(0, 0)")
        page.evaluate(PULL, [100, False])
        expect(page.locator("#pull")).to_be_visible()
        expect(page.locator("#pull")).to_have_text("離して同期")
        page.evaluate(PULL, [-1, True])  # let go
        adds = _await_server_adds(page, stack, PULLED)
        assert [state for _, state, _ in adds] == ["queued"]
        expect(_unsent_adds(page)).to_have_text("0")
        # Feedback after a pull: each state written once, in order (D15).
        assert _pull_texts(page) == [
            "引っぱって同期",
            "離して同期",
            "同期中…",
            "同期しました",
        ]
        # The last sync's time, kept across a reload: offline, it is still
        # the one shown before.
        shown = last_sync.text_content()
        offline["on"] = True
        page.reload()
        _app_shown(page)
        expect(_offline(page)).to_be_visible()
        _open_menu(page)  # the menu's 同期 section shows it
        expect(last_sync).to_be_visible()
        expect(last_sync).to_have_text(shown)
        page.keyboard.press("Escape")
        # A failed sync says so, and keeps the time. The stored time set to
        # yesterday 07:47 shows its date too.
        expected = page.evaluate(
            """() => new Promise((resolve, reject) => {
              const now = new Date();
              const d = new Date(now);
              d.setDate(d.getDate() - 1);
              d.setHours(7, 47, 0, 0);
              const year = d.getFullYear() === now.getFullYear() ? "" : `${d.getFullYear()}/`;
              const open = indexedDB.open("shop");
              open.onerror = () => reject(open.error);
              open.onsuccess = () => {
                const t = open.result.transaction("prefs", "readwrite");
                t.objectStore("prefs").put(d.getTime(), "lastSync");
                t.oncomplete = () => {
                  open.result.close();
                  resolve(`最終同期 ${year}${d.getMonth() + 1}/${d.getDate()} 07:47`);
                };
              };
            })"""
        )
        page.evaluate(RECORD_PULL)
        _from_menu(page, "#send")
        assert _pull_texts(page) == ["同期中…", "同期できませんでした（オフライン）"]
        expect(last_sync).to_have_text(expected)
        # The spinner turns, unless reduced motion is asked for.
        spin = """() => {
          const strip = document.querySelector("#pull");
          strip.dataset.state = "syncing";
          const name = getComputedStyle(strip, "::before").animationName;
          delete strip.dataset.state;
          return name;
        }"""
        assert page.evaluate(spin) == "pull-spin"
        page.emulate_media(reduced_motion="reduce")
        assert page.evaluate(spin) == "none"
    finally:
        page.unroute(COPY_ROUTE, handle)
        context.close()


def test_add_outcome_shown(stack, world, shop_signed_in):
    page = shop_signed_in
    _add_scanned(page, UNTRACKED)
    ((add_id, _, _),) = _await_server_adds(page, stack, UNTRACKED)
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("SELECT keep_add(%s, 'not_found', NULL)", (add_id,))
    _from_menu(page, "#send")  # a refresh mirrors the outcome
    _open_owner_lists(page)
    item = page.locator(f'#view-triage li[data-isbn="{UNTRACKED}"]')
    expect(item).to_have_attribute("data-state", "kept")
    expect(item).to_have_attribute("data-reason", "not_found")
    expect(item).to_contain_text("要確認")
    expect(item).to_contain_text("該当なし")
    expect(item.get_by_role("button", name="再照会")).to_be_visible()
    expect(item.get_by_role("button", name="取り下げる")).to_be_visible()
    expect(page.locator("#kept-adds-count")).to_have_text("1")
    # Its status can still be set, here to research (spec: A kept add's
    # status set to research); the add stays kept.
    item.get_by_role("button", name="調査中").click()
    deadline = time.monotonic() + 15
    while _server_adds(stack, UNTRACKED)[0][2] != "research":
        assert time.monotonic() < deadline
        page.wait_for_timeout(200)
    assert _server_adds(stack, UNTRACKED)[0][1] == "kept"
    # Kept again, now ambiguous: 再照会 sends it back to the queue (spec:
    # Retry from the app).
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("SELECT keep_add(%s, 'ambiguous', NULL)", (add_id,))
    _from_menu(page, "#send")
    expect(item).to_have_attribute("data-reason", "ambiguous")
    item.get_by_role("button", name="再照会").click()
    deadline = time.monotonic() + 15
    while _server_adds(stack, UNTRACKED)[0][1] != "queued":
        assert time.monotonic() < deadline
        page.wait_for_timeout(200)
    expect(page.locator("#kept-adds")).to_have_js_property("hidden", True)


def test_add_answer_without_sync(stack, world, shop_signed_in):
    """While an add waits for the worker (処理待ち), the app syncs by itself
    every 30 s; with nothing waiting, or with the page hidden, it sends nothing
    (shop-adds-polish D6, #330). The page's clock is Playwright's fake one,
    installed before the reload; only the app's API reads (/rest/v1) are
    counted, since supabase-js's own token refresh may run on its tick."""
    page = shop_signed_in
    page.clock.install()
    page.reload()
    _app_shown(page)
    reads = []
    page.on(
        "request",
        lambda request: (
            reads.append(request.url) if "/rest/v1/" in request.url else None
        ),
    )
    _add_scanned(page, UNTRACKED)
    ((add_id, _, _),) = _await_server_adds(page, stack, UNTRACKED)
    _open_owner_lists(page)
    item = page.locator(f'#view-triage li[data-isbn="{UNTRACKED}"]')
    expect(item).to_have_attribute("data-state", "queued")
    expect(item).to_contain_text("処理待ち")
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("SELECT keep_add(%s, 'not_found', NULL)", (add_id,))
    # A pass that throws (a data-error code on the snapshot read) must not end
    # the repeat: the next 30 s pass still shows the answer.
    failed = []

    def fail_once(route):
        path = unquote(urlparse(route.request.url).path)
        if not failed and route.request.method == "GET" and path.endswith("/小売店"):
            failed.append(path)
            route.fulfill(status=400, json={"code": "22P02", "message": "bad input"})
            return
        route.continue_()

    page.route(COPY_ROUTE, fail_once)
    page.clock.run_for(30_000)
    deadline = time.monotonic() + 15
    while not failed:
        assert time.monotonic() < deadline
        page.wait_for_timeout(100)
    page.wait_for_timeout(500)
    expect(item).to_have_attribute("data-state", "queued")
    # Answer shown without 同期: 30 s on, with no tap, the add is kept.
    page.clock.run_for(30_000)
    expect(item).to_have_attribute("data-state", "kept")
    expect(item).to_contain_text("要確認")
    expect(item).to_contain_text("該当なし")
    # Nothing waits, nothing repeats.
    page.wait_for_timeout(500)  # the redraw's own reads are done
    reads.clear()
    page.clock.run_for(60_000)
    page.wait_for_timeout(500)
    assert reads == []
    # Hidden, no repeat: 再照会 makes the add wait again, then the page hides.
    item.get_by_role("button", name="再照会").click()
    _await_add_state(page, stack, add_id, "queued")
    expect(item).to_have_attribute("data-state", "queued")
    page.wait_for_timeout(500)
    page.evaluate(
        """() => {
          Object.defineProperty(document, "visibilityState", {
            configurable: true, get: () => "hidden" });
          document.dispatchEvent(new Event("visibilitychange"));
        }"""
    )
    reads.clear()
    page.clock.run_for(60_000)
    page.wait_for_timeout(500)
    assert reads == []


KEPT = [_isbn13(f"97840099887{n}") for n in range(4)]
# An add whose ISBN-10 (4088725093) the cover fixture answers.
COVERED = "9784088725093"


def _server_add(stack, add_id: int) -> tuple:
    """(state, next_retry_at, the 出版社 chosen) of the add `add_id`."""
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            "SELECT s.state, s.next_retry_at, c.出版社_id FROM shop_add_state AS s "
            "LEFT JOIN shop_add_publisher_choice AS c USING (shop_add_id) "
            "WHERE s.shop_add_id = %s",
            (add_id,),
        ).fetchone()


def _await_add_state(
    page, stack, add_id: int, state: str, timeout: float = 15
) -> tuple:
    deadline = time.monotonic() + timeout
    while (row := _server_add(stack, add_id))[0] != state:
        assert time.monotonic() < deadline, row
        page.wait_for_timeout(200)
    return row


def test_kept_adds_ask_for_owner(stack, world, shop_signed_in):
    """Kept adds are counted and listed first, newest first; a not_found add
    says when it is next looked up; the record decides the 出版社, chosen from
    its own row; and an add withdrawn offline shows so at once and is sent
    online. Covers (D13): the add with a record shows its ISBN's cover, online
    only, in a box of fixed size that a 1 × 1 placeholder leaves empty; none is
    stored. Scenario One height per row (client/shopping-pwa: Buttons share
    one size), for a kept add's rows."""
    page = shop_signed_in
    covers = []
    page.on(
        "request",
        lambda request: (
            covers.append(request.url) if request.url.startswith(COVER_HOST) else None
        ),
    )

    def cover(route):
        if route.request.url.endswith("/P/4088725093.09.LZZZZZZZ.jpg"):
            route.fulfill(
                body=FIXTURE_COVER.read_bytes(),
                content_type="image/jpeg",
                headers=COVER_CORS,
            )
        else:
            _placeholder(route)

    page.route(COVER_ROUTE, cover)
    with psycopg.connect(stack["dsn"]) as conn:
        p_a = _publisher(conn, PUBLISHER, "Kaimono")
        p_b = _publisher(conn, PUBLISHER_B, "Kaimono B")
        ids, ops = [], []
        # Days ago: the already_tracked add (not kept) is the newest, so the
        # kept ones list first only because they are kept.
        age = [3, 0, 2, 1]
        for n, isbn in enumerate([*KEPT[:3], COVERED]):
            add_id, op = conn.execute(
                "INSERT INTO shop_add (op_id, isbn, created_at) "
                "VALUES (gen_random_uuid(), %s, now() - make_interval(days => %s)) "
                "RETURNING id, op_id",
                (isbn, age[n]),
            ).fetchone()
            ids.append(add_id)
            ops.append(str(op))
        conn.execute(
            "INSERT INTO shop_add_added (shop_add_id, 個別資料_id) VALUES (%s, %s)",
            (ids[0], world["d"]),
        )
        conn.execute("SELECT keep_add(%s, 'already_tracked')", (ids[1],))
        conn.execute(
            "INSERT INTO shop_add_kept (shop_add_id, reason, created_at, modified_at) "
            "VALUES (%s, 'not_found', now() - interval '2 days', "
            "now() - interval '2 days')",
            (ids[2],),
        )
        # Its own title and its record's are the same after NFKC and white
        # space folding: shown once (owner's answer 5).
        conn.execute("UPDATE shop_add SET title = '試験　３' WHERE id = %s", (ids[2],))
        conn.execute(
            "INSERT INTO shop_add_found (shop_add_id, title, 出版者) "
            "VALUES (%s, '試験 3', %s)",
            (ids[2], PUBLISHER),
        )
        found = {
            "title": "試験 2",
            "creators": ["試験, 太郎"],
            "出版者": f"{PUBLISHER} / {PUBLISHER_B}",
        }
        conn.execute(
            "SELECT keep_add(%s, 'ambiguous', '2 publishers', ARRAY[%s, %s], %s::jsonb)",
            (ids[3], p_a, p_b, json.dumps(found)),
        )
    _fresh(page)
    item = {n: _add_item(page, ops[n]) for n in range(4)}
    count = page.locator("#kept-adds-count")
    # The count opens 新刊 at 要確認 (no 出版社 name is listed).
    expect(count).to_have_text("2")
    _from_menu(page, "#kept-adds-count")  # in the menu's 同期 section
    expect(page.locator("#view-triage")).to_be_visible()
    expect(page.locator("#variants")).to_be_hidden()
    expect(page.locator("#triage-check")).to_be_in_viewport()
    # Online, the add with a record shows its ISBN's cover, straight from the
    # host by ISBN-10, in its fixed 52 × 74 box (spec: An add's cover, when
    # shown, is never stored).
    img = item[3].locator(".found .cover img")
    expect(img).to_be_visible()
    expect(img).to_have_js_property("naturalWidth", 299)
    assert f"{COVER_HOST}/images/P/4088725093.09.LZZZZZZZ.jpg" in covers, covers
    assert img.get_attribute("referrerpolicy") == "no-referrer"
    assert img.get_attribute("loading") == "lazy"
    box = _settled_box(page, item[3].locator(".found .cover"))
    assert (box["width"], box["height"]) == (52, 74), box
    # A placeholder is no cover: the 1 × 1 reply leaves the box empty, and the
    # card is as tall as the same add with a cover.
    blank = item[2].locator(".found .cover img")
    expect(blank).to_have_js_property("complete", True)
    expect(blank).to_be_hidden()
    expect(item[2].locator(".found .cover")).to_have_count(1)
    page.evaluate(
        """async ([op, isbn]) => {
          const { knownAdds, renderAdds } = await import(new URL("adds.js", location.href));
          const add = (await knownAdds()).find((a) => a.op_id === op);
          const [li] = renderAdds([{ ...add, isbn, op_id: "twin" }]);
          document.querySelector("#kept").append(li);
        }""",
        [ops[2], COVERED],
    )
    twin = page.locator('#kept li[data-op-id="twin"]')
    twin.scroll_into_view_if_needed()  # its cover is lazy
    expect(twin.locator(".found .cover img")).to_be_visible()
    expect(twin.locator(".found .cover img")).to_have_js_property("naturalWidth", 299)
    twin_box = _settled_box(page, twin)
    assert twin_box["height"] == _settled_box(page, item[2])["height"]
    twin.evaluate("(li) => li.remove()")
    # Kept adds counted and listed first.
    expect(page.locator("#kept-adds")).to_have_js_property("hidden", False)
    expect(count).to_have_text("2")
    listed = page.locator("#kept li")
    expect(listed).to_have_count(2)
    expect(listed.nth(0)).to_have_attribute("data-op-id", ops[3])
    expect(listed.nth(1)).to_have_attribute("data-op-id", ops[2])
    # The 登録済み and added adds are rows in 追加した資料, newest first.
    _open_adds(page)
    rows = page.locator("#adds li")
    expect(rows.nth(0)).to_have_attribute("data-op-id", ops[1])
    expect(rows.nth(1)).to_have_attribute("data-op-id", ops[0])
    expect(item[1]).to_contain_text("登録済み")
    # Its status choice stays (spec: each add not bought, added or withdrawn
    # shows its status); it gets no action.
    expect(item[1].locator(".actions")).to_have_count(0)
    # Next retry shown, as the device's local date.
    _, next_retry, _ = _server_add(stack, ids[2])
    assert abs(next_retry.timestamp() - (time.time() + 5 * 86400)) < 60
    date = page.evaluate(
        "(iso) => { const d = new Date(iso); return `${d.getMonth() + 1}/${d.getDate()}`; }",
        next_retry.isoformat(),
    )
    expect(item[2].locator(".next")).to_have_text(f"次回照会 {date}")
    expect(item[2].locator(".found p")).to_have_text([PUBLISHER])
    expect(item[2].locator(".title")).to_have_text("試験　３")
    # Review Focus 5: past its time and still kept, it reads まもなく照会.
    text = page.evaluate(
        """async (op) => {
          const { knownAdds, renderAdds } = await import(new URL("adds.js", location.href));
          const add = (await knownAdds()).find((a) => a.op_id === op);
          const past = new Date(Date.now() - 3600 * 1000).toISOString();
          return renderAdds([{ ...add, next_retry_at: past }])[0].textContent;
        }""",
        ops[2],
    )
    assert "まもなく照会" in text
    assert not re.search(r"\d+/\d+", text), text
    # A bought add offers no 取り下げる; a title_only add, no 再照会.
    buttons = page.evaluate(
        """async (op) => {
          const { knownAdds, renderAdds } = await import(new URL("adds.js", location.href));
          const add = (await knownAdds()).find((a) => a.op_id === op);
          const names = (a) => [...renderAdds([a])[0].querySelectorAll("button.withdraw, button.retry")]
            .map((b) => b.className);
          return [names({ ...add, bought: true }), names({ ...add, reason: "title_only" })];
        }""",
        ops[2],
    )
    assert buttons == [["retry"], ["withdraw"]], buttons
    # The record decides the 出版社: the record's lines, no "2 publishers",
    # the 出版社 in a row of their own and 再照会 not drawn as one of them.
    expect(item[3].locator(".found p")).to_have_text(
        ["試験 2", "試験, 太郎", f"{PUBLISHER} / {PUBLISHER_B}"]
    )
    expect(item[3]).not_to_contain_text("publishers")
    expect(item[3]).to_contain_text("出版社を選ぶ")
    expect(item[3].locator(".choices button.publisher")).to_have_count(2)
    actions = item[3].locator(".actions button")
    assert actions.evaluate_all("(bs) => bs.map((b) => b.className)") == [
        "retry",
        "withdraw",
    ]
    # One height per row (client/shopping-pwa: Buttons share one size): the
    # kept add's 出版社 choices, and its actions.
    for row in (".choices", ".actions"):
        heights = (
            item[3]
            .locator(f"{row} button")
            .evaluate_all("(bs) => bs.map((b) => b.getBoundingClientRect().height)")
        )
        assert len(heights) >= 2 and len(set(heights)) == 1, (row, heights)
    # 出版社 chosen from the app.
    item[3].get_by_role("button", name=PUBLISHER_B, exact=True).click()
    deadline = time.monotonic() + 15
    while _server_add(stack, ids[3])[0::2] != ("queued", p_b):
        assert time.monotonic() < deadline, _server_add(stack, ids[3])
        page.wait_for_timeout(200)
    expect(count).to_have_text("1")
    # Withdrawn offline: shown at once, sent online.
    context = page.context
    context.set_offline(True)
    try:
        covers.clear()
        page.once("dialog", lambda d: d.accept())
        item[2].get_by_role("button", name="取り下げる").click()
        expect(page.locator("#kept-adds")).to_have_js_property("hidden", True)
        expect(item[2]).to_have_attribute("data-action", "withdraw")
        assert _server_add(stack, ids[2])[0] == "kept"
        # No cover offline: the list drawn again offline asks the host for
        # nothing and holds no image (the withdrawn add is now a row, which
        # draws no cover: triage-layout D3).
        expect(page.locator("#triage-check .cover img")).to_have_count(0)
        page.wait_for_timeout(300)
        assert covers == []
    finally:
        context.set_offline(False)
    # Nothing stored: no cache holds a cover, and the precache names none.
    cached = page.evaluate(
        """async () => {
          const urls = [];
          for (const name of await caches.keys()) {
            const cache = await caches.open(name);
            urls.push(...(await cache.keys()).map((r) => r.url));
          }
          return urls;
        }"""
    )
    assert not [url for url in cached if url.startswith(COVER_HOST)], cached
    assert COVER_HOST.removeprefix("https://") not in (APP / "sw.js").read_text()
    page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
    _await_add_state(page, stack, ids[2], "withdrawn")
    expect(item[2]).to_have_attribute("data-state", "withdrawn")
    expect(page.locator("#kept-adds")).to_have_js_property("hidden", True)
    # At 1180 (ipad-triage-split D4, D5): another add the record gives two
    # 出版社, chosen in the list pane, shows its card in the detail pane, its
    # band, 「出版社を選ぶ」 and both 出版社. One pressed while 要確認 is drawn
    # again still counts, as in one column (spec: A kept add in the pane; the
    # press guard on the pane).
    with psycopg.connect(stack["dsn"]) as conn:
        several, several_op = conn.execute(
            "INSERT INTO shop_add (op_id, isbn) VALUES (gen_random_uuid(), %s) "
            "RETURNING id, op_id",
            (KEPT[3],),
        ).fetchone()
        conn.execute(
            "SELECT keep_add(%s, 'ambiguous', '2 publishers', ARRAY[%s, %s], %s::jsonb)",
            (several, p_a, p_b, json.dumps(found)),
        )
    several_op = str(several_op)
    _from_menu(page, "#send")
    pane = page.locator("#triage-detail")
    list_pane = page.locator("#triage-list-pane")
    row = list_pane.locator(f'li[data-op-id="{several_op}"]')
    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        expect(row).to_be_visible()
        row.click()
        card = pane.locator(f'li[data-op-id="{several_op}"]')
        expect(card.locator(".verdict").first).to_have_text("候補が複数")
        expect(card).to_contain_text("出版社を選ぶ")
        expect(card.locator("button.publisher")).to_have_count(2)
        context.set_offline(True)
        try:
            page.evaluate(WATCH_PANE_REDRAW)
            button = card.get_by_role("button", name=PUBLISHER_B, exact=True)
            box = button.bounding_box()
            assert box
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.mouse.down()
            page.evaluate("() => document.dispatchEvent(new CustomEvent('shop:queue'))")
            page.wait_for_function(PANE_REDRAWN_OR_OWED)
            page.mouse.up()
            expect(row).to_have_attribute("data-action", "publisher")
        finally:
            context.set_offline(False)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)
    _from_menu(page, "#send")
    deadline = time.monotonic() + 15
    while _server_add(stack, several)[0::2] != ("queued", p_b):
        assert time.monotonic() < deadline, _server_add(stack, several)
        page.wait_for_timeout(200)


# Kept-add actions and 出版社 variants (kept-add-actions Task 9) ------------

KADOKAWA = "ＫＡＤＯＫＡＷＡ"
KADOKAWA_SHOTEN = "角川書店"
SHINSEISHA = "新星社"
SHOBO = f"{TITLE}書房"  # a variant linked to another 出版社 than suggested
# The variant names and 出版社 only these tests make: _clear_world deletes
# them (preflight F22).
TEST_VARIANTS = [KADOKAWA, SHINSEISHA]
TEST_PUBLISHERS = [KADOKAWA_SHOTEN, SHINSEISHA]
SETTLE = [_isbn13(f"97840099884{n}") for n in range(5)]
# A 9798 ISBN (English-language), titled so _clear_world finds its add.
FOREIGN = _isbn13("979800998840")


def _work_id(conn, title: str) -> int:
    return conn.execute("SELECT id FROM 著作 WHERE title = %s", (title,)).fetchone()[0]


def _kept_add(
    conn, isbn: str, reason: str, detail=None, variant=None, record=None, **add
):
    """An add of `isbn` (with `add`'s other columns), kept by the worker's
    keep_add, with the record it read (`record`, a dict) if any; returns (id,
    op id). A bought add already exists: pass none."""
    row = conn.execute("SELECT id, op_id FROM shop_add WHERE isbn = %s", (isbn,))
    found = row.fetchone()
    if found is None:
        found = conn.execute(
            "INSERT INTO shop_add (op_id, isbn, title) "
            "VALUES (gen_random_uuid(), %s, %s) RETURNING id, op_id",
            (isbn, add.get("title")),
        ).fetchone()
    add_id, op = found
    conn.execute(
        "SELECT keep_add(%s, %s::shop_add_kept_reason, %s, NULL, %s::jsonb, %s)",
        (
            add_id,
            reason,
            detail,
            None if record is None else json.dumps(record),
            variant,
        ),
    )
    return add_id, str(op)


def _variant(conn, name: str, suggested: int | None = None) -> int:
    """A variant recorded as the worker records it; returns its id."""
    (recorded,) = conn.execute(
        "SELECT record_publisher_variant(%s, %s)", (name, suggested)
    ).fetchone()
    return recorded["id"]


def _query(stack, sql: str, *args):
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(sql, args).fetchone()


def _add_settled(stack, add_id: int) -> tuple:
    """(state, work_choice, awaiting_ndl) of the add on the server."""
    return _query(
        stack,
        "SELECT state, work_choice, awaiting_ndl FROM shop_add_state "
        "WHERE shop_add_id = %s",
        add_id,
    )


def _link_of(stack, variant_id: int):
    row = _query(
        stack,
        "SELECT 出版社_id FROM publisher_variant_link WHERE variant_id = %s",
        variant_id,
    )
    return row and row[0]


def _await_value(page, probe, expected, timeout: float = 15):
    """Polls `probe()` until it returns `expected`, through the page."""
    deadline = time.monotonic() + timeout
    while (got := probe()) != expected:
        assert time.monotonic() < deadline, (got, expected, _device_queues(page))
        page.wait_for_timeout(200)
    return got


def _settle(page):
    return page.locator("#settle-add")


def _add_item(page, op: str):
    """An add's row or card in 新刊: in 要確認 while it waits on the owner,
    else in 追加した資料 (triage-layout D3)."""
    return page.locator(f'#view-triage li[data-op-id="{op}"]')


def _open_adds(page) -> None:
    """Opens 新刊's 追加した資料 (closed until opened, triage-layout D3)."""
    adds = page.locator("details#adds")
    if adds.get_attribute("open") is None:
        adds.locator("summary").click()
    expect(adds).to_have_attribute("open", "")


def _make_from_book(page, op: str, work_id: int, volume: str) -> None:
    """本から作成 on the add's card: the 著作 chosen from the list shown with
    no query (the followed ones), then the 巻次, then 送信."""
    _add_item(page, op).locator("button.make").click()
    dialog = _settle(page)
    expect(dialog).to_be_visible()
    dialog.locator(f'.work-results button[data-work-id="{work_id}"]').click()
    dialog.locator("input[name=volume]").fill(volume)
    dialog.locator("button.send").click()
    expect(dialog).to_be_hidden()


def test_kept_add_actions_offline(stack, world, shop_signed_in):
    """Offline, the owner settles five kept adds from their cards, and each
    reaches the server once online (spec client/shopping-pwa: Made from the
    book offline; Followed series first, 出版社 prefilled; No 巻次, no
    request; Printed name linked offline; An existing edition run offered; A
    separate work from the app; No making from the book for a non-Japanese
    ISBN; Awaiting NDL shown; kept-add-new-work: The glued number split off,
    Chosen offline, A blank title, no request, Not offered for a not-found
    add, Separate work in Japanese). No cover is asserted (#362)."""
    page = shop_signed_in
    tokyo = ZoneInfo("Asia/Tokyo")
    with psycopg.connect(stack["dsn"]) as conn:
        p_b = _publisher(conn, PUBLISHER_B, "Kaimono B")
        kadokawa = _publisher(conn, KADOKAWA_SHOTEN, "Kadokawa Shoten")
        work_d = _work_id(conn, f"{TITLE}D")
        work_e = _work_id(conn, f"{TITLE}E")
        # 著作 E has a 新装版 run beside its 単行本 one.
        conn.execute(
            "INSERT INTO edition_run (表現形_id, edition_type) "
            "SELECT id, '新装版' FROM 表現形 WHERE 著作_id = %s",
            (work_e,),
        )
        # Bought on a receipt's line, then not found.
        _record(
            conn,
            datetime.now(tokyo).replace(microsecond=0) - timedelta(minutes=5),
            [{"isbn": SETTLE[0], "price": 700}],
        )
        made, made_op = _kept_add(conn, SETTLE[0], "not_found")
        kadokawa_variant = _variant(conn, KADOKAWA)
        named, named_op = _kept_add(
            conn, SETTLE[1], "unknown_publisher", KADOKAWA, kadokawa_variant
        )
        run, run_op = _kept_add(conn, SETTLE[2], "ambiguous", "edition 新装版")
        several, several_op = _kept_add(conn, SETTLE[3], "ambiguous", "several works")
        glued_record = {"title": f"{TITLE}モナカ２", "creators": [], "出版者": KADOKAWA}
        glued, glued_op = _kept_add(
            conn, SETTLE[4], "ambiguous", "volume unclear", record=glued_record
        )
        foreign, foreign_op = _kept_add(
            conn, FOREIGN, "not_found", title=f"{TITLE}洋書"
        )
        (publishers,) = conn.execute("SELECT count(*) FROM 出版社").fetchone()
    page.set_viewport_size({"width": 390, "height": 844})
    _fresh(page)
    count = page.locator("#kept-adds-count")
    # Six kept adds; the variant a kept add names is not counted again.
    expect(count).to_have_text("6")
    dialog = _settle(page)
    context = page.context
    context.set_offline(True)
    try:
        # The count opens 新刊 (unified-app D19): offline, from 買い物リスト,
        # every kept-add action is there, and 検索 lists no adds. Only the
        # candidates say offline.
        _from_menu(page, "#kept-adds-count")
        expect(page.locator("#view-triage")).to_be_visible()
        # The 9798 add offers 再照会 and 取り下げる, never 本から作成.
        foreign_item = _add_item(page, foreign_op)
        expect(foreign_item.locator("button.retry")).to_be_visible()
        expect(foreign_item.locator("button.withdraw")).to_be_visible()
        expect(foreign_item.locator("button.make")).to_have_count(0)
        expect(_add_item(page, made_op).locator("button.make")).to_be_visible()
        expect(page.locator("#view-search #adds")).to_have_count(0)
        expect(page.locator("#triage-status")).to_have_text(
            TRIAGE_OFFLINE, timeout=20000
        )
        expect(foreign_item).to_be_visible()  # still listed, offline
        # 本から作成: the followed 著作 listed with no query; choosing one
        # prefills its latest volume's 出版社; an empty 巻次 queues nothing.
        _add_item(page, made_op).locator("button.make").click()
        expect(dialog).to_be_visible()
        # A not_found add offers no 「新しい著作」 and no heading for the list.
        expect(dialog.locator("button.new-work")).to_be_hidden()
        expect(dialog.locator(".work-existing")).to_be_hidden()
        dialog.locator(f'.work-results button[data-work-id="{work_d}"]').click()
        expect(dialog.locator("select[name=publisher]")).to_have_value(str(p_b))
        dialog.locator("button.send").click()
        expect(dialog.locator(".error")).to_have_text("巻次が必要です")
        expect(dialog).to_be_visible()
        assert [e["kind"] for e in page.evaluate(READ_QUEUES)["outbox"]] == []
        dialog.locator("input[name=volume]").fill("2")
        dialog.locator("button.send").click()
        expect(dialog).to_be_hidden()
        expect(_add_item(page, made_op)).to_have_attribute("data-action", "make")
        # The printed name linked to 角川書店 through the picker.
        _add_item(page, named_op).locator("button.pick").click()
        expect(dialog).to_be_visible()
        dialog.locator("select[name=publisher]").select_option(str(kadokawa))
        dialog.locator("button.send").click()
        expect(dialog).to_be_hidden()
        expect(_add_item(page, named_op)).to_have_attribute("data-action", "link")
        # 版に追加 under 著作 E, which has a 新装版 run: the offer reads existing.
        _add_item(page, run_op).locator(
            'button.run[data-edition-type="新装版"]'
        ).click()
        expect(dialog).to_be_visible()
        dialog.locator(f'.work-results button[data-work-id="{work_e}"]').click()
        offer = dialog.locator(".edition-offer")
        expect(offer).to_have_attribute("data-offer", "existing")
        expect(offer).to_have_text("既存の新装版に追加")
        dialog.locator("button.send").click()
        expect(dialog).to_be_hidden()
        expect(_add_item(page, run_op)).to_have_attribute("data-action", "run")
        # 別の著作, after a confirm.
        separate = _add_item(page, several_op).locator("button.separate")
        expect(separate).to_have_text("別の著作")
        seen = _answering(page, accept=True)
        separate.click()
        assert len(seen) == 1 and seen[0].endswith("別の著作として追加しますか？"), seen
        expect(_add_item(page, several_op)).to_have_attribute("data-action", "separate")
        # 「新しい著作」 in 本から作成: the record's glued number split off, no
        # 出版社 asked for; a cleared title queues nothing.
        _add_item(page, glued_op).locator("button.make").click()
        expect(dialog).to_be_visible()
        # Gate 4: 「新しい著作」 is a button of its own above the list, not an
        # item in it, with the heading between them.
        new_work = dialog.locator("button.new-work")
        expect(new_work).to_be_visible()
        expect(dialog.locator(".work-results button.new-work")).to_have_count(0)
        expect(dialog.locator(".work-existing")).to_have_text("既存の著作から選ぶ")
        order = dialog.evaluate(
            """d => {
              const at = (s) => d.querySelector(s);
              const before = (a, b) =>
                !!(at(a).compareDocumentPosition(at(b)) & Node.DOCUMENT_POSITION_FOLLOWING);
              return [before("button.new-work", ".work-existing"),
                      before(".work-existing", ".work-results"),
                      at("button.new-work").tagName,
                      at("button.new-work").closest(".work-results")];
            }"""
        )
        assert order == [True, True, "BUTTON", None], order
        new_work.click()
        title_field = dialog.locator("input[name=newTitle]")
        expect(title_field).to_have_value(f"{TITLE}モナカ")
        expect(dialog.locator("input[name=volume]")).to_have_value("2")
        expect(dialog.locator(".settle-publisher")).to_be_hidden()
        title_field.fill(" ")
        dialog.locator("button.send").click()
        expect(dialog.locator(".error")).to_have_text("タイトルが必要です")
        assert len(page.evaluate(READ_QUEUES)["outbox"]) == 4
        title_field.fill(f"{TITLE}モナカ")
        dialog.locator("button.send").click()
        expect(dialog).to_be_hidden()
        expect(_add_item(page, glued_op)).to_have_attribute("data-action", "new")
        # Only the 9798 add still waits on the owner; nothing reached the
        # server.
        expect(count).to_have_text("1")
        kinds = sorted(e["kind"] for e in page.evaluate(READ_QUEUES)["outbox"])
        assert kinds == [
            "add_make",
            "add_new",
            "add_run",
            "add_separate",
            "variant_link",
        ]
        for add_id in (made, named, run, several, glued):
            assert _add_settled(stack, add_id)[0] == "kept"
    finally:
        context.set_offline(False)
    _from_menu(page, "#send")
    _await_value(page, lambda: _add_settled(stack, made), ("added", None, True))
    _await_value(page, lambda: _link_of(stack, kadokawa_variant), kadokawa)
    assert _add_settled(stack, named) == ("queued", None, False)
    assert _query(stack, "SELECT count(*) FROM 出版社")[0] == publishers
    run_choice = {
        "kind": "run",
        "著作_id": work_e,
        "edition_type": "新装版",
        "巻次": None,
    }
    assert _add_settled(stack, run) == ("queued", run_choice, False)
    assert _add_settled(stack, several) == ("queued", {"kind": "separate"}, False)
    new_choice = {"kind": "new", "title": f"{TITLE}モナカ", "巻次": "2"}
    assert _add_settled(stack, glued) == ("queued", new_choice, False)
    assert _add_settled(stack, foreign)[0] == "kept"
    # The 体現形 made is 巻次 2 of 著作 D under 買物試験社B, awaiting NDL, and
    # the bought add's copy is purchased.
    assert _query(
        stack,
        "SELECT k.巻次, h.著作_id, t.出版社_id, c.status::text, "
        "EXISTS (SELECT 1 FROM release_awaiting_ndl AS m WHERE m.体現形_id = t.id) "
        "FROM shop_add_added AS d "
        "INNER JOIN 個別資料 AS c ON d.個別資料_id = c.id "
        "INNER JOIN 体現形 AS t ON c.体現形_id = t.id "
        "INNER JOIN 巻 AS k ON t.巻_id = k.id "
        "INNER JOIN 表現形 AS h ON k.表現形_id = h.id "
        "WHERE d.shop_add_id = %s AND t.isbn = %s",
        made,
        SETTLE[0],
    ) == ("2", work_d, p_b, "purchased", True)
    _from_menu(page, "#send")
    made_item = _add_item(page, made_op)
    expect(made_item).to_have_attribute("data-state", "added")
    expect(made_item.locator(".ndl")).to_have_text("NDL未確認")
    expect(count).to_have_text("1")
    # At 1180, offline (ipad-triage-split D4; design question 4): K1 withdrawn
    # from the detail pane, once confirmed, chooses K2 at once, before 要確認
    # is drawn again; drawn again, K1's row reads 送信待ち. Then online, K2's
    # 取り下げる is pressed while a sync takes K2 off the list (the worker
    # settled it): the sync chooses K3, and the withdrawal the press still
    # makes leaves K3 chosen, not the item after it (fix round 1).
    with psycopg.connect(stack["dsn"]) as conn:
        ids = {}
        for n in (5, 6, 7):
            add_id, op = _kept_add(conn, _isbn13(f"97840099884{n}"), "not_found")
            ids[op] = add_id
    _from_menu(page, "#send")
    expect(count).to_have_text("4")
    pane = page.locator("#triage-detail")
    list_pane = page.locator("#triage-list-pane")
    order = list_pane.locator("#kept > li").evaluate_all(
        "(all) => all.map((li) => li.dataset.opId)"
    )
    at = min(order.index(op) for op in ids)
    k1, k2, k3 = order[at : at + 3]
    assert {k1, k2, k3} == set(ids), order
    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        context.set_offline(True)
        try:
            list_pane.locator(f'li[data-op-id="{k1}"]').click()
            withdraw = pane.locator(f'li[data-op-id="{k1}"] button.withdraw')
            expect(withdraw).to_be_visible()
            page.evaluate(HOLD_CHECK_REDRAWS)
            seen = _answering(page, accept=True)
            withdraw.click()
            assert len(seen) == 1 and seen[0].endswith("もう照会しません。"), seen
            expect(pane.locator(f'li[data-op-id="{k2}"]')).to_be_visible()
            expect(list_pane.locator(f'#kept li[data-op-id="{k1}"]')).to_have_count(1)
            page.evaluate(RELEASE_CHECK_REDRAWS)
            expect(list_pane.locator(f'li[data-op-id="{k1}"] .state')).to_have_text(
                "送信待ち"
            )
            expect(list_pane.locator(f'li[data-op-id="{k2}"]')).to_have_attribute(
                "aria-current", "true"
            )
        finally:
            context.set_offline(False)
        _from_menu(page, "#send")
        _sync_idle(page)
        withdraw = pane.locator(f'li[data-op-id="{k2}"] button.withdraw')
        expect(withdraw).to_be_visible()
        _pane_settled(page)
        box = withdraw.bounding_box()
        assert box
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        _query(stack, "SELECT keep_add(%s, 'already_tracked')", ids[k2])
        page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
        expect(list_pane.locator(f'#kept li[data-op-id="{k2}"]')).to_have_count(0)
        expect(list_pane.locator(f'li[data-op-id="{k3}"]')).to_have_attribute(
            "aria-current", "true"
        )
        expect(pane).to_have_attribute("aria-busy", "true")
        seen = _answering(page, accept=True)
        page.mouse.up()
        expect(pane.locator(f'li[data-op-id="{k3}"]')).to_be_visible()
        assert len(seen) == 1, seen
        _sync_idle(page)
        expect(list_pane.locator(f'li[data-op-id="{k3}"]')).to_have_attribute(
            "aria-current", "true"
        )
        # Typing in a form (design D6): K3's 本から作成 tapped in the pane;
        # with the work search focused, then the dialog's キャンセル, an arrow
        # (↓, or ↑ when K3 is last, so it would move) and L move nothing and
        # queue nothing.
        queued = len(page.evaluate(READ_QUEUES)["outbox"])
        last = list_pane.evaluate(
            """(pane, op) => {
              const items = [...pane.querySelectorAll(
                "#variants > li, #kept > li, #triage-list article.candidate, #triage-list details.fold")];
              return items.at(-1)?.dataset.opId === op;
            }""",
            k3,
        )
        arrow = "ArrowUp" if last else "ArrowDown"
        pane.locator(f'li[data-op-id="{k3}"] button.make').click()
        expect(dialog).to_be_visible()
        for field in ("input[name=workQuery]", "button.cancel"):
            dialog.locator(field).focus()
            page.keyboard.press(arrow)
            page.keyboard.press("l")
            expect(list_pane.locator(f'li[data-op-id="{k3}"]')).to_have_attribute(
                "aria-current", "true"
            )
            assert len(page.evaluate(READ_QUEUES)["outbox"]) == queued, field
        dialog.locator("button.cancel").click()
        expect(dialog).to_be_hidden()
    finally:
        page.set_viewport_size({"width": 390, "height": 844})


def test_publisher_variants_listed(stack, world, shop_signed_in):
    """Unlinked 出版社 names are listed and counted with the kept adds; a
    suggestion is confirmed in one tap, another 出版社 is chosen offline, a
    出版社 is created for a printed name, and a make refused when sent goes to
    attention (spec client/shopping-pwa: Counted with the kept adds; A
    suggested link confirmed; Another 出版社 chosen offline; A 出版社 created
    for the printed name; Refused when sent; preflight F23)."""
    page = shop_signed_in
    with psycopg.connect(stack["dsn"]) as conn:
        p_b = _publisher(conn, PUBLISHER_B, "Kaimono B")
        kadokawa = _publisher(conn, KADOKAWA_SHOTEN, "Kadokawa Shoten")
        work_d = _work_id(conn, f"{TITLE}D")
        kept, kept_op = _kept_add(conn, SETTLE[0], "not_found")
        suggested = _variant(conn, KADOKAWA, kadokawa)
    _fresh(page)
    _open_owner_lists(page)
    count = page.locator("#kept-adds-count")
    expect(count).to_have_text("2")
    row = page.locator(f'#variants li[data-variant-id="{suggested}"]')
    expect(row.locator(".variant-name")).to_have_text(KADOKAWA)
    link = row.locator("button.link-variant")
    expect(link).to_have_text(f"{KADOKAWA_SHOTEN}にリンク")
    link.click()
    _await_value(page, lambda: _link_of(stack, suggested), kadokawa)
    expect(page.locator("#variants")).to_be_hidden()
    expect(count).to_have_text("1")

    # A variant suggesting 角川書店, and an add kept naming 「新星社」, whose
    # variant is not counted again.
    with psycopg.connect(stack["dsn"]) as conn:
        other = _variant(conn, SHOBO, kadokawa)
        shinsei = _variant(conn, SHINSEISHA)
        named, named_op = _kept_add(
            conn, SETTLE[1], "unknown_publisher", SHINSEISHA, shinsei
        )
    _from_menu(page, "#send")
    expect(count).to_have_text("3")
    row = page.locator(f'#variants li[data-variant-id="{other}"]')
    expect(row.locator("button.link-variant")).to_have_text(
        f"{KADOKAWA_SHOTEN}にリンク"
    )
    dialog = _settle(page)
    context = page.context
    context.set_offline(True)
    try:
        # Another 出版社 chosen offline.
        row.locator("button.pick").click()
        expect(dialog).to_be_visible()
        dialog.locator("select[name=publisher]").select_option(str(p_b))
        dialog.locator("button.send").click()
        expect(dialog).to_be_hidden()
        expect(row).to_have_attribute("data-waiting", "true")
        # A make queued, whose ISBN a 体現形 takes before it is sent.
        _make_from_book(page, kept_op, work_d, "2")
        with psycopg.connect(stack["dsn"]) as conn:
            (expression,) = conn.execute(
                "SELECT id FROM 表現形 WHERE 著作_id = %s", (work_d,)
            ).fetchone()
            (volume,) = conn.execute(
                "INSERT INTO 巻 (表現形_id, edition_type, 巻次) "
                "VALUES (%s, '単行本', '3') RETURNING id",
                (expression,),
            ).fetchone()
            conn.execute(
                "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示) "
                "VALUES (%s, '冊子', %s, %s, '通常版')",
                (volume, SETTLE[0], p_b),
            )
    finally:
        context.set_offline(False)
    _from_menu(page, "#send")
    _await_value(page, lambda: _link_of(stack, other), p_b)
    refused = page.locator('#attention li[data-kind="add_make"]')
    expect(refused).to_contain_text(SETTLE[0])
    expect(refused).to_contain_text("(23505)")
    assert _add_settled(stack, kept)[0] == "kept"
    expect(_add_item(page, kept_op)).not_to_have_attribute("data-action", "make")
    expect(_add_item(page, kept_op).locator("button.make")).to_be_visible()

    # A 出版社 created for the printed name, from the add's card.
    _add_item(page, named_op).locator("button.pick").click()
    expect(dialog).to_be_visible()
    dialog.locator(".new-publisher").click()
    expect(dialog.locator("input[name=nativeName]")).to_have_value(SHINSEISHA)
    dialog.locator("input[name=englishName]").fill("Shinseisha")
    dialog.locator("button.send").click()
    expect(dialog).to_be_hidden()
    _await_value(page, lambda: _add_settled(stack, named)[0], "queued")
    created = _query(
        stack,
        "SELECT count(*), min(id), min(english_name) FROM 出版社 WHERE native_name = %s",
        SHINSEISHA,
    )
    assert created[0::2] == (1, "Shinseisha"), created
    assert _link_of(stack, shinsei) == created[1]
    expect(page.locator("#variants")).to_be_hidden()
    expect(count).to_have_text("1")
    # At 1180 (ipad-triage-split D4; design question 4): N1 linked from the
    # detail pane, offline, chooses N2 at once while N1 waits, still listed;
    # N2 linked through the picker chooses N3 at once too (fix round 1);
    # after the sync, N1's and N2's rows are gone.
    with psycopg.connect(stack["dsn"]) as conn:
        mine = [_variant(conn, f"{TITLE}社{n}", kadokawa) for n in ("一", "二", "三")]
    _from_menu(page, "#send")
    pane = page.locator("#triage-detail")
    list_pane = page.locator("#triage-list-pane")
    expect(list_pane.locator("#variants > li")).to_have_count(3)
    order = list_pane.locator("#variants > li").evaluate_all(
        "(all) => all.map((li) => Number(li.dataset.variantId))"
    )
    assert sorted(order) == sorted(mine), order
    n1, n2, n3 = order
    page.set_viewport_size(SPLIT_VIEWPORT)
    try:
        page.context.set_offline(True)
        try:
            list_pane.locator(f'li[data-variant-id="{n1}"]').click()
            pane.locator(f'li[data-variant-id="{n1}"] button.link-variant').click()
            expect(pane.locator(f'li[data-variant-id="{n2}"]')).to_be_visible()
            expect(list_pane.locator(f'li[data-variant-id="{n1}"]')).to_have_attribute(
                "data-waiting", "true"
            )
            pane.locator(f'li[data-variant-id="{n2}"] button.pick').click()
            expect(dialog).to_be_visible()
            dialog.locator("select[name=publisher]").select_option(str(p_b))
            dialog.locator("button.send").click()
            expect(dialog).to_be_hidden()
            expect(pane.locator(f'li[data-variant-id="{n3}"]')).to_be_visible()
            expect(list_pane.locator(f'li[data-variant-id="{n2}"]')).to_have_attribute(
                "data-waiting", "true"
            )
        finally:
            page.context.set_offline(False)
        _from_menu(page, "#send")
        _await_value(page, lambda: _link_of(stack, n1), kadokawa)
        _await_value(page, lambda: _link_of(stack, n2), p_b)
        for n in (n1, n2):
            expect(list_pane.locator(f'li[data-variant-id="{n}"]')).to_have_count(0)
        expect(list_pane.locator(f'li[data-variant-id="{n3}"]')).to_have_attribute(
            "aria-current", "true"
        )
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


def _section_head(page, section: str):
    return page.locator(f"#{section} > .section-head h3")


def test_triage_sections(stack, world, no_candidates, shop_signed_in):
    """新刊 shows its kinds apart (spec client/triage-page: Three kinds, three
    headings; Nothing to check; A settled add can go in the cart; A settled
    add leaves after 7 days; triage-layout D1 to D3, Review Focus 3)."""
    page = shop_signed_in
    add_candidate(stack, "91", _isbn13("978400000091"))
    (pending,) = _query(stack, "SELECT count(*) FROM discovery_candidates")
    # Nothing to check: no kept add and no unlinked name.
    _open_triage(page)
    expect(page.locator("#triage-check")).to_be_hidden()
    expect(page.locator("#triage-candidates")).to_be_visible()
    expect(_section_head(page, "triage-candidates")).to_have_text(f"候補 {pending}")
    # A name, a kept not_found add, two adds settled now (one on world e, a
    # want copy) and one settled 8 days ago.
    with psycopg.connect(stack["dsn"]) as conn:
        _variant(conn, f"{TITLE}社名")
        kept, kept_op = _kept_add(conn, SETTLE[0], "not_found")
        settled = {}
        for name, age in (("e", 0), ("d", 0), ("f", 8)):
            (add_id, op) = conn.execute(
                "INSERT INTO shop_add (op_id, title) VALUES (gen_random_uuid(), %s) "
                "RETURNING id, op_id",
                (f"{TITLE}追加{name}",),
            ).fetchone()
            conn.execute(
                "INSERT INTO shop_add_added (shop_add_id, 個別資料_id, created_at) "
                "VALUES (%s, %s, now() - make_interval(days => %s))",
                (add_id, world[name], age),
            )
            settled[name] = str(op)
    _from_menu(page, "#send")
    check = page.locator("#triage-check")
    expect(_section_head(page, "triage-check")).to_have_text("要確認 2")
    bands = check.locator("li > .verdict:first-child")
    expect(bands).to_have_text(["未登録の出版社名", "該当なし"])
    expect(check.locator(f'li[data-op-id="{kept_op}"]')).to_be_visible()
    adds = page.locator("details#adds")
    expect(_section_head(page, "adds")).to_have_text("追加した資料 2")
    expect(adds).not_to_have_attribute("open", "")
    expect(_add_item(page, settled["f"])).to_have_count(0)
    expect(_section_head(page, "triage-candidates")).to_have_text(f"候補 {pending}")
    order = page.evaluate(
        """() => [...document.querySelectorAll("#triage-list-pane > .triage-section")]
          .map((el) => el.id)"""
    )
    assert order == ["triage-check", "adds", "triage-candidates"], order
    # A settled add can go in the cart, and is still listed here.
    _from_menu(page, '[data-menu="list"]')
    expect(_card(page, world["e"]).locator("button.cart")).to_have_text("カゴに入れる")
    _open_owner_lists(page)
    _open_adds(page)
    expect(_add_item(page, settled["e"])).to_be_visible()
    expect(_add_item(page, settled["e"]).locator(".state")).to_have_text("追加済み")
    page.reload()  # back on 新刊, the view last shown (unified-app D14)
    expect(page.locator("#view-triage")).to_be_visible()
    expect(adds).to_have_attribute("open", "")
    # Acted on offline, the kept add leaves 要確認 for 追加した資料 (送信待ち).
    page.context.set_offline(True)
    try:
        _add_item(page, kept_op).get_by_role("button", name="再照会").click()
        expect(adds.locator(f'li[data-op-id="{kept_op}"] .state')).to_have_text(
            "送信待ち"
        )
        expect(_section_head(page, "triage-check")).to_have_text("要確認 1")
    finally:
        page.context.set_offline(False)


# Circles and the market's 同人誌 (plan Task 14) -----------------------------


def _doujinshi(stack) -> dict:
    """The サークル 試験サークル (romanized Shiken Circle) with one `shelved`,
    one `want` and one `pending` 同人誌, the wanted one at コミックマーケット
    109, and a placement there on 2026-12-30 at め-01a. Returns the copy ids
    ("owned", "want", "pending"), the 同人誌 ids ("owned_book", "want_book",
    "pending_book") and the circle id."""
    with psycopg.connect(stack["dsn"]) as conn:
        (circle,) = conn.execute(
            "INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント, "
            "優先名称_ローマ字読み形) VALUES (%s, 'シケンサークル', %s, %s) RETURNING id",
            (CIRCLE, CIRCLE, CIRCLE_ROMAJI),
        ).fetchone()
        (event,) = conn.execute(
            "SELECT id FROM 即売会 WHERE 優先名称 = %s", (MARKET,)
        ).fetchone()
        conn.execute(
            "INSERT INTO 即売会_回次 (即売会_id, 回次, notes) VALUES (%s, 109, %s) "
            "ON CONFLICT DO NOTHING",
            (event, TITLE),
        )
        (iteration,) = conn.execute(
            "SELECT id FROM 即売会_回次 WHERE 即売会_id = %s AND 回次 = 109", (event,)
        ).fetchone()
        out = {"circle": circle}
        for key, title, status in (
            ("owned", DOUJINSHI_OWNED, "shelved"),
            ("want", DOUJINSHI_WANT, "want"),
            ("pending", DOUJINSHI_PENDING, "pending"),
        ):
            (book,) = conn.execute(
                "INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定) "
                "VALUES (%s, %s, '指定なし') RETURNING id",
                (title, f"{CIRCLE}. {title}"),
            ).fetchone()
            conn.execute(
                "INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) "
                "VALUES (%s, %s, 1)",
                (book, circle),
            )
            (out[key],) = conn.execute(
                "INSERT INTO 個別資料 (同人誌_id, status) VALUES (%s, %s) RETURNING id",
                (book, status),
            ).fetchone()
            out[f"{key}_book"] = book
        conn.execute(
            "INSERT INTO 同人誌_即売会_回次 (同人誌_id, 即売会_回次_id) VALUES (%s, %s)",
            (out["want_book"], iteration),
        )
        conn.execute(
            "INSERT INTO サークル_即売会_回次 (サークル_id, 即売会_回次_id, 参加日, 配置場所) "
            "VALUES (%s, %s, '2026-12-30', 'め-01a')",
            (circle, iteration),
        )
    return out


@pytest.fixture
def doujinshi(stack, world):
    """The 同人誌 world, beside the books; `world`'s teardown clears both."""
    return _doujinshi(stack)


R18 = "成人向け（性）"
DOUJINSHI_BUCKET = "doujinshi_cover_image"


def _doujinshi_covers(stack, doujinshi) -> dict:
    """Covers for the 同人誌 world (shop-doujinshi-covers): the wanted 同人誌
    an All ages main cover; the pending one made R-18 (成人向け（性）) with a
    main cover and a second one, not main; the owned one none. The objects
    are put at fixed paths (overwritten each run). Returns their image keys
    by 同人誌 ("want", "pending") and the second cover's ("other")."""
    out = {}
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 同人誌 SET 成人指定 = %s WHERE id = %s",
            (R18, doujinshi["pending_book"]),
        )
        for key, book, main in (
            ("want", doujinshi["want_book"], True),
            ("pending", doujinshi["pending_book"], True),
            ("other", doujinshi["pending_book"], False),
        ):
            path = f"shop-test/{key}.png"
            _upload(stack, DOUJINSHI_BUCKET, path, _png(), "image/png")
            conn.execute(
                "INSERT INTO 同人誌_書影 (同人誌_id, image_path, image_mime, is_main) "
                "VALUES (%s, %s, 'image/png', %s)",
                (book, path, main),
            )
            out[key] = f"{DOUJINSHI_BUCKET}/{path}"
    return out


# The computed filter of the first img.cover inside `el` (a card, row or
# line). WebKit once answered "" for it (2026-12-24, cause not found), so
# _blurred waits for a value.
IMG_FILTER = "(el) => getComputedStyle(el.querySelector('img.cover')).filter"


def _blurred(page, el) -> bool:
    """Whether `el`'s cover is drawn blurred, once its filter is computed."""
    for _ in range(50):
        value = el.evaluate(IMG_FILTER)
        if value:
            return "blur" in value
        page.wait_for_timeout(100)
    raise AssertionError(f"no computed filter for {el}")


def _circle(page, circle_id: int):
    # The section: its 「同人誌を登録」 button carries the id too.
    return page.locator(f'#circle-results section.circle[data-circle-id="{circle_id}"]')


def _circle_book(page, circle_id: int, book_id: int):
    return _circle(page, circle_id).locator(f'li[data-doujinshi-id="{book_id}"]')


def _group_of(page, copy_id: int):
    """The h2 a card is grouped under (the nearest one before it)."""
    return page.locator(
        f'xpath=//article[@data-copy-id="{copy_id}"]/preceding-sibling::h2[1]'
    )


def test_market_lists_doujinshi_by_circle(stack, world, doujinshi, shop_signed_in):
    """Also Scenario An announced 同人誌 at the market, and Already shelved
    elsewhere (doujinshi-entry D12, D17). And shop-doujinshi-covers'
    scenarios A market card shows its cover; No cover, no placeholder; An
    all-ages cover is clear; Blurred on the market card; A tap clears it until the view
    changes; Blurred again in another view; Full size only once clear;
    Blurred again after reopening; Full size on tap; Search and circle
    browsing show it; A board line shows its cover."""
    page = shop_signed_in
    covers = _doujinshi_covers(stack, doujinshi)
    no_cover = _second_circle(stack)
    _fresh(page)
    want, pending = doujinshi["want"], doujinshi["pending"]
    # Not on the want list.
    _shows(page, [world["a1"]], [want, pending, doujinshi["owned"]])
    _preset(page, "market")
    card = _card(page, want)
    expect(card).to_contain_text(DOUJINSHI_WANT)
    expect(card).to_contain_text(CIRCLE)
    expect(card).to_contain_text(f"{MARKET} 109")
    expect(card.locator("button.bought")).to_have_text("購入済みにする")
    group = _group_of(page, want)
    expect(group).to_have_class("group-circle")
    expect(group).to_have_text(CIRCLE)
    # The pending one, under the same circle after the wanted one (its title
    # sorts first), says 「未定」 and can be marked bought.
    announced = _card(page, pending)
    expect(announced).to_contain_text(DOUJINSHI_PENDING)
    expect(announced.locator(".status")).to_have_text("未定")
    expect(announced.locator("button.bought")).to_have_text("購入済みにする")
    expect(_group_of(page, pending)).to_have_text(CIRCLE)
    expect(
        page.locator(
            f'xpath=//article[@data-copy-id="{want}"]'
            f'/following-sibling::article[@data-copy-id="{pending}"]'
        )
    ).to_have_count(1)
    _covers_shown(page, doujinshi, covers, no_cover)
    # Already shelved elsewhere: shelved after the snapshot was read, so marking it
    # bought ends in attention, and the copy stays shelved. The wanted one is
    # made R-18 meanwhile, for its board line (the pass after the attention
    # refreshes the snapshot).
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute("UPDATE 個別資料 SET status = 'shelved' WHERE id = %s", (pending,))
        conn.execute(
            "UPDATE 同人誌 SET 成人指定 = %s WHERE id = %s",
            (R18, doujinshi["want_book"]),
        )
    announced.locator("button.bought").click()
    sheet = page.locator("#bought-sheet")
    expect(sheet).to_be_visible()
    sheet.locator("button.confirm").click()
    expect(page.locator("#attention li", has_text=DOUJINSHI_PENDING)).to_contain_text(
        "他で変更済み"
    )
    assert _status(stack, pending) == "shelved"
    _shows(page, [want], [pending])
    c = world["c"]
    _shows(page, [c["in cart"]], [c["out of print"], c["want"], doujinshi["owned"]])
    # A store filter saved at a bookstore narrows the books only: the cart's
    # 青年 book is not in 8F 百合, and the 同人誌 stays.
    page.select_option("#store", label=STORE)
    page.select_option("#section", label="8F 百合")
    _shows(page, [want], [world["d"], c["in cart"]])
    # Into the cart from the market list, onto the 会計 board, and bought.
    _cart_button(page, want).click()
    _await_status(page, stack, want, "in cart")
    expect(_cart_button(page, want)).to_have_attribute("aria-pressed", "true")
    _open_board(page)
    expect(_board_line(page, want)).to_contain_text(DOUJINSHI_WANT)
    # A board line shows its cover (shop-doujinshi-covers D8), and no mark;
    # an R-18 one blurred until tapped (review I2).
    line = _board_line(page, want)
    expect(line.locator("img.cover")).to_have_count(1)
    expect(line.locator("img.mark")).to_have_count(0)
    expect(line.locator("button.cover-blur")).to_have_attribute("aria-pressed", "false")
    assert _blurred(page, line)
    page.click("#board button[type=submit]")  # the store came from the filter
    _await_status(page, stack, want, "purchased")
    ((_, _total, _tax, _ops, items),) = _purchases(stack)
    assert want in items
    with psycopg.connect(stack["dsn"]) as conn:
        (lines,) = conn.execute(
            "SELECT count(*) FROM purchase_item WHERE 個別資料_id = %s", (want,)
        ).fetchone()
    assert lines == 1


def _covers_shown(page, doujinshi, covers, no_cover: int) -> None:
    """shop-doujinshi-covers' market, 検索 and circle scenarios, from the
    market list with _doujinshi_covers' world saved on the device; ends on
    the market list."""
    want, pending = doujinshi["want"], doujinshi["pending"]
    _await_keys(page, [covers["want"], covers["pending"]])
    # A market card shows its cover; An all-ages cover is clear; a 同人誌 shows no
    # mark.
    card = _card(page, want)
    expect(card.locator("img.cover")).to_have_count(1)
    expect(card.locator(".cover-blur")).to_have_count(0)
    expect(card.locator("img.mark")).to_have_count(0)
    assert not _blurred(page, card)
    # No cover, no placeholder.
    bare = _card(page, no_cover)
    expect(bare).to_be_visible()
    expect(bare.locator("img, .cover, .cover-box, .cover-blur")).to_have_count(0)
    # Blurred on the market card: a control VoiceOver reads as 表紙を表示,
    # not pressed.
    adult = _card(page, pending)
    blur = adult.locator("button.cover-blur")
    expect(blur).to_have_attribute("aria-label", "表紙を表示")
    expect(blur).to_have_attribute("aria-pressed", "false")
    assert _blurred(page, adult)
    # Full size on tap, for the All ages cover.
    full = page.locator("#full")
    card.locator("img.cover").click()
    expect(full).to_be_visible()
    full.click()
    expect(full).to_be_hidden()
    # Blurred too, before a tap, as its 検索 match and its row under the
    # サークル (review I2).
    _open_search(page)
    page.fill("#search-input", DOUJINSHI_PENDING)
    match = page.locator(
        f'#search-results li[data-doujinshi-id="{doujinshi["pending_book"]}"]'
    )
    expect(match.locator("button.cover-blur")).to_have_attribute(
        "aria-pressed", "false"
    )
    assert _blurred(page, match)
    page.fill("#search-input", CIRCLE_ROMAJI)
    row = _circle_book(page, doujinshi["circle"], doujinshi["pending_book"])
    expect(row.locator("button.cover-blur")).to_have_attribute("aria-pressed", "false")
    assert _blurred(page, row)
    _from_menu(page, '[data-menu="list"]')
    _preset(page, "market")
    # A tap clears it until the view changes: clear, not full size.
    blur.click()
    expect(blur).to_have_attribute("aria-pressed", "true")
    expect(full).to_be_hidden()
    assert not _blurred(page, adult)
    # Blurred again in another view (owner, Gate 4): 検索 shows it blurred.
    _open_search(page)
    page.fill("#search-input", DOUJINSHI_PENDING)
    expect(match.locator("button.cover-blur")).to_have_attribute(
        "aria-pressed", "false"
    )
    assert _blurred(page, match)
    # Back on the list, still on 即売会 and not redrawn: blurred there too
    # (Gate 4 recheck: the card drawn clear stayed clear).
    _from_menu(page, '[data-menu="list"]')
    expect(blur).to_have_attribute("aria-pressed", "false")
    assert _blurred(page, adult)
    # Shown clear in 検索, then blurred again back on the list.
    _open_search(page)
    page.fill("#search-input", DOUJINSHI_PENDING)
    match.locator("button.cover-blur").click()
    expect(match.locator("button.cover-blur")).to_have_attribute("aria-pressed", "true")
    _from_menu(page, '[data-menu="list"]')
    expect(blur).to_have_attribute("aria-pressed", "false")
    assert _blurred(page, adult)
    # Blurred again under another preset: clear on 即売会, then 古本屋 and back.
    blur.click()
    expect(blur).to_have_attribute("aria-pressed", "true")
    _preset(page, "used")
    _preset(page, "market")
    expect(blur).to_have_attribute("aria-pressed", "false")
    _open_search(page)
    # Search and circle browsing show it (the All ages one): its 検索 match
    # and its row under the サークル.
    page.fill("#search-input", DOUJINSHI_WANT)
    found = page.locator(
        f'#search-results li[data-doujinshi-id="{doujinshi["want_book"]}"]'
    )
    expect(found.locator("img.cover")).to_have_count(1)
    expect(found.locator("img.mark")).to_have_count(0)
    page.fill("#search-input", CIRCLE_ROMAJI)
    row = _circle_book(page, doujinshi["circle"], doujinshi["want_book"])
    expect(row.locator("img.cover")).to_have_count(1)
    # Full size only once clear: tapped clear, then tapped again on the card.
    _from_menu(page, '[data-menu="list"]')
    _preset(page, "market")
    blur.click()
    expect(blur).to_have_attribute("aria-pressed", "true")
    adult.locator("img.cover").click()
    expect(full).to_be_visible()
    full.click()
    expect(full).to_be_hidden()
    # Blurred again after reopening (shown clear first: the full-size view
    # was opened from the clear cover).
    _fresh(page)
    _preset(page, "market")
    expect(blur).to_have_attribute("aria-pressed", "false")
    assert _blurred(page, adult)


def _second_circle(stack) -> int:
    """A second サークル 試験サークル二 (reading after 試験サークル's) with one
    `want` 同人誌; returns the copy id."""
    name = f"{CIRCLE}二"
    with psycopg.connect(stack["dsn"]) as conn:
        (circle,) = conn.execute(
            "INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント, "
            "優先名称_ローマ字読み形) VALUES (%s, 'シケンサークルニ', %s, %s) RETURNING id",
            (name, name, f"{CIRCLE_ROMAJI} Two"),
        ).fetchone()
        (book,) = conn.execute(
            "INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定) "
            "VALUES (%s, %s, '指定なし') RETURNING id",
            (f"{TITLE}同人誌・二", f"{name}. {TITLE}同人誌・二"),
        ).fetchone()
        conn.execute(
            "INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) "
            "VALUES (%s, %s, 1)",
            (book, circle),
        )
        (copy_id,) = conn.execute(
            "INSERT INTO 個別資料 (同人誌_id, status) VALUES (%s, 'want') RETURNING id",
            (book,),
        ).fetchone()
    return copy_id


def test_market_lists_cart_books_first(stack, world, doujinshi, shop_signed_in):
    """Scenarios The market lists no wanted book; A book in the cart is listed
    at the market; 同人誌 still grouped by サークル (market-doujinshi-only D2)."""
    second = _second_circle(stack)
    page = shop_signed_in
    _fresh(page)
    c = world["c"]
    first = doujinshi["want"]
    _preset(page, "market")
    _shows(page, [c["in cart"], first, second], [c["want"], world["d"]])
    # One group of the cart's books, headed 「カゴの中」, naming their
    # 出版社 on the cards, above both サークル groups, which keep their order.
    cart_group = _group_of(page, c["in cart"])
    expect(cart_group).to_have_class("group-cart")
    expect(cart_group).to_have_text("カゴの中")
    expect(_card(page, c["in cart"])).to_contain_text(PUBLISHER_B)
    headings = page.locator("#list h2")
    expect(headings).to_have_text(["カゴの中", CIRCLE, f"{CIRCLE}二"])
    # Title search still finds the wanted book the market doesn't list.
    _open_search(page)
    page.fill("#search-input", f"{TITLE}D")
    expect(
        page.locator(f'#search-results li[data-copy-id="{world["d"]}"]')
    ).to_be_visible()


def test_circle_books(stack, world, doujinshi, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    _preset(page, "market")
    _shows(page, [doujinshi["want"]])  # the snapshot holds this world
    _open_search(page)
    # Online, the circles' 同人誌 come from circle_or_title_lookup: one call
    # for a typed query (debounced), reused by a sync's redraw.
    lookup = "/rest/v1/rpc/circle_or_title_lookup"
    calls = []
    page.on(
        "request",
        lambda r: calls.append(r) if unquote(r.url).endswith(lookup) else None,
    )
    with page.expect_response(lambda r: unquote(r.url).endswith(lookup)) as answer:
        page.locator("#search-input").press_sequentially("shiken", delay=60)
    assert answer.value.ok, answer.value.text()
    _from_menu(page, "#send")
    expect(_pending(page)).to_have_text("0")
    page.wait_for_timeout(1000)
    assert len(calls) == 1
    circle = doujinshi["circle"]
    expect(_circle(page, circle)).to_contain_text(CIRCLE)
    owned = _circle_book(page, circle, doujinshi["owned_book"])
    expect(owned).to_have_attribute("data-state", "owned")
    expect(owned).to_contain_text("所蔵")
    wanted = _circle_book(page, circle, doujinshi["want_book"])
    expect(wanted).to_have_attribute("data-state", "wanted")
    expect(wanted).to_contain_text("買いたい")
    # Title search finds 同人誌 too.
    page.fill("#search-input", DOUJINSHI_WANT)
    result = page.locator(
        f'#search-results li[data-doujinshi-id="{doujinshi["want_book"]}"]'
    )
    expect(result).to_have_attribute("data-status", "want")


def test_circle_placement(stack, world, doujinshi, shop_signed_in):
    page = shop_signed_in
    _fresh(page)
    _open_search(page)
    page.fill("#search-input", CIRCLE_ROMAJI)
    placement = _circle(page, doujinshi["circle"]).locator(".placement")
    expect(placement).to_contain_text("12月30日")
    expect(placement).to_contain_text("め-01a")
    expect(placement).to_contain_text(f"{MARKET} 109")


# Deletes up to `n` stored book images that the list's copies name (their
# 書影 and marks, from the shop_copy snapshot; an earlier test's images may
# still be saved, and a run never fetches those again), and every 同人誌
# cover (an earlier test's, at the same fixed paths, may still be there);
# resolves the book images' keys.
DROP_STORED = """(n) => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const t = open.result.transaction(["images", "snapshot"], "readwrite");
    const store = t.objectStore("images");
    let dropped = [];
    const copies = t.objectStore("snapshot").get("shop_copy");
    copies.onsuccess = () => {
      const named = new Set();
      for (const row of copies.result?.rows ?? []) {
        if (row.cover_path) named.add(`cover_image/${row.cover_path}`);
        if (row.mark_path) named.add(`composite_mark/${row.mark_path}`);
      }
      const request = store.getAllKeys();
      request.onsuccess = () => {
        dropped = request.result.filter((key) => named.has(key)).sort().slice(0, n);
        for (const key of dropped) store.delete(key);
        for (const key of request.result) {
          if (key.startsWith("doujinshi_cover_image/")) store.delete(key);
        }
      };
    };
    t.oncomplete = () => { open.result.close(); resolve(dropped); };
    t.onerror = () => reject(t.error);
  };
})"""


# The 同人誌_書影 rows of the device's snapshot.
SNAPSHOT_COVERS = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const request = open.result.transaction("snapshot").objectStore("snapshot").get("同人誌_書影");
    request.onerror = () => reject(request.error);
    request.onsuccess = () => { open.result.close(); resolve(request.result?.rows ?? []); };
  };
})"""


def test_circles_offline(stack, world, doujinshi, shop_signed_in):
    """Also shop-doujinshi-covers' Counted in the image line and Offline at
    the venue: once a whole images run is over, two 同人誌 covers are added
    and three of the world's book images (a1's 書影, its two marks) dropped
    from the device, and the next run counts five to save; then, offline,
    the market list and circle browsing show the covers."""
    page = shop_signed_in
    page.add_init_script(IMAGES_SEEN)
    context = page.context
    _fresh(page)
    _preset(page, "market")
    _shows(page, [doujinshi["want"]])  # the snapshot holds this world

    # The covers added and three book images dropped while Storage refuses
    # every download, until the snapshot holds the covers: runs meanwhile
    # (the app syncs on its own too) save nothing, so the run counted below
    # starts with all five unsaved, whichever run it is.
    def refuse(route):
        route.fulfill(status=500, body="")

    _images_run(page)  # the world's book images saved first
    page.route(STORAGE_ROUTE, refuse)
    try:
        covers = _doujinshi_covers(stack, doujinshi)
        dropped = page.evaluate(DROP_STORED, 3)
        assert len(dropped) == 3, dropped
        for _ in range(5):
            _images_run(page)
            if len(page.evaluate(SNAPSHOT_COVERS)) >= 2:
                break
        assert len(page.evaluate(SNAPSHOT_COVERS)) >= 2
    finally:
        page.unroute(STORAGE_ROUTE, refuse)
    start = page.evaluate("() => window.__imagesSeen.length")
    _images_run(page)
    seen = page.evaluate("(start) => window.__imagesSeen.slice(start)", start)
    counting = re.compile(r"^画像を保存中 (\d+) / (\d+)$")
    saved, total = map(
        int, next(counting.match(t) for t in seen if counting.match(t)).groups()
    )
    assert total - saved == 5, seen
    assert set(dropped) | {covers["want"], covers["pending"]} <= set(
        page.evaluate(IMAGE_KEYS)
    )
    with psycopg.connect(stack["dsn"]) as conn:
        stand_ins = [
            r[0] for r in conn.execute("SELECT サークル_id FROM stand_in_circle")
        ]
    context.set_offline(True)
    try:
        _open_search(page)
        page.fill("#search-input", "シケン")  # the reading
        circle = doujinshi["circle"]
        expect(_circle_book(page, circle, doujinshi["owned_book"])).to_be_visible()
        expect(_circle_book(page, circle, doujinshi["want_book"])).to_be_visible()
        # The stand-ins' names ([サークル不明], [サークル名なし]) never match.
        page.fill("#search-input", "サークル")
        expect(_circle(page, circle)).to_be_visible()
        for stand_in in stand_ins:
            expect(_circle(page, stand_in)).to_have_count(0)
        # Offline at the venue: saved covers show, on circle rows and on the
        # market list, the adult one still blurred.
        row = _circle_book(page, circle, doujinshi["want_book"])
        expect(row.locator("img.cover")).to_have_count(1)
        _from_menu(page, '[data-menu="list"]')
        _preset(page, "want")
        _preset(page, "market")
        expect(_card(page, doujinshi["want"]).locator("img.cover")).to_have_count(1)
        adult = _card(page, doujinshi["pending"]).locator("button.cover-blur img.cover")
        expect(adult).to_have_count(1)
    finally:
        context.set_offline(False)


# Magazines (change shop-magazines, design "Tests") ------------------------

YURI = f"{TITLE}百合姫"  # 13739, numbered by 年月次
CARAT = f"{TITLE}キャラット"  # 18633, numbered by 年月次
OWNED_ISSUE = "4912137390465"  # 百合姫 2026年4月号, purchased
WANTED_ISSUE = "4912137390564"  # 百合姫 2026年5月号, want
SHARED_ISSUE = "4910137390348"  # 百合姫 2014年3月号 and 2024年3月号
NEW_ISSUE = "4912186330177"  # キャラット 2027年1月号, not catalogued
OLD_ISSUE = "4910186330654"  # キャラット 2025年6月号 (year inferred), not catalogued
UNKNOWN_MAGAZINE = "4912099710165"  # 雑誌コード 09971: no magazine's
NEW_DESIGNATION = "2027年1月号"


def _magazines(stack) -> dict:
    """The world's magazines: 百合姫 with 2026年4月号 purchased, 2026年5月号
    want, and 2014年3月号 and 2024年3月号 shelved under one pre-2026 code;
    キャラット with 2026年4月号 shelved (a 出版社 to copy). Returns copy ids
    by 巻次 of 百合姫."""
    copies = {}
    with psycopg.connect(stack["dsn"]) as conn:
        publisher = _publisher(conn, PUBLISHER, "Kaimono")
        for title, code, issues in (
            (
                YURI,
                "13739",
                (
                    ("2026年4月号", OWNED_ISSUE, "2026-02-18", "purchased"),
                    ("2026年5月号", WANTED_ISSUE, "2026-03-18", "want"),
                    ("2014年3月号", SHARED_ISSUE, "2014-01-18", "shelved"),
                    ("2024年3月号", SHARED_ISSUE, "2024-01-18", "shelved"),
                ),
            ),
            (
                CARAT,
                "18633",
                (("2026年4月号", "4912186330467", "2026-02-28", "shelved"),),
            ),
        ):
            (work,) = conn.execute(
                "INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES (%s, %s) "
                "RETURNING id",
                (title, title),
            ).fetchone()
            conn.execute(
                "INSERT INTO magazine_details (著作_id, schedule) VALUES (%s, 'monthly')",
                (work,),
            )
            conn.execute(
                "INSERT INTO 著作_雑誌コード (著作_id, 雑誌コード) VALUES (%s, %s)",
                (work, code),
            )
            (expression,) = conn.execute(
                "INSERT INTO 表現形 (著作_id, language, is_original, "
                "典拠形アクセス・ポイント) VALUES (%s, 'ja', true, %s) RETURNING id",
                (work, f"{title}. ja"),
            ).fetchone()
            conn.execute(
                "INSERT INTO edition_run (表現形_id, edition_type) VALUES (%s, '雑誌')",
                (expression,),
            )
            for designation, jan, released, status in issues:
                (volume,) = conn.execute(
                    "INSERT INTO 巻 (表現形_id, edition_type, 巻次) "
                    "VALUES (%s, '雑誌', %s) RETURNING id",
                    (expression, designation),
                ).fetchone()
                (manifestation,) = conn.execute(
                    "INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示, "
                    '"書籍JANコード", release_date) '
                    "VALUES (%s, '冊子', %s, '通常版', %s, %s) RETURNING id",
                    (volume, publisher, jan, released),
                ).fetchone()
                (copy_id,) = conn.execute(
                    "INSERT INTO 個別資料 (体現形_id, status) VALUES (%s, %s) RETURNING id",
                    (manifestation, status),
                ).fetchone()
                if title == YURI:
                    copies[designation] = copy_id
    return copies


def _new_issue(stack) -> list[tuple]:
    """キャラット 2027年1月号's 体現形: (書籍JANコード, its copies' statuses)."""
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            'SELECT t."書籍JANコード", array(SELECT c.status::text FROM 個別資料 AS c '
            "WHERE c.体現形_id = t.id) "
            "FROM 体現形 AS t JOIN 巻 AS k ON t.巻_id = k.id "
            "JOIN 表現形 AS e ON k.表現形_id = e.id JOIN 著作 AS w ON e.著作_id = w.id "
            "WHERE w.title = %s AND k.巻次 = %s",
            (CARAT, NEW_DESIGNATION),
        ).fetchall()


def test_magazine_scan(stack, world, shop_signed_in):
    """The scan view on 491 codes (shop-magazines D10): typed after ×, an
    owned issue (online); a shared pre-2026 code, each issue its own result;
    a wanted one's card (offline); a pre-2026 code of an issue not
    catalogued (offline); an unknown magazine's code; and an issue of a
    年月次 magazine not catalogued, wanted offline and created when the
    outbox is sent. Carting from the shared code's result
    makes an uncatalogued line (D11), never a jan line."""
    page = shop_signed_in
    copies = _magazines(stack)
    _fresh(page)
    _open_scan(page)
    result = page.locator("#scan-result")
    field = page.locator("#isbn-input")
    # Magazine code typed after clearing the default.
    page.get_by_role("button", name="ISBNを消す").click()
    field.press_sequentially(OWNED_ISSUE)
    with page.expect_request(re.compile(r"/rest/v1/rpc/magazine_code_lookup")):
        field.press("Enter")
    # Owned magazine issue scanned: 「カゴに入れる」 behind the confirmation
    # (test_magazine_till answers it).
    expect(result).to_have_attribute("data-kind", "owned")
    expect(result.locator(".title")).to_have_text(f"{YURI} 2026年4月号")
    expect(result.locator("button.cart-owned")).to_have_text("カゴに入れる")
    # A shared code: each catalogued issue is its own result.
    _type_isbn(page, SHARED_ISSUE)
    expect(result.locator(".title")).to_have_text(
        [f"{YURI} 2014年3月号", f"{YURI} 2024年3月号"]
    )
    expect(result.locator("button.cart-owned")).to_have_count(2)
    # One band for both (shop-scan-verdict D1), first; the code once; each
    # issue's owned copies, and no line repeating 所蔵済み (review M2).
    expect(result.locator(".verdict")).to_have_text("所蔵済み")
    assert result.evaluate(RESULT_CHILDREN)[0] == "verdict"
    assert (result.text_content() or "").count(SHARED_ISSUE) == 1
    expect(result.locator(".owned-copies")).to_have_text(["本棚", "本棚"])
    expect(result.locator(".issue-kind")).to_have_count(0)
    page.context.set_offline(True)
    try:
        # Wanted magazine issue scanned offline: its card, from the snapshot.
        _type_isbn(page, WANTED_ISSUE)
        card = result.locator(f'article.card[data-copy-id="{copies["2026年5月号"]}"]')
        expect(card).to_have_count(1)
        expect(card.locator("button.cart")).to_have_text("カゴに入れる")
        # A pre-2026 code of an issue not catalogued (offline): the year
        # inferred, and creatable by numbered_by_date.
        _type_isbn(page, OLD_ISSUE)
        expect(result).to_have_attribute("data-kind", "issue")
        expect(result.locator(".title")).to_have_text(f"{CARAT} 2025年6月号")
        expect(result.locator(".year-inferred")).to_have_text(
            "2025年と推定（2025年以前のコード）"
        )
        expect(result.locator("button")).to_have_text(["欲しい", "カゴに入れる"])
        # Unknown magazine code (offline, from shop_magazine).
        _type_isbn(page, UNKNOWN_MAGAZINE)
        expect(result).to_have_attribute("data-isbn", UNKNOWN_MAGAZINE)
        expect(result.locator(".verdict")).to_have_text("データベースにありません")
        for scheme, t in _schemes(page):  # muted on the grey fill (D2)
            _paints(
                result.locator(".verdict"), background=FILL[scheme], color=t["muted"]
            )
        page.emulate_media(color_scheme="no-preference")
        expect(result.locator("button")).to_have_count(0)
    finally:
        page.context.set_offline(False)
    # Issue of a known magazine, not catalogued (online): no add.
    _type_isbn(page, NEW_ISSUE)
    expect(result).to_have_attribute("data-kind", "issue")
    expect(result.locator(".title")).to_have_text(f"{CARAT} {NEW_DESIGNATION}")
    expect(result.locator(".verdict")).to_have_text("未登録の号")
    expect(result.locator("button")).to_have_text(["欲しい", "カゴに入れる"])
    assert _new_issue(stack) == []
    # 「カゴに入れる」 on it: a line on the board labelled as the result was
    # (shop:cart-issue), taken off again, and nothing written.
    result.locator("button.cart-issue").click()
    expect(page.locator("#board")).to_be_visible()
    line = page.locator(f'#board-lines li[data-jan="{NEW_ISSUE}"]')
    expect(line.locator(".title")).to_have_text(f"{CARAT} {NEW_DESIGNATION}")
    line.locator("button.remove").click()
    expect(line).to_have_count(0)
    assert _new_issue(stack) == []
    _open_scan(page)
    _type_isbn(page, NEW_ISSUE)
    expect(result.locator(".verdict")).to_have_text("未登録の号")
    # Wanting an uncatalogued issue: 「欲しい」 offline queues issue_want and
    # writes nothing; online, the outbox creates the 巻, its 体現形 with the
    # code, and one want copy (D6, D10).
    page.context.set_offline(True)
    try:
        result.locator("button.want-issue").click()
        expect(result.locator("button.want-issue")).to_have_text("欲しい ✓")
        expect(result.locator("button.want-issue")).to_be_disabled()
        expect(_pending(page)).to_have_text("1")
        assert _new_issue(stack) == []
    finally:
        page.context.set_offline(False)
    _from_menu(page, "#send")
    _await_value(page, lambda: _new_issue(stack), [(NEW_ISSUE, ["want"])])
    expect(_pending(page)).to_have_text("0")
    # 「カゴに入れる」 on the shared code's 2014年3月号: the code places two
    # issues, so the line is uncatalogued, named as the result named it.
    _type_isbn(page, SHARED_ISSUE)
    asked = _answering(page, accept=True)
    result.locator("button.cart-owned").first.click()
    expect(page.locator("#board")).to_be_visible()
    assert asked and asked[0].startswith("この号はすでに持っています")
    other = page.locator("#board-lines li[data-other]")
    expect(other).to_have_count(1)
    expect(other.locator('[data-field="code"]')).to_have_value(SHARED_ISSUE)
    expect(other.locator('[data-field="label"]')).to_have_value(f"{YURI} 2014年3月号")
    expect(page.locator(f'#board-lines li[data-jan="{SHARED_ISSUE}"]')).to_have_count(0)


def test_magazine_till(stack, world, shop_signed_in):
    """Magazine codes on the 会計 board (shop-magazines D11): an owned issue
    put in the cart from its result after the confirmation, the listed
    issue's code, an uncatalogued creatable issue's, a shared pre-2026 code
    and an unknown one; recorded, each line's copy or uncatalogued row. A
    refusal naming a jan line puts it back as an uncatalogued line."""
    page = shop_signed_in
    copies = _magazines(stack)
    wanted, owned = copies["2026年5月号"], copies["2026年4月号"]
    _fresh(page)
    _shows(page, [wanted])  # the snapshot holds this world
    # An owned issue bought again: the result's 「カゴに入れる」 asks first.
    _open_scan(page)
    _type_isbn(page, OWNED_ISSUE)
    asked = _answering(page, accept=True)
    page.locator("#scan-result button.cart-owned").click()
    expect(page.locator("#board")).to_be_visible()
    assert asked and asked[0].startswith("この号はすでに持っています")
    again = page.locator(f'#board-lines li[data-jan="{OWNED_ISSUE}"]')
    expect(again.locator(".title")).to_have_text(f"{YURI} 2026年4月号")
    expect(again.locator("p.mark")).to_be_visible()  # 複本
    # A listed issue scanned at the till: its want copy goes in the cart.
    _scan_to_board(page, WANTED_ISSUE)
    expect(_board_line(page, wanted)).to_have_count(1)
    _await_status(page, stack, wanted, "in cart")
    # Into the cart: a line, and nothing written.
    _scan_to_board(page, NEW_ISSUE)
    created = page.locator(f'#board-lines li[data-jan="{NEW_ISSUE}"]')
    expect(created.locator(".title")).to_have_text(f"{CARAT} {NEW_DESIGNATION}")
    # A shared code at the till, and an unknown magazine code: uncatalogued
    # magazine lines with their codes, the shared one's label prefilled.
    others = page.locator("#board-lines li[data-other]")
    _scan_to_board(page, SHARED_ISSUE)
    _scan_to_board(page, UNKNOWN_MAGAZINE)
    expect(others).to_have_count(2)
    shared, unknown = others.nth(0), others.nth(1)
    for line, code, label in (
        (shared, SHARED_ISSUE, f"{YURI} 2024年3月号"),
        (unknown, UNKNOWN_MAGAZINE, ""),
    ):
        expect(line.locator('[data-field="kind"]')).to_have_value("magazine")
        expect(line.locator('[data-field="code"]')).to_have_value(code)
        expect(line.locator('[data-field="label"]')).to_have_value(label)
    unknown.locator('[data-field="label"]').fill("雑誌")
    page.select_option("#board-store", label=STORE)
    board = page.evaluate('async () => (await import("/shop/cart.js")).readBoard()')
    assert {"jan": NEW_ISSUE, "price": None} in board["lines"]
    assert {"jan": OWNED_ISSUE, "price": None} in board["lines"]
    assert _new_issue(stack) == []  # nothing written before the purchase
    page.click("#board button[type=submit]")
    _await_status(page, stack, wanted, "purchased")
    assert _new_issue(stack) == [(NEW_ISSUE, ["purchased"])]
    with psycopg.connect(stack["dsn"]) as conn:
        statuses = conn.execute(
            "SELECT array_agg(status::text ORDER BY id) FROM 個別資料 WHERE 体現形_id = "
            "(SELECT 体現形_id FROM 個別資料 WHERE id = %s)",
            (owned,),
        ).fetchone()[0]
        uncatalogued = conn.execute(
            "SELECT u.kind::text, u.code, u.label FROM purchase_line_uncatalogued AS u "
            "JOIN purchase_line AS l ON u.purchase_line_id = l.id "
            "JOIN 購入 AS b ON l.購入_id = b.id JOIN 小売店 AS s ON b.小売店_id = s.id "
            "WHERE s.english_name = %s ORDER BY l.line_number",
            (STORE,),
        ).fetchall()
    # A second copy, as an ISBN line's second copy is (RD D12).
    assert statuses == ["purchased", "duplicate"]
    assert uncatalogued == [
        ("magazine", SHARED_ISSUE, f"{YURI} 2024年3月号"),
        ("magazine", UNKNOWN_MAGAZINE, "雑誌"),
    ]
    # A refusal naming its jan line (a stale snapshot placed the code):
    # 「ボードに戻す」 puts that line back as an uncatalogued magazine line.
    op_id = "00000000-0000-4000-8000-000000000009"
    with psycopg.connect(stack["dsn"]) as conn:
        (store,) = conn.execute(
            "SELECT id FROM 小売店 WHERE english_name = %s", (STORE,)
        ).fetchone()
    refused = _refused(
        op_id,
        "purchase",
        {
            "小売店_id": store,
            "purchased_at": "2026-12-14T03:04:00.000Z",
            "currency": "jpy",
            "lines": [{"jan": SHARED_ISSUE, "price": 780}],
            "total": None,
            "taxes": [],
            "prices_exclude_tax": False,
            "tax_free": False,
        },
    )
    refused["reason"] = {
        "code": "22023",
        "message": "line 1: the code places no issue, or more than one",
        "details": "not_placeable line=1",
    }
    page.evaluate(INJECT_ATTENTION, [refused])
    _fresh(page)
    _attention_item(page, op_id).locator("button.back").click()
    expect(page.locator("#board")).to_be_visible()
    back = page.locator("#board-lines li[data-other]")
    expect(back).to_have_count(1)
    expect(back.locator('[data-field="kind"]')).to_have_value("magazine")
    expect(back.locator('[data-field="code"]')).to_have_value(SHARED_ISSUE)
    expect(back.locator('[data-field="label"]')).to_have_value(f"{YURI} 2024年3月号")
    expect(back.locator("input.price")).to_have_value("¥780")
    expect(page.locator(f'#board-lines li[data-jan="{SHARED_ISSUE}"]')).to_have_count(0)


# App design (spec client/app-design; change ui-audit-rules) ----------------
#
# The measuring helpers (tasks 1.2, 1.3). They test structure, not widths in
# pixels: one line box, a shared line, a line's first character (design
# Risks: the test machine's fonts are not iOS's).

# A list of rectangles, grouped into lines: two rectangles share a line when
# each one's vertical middle lies within the other.
_LINES_JS = """
const lineBoxes = (rects) => {
  const lines = [];
  for (const r of [...rects].filter((r) => r.width > 0 && r.height > 0)
    .sort((a, b) => a.top - b.top)) {
    const mid = (r.top + r.bottom) / 2;
    const line = lines.find((l) => mid > l.top && mid < l.bottom
      && (l.top + l.bottom) / 2 > r.top && (l.top + l.bottom) / 2 < r.bottom);
    if (line) {
      line.top = Math.min(line.top, r.top);
      line.bottom = Math.max(line.bottom, r.bottom);
    } else lines.push({top: r.top, bottom: r.bottom});
  }
  return lines;
};
const textNodes = (el) => {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  return nodes;
};
const textLines = (el) => {
  const rects = [];
  for (const node of textNodes(el)) {
    if (!node.data.trim()) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    rects.push(...range.getClientRects());
  }
  return lineBoxes(rects);
};
"""

# Task 1.2: each shown control under `root` (a selector) matching `selector`,
# with its label's line boxes, whether its content is wider than it or cut
# with an ellipsis, and, with `tap`, its tap area: its box, widened to what
# elementFromPoint still finds it at along the lines through its middle (so
# an ::after that extends the hit box counts).
CONTROLS = (
    "(options) => {"
    + _LINES_JS
    + """
  const root = document.querySelector(options.root ?? "body");
  const shown = (el) => el.getClientRects().length > 0
    && getComputedStyle(el).visibility !== "hidden";
  const hits = (el, x, y) => {
    const found = document.elementFromPoint(x, y);
    return found !== null && (found === el || el.contains(found));
  };
  const tapArea = (el) => {
    el.scrollIntoView({block: "center", inline: "center"});
    const r = el.getBoundingClientRect();
    const x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2;
    if (!hits(el, x, y)) return {width: r.width, height: r.height, covered: true};
    let [top, bottom, left, right] = [y, y, x, x];
    while (hits(el, x, top - 1) && top > y - 100) top -= 1;
    while (hits(el, x, bottom + 1) && bottom < y + 100) bottom += 1;
    while (hits(el, left - 1, y) && left > x - 200) left -= 1;
    while (hits(el, right + 1, y) && right < x + 200) right += 1;
    return {width: Math.max(r.width, right - left + 1),
      height: Math.max(r.height, bottom - top + 1)};
  };
  return [...root.querySelectorAll(options.selector)]
    .filter(shown)
    .filter((el) => !options.skip || !el.matches(options.skip))
    .map((el) => {
      const name = (el.textContent.trim() || el.getAttribute("aria-label")
        || el.id || el.tagName).replace(/\\s+/g, " ").slice(0, 40);
      const out = {name, lines: textLines(el).length,
        wide: el.scrollWidth > el.clientWidth,
        ellipsis: getComputedStyle(el).textOverflow === "ellipsis"};
      if (options.tap) out.tap = tapArea(el);
      return out;
    });
}"""
)

# Task 1.3: for an element and character ranges [start, end) of its
# textContent, each range's line boxes and whether it starts a line (no
# character before it in the element, or the last non-blank one before it is
# on an earlier line).
TEXT_RANGES = (
    "(el, ranges) => {"
    + _LINES_JS
    + """
  const nodes = textNodes(el);
  const at = (offset) => {
    for (const node of nodes) {
      if (offset <= node.data.length) return [node, offset];
      offset -= node.data.length;
    }
    throw new Error("offset past the text");
  };
  const linesOf = (start, end) => {
    const range = document.createRange();
    range.setStart(...at(start));
    range.setEnd(...at(end));
    return lineBoxes(range.getClientRects());
  };
  const text = el.textContent;
  return ranges.map(([start, end]) => {
    const lines = linesOf(start, end);
    let before = start - 1;
    while (before >= 0 && !text[before].trim()) before -= 1;
    const first = linesOf(start, start + 1)[0];
    const prev = before >= 0 ? linesOf(before, before + 1).at(-1) : null;
    return {lines, starts: !prev || first.top >= prev.bottom - 1};
  });
}"""
)


def _text_ranges(locator, ranges: list[tuple[int, int]]) -> list[dict]:
    return locator.evaluate(TEXT_RANGES, ranges)


def _same_line(a: dict, b: dict) -> bool:
    """Whether two ranges (from _text_ranges) have a line box in common."""
    return any(
        x["top"] < (y["top"] + y["bottom"]) / 2 < x["bottom"]
        for x in a["lines"]
        for y in b["lines"]
    )


def _controls(page, selector: str, root: str = "body", **options) -> list[dict]:
    return page.evaluate(CONTROLS, {"selector": selector, "root": root, **options})


def _one_line(page, selector: str, where, root: str = "body", **options) -> None:
    """Each shown control's label on one line, nothing wider than its control
    and no ellipsis (spec client/app-design: A label stays on one line)."""
    controls = _controls(page, selector, root, **options)
    assert controls, (where, selector)
    bad = [c for c in controls if c["lines"] > 1 or c["wide"] or c["ellipsis"]]
    assert not bad, f"{where}: {bad}"


def _tap_44(page, selector: str, where, root: str = "body") -> None:
    """Each shown control's tap area at least 44 × 44 (spec client/app-design:
    Every control has a 44 px tap area). WebKit may lay a 44 px box out a
    fraction short."""
    controls = _controls(page, selector, root, tap=True)
    assert controls, (where, selector)
    small = [
        c for c in controls if c["tap"]["width"] < 43.5 or c["tap"]["height"] < 43.5
    ]
    assert not small, f"{where}: {small}"


# A disclosure's summary is a label, except a purchase row's, which is the
# row itself on two lines (spec client/shopping-pwa: Every row laid out alike).
LABELLED = "button, summary"
NOT_LABELS = "#purchase-list summary"
# The header's view name, the pill, ☰ and the open menu's entries, and each
# line of its 同期 section (spec client/app-design: The header at 320 px).
HEADER_LINES = "h1, button, summary, #menu-sync p"
SYNC_LINES = ("#pending", "#unsent", "#kept-adds", "#last-sync", "#storage", "#send")


# True once --header-height (app.js, a ResizeObserver) is the header's height.
HEADER_HEIGHT_SET = """() => {
  const set = parseFloat(getComputedStyle(document.documentElement)
    .getPropertyValue("--header-height"));
  const box = document.querySelector("header").getBoundingClientRect().height;
  return Math.abs(set - box) < 0.5;
}"""


def test_labels_and_tap_areas(stack, world, no_candidates, shop_signed_in):
    """Scenarios (client/app-design): 新刊's actions with a cover at 390 px;
    Every label in the shop at 320 px; The header at 320 px; Controls on the
    list; 新刊's controls. One world: the list, the 会計 board with two lines,
    a purchase on 購入履歴, and a 新刊 candidate with an Amazon cover."""
    page = shop_signed_in
    covered = _isbn13("978400000081")

    def host(route):
        mine = route.request.url == _amazon_url(covered)
        route.fulfill(
            body=(FIXTURE_COVER if mine else FIXTURE_PLACEHOLDER).read_bytes(),
            content_type="image/jpeg" if mine else "image/gif",
            headers=COVER_CORS,
        )

    page.route(COVER_ROUTE, host)
    candidate = add_candidate(stack, "81", covered)
    with psycopg.connect(stack["dsn"]) as conn:
        _record(
            conn,
            datetime.now(ZoneInfo("Asia/Tokyo")) - timedelta(minutes=5),
            [{"個別資料_id": world["e"], "price": 500}],
        )
    _cart_of_two(stack, world, page)  # reloads: the board has two lines
    # A refused purchase, so 購入履歴 has buttons to measure (the outbox
    # row's 同期 no longer stands in on every view); cleared before the
    # header's check, where the pill should say offline.
    refused = "00000000-0000-4000-8000-000000000009"
    page.evaluate(INJECT_ATTENTION, [_refused(refused, "purchase", {"lines": []})])
    page.evaluate("() => document.dispatchEvent(new Event('shop:queue'))")
    card = _candidate_card(page, candidate)
    try:
        # 新刊's actions with a cover at 390 px, in Japanese; then 新刊's
        # controls and the header's, each a 44 px tap area.
        page.set_viewport_size({"width": 390, "height": 844})
        _open_triage(page)
        expect(card.locator(".cover-box > img")).to_have_js_property(
            "naturalWidth", 299
        )
        actions = card.locator("button")
        expect(actions).to_have_text(["買いたい", "後で", "調べる", "見送り"])
        root = f'#view-triage article.candidate[data-copy-id="{candidate}"]'
        _one_line(page, "button", "新刊 390 ja", root)
        _tap_44(page, "button", "新刊 390", "#view-triage")
        _tap_44(page, "button", "header 390", "header")
        # Controls on the list: the presets, the store picker, the filter's
        # chips (its disclosure open) and the cards' buttons.
        _from_menu(page, '[data-menu="list"]')
        page.locator("#free summary").click()
        expect(page.locator("#free .chip").first).to_be_visible()
        # A chip drawn 36 px tall, as on the iPhone (this machine's fonts make
        # its line taller): its tap area is still 44 px (design D5), with the
        # 出版社 group narrowed so its two chips take two rows, whose hit
        # boxes must not overlap.
        page.add_style_tag(
            content="#free .chip { height: 36px; min-height: 0; }"
            ' #free [data-kind="publishers"] .chips { max-width: 9rem; }'
        )
        expect(page.locator("#free .chip").first).to_have_js_property(
            "offsetHeight", 36
        )
        rows = page.evaluate(
            """() => new Set([...document.querySelectorAll(
              '#free [data-kind="publishers"] .chip')].map((c) => c.offsetTop)).size"""
        )
        assert rows == 2, rows
        _tap_44(page, "button, select, summary", "list 390", "#view-list")
        page.locator("#free summary").click()
        # Every label in the shop at 320 px, and the header with ☰ open, in
        # Japanese and then in English.
        page.set_viewport_size({"width": 320, "height": 844})
        for lang in ("ja", "en"):
            _from_menu(page, f'[data-lang="{lang}"]')
            _from_menu(page, '[data-menu="list"]')
            _one_line(page, LABELLED, (lang, "list"), "main", skip=NOT_LABELS)
            _open_scan(page)
            _one_line(page, LABELLED, (lang, "scan"), "main", skip=NOT_LABELS)
            for view, ready in (
                ("search", "#add-form button[type=submit]"),
                ("checkout", "#board"),
                ("purchases", "#purchase-list summary"),
                ("triage", f"{root} .actions"),
            ):
                _from_menu(page, f'[data-menu="{view}"]')
                if view == "search":
                    # A title with no match: the add form's buttons, now the
                    # outbox row's no longer stand in.
                    page.fill("#search-input", "該当しない書名")
                expect(page.locator(ready).first).to_be_visible()
                _one_line(page, LABELLED, (lang, view), "main", skip=NOT_LABELS)
        # The header at 320 px: the pill showing and ☰ open, with something
        # waiting so that the 同期 section shows every line: a kept add, then
        # offline a write and an add, beside 最終同期 and the storage line.
        with psycopg.connect(stack["dsn"]) as conn:
            (add_id,) = conn.execute(
                "INSERT INTO shop_add (op_id, isbn) VALUES (gen_random_uuid(), %s) "
                "RETURNING id",
                (KEPT[0],),
            ).fetchone()
            conn.execute("SELECT keep_add(%s, 'not_found')", (add_id,))
        page.evaluate(CLEAR_ATTENTION)
        _from_menu(page, '[data-lang="ja"]')
        _from_menu(page, '[data-menu="list"]')
        _from_menu(page, "#send")
        expect(page.locator("#kept-adds")).to_have_js_property("hidden", False)
        page.context.set_offline(True)
        try:
            _cart_button(page, world["a2"]).click()
            _add_scanned(page, UNTRACKED)
            expect(_pill(page)).to_have_text("オフライン · 2")
            # One height per row (client/shopping-pwa: Buttons share one
            # size): the header's pill and ☰.
            bar = page.evaluate(BOXES, "#status-pill, #menu-button")
            assert len(bar) == 2 and len({box[4] for box in bar}) == 1, bar
            for lang in ("ja", "en"):
                _from_menu(page, f'[data-lang="{lang}"]')
                _open_menu(page)
                for line in SYNC_LINES:
                    expect(page.locator(line)).to_be_visible()
                _one_line(page, HEADER_LINES, (lang, "header"), "header")
                # The sticky headings' offset (design Risks): --header-height
                # is the header's measured height, also when it wraps.
                page.wait_for_function(HEADER_HEIGHT_SET)
                header = page.evaluate(
                    """() => { const h = document.querySelector("header");
                      return [h.scrollWidth, h.clientWidth]; }"""
                )
                assert header[0] <= header[1], (lang, header)
                page.keyboard.press("Escape")
            # In English on 新刊, with the pill, the bar wraps to two rows
            # (D2); --header-height follows it.
            _from_menu(page, '[data-menu="triage"]')
            expect(page.locator("header h1")).to_contain_text("Newly published")
            page.wait_for_function(HEADER_HEIGHT_SET)
            height = page.evaluate("document.querySelector('header').offsetHeight")
            assert height > 60, height  # two rows, not one
        finally:
            page.context.set_offline(False)
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


IMPRINT = ("ASCII Media Works", "ASCII MEDIA WORKS")  # sample names (spec)
# A Japanese 出版社 and シリーズ whose want-list heading is wider than 320 px:
# with no space to break at, a name could split anywhere (review I1). Named
# 買物試験… so that _clear_world removes the シリーズ.
IMPRINT_JA = (f"{TITLE}スクウェア・エニックス", f"{TITLE}ガンガンコミックスONLINE")
# Titles of 20 to 46 characters, katakana with a small kana and a 長音符 in
# every three: at any line length from 10 to 23 characters one of them fills
# its last line exactly, the case where a 巻次 is pushed onto a line alone.
SWEEP = [f"{TITLE}" + ("シャー" * 16)[: n - len(TITLE)] for n in range(20, 47)]
NO_LINE_START = set("。、ー") | set("ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ")

# A separator drawn by CSS (::before or ::after of an imprint part) that
# starts a line: a ::before when its part's first box starts a line (at the
# line's left edge, below the first line); an ::after when its part's last
# box reaches half a line or more below the part's last character.
SEPARATOR_STARTS_LINE = """(p) => {
  const left = p.getBoundingClientRect().left
    + parseFloat(getComputedStyle(p).paddingLeft);
  const firstTop = p.getClientRects()[0].top;
  const bad = [];
  for (const part of p.children) {
    const boxes = part.getClientRects();
    if (!boxes.length) continue;
    if (getComputedStyle(part, "::before").content.includes("·")) {
      const box = boxes[0];
      if (box.left - left < 1 && box.top > firstTop + 1) bad.push(["before", part.textContent]);
    }
    if (getComputedStyle(part, "::after").content.includes("·")) {
      const range = document.createRange();
      const node = [...part.childNodes].reverse().find((n) => n.nodeType === 3 && n.data.trim());
      const end = node.data.trimEnd().length;
      range.setStart(node, end - 1);
      range.setEnd(node, end);
      const char = range.getClientRects()[0];
      // Half a line below: room for a line box of its own.
      if (boxes[boxes.length - 1].bottom > char.bottom + char.height / 2) bad.push(["after", part.textContent]);
    }
  }
  return bad;
}"""


def _title_faults(locator, title: str, volume: str, where: str) -> list:
    """A title's faults (on the view `where`): its 巻次 not on the line of
    the title's last character, and each 。、ー or small kana that starts a
    line."""
    text = locator.text_content() or ""
    start = text.index(title)
    end = start + len(title)
    at = text.index(volume, end)
    kinsoku = [i for i in range(start, end) if text[i] in NO_LINE_START]
    last, vol, *rest = _text_ranges(
        locator,
        [(end - 1, end), (at, at + len(volume)), *((i, i + 1) for i in kinsoku)],
    )
    faults = [] if _same_line(last, vol) else [(where, "巻次 alone", title)]
    faults += [
        (where, "starts a line", text[i], title)
        for i, r in zip(kinsoku, rest)
        if r["starts"]
    ]
    return faults


def _words_split(locator, parts) -> list:
    """Each word of `parts` (in the locator's text) on more than one line."""
    text = locator.text_content() or ""
    words = []
    for part in parts:
        offset = text.index(part)
        for word in re.finditer(r"\S+", part):
            words.append((offset + word.start(), offset + word.end()))
    ranges = _text_ranges(locator, words)
    return [text[s:e] for (s, e), r in zip(words, ranges) if len(r["lines"]) != 1]


def _settled(page, selector: str, timeout: float = 10) -> None:
    """Waits for the fonts, then re-reads the boxes of `selector`'s elements
    until two reads 250 ms apart agree. Measured about 200 ms after a
    reload, WebKit's line boxes for the cards' kana were not yet final."""
    page.evaluate("document.fonts.ready.then(() => true)")
    read = """(els) => els.map((el) => {
      const r = el.getBoundingClientRect();
      return [r.width, r.height];
    })"""
    deadline = time.monotonic() + timeout
    last = page.eval_on_selector_all(selector, read)
    while True:
        page.wait_for_timeout(250)
        now = page.eval_on_selector_all(selector, read)
        if now and now == last:
            return
        assert time.monotonic() < deadline, (selector, last, now)
        last = now


def test_names_break_between_parts(stack, world, shop_signed_in):
    """Scenarios (client/app-design): A long title at 320 px; An imprint at
    320 px; An ISBN at 320 px. Long titles with 巻次 12 under the imprint
    ASCII Media Works · ASCII MEDIA WORKS. Each volume has two 体現形: one
    with a copy in the cart, shown as a card on the list and in 検索 (whose
    card, standing alone, shows the imprint) and as a 会計 board line; one
    with an owned copy only, shown as a 検索 result, a scan result and an
    ISBN-only board line, each a line of text. None breaks a name inside
    it."""
    page = shop_signed_in
    with psycopg.connect(stack["dsn"]) as conn:
        publisher = _publisher(conn, IMPRINT[0], IMPRINT[0])
        (series,) = conn.execute(
            "INSERT INTO シリーズ (出版社_id, name, 読み) "
            "VALUES (%s, %s, 'アスキーメディアワークス') RETURNING id",
            (publisher, IMPRINT[1]),
        ).fetchone()
        build = _Builder(conn)
        build.isbns = 100  # past the world's ISBNs
        copies, owned = {}, {}
        for n, title in enumerate(SWEEP):
            copy_id, manifestation = build.copy(
                build.work(title), "12", publisher, "in cart", series
            )
            copies[copy_id] = title
            isbn = _isbn13(f"97840099{200 + n:04d}")
            (other,) = conn.execute(
                "INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示) "
                "SELECT 巻_id, キャリア種別, %s, 出版社_id, 版表示 FROM 体現形 "
                "WHERE id = %s RETURNING id",
                (isbn, manifestation),
            ).fetchone()
            conn.execute(
                "INSERT INTO 個別資料 (体現形_id, status) VALUES (%s, 'purchased')",
                (other,),
            )
            owned[other] = (isbn, title)
        publisher_ja = _publisher(conn, IMPRINT_JA[0], "Square Enix")
        (series_ja,) = conn.execute(
            "INSERT INTO シリーズ (出版社_id, name, 読み) "
            "VALUES (%s, %s, 'カイモノガンガン') RETURNING id",
            (publisher_ja, IMPRINT_JA[1]),
        ).fetchone()
        build.copy(build.work(f"{TITLE}ガンガン"), "1", publisher_ja, "want", series_ja)
    page.set_viewport_size({"width": 320, "height": 844})
    try:
        # Each owned ISBN as an ISBN-only line on the board (its title from
        # the snapshot, D27), as scanning it there would add it.
        page.evaluate(
            """async (isbns) => {
              const cart = await import("/shop/cart.js");
              for (const isbn of isbns) await cart.addBoardIsbn(isbn);
            }""",
            [isbn for isbn, _ in owned.values()],
        )
        _fresh(page)
        faults = []
        for copy_id in copies:
            expect(_card(page, copy_id)).to_be_visible()
        _settled(page, "#list article.card .title")
        # The want list's headings name the 出版社 and シリーズ: each name
        # whole on its lines, and 「›」 never starting a line.
        for names in (IMPRINT, IMPRINT_JA):
            title = page.locator("#list h2.group-series", has_text=names[0])
            expect(title).to_have_count(1)
            faults += [("heading split", w) for w in _words_split(title, names)]
            text = title.text_content() or ""
            at = text.index("›")
            (mark,) = _text_ranges(title, [(at, at + 1)])
            if mark["starts"]:
                faults.append(("› starts a line", text))
        for copy_id, title in copies.items():
            card = _card(page, copy_id)
            faults += _title_faults(card.locator(".title"), title, "12", "card")
        _open_board(page)
        for copy_id in copies:
            expect(_board_line(page, copy_id)).to_be_visible()
        for isbn, title in owned.values():
            line = page.locator(f'#board-lines li[data-isbn="{isbn}"] .title')
            expect(line).to_contain_text(title)
        _settled(page, "#board-lines .title")
        board = [(_board_line(page, c), t) for c, t in copies.items()]
        board += [
            (page.locator(f'#board-lines li[data-isbn="{isbn}"]'), title)
            for isbn, title in owned.values()
        ]
        for line, title in board:
            faults += _title_faults(line.locator(".title"), title, "12", "board")
            isbn = line.locator(".isbn")
            (whole,) = _text_ranges(isbn, [(0, len(isbn.text_content() or ""))])
            if len(whole["lines"]) != 1:
                faults.append(("ISBN split", isbn.text_content()))
        _open_search(page)
        page.fill("#search-input", f"{TITLE}シャ")
        for manifestation in owned:
            expect(
                page.locator(
                    f'#search-results li[data-manifestation-id="{manifestation}"]'
                )
            ).to_be_visible()
        _settled(page, "#search-results .title")
        for manifestation, (_, title) in owned.items():
            result = page.locator(
                f'#search-results li[data-manifestation-id="{manifestation}"]'
            )
            faults += _title_faults(result.locator(".title"), title, "12", "search")
        # The imprint on a card standing alone (検索): on the list, the
        # section heading names it (shop-native-chrome D8).
        alone = page.locator(
            f'#search-results article.card[data-copy-id="{next(iter(copies))}"]'
        )
        expect(alone).to_be_visible()
        imprint = alone.locator(".imprint")
        faults += [("split", word) for word in _words_split(imprint, IMPRINT)]
        faults += imprint.evaluate(SEPARATOR_STARTS_LINE)
        _open_scan(page)
        for isbn, title in owned.values():
            _type_isbn(page, isbn)
            result = page.locator(f'#scan-result[data-isbn="{isbn}"]')
            expect(result.locator(".title")).to_contain_text(title)
            _settled(page, "#scan-result .title")
            faults += _title_faults(result.locator(".title"), title, "12", "scan")
        assert not faults, "\n".join(map(str, faults))
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


# The board's fields as the owner sees them: the store, money fields, receipt
# number, 持ち帰り済み, and each line's key and typed fields.
BOARD_FIELDS = """() => {
  const f = document.getElementById("board");
  return {
    store: f.store.selectedOptions[0]?.textContent,
    total: f.total.value,
    tax: f.tax.value,
    number: f.store_transaction_id.value,
    home: f.brought_home.checked,
    lines: [...document.querySelectorAll("#board-lines li")].map((li) => [
      li.dataset.copyId ?? li.dataset.lineKey,
      ...[...li.querySelectorAll("[data-field]")].map((el) => el.value),
    ]),
  };
}"""


def _board_at_store(page, stack, world) -> int:
    """The board open at the test store with world c's queued copy put in the
    cart; returns that copy."""
    _fresh(page)
    _preset(page, "used")
    copy = world["c"]["queued"]
    _cart_button(page, copy).click()
    _await_status(page, stack, copy, "in cart")
    _open_board(page)
    page.select_option("#board-store", label=STORE)
    expect(_board_line(page, copy)).to_have_count(1)
    return copy


def test_board_other_line_keeps_typing(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: Adding a line leaves the owner's typing
    where it is): The owner has moved on; The new line takes the focus. #441:
    「＋ その他の明細」 focused the new 品名 after its redraw, so what the
    owner typed in the tax meanwhile went into 品名."""
    page = shop_signed_in
    _board_at_store(page, stack, world)
    page.evaluate(HOLD_SHOP_COPY)
    try:
        page.click("#add-other")
        page.wait_for_function("() => window.__held > 0")  # its redraw waits
        page.click("#tax")  # the owner goes on to the tax
    finally:
        page.evaluate("() => { window.__release = true; }")
    other = page.locator("#board-lines li[data-other]")
    expect(other).to_have_count(1)  # drawn: the handler has gone on
    page.keyboard.type("90")
    expect(page.locator("#tax")).to_have_value("90")
    expect(other.locator("[data-field=label]")).to_have_value("")
    expect(page.locator("#tax")).to_be_focused()
    # The field that keeps the focus through the tap (Safari doesn't focus a
    # tapped button; Playwright's WebKit click does, so the tap is a click
    # event alone): typing in it, and tapping it again, fire no focusin.
    receipt = page.locator("#receipt")
    for count, act, then, value in (
        (2, lambda: page.keyboard.type("1"), "", "^1$"),  # the input guard
        # The pointerdown guard; the tap may put the caret before the 1.
        (3, lambda: page.click("#receipt"), "2", "^(12|21)$"),
    ):
        receipt.focus()
        page.evaluate(HOLD_SHOP_COPY)
        try:
            page.locator("#add-other").dispatch_event("click")
            page.wait_for_function("() => window.__held > 0")
            act()
        finally:
            page.evaluate("() => { window.__release = true; }")
        expect(other).to_have_count(count)
        page.keyboard.type(then)
        expect(receipt).to_be_focused()
        expect(receipt).to_have_value(re.compile(value))
    # With no other tap, the new line takes the focus.
    page.click("#add-other")
    expect(other).to_have_count(4)
    expect(other.last.locator("[data-field=label]")).to_be_focused()


def test_board_kept_across_reload(stack, world, shop_signed_in):
    """Scenarios (client/shopping-pwa: The 会計 board is kept across a
    reload): A receipt kept across a reload; Nothing kept once recorded or
    cleared. (The app reopens on 新刊 when it was shown last): The app
    reopens on 会計 while a receipt is entered; Otherwise the app opens on
    the shopping list. #445: only the lines were kept."""
    page = shop_signed_in
    board = page.locator("#view-checkout")
    copy = _board_at_store(page, stack, world)
    _price(page, copy).fill("660")
    page.click("#add-other")
    other = page.locator("#board-lines li[data-other]")
    expect(other.locator("[data-field=label]")).to_be_focused()
    other.locator("[data-field=label]").fill("レジ袋")
    other.locator("[data-field=price]").fill("11")
    page.fill("#receipt", "1,000")
    page.fill("#board input[name=store_transaction_id]", "1234")
    page.locator("#board input[name=brought_home]").check()
    page.fill("#tax", "90")  # not left: no change event, so not tidied
    before = page.evaluate(BOARD_FIELDS)
    page.reload()
    _app_shown(page)
    expect(board).to_be_visible()  # reopened on 会計, with no menu tap (D5)
    expect(page.locator("#board-lines li")).to_have_count(len(before["lines"]))
    after = page.evaluate(BOARD_FIELDS)
    assert after == {**before, "tax": "¥90"}  # tidied as it is restored
    # Recorded: nothing of it is kept, and the app reopens on the list, even
    # after a reload while the purchase's redraw is still under way.
    page.evaluate(HOLD_AFTER_PURCHASE)
    page.click("#board button[type=submit]")
    # Queued (the note follows recordPurchase); the redraw before
    # resetBoard waits on the held read.
    expect(page.locator("#board-recorded")).to_be_visible()
    page.wait_for_function("() => window.__held > 0")
    lines = page.locator("#board-lines li")
    expect(lines).to_have_count(len(before["lines"]))  # not redrawn yet
    page.reload()
    _app_shown(page)
    _await_status(page, stack, copy, "purchased")
    expect(page.locator("#view-list")).to_be_visible()
    _open_board(page)
    expect(page.locator("#receipt")).to_have_value("")
    # Cleared: the store stays chosen (D28), but no receipt is kept, so the
    # app again reopens on the list.
    page.select_option("#board-store", label=STORE)
    page.fill("#receipt", "2,000")
    page.once("dialog", lambda d: d.accept())
    page.click("#clear-board")
    expect(page.locator("#receipt")).to_have_value("")
    page.reload()
    _app_shown(page)
    expect(page.locator("#view-list")).to_be_visible()
    _open_board(page)
    expect(page.locator("#receipt")).to_have_value("")
    expect(page.locator("#board-store option:checked")).to_have_text(STORE)
    # A purchase whose redraw fails once queued: the board still resets and is
    # kept again, so the next receipt survives a reload.
    page.click("#add-other")
    other.locator("[data-field=label]").fill("レジ袋")
    other.locator("[data-field=price]").fill("11")
    page.evaluate(HOLD_AFTER_PURCHASE, True)
    page.click("#board button[type=submit]")
    expect(page.locator("#board-recorded")).to_be_visible()
    page.fill("#receipt", "500")
    page.reload()
    _app_shown(page)
    expect(board).to_be_visible()
    expect(page.locator("#receipt")).to_have_value("¥500")


# A refusal reaches the client whole (#488, purchase-refusals) ---------------


def test_refused_purchase_reaches_attention(stack, world, shop_signed_in):
    """Scenario (client/shopping-pwa: A refused purchase reaches 要確認, not
    offline): a queued purchase of a copy already on a purchase line is refused
    with 55000 (Japanese in its DETAIL), moves to the writes needing attention,
    and the write queued behind it is sent."""
    page = shop_signed_in
    _fresh(page)
    a1, a2 = world["a1"], world["a2"]
    with psycopg.connect(stack["dsn"]) as conn:
        _record(conn, datetime.now(ZoneInfo("Asia/Tokyo")), [{"個別資料_id": a1}])
        (store,) = conn.execute(
            "SELECT id FROM 小売店 WHERE english_name = %s", (STORE,)
        ).fetchone()
    refused = "00000000-0000-4000-8000-0000000000b1"
    later = "00000000-0000-4000-8000-0000000000b2"
    page.evaluate(
        INJECT_OUTBOX,
        {
            "op_id": refused,
            "kind": "purchase",
            "payload": {
                "小売店_id": store,
                "purchased_at": "2026-12-19T01:00:00.000Z",
                "currency": "jpy",
                "lines": [{"個別資料_id": a1}],
            },
            "created_at": "2026-12-19T01:00:00.000Z",
            "attempts": 0,
            "last_error": None,
        },
    )
    page.evaluate(
        INJECT_OUTBOX,
        {
            "op_id": later,
            "kind": "status",
            "payload": {"id": a2, "from": "want", "to": "in cart", "label": "a2"},
            "created_at": "2026-12-19T01:00:01.000Z",
            "attempts": 0,
            "last_error": None,
        },
    )
    page.evaluate("document.dispatchEvent(new CustomEvent('shop:queue'))")
    _from_menu(page, "#send")
    _await_status(page, stack, a2, "in cart")
    expect(_attention_item(page, refused)).to_contain_text("(55000)")
    expect(_pill(page)).to_contain_text("要確認 1")
    expect(_pill(page)).not_to_contain_text("オフライン")
    assert page.evaluate(READ_OUTBOX) == []


def test_refusals_with_japanese_text_keep_their_code(stack, owner, world):
    """Scenarios (platform/api-access: A 55000 refusal with a Japanese DETAIL
    keeps its code; ... with a Japanese message keeps its code), through
    envoy at aal2."""
    anon = stack["keys"]["ANON_KEY"]
    token = owner_mfa.sign_in_aal2(API, anon, EMAIL, PASSWORD, fresh_code(owner))[
        "access_token"
    ]
    a1 = world["a1"]
    with psycopg.connect(stack["dsn"], autocommit=True) as conn:
        at = datetime.now(ZoneInfo("Asia/Tokyo"))
        _record(conn, at, [{"個別資料_id": a1}])
        (store,) = conn.execute(
            "SELECT id FROM 小売店 WHERE english_name = %s", (STORE,)
        ).fetchone()
        variant = _variant(conn, f"{TITLE}変種")
        (publisher,) = conn.execute(
            "SELECT id FROM 出版社 WHERE native_name = %s", (PUBLISHER,)
        ).fetchone()
        conn.execute("SELECT _link_variant(%s, %s)", (variant, publisher))

    def call(function: str, body: dict) -> requests.Response:
        return requests.post(
            f"{API}/rest/v1/rpc/{function}",
            headers={"apikey": anon, "Authorization": f"Bearer {token}"},
            json=body,
            timeout=20,
        )

    reply = call(
        "record_purchase",
        {
            "op_id": "00000000-0000-4000-8000-0000000000c1",
            "小売店_id": store,
            "purchased_at": (at - timedelta(days=1)).isoformat(),
            "currency": "jpy",
            "lines": [{"個別資料_id": a1}],
        },
    )
    body = reply.json()
    assert body["code"] == "55000", reply.text
    assert body["details"] == f"個別資料_id={a1} has a purchase line", reply.text

    reply = call(
        "create_publisher_for_variant",
        {
            "variant_id": variant,
            "native_name": f"{TITLE}別社",
            "english_name": "Kaimono Other",
        },
    )
    body = reply.json()
    assert body["code"] == "55000", reply.text
    assert body["message"] == f"variant {variant} is linked to another 出版社", (
        reply.text
    )
