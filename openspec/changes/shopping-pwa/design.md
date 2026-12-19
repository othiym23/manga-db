# Design: shopping-pwa

**Gate 1 approved 2026-12-13.** This is the Gate 2 design (docs/workflow.md step
2). Inputs: `proposal.md`, the spec deltas, the research notes
(`pwa-research.md`, cited as "research §N"), `app/triage/`, `scripts/discover/`,
`scripts/load/locks.py`, `scripts/load/ndl.py`, `deploy/`, and #66's schema (the
`doujinshi` workspace).

**Depends on #66.** It must merge first: D7 and D10 read `同人誌_一覧`,
`doujinshi_purchase_list`, `circle_or_title_lookup` and `サークル_即売会_回次`.

## Owner decisions carried in (Gate 1)

- The MVP is 1A + 2A.
- **Presets:** `in cart` shows in every preset, and `proxy request` and
  `ordered` never do. カゴに入れる works from any status the view shows.
- **Store filter:** three reference layouts, plus a free filter kept on the
  device.
- **会計:** an in-shop 購入 is `in luggage`. `tax_jpy` for the MVP (the Japanese
  name is #228).
- **Adds:** queued on the device, sent automatically whenever the app is online
  and by a 同期 button, then processed on euterpe with NDL.
- **Circle browsing** is in.
- **Seed data:** Claude drafts it, the owner reviews it, and a task applies it.
- **Images:** the presets' covers and every mark are cached.
- **Later, not the MVP:** an explicit online/offline mode switch, which queues
  while offline, syncs when switched back, and switches to offline by itself
  when there's no bandwidth. Also e-commerce (#229).

## Decisions

### D1. The add processor polls the queue every 60 s inside the `worker` service

- **Choice:** `schedule.loop` (`scripts/discover/schedule.py`) wakes every 60 s
  instead of sleeping until 03:30. On each tick it:
  1. runs the discovery run if it is due (unchanged);
  2. otherwise, if the add queue has work, processes up to 20 adds.

  Ticks run one after another in the same process, so the nightly run and the
  processor never overlap.

- **Why:** the worker's "in-process scheduler" shape stays as it is, nothing new
  runs on euterpe, and the owner sees an outcome within about a minute of a
  sync. The idle cost is one indexed `EXISTS` query a minute.
- **Rejected:**
  - (b) LISTEN/NOTIFY: Gate 1 recommended it, but it needs this same poll as its
    fallback for missed notifications, plus a held connection and reconnect
    handling, all to save under 60 s;
  - (c) a function the app calls: Postgres can't reach NDL (no `pg_net` or
    `http` is enabled), it would bypass the Python NDL lock, and an HTTP
    endpoint would be a new service.

### D2. `購入.tax_jpy`

- **Choice:** `numeric(10, 0)`, nullable, `CHECK (tax_jpy >= 0)`. A COMMENT
  cites #228.
- **Why:** this follows the currency convention (`.claude/rules/schema.md`). A
  NULL here is an unknown amount, not a missing relationship (ADR-006).

### D3. The add queue: four English-named tables, with outcomes held in side tables

| Table               | Columns (beyond audit columns)                                    | Key                                      |
| ------------------- | ----------------------------------------------------------------- | ---------------------------------------- |
| `shop_add`          | `id serial`, `op_id uuid`, `isbn text`, `title text`, `note text` | `UNIQUE (op_id)`                         |
| `shop_add_added`    | `shop_add_id`, `個別資料_id`                                      | PK `shop_add_id`; `UNIQUE (個別資料_id)` |
| `shop_add_kept`     | `shop_add_id`, `reason shop_add_kept_reason`, `detail text`       | PK `shop_add_id`                         |
| `shop_add_purchase` | `shop_add_id`, `購入_id`, `price_jpy numeric(10,0)`               | PK `shop_add_id`                         |

- **Checks on `shop_add`:**
  - `num_nonnulls(isbn, title) >= 1`;
  - `isbn` is checked like `体現形.isbn`, and normalized by a trigger that calls
    `isbn_normalize`. A 192 code raises 22023, as `isbn_lookup` does;
  - `title` must not be blank.
- **Outcome states:** `queued` means no row in either side table. `added` and
  `kept` are rows in `shop_add_added` or `shop_add_kept`. A constraint trigger
  keeps the two exclusive.
- **The enum** `shop_add_kept_reason`: `not_found`, `ambiguous`,
  `unknown_publisher`, `title_only`, `already_tracked`.
- **`FD:` lines:**
  - `shop_add`: `op_id -> isbn, title, note`;
  - `shop_add_kept`: `shop_add_id -> reason, detail`;
  - `shop_add_purchase`: `shop_add_id -> 購入_id, price_jpy`.
- **The `shop_add_state` view** (security_invoker) gives one row per add, with
  its state, reason and `個別資料_id`, for the app.
- **Why:** ADR-006 puts a missing relationship in a side table, never a NULL.
  The `op_id` natural key makes a replayed insert harmless: the client sends
  `Prefer: resolution=ignore-duplicates`.
