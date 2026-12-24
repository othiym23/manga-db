"""The shop app's 同人誌 entry form (change doujinshi-entry, part one: D5,
D13–D16, D24; spec client/shopping-pwa, "A 同人誌 is entered from the
market") in WebKit, against the local stack, reusing test_shop_stack.py's
world, fixtures and helpers. Runs only with `pytest -m stack`.

The form's clock is Playwright's (`page.clock.set_fixed_time`), and only while
the page is offline or sends nothing: a session whose expiry the page reads
against a far-off clock would be refreshed on every request, rotating the
shared context's refresh token.
"""

import base64
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import owner_mfa
import psycopg
import pytest
import requests
from playwright.sync_api import expect

from tests.deploy import test_shop_stack as shop_stack
from tests.deploy.conftest import API, EMAIL, PASSWORD, docker_available, fresh_code
from tests.deploy.make_cover_fixtures import COVER
from tests.deploy.test_shop_stack import (
    _circle_book,
    _open_search,
    _record,
    CIRCLE,
    DOUJINSHI_OWNED,
    DOUJINSHI_PENDING,
    DOUJINSHI_WANT,
    MARKET,
    SHOP,
    SHOP_VIEWPORT,
    TITLE,
    _app_shown,
    _circle,
    _device_queues,
    _from_menu,
    _fresh,
    _open_menu,
    _preset,
    _shop_context,
    _await_status,
    _card,
    _sync_idle,
)

# test_shop_stack.py's fixtures, bound here so pytest finds them (an import
# of each would be shadowed by the test parameters that name them).
world = shop_stack.world
doujinshi = shop_stack.doujinshi
shop_aal2_context = shop_stack.shop_aal2_context
shop_signed_in = shop_stack.shop_signed_in

pytestmark = [
    pytest.mark.stack,
    pytest.mark.skipif(not docker_available(), reason="Docker is not available"),
]

TOKYO = ZoneInfo("Asia/Tokyo")
NEKO = "試験ねこ工房"


@pytest.fixture
def entry_events(stack, world):
    """コミックマーケット 110 (no schedule) and 120 (2030-08-10 to 08-12),
    noted 買物試験, so `world`'s teardown clears them."""
    with psycopg.connect(stack["dsn"]) as conn:
        (event,) = conn.execute(
            "SELECT id FROM 即売会 WHERE 優先名称 = %s", (MARKET,)
        ).fetchone()
        ids = {}
        for round_ in (110, 120):
            (ids[round_],) = conn.execute(
                "INSERT INTO 即売会_回次 (即売会_id, 回次, notes) VALUES (%s, %s, %s) "
                "RETURNING id",
                (event, round_, TITLE),
            ).fetchone()
        conn.execute(
            "INSERT INTO 即売会_回次_開催 (即売会_回次_id, 開催地, first_day, last_day) "
            "VALUES (%s, '東京ビッグサイト', '2030-08-10', '2030-08-12')",
            (ids[120],),
        )
    return {"event": event, **ids}


# The draft the form keeps in prefs (D13), or null.
READ_DRAFT = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const request = open.result.transaction("prefs").objectStore("prefs").get("entryDraft");
    request.onerror = () => reject(request.error);
    request.onsuccess = () => { open.result.close(); resolve(request.result ?? null); };
  };
})"""


def _open_form(page) -> None:
    """The market preset's 「同人誌を登録」."""
    _from_menu(page, '[data-menu="list"]')
    _preset(page, "market")
    page.click("#add-doujinshi")
    expect(page.locator("#view-doujinshi")).to_be_visible()


def _choose_circle(page, query: str, name: str) -> None:
    page.fill("#entry-circle-query", query)
    page.locator("#entry-circle-matches button", has_text=name).click()
    expect(page.locator("#entry-chosen li", has_text=name)).to_be_visible()


def _new_circle(page, name: str, reading: str) -> None:
    page.click("#entry-new-circle")
    page.fill("#entry-new-name", name)
    page.fill("#entry-new-reading", reading)


def _rating(page, informal: str) -> None:
    page.locator("#entry-rating button", has_text=informal).click()


def _status(page, status: str):
    return page.locator(f'#entry-status button[data-status="{status}"]')


def _event(page, round_: int | str) -> None:
    page.select_option("#entry-event", label=MARKET)
    page.fill("#entry-round", str(round_))


# entry-form.js swallows a click where 「送信」 was for this long after a
# send (a double tap's second tap); a test's next tap waits it out, as a
# person's would.
DOUBLE_TAP_MS = 500


def _closed_on_send(page) -> None:
    expect(page.locator("#view-doujinshi")).to_be_hidden()
    page.wait_for_timeout(DOUBLE_TAP_MS + 100)


def _send(page) -> None:
    page.click("#entry-send")
    _closed_on_send(page)


def _outbox(page) -> list:
    return _device_queues(page)["outbox"]


def _kinds(page) -> list:
    """The outbox's kinds, sorted (it is read in op id order)."""
    return sorted(entry["kind"] for entry in _outbox(page))


def _form_date(page) -> str:
    """The form's date, from whichever control it shows (D14)."""
    day = page.locator("#entry-day")
    return (day if day.is_visible() else page.locator("#entry-date")).input_value()


def _await_sent(page, timeout_ms: int = 20_000) -> None:
    """Until the outbox is empty (each poll a page wait, not a sleep)."""
    for _ in range(timeout_ms // 100):
        queues = _device_queues(page)
        if not queues.get("outbox") and not queues.get("attention"):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"still queued: {_device_queues(page)}")


def _entered(stack, title: str) -> dict:
    """The 同人誌 titled `title`: its circles' names in order, its
    publication date, and its one copy's status, purchase day in Japan and
    purchase_item count, and the 回次 of its event (or None)."""
    with psycopg.connect(stack["dsn"]) as conn:
        book, published = conn.execute(
            "SELECT id, publication_date FROM 同人誌 WHERE title = %s", (title,)
        ).fetchone()
        circles = [
            name
            for (name,) in conn.execute(
                "SELECT s.優先名称 FROM 同人誌_サークル AS l JOIN サークル AS s "
                "ON s.id = l.サークル_id WHERE l.同人誌_id = %s ORDER BY l.display_order",
                (book,),
            )
        ]
        copy, status, day = conn.execute(
            "SELECT id, status::text, (purchase_date AT TIME ZONE 'Asia/Tokyo')::date "
            "FROM 個別資料 WHERE 同人誌_id = %s",
            (book,),
        ).fetchone()
        (items,) = conn.execute(
            "SELECT count(*) FROM purchase_item WHERE 個別資料_id = %s", (copy,)
        ).fetchone()
        event = conn.execute(
            "SELECT r.回次 FROM 同人誌_即売会_回次 AS l JOIN 即売会_回次 AS r "
            "ON r.id = l.即売会_回次_id WHERE l.同人誌_id = %s",
            (book,),
        ).fetchone()
    return {
        "circles": circles,
        "published": published,
        "status": status,
        "day": day,
        "items": items,
        "event": event[0] if event else None,
    }


