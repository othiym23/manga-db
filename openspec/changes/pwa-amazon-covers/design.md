# Design: pwa-amazon-covers

Change issue: #283. Gate 1 approved by the owner on 2026-12-20, every
recommendation accepted (`proposal.md`, "Owner's answers"). This is the Gate 2
design. It is small enough for the light path: `tasks.md` is written as the
plan, so the owner may approve Gates 2 and 3 together.

No request to Amazon was made for this design. Gate 1 allowed a few read-only
ones; the owner's own live check of 2026-12-20 (shop-adds-polish task 9.1)
answers what they were for, and the one question it leaves is listed under
"Checks left for implementation".

## What exists on main (2026-12-20)

- **The address, verified live by the owner on 2026-12-20** (comment at the top
  of `tests/deploy/test_shop_stack.py`, and
  `tests/deploy/make_cover_fixtures.py`):
  `https://images-na.ssl-images-amazon.com/images/P/<ISBN-10>.09.LZZZZZZZ.jpg`.
  4088725093 gave 200, `image/jpeg`, 61608 bytes, 299 × 475 px, no redirect. A
  book the host has no image for, and a made-up ISBN-10, gave 200, `image/gif`,
  43 bytes, 1 × 1. The fixtures `tests/deploy/fixtures/cover-299x475.jpg` and
  `cover-placeholder.gif` are generated stand-ins of those shapes (the
  repository is public, so no real cover is committed).
- **The add card's cover** (shop-adds-polish D13, `app/shop/adds.js`
  `coverNode`, about lines 280–305): `COVER_HOST`, the address above built from
  `isbn10()` (`app/shop/isbn.js`), an
  `<img loading="lazy" decoding="async" referrerpolicy="no-referrer">` in a
  fixed 52 × 74 box, set only while `navigator.onLine`, hidden on `error` or
  when `naturalWidth <= 1`.
- **Its requirement**, "An add's cover, when shown, is never stored": loaded
  only online, straight from the source, "neither precached nor kept by the
  service worker". `sw.js` ignores every cross-origin request.
- **Stored covers** (`app/shop/cache.js`, shopping-pwa D9): `imagesOf` lists
  each `shop_copy` row's cover and mark as `{bucket, path, mime}`; `cacheImages`
  downloads the ones not yet in IndexedDB's `images` store (4 lanes, an
  ArrayBuffer per key `"<bucket>/<path>"`), reports progress for the header line
  (#259/#266), and stops on `QuotaExceededError`; `pruneImages` drops keys no
  longer listed; `imageUrl` makes an object URL. `app.js` `saveImages` runs it
  after each refresh and redraws the list when anything was added. `lists.js`
  `addImage` shows a cover only when it is in the store.
- **The triage page** shows no images, has no service worker, and is served from
  `/triage/` on the same origin as the shop's `/shop/`
  (`deploy/tailscale/ serve.json`).

## Decisions

### D1. One helper, `app/shop/cover.js`, taken out of `adds.js`

The add card's code is the helper this change reuses; it is moved, not copied. A
new module `app/shop/cover.js` holds:

- `COVER_HOST` and `amazonCoverUrl(isbn)`: the address for a 978 ISBN, or null.
  It strips hyphens first (`shop_copy.isbn` and the triage rows may be
  hyphenated) and uses `isbn10()` from `isbn.js`, so a 979 ISBN and a missing
  ISBN give null and no request.
- `isPlaceholder(width, height)`: true when both are at or below 1, the
  placeholder's size (the spec's "both at or below the placeholder's size";
  `adds.js` tested only the width).
- `amazonImg(isbn)`: the `<img>` element `coverNode` builds today (lazy, async
  decoding, `referrerpolicy="no-referrer"`, hidden on `error` or a placeholder),
  or null when `amazonCoverUrl` is null. It does not check `navigator.onLine`:
  the add card keeps that check, the triage page is online only anyway.

`adds.js` `coverNode` keeps its box and its online check and calls `amazonImg`.
`cover.js` touches the DOM only inside `amazonImg`, so bun can import it for the
unit cases.

**The 会計 board's ISBN-only lines.** The planned scan follow-up adds a cover to
those lines (online only, like an add's, since such a line is an add bought at
checkout). It uses `amazonImg` too. Whichever lands second rebases onto the
other's `cover.js`; if the follow-up lands first, it makes `cover.js` as D1
says, and this change only extends it.

