# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec delta is the
authority, so if a task and the delta disagree, fix the task. Scenario names are
the delta's `#### Scenario:` titles.

No migration, no NDL request, no euterpe request.

## 1. Gate

- [x] 1.1 Owner approves the proposal, spec delta, design and tasks together
      (2026-12-24: "#531 gate approved", taking the recommendations on all three
      questions).

## 2. Implementation (red first)

- [x] 2.1 **Capture the reads (D9).** In the local stack, as the aal2 owner:
      read `同人誌_書影?is_main=eq.true` through PostgREST, and download a
      stored 同人誌 cover from `doujinshi_cover_image` with the 600 px
      transform. Record each reply's shape and the rendition's byte size in the
      test's comments (the D3 estimate). If either read is refused, stop and
      reopen the design: it would need a grant or policy change, which is a
      migration.
- [x] 2.2 **Unit tests, red** (`tests/app/test_shop_cache.py`, extending the
      `imagesOf`/`keepKeys` tests rather than adding worlds): the 同人誌 covers'
      keys sort among the stored images, before Amazon's; `keepKeys` keeps them;
      the photo map gives a local id while the entry is queued and the server id
      from the cover write's `meta` after. Each fails on today's code.
- [x] 2.3 **Stack tests, red.** Extend the existing worlds, WebKit:
  - `test_market_lists_doujinshi_by_circle` (the `doujinshi` world, with one All
    ages and one R-18 main cover added and one 同人誌 left without):
    - "A market card shows its cover", "No cover, no placeholder" and "All ages
      is clear";
    - "Blurred on the market card", "A tap clears it everywhere", "Full size
      only once clear" and "Blurred again after reopening" (a reload);
    - "Full size on tap";
    - "Search and circle browsing show it".
  - `test_circles_offline`: "Offline at the venue" (the market list too), and
    "Counted in the image line" (the image line's total).
  - `test_shop_doujinshi_entry.py`, the photo upload tests: "Entered offline,
    shown at once", "Recorded, upload still waiting" (the upload made to fail as
    `test_photo_upload_retried` does), and "Uploaded, then saved".
  - The board: "A board line shows its cover", in an existing checkout test with
    a 同人誌 `in cart`.
  - `test_title_search_found`, or `test_owned_result_images`' world: "Owned
    match, online", "Owned match, offline, not saved", "Add match, online" and
    "Add match, offline" (the add's image request counted with `page.route`).

  Run only the changed tests (`-k`, `-n 1 --dist loadfile`): each fails on
  today's code.

- [x] 2.4 **The snapshot and the saving pass (D1, D3).** `cache.js`: the source,
      the 同人誌 cover map, and the covers in `imagesOf` order and in
      `keepKeys`. `app.js`: `saveImages` passes them. 2.2's tests pass.
- [ ] 2.5 **The helper and the blur (D2, D5, D6).**
  - `lists.js`: `rowImages`, `addImage`'s `{network, adult, doujinshiId}`, the
    `revealed` set, and the 同人誌 card's cover.
  - `shop.css`: the blur and the row layouts.
  - `app.js`: the full-size selector, which skips a blurred cover.
  - `i18n.js`: `showCover`, in ja and en.
  - Red check: disable only the `adult` flag (always false), marked
    `// DISABLED FOR RED CHECK`; see "Blurred on the market card" fail; restore
    it, and grep for the marker.
- [ ] 2.6 **The views (D7, D8).** `search.js`: the owned match keeps its holding
      row; covers on the owned, add and 同人誌 rows and on the circle rows.
      `cart.js`: `lineImages` for 同人誌 rows. 2.3's 検索, circle and board
      tests pass.
- [ ] 2.7 **The waiting photo (D4).** `sync.js`: the server id onto the cover's
      requeued write. The helper's photo map and its object URLs. 2.3's entry
      tests pass. Red check: drop only the `meta.同人誌_id` write, marked as in
      2.5; see "Recorded, upload still waiting" fail; restore it.
- [ ] 2.8 `mise run shop:version`. Put the new label in the report for #423 (the
      dispatching session posts it: an implementer makes no GitHub request).

## 3. Verify

- [ ] 3.1 The changed tests, then `STACK_WORKERS=1 mise run check:stack`;
      `uv run --locked pytest tests/app -q`; `mise run check`;
      `mise exec -- openspec validate shop-doujinshi-covers --strict`.
- [ ] 3.2 A scenario → test table in the PR, for all 19 scenarios.
- [ ] 3.3 Gate 4 on the iPhone, after `deploy:sync`:
  - the market list's covers, with an R-18 one blurred, then tapped clear and
    then full size;
  - the same list in Airplane Mode;
  - a 同人誌 entered with a photo while offline, shown at once;
  - 検索 for an owned volume and for an add.
- [ ] 3.4 Archive with `/opsx:archive`.