def test_entry_offline_at_the_event(stack, world, doujinshi, shop_aal2_context, webkit):
    """Scenarios Entered offline at the event; A new circle offline; Two
    entries share a new circle; A hiragana reading is converted; The event is
    remembered (client/shopping-pwa: A 同人誌 is entered from the market); A
    wanted book bought offline; An entry waiting to be sent can't be marked
    bought (A held 同人誌 is marked bought at the event)."""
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
        _preset(page, "market")
        expect(page.locator(f'[data-copy-id="{doujinshi["want"]}"]')).to_be_visible()
        _sync_idle(page)
        context.set_offline(True)
        page.clock.set_fixed_time(datetime(2026, 12, 30, 0, 30, tzinfo=TOKYO))

        # 0. A wanted book bought offline (D12): 「購入済みにする」 on its
        # market card, the date kept; the card leaves the market at once.
        # Two quick taps, on its card and then the pending one's, open one
        # sheet, and confirming marks only the first (final review L-b).
        wanted = _card(page, doujinshi["want"])
        announced = _card(page, doujinshi["pending"])
        page.evaluate(
            "([a, b]) => { for (const id of [a, b]) document.querySelector("
            '`article.card[data-copy-id="${id}"] button.bought`).click(); }',
            [doujinshi["want"], doujinshi["pending"]],
        )
        sheet = page.locator("#bought-sheet")
        expect(sheet.locator("#bought-sheet-title")).to_have_text(DOUJINSHI_WANT)
        expect(sheet.locator("input[type=date]")).to_have_value("2026-12-30")
        sheet.locator("button.confirm").click()
        expect(sheet).to_be_hidden()
        expect(wanted).to_have_count(0)
        expect(announced).to_be_visible()
        assert _kinds(page) == ["bought"], _device_queues(page)

        # 1. Under the cached circle at コミックマーケット 109, all ages, the
        # date and status as prefilled; 「送信」 tapped twice queues one entry.
        winter = f"{TITLE}冬の本"
        _open_form(page)
        page.fill("#entry-title", winter)
        _choose_circle(page, "試験サ", CIRCLE)
        _event(page, 109)
        expect(page.locator("#entry-date")).to_have_value("2026-12-30")
        expect(_status(page, "purchased")).to_have_attribute("aria-pressed", "true")
        _rating(page, "All ages")
        page.dblclick("#entry-send")
        _closed_on_send(page)
        assert _kinds(page) == ["bought", "doujinshi"], _device_queues(page)
        # Circle browsing lists it as owned at once.
        _from_menu(page, '[data-menu="search"]')
        page.fill("#search-input", CIRCLE)
        book = _circle(page, doujinshi["circle"]).locator("li", has_text=winter)
        expect(book).to_have_attribute("data-state", "owned")

        # 2. A new circle, its hiragana reading shown as katakana, wanted.
        cat = f"{TITLE}ねこの本"
        _open_form(page)
        page.fill("#entry-title", cat)
        _new_circle(page, NEKO, "しけんねここうぼう")
        expect(page.locator("#entry-new-reading")).to_have_value("シケンネココウボウ")
        page.click("#entry-new-add")
        expect(page.locator("#entry-chosen li", has_text=NEKO)).to_be_visible()
        _status(page, "want").click()
        _rating(page, "All ages")
        _send(page)
        # Its market card waits to be sent: no 「購入済みにする」, and no
        # cart button, whose status write the server would refuse (D15).
        waiting = page.locator("#list article.card.doujinshi", has_text=cat)
        expect(waiting).to_contain_text("送信待ち")
        expect(waiting.locator("button")).to_have_count(0)

        # 3. The new circle, offered by the search now.
        cat2 = f"{TITLE}ねこの本2"
        _open_form(page)
        page.fill("#entry-title", cat2)
        _choose_circle(page, "ネココウ", NEKO)
        _rating(page, "All ages")
        _send(page)
        assert len(_outbox(page)) == 4, _device_queues(page)

        # The event is remembered.
        _open_form(page)
        expect(page.locator("#entry-event option:checked")).to_have_text(MARKET)
        expect(page.locator("#entry-round")).to_have_value("109")
        page.click("#entry-cancel")

        # Online again, at the real time: 同期 sends all three.
        page.clock.set_fixed_time(datetime.now(TOKYO))
        context.set_offline(False)
        _open_menu(page)
        page.click("#send")
        _await_sent(page)
        first = _entered(stack, winter)
        assert first == {
            "circles": [CIRCLE],
            "published": datetime(2026, 12, 30).date(),
            "status": "purchased",
            "day": datetime(2026, 12, 30).date(),
            "items": 0,
            "event": 109,
        }
        assert _entered(stack, cat)["circles"] == [NEKO]
        assert _entered(stack, cat)["status"] == "want"
        assert _entered(stack, cat2)["circles"] == [NEKO]
        # The wanted book bought offline: purchased on 2026-12-30 in Japan,
        # with no 購入.
        bought = _entered(stack, DOUJINSHI_WANT)
        assert (bought["status"], bought["day"], bought["items"]) == (
            "purchased",
            datetime(2026, 12, 30).date(),
            0,
        ), bought
        with psycopg.connect(stack["dsn"]) as conn:
            (made,) = conn.execute(
                "SELECT count(*) FROM サークル WHERE 優先名称 = %s", (NEKO,)
            ).fetchone()
            (pending,) = conn.execute(
                "SELECT status::text FROM 個別資料 WHERE id = %s",
                (doujinshi["pending"],),
            ).fetchone()
        assert made == 1
        assert pending == "pending"
        assert _device_queues(page) == {"outbox": [], "attention": []}
    finally:
        context.close()


def test_entry_dates_and_pending(stack, world, entry_events, shop_signed_in):
    """Scenarios The event's days are offered; Today outside the schedule; No
    schedule, today by default; An announced book entered before the event; A
    既刊's date is its purchase date. The clock is moved while offline (module
    docstring); the entries are sent online."""
    page = shop_signed_in
    _fresh(page)
    # The snapshot holds the world (and so the iterations, read in the same
    # pass) before the page goes offline: _sync_idle alone may run before
    # the first pass starts.
    _preset(page, "market")
    expect(
        page.locator(f'#list [data-copy-id="{world["c"]["in cart"]}"]')
    ).to_be_visible()
    _sync_idle(page)
    page.context.set_offline(True)
    try:
        page.clock.set_fixed_time(datetime(2030, 8, 11, 12, 0))
        _open_form(page)
        _event(page, 120)
        day = page.locator("#entry-day")
        expect(day.locator("option")).to_have_text(
            ["2030-08-10", "2030-08-11", "2030-08-12"]
        )
        expect(day).to_have_value("2030-08-11")
        expect(page.locator("#entry-date")).to_be_hidden()
        expect(_status(page, "purchased")).to_have_attribute("aria-pressed", "true")
        # Outside the schedule: its first day, and wanted.
        page.clock.set_fixed_time(datetime(2030, 8, 20, 12, 0))
        _event(page, 120)
        expect(day).to_have_value("2030-08-10")
        expect(_status(page, "want")).to_have_attribute("aria-pressed", "true")
        # No schedule: any date, today by default.
        _event(page, 110)
        expect(day).to_be_hidden()
        expect(page.locator("#entry-date")).to_have_value("2030-08-20")
        expect(_status(page, "purchased")).to_have_attribute("aria-pressed", "true")
        # A future date is wanted by default; the owner chooses pending.
        page.fill("#entry-date", "2030-09-01")
        expect(_status(page, "want")).to_have_attribute("aria-pressed", "true")
        _status(page, "pending").click()
        announced = f"{TITLE}予告の本"
        page.fill("#entry-title", announced)
        _rating(page, "R-15")
        page.clock.set_fixed_time(datetime.now())
    finally:
        page.context.set_offline(False)
    _send(page)
    _await_sent(page)
    got = _entered(stack, announced)
    assert (got["status"], got["day"]) == ("pending", None), got

    # A 既刊: the event clears, and the date is the purchase date only.
    _open_form(page)
    expect(page.locator("#entry-round")).to_have_value("110")
    page.check("#entry-back-issue")
    expect(page.locator("#entry-event")).to_have_value("")
    expect(page.locator("#entry-round")).to_have_value("")
    today = page.locator("#entry-date").input_value()
    expect(_status(page, "purchased")).to_have_attribute("aria-pressed", "true")
    # Its debut event may still be chosen (D8, Gate 2 answer 1): 「既刊」
    # stays on, and the date stays the purchase date, not the event's days.
    _event(page, 120)
    expect(page.locator("#entry-back-issue")).to_be_checked()
    expect(page.locator("#entry-date")).to_have_value(today)
    back = f"{TITLE}既刊の本"
    page.fill("#entry-title", back)
    _rating(page, "All ages")
    _send(page)
    _await_sent(page)
    got = _entered(stack, back)
    assert got["published"] is None, got
    assert (got["status"], str(got["day"])) == ("purchased", today), got
    assert got["event"] == 120, got
    # A debut event is not the event last used at: 110 is still prefilled.
    _open_form(page)
    expect(page.locator("#entry-round")).to_have_value("110")


