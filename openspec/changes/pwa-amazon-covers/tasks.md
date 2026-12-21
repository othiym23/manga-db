# Tasks

Light path: no `plan.md`; these tasks are the plan (`design.md`, 2026-12-20).
Each is test-first: write the failing test, watch it fail for the right reason,
then the change. Tick an item only when its behaviour is implemented and tested.
Estimates are for the work itself. The tasks follow the recommendations of
design calls C1–C5. No test reaches Amazon; the one live request (1.1) is the
owner's, or Claude's with the owner's OK in that session. No NDL request,
euterpe command or Airtable access is part of any task.

## 1. Before code (about 15 minutes)

- [x] 1.1 The CORS check (design "Checks left for implementation" 1): the
      headers of the checked cover (`4088725093`) and of the placeholder
      (`4825101210`), with an `Origin` header. Record
      `access-control-allow-origin` and `vary` in the fixtures' comment at the
      top of `tests/deploy/test_shop_stack.py` and in
      `tests/deploy/make_cover_fixtures.py`'s docstring. With the header: group
      3A; without: group 3B. Say which in the PR.
- [x] 1.2 Rebase onto `main` (after PR #355 if it has merged). Re-run the
      open-findings search of design.md for the files below; note any new
      finding there.

## 2. The helper (about 45 minutes)

- [x] 2.1 Test first: in `tests/app/test_shop_isbn.py`, let each case name its
      module, and add the `cover.js` cases of design D8 (`amazonCoverUrl`:
      hyphenated 978, `X` check digit, 979, null; `isPlaceholder`: 1 × 1, 1 × 2,
      299 × 475). Verify: they fail (no `cover.js`).
- [x] 2.2 `app/shop/cover.js` (D1): `COVER_HOST`, `amazonCoverUrl`,
      `isPlaceholder`, `amazonImg`. `app/shop/adds.js` `coverNode` keeps its box
      and online check and calls `amazonImg`; its `COVER_HOST` goes.
      `mise run shop:version` (PRECACHE gains `cover.js`). Verify: the bun cases
      pass, `test_shop_files.py` passes, `test_kept_adds_ask_for_owner` passes
      unchanged.

## 3A. Saving Amazon images in IndexedDB (with the CORS header; about 1 hour)

- [x] 3A.1 Test first, `tests/app/test_shop_cache.py`: the order and quota case,
      and the `amazonNone` case (design D8), with `fetch` and
      `createImageBitmap` stubbed. Verify: they fail.
- [x] 3A.2 `app/shop/cache.js` (D4): `amazonOf(row)`; `imagesOf` returns the
      stored entries then the Amazon entries, each sorted; `download()`'s
      `amazon` branch (CORS fetch, no credentials, no referrer, `timed()`,
      `createImageBitmap` and `isPlaceholder`); `cacheImages` records a
      placeholder in `prefs` `amazonNone`, counts it as saved, and skips an
      entry checked under 24 hours ago; `pruneImages` prunes `amazonNone` too.
      `app/shop/app.js` `saveImages` needs no change beyond what `imagesOf`
      returns; check it. Verify: the bun cases pass.

## 3B. Saving Amazon images in a Cache API cache (without it; about 2.5 hours)

Not taken: 1.1 found `access-control-allow-origin: *` on both replies
(2026-12-20), so 3A applies. Skip.

- [-] 3B.1 (not taken: CORS header present, 1.1) Test first: a bun test of
  `app/shop/sw.js` in the style of `tests/app/test_shop_sw.py` (design D8,
  "Under D3 B only"). Verify: it fails.
- [-] 3B.2 (not taken: CORS header present, 1.1) `sw.js`: the read-only branch
  for cover addresses from `amazon-covers`. `cache.js`: the `amazon` entries
  fetched `no-cors`, put in `amazon-covers`, sized through an `<img>`, deleted
  and recorded in `amazonNone` when a placeholder; a `QuotaExceededError` from
  `put` stops the run as now; pruning deletes `amazon-covers` entries not kept.
  The bun cache cases of 3A.1, adapted to these stubs. Verify: bun passes.

## 4. Cards (about 1.25 hours with the tests)

- [x] 4.1 Test first: `test_amazon_cover_on_cards` and
      `test_amazon_cover_offline` in `tests/deploy/test_shop_stack.py` (design
      D8; under 3B, the offline test's reload-offline step is replaced by the
      owner's device check and noted in the test's docstring). Verify: they fail
      on the missing image and tag.
- [x] 4.2 `app/shop/lists.js` `renderCard`: `coverOf(row) ?? amazonOf(row)`,
      `data-cover-source="amazon"` and the tag (D5); `app/shop/i18n.js`
      `amazonTag` in both languages; `app/shop/shop.css` the tag as a muted
      caption. `mise run shop:version`. Verify: both tests pass, and
      `mise run check:stack` passes as a whole.

## 5. Triage (about 1 hour with the test)

- [x] 5.1 Test first: the triage test in `tests/deploy/test_stack.py` (D8), with
      `_triage_context` also serving `/shop/cover.js` and `/shop/isbn.js` and
      answering the host. Verify: it fails.
- [x] 5.2 `app/triage/triage.js` imports `../shop/cover.js`; `renderCard` adds
      the box with `amazonImg(row.isbn)` and the tag for a 978 ISBN (D7);
      `LABELS` gains the tag; `app/triage/index.html`'s card template gets the
      box's slot; `app/triage/triage.css` the box and tag. Verify: the test
      passes.

## 6. Docs and deploy (about 15 minutes)

- [x] 6.1 `docs/domain/source-access.md`: a row for the image host (address, the
      2026-12-20 replies, 1.1's CORS answer). `deploy/README.md` step 20 (design
      D9; written as step 23, since 20 to 22 are other changes'), and a line in
      step 13 that the triage page loads `/shop/cover.js`. `mise run format`,
      `mise run check`.
- [x] 6.2 Verify: `uv run --locked pytest tests/app`, `mise run check:stack`,
      `mise exec -- openspec validate pwa-amazon-covers --strict`. The PR says
      "Part of #283", "see #189", and which of 3A or 3B was built.
