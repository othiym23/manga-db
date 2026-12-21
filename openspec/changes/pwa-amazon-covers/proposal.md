# Proposal: pwa-amazon-covers

Change issue: #283. Cover-source research: #74 (its 2026-12-18 comment).

**Gate 1: approved by the owner on 2026-12-20,** every recommendation accepted
(see "Owner's answers" at the end). The design is `design.md` (Gate 2).

**Since this was written:** `shopping-pwa` (#83) archived on 2026-12-18, so
`client/shopping-pwa` is in `openspec/specs/`, and the MODIFIED block below
carries its text. `shop-adds-polish` archived on 2026-12-20: its group 9 already
shows Amazon's image by ISBN-10 on an add's card (`app/shop/adds.js`,
requirement "An add's cover, when shown, is never stored"), and the owner
checked the address live that day. `design.md` builds on both.

## Why

Volumes that discovery or the shop's adds bring in have no 書影, and neither do
newly released or pending volumes, so their cards on the shop and triage pages
have an empty place where the cover goes. The owner asked on 2026-12-18:

> For images on pending or newly-released volumes, can we just do a lookup from
> the PWA at whether the amazon.co.jp page for the corresponding ISBN has a
> volume image, until we can import the image into the database's storage later?

#74 found no free cover source with these publishers' covers: openBD has almost
none, 版元ドットコム covers only consenting publishers, 楽天ブックス's API terms
forbid a private app and registration is reportedly suspended, and Amazon's
Creators API needs an Associates account with sales. The owner's existing covers
are Amazon images saved by hand from Airtable. A cover on the card is what the
owner matches against the shelf in a shop, so this is wanted before the Japan
trip (~2026-12-25).

## How covers work today

- **Stored covers:** a 体現形's 書影 rows name an object in the Storage bucket
  `cover_image` by `image_path`. `shop_copy.cover_path` is the main 書影's path,
  or NULL when there is none (`manga.sql`, view `shop_copy`).
- **The shop app** (`app/shop/cache.js`, design D9 of `shopping-pwa`):
  - `cacheImages` downloads each listed copy's cover and mark through Storage
    with the `aal2` session, as imgproxy's 600 px rendition, and keeps the bytes
    (an ArrayBuffer) in IndexedDB's `images` store, keyed `"<bucket>/<path>"`.
  - #259/#266 show the progress while saving (「画像を保存中 120 / 840」), when
    done (「画像をすべて保存しました」), and when storage runs out
    (「容量不足…」).
  - `pruneImages` drops images no listed copy names.
  - `lists.js` shows a cover only when it is cached, through an object URL. A
    card without one leaves its place empty (spec delta, "Cards show every value
    in full").
- **The service worker** (`app/shop/sw.js`) answers only the app's own files
  under `/shop/`, cache-first, from a cache named `shop-<VERSION>`. Its
  `activate` handler deletes every other cache whose name starts with `shop-`.
  Every other request, cross-origin included, passes straight to the network.
- **The triage page** (`app/triage/`) shows no images at all, and has no service
  worker, so it works online only. `discovery_candidates` gives each candidate's
  ISBN.

## What Changes

- **A stand-in cover from Amazon.** A card whose 体現形 has no stored 書影 and
  whose ISBN begins `978` shows Amazon's cover image for that ISBN, when Amazon
  has one:
  - The image is loaded as a plain `<img>` from Amazon's image address keyed by
    the ISBN-10 (for a book, Amazon's ASIN is its ISBN-10). An `<img>` needs no
    CORS; fetching the amazon.co.jp product page from the app would be blocked
    by CORS, and is not done.
  - The ISBN-10 is computed from the ISBN-13 on the device. A `979` ISBN has no
    ISBN-10, so it gets no image. So does a volume with no ISBN (most 同人誌).
  - **"No image" is decided by size:** Amazon answers a missing image with a
    tiny placeholder (reported 1×1), so an image whose `naturalWidth` and
    `naturalHeight` are at or below a small threshold counts as none, and the
    card's place stays empty. Pixel data is never read, so the image being
    cross-origin (tainted) doesn't matter.
  - A stored 書影 always wins: no Amazon request is made for a 体現形 that has
    one.
  - A card showing an Amazon image marks it as Amazon's (a
    small 「Amazon」 tag), so the owner can tell a stand-in from a stored cover.
- **Offline in the shop app.** The service worker keeps each Amazon image it
  fetches in its own cache, so the card shows it offline:
  - The reply is opaque (no CORS), so its bytes can't be read into IndexedDB's
    `images` store as the stored covers are. The Cache API can hold an opaque
    reply, and an `<img>` can show it.
  - The cache's name is outside the `shop-` prefix, so a new app version doesn't
    delete it.
  - After each refresh, the app asks for the Amazon image of every listed copy
    that has no stored 書影 and has an ISBN-10, after the stored covers, so the
    images are on the device before the owner goes offline. A placeholder reply
    is not kept, and the ISBN is remembered as "no image" (to be asked again
    later: open question 3).
  - Images of copies no longer listed are pruned, as stored covers are.
  - The #266 progress line counts them (open question 4).
- **Cache size.** Browsers count an opaque reply in the Cache API at a padded
  size, not its real size, against the origin's quota, which IndexedDB's stored
  covers share. Chrome is known to pad heavily (several MB per reply); WebKit's
  padding is unverified. So:
  - stored covers are saved first, and Amazon images never evict them;
  - a quota refusal while saving Amazon images stops that run and is reported
    like the existing 「容量不足」 line;
  - design measures the real cost on the owner's iPhone and iPad
    (`navigator.storage.estimate()` before and after) and may cap the count.
- **Triage page.** Each candidate card shows the Amazon image the same way, with
  the same "no image" rule. Triage is online only; nothing is cached.
- **The address is a hypothesis.** The image address keyed by ISBN-10, and the
  placeholder's size, come from the issue and common knowledge, not from a live
  reply. As `~/.claude/rules/live-api-shapes.md` requires, design confirms both
  against a few real replies (an ISBN known to have a cover, one known not to),
  read-only and **only with the owner's OK in that session**, and records them
  as test fixtures. No request to Amazon was made while writing this proposal.
  Until confirmed, nothing that depends on it ships. Automated tests never reach
  Amazon: they serve the address from a route stub.

### Terms risk

Amazon's images are licensed for display through the Associates programme
(product links, attribution, and, for the Creators API, qualifying sales). This
change uses them outside it: no Associates account, no link back, cached on the
device. The mitigations are that the app is private (tailnet only, one user at
`aal2`), that it republishes nothing, and that the owner asked for it explicitly
(2026-12-18). The risk is the owner's to accept, and it is not zero: Amazon
could change the address, block hot-linked requests by Referer, or rate-limit
the prefetch. Each of those degrades to "no image", never to a broken card. If
this app is ever demoed to employers (CLAUDE.md goal 4), the Amazon images
should be off for the demo (open question 6).

This is a **stop-gap until covers are imported into Storage.** Importing chosen
covers into the `cover_image` bucket (#74's "where covers are stored") is a
later step and out of scope here. Once a 体現形 has a stored 書影, its card
stops asking Amazon.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: cards without a stored 書影 show Amazon's image, cached
  for offline use. It modifies "Cards show every value in full" and adds two
  requirements. Design (Gate 2) also modifies "An add's cover, when shown, is
  never stored", to say which images that requirement covers (`design.md` D6).
  Each MODIFIED block carries the main spec's text as of 2026-12-20, and is
  re-copied from main before archive if another change edits it first.
- `client/triage-page`: candidate cards show Amazon's image.

## Impact

- **App code only:** `app/shop/` (a cover helper for the ISBN-10 and the size
  rule, `lists.js`, `cache.js` or a new module for the prefetch, `sw.js` for the
  cross-origin cache, `app.js` for the progress line, i18n strings),
  `app/triage/triage.js` and its CSS. A new `sw.js` precache entry if a module
  is added (`mise run shop:version`).
- **No schema change, no deploy change, no server-side fetching.** Nothing runs
  on euterpe.
- **Tests:** a bun unit test for ISBN-13 → ISBN-10 and the size rule (as
  `tests/app/test_shop_isbn.py` runs `isbn.js`); Playwright WebKit stack tests
  with `page.route()` serving a real cover fixture and the placeholder fixture
  from the Amazon host, including offline.
- **Owner, on device:** a check that the images show in the installed app on the
  iPhone and iPad, and the storage estimate before and after.

## Relies on / affects

- **ADR-003:** §2 (`aal2`), §3 (the client).
- **`shopping-pwa` design D9** (service worker, IndexedDB, images) and #259/#266
  (progress line).
- **Specs:** `client/triage-page`; `client/shopping-pwa`.
- **Docs:** `docs/domain/glossary.md` (書影); `docs/domain/source-access.md`
  gets a row for the Amazon image host once design has checked it.
- **Issues:** #283, #74, #83, #259, #266.
- No new Japanese schema identifier.

## Non-goals

- Importing covers into Storage, or choosing which Amazon image to keep: a later
  step (#74).
- Fetching Amazon product pages, prices, titles or any data but the image.
- The Associates programme or the Creators API.
- `979` ISBNs, 同人誌 and other volumes with no ISBN-10.
- Caching on the triage page, or making it work offline.
- Any server-side or worker-side fetching of covers.
- Showing an Amazon image when a stored 書影 exists.

## Size

By the real work: the ISBN-10 helper and size rule (~40 lines), card wiring in
both apps (~60), the service worker's second cache and prune (~50), the prefetch
and progress line (~60), and tests. About half a day, plus the design-time live
check, which needs the owner's OK.

## Open questions for the owner (Gate 1)

1. **May design make the live check?** A handful of read-only image requests to
   Amazon (one ISBN with a cover, one without, one 新刊 not yet out) to confirm
   the address and the placeholder's size, kept as fixtures. _Recommendation:_
   yes; nothing ships without it.
2. **Image size.** One size for the card and the full-size view (like D9's 600
   px), or a small one for the card and a large one on tap (which would need two
   cached entries per volume and the network on tap)? _Recommendation:_ one
   size, about 500 px on the long side, cached.
3. **When to ask again after "no image".** A pending volume gets its image near
   release. _Recommendation:_ ask again at most once a day, at the next refresh,
   for copies still listed; never more often.
4. **The progress line.** Count Amazon images in the #266 line (an ISBN found to
   have no image counts as done), or keep them silent? _Recommendation:_ count
   them in the same line, so 「画像をすべて保存しました」 means the device is
   ready to go offline.
5. **A cap.** If WebKit pads opaque replies heavily, the prefetch could fill the
   quota. _Recommendation:_ no cap in the proposal; design measures the padding
   on the device, and proposes a cap only if a few hundred images cost more than
   about 100 MB.
6. **The 「Amazon」 tag and demos.** Keep the tag on stand-in images, and add a
   setting that turns Amazon images off (for a demo)? _Recommendation:_ the tag
   yes (it is in the spec delta). The setting is cheap; if the owner wants it, a
   requirement is added to the delta before Gate 1 closes.
7. **Triage.** Is triage in scope before the trip, or shop only?
   _Recommendation:_ include it; it is a few lines and online only, and helps
   decide want/queued at a glance.

## Owner's answers (Gate 1, 2026-12-20): all recommendations accepted

1. **Live check:** allowed at design. Design made no request: the owner's live
   check of 2026-12-20 (shop-adds-polish task 9.1) stands in for it, and the one
   check still open is listed in `design.md` for implementation.
2. **Image size:** one size, about 500 px on the long side, saved on the device.
3. **After "no image":** asked again at most once a day, at the next refresh,
   for copies still listed.
4. **Progress line:** Amazon images count in the #266 line; an ISBN with no
   image counts as done.
5. **Cap:** none; the cost is measured on the device, and a cap is proposed only
   if a few hundred images cost more than about 100 MB.
6. **Tag and demos:** the 「Amazon」 tag stays; no setting to turn the images
   off (the owner did not ask for one).
7. **Triage:** in scope before the trip.