def test_entry_checks_on_device(stack, world, doujinshi, shop_signed_in):
    """Scenarios A reading the rules refuse; No rating, no request; Offered
    from the entry form; and the draft kept across a reload (Review Focus 3),
    and a held 同人誌 shown before sending (D16)."""
    page = shop_signed_in
    _fresh(page)
    _open_form(page)
    page.fill("#entry-title", f"{TITLE}確認の本")
    _choose_circle(page, "試験サ", CIRCLE)
    _new_circle(page, "試験neko", "neko")
    page.click("#entry-new-add")
    expect(page.locator("#entry-new .error")).to_have_text("読みにはカタカナが必要です")
    expect(page.locator("#entry-chosen li")).to_have_count(1)
    page.click("#entry-new-circle")  # closes the new circle
    page.click("#entry-send")
    expect(page.locator("#entry-error")).to_have_text("成人指定を選んでください")
    assert _outbox(page) == []

    # Reloaded, the form comes back with what was typed.
    shop_stack._poll_async(  # async, so not wait_for_function (#470)
        page,
        "async () => (await ("
        + READ_DRAFT
        + ")())?.title === '"
        + f"{TITLE}確認の本"
        + "'",
        "the draft was never stored",
    )
    # Left for 新刊 and relaunched, the app opens on 新刊, not on the form
    # (final review I1: a draft does not take over launch); 「同人誌を登録」
    # then brings the draft back.
    _from_menu(page, '[data-menu="triage"]')
    expect(page.locator("#view-triage")).to_be_visible()
    page.reload()
    expect(page.locator("#view-triage")).to_be_visible()
    expect(page.locator("#view-doujinshi")).to_be_hidden()
    _open_form(page)
    expect(page.locator("#entry-title")).to_have_value(f"{TITLE}確認の本")
    expect(page.locator("#entry-chosen li", has_text=CIRCLE)).to_be_visible()

    # A held 同人誌 of the same title and circle is shown, not sent.
    page.fill("#entry-title", DOUJINSHI_OWNED)
    _rating(page, "All ages")
    page.click("#entry-send")
    duplicate = page.locator("#entry-duplicate")
    expect(duplicate).to_contain_text(DOUJINSHI_OWNED)
    expect(duplicate).to_contain_text("所蔵あり")
    expect(duplicate.locator("button.another")).to_have_text("別の同人誌として登録")
    expect(duplicate.locator("button.bought")).to_have_count(0)  # owned
    assert _outbox(page) == []

    # Offered from the entry form: the held wanted one, marked bought with
    # the form's date, and no entry queued.
    page.fill("#entry-title", DOUJINSHI_WANT)
    page.click("#entry-send")
    expect(duplicate).to_contain_text(DOUJINSHI_WANT)
    date = _form_date(page)
    duplicate.locator("button.bought").click()
    expect(page.locator("#view-doujinshi")).to_be_hidden()
    _await_status(page, stack, doujinshi["want"], "purchased")
    assert "doujinshi" not in _kinds(page), _device_queues(page)
    got = _entered(stack, DOUJINSHI_WANT)
    assert (str(got["day"]), got["items"]) == (date, 0), got


def test_local_entry_survives_circle_lookup(stack, world, doujinshi, shop_signed_in):
    """Review Focus 1: a waiting entry under a held circle stays listed in
    circle browsing once circle_or_title_lookup has answered, entered from
    the circle's own 「同人誌を登録」. The entry's send is aborted, so it stays
    queued while online."""
    page = shop_signed_in
    _fresh(page)
    _preset(page, "market")
    expect(_card(page, doujinshi["want"])).to_be_visible()  # the snapshot holds it
    route = "**/rest/v1/rpc/record_doujinshi"
    page.route(route, lambda r: r.abort())
    try:
        _from_menu(page, '[data-menu="search"]')
        lookup = "/rest/v1/rpc/circle_or_title_lookup"
        with page.expect_response(lambda r: unquote(r.url).endswith(lookup)) as answer:
            page.fill("#search-input", CIRCLE)
        assert answer.value.ok, answer.value.text()
        circle = _circle(page, doujinshi["circle"])
        held = circle.locator(f'li[data-doujinshi-id="{doujinshi["want_book"]}"]')
        expect(held.locator("button.bought")).to_have_text("購入済みにする")
        circle.locator("button.add-doujinshi").click()
        expect(page.locator("#view-doujinshi")).to_be_visible()
        expect(page.locator("#entry-chosen li", has_text=CIRCLE)).to_be_visible()
        local = f"{TITLE}検索の本"
        page.fill("#entry-title", local)
        _status(page, "want").click()
        _rating(page, "All ages")
        _send(page)
        expect(page.locator("#view-search")).to_be_visible()
        book = circle.locator("li", has_text=local)
        expect(book).to_have_attribute("data-state", "wanted")
        expect(book).to_contain_text("送信待ち")
        expect(book.locator("button")).to_have_count(0)
        # Still listed after the pass that failed to send it, and the queued
        # entry is still there.
        _sync_idle(page)
        expect(book).to_be_visible()
        assert _kinds(page) == ["doujinshi"], _device_queues(page)
    finally:
        page.unroute(route)
    # Circle browsing's own 「購入済みにする」 (final review L-a): the held
    # wanted copy is marked bought with the sheet's date, and shows as owned.
    held.locator("button.bought").click()
    sheet = page.locator("#bought-sheet")
    expect(sheet.locator("#bought-sheet-title")).to_have_text(DOUJINSHI_WANT)
    date = sheet.locator("input[type=date]").input_value()
    sheet.locator("button.confirm").click()
    expect(sheet).to_be_hidden()
    expect(held).to_have_attribute("data-state", "owned")
    _await_status(page, stack, doujinshi["want"], "purchased")
    got = _entered(stack, DOUJINSHI_WANT)
    assert (got["status"], str(got["day"]), got["items"]) == ("purchased", date, 0), got


REFUSAL = {
    "code": "22023",
    "details": "circles[0].優先名称の読み",
    "hint": None,
    "message": "record_doujinshi: the reading does not meet name_reading's rules",
}


def test_entry_refused_kept_for_attention(stack, world, shop_signed_in):
    """Scenarios A refused entry is kept for attention, with its photo (D20);
    No upload before the entry (An entered 同人誌's cover photo is uploaded
    after it): online, the entry is refused, so it is never recorded, and
    its cover follows it into attention without a Storage upload, keeping
    the photo on the device; dismissing the entry dismisses the cover and
    deletes the photo."""
    page = shop_signed_in
    route = "**/rest/v1/rpc/record_doujinshi"
    page.route(route, lambda r: r.fulfill(status=400, json=REFUSAL))
    uploads = []

    def upload(request):
        if request.method == "POST" and f"/storage/v1/object/{BUCKET}/" in request.url:
            uploads.append(request.url)

    page.on("request", upload)
    try:
        _open_form(page)
        refused = f"{TITLE}拒否の本"
        page.fill("#entry-title", refused)
        _new_circle(page, "試験拒否", "シケンキョヒ")
        page.click("#entry-new-add")
        _rating(page, "All ages")
        _take_photo(page)
        _send(page)
        item = page.locator("#attention li[data-kind=doujinshi]", has_text=refused)
        expect(item).to_contain_text("読み")
        cover = page.locator(
            "#attention li[data-kind=doujinshi_cover]", has_text=refused
        )
        expect(cover).to_be_visible()
        # The cover was replayed (it left the outbox) and uploaded nothing.
        assert uploads == [], uploads
        # Moved to attention in the same transaction that took it out.
        assert _device_queues(page)["outbox"] == []
        (held,) = [
            e
            for e in _device_queues(page)["attention"]
            if e["kind"] == "doujinshi_cover"
        ]
        assert page.evaluate(READ_PHOTOS) == [held["payload"]["photo_key"]]
        item.locator("button.dismiss").click()
        expect(page.locator("#attention li")).to_have_count(0)
        assert _device_queues(page) == {"outbox": [], "attention": []}
        assert page.evaluate(READ_PHOTOS) == []
    finally:
        page.unroute(route)


# The 同人誌 cover photo (part two: D18–D22). The photo is the cover
# fixture, a JPEG of 299 × 475, so reducePhoto decodes and re-encodes it for
# real; Storage is read as the service role.
BUCKET = "doujinshi_cover_image"

# The keys of the `photos` store (D19).
READ_PHOTOS = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const request = open.result.transaction("photos").objectStore("photos").getAllKeys();
    request.onerror = () => reject(request.error);
    request.onsuccess = () => { open.result.close(); resolve(request.result); };
  };
})"""


def _take_photo(page) -> None:
    """The cover fixture, chosen in the form's file input; shown once reduced."""
    page.set_input_files("#entry-photo-input", str(COVER))
    expect(page.locator("#entry-photo img")).to_be_visible()


def _service(stack) -> dict:
    key = stack["keys"]["SERVICE_ROLE_KEY"]
    return {"apikey": key, "Authorization": f"Bearer {key}"}


