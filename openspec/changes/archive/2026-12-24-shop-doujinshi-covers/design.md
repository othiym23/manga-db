# Design: shop-doujinshi-covers

Light path: this is the design, with no `plan.md`. The spec delta is the
authority. Code was read at main 3ec6d275; line numbers are from there.

## Context

- **Where 同人誌 rows come from.** The snapshot reads `同人誌_一覧`,
  `doujinshi_purchase_list` and `サークル` whole (app/shop/cache.js:71-80).
  Neither view has a cover column (manga.sql:2525-2573, 9033-9050). The covers
  are rows of the table `同人誌_書影` (`同人誌_id`, `image_path`, `image_mime`,
  `is_main`; manga.sql:12541-12551), with at most one main cover per 同人誌
  (`同人誌_書影_one_main_idx`, manga.sql:15375).
- **The table is readable as is.** `authenticated` has SELECT on every table in
  `public` (migration 20261206001400_api_access.sql:74). The table was created
  before that grant (renamed in 20261206001100_apply_naming_rule.sql:79), no
  later migration revokes it, and it has no row-level security. PostgREST's
  pre-request check adds aal2 (api_access.sql, `require_second_factor`).
- **The bucket is readable as is.** `doujinshi_cover_image` is private, and its
  one policy lets an aal2 session do anything in the three buckets
  (supabase/storage/setup.sql:20-34). The shop never uses signed URLs: it
  downloads with the session and keeps the bytes in IndexedDB `images`, because
  signed URLs would expire offline (cache.js:173-179, 277-286).
- **Images today.**
  - `coverOf`, `markOf` and `amazonOf` choose a book row's images
    (cache.js:211-227).
  - `addImage` draws one from the cache only (lists.js:383-412).
  - `imageSrc` draws one from the cache, else downloads it online without
    storing it (cache.js:389-413). The scan's owned result uses it
    (scan.js:733-744).
  - `coverNode` draws an add's Amazon image, online only, in a fixed box
    (adds.js:678-693).
  - The list pass saves the list copies' images, then prunes everything that
    `keepKeys` doesn't name (app.js:1449-1463; cache.js:259-262). Any 同人誌
    cover saved without being added to `keepKeys` would be deleted at once.
- **The waiting photo.** An entered cover waits in the `photos` store under the
  key that its queued `doujinshi_cover` write names (idb.js:12; entry-form.js:
  563-578). The entry's local ids are on the entry's `meta.ids`
  (entry-form.js:501-511, 562).
- **The rating.** `isAdult(name, ratings)` reads the 成人指定's `jpro_code`
  (entry.js:238-243). The loader defaults an empty rating to 成人向け（性）,
  marked unchecked (scripts/load/config.py:143-149), so an unchecked cover is
  already blurred, and no separate rule is needed.

## Decisions

### D1. Cover paths come from a new snapshot source, with no migration

Add
`{ name: "同人誌_書影", select: "同人誌_id, image_path, image_mime", order: "同人誌_id", filter: (q) => q.eq("is_main", true) }`
to `SNAPSHOT_SOURCES`, as `統制語` is filtered (cache.js:22-27). A helper maps
`同人誌_id` to `{bucket: "doujinshi_cover_image", path, mime}`. Rows from
`同人誌_一覧`, `doujinshi_purchase_list` and the online `circle_or_title_lookup`
all carry `同人誌_id`, so one map serves every view.

_Rejected:_

- **A `cover_path` column on `同人誌_一覧` and `doujinshi_purchase_list`.** It
  needs a migration, which means `deploy:migrate` and the owner's root steps,
  and so not the light path. It also gives two views to keep in step, for what
  one table read gives.
- **Signed URLs.** They expire, so they can't be used offline (cache.js:178).
  The session download already works for this bucket.
- **An RPC.** Nothing in this read needs logic on the server.

### D2. One helper for a row's cover, mark and blur

lists.js gets `rowImages(kind, row, context)`, which returns
`{cover, mark, adult, doujinshiId}`:

| kind        | cover                                               | mark          |
| ----------- | --------------------------------------------------- | ------------- |
| `copy`      | `coverOf(row) ?? amazonOf(row)` (as now)            | `markOf(row)` |
| `owned`     | `coverOf(holding) ?? amazonOf(holding)`             | `markOf`      |
| `doujinshi` | the waiting photo (D4), else the main cover from D1 | none          |
| `add`       | none: the row draws `coverNode(isbn)` instead (D7)  | none          |