**Triage imports it across folders**, as `../shop/cover.js` (which imports
`./isbn.js`). Both folders are always deployed together (`deploy:stage-apps`
copies both; `deploy:sync` sends both), on one origin, and #356 plans to fold
the two apps into one. The cost is one test route (D8) and a coupling to note in
`deploy/README.md`. Rejected: a copy in `app/triage/` (the duplication the
helper exists to avoid), and a third shared folder (a new served path and a new
`serve.json` handler for two functions). Design call C2.

### D2. The address and "no image"

One address per ISBN, the one the owner checked:
`…/images/P/<ISBN-10>.09. LZZZZZZZ.jpg`, 299 × 475 for the checked book. That is
the "about 500 px on the long side" of answer 2, and it is the same URL the add
card loads, so the browser's HTTP cache serves both. Full size on tap shows the
same image (no second size, no second entry).

"No image" is the 1 × 1 placeholder (decoded size, never byte count or MIME
type, so a host change to a 1 × 1 PNG still counts as none), an HTTP error, or a
failed load. A request carries no Referer and no cookies (`credentials: "omit"`
where `fetch` is used; `referrerpolicy="no-referrer"` on an `<img>`).

### D3. Where saved images live: decided by one header check

The owner's 2026-12-20 check did not record the reply's CORS headers, and they
decide the design of the offline part. Implementation task 1.1 reads them (D10).

- **A (recommended, if the reply carries `Access-Control-Allow-Origin: *`).**
  The app downloads the image with
  `fetch(url, {mode: "cors", credentials: "omit", referrerPolicy: "no-referrer"})`,
  judges it with `createImageBitmap(blob)` and `isPlaceholder`, and keeps it in
  IndexedDB's `images` store under the key `"amazon/<ISBN-10>"`, exactly as a
  stored cover is kept. Everything D9 built applies unchanged: the lanes, the
  progress line, the quota stop, pruning, object URLs. No service worker change.
  The stack tests can run all of it (they block service workers but route the
  host).