def _bucket_objects(stack) -> set:
    """Every object path in the 同人誌 cover bucket: its root's folders (one
    per 同人誌), then each folder's objects."""

    def listed(prefix: str) -> list:
        r = requests.post(
            f"{API}/storage/v1/object/list/{BUCKET}",
            headers=_service(stack),
            json={"prefix": prefix, "limit": 1000, "offset": 0},
            timeout=20,
        )
        assert r.ok, r.text
        return r.json()

    paths = set()
    for entry in listed(""):
        if entry.get("id") is None:  # a folder
            paths.update(f"{entry['name']}/{o['name']}" for o in listed(entry["name"]))
        else:
            paths.add(entry["name"])
    return paths


def _object_bytes(stack, path: str) -> bytes | None:
    r = requests.get(
        f"{API}/storage/v1/object/{BUCKET}/{path}", headers=_service(stack), timeout=20
    )
    return r.content if r.ok else None


def _remove_objects(stack, paths) -> None:
    if not paths:
        return
    r = requests.delete(
        f"{API}/storage/v1/object/{BUCKET}",
        headers=_service(stack),
        json={"prefixes": sorted(paths)},
        timeout=20,
    )
    assert r.ok, r.text


def _covers(stack, title: str) -> list:
    """The 同人誌 titled `title`'s covers: (path, MIME type, is_main)."""
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            "SELECT c.image_path, c.image_mime, c.is_main FROM 同人誌_書影 AS c "
            "JOIN 同人誌 AS d ON d.id = c.同人誌_id WHERE d.title = %s ORDER BY c.id",
            (title,),
        ).fetchall()


def _recorded(stack, title: str) -> bool:
    with psycopg.connect(stack["dsn"]) as conn:
        return (
            conn.execute("SELECT 1 FROM 同人誌 WHERE title = %s", (title,)).fetchone()
            is not None
        )


def _photo_entry(page, title: str, status: str | None = None) -> None:
    """Enters `title`, all ages, with the cover fixture as its photo, and
    `status` (else the form's default, purchased)."""
    _open_form(page)
    page.fill("#entry-title", title)
    _rating(page, "All ages")
    if status:
        _status(page, status).click()
    _take_photo(page)
    _send(page)


def test_photo_offline_uploaded_later(
    stack, world, doujinshi, shop_aal2_context, webkit
):
    """Scenario Photo taken offline, uploaded later (An entered 同人誌's
    cover photo is uploaded after it). No upload before the entry is
    test_entry_refused_kept_for_attention's: here, offline, none could be.
    And shop-doujinshi-covers' Entered offline, shown at once (the market
    card shows the waiting photo) and Uploaded, then saved (the stored cover,
    saved on the device, and no photo left)."""
    context = _shop_context(
        webkit, stack, storage_state=shop_aal2_context.storage_state()
    )
    before = _bucket_objects(stack)
    added = set()
    try:
        page = context.new_page()
        page.goto(SHOP)
        _app_shown(page)
        # The first sync has fetched the snapshot (成人指定 included).
        _preset(page, "market")
        expect(page.locator(f'[data-copy-id="{doujinshi["want"]}"]')).to_be_visible()
        _sync_idle(page)
        context.set_offline(True)
        title = f"{TITLE}写真の本"
        _photo_entry(page, title, "want")  # wanted: on the market list
        assert _kinds(page) == ["doujinshi", "doujinshi_cover"], _device_queues(page)
        (cover,) = [e for e in _outbox(page) if e["kind"] == "doujinshi_cover"]
        (entry,) = [e for e in _outbox(page) if e["kind"] == "doujinshi"]
        assert cover["payload"]["entry_op_id"] == entry["op_id"]
        assert cover["payload"]["mime"] == "image/jpeg"
        assert cover["created_at"] > entry["created_at"]
        assert page.evaluate(READ_PHOTOS) == [cover["payload"]["photo_key"]]
        # Entered offline, shown at once: the card, a local row, shows the
        # photo as its cover.
        waiting = _card(page, entry["meta"]["ids"]["個別資料_id"])
        expect(waiting).to_be_visible()
        expect(waiting.locator("img.cover")).to_have_count(1)
        expect(waiting).to_have_attribute("data-cover-source", "photo")
        # Drawn from a 200 px thumbnail; full size shows the photo itself,
        # 299 px wide (review M4).
        natural = "(img) => img.complete ? img.naturalWidth : 0"
        thumb = waiting.locator("img.cover")
        page.wait_for_function(
            f"(img) => ({natural})(img) > 0", arg=thumb.element_handle()
        )
        assert thumb.evaluate(natural) == 200
        thumb.click()
        shown = page.locator("#full img")
        expect(page.locator("#full")).to_be_visible()
        page.wait_for_function(
            f"(img) => ({natural})(img) > 0", arg=shown.element_handle()
        )
        assert shown.evaluate(natural) == 299
        page.locator("#full").click()
        page.close()
        # While it waits, nothing of it is in the bucket.
        assert _bucket_objects(stack) == before

        context.set_offline(False)
        page = context.new_page()
        page.goto(SHOP)
        _app_shown(page)
        _await_sent(page)
        added = _bucket_objects(stack) - before
        ((path, mime, main),) = _covers(stack, title)
        assert added == {path}
        assert path.endswith(f"/{cover['payload']['sha256']}.jpg")
        assert (mime, main) == ("image/jpeg", True)
        stored = _object_bytes(stack, path)
        assert stored is not None and stored[:2] == b"\xff\xd8"  # a JPEG
        assert page.evaluate(READ_PHOTOS) == []
        # Uploaded, then saved: the next sync saved the stored cover, which
        # the server row's card shows.
        shop_stack._await_keys(page, [f"{BUCKET}/{path}"])
        assert f"{BUCKET}/{path}" in page.evaluate(shop_stack.IMAGE_KEYS)
        _preset(page, "market")
        card = _card(page, _copy_of(stack, title))
        expect(card).to_be_visible()
        expect(card.locator("img.cover")).to_have_count(1)
        expect(card).not_to_have_attribute("data-cover-source", "photo")
    finally:
        _remove_objects(stack, added | (_bucket_objects(stack) - before))
        context.close()


def _copy_of(stack, title: str) -> int:
    """The id of the one copy of the 同人誌 titled `title`."""
    with psycopg.connect(stack["dsn"]) as conn:
        (copy_id,) = conn.execute(
            "SELECT c.id FROM 個別資料 AS c JOIN 同人誌 AS d ON d.id = c.同人誌_id "
            "WHERE d.title = %s",
            (title,),
        ).fetchone()
    return copy_id


# Storage's live replies to refused uploads (2.1, design D3).
REFUSED = json.loads(
    (Path(__file__).parent / "fixtures" / "storage_refused.json").read_text()
)


def test_photo_upload_retried(stack, world, shop_signed_in):
    """Scenario A failed upload is retried: the entry is recorded and its
    photo's upload refused, first with Storage's live row-level security
    reply (HTTP 400, statusCode "403"), then with a 500. Each time the cover
    stays queued with its photo, never in 要確認: the 403 is auth, which
    signing in again cures (#516 withdrawn, design D3). Then the upload
    goes through and its attach is refused with 40001 past its retries, so
    the pass refreshes the snapshot: shop-doujinshi-covers' Recorded,
    upload still waiting (the card, now the server's row, still shows the
    photo). Then 同期 uploads and attaches it, once."""
    page = shop_signed_in
    before = _bucket_objects(stack)
    posts = []

    def refuse(route):
        if route.request.method != "POST":
            route.continue_()
            return
        posts.append(route.request.url)
        if len(posts) == 1:
            reply = REFUSED["policy"]
            route.fulfill(status=reply["status"], json=reply["body"])
            return
        route.fulfill(
            status=500, json={"statusCode": "500", "error": "test", "message": "test"}
        )

    def still_queued():
        queues = _device_queues(page)
        assert [e["kind"] for e in queues["outbox"]] == ["doujinshi_cover"], queues
        assert queues["attention"] == [], queues
        assert len(page.evaluate(READ_PHOTOS)) == 1
        assert _covers(stack, title) == []

    def serialize(route):
        route.fulfill(
            status=409,
            json={"code": "40001", "message": "test", "details": None, "hint": None},
        )

    attach = "**/rest/v1/rpc/attach_doujinshi_cover"
    storage = f"**/storage/v1/object/{BUCKET}/**"
    page.route(storage, refuse)
    title = f"{TITLE}再送の本"
    try:
        _photo_entry(page, title, "want")  # wanted: on the market list
        for _ in range(200):
            if posts and _recorded(stack, title):
                break
            page.wait_for_timeout(100)
        assert posts and _recorded(stack, title), (posts, _device_queues(page))
        _sync_idle(page)
        still_queued()
        _open_menu(page)
        page.click("#send")
        for _ in range(200):
            if len(posts) >= 2:
                break
            page.wait_for_timeout(100)
        _sync_idle(page)
        assert len(posts) >= 2, posts  # an offline retry may add more
        still_queued()
        page.unroute(storage)
        # Recorded, upload still waiting: the attach refused with 40001, a
        # retry, after which the pass refreshes the snapshot.
        page.route(attach, serialize)
        _open_menu(page)
        page.click("#send")
        _sync_idle(page)
        still_queued()
        _from_menu(page, '[data-menu="list"]')
        _preset(page, "market")
        card = _card(page, _copy_of(stack, title))
        expect(card).to_be_visible()
        expect(card.locator("img.cover")).to_have_count(1)
        expect(card).to_have_attribute("data-cover-source", "photo")
        page.unroute(attach)
        _sync(page)
        added = _bucket_objects(stack) - before
        covers = _covers(stack, title)
        assert len(covers) == 1 and added == {covers[0][0]}, (covers, added)
        assert page.evaluate(READ_PHOTOS) == []
    finally:
        page.unroute(storage)
        page.unroute(attach)
        _remove_objects(stack, _bucket_objects(stack) - before)