- **Drawing.** `addImage` gains `{network}`, which draws through `imageSrc`, and
  `{adult, doujinshiId}`, which wrap the image in the blur control (D5).
  `renderCard`, `renderDoujinshiCard`, the board's `lineImages` and the 検索
  and circle rows all draw through it.
- **The source per view.** List cards and board lines keep drawing from the
  cache, since every image they show is saved at sync. The 検索 and circle rows
  use `network: true`, since an owned book's cover is saved only after
  「表紙を保存」.

_Rejected:_ drawing code in each view (the issues ask for one helper), and
putting DOM code in cache.js.

### D3. Every 同人誌 main cover is saved at sync (owner question 1, a)

- **What is saved.** `saveImages` adds the D1 covers to the list's images
  (app.js:1449-1451). They are stored images, not Amazon's, so they are saved
  before any Amazon image (cache.js:369-372), and they join the image line's
  count.
- **What is kept.** `keepKeys` takes them too, so a prune keeps them.
- **The size.** There are about 47 loaded covers plus those entered since. A
  book cover's 600 px rendition averages about 70 KB (cache.js:207-209).
  A 同人誌
  photo is larger before the transform (1600 px, doujinshi-entry D19), but the
  transform brings it to 600 px. So the whole set is a few MB. This is an
  estimate: the task in 2.1 measures one in the stack.

_Rejected:_ (b), saving only wanted ones, which adds a second opt-in path for
very little space; and (c), online only, which fails exactly where covers
matter, in a hall with no signal.

### D4. A waiting photo stands in for the cover until it is uploaded

- **The map.** The helper builds `同人誌_id → photo_key` from the outbox's
  `doujinshi_cover` writes:
  - **while the entry is queued,** from the entry's `meta.ids.同人誌_id` (the
    local, negative id that the card's row carries);
  - **once the entry is recorded,** from `meta.同人誌_id` on the cover's own
    write.
- **Learning the server id.** `replayCover` already reads the server id first
  (sync.js:633-645). When the upload or attach that follows fails, the pass puts
  the write back with `requeue(entry, fields)` (sync.js:861-869, called at
  :985). The id is added to those fields as `meta: {...entry.meta, 同人誌_id}`.
- **Drawing it.** The photo's bytes are drawn through an object URL, kept per
  key for the page's life as `imageUrl` keeps its own (cache.js:376-387). It is
  revoked when the photo leaves the device.
- **Precedence.** The waiting photo comes before a stored cover. Once the upload
  succeeds, `settle` deletes the photo (sync.js:847), and the next sync brings
  the stored cover. Until that cover is saved, `imageSrc` shows it online.

_Rejected:_ showing nothing once the entry is recorded. Uploads are slow enough
to have their own 60 s timeout (sync.js:554-557), so at a crowded venue the
upload could be the step that keeps failing. Matching the server's row by its
title was also rejected, since two 同人誌 can share a title.

### D5. The blur (owner question 2, a)

- **When.** The cover is blurred when `isAdult(row["成人指定"], ratings)` is
  true, with `ratings` the snapshot's `成人指定` rows. `doujinshi_purchase_list`
  and `同人誌_一覧` both carry `成人指定`.