- **B (fallback, if it carries no CORS header).** The reply is opaque, so its
  bytes and size can't be read. The page fetches it with `mode: "no-cors"` and
  puts it in a Cache API cache named `amazon-covers` (outside the `shop-`
  prefix, so `activate` never deletes it), then loads it into an `<img>` to read
  its size and deletes the entry if it is the placeholder. `sw.js` gains one
  read-only branch: a GET for a cover address is answered from `amazon-covers`
  when it is there, else from the network; it never writes. Costs: the opaque
  reply is counted against the quota at a padded size (WebKit's padding is
  unverified, so answer 5's measurement is real work here), and the offline path
  can't run in the stack tests (they block service workers, and Playwright can't
  route a WebKit service worker's requests), so only a bun test of `sw.js`'s
  branch and the owner's on-device check cover it.

The spec deltas fit both (D9): neither says CORS or no CORS any more. Rejected:
B as the only design (untestable offline path, unknown padding, for no gain when
A is available); a live `<img>` on list cards with no saving (answer 2 asked for
offline).

The rest of this design describes A. B changes only D4's download and keep steps
and `sw.js`; `tasks.md` group 3B lists it.

### D4. The image run (`cache.js`, `app.js`)

- **Which copies.** Every `shop_copy` row with no `cover_path` whose
  `amazonCoverUrl` is not null: listed copies only, as the stored covers are.
  Pending copies (`shop_pending_copy`) are left out (design call C1).
- **As entries of the same list.** `imagesOf` returns the stored covers and
  marks, sorted by key as now, then the Amazon entries
  `{bucket: "amazon", path: <ISBN-10>}`, sorted. `cacheImages` takes them in
  that order, so every stored cover and mark is asked for before any Amazon
  image ("after the stored covers and marks"), and a quota stop on an Amazon
  image leaves the stored ones saved. Nothing is ever evicted: the store only
  grows until `pruneImages`.
- **Download.** `download()` branches on `bucket === "amazon"`: the fetch of D3
  A, with the existing `timed()` timeout; a placeholder returns a "none" result;
  a network or CORS failure returns null, which is "not downloaded" (the
  existing 「…を保存」 partial line), retried at the next refresh.
- **"No image", asked again once a day** (answer 3). A placeholder is recorded
  in the `prefs` store under one key, `amazonNone`, as
  `{<ISBN-10>: <checked at>}`, and counted as saved (answer 4: done).
  `cacheImages` treats an Amazon entry as already saved when it is in `images`
  or was checked less than 24 hours ago; an older check is asked again. Kept in
  `prefs`, not as a marker in `images`, so the run never has to read the image
  store's values. The map is pruned with the images.
- **Pruning.** `pruneImages(keep)` already drops every key not kept; the Amazon
  keys are in `keep` while their copy is listed with no stored cover. When a
  stored 書影 arrives for a 体現形, its Amazon key leaves `keep`, so the
  stand-in is deleted at that refresh.
- **The progress line** counts the Amazon entries in N, unchanged in wording:
  「画像をすべて保存しました（N）」 means the device is ready to go offline.
- **The storage line** (`#storage`, 「保存領域 … 使用 N MB」) already shows the
  app's use, so the owner reads answer 5's measurement there before and after
  the first run. Under A the cost is the real bytes, about 60 KB an image.

### D5. Cards (`lists.js`, `shop.css`, `i18n.js`)

- `renderCard` asks for `coverOf(row) ?? amazonOf(row)`: a stored 書影 always
  wins, and no Amazon entry exists for a copy with one (D4), so no request is
  made for it.
- A card showing an Amazon image gets `data-cover-source="amazon"` and a small
  「Amazon」 tag (one label, `amazonTag`, the same in both languages) under the
  cover. It is text, styled as a muted caption, not a badge (the "statuses are
  labels" rule of shop-adds-polish).
- The image comes from the device only, as stored covers do: a card drawn before
  the first run has none, and the run's redraw (`added > 0`) adds it. Scan and
  search results use `renderCard`, so they show it too.
- Tapping shows it full size through the existing `#full` dialog.

### D6. "Never stored" reconciled

The add card's requirement and this change's offline requirement do not
conflict, but the add card's wording would read as if they did, so this change
modifies it (spec delta). What each covers:

- **"Stored" there means kept on the device by the app,** not "in the
  catalogue": it names the precache and the service worker. It was written for
  adds, whose ISBN may be wrong or not yet a volume, and which have no list to
  prune them by.
- **This change saves Amazon images for listed copies only,** a set the owner
  chose at Gate 1 (answer 2) and that pruning keeps bounded.
- **Neither ever writes to the catalogue:** no 書影 row, nothing in the
  `cover_image` bucket. Importing covers is #74's later step. Both requirements
  now say so.

The modified requirement says an add's image is not saved on the add's account,
and that an image saved for a listed copy with the same ISBN may answer the
add's request (only possible under D3 B, where the service worker answers the
URL; under A the add card's `<img>` goes to the network or the HTTP cache). A
new scenario pins that an add whose ISBN no listed copy has leaves nothing on
the device.

### D7. Triage (`app/triage/`)

- Each candidate card gets the same fixed 52 × 74 box as an add card, with
  `amazonImg(row.isbn)` in it, for a 978 ISBN only; no box for a 979 ISBN or
  none, so those cards are unchanged. The box has no border or fill, so an empty
  one is no placeholder; the card's height does not jump when the image arrives.
- The 「Amazon」 tag under the image, a label in `LABELS` for both languages.
- Online only and nothing saved: no service worker, no `fetch`.
- Tapping the image does nothing (the page has no full-size view; not asked
  for).

#189 ("show the volume's cover image when one exists", meaning a stored one) is
left open: this change shows Amazon's stand-in, not a stored 書影, which
`discovery_candidates` doesn't carry. The PR says "see #189".

### D8. Tests (each carries its weight)

- **bun, `tests/app/test_shop_isbn.py`:** its one bun process gains `cover.js`
  cases (each case names its module): `amazonCoverUrl` for a hyphenated 978
  ISBN, an `X` check digit, a 979 ISBN and null; `isPlaceholder` for 1 × 1, 1 ×
  2 and 299 × 475.
- **bun, `tests/app/test_shop_cache.py`:** two cases in its existing stub world:
  the order (stored covers and marks before Amazon entries) with a quota refusal
  on the first Amazon image (the stored ones saved, `full` true); and a
  placeholder recorded in `amazonNone`, counted as saved, not asked again within
  24 h and asked again after. `fetch` and `createImageBitmap` are stubbed.
- **WebKit stack, `tests/deploy/test_shop_stack.py`, two tests.** Each context
  already answers the host with the placeholder; these route their own page (the
  fixture JPEG for one ISBN-10, the placeholder for the rest) and record every
  request to the host.
  1. `test_amazon_cover_on_cards`: a listed copy with no 書影 and a 978 ISBN
     shows the fixture with the tag; a placeholder copy shows no image and no
     box; the copy with a stored 書影 (the world's `a1`) and a 979 copy make no
     request; no request carries a Referer; the image line's N counts the Amazon
     entries and ends 「画像をすべて保存しました」; the full-size view opens.
  2. `test_amazon_cover_offline`: after test 1's run, offline with a reload, the
     card shows the image and the host gets no request; a second refresh the
     same day asks nothing for the placeholder ISBN; the copy taken off the list
     (status to `shelved`) loses its `amazon/` key; the add of D6's new scenario
     leaves no key.
- **WebKit stack, `tests/deploy/test_stack.py`, one triage test:** the triage
  context also serves `/shop/cover.js` and `/shop/isbn.js` from `app/shop/`, and
  answers the host; three candidates (fixture, placeholder, 979) show an image
  with the tag, an empty box, and no box with no request.
- **Under D3 B only:** a bun test of `sw.js`'s new branch (in the style of
  `tests/app/test_shop_sw.py`): a cover URL is answered from `amazon-covers`,
  not written; another cross-origin URL still passes through; `activate` leaves
  `amazon-covers`.
- Not tested: Amazon itself (never reached by a test), and the on-device views
  (the owner's check, D9).

### D9. Deploy

Shop and triage files only: no migration, no worker change.
`mise run shop:version` after the files change (VERSION and, for `cover.js`,
PRECACHE). `deploy/README.md` gets a short step (step 24, the next after main's
step 23): Mac `mise run deploy:sync`; then, on the phone and the iPad, once the
shop has updated: the storage line's MB before and after the first image run
(answer 5); a listed volume with no stored cover shows Amazon's image
with 「Amazon」; in airplane mode it still shows; the triage page shows covers
on its candidates. If the first run costs more than about 100 MB, the owner says
so and a cap is proposed (answer 5).

`docs/domain/source-access.md` gets a row for the image host: the address, the
2026-12-20 replies, and the CORS answer from task 1.1.

## Spec deltas edited by this design

- `client/shopping-pwa`, ADDED "A stand-in cover from Amazon" and
  `client/triage-page`, ADDED "Candidates show Amazon's cover": "as an image
  without CORS" becomes "sending no Referer". Gate 1's text assumed B; D3 makes
  the CORS mode an implementation finding, and the Referer is what the hot-link
  risk is about. (Design call C3.)
- `client/shopping-pwa`, ADDED "Amazon images are kept for offline use": a
  closing sentence that saved images stay on the device and never reach the
  catalogue.
- `client/shopping-pwa`, MODIFIED "An add's cover, when shown, is never stored"
  (D6): main's text as of 2026-12-20, scoped to the add's account, the
  listed-copy exception, the catalogue sentence, and one new scenario.
- The MODIFIED "Cards show every value in full" carries main's text as of
  2026-12-20 with the Gate 1 edits; checked against main after the rebase.

## Open findings on files this change touches

Searched 2026-12-20 (`gh issue list --state open`, by file name and topic) for
`adds.js`, `cache.js`, `lists.js`, `app.js`, `sw.js`, `triage.js`: none names
them. #189 is related and stays open (D7). #356 (one app for shop and triage)
would remove D1's cross-folder import; nothing here blocks it.

Re-run 2026-12-20 for task 1.2 (`gh issue list --state open`, matching file
names, `cover`, `Amazon`): one new finding. **#362**, flaky
`test_kept_adds_ask_for_owner`: the add card's cover box `bounding_box()` read
as None after a redraw. This change moves `coverNode`'s image into `cover.js`
without changing the box, and task 2.2 keeps that test passing unchanged; the
flake is not fixed here. #74 (cover-image source) and #284 (printed-ISBN
reading) are related, not conflicting.

## Ordering with the changes in flight

- **PR #355 (receipt-details, `receipt-tax-calc`)** touches `app.js`, `i18n.js`,
  `index.html`, `shop.css`, `sw.js` and `test_shop_stack.py`. It is ahead on the
  board; this change rebases onto it once merged. Conflicts are textual (new
  i18n keys, CSS, VERSION); VERSION is regenerated with `mise run shop:version`,
  never merged by hand.
- **The scan follow-up (covers on the 会計 board's ISBN-only lines):** shares
  `cover.js` (D1). Either order works; the second rebases.
- **#316 (purchase-transaction-number)** and **#354 (shop-purchase-list):**
  `cart.js`, `index.html`, `app.js`, migrations. No shared logic; textual
  conflicts at most, and the same VERSION rule.
- **#297 (shop-magazines):** `isbn.js`, `scan.js`, `cache.js`
  (`SNAPSHOT_SOURCES`). This change adds nothing to `isbn.js` and touches only
  the images half of `cache.js`. No order needed.
- **#284 (shop-read-printed-isbn, this workspace):** `isbn.js` and
  `test_shop_isbn.py` (both add cases). Independent; whichever merges second
  rebases.

Recommended order: after #355 merges, before #284 (this one is smaller and needs
no on-device decision before code).

## Checks left for implementation

1. **The CORS header (decides D3).** One read-only request for the checked cover
   and one for the placeholder, with an `Origin` header, reading only the
   headers. The owner runs it, or Claude with the owner's OK given in that
   session (CLAUDE.md: no Amazon request from Claude otherwise). One line:
   `curl -sS -o /dev/null -D - -H 'Origin: https://shop.invalid' https://images-na.ssl-images-amazon.com/images/P/4088725093.09.LZZZZZZZ.jpg`
   and the same for `4825101210`. Look for `access-control-allow-origin` and
   `vary`. Recorded in `docs/domain/source-access.md` and the fixtures' comment,
   and the stack routes then answer with the same header. **Result (measured
   2026-12-20 with the owner's OK, `Origin: https://shop.invalid`):** 4088725093
   gave `HTTP/2 200`, `image/jpeg`, 61608 bytes,
   `cache-control: max-age=86400,public`, `access-control-allow-origin: *`, no
   `vary`; 4825101210 (the placeholder) gave `HTTP/2 200`, `image/gif`, 43
   bytes, `cache-control: max-age=300,public`, `access-control-allow-origin: *`,
   no `vary`. Both carry the header: D3 A applies, B is not taken. The missing
   `vary` means a cache could replay one origin's reply to another, which is
   harmless with `*`. The stack routes now send the header.
2. **On the device (owner, after deploy):** the storage line before and after
   the first run (answer 5); images offline in airplane mode; under B, that
   WebKit shows an opaque reply from the service worker's cache in an `<img>`.

## Risks

- **The host changes or blocks** (address, Referer rules, rate limits on a few
  hundred prefetches): each degrades to "no image" or "not downloaded", never a
  broken card; the next refresh retries. Four lanes, as for stored covers.
- **CORS present on some replies and not others** (a CDN variant without
  `Vary: Origin`): under A such a reply fails as "not downloaded" and is retried
  next refresh. If task 1.1 shows `vary` lacking, the stack test still pins the
  happy path, and the owner's device check is the real proof.
- **Terms** (proposal, "Terms risk"): accepted by the owner. No link back, no
  republishing, tailnet only.
- **The cross-folder import** (D1) breaks triage if `/shop/` were ever deployed
  without `/triage/` or the reverse; `deploy:sync` sends both, and the triage
  stack test serves both.
- **Under B:** quota padding unknown on WebKit, and the offline path proven only
  on the device.

## Size

By the real work, under D3 A: `cover.js` and the `adds.js` change, 30 minutes;
the Amazon entries, `amazonNone` and order in `cache.js`, 1 hour; cards, tag,
CSS and i18n, 30 minutes; triage, 30 minutes; the bun cases, 30 minutes; the two
shop stack tests, 1.25 hours; the triage test, 30 minutes; the README step and
the source-access row, 15 minutes. About 5 hours. Under B, add about 2.5 hours
(the page's Cache API steps, the `sw.js` branch and its bun test), and the
offline proof moves to the device.

## Scenario → test plan

| Scenario (delta)                              | Test                                                                                                                                                                                                                 |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| shopping-pwa: ISBN whole on a narrow screen   | `test_isbn_not_truncated_320px` (unchanged; runs with the new tag)                                                                                                                                                   |
| shopping-pwa: Cover and mark                  | `test_cover_and_mark` (unchanged)                                                                                                                                                                                    |
| shopping-pwa: No cover                        | `test_no_cover_no_placeholder` (unchanged; the context's placeholder)                                                                                                                                                |
| shopping-pwa: No cover offline (add)          | `test_kept_adds_ask_for_owner` (unchanged)                                                                                                                                                                           |
| shopping-pwa: A placeholder is no cover (add) | `test_kept_adds_ask_for_owner` (unchanged)                                                                                                                                                                           |
| shopping-pwa: An add's cover is not saved     | `test_amazon_cover_offline`                                                                                                                                                                                          |
| shopping-pwa: Amazon image shown              | `test_amazon_cover_on_cards`                                                                                                                                                                                         |
| shopping-pwa: Placeholder counts as none      | `test_amazon_cover_on_cards`; bun `isPlaceholder` (`test_isbn_js`)                                                                                                                                                   |
| shopping-pwa: A stored cover wins             | `test_amazon_cover_on_cards` (no request for `a1`)                                                                                                                                                                   |
| shopping-pwa: No ISBN-10, no request          | `test_amazon_cover_on_cards` (979 copy); bun `amazonCoverUrl` (`test_isbn_js`)                                                                                                                                       |
| shopping-pwa: Amazon image offline            | `test_amazon_cover_offline`                                                                                                                                                                                          |
| shopping-pwa: Survives an app update          | A (built): no automated test; the images are in IndexedDB, which no app update clears, so the owner's device check after deploy (README step 24, item 4) is the evidence; B (not taken): bun `sw.js` `activate` test |
| shopping-pwa: Stored covers first             | bun `test_amazon_entries_follow_stored_and_a_quota_stop_keeps_them` (`test_shop_cache.py`)                                                                                                                           |
| shopping-pwa: Pruned when no longer listed    | `test_amazon_cover_offline`                                                                                                                                                                                          |
| shopping-pwa: No image, asked again later     | `test_amazon_cover_offline`; bun `test_amazon_none_is_recorded_counted_and_asked_after_a_day`                                                                                                                        |
| triage-page: Candidate with an Amazon image   | `test_triage_amazon_cover` (`test_stack.py`)                                                                                                                                                                         |
| triage-page: Candidate with the placeholder   | `test_triage_amazon_cover` (`test_stack.py`)                                                                                                                                                                         |
| triage-page: Candidate with a 979 ISBN        | `test_triage_amazon_cover` (`test_stack.py`)                                                                                                                                                                         |

## Design calls for Gate 2

- **C1. Pending copies.** The owner's words named "pending or newly-released
  volumes". A pending copy (`shop_pending_copy`) appears only in scan and search
  results, when the book is in hand, and it isn't on a shelf list; stored covers
  aren't saved for pending copies either. _Recommendation:_ listed copies only,
  as the spec says; triage covers pending candidates online. Saying yes adds
  them to D4's list and "or pending" to the spec (about 15 minutes, and more
  images to save).
- **C2. Triage imports `../shop/cover.js`** (D1). _Recommendation:_ yes, rather
  than a copy in `app/triage/`.
- **C3. "Without CORS" becomes "sending no Referer"** in both ADDED
  requirements, and D3's A or B follows task 1.1's header check without another
  gate. _Recommendation:_ yes; A if the header is there, B if not, and the owner
  is told which in the PR.
- **C4. The modified add-cover requirement** (D6): approve the new wording and
  scenario. _Recommendation:_ yes.
- **C5. Light path.** _Recommendation:_ approve Gates 2 and 3 together, with
  `tasks.md` as the plan.

## Later notes

- 2026-12-20: the caption is a small Amazon mark (owner's file, staged like the
  app icons; placeholder in the repository). It replaces the 「Amazon」 text
  under the image on shop and triage cards; `alt` and `title` stay "Amazon".