# A cover photo as the entry form makes one (photo.js: long edge 1600 px,
# JPEG at 0.85), drawn in the page: a gradient, seeded shapes, text and a
# grain, so the JPEG is closer to a photographed cover than a flat fixture.
# The repository is public, so no real cover is used. Returns base64.
MAKE_PHOTO = """async ([width, height, quality]) => {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const c = canvas.getContext("2d");
  let seed = 7;
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const g = c.createLinearGradient(0, 0, width, height);
  g.addColorStop(0, "#f3d9e4");
  g.addColorStop(1, "#6b7fb8");
  c.fillStyle = g;
  c.fillRect(0, 0, width, height);
  for (let i = 0; i < 120; i++) {
    c.fillStyle = `hsl(${rand() * 360} 60% ${30 + rand() * 50}%)`;
    c.beginPath();
    c.arc(rand() * width, rand() * height, 20 + rand() * 200, 0, 2 * Math.PI);
    c.fill();
  }
  c.font = "bold 96px sans-serif";
  c.fillStyle = "#222";
  for (let i = 0; i < 8; i++) c.fillText("試験の同人誌 表紙", 80, 200 + i * 240);
  const image = c.getImageData(0, 0, width, height);
  for (let i = 0; i < image.data.length; i += 4) {
    const n = (rand() - 0.5) * 24;
    image.data[i] += n;
    image.data[i + 1] += n;
    image.data[i + 2] += n;
  }
  c.putImageData(image, 0, 0);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let text = "";
  for (const b of bytes) text += String.fromCharCode(b);
  return { type: blob.type, b64: btoa(text) };
}"""

# The two reads cache.js makes of a 同人誌's cover (shop-doujinshi-covers D1,
# D9), through the app's own client at aal2: the snapshot source's query and
# storage-js's download with the 600 px transform.
APP_READS = """async (path) => {
  const { db } = await import("/shop/auth.js");
  const table = await db
    .from("同人誌_書影")
    .select("同人誌_id, image_path, image_mime")
    .eq("is_main", true)
    .order("同人誌_id");
  const got = await db.storage
    .from("doujinshi_cover_image")
    .download(path, { transform: { width: 600 } });
  let dims = null;
  if (got.data) {
    const bitmap = await createImageBitmap(got.data);
    dims = [bitmap.width, bitmap.height];
  }
  return {
    table: { status: table.status, error: table.error, data: table.data },
    download: {
      error: got.error ? String(got.error.message ?? got.error) : null,
      type: got.data?.type ?? null,
      size: got.data?.size ?? null,
      dims,
    },
  };
}"""

COVER_READS = Path(__file__).parent / "fixtures" / "doujinshi_cover_reads.json"


def test_cover_reads_captured(stack, world, doujinshi, owner, shop_signed_in):
    """Task 2.1 (design D9): the 同人誌_書影 main-cover read and the 600 px
    download from doujinshi_cover_image, as the aal2 owner, against the
    shapes captured live in fixtures/doujinshi_cover_reads.json (which
    tests/app/test_shop_cache.py feeds to cache.js). One main and one other
    cover, so the filter is seen to apply."""
    page = shop_signed_in
    made = page.evaluate(MAKE_PHOTO, [1600, 2263, 0.85])
    photo = base64.b64decode(made["b64"])
    digest = hashlib.sha256(photo).hexdigest()
    with psycopg.connect(stack["dsn"]) as conn:
        (book,) = conn.execute(
            "INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定) "
            "VALUES (%s, %s, '指定なし') RETURNING id",
            (f"{TITLE}書影の本", f"{TITLE}書影の本"),
        ).fetchone()
        conn.execute(
            "INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) "
            "VALUES (%s, %s, 1)",
            (book, doujinshi["circle"]),
        )
    main, other = f"{book}/{digest}.jpg", f"{book}/{'0' * 64}.jpg"
    try:
        for path in (main, other):
            shop_stack._upload(stack, BUCKET, path, photo, "image/jpeg")
        with psycopg.connect(stack["dsn"]) as conn:
            for path, is_main in ((main, True), (other, False)):
                conn.execute(
                    "INSERT INTO 同人誌_書影 (同人誌_id, image_path, image_mime, is_main) "
                    "VALUES (%s, %s, 'image/jpeg', %s)",
                    (book, path, is_main),
                )
        anon = stack["keys"]["ANON_KEY"]
        token = owner_mfa.sign_in_aal2(API, anon, EMAIL, PASSWORD, fresh_code(owner))[
            "access_token"
        ]
        auth = {"apikey": anon, "Authorization": f"Bearer {token}"}
        rest = requests.get(
            f"{API}/rest/v1/同人誌_書影",
            params={
                "select": "同人誌_id,image_path,image_mime",
                "is_main": "eq.true",
                "同人誌_id": f"eq.{book}",
            },
            headers=auth,
            timeout=20,
        )
        render = requests.get(
            f"{API}/storage/v1/render/image/authenticated/{BUCKET}/{main}",
            params={"width": 600},
            headers=auth,
            timeout=20,
        )
        app = page.evaluate(APP_READS, main)
        mine = [r for r in app["table"]["data"] or [] if r["同人誌_id"] == book]
        captured = json.loads(COVER_READS.read_text())
        # PostgREST: only the main cover, in the captured row shape.
        assert rest.status_code == 200, rest.text
        assert rest.headers["content-type"] == captured["rest"]["content_type"]
        assert rest.json() == [
            {"同人誌_id": book, "image_path": main, "image_mime": "image/jpeg"}
        ]
        assert [set(r) for r in rest.json()] == [
            set(r) for r in captured["rest"]["body"]
        ]
        # Storage: the 600 px rendition, a JPEG, readable at aal2.
        assert render.status_code == 200, render.text
        assert render.headers["content-type"] == captured["render"]["content_type"]
        # The app's client gets the same rows and a 600 px wide image.
        mine = [r for r in app["table"]["data"] or [] if r["同人誌_id"] == book]
        assert app["table"]["error"] is None and mine == rest.json()
        download = app["download"]
        assert download["error"] is None, download
        assert download["type"] == captured["app"]["download"]["type"]
        assert download["dims"][0] == 600 and download["size"] == len(render.content)
    finally:
        _remove_objects(stack, {main, other})