- **The control.** A blurred cover is wrapped in
  `<button class="cover-blur" aria-pressed="false">`, labelled 「表紙を表示」
  (new key `showCover`, "Show cover"; #423). The image is blurred by CSS scaled
  to the thumbnail: `filter: blur(6px)` at 52 px, with the box clipping the
  edges. The form's 24 px blur (shop.css:2801-2803) would leave only a grey
  smear at 52 px.
- **Revealing.** A tap adds the `同人誌_id` to a module-level `revealed` set
  (memory only, never stored) and redraws that 同人誌's covers clear, with
  `aria-pressed="true"`. Later draws read the set, so a redraw after a sync
  keeps them clear. The page's next load, when the app is reopened, starts with
  an empty set.
- **Full size.** The full-size handler (app.js:1386-1392) skips a blurred cover,
  and its selector widens from `article.card img` to the 検索, circle and board
  covers. So a tap on a clear cover opens it full size.
- **No spec overlap.** This requirement is separate from the form's, which the
  active change doujinshi-photo-fixes modifies.

_Rejected:_

- The form's toggle (question 2, b): it leaves no way to see an adult cover full
  size.
- A stored reveal: a cover left clear at the venue would still be clear the next
  time the app opens.
- Blurring every unchecked rating as well: the loader already gives such a
  rating 成人向け（性）.

### D6. Layout

- **Cards and board lines.** The market card prepends its cover to the
  `article`, as `renderCard` does (lists.js:481-483). The board lines already
  have a cover position (cart.js:891-909).
- **The 検索 and circle rows** become a flex row: the cover at 52 px on the
  left, the text, and the mark on the right. The rules are shared with
  `.card img` and `.card img.mark` (shop.css:654-683), and the rows keep their
  box (shop.css:1828-1837).
- **No placeholder,** except on an add row: there `coverNode`'s fixed box keeps
  the row's height the same whether or not the image loads, as the adds list
  does (shop-adds-polish D13).

### D7. The owned and add matches

- **The owned match** keeps its `isbn_holding` row (search.js:73-85 drops it
  today). `isbn_holding` has `isbn`, `cover_path`, `mark_path` and `mark_mime`
  (manga.sql, `isbn_holding`), so the copy rules apply to it unchanged.
- **The add match** draws `coverNode(add.isbn)` when it has an ISBN. That is the
  existing rule: online only, never stored.

### D8. The board's 同人誌 lines (owner question 3, a)

`lineImages` already runs for every copy line, 同人誌 included (cart.js:1054).
For a 同人誌 row it draws nothing today, because the row has no `cover_path` and
no ISBN. It calls `rowImages("doujinshi", row)` for those rows. If the owner
answers (b), this decision and the scenario "A board line shows its cover" are
dropped.

### D9. Reply shapes

No reply shape here is new:

- `同人誌_書影` is a plain table read, as `出版社` is, through the same paging
  (cache.js:112-131).
- The Storage download of the new bucket is the same storage-js call as
  `cover_image`'s (cache.js:279-285).

What hasn't been confirmed is these reads working against this bucket and table
in a running stack. Task 2.1 captures both in the local stack before the code
relies on them: an aal2 read of `同人誌_書影`, and the 600 px rendition of a
stored 同人誌 cover, with its byte size, which also checks D3's estimate. If the
rendition is refused, `download` already falls back to the original
(cache.js:280-285). Euterpe isn't read.

## Open findings on the files touched

Searched on 2026-12-24 with
`gh issue list --state open --search "<name> in:title,body"` for the file names,
`addImage`, `renderResults`, `renderCircles`, `renderDoujinshiCard`, `keepKeys`,
`lineImages` and `coverNode`, plus "blur", "cover in:title" and "photos store".

| Issue | File                | Here                                                                                                                                             |
| ----- | ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| #521  | lists.js, search.js | **fixed here** (the change issue)                                                                                                                |
| #449  | search.js, cache.js | **fixed here**                                                                                                                                   |
| #430  | lists.js            | left open: audience terms need the owner's data first, and touch the filter, not images                                                          |
| #516  | sync.js             | left open: withdrawn in doujinshi-photo-fixes (its design D3), and waiting for the owner to close it. This change doesn't touch `uploadOutcome`. |
| #399  | sync.js             | left open: English refusal text, a mapping of SQLSTATEs to labels across every write kind, unrelated to covers                                   |
| #458  | app.js              | left open: a language setting shared with the desk page                                                                                          |
| #490  | test_shop_stack.py  | left open: flaky tests, `test_owned_covers_no_room` among them. This change adds no test to that one; a flake seen in 3.1 is noted there.        |
| #526  | (entry-form, sync)  | left open: doujinshi-photo-fixes, merged (#530), waiting on deploy and Gate 4. Its blur requirement is not modified here (D5).                   |
| #512  | (Storage)           | left open: needs its own cleanup design (a Non-goal)                                                                                             |

## Risks / Trade-offs

- **Storage.** About 50 more images. A device near its quota saves them before
  any Amazon image, and the image line reports a full quota as it does now.
- **Memory.** Waiting photos are 250-450 KB at 1600 px (doujinshi-entry D19),
  drawn at 52 px. There are a few at a time, and each one's object URL is
  revoked once the photo is gone.
- **A redraw at the wrong moment.** Revealing redraws only that 同人誌's covers
  in place, not the list, so the scroll position and focus stay put.

## Migration Plan

None: client only. `mise run shop:version`, then `deploy:sync`. Rollback is the
previous shop. The new snapshot source simply goes unread, and IndexedDB is
unchanged.

## After Gate 4 (owner, 2026-12-24)

The owner found the blur strong enough, and asked that a revealed cover blur
again when focus moves away: when the app goes to another view, or the list's
preset changes. This replaces D5's "until the app is reopened": the reveal set
is cleared on every view or preset change (`forgetReveals`, lists.js), as well
as on reload. The spec delta's "A tap clears it everywhere" became "A tap clears
it until the view changes", plus the scenario "Blurred again in another view".
