# Proposal: shopping-pwa

Change issue: #83 (ADR-003 roadmap step 5), with #220 (purchase entry) folded
in.

**Gate 1 answered 2026-12-13** (the owner's decisions are at the end). **Depends
on #66** (`doujinshi`): it must merge first, because the circle browsing builds
on its schema.

## Why

The owner shops in Japan from about 2026-12-25 (milestone "Japan trip", due
2026-12-24). Comiket 109 is the trip's main purpose. In the shop the owner needs
the want list on a phone or iPad, offline, in shelf order, and a quick way to
record what was bought. Today only the triage page (`client/triage-page`) and
Studio over an SSH tunnel reach the data. User stories, most important first
(owner, 2026-12-13):

1. **animate, the 百合 section, scanning spines:** the wanted volumes, sorted by
   出版社, then レーベル.
2. **BOOK-OFF, the 少年/青年 floor:** `want`, `queued` and `research` copies,
   sorted by 出版社.
3. **Nakano Broadway:** `want` plus `out of print` copies, and browsing
   doujinshi circles.
4. **Scan a barcode:** is it on any list? If not, add it, and have it looked up
   and put on the want list.
5. **Look up a volume by title:** is it on any list? If not, walk through adding
   it. It may be a doujinshi that no source knows.

## What Changes

The MVP is the owner's approach 1A + 2A (2026-12-13).

- **An installable app at `/shop/`** on the API's tailnet origin, served by the
  `ts` sidecar like `/triage/`. It has plain ES modules, no build and no npm. It
  is a separate Home Screen app, and the triage page stays as it is.
  - Vendored files are pinned by sha256: `supabase.js` (already vendored), the
    `barcode-detector` 3.2.6 ponyfill and its `zxing_reader.wasm`, served from
    `vendor/` rather than jsDelivr.
  - A hand-written, versioned service worker precaches the app, and a pytest
    checks that its list matches the folder.
  - Why no build: about 1,500 lines, one user, the 12-day window, and the triage
    precedent (research §4).
  - Why this decoder: iOS Safari 27 has no `BarcodeDetector`, and this ponyfill
    is the maintained ZXing-C++ option with the standard API (research §2, §3).
- **Sign-in** is triage's password + TOTP flow to `aal2`. Once signed in, the
  app opens and shows its cached data with no network.
- **Presets**, one per kind of shopping. Each also shows copies that are
  `in cart`:
  - **want list:** `want`;
  - **used bookstore:** `want`, `queued`, `research`;
  - **market** (Comiket, Nakano Broadway): `want` and `out of print`, plus
    wanted 同人誌 grouped by サークル (`doujinshi_purchase_list`, from #66).

  `proxy request` and `ordered` never appear, since they are already committed.

- **Browse circles** (story 3):
  - find a サークル by name, reading or romanized name (#66's
    `circle_or_title_lookup`);
  - list its 同人誌, each marked owned or wanted;
  - show its 配置場所 at an event, where #66 records one.
- **A store-locator filter layer** over any preset, not a separate view.
  - Three reference layouts as data: 書泉ブックタワー, アニメイト池袋本店 and
    紀伊國屋書店 新宿本店 (`小売店_売場`, `売場_統制語`, `売場_シリーズ`, read
    through `section_purchase_list`).
  - For an unknown store, the owner picks terms, 出版社 and レーベル freely. An
    edited filter is kept on the device only.
- **Cards:**
  - the 書影 thumbnail on the left and the レーベル mark (結合商標) on the
    right, both small, each tapped to see it full size;
  - title, 巻次, 版表示, 出版社 and レーベル;
  - the ISBN, when there is one, always in full. It may be hyphenated, but no
    value on a card is ever truncated, the ISBN least of all.
- **The cart:**
  - each card has a 「カゴに入れる」 button. It sets the copy to `in cart` from
    any status the view shows, by compare-and-set (triage's pattern);
  - once tapped, the card shows 「カゴの中 ✓」; tapping again puts the copy back
    in its earlier status.
- **The 会計 board** (bottom bar: スキャン / 検索 / 会計):
  - the store comes from the locator, and the date and time are filled in;
  - it lists the cart lines and any ISBN-only lines;
  - each line takes an optional receipt price, as printed (usually 税込, not
    always);
  - the receipt total and the tax (うち消費税, per purchase) are optional;
  - 明細の合計 is shown beside レシートの合計;
  - 「購入を記録」 never waits on a money field. It makes one 購入, with status
    `in luggage`, and sets the copies `purchased`.
- **Offline writes:** カゴに入れる, its undo, and 購入を記録 go into a queue in
  IndexedDB. The queue is sent in order, and each item is deleted only after its
  own success; 40001 is retried (ADR-007).
  - Replay happens in the foreground (launch, return to the app, a successful
    request, a 送信 button), because iOS has no Background Sync (research §2).
  - A failure that isn't transient goes to a visible list of writes that need
    attention, never a silent drop. This fixes the old PWA's queue bugs
    (research §1a).
- **Scan:**
  - reads the 978/979 EAN-13 and ignores the 192 書籍JAN, with the hint
    「上段のバーコードをスキャンしてください」;
  - answers owned / on a list / waiting to be added / not tracked: from
    `isbn_lookup` when online, from the cached snapshot when offline;
  - typing the ISBN is always possible.
- **Title search** over the cached titles: the lists, owned volumes, 同人誌, and
  adds that are waiting.
- **Adds go through two queues: on the device, then on the server** (owner, Gate
  1):
  1. A volume no list knows is saved on the device: ISBN and/or title, and a
     note.
  2. Whenever the app is online, the unsent adds go to a queue table on euterpe,
     with the other queued writes; a 同期 button sends them by hand.
  3. A server-side processor looks each ISBN up at NDL, taking its turn through
     the shared NDL lock (#216). It then creates the catalogue rows
     (著作 → 表現形
     → 巻 → 体現形) and a `want` copy, so the volume is on the want list before
     the trip ends.
  4. A lookup that finds nothing, or a match that is ambiguous, keeps the add
     and reports why. A title-only add (such as a doujinshi in no source) is
     always kept for review.
  5. The app shows each add's outcome.

  The owner approved this processor's NDL use in principle. How it is triggered
  is open for Gate 2 (design.md).

### Schema changes

- **`購入.tax_jpy`**, nullable `numeric(10, 0)`: the consumption tax on the
  receipt.
  - The name is English, like `total_jpy` and `shipping_jpy`, so it needs no
    glossary row. A Japanese name is #228, after the trip.
- **`record_purchase`**, one function per action (2A). In one transaction it
  takes the client's op id, the 小売店, the time, lines (a 個別資料, or an ISBN)
  each with a price or none, the total or none, and the tax or none. It is
  idempotent by op id, so a replayed call creates nothing new. It needs a small
  op-id record (English name; its shape is set at Gate 2).
- **The add queue:** a new English-named table (ADR-008) of adds, keyed by the
  client's op id, with each add's outcome. A side table links an add to the 購入
  it was bought in, with its price, so no NULL stands for a missing relationship
  (ADR-006).
- **Grants:**
  - only the owner at `aal2` may call `record_purchase` or add to the queue;
  - the processor's role may read the queue, record outcomes, and create
    catalogue rows and copies.
- **Per-レーベル demographic and genre:** no schema change. The schema already
  has them: `シリーズ_統制語` holds a シリーズ's default terms of any role, and
  `付与` includes or excludes a term per 著作 (spec `catalog/classification`,
  "シリーズ defaults, any role").
  - What is missing is data, so this change adds seed data.
  - Claude drafts it and the owner reviews it; a re-runnable task applies it,
    over `deploy:tunnel`.
  - It covers the 対象利用者 and 著作の形式 vocabularies and terms, tags for
    each シリーズ, per-著作 overrides, and the three stores' sections.
  - The glossary's 女性 row notes that 販売対象 has no 少年/青年/少女 code, so
    the 対象利用者 vocabulary is `personal` or `platform` level, with its
    provenance recorded.

No new Japanese schema identifier is planned. UI strings are Japanese, with
English on a toggle.

## Capabilities

### New Capabilities

- `client/shopping-pwa`: the app. Sign-in and offline launch, presets, circle
  browsing, the store filter, cards, the cart, 会計, the offline queue, scan,
  search and adds.
- `catalog/purchases`: recording a 購入 with optional receipt prices, total and
  tax, in one idempotent step.
- `catalog/volume-drafts`: adds of untracked volumes, queued on the server,
  looked up, and turned into catalogue rows with a `want` copy, or kept with a
  reason.

### Modified Capabilities

- `platform/api-access`: who may record purchases, queue adds and process them.
- `platform/deployment`: the app is served on the tailnet and checked by the
  smoke test.

## Impact

- **New files:**
  - `app/shop/`: HTML, JS modules, CSS, the service worker, the manifest and
    `vendor/`;
  - pytest checks for the vendor pins and the precache list;
  - Playwright WebKit stack tests, as for triage.
- **Schema:** one migration (`tax_jpy`, the add queue, the op-id record,
  `record_purchase`, grants), pgTAP tests, and a regenerated `manga.sql`.
- **The add processor:** Python, beside the discovery worker. It shares the NDL
  lock and discovery's volume creation (`scripts/discover/create.py`), and adds
  creation of an unknown 著作 chain. It runs in the existing `worker` service,
  so nothing new runs on euterpe.
- **Seed data:** a reviewed file and a re-runnable task.
- **Deploy:** a `/shop/` handler in `serve.json`, a bind mount, a `deploy:sync`
  source, `config.js` written on euterpe (step 13's pattern), a smoke check, a
  README step, and a worker rebuild.
- **Owner, on device:**
  - a 20-volume scan trial on the iPhone (research §3);
  - one sign-in per Home Screen app, since installed apps don't share storage
    (research §2).
- **Covers:** 書影 already exists for loaded volumes (the Airtable attachments).
  The app fetches 書影 and marks with the session (Storage requires `aal2`) and
  caches the presets' covers and every mark, about 10–20 MB (research §6). #74
  (covers for discovered volumes) does not block this change; a missing cover
  shows nothing.

## Relies on / affects

- **ADR-003:** §2 as amended (`aal2`, `anon` opens nothing), §3 (the client), §5
  (layout is data), §7 (genre apart from demographic, pre-filled from
  レーベル), the roadmap (step 5; "購入/小売店 history" was deferred, and #220
  brings in only in-shop entry).
- **ADR-006:** natural keys, and side tables rather than NULLs. **ADR-007:**
  SERIALIZABLE, and retries on 40001. **ADR-008:** naming.
- **Specs:** `catalog/classification`, `catalog/store-layout`,
  `catalog/collection-model` (the want-list statuses, 結合商標),
  `catalog/doujinshi` (from #66), `client/triage-page` (the patterns reused),
  `ingestion/discovery` (the NDL lock and volume creation),
  `platform/api-access`, `platform/deployment`.
- **Docs:** `docs/domain/glossary.md` (UI labels use its terms; a new section of
  16 copy-status rows), `deploy/README.md` (a new step after step 13).
- **Issues:** #83, #220, #66 (must merge first), #216, #228, #229, #74, #189,
  #21.

## Non-goals

- A Vite or npm build. To revisit after the trip if the app grows.
- Magazines and 雑誌コード (`491…` codes are ignored, like 192).
- **E-commerce:** CDJapan links, proxy requests and mail order (#229, after the
  trip). A failed proxy request goes back to `want` by hand in Studio.
- Editing store layouts, レーベル tags or 著作 overrides in the app; the seed
  file and Studio cover the trip.
- Saving an edited store filter to the server.
- Creating 同人誌 or サークル from an add.
- Online orders (#220's `order_url` and `store_transaction_id`).
- USD purchases.
- Triage actions in this app.
- Background sync, push and WebAuthn.

## Size

By the real work. For comparison, the triage page went from proposal to archive
in one day (2026-12-13), with about 455 lines of JS and one function.

- **Schema:** the migration and pgTAP, about half a day.
- **Seed data:** about half a day: drafting tags for about 30 シリーズ and the
  three stores' sections, plus a small task. Then the owner reviews it.
- **App:** about 1,700 lines, including the add queue and sync and circle
  browsing on #66's views: about 2½ days.
- **The add processor:** about 1 day. Discovery already creates a volume in a
  known run. The new work is matching or creating the 著作, 表現形, 出版社 and
  シリーズ for an unknown work, and reporting kept adds.
- **Deploy and tests:** the deploy wiring, the smoke check and WebKit tests,
  about half a day.

**Total: about 5 days of sessions**, plus the owner's gate reviews, root steps
and on-device trial. The schedule risks are #66 merging on time, and the device
(the decoder on glossy, curved covers, and iOS camera prompts).

## Owner decisions (Gate 1, 2026-12-13)

1. **Adds:** a device queue, sent automatically whenever the app is online, with
   a manual 同期 button too (owner, approving Gate 1), to a server queue table.
   A processor looks each add up at NDL (approved in principle) and creates the
   catalogue rows and a `want` copy. Nothing found, or an ambiguous match, keeps
   the add with a report. The trigger is chosen at Gate 2.
2. **Browsing circles is in**, built on #66's schema. #66 merges first.
3. **Seed data:** Claude drafts it, the owner reviews it, and a re-runnable task
   applies it. Fetching the store sites is OK.
4. **`in cart` stays visible** in every preset.
5. **カゴに入れる** works from any status the view shows.
6. **An edited store filter** stays on the device only.
7. **`tax_jpy`** for the MVP; the Japanese name is #228, after the trip.
8. **An in-shop 購入's status** is `in luggage`.
9. **Cached images:** the presets' covers and every レーベル mark. Anything
   within the PWA's storage limits is acceptable.
10. **A failed proxy request** goes back to `want` by hand in Studio. E-commerce
    is #229.