# Empties the `photos` store: the photo lost from the device.
CLEAR_PHOTOS = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const t = open.result.transaction("photos", "readwrite");
    t.objectStore("photos").clear();
    t.oncomplete = () => { open.result.close(); resolve(); };
    t.onerror = () => reject(t.error);
  };
})"""


# A failure reaching the page's error handler, which shows it in #message.
SHOW_FAILURE = """() => window.dispatchEvent(new ErrorEvent("error",
  { error: new Error("試験の失敗"), message: "試験の失敗" }))"""


def test_photo_lost_before_sending(stack, world, shop_signed_in):
    """Scenario A photo lost before sending (#515, design D2): the photo is
    gone from the device when the entry is sent, offline so the queue can be
    read; the entry is queued with no cover, and the app's status line says
    the photo was lost, naming the 同人誌, until the next entry starts:
    another message shown meanwhile (here a failure) doesn't replace it
    (review M3). The title holds `$&`, which String.replace would expand
    (review M2)."""
    page = shop_signed_in
    context = page.context
    title = f"{TITLE}写真紛失$&の本"
    # A full pass first, so the snapshot holds the 成人指定 the form offers
    # offline (run first in a session, the app's first pass may not be done).
    _sync(page)
    _sync_idle(page)
    context.set_offline(True)
    try:
        _open_form(page)
        page.fill("#entry-title", title)
        _rating(page, "All ages")
        _take_photo(page)
        page.evaluate(CLEAR_PHOTOS)
        _send(page)
        assert _kinds(page) == ["doujinshi"], _device_queues(page)
        message = page.locator("#message")
        expect(message).to_contain_text("写真が端末に見つからない")
        expect(message).to_contain_text(title)
        page.evaluate(SHOW_FAILURE)
        expect(message).to_contain_text("試験の失敗")
        expect(message).to_contain_text(title)
    finally:
        context.set_offline(False)
    _sync(page)
    assert _recorded(stack, title) and _covers(stack, title) == []
    expect(page.locator("#message")).to_contain_text(title)
    _open_form(page)
    expect(page.locator("#message")).not_to_contain_text("写真が端末に見つからない")
    page.click("#entry-cancel")


def test_dismissed_entry_cover_stays_dismissed(stack, world, shop_signed_in):
    """#513 (design D4; doujinshi-entry D20, dismissing either removes
    both): the refused entry is dismissed while its cover's replay waits on
    its entry lookup (held by a route). Once the lookup answers, the cover
    is not put back in 要確認 (toAttention); once it fails instead, the
    cover is not put back in the outbox (the pass's requeue, review I1).
    Either way no photo is left."""
    page = shop_signed_in
    held = []
    holding = []
    # Once the held lookup is aborted, so is every later one: postgrest-js
    # retries a failed GET (vendored supabase.js, X-Retry-Count), and with
    # only the first aborted the retry answered, so the cover took
    # toAttention's path and the requeue was never reached.
    aborted = []

    def hold(route):
        if route.request.method == "GET" and holding:
            holding.clear()
            held.append(route)  # answered below, after the dismissal
            return
        if route.request.method == "GET" and aborted:
            aborted.append(route.request.url)
            route.abort()
            return
        route.continue_()

    rpc = "**/rest/v1/rpc/record_doujinshi"
    lookup = re.compile(r"/rest/v1/doujinshi_entry\?")
    page.route(rpc, lambda r: r.fulfill(status=400, json=REFUSAL))
    page.route(lookup, hold)
    try:
        for answer, name, reading in (
            ("continue", "試験取消", "シケントリケシ"),
            ("abort", "試験中断", "シケンチュウダン"),
        ):
            holding.append(True)
            _open_form(page)
            refused = f"{TITLE}{name}の本"
            page.fill("#entry-title", refused)
            _new_circle(page, name, reading)
            page.click("#entry-new-add")
            _rating(page, "All ages")
            _take_photo(page)
            _send(page)
            item = page.locator("#attention li[data-kind=doujinshi]", has_text=refused)
            expect(item).to_be_visible()
            for _ in range(100):
                if not holding:
                    break
                page.wait_for_timeout(100)
            assert not holding, (answer, _device_queues(page))
            item.locator("button.dismiss").click()
            expect(page.locator("#attention li")).to_have_count(0)
            route = held.pop()
            if answer == "continue":
                route.continue_()
            else:
                aborted.append(True)
                route.abort()
            _sync_idle(page)
            expect(page.locator("#attention li")).to_have_count(0)
            assert _device_queues(page) == {"outbox": [], "attention": []}, answer
            assert page.evaluate(READ_PHOTOS) == [], answer
    finally:
        for route in held:
            route.continue_()
        page.unroute(lookup)
        page.unroute(rpc)


PHOTO_FILTER = (
    """() => getComputedStyle(document.querySelector("#entry-photo img")).filter"""
)


def test_photo_blur(stack, world, doujinshi, shop_signed_in):
    """Scenarios Blurred once R-18 is chosen; A second tap blurs it again;
    All ages is clear (An adult cover photo is blurred in the form): the
    photo, a button labelled 写真を表示, blurs at R-18; a tap shows it
    clear, a second blurs it again, and a change of 成人指定 blurs it too;
    All ages is clear. Then the form, left with its draft, is
    opened from a circle: it starts fresh, and the draft's photo is deleted
    with the draft (review, Important 2)."""
    page = shop_signed_in
    try:
        _open_form(page)
        _take_photo(page)
        photo = page.locator("#entry-photo")
        expect(photo).to_have_attribute("aria-label", "写真を表示")
        expect(photo).not_to_have_class(re.compile(r"\badult\b"))
        page.click('#entry-rating button[data-rating="成人向け（性）"]')
        expect(photo).to_have_class(re.compile(r"\badult\b"))
        assert "blur" in page.evaluate(PHOTO_FILTER)
        photo.click()
        expect(photo).not_to_have_class(re.compile(r"\badult\b"))
        expect(photo).to_have_attribute("aria-pressed", "true")
        assert "blur" not in page.evaluate(PHOTO_FILTER)
        # A second tap blurs it again (#514); a third shows it clear, so the
        # 成人指定's change below is what blurs it.
        photo.click()
        expect(photo).to_have_class(re.compile(r"\badult\b"))
        expect(photo).to_have_attribute("aria-pressed", "false")
        assert "blur" in page.evaluate(PHOTO_FILTER)
        photo.click()
        expect(photo).not_to_have_class(re.compile(r"\badult\b"))
        page.click('#entry-rating button[data-rating="成人向け（暴力）"]')
        expect(photo).to_have_class(re.compile(r"\badult\b"))
        _rating(page, "All ages")
        expect(photo).not_to_have_class(re.compile(r"\badult\b"))
        assert "blur" not in page.evaluate(PHOTO_FILTER)

        # Left with the draft (its photo kept), then opened from a circle.
        for _ in range(50):
            if (page.evaluate(READ_DRAFT) or {}).get("rating") == "指定なし":
                break
            page.wait_for_timeout(100)
        (kept,) = page.evaluate(READ_PHOTOS)
        assert page.evaluate(READ_DRAFT)["photo"]["key"] == kept
        _from_menu(page, '[data-menu="search"]')
        page.fill("#search-input", CIRCLE)
        _circle(page, doujinshi["circle"]).locator("button.add-doujinshi").click()
        expect(page.locator("#view-doujinshi")).to_be_visible()
        expect(page.locator("#entry-chosen li", has_text=CIRCLE)).to_be_visible()
        expect(photo).to_be_hidden()
        for _ in range(50):
            if not page.evaluate(READ_PHOTOS):
                break
            page.wait_for_timeout(100)
        assert page.evaluate(READ_PHOTOS) == []
    finally:
        if page.locator("#view-doujinshi").is_visible():
            page.click("#entry-cancel")


FITS = """() => {
  const width = document.documentElement.clientWidth;
  return [...document.querySelectorAll("#view-doujinshi *")]
    .filter((el) => el.getClientRects().length > 0)
    .filter((el) => el.getBoundingClientRect().right > width + 0.5)
    .map((el) => el.outerHTML.slice(0, 80));
}"""


def test_entry_form_fits(stack, world, shop_signed_in):
    """At 320 and 390 px, in Japanese and English, with a new circle open:
    nothing reaches past the viewport, and 「送信」 is reached by scrolling."""
    page = shop_signed_in
    try:
        _open_form(page)
        page.click("#entry-new-circle")
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 640})
            for lang in ("ja", "en"):
                _from_menu(page, f'[data-lang="{lang}"]')
                expect(page.locator("#view-doujinshi")).to_be_visible()
                assert page.evaluate(FITS) == [], (width, lang)
                send = page.locator("#entry-send")
                send.scroll_into_view_if_needed()
                expect(send).to_be_in_viewport()
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


def _copy(stack, copy_id: int) -> tuple:
    """The copy's status and purchase date."""
    with psycopg.connect(stack["dsn"]) as conn:
        return conn.execute(
            "SELECT status::text, purchase_date FROM 個別資料 WHERE id = %s", (copy_id,)
        ).fetchone()


def _sync(page) -> None:
    """☰ → 同期, then until the outbox and attention are empty."""
    _open_menu(page)
    page.click("#send")
    _await_sent(page)


def _mark_bought(page, book) -> None:
    """「購入済みにする」 on a circle's 同人誌, confirmed with the date shown."""
    book.locator("button.bought").click()
    sheet = page.locator("#bought-sheet")
    sheet.locator("button.confirm").click()
    expect(sheet).to_be_hidden()


def test_undo_bought(stack, world, doujinshi, shop_signed_in):
    """Scenarios A mistaken tap put right online; Offered in title search;
    Undone offline after it was sent; Undone before it was sent; Bought at
    会計; Not offered on a shelved copy (client/shopping-pwa: A 同人誌 marked
    bought is put back to 買いたい; undo-bought D1–D6). One world: the
    `want` copy is marked bought and put back in each way in turn."""
    page = shop_signed_in
    context = page.context
    want, circle = doujinshi["want"], doujinshi["circle"]
    _fresh(page)
    _preset(page, "market")
    expect(_card(page, want)).to_be_visible()
    _sync_idle(page)
    _open_search(page)
    lookup = "/rest/v1/rpc/circle_or_title_lookup"
    with page.expect_response(lambda r: unquote(r.url).endswith(lookup)):
        page.fill("#search-input", "シケン")
    book = _circle_book(page, circle, doujinshi["want_book"])

    # Not offered on a shelved copy.
    shelved = _circle_book(page, circle, doujinshi["owned_book"])
    expect(shelved).to_have_attribute("data-state", "owned")
    expect(shelved.locator("button")).to_have_count(0)

    # A mistaken tap put right online: marked bought and sent, then put back
    # there; at once wanted with 「購入済みにする」, and the copy want with no
    # purchase date after the sync, nothing waiting.
    _mark_bought(page, book)
    expect(book.locator("button.unbought")).to_have_text("買いたいに戻す")
    # Not shown for a mark in 検索 (undo-bar D4): the row's own button is
    # the undo there.
    expect(page.locator("#undo-bar")).to_be_hidden()
    _await_sent(page)
    assert _copy(stack, want)[0] == "purchased"
    _sync_idle(page)
    book.locator("button.unbought").click()
    expect(book).to_have_attribute("data-state", "wanted")
    expect(book.locator("button.bought")).to_have_text("購入済みにする")
    _await_sent(page)
    assert _copy(stack, want) == ("want", None)
    # Its card is back at the market.
    _from_menu(page, '[data-menu="list"]')
    _preset(page, "market")
    expect(_card(page, want)).to_be_visible()

    # Offered in title search, for a copy purchased elsewhere; undone offline
    # after it was sent: one write waits until the network returns.
    with psycopg.connect(stack["dsn"]) as conn:
        conn.execute(
            "UPDATE 個別資料 SET status = 'purchased', "
            "purchase_date = '2026-12-30 12:00+09' WHERE id = %s",
            (want,),
        )
    _fresh(page)
    _sync_idle(page)
    _open_search(page)
    page.fill("#search-input", DOUJINSHI_WANT)
    result = page.locator(
        f'#search-results li[data-doujinshi-id="{doujinshi["want_book"]}"]'
    )
    expect(result.locator("button.unbought")).to_have_text("買いたいに戻す")
    context.set_offline(True)
    try:
        result.locator("button.unbought").click()
        expect(result).to_have_attribute("data-status", "want")
        assert _kinds(page) == ["unbought"], _device_queues(page)
        assert _copy(stack, want)[0] == "purchased"
    finally:
        context.set_offline(False)
    _sync(page)
    assert _copy(stack, want) == ("want", None)

    # Undone before it was sent: offline, marked bought then put back with
    # no send under way, so the waiting write is dropped and nothing is sent.
    # The circles' lookup answers first, so its redraw can't replace the row
    # under the tap.
    with page.expect_response(lambda r: unquote(r.url).endswith(lookup)):
        page.fill("#search-input", "シケン")
    expect(book.locator("button.bought")).to_be_visible()
    context.set_offline(True)
    try:
        _mark_bought(page, book)
        expect(book.locator("button.unbought")).to_be_visible()
        assert _kinds(page) == ["bought"], _device_queues(page)
        _sync_idle(page)
        book.locator("button.unbought").click()
        expect(book.locator("button.bought")).to_be_visible()
        assert _outbox(page) == [], _device_queues(page)
    finally:
        context.set_offline(False)
    _sync(page)
    assert _copy(stack, want) == ("want", None)

    # Bought at 会計 (a 購入 recorded elsewhere): refused, listed as needing
    # attention saying why, and the copy stays purchased.
    with psycopg.connect(stack["dsn"]) as conn:
        _record(conn, "2026-12-30 13:00+09", [{"個別資料_id": want, "price": 500}])
    _fresh(page)
    _sync_idle(page)
    _open_search(page)
    page.fill("#search-input", DOUJINSHI_WANT)
    result.locator("button.unbought").click()
    expect(page.locator("#attention li", has_text=DOUJINSHI_WANT)).to_contain_text(
        "購入に記録済みのため戻せません"
    )
    assert _copy(stack, want)[0] == "purchased"


def _mark_card(page, copy_id: int) -> None:
    """「購入済みにする」 on the copy's market card, the date kept."""
    _card(page, copy_id).locator("button.bought").click()
    sheet = page.locator("#bought-sheet")
    sheet.locator("button.confirm").click()
    expect(sheet).to_be_hidden()
    expect(_card(page, copy_id)).to_have_count(0)


# The undo bar's box, the scan button's and the bar button's; the bottom
# safe-area inset, read from a probe; and whether #undo-bar's own rule keeps
# its bottom clear of the inset (headless WebKit's inset is 0, so the box
# alone can't show it).
BAR_GEOMETRY = """() => {
  const box = (el) => { const r = el.getBoundingClientRect();
    return {left: r.left, right: r.right, top: r.top, bottom: r.bottom,
      width: r.width, height: r.height}; };
  const probe = document.createElement("div");
  probe.style.cssText = "position:fixed;bottom:0;padding-bottom:env(safe-area-inset-bottom)";
  document.body.append(probe);
  const inset = probe.getBoundingClientRect().height;
  probe.remove();
  const rules = [...document.styleSheets].flatMap((s) => [...s.cssRules])
    .filter((r) => r.selectorText === "#undo-bar");
  return {bar: box(document.querySelector("#undo-bar")),
    fab: box(document.querySelector("#scan-fab")),
    button: box(document.querySelector("#undo-bar button")),
    inset, viewport: innerHeight,
    bottomRule: rules.map((r) => r.style.getPropertyValue("bottom")).join(" ")};
}"""


def test_undo_bar(stack, world, doujinshi, shop_signed_in):
    """Scenarios Put back from the bar online; A second mark replaces the
    bar; The bar stays while it has focus; The bar goes by itself; Clear of
    the scan button and the home indicator; Put back from the bar offline
    (client/shopping-pwa: A card marked bought is put back from the undo
    bar; undo-bar D1–D7). One world, on an iPhone's viewport, with the
    page's clock Playwright's, installed before the reload."""
    page = shop_signed_in
    context = page.context
    want, pending = doujinshi["want"], doujinshi["pending"]
    bar = page.locator("#undo-bar")
    status = bar.locator('[role="status"]')
    undo = bar.locator("button.unbought")
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        page.clock.install()
        _fresh(page)
        _preset(page, "market")
        expect(_card(page, want)).to_be_visible()
        _sync_idle(page)

        # Put back from the bar online: a polite status says so, with the
        # title for VoiceOver only; the tap hides the bar, the card is back
        # with 「購入済みにする」, focused, and the copy is want after the sync.
        _mark_card(page, want)
        expect(bar).to_be_visible()
        expect(status).to_have_attribute("aria-live", "polite")
        expect(status).to_have_text(f"購入済みにしました：{DOUJINSHI_WANT}")
        expect(status.locator(".done")).to_have_text("購入済みにしました")
        expect(status.locator(".visually-hidden")).to_have_text(f"：{DOUJINSHI_WANT}")
        expect(undo).to_have_text("買いたいに戻す")

        # Clear of the scan button and the home indicator.
        geometry = page.evaluate(BAR_GEOMETRY)
        bar_box, fab = geometry["bar"], geometry["fab"]
        assert bar_box["right"] <= fab["left"] or bar_box["top"] >= fab["bottom"], (
            geometry
        )
        assert bar_box["bottom"] <= geometry["viewport"] - geometry["inset"], geometry
        assert "safe-area-inset-bottom" in geometry["bottomRule"], geometry
        assert geometry["button"]["width"] >= 44, geometry
        assert geometry["button"]["height"] >= 44, geometry
        assert bar_box["left"] >= 0 and bar_box["right"] <= 390, geometry

        undo.click()
        expect(bar).to_be_hidden()
        back = _card(page, want).locator("button.bought")
        expect(back).to_have_text("購入済みにする")
        expect(back).to_be_focused()
        _sync(page)
        assert _copy(stack, want) == ("want", None)
        assert _device_queues(page) == {"outbox": [], "attention": []}

        # A second mark replaces the bar: one bar, for the latest copy; its
        # tap puts back only that one.
        _mark_card(page, want)
        expect(status).to_contain_text(DOUJINSHI_WANT)
        _mark_card(page, pending)
        expect(page.locator("#undo-bar:visible")).to_have_count(1)
        expect(
            page.locator('[role="status"]', has_text="購入済みにしました")
        ).to_have_count(1)
        expect(status).to_have_text(f"購入済みにしました：{DOUJINSHI_PENDING}")
        expect(status).not_to_contain_text(DOUJINSHI_WANT)
        undo.click()
        expect(bar).to_be_hidden()
        expect(_card(page, pending)).to_be_visible()
        expect(_card(page, want)).to_have_count(0)
        _sync(page)
        assert _copy(stack, want)[0] == "purchased"

        # The bar stays while it has focus, and then goes by itself: the time
        # restarts in full once focus leaves. The clock is paused before the
        # mark, so only run_for moves it and the bar's 8 s are counted
        # exactly, however slow the runner. pause_at needs a time at or after
        # the page's, which keeps flowing until the call lands: 5 s ahead of
        # the page's Date.now() is past any round trip, and the jump runs
        # before the bar exists. Python's pause_at takes Unix seconds.
        page.clock.pause_at((page.evaluate("Date.now()") + 5_000) / 1000)
        _card(page, pending).locator("button.bought").click()
        page.clock.run_for(50)  # a press's owed redraw is paid on a timer
        sheet = page.locator("#bought-sheet")
        sheet.locator("button.confirm").click()
        expect(sheet).to_be_hidden()
        page.clock.run_for(50)
        expect(_card(page, pending)).to_have_count(0)
        expect(bar).to_be_visible()
        page.clock.run_for(50)  # the status is written on the next frame
        expect(status).to_contain_text(DOUJINSHI_PENDING)
        # At most 150 ms of the bar's time has run.
        page.clock.run_for(7_400)
        expect(bar).to_be_visible()
        undo.focus()
        page.clock.run_for(9_000)
        expect(bar).to_be_visible()
        page.evaluate("() => document.activeElement.blur()")
        page.clock.run_for(7_500)
        expect(bar).to_be_visible()
        page.clock.run_for(600)
        expect(bar).to_be_hidden()
        expect(_card(page, pending)).to_have_count(0)
        page.clock.resume()
        _sync(page)
        assert _copy(stack, pending)[0] == "purchased"

        # Put back from the bar offline: the waiting write is dropped, so
        # nothing waits and the copy stays want once the network returns.
        with psycopg.connect(stack["dsn"]) as conn:
            conn.execute(
                "UPDATE 個別資料 SET status = 'want', purchase_date = NULL "
                "WHERE id = %s",
                (want,),
            )
        _fresh(page)
        _sync_idle(page)
        expect(_card(page, want)).to_be_visible()
        context.set_offline(True)
        try:
            _mark_card(page, want)
            assert _kinds(page) == ["bought"], _device_queues(page)
            _sync_idle(page)
            undo.click()
            expect(_card(page, want)).to_be_visible()
            assert _outbox(page) == [], _device_queues(page)
        finally:
            context.set_offline(False)
        _sync(page)
        assert _copy(stack, want) == ("want", None)

        # Another view shown hides it (D7).
        _mark_card(page, want)
        expect(bar).to_be_visible()
        _from_menu(page, '[data-menu="search"]')
        expect(bar).to_be_hidden()
    finally:
        page.set_viewport_size(SHOP_VIEWPORT)


# A version-1 `shop` database, as a phone that has not yet run part two holds
# it: the seven stores, one queued write, one refused write, a preference, an
# image and a cart line. The kinds are unknown to the replay, so nothing is
# sent and the queue reads as it was written.
BUILD_V1 = """() => new Promise((resolve, reject) => {
  const gone = indexedDB.deleteDatabase("shop");
  gone.onerror = () => reject(gone.error);
  gone.onblocked = () => reject(new Error("a connection holds shop open"));
  gone.onsuccess = () => {
    const open = indexedDB.open("shop", 1);
    open.onerror = () => reject(open.error);
    open.onupgradeneeded = () => {
      const db = open.result;
      db.createObjectStore("snapshot");
      db.createObjectStore("outbox", { keyPath: "op_id" }).createIndex("created_at", "created_at");
      db.createObjectStore("attention", { keyPath: "op_id" });
      db.createObjectStore("adds", { keyPath: "op_id" });
      db.createObjectStore("images");
      db.createObjectStore("prefs");
      db.createObjectStore("cart");
      const entry = (op_id) => ({ op_id, kind: "upgrade-probe", payload: { id: 1 },
        created_at: "2026-12-23T00:00:00.000Z", attempts: 0, last_error: null });
      open.transaction.objectStore("outbox").add(entry("00000000-0000-4000-8000-000000000001"));
      open.transaction.objectStore("attention").add(entry("00000000-0000-4000-8000-000000000002"));
      open.transaction.objectStore("prefs").put("ja", "upgradeProbe");
      open.transaction.objectStore("images").put({ type: "image/png", bytes: new ArrayBuffer(3) }, "probe/1.png");
      open.transaction.objectStore("cart").put({ key: "probe" }, "isbn:9784000000000");
    };
    open.onsuccess = () => { open.result.close(); resolve(open.result.version); };
  };
})"""

DROP_DEVICE = """() => new Promise((resolve, reject) => {
  const gone = indexedDB.deleteDatabase("shop");
  gone.onerror = () => reject(gone.error);
  gone.onblocked = () => reject(new Error("a connection holds shop open"));
  gone.onsuccess = () => resolve();
})"""

READ_UPGRADED = """() => new Promise((resolve, reject) => {
  const open = indexedDB.open("shop");
  open.onerror = () => reject(open.error);
  open.onsuccess = () => {
    const db = open.result;
    const names = [...db.objectStoreNames].sort();
    const read = (name, key) => new Promise((done, fail) => {
      const store = db.transaction(name).objectStore(name);
      const request = key === undefined ? store.getAllKeys() : store.get(key);
      request.onerror = () => fail(request.error);
      request.onsuccess = () => done(request.result);
    });
    Promise.all([
      read("outbox"), read("attention"), read("prefs", "upgradeProbe"),
      read("images"), read("cart"),
      names.includes("photos") ? read("photos") : Promise.resolve(null),
    ]).then(([outbox, attention, pref, images, cart, photos]) => {
      resolve({ version: db.version, names, outbox, attention, pref, images, cart, photos });
    }, reject).finally(() => db.close());
  };
})"""


def test_idb_upgrade_keeps_queue(stack, shop_aal2_context):
    """IndexedDB version 2 (doujinshi-entry D19, Risks): a version-1 `shop`
    database opens as version 2 with `photos`, and every older store keeps
    its data (the queue, the refused list, a preference, an image, the cart)."""
    page = shop_aal2_context.new_page()
    try:
        page.goto(f"{SHOP}config.js")
        assert page.evaluate(BUILD_V1) == 1
        page.goto(SHOP)
        _app_shown(page)
        page.close()
        page = shop_aal2_context.new_page()
        page.goto(f"{SHOP}config.js")
        got = page.evaluate(READ_UPGRADED)
    finally:
        if not page.is_closed():
            page.close()
        # The next test's page makes a fresh version-2 database: a store
        # missing from this one would fail the reset in test_shop_stack.py.
        page = shop_aal2_context.new_page()
        page.goto(f"{SHOP}config.js")
        page.evaluate(DROP_DEVICE)
        page.close()
    assert got["version"] == 2
    assert got["names"] == sorted(
        ["snapshot", "outbox", "attention", "adds", "images", "prefs", "cart", "photos"]
    )
    assert got["outbox"] == ["00000000-0000-4000-8000-000000000001"], got
    assert got["attention"] == ["00000000-0000-4000-8000-000000000002"], got
    assert got["pref"] == "ja"
    assert "probe/1.png" in got["images"]
    assert "isbn:9784000000000" in got["cart"]
    assert got["photos"] == []
