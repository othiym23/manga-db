# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec delta is the
authority, so if a task and the delta disagree, fix the task. Scenario names are
the delta's `#### Scenario:` titles.

No schema change, no NDL request.

## 1. Gate

- [x] 1.1 Owner approves the proposal, spec delta, design and tasks together.

## 2. The presets (red first)

- [x] 2.1 New bun test `tests/app/test_shop_lists.py`, in the style of
      `test_shop_cache.py` (one bun process; `auth.js` and `idb.js` stubbed so
      `lists.js` imports): `rowsFor` over one copy in each status gives the used
      bookstore `out of print` and the market only `in cart` (D1). Red, then
      `PRESETS`. Red check: restore only the old `PRESETS.market` and
      `PRESETS.used`, marked `// DISABLED FOR RED CHECK`. The grouping needs a
      DOM, which no bun test has, so 2.2's stack test covers it.
- [x] 2.2 Stack tests that expect books at the market, rewritten to the delta:
      `test_presets_hide_committed` (want list and used bookstore only),
      `test_out_of_print_market_only` → `test_out_of_print_used_bookstore`, the
      last line of `test_queued_used_bookstore_only`, and the market's
      out-of-print sync marker in `test_shop_doujinshi_entry.py`'s
      `test_entry_dates_and_pending` (wait on a 同人誌 card instead). One new
      stack test, `test_market_lists_cart_books_first`, written red before
      `renderList`'s cart group (D2): a `want` book absent, a cart book in
      `h2.group-cart` 「カゴの中」 naming its 出版社, above two サークル groups
      in order, and title search still finding the `want` book. Red check:
      disable only the cart group. Then `mise run shop:version`.

## 3. Verify

- [x] 3.1 The changed stack tests alone (`STACK_WORKERS=1`), then both shop
      stack files.
- [x] 3.2 `uv run --locked pytest -q`, `mise run check`,
      `mise exec -- openspec validate market-doujinshi-only --strict`.
- [x] 3.3 A scenario → test table below.

## Scenario → test

The map is `.superpowers/market-map.md`.