- **Rejected:**
  - one table with nullable outcome columns (breaks ADR-006);
  - a uniqueness rule on ISBN (a second add of one ISBN settles as "already
    tracked" instead);
  - the name `volume_draft` (adds aren't drafts any more). The capability path
    `catalog/volume-drafts` stays, as Gate 1 approved it.

### D4. `record_purchase` and the op-id record

- **The op-id record:**
  `purchase_op (op_id uuid PRIMARY KEY, 購入_id integer NOT NULL UNIQUE REFERENCES 購入)`.
- **Signature:**
  `record_purchase(op_id uuid, 小売店_id integer, purchased_at timestamptz, lines jsonb, total_jpy numeric DEFAULT NULL, tax_jpy numeric DEFAULT NULL, new_store_title text DEFAULT NULL, new_store_location text DEFAULT NULL) RETURNS integer`
  (the last two from D16). It returns the 購入 id. It is `SECURITY INVOKER`
  plpgsql, granted to `authenticated` only and revoked from `PUBLIC`, `anon`,
  `service_role` and `discovery_worker`. `require_second_factor` already refuses
  `aal1`.
- **Lines:** each is `{"個別資料_id": n, "price_jpy": n|null}` or
  `{"isbn": s, "price_jpy": n|null}`. JSON rather than a composite array,
  because supabase-js `rpc()` sends JSON as it is.
- **Steps:**
  1. If `op_id` is already in `purchase_op`, return its 購入.
  2. Otherwise insert the 購入 (`status = 'in luggage'`) and the `purchase_op`
     row.
  3. Handle each line by the purchases spec: a copy in an accepted status, a
     known ISBN, or an unknown ISBN, which inserts a `shop_add` with
     `gen_random_uuid()` plus a `shop_add_purchase` row.
  4. Set the copies `purchased`, with `purchase_date = purchased_at`.
- **Errors:**
  - a copy not in an accepted status raises `55000`, with DETAIL
    `個別資料_id=N status=S`;
  - a bad ISBN or a 192 code raises `22023`;
  - an unknown 小売店 raises `23503`.

  Any error rolls back the whole call.

- **Concurrency:** two concurrent calls with one op id conflict on the
  `purchase_op` PK. Under SERIALIZABLE that is a `40001` or a `23505`. The
  client retries both (`withRetry`, 3 tries, as in `app/triage/triage.js`), and
  the retry returns the existing 購入 at step 1.
- **Why:** 2A, one call per action, and all or nothing (ADR-007).
- **Rejected:** several PostgREST inserts, which a lost response could leave
  half-done; an `op_id` column on 購入, which would be NULL on loaded rows.

### D5. The cart uses plain compare-and-set, with no function

- **Choice:**
  `PATCH 個別資料 SET status = :to WHERE id = :id AND status = :from`, then
  `select('id,status')`. This is triage's pattern (`triage.js` `act`). The undo
  is the same call with `from` and `to` swapped.
- **Zero rows back:** re-read the copy. If its status is already `:to`, the
  write succeeded (a replay). If it is anything else, the write goes to the
  attention list with both values. 40001 goes through `withRetry`.
- **Why:** the PATCH is idempotent as it stands, and the owner at `aal2` already
  has UPDATE on 個別資料 (spec platform/api-access). A function would add a
  migration for nothing.
- **Rejected:** `cart_add` and `cart_remove` functions; compare-and-set on
  `modified_at`, which conflicts on any edit to the notes (research §5).

### D6. What the processor writes, and as which role

- **Role:** `discovery_worker`, through two new `SECURITY DEFINER` functions
  (owner `postgres`, `search_path` pinned) granted only to it:
  - `apply_add(shop_add_id integer, volume jsonb DEFAULT NULL) RETURNS integer`.
    It returns the new `個別資料_id`, or NULL when the add was kept.
  - `keep_add(shop_add_id integer, reason shop_add_kept_reason, detail text)`.
- **New grants for the role:** `SELECT` on `shop_add` and `shop_add_state`.
  Nothing else changes: no write grant on `shop_add`, so it can't delete or
  rewrite an add (spec platform/api-access).
- **What `apply_add` does, in one transaction:**
  1. It locks the add and refuses one that is already settled, so a second call
     is a no-op. A `not_found` row is the exception: it is replaced when the add
     is retried.
  2. **Already-tracked rule:** if a 体現形 has the add's ISBN, it creates a copy
     only when that 体現形 has no copy in a want-list or owned status
     (`is_owned`, or the `purchase_list` statuses). Otherwise it keeps the add
     as `already_tracked`.
  3. Otherwise it creates the rows `volume` describes:
     - the 著作 and its ja 表現形, unless `volume` gives a `著作_id`;
     - the 巻 (`edition_type '単行本'`), unless one exists for (表現形, 巻次);
     - the 体現形 (`冊子`, the ISBN, `版表示`, 出版社, 出版者, release date);
     - its 体現形_シリーズ, or a `体現形_シリーズ_未確認` row when no シリーズ
       matched.
  4. It creates the copy: `want`, or `purchased` with a `purchase_item` at the
     add's price when `shop_add_purchase` links the add to a 購入.
  5. It records `seen_identifier` (`ndl_search`) and the `shop_add_added` row.
- **Why:**
  - `discovery_worker`'s grants stay narrow. Its 個別資料 access today is a
    pending-only policy, and `create.py` draws ids with `nextval` to avoid
    `RETURNING` for that reason.
  - The already-tracked check needs to see every copy, which a definer function
    can do without widening the role.
  - The rules sit in SQL, where pgTAP tests them.
- **Reuse:** `create.py`'s insert shape (体現形 `冊子`/`通常版`, seen ISBN) is
  mirrored. Python reuses `ndl.Client` (spacing, 429 handling, budget),
  `ndl.parse`, `_norm`, `_publisher_matches`, `volume_of`/`bare_volume`,
  `access_points.assign` and `db.retry_serializable`.
- **Rejected:**
  - a new role (another password and `.env` entry for one job);
  - widening `discovery_worker` to INSERT on 著作 and 表現形 and to read every
    copy;
  - calling `create.py` directly: it needs an existing `Run` (a 表現形 and its
    シリーズ), and an add usually has none.

### D7. Processor matching rules (`scripts/discover/adds.py`)

Per tick: open the NDL lock connection and wait with
`locks.lock(conn, locks.NDL, timeout=60)`. Like the worker, it never takes
`NDL_LOADERS`, so it goes ahead of a loader's next unit. If it doesn't get the
lock in time, it skips the tick. Then, for each add, oldest first:

1. **No ISBN:** `keep_add(title_only)`. No request is sent.
2. **The ISBN is on a 体現形 already:** `apply_add(id)`, with no request (D6
   step 2).
3. **Otherwise,** one OpenSearch query `isbn=<ISBN>`, parsed with `ndl.parse`.
   The parse is extended for `dc:creator`, `dcndl:titleTranscription`,
   `dcndl:seriesTitle` and `dcterms:issued`.
4. **Records:** keep the candidates whose `isbns` contain the ISBN. Candidates
   that agree on title, volume and 出版社 after `_norm` count as one (the JPRO
   and NDL records of the same book).
   - None: `keep_add(not_found)`.
   - More than one distinct: `keep_add(ambiguous, "n records")`.
5. **出版社:** `_publisher_matches` against every `出版社.native_name`.
   - None: `keep_add(unknown_publisher, <publisher>)`. An unknown 出版社 is
     never created.
   - More than one: `ambiguous`.
6. **著作:** the title proper (`_title_proper`/`_strip_marker`), compared by
   `_norm` with `著作.title`.
   - Exactly one 著作: use it and its ja 表現形.
   - None: a new 著作. Its access point comes from `access_points.assign` (title
     plus the first creator; a qualifier on collision), and the 表現形's is
     `"{著作 AP}. 日本語"`, as `works.py` builds it.
   - More than one: `ambiguous`.
7. **巻次:** `volume_of`.
   - None, for a new 著作: `1` (a one-shot; owner question 2).
   - None, for an existing 著作: `ambiguous, "no volume"`.
   - An existing 巻 whose 体現形 has the same 版表示 and no ISBN:
     `ambiguous, "volume exists without ISBN"` (the owner links it in Studio).
8. **シリーズ:** `seriesTitle`, compared by `_norm` with that 出版社's シリーズ
   names. Exactly one gives a membership; otherwise the 体現形 awaits シリーズ
   review.
9. **Writing:** `apply_add(id, volume)`, under `db.retry_serializable`.
10. **Retry:** an add kept as `not_found` is tried again when its
    `shop_add_kept.modified_at` is more than 7 days old. A miss touches
    `modified_at`. No other reason is retried.

- **Limits:** at most 20 adds per tick, and `ndl.Client(budget=20)`.
- **Logging:** times, counts and reasons only, never a DSN (as in
  `schedule.py`).
- **Report:** one line per add in the worker's report directory.

### D8. App layout: `app/shop/`, plain ES modules, no framework (~2,000 lines)

| File                          | Purpose                                                                                                                                                 | ≈ lines |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | ------: |
| `index.html`                  | The shell: every view's markup, the bottom bar (スキャン / 検索 / 会計), `<video playsinline muted>`, and the `import("./app.js")` loader (triage #171) |     140 |
| `shop.css`                    | Dark theme, cards, the bottom bar, the 会計 board                                                                                                       |     320 |
| `app.js`                      | Boot, view switching (no hash or pushState: research §2, camera), the language toggle                                                                   |     200 |
| `auth.js`                     | Sign-in to `aal2`, `assuranceView`, `leftAfterAuthError`: ported from `triage.js`                                                                       |     120 |
| `idb.js`                      | A small promise wrapper over IndexedDB (no `idb` dependency)                                                                                            |     100 |
| `sync.js`                     | The outbox, replay, `withRetry`, the reachability probe, the attention list                                                                             |     260 |
| `cache.js`                    | Snapshot refresh, and the image cache (D9)                                                                                                              |     200 |
| `lists.js`                    | Presets, the filter layer, sorting, card rendering (textContent only)                                                                                   |     260 |
| `cart.js`                     | カゴに入れる, the 会計 board, `record_purchase`                                                                                                         |     200 |
| `scan.js`                     | Camera, the decoder, and the 978/192 filter (D11)                                                                                                       |     160 |
| `search.js`                   | Title search, and circle search and browsing                                                                                                            |     140 |
| `adds.js`                     | The add form and the outcome list                                                                                                                       |     100 |
| `i18n.js`                     | The JA/EN label table                                                                                                                                   |     120 |
| `sw.js`                       | The service worker (D9)                                                                                                                                 |      60 |
| `manifest.json`, `icon-*.png` | Install metadata. `.json`, not `.webmanifest` (research §2: Go's MIME table)                                                                            |       — |
| `vendor/`                     | `supabase.js` (a copy of triage's pinned file), `barcode-detector.iife.js`, `zxing_reader.wasm`, `README.md`                                            |       — |
| `config.js`                   | The anon key, written on euterpe, never committed                                                                                                       |       — |

- **Supabase client:** created with `auth.storageKey: "manga-megami-shop"`, so
  it can't collide with triage's session even if storage turns out to be shared
  (D12).
- **Rejected:**
  - one large module, as the old PWA was: its bugs hid in 1,075 lines (research
    §1a);
  - import maps: there are no bare specifiers to map.

### D9. Service worker, version check, IndexedDB, sync and images

- **Precache:** `sw.js` holds `const PRECACHE = [...]` and
  `const VERSION = "<12 hex>"`.
  - On install it caches the list. On activate it deletes the other versions.
  - Fetch is cache-first for `/shop/` URLs. Everything else (`/rest`, `/auth`,
    `/storage`) passes straight to the network.
- **The version is a content hash,** not a hand-bumped number:
  - `mise run shop:version` writes the first 12 hex digits of the sha256 over
    the precached committed files, in sorted order.
  - `tests/app/test_shop_files.py` fails if:
    - `PRECACHE` ≠ the folder's files + `config.js` − `sw.js` −
      `vendor/README.md`;
    - `VERSION` ≠ the recomputed hash;
    - a vendored file's sha256 ≠ its row in `vendor/README.md`.

  This settles the stale `triage.js` problem from step 13.4 for this app.

- **IndexedDB `shop`, version 1:**
  - **`snapshot`:** name → `{rows, fetched_at}`, for `shop_copy`,
    `isbn_holding`, `doujinshi_purchase_list`, `同人誌_一覧`, `サークル`, the
    placements, the 小売店 sections with their term and シリーズ ids, the terms,
    出版社 and シリーズ;
  - **`outbox`:** `op_id` →
    `{kind: status|purchase|add, payload, created_at, attempts, last_error}`,
    read in `created_at` order;
  - **`attention`:** writes refused for a reason a retry can't fix;
  - **`adds`:** the local adds, plus the outcomes mirrored from
    `shop_add_state`;
  - **`images`:** a Storage path → Blob;
  - **`prefs`:** the preset, the store filter and the language.

  The local copy is updated optimistically, in the same IndexedDB transaction
  that queues the write.

- **Sync triggers:**
  - launch;
  - `visibilitychange` to visible;
  - `online`;
  - after any successful request;
  - the 送信/同期 button.
- **Each sync pass:**
  1. Probe: `rpc('transaction_isolation')`, with a 5 s timeout, never
     `navigator.onLine` (research §2).
  2. Replay the outbox, then refresh the snapshot, then re-apply anything still
     queued on top of it. This fixes old-PWA bug 4.
- **Single flight:** `navigator.locks.request("shop-sync", {ifAvailable: true})`
  (Safari has Web Locks), with a module flag as a fallback.
- **Replay** follows research §5's error table:
  - a network failure stops the pass;
  - 401/403 checks the AAL again and keeps the queue;
  - 40001 is retried 3 times, then left queued;
  - a 4xx data error goes to `attention`.
- **Images:** for the presets' copies and every mark, fetched with
  `storage.from(bucket).download(path, {transform: {width: 600}})`. Storage
  needs `aal2`, so a plain `<img src>` won't do. imgproxy is already deployed
  (`ENABLE_IMAGE_TRANSFORMATION`).
  - 600 px serves as both the thumbnail and the full-size view. At about 60–100
    KB each, that is about 40–60 MB for about 600 covers plus about 30 marks.
  - `navigator.storage.persist()` is called at startup. Settings show
    `persisted()` and `estimate()` (a line above the footer, below).
  - Paths no longer in the snapshot are pruned after each refresh.
  - **Saving is shown (#259,** found at the Gate 4 on-device check, approved
    2026-12-17). `cacheImages` takes an `onProgress({saved, total})` callback,
    called before the first download and after each image is stored (never when
    nothing is to be downloaded), and returns `{added, saved, total, full}`.
    `refreshImages` in `app.js` draws `#images`, a `role="status"` line beside
    `#offline`: 「画像を保存中 120 / 840」 with a `<progress>` bar while
    saving; 「画像をすべて保存しました（840）」 for 4 s when
    done; 「容量不足：画像
    300 / 840 を保存」 when storage ran out, or 「画像 830 / 840
    を保存（残りは次の同期で）」 when some downloads failed, both until the next
    refresh. A line `#storage` above the footer credit shows `persisted()` and
    the estimate's usage (「保存領域: 永続 · 使用 123 MB」; 「永続でない」 in a
    warning colour), refreshed after `persist()` resolves, when an image run
    ends, and on return to the foreground. One image run at a time: a sync
    during a run leaves it to finish.
- **Rejected:**
  - signed URLs, which expire offline;
  - full-size originals (the Airtable attachments' sizes are unknown);
  - Workbox, which would need a build.

### D10. Presets and the store filter read two new views and #66's

**New views** (security_invoker, cheap migrations):

- **`shop_copy`:** one row per 体現形 copy whose status is `research`, `queued`,
  `want`, `in cart` or `out of print`. `proxy request` and `ordered` are
  filtered out here.
  - It has `purchase_list`'s columns, plus `著作の読み` and `シリーズの読み` for
    sorting, the main 書影 path, and the effective mark's path.
  - It also has `term_ids int[]`, the effective terms of the copy's 巻
    (`巻_実効_統制語`), and `series_ids int[]`, the シリーズ of every 体現形 of
    the same 巻 and 版表示: the same rule as `section_purchase_list`.
- **`isbn_holding`:** one row per 体現形 with an ISBN or any copy (`isbn` is
  NULL for a copy with no ISBN): `isbn`, `体現形_id`, title, 巻次, 版表示 and
  `item_statuses[]`. It is the offline answer to a scan.
- **`shop_pending_copy`** (added by D17, #278): `shop_copy`'s columns for the
  `pending` copies with an ISBN. No list reads it; an offline scan result shows
  its rows as cards.

The client filters these offline:

| Preset         | Rows                                                                                                                              | Order                                                             |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| want list      | `shop_copy` where status ∈ {`want`, `in cart`}                                                                                    | 出版社 → シリーズ (none last) → 著作 → 巻次 → 版表示              |
| used bookstore | `shop_copy` where status ∈ {`want`, `queued`, `research`, `in cart`}                                                              | 出版社 → 著作 → 巻次                                              |
| market         | `shop_copy` where status ∈ {`want`, `out of print`, `in cart`}, then `doujinshi_purchase_list` where status ∈ {`want`, `in cart`} | books as for the used bookstore; 同人誌 by first サークル → title |

- **Sorting:** `Intl.Collator("ja", {numeric: true})`, on the reading when there
  is one, else the name. 巻次 sorts naturally, so `25.2` comes before `25.10`,
  as the `natural_sort` collation does.
- **The store filter:**
  - Choosing a 小売店 lists its sections in `display_order`.
  - A chosen section keeps a copy when `term_ids` meets the section's
    `売場_統制語` ids, or `series_ids` meets its `売場_シリーズ` ids. This is
    `section_purchase_list`'s rule.
  - The free filter is chips for 対象利用者 and 著作の形式 terms, 出版社 and
    シリーズ: OR within a kind, AND across kinds. It is saved in `prefs` only.
- **Why not read `section_purchase_list` directly:** it answers only saved
  sections, it stops at `ordered`, so `out of print` copies never match, and it
  can't serve the free filter offline. Instead, pgTAP checks that the client's
  array rule gives exactly `section_purchase_list`'s rows for the statuses both
  cover.
- **Rejected:**
  - changing `purchase_list` to add `out of print`: other readers and specs rely
    on it;
  - two selects joined on the client for ownership (research Q6): the view is
    one read, and a stable contract for a future native client.

### D11. Decoder: the `barcode-detector` 3.2.6 IIFE ponyfill, with the wasm from `vendor/`

- **Loading:**
  - a classic `<script>` for `vendor/barcode-detector.iife.js` defines
    `window.BarcodeDetectionAPI`;
  - `prepareZXingModule({overrides: {locateFile: () => "vendor/zxing_reader.wasm"}})`
    stops the default jsDelivr fetch;
  - the wasm's sha256 is pinned against the package's `ZXING_WASM_SHA256`
    (research §3).
- **Detection:**
  - feature-detect a native `BarcodeDetector` first;
  - `formats: ["ean_13"]`;
  - rear camera, ideal width 1920 and no minimum; on `OverconstrainedError`,
    retry with the rear camera alone.
- **Filtering:**
  - accept `rawValue` matching `^97[89]\d{10}$` only after two identical reads
    in a row;
  - drop `^192` and `^491`;
  - when both codes are in frame, take the 978 one;
  - a 192 code alone shows 「上段のバーコードをスキャンしてください」.
- **Camera lifetime (replaced by D17, #277, after the first shopping trip):**
  start it when the scan view opens (the スキャン tap), and stop every track
  when the scan view is left, as well as on `visibilitychange`/`pagehide`
  (WebKit bug 280394: a stream kept in the background stops delivering frames).
  Back in the foreground on the scan view, the camera is asked for again. Typing
  the ISBN is always available.
  - The owner ruled this on 2026-12-14, replacing the earlier plan of one stream
    kept for the whole session: a live stream drains the battery and keeps the
    camera light on while the owner browses the lists. The cost is a possible
    permission prompt on the next スキャン tap.
- **Results lead to the cart (#268,** found at the Gate 4 on-device check,
  2026-12-18). A listed volume's scan result, and a listed copy's title-search
  result, show each listed copy (its `shop_copy` row) as the list's card
  (`renderCard`), with 「カゴに入れる」. The cart's click handler is delegated
  from `#app`, which holds the list and both result views, so one handler and
  one status guard (`toggleCart`) serve all three; after a toggle the list, the
  scan result (`refreshResult`, from the snapshot, with no new lookup) and the
  search results are redrawn. Owned volumes, adds, known-only volumes and
  untracked ISBNs keep their text result, as does a listed volume whose copies
  the snapshot doesn't hold yet.
- **Rejected:** the ES build (two files, no gain); zxing-js (in maintenance
  mode); Quagga2 (false positives); commercial SDKs (licence keys) (research
  §3).

### D12. Sign-in, reused from triage

- **Choice:** password, then TOTP, then `aal2`, routed by `assuranceView()`.
  Cached data renders before auth resolves, because
  `getAuthenticatorAssuranceLevel()` decodes the stored JWT locally (research
  §2).
- **Does `/shop/` share storage with `/triage/`?** Research says this is
  untested. The design works either way (D8's distinct `storageKey` and database
  name).
- **Check (on-device checklist, item 2):** install both, sign in to `/shop/`,
  then open `/triage/`. If it is already signed in, storage is shared; otherwise
  each app signs in once. Only the number of sign-ins changes.

### D13. Seed data: reviewed TOML files and `mise run seed`

- **Files:**
  - `seed/classification.toml`: vocabularies with provenance, terms,
    `シリーズ_統制語` tags (keyed by 出版社 name + シリーズ name), and per-著作
    overrides (`付与`, source `owner`, include or exclude, keyed by the 著作's
    access point);
  - `seed/store-layouts.toml`: 小売店 (title + `store_location`), sections
    (`floor_label`, name, `display_order`), each section's terms and シリーズ.

  TOML because Python 3.14 has `tomllib`, so there is no new dependency, and it
  diffs well for review.

- **The task:** `scripts/seed/`, run by `mise run seed -- [--dry-run]` with
  `LOAD_DSN` as `postgres` over `deploy:tunnel`, like the loaders.
  - It upserts by natural key.
  - For every section and シリーズ the file names, it makes the link rows match
    the file exactly, so moving 百合 between floors is an edit plus a rerun.
  - It never touches rows the file doesn't name.
  - It reports what it inserted, updated, removed and could not resolve, such as
    an unknown シリーズ.
- **Drafting** (implementation step, before Gate 4): from the three stores'
  public floor guides (fetches approved) and the labels' pages. Each section
  cites its source and date in a comment.
- **Rejected:** a data migration (deployed migrations can't change, but layouts
  do); entering the data by hand in Studio.

### D14. Deploy

1. **`deploy/tailscale/serve.json`:** add `"/shop/": {"Path": "/srv/shop"}`
   before `/`.
2. **`deploy/compose.yaml`:** the `ts` service gets `./shop:/srv/shop:ro`.
   `mkdir -p shop` runs before `ts` restarts (DSM refuses a missing bind
   source).
3. **`deploy:sync`:** add `app/shop` beside `app/triage`. `config.js` is already
   excluded.
4. **README step 15:** the owner writes `shop/config.js` with step 13.3's
   one-liner, changed only in its path, then runs `up -d --force-recreate ts`.
   Then `build worker` and `up -d worker`, since the worker now carries
   `adds.py` and the 60 s tick. `deploy:worker-context` already copies
   `scripts/discover`.
5. **`scripts/deploy/smoke.py`:** add `shop_app_served`:
   - `/shop` returns 302 to `/shop/`;
   - `/shop/` returns 200;
   - `/shop/vendor/zxing_reader.wasm` is served as `application/wasm`;
   - `/shop/sw.js` returns 200.
6. **Migrations:** applied with `deploy:migrate` over `deploy:tunnel`, dry run
   first.
7. **Seed data:** `mise run seed` after the owner reviews it.

### D15. Testing

- **pgTAP:** `supabase/tests/NNN_shopping.test.sql`, one transaction:
  - `tax_jpy`;
  - `record_purchase` (every catalog/purchases scenario);
  - the `shop_add` checks;
  - `apply_add`/`keep_add`, with fixed `volume` JSON;
  - the `shop_copy` arrays matching `section_purchase_list`;
  - the grants (`anon`, `aal1`, `discovery_worker`).
- **pytest:**
  - `tests/discover/test_adds.py`: the processor against the throwaway database,
    with a stub `ndl.Client` serving recorded replies;
  - `tests/discover/test_schedule.py`: the 60 s tick;
  - `tests/app/test_shop_files.py`: the vendor pins, the precache list and
    `VERSION`;
  - `tests/seed/test_seed.py`: an idempotent rerun, links synced, unknowns
    reported;
  - `tests/deploy/test_smoke.py`, `test_compose.py`, `test_deploy_tasks.py`.
- **NDL fixtures:** replies captured live, read-only, with the owner's OK (owner
  question 1; `~/.claude/rules/live-api-shapes.md`). Until then the processor's
  ISBN-query path is unverified, and it fails closed: an unreadable reply keeps
  the add as `not_found`.
- **Playwright WebKit:** `tests/app/test_shop_stack.py`, marker `stack`, against
  the local stack, as `tests/deploy/test_stack.py` drives triage.
  - Offline uses `context.set_offline(True)`.
  - 40001 and mid-replay failures use `page.route()` to answer one request with
    40001, or to abort it.
  - The decoder is fed a fixture PNG holding a 978 and a 192 code, through
    `BarcodeDetector.detect(ImageBitmap)`.
  - The camera itself is tested on the device.
- **On-device checklist** (owner, iPhone and iPad, at Gate 4):
  1. Install `/shop/`, sign in, then go to airplane mode and relaunch: the list
     shows.
  2. Run the storage check (D12).
  3. A 20-volume scan trial (glossy, curved, obi on), counting misreads and time
     to read (research §3).
  4. Camera prompt behaviour on launch and resume.
  5. Wait more than an hour, then send a write: does the refreshed session keep
     `aal2`? (research §2, unverified).
  6. Check `persisted()`, and storage use after the image cache fills: read the
     storage line above the credit (「保存領域: 永続 · 使用 … MB」), no Web
     Inspector needed.
  7. One real checkout and one add, end to end.

### D16. Stores added at checkout (owner decision, 2026-12-14)

The owner shops at stores the database doesn't have yet, and has to record the
purchase there and then, often offline. A catch-all "Other" store was offered
and rejected by the owner: it would lose where the book was bought. The decision
is on #83 (comment of 2026-12-14).

- **App:** the 会計 board's store menu ends with 「新しい店…」 ("New store…"),
  which opens two fields: a name (required, trimmed, not blank) and a branch or
  location (optional; blank is none). 「追加」 keeps the store on the device, in
  `prefs` `newStores` as `{id: "new:<uuid>", title, store_location}`, and
  chooses it on the board. A name and branch the menu already lists (a snapshot
  row, or a store added before) chooses that one instead. The store is in the
  board's menu and the store filter at once, online or offline. It has no
  `小売店_売場` rows, so the filter offers its free filter, as for any store
  without a layout.
- **Purchase payload:** `小売店_id: null` with `new_store_title` and
  `new_store_location`. The outbox, replay and op-id idempotency are unchanged.
- **`record_purchase`:** exactly one of `小売店_id` and `new_store_title`, else
  `22023` naming the problem (neither, both, or a location without a title); a
  blank title is `22023`. For a new store it uses the 小売店 with that title and
  `store_location` (`IS NOT DISTINCT FROM`, so no location matches only no
  location), else inserts it, in the purchase's transaction. So purchases queued
  offline at one new store need no ordering: the first creates it and the rest
  find it. A replay returns at step 1 and creates nothing. Two devices creating
  one store at once conflict on `小売店_natural_key` (`23505`, or `40001` under
  SERIALIZABLE); the retry finds the row.
- **Access:** owner only, at `aal2`, through `record_purchase`
  (`SECURITY INVOKER`; `authenticated` already holds INSERT on 小売店). No new
  function, no new grant.
- **Afterwards:** once the purchase is recorded and the snapshot refreshed, the
  row matches the device's store by name and branch; the menus list the row
  (`lists.js` `mergeStores`), a filter or board set to the device's store moves
  to the row's id, and the device's entry is dropped. A purchase refused and put
  back on the board (「ボードに戻す」) lists its new store again.
- **Not in the app:** renaming or deleting a store, in the database or on the
  device; that stays in Studio. A store added on the device and never bought at
  stays there.
- **Rejected:** an "Other" store (the owner); a separate store-creation call,
  which would need its own queue entry ordered before the purchases, and a grant
  on 小売店 for the app.

### D17. Fixes from the first shopping trip (owner, Kinokuniya SF, 2026-12-18)

- **One camera grant per launch (#277).** iOS home-screen apps don't keep a
  camera grant: each `getUserMedia` call after the stream was stopped can ask
  again, and the owner was asked at every scan. This replaces D11's camera
  lifetime, and the owner's 2026-12-14 ruling it records, with:
  - the stream is asked for at the first スキャン tap and kept for the launch;
  - leaving the scan view sets every track's `enabled` to `false` and stops the
    frame loop: the camera light should go out and frames stop, but the grant
    and the stream are kept. Opening the scan view again sets `enabled` back and
    plays the video, with no new `getUserMedia` call;
  - in the background the tracks are disabled the same way. After 5 minutes
    hidden they are stopped (a long absence is a new visit, and WebKit bug
    280394 makes a stream kept there unreliable). Back in the foreground, an
    ended track, or a video that doesn't move within 2 s, is replaced by a new
    stream, which may ask again;
  - `pagehide` stops every track.
  - **Unverified on the device:** whether disabling the tracks turns the iOS
    camera light off, and whether one grant really covers a launch. On-device
    checklist item 4 checks both; the browser test checks only that
    `getUserMedia` is called once across two visits to the scan view.
- **A pending copy can go in the cart (#278).** The database already allows it:
  D5's compare-and-set has no status guard, and `record_purchase` takes a
  `pending` copy. The app could not, because `shop_copy` leaves `pending` out,
  so the copy had no card. Now an online lookup's `isbn_lookup` rows give the
  `pending` copies (`個別資料_id` and `item_statuses`) as cards on the result,
  next to the snapshot's listed copies. Putting one in the cart also adds it to
  the device's `shop_copy` snapshot as `in cart`, so the list and the 会計 board
  show it at once, offline too, until the next refresh brings the real row.
  - **Offline too (owner, 2026-12-18).** `isbn_holding` has no copy ids, so at
    first an offline result for a `pending` copy stayed text. A new view,
    `shop_pending_copy` (migration `20261218000100_shop_pending_copy.sql`), is
    `shop_copy`'s body with its filter changed to `status = 'pending'` and an
    ISBN present, so its columns are `shop_copy`'s, in order (a pgTAP test pins
    that). The app syncs it as one more snapshot source, and an offline lookup
    takes the scanned ISBN's rows from it as the result's pending cards, the
    same `unlisted` rows the online path builds from `isbn_lookup`; putting one
    in the cart adds the whole row to the device's `shop_copy`.
  - **Why a view of its own, not `pending` in `shop_copy`:** every reader of
    `shop_copy` (the presets, the store filter, the counts, the 会計 board,
    title search, and the image cache of #266) would have to leave `pending` out
    again, and the image pass would fetch covers for every pending copy
    (hundreds live, from discovery) that no list shows. Nor columns on
    `isbn_holding`: it has a row per 体現形 with an ISBN (thousands), and a card
    needs most of `shop_copy`'s columns. The new view holds only the pending
    copies, and only the scan reads it. Its cost is a copied view body, to be
    kept in step with `shop_copy`.
- **Pending copies in title search (owner, 2026-12-18).** A title search finds
  the pending copies too, from the `shop_pending_copy` snapshot, as cards with
  「カゴに入れる」: the same `unlisted` rows an offline scan shows, so putting
  one in the cart takes the same path (the cart handler's copy lookup reads
  `shop_pending_copy` after `shop_copy` and the 同人誌 list). A pending copy
  already in the device's `shop_copy` (put in the cart, not yet refreshed) is
  shown from there, once.
- **One version after an update (owner, 2026-12-18).** After #287 and #288 were
  deployed, the owner's phone kept showing a pending copy's scan result as text,
  with an empty ISBN field: both the pre-#287 build. Closing and reopening the
  app twice brought the new build. The cause is the update's timing, not a mixed
  precache: a launch loads the cached (old) build first, and only then does the
  browser find the new `sw.js`, which installs, takes over (`skipWaiting`,
  `clients.claim`) and deletes the old cache while the page goes on running the
  old files. Only the next launch runs the new build, and an iOS home-screen app
  that is resumed rather than launched makes no navigation, so the browser
  doesn't look for a new `sw.js` at all. Now:
  - on `controllerchange`, a page that had a worker when it loaded reloads once,
    into the new build (a first install doesn't reload);
  - on return to the foreground, the app calls `registration.update()`.

  So one launch, or one return, after a deploy ends in the new build. A reload
  keeps the outbox, the cart and the board's ISBN lines (IndexedDB); board
  fields being typed at that moment would be lost, which is why it happens only
  as a launch or return finds an update. Still open: `deploy:sync` copies
  `sw.js` before `sync.js` and `vendor/`, so a worker that installs during the
  copy could cache a mix under the new `VERSION` until the next deploy; not
  seen, and not fixed here.

- **The ISBN field (#279).** It starts as `9784` with the caret after it (on
  focus, a field reading `9784` puts the caret at the end). After a lookup it is
  reset to `9784`, not selected: the ISBN looked up stays on the result, and the
  next Japanese ISBN needs only its last nine digits. A typed code that is
  refused (a 192 price code, an invalid ISBN) stays in the field to be fixed. A
  clear button (×, `aria-label` 「ISBNを消す」 / "Clear ISBN") empties it and
  focuses it, for a 979 ISBN or a 491 magazine code.

## Scenario → test plan

Finalized in `plan.md`. The names below are the targets. Key: `pg:` is
`supabase/tests/NNN_shopping.test.sql`, `py:` is a pytest test, and `wk:` is
`tests/app/test_shop_stack.py`.

| Scenario                                                                        | Test                                                                                        |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| **client/shopping-pwa**                                                         |                                                                                             |
| Password alone shows nothing                                                    | `wk: test_password_alone_shows_nothing`                                                     |
| Launch with no network                                                          | `wk: test_launch_offline_shows_cache`                                                       |
| One version after an update (D17)                                               | `wk: tests/deploy/test_shop_update.py::test_one_version_after_update`                       |
| Committed copies never listed                                                   | `wk: test_presets_hide_committed`; `pg: shop_copy excludes proxy/ordered`                   |
| Want list in shelf order                                                        | `wk: test_want_list_order`                                                                  |
| Out of print only at the market                                                 | `wk: test_out_of_print_market_only`                                                         |
| Queued at the used bookstore                                                    | `wk: test_queued_used_bookstore_only`                                                       |
| Wanted doujinshi at the market                                                  | `wk: test_market_lists_doujinshi_by_circle`                                                 |
| A circle's books                                                                | `wk: test_circle_books`                                                                     |
| Placement shown                                                                 | `wk: test_circle_placement` (dropped if #66 cuts A1)                                        |
| Circles offline                                                                 | `wk: test_circles_offline`                                                                  |
| A reference store's section                                                     | `wk: test_store_section_filter`; `pg: shop_copy arrays = section_purchase_list`             |
| An ad-hoc filter for an unknown store                                           | `wk: test_free_filter`                                                                      |
| Clearing the filter                                                             | `wk: test_clear_filter`                                                                     |
| ISBN whole on a narrow screen                                                   | `wk: test_isbn_not_truncated_320px`                                                         |
| Cover and mark                                                                  | `wk: test_cover_and_mark`                                                                   |
| No cover                                                                        | `wk: test_no_cover_no_placeholder`                                                          |
| Progress while saving (#259)                                                    | `py: tests/app/test_shop_cache.py::test_progress_counts_up_to_total`                        |
| Done, then hidden (#259)                                                        | `wk: test_cover_and_mark` (the line's setup)                                                |
| Storage line: persistent and used, not persistent                               | `wk: test_cover_and_mark` (the line's shape)                                                |
| Storage line: no storage API                                                    | none: a one-line guard, checked on the phone                                                |
| Storage full stays (#259)                                                       | `py: tests/app/test_shop_cache.py::test_storage_full_stops_and_says_so`                     |
| Some images not downloaded (#259)                                               | `py: tests/app/test_shop_cache.py::test_failed_download_is_not_counted`                     |
| Nothing to save shows nothing (#259)                                            | `py: tests/app/test_shop_cache.py::test_nothing_to_save_reports_nothing`                    |
| Into the cart                                                                   | `wk: test_cart_add`                                                                         |
| Out of the cart again                                                           | `wk: test_cart_undo_restores_status`                                                        |
| Pending copy into the cart (#278)                                               | `wk: test_pending_copy_into_cart_from_scan`                                                 |
| Pending copy into the cart offline (#278)                                       | `wk: test_pending_copy_into_cart_from_scan` (its offline leg); `pg: shop_pending_copy`      |
| Changed elsewhere                                                               | `wk: test_cart_conflict_needs_attention`                                                    |
| Recording with blank prices                                                     | `wk: test_checkout_blank_prices`                                                            |
| Totals compared                                                                 | `wk: test_checkout_totals`                                                                  |
| Checkout offline                                                                | `wk: test_checkout_offline_once`                                                            |
| New store at checkout, offline                                                  | `wk: test_checkout_offline_once` (D16)                                                      |
| Queue survives a relaunch                                                       | `wk: test_queue_survives_relaunch`                                                          |
| Partial failure keeps the rest                                                  | `wk: test_partial_replay`                                                                   |
| Serialization failure retried                                                   | `wk: test_40001_retried`                                                                    |
| Refused write kept for attention                                                | `wk: test_refused_write_attention`                                                          |
| Wanted volume scanned online                                                    | `wk: test_scan_wanted_online` (decoder fixture)                                             |
| Owned volume checked offline                                                    | `wk: test_typed_isbn_owned_offline`                                                         |
| Price barcode (client)                                                          | `wk: test_price_barcode_hint`                                                               |
| Untracked volume                                                                | `wk: test_untracked_offers_add`                                                             |
| Wanted volume put in the cart from a scan (#268)                                | `wk: test_scan_wanted_online` (its last steps)                                              |
| Owned volume scanned (#268)                                                     | `wk: test_typed_isbn_owned_offline` (no cart button)                                        |
| Camera asked for once (#277)                                                    | `wk: test_camera_asked_once_per_launch`                                                     |
| ISBN field ready for the next ISBN (#279)                                       | `wk: test_untracked_offers_add` (its field steps)                                           |
| Title found                                                                     | `wk: test_title_search_found`                                                               |
| Wanted copy put in the cart from a title search (#268)                          | `wk: test_title_search_found` (its last steps)                                              |
| Pending copy put in the cart from a title search (D17)                          | `wk: test_title_search_found` (its offline steps)                                           |
| Nothing found (search)                                                          | `wk: test_title_search_offers_add`                                                          |
| Add saved offline, sent when back online                                        | `wk: test_add_offline_sent_online`                                                          |
| Add made online is sent at once                                                 | `wk: test_add_online_sent`                                                                  |
| Manual sync                                                                     | `wk: test_manual_sync`                                                                      |
| Outcome shown                                                                   | `wk: test_add_outcome_shown`                                                                |
| Scanned into the checkout                                                       | `wk: test_checkout_scan_adds_line`                                                          |
| Language toggle                                                                 | `wk: test_language_toggle`                                                                  |
| **catalog/purchases**                                                           |                                                                                             |
| Purchase with no amounts; Negative tax rejected                                 | `pg: purchase amounts optional`; `pg: negative tax rejected`                                |
| Two copies bought; A copy already bought                                        | `pg: record_purchase two copies`; `pg: record_purchase refuses bought copy`                 |
| Replayed after a lost response                                                  | `pg: record_purchase idempotent`                                                            |
| New store created with the purchase; Same new store twice reuses the row        | `pg: New store created with the purchase …`, `Same new store twice reuses the row …` (D16)  |
| Store given twice or not at all                                                 | `pg: new store: neither …`, `… both …` (D16)                                                |
| ISBN of a wanted volume / known volume / Unknown ISBN / Price barcode in a line | `pg: isbn line wanted`, `… new copy`, `… queues add`, `… 192 refused`                       |
| **catalog/volume-drafts**                                                       |                                                                                             |
| ISBN-only add; Empty add rejected; Price barcode rejected; Replayed add         | `pg: shop_add isbn only`, `… empty rejected`, `… 192 rejected`, `… op_id ignore-duplicates` |
| Unknown work added; Another volume of a known work                              | `py: test_adds_new_work`, `test_adds_known_work` (+ `pg: apply_add …`)                      |
| Already tracked                                                                 | `pg: apply_add already tracked`; `py: test_adds_known_isbn_no_request`                      |
| Nothing found; Ambiguous match; Title-only add                                  | `py: test_adds_not_found`, `test_adds_ambiguous`, `test_adds_title_only_no_request`         |
| Bought add processed                                                            | `pg: apply_add purchased with line`; `py: test_adds_bought`                                 |
| **platform/api-access**                                                         |                                                                                             |
| Owner records a purchase; Other roles cannot record a purchase                  | `pg: grants record_purchase`                                                                |
| Owner queues an add; Worker cannot queue an add                                 | `pg: grants shop_add`                                                                       |
| Worker settles an add; Worker cannot rewrite an add                             | `pg: grants keep_add`; `pg: worker cannot update shop_add`                                  |
| **platform/deployment**                                                         |                                                                                             |
| App served; Decoder type; App missing fails the smoke test                      | `py: tests/deploy/test_smoke.py::test_shop_*`                                               |
| Unlisted file; Vendored file changed                                            | `py: tests/app/test_shop_files.py::test_precache_matches`, `::test_vendor_pins`             |

## Owner decisions (Gate 2, 2026-12-13)

The owner approved this design with these answers:

1. **Live NDL fixtures: yes.** During implementation, about 3 read-only
   OpenSearch `isbn=` queries (a wanted volume, a one-shot, an unknown ISBN),
   sent through the NDL lock, become the processor's fixtures. This approval
   covers only those queries.
2. **No readable volume number, new 著作:** created as 巻次 `1`.
3. **Kept adds in the app:** listed with their reason. No 取り下げる button in
   the MVP; clean-up is in Studio.
4. **Preset labels:** 買いたい本 / 古本屋 / 即売会 (English: Want list / Used
   bookstore / Market).
