# Tasks

Light path: no `plan.md`; these tasks are the plan. Each is test-first: write
the failing test, watch it fail, then the change. Tick an item only when its
behaviour is implemented and tested. Estimates are for the work itself.

## 1. Schema (about 1.5 hours)

- [x] 1.1 pgTAP first, in `supabase/tests/300_purchases.test.sql` (and the
      savings cases in `350_purchase_facts.test.sql` moved to the purchase's
      program): `purchase_discount_program` and `discount_program_rate` exist
      with their keys, RESTRICT FKs, audit triggers and `FD:` lines;
      `purchase_line_discount.name` and `purchase_line_discount_program` are
      gone; `record_purchase` records the program argument, refuses an unknown
      one, takes an old call's program from its discounts' `program_id`s and
      ignores their names, and refuses two programs (naming the line);
      `save_discount_program` creates, updates (rate removed, stores replaced),
      refuses a taken name (23505), a blank name and a rate of 0 or 120, and
      repeats without change; `discount_program_savings` sums by the purchase's
      program; the grants of D5. Update the existing cases that send discount
      names (`300`, `310_add_processing.test.sql:484`). Verify:
      `mise run db:test` fails on the new assertions before the migration.
- [x] 1.2 The migration `supabase/migrations/<timestamp>_discount_plan.sql`
      (design D1–D3, D5, D6): the two side tables, the carry-over (refusing a
      購入 with two programs, 23514, naming it), the redefined
      `discount_program_savings`, dropping the link table and the name (with the
      NOTICE count), `record_purchase` dropped and recreated with
      `discount_program_id`, `save_discount_program`, grants, and
      `COMMENT … (ADR-006 §3)` on the side tables; then `mise run db:dump`.
      Verify: `mise run db:test` passes (forward and `--reverse`),
      `mise run check:sql` is clean.
- [x] 1.3 The carry-over test, `tests/load/test_discount_plan_migration.py`, on
      the pattern of `test_receipt_details_migration.py`: before the migration,
      one 購入 with two discounts linked to one program and one 購入
      with an unlinked discount; after it, the first is under the program, the
      second under none, and the savings view's sums are the same. A second
      world with two programs in one 購入 is refused, naming it. Verify:
      `uv run --locked pytest tests/load/test_discount_plan_migration.py`.
- [x] 1.4 `scripts/receipts/record.py`: its delete list (`record.py:476`) names
      `purchase_discount_program` instead of the dropped link table, and it
      sends discounts as amounts only (the server ignores a name, so no new
      test). Verify: `uv run --locked pytest tests/receipts/test_record.py`,
      whose `test_receipt_replaces_loaded_purchase` fails after 1.2 until this
      lands.

## 2. The 会計 board (about 1.5 hours)

- [x] 2.1 Pure helpers in `app/shop/receipt.js`, tested first in
      `tests/app/test_shop_receipt.py`: the store's default plan (one covering
      program, else none, also with two covering) and the translation of an
      earlier queued purchase's named discounts (program taken, names dropped).
      Verify: `uv run --locked pytest tests/app/test_shop_receipt.py`.
- [x] 2.2 The board (`cart.js`, `app.js`, `cache.js`, `index.html`, `i18n.js`,
      `shop.css`): the 「割引プラン」 menu with its default and touched rule,
      the rate read into the snapshot and prefilled into the percentage, the
      per-line name field and `memory.discountNames` removed, the purchase sent
      with `discount_program_id` and amount-only discounts, a refused receipt
      restored with its plan (`cart.js:437-441`), and the attention list's line
      text (D3). Update `test_checkout_dollar_receipt` in
      `tests/deploy/test_shop_stack.py` first: no name typed, the plan shown, 10
      prefilled, the purchase under the program; add the no-program and
      chosen-by-hand cases to it rather than as new tests; the fixture's
      clean-up (`test_shop_stack.py:178`) deletes `purchase_discount_program`
      and `discount_program_rate` rows instead. Verify: those stack tests pass
      under `mise run check:stack`.

## 3. Plan editing in the app (about 1 hour)

- [x] 3.1 The plan form on the board (design D5): 「新しいプラン…」 and
      「編集」, name, rate and stores, saved online through
      `save_discount_program`, the snapshot refreshed and the menu redrawn,
      "name taken" and offline messages with the values kept. One stack test
      first in `test_shop_stack.py`: create a plan at a store, see it chosen and
      its rate prefilled; edit its rate; a taken name refused; offline refused
      (the context set offline). Verify: the test passes under
      `mise run check:stack`.

## 4. Deploy notes and verify (about 45 minutes)

- [x] 4.1 `deploy/README.md`: a new step after 17 ("Discount plans":
      `deploy:migrate` dry run then apply, `deploy:stage-apps`, `deploy:sync`,
      the Kinokuniya rate set to 10 in the app, then the #253 smoke test), and
      step 16 item 7 amended (programs and their stores in the app; fees still
      in Studio). Verify: `mise run check:md-lint -- deploy/README.md`.
- [x] 4.2 Verify: `mise run check`, `mise run db:test`, `mise run check:stack`,
      `uv run --locked pytest`,
      `mise exec -- openspec validate discount-plan     --strict`; the scenario
      → test table for every `#### Scenario:` in both deltas, in the Gate 4
      report. Verify: all pass, and every scenario has a row.

## 5. Layout fixes from the owner's iPhone (2026-12-20)

- [x] 5.1 `#plan-form` and `#new-store` inputs fill their grid column; the store
      menu has a row of its own on the board; each line's price and discount
      carry a visible caption. Assertions added to `test_plan_form` (each red
      first against the old CSS or markup): controls within their fieldset at
      320 and 390 px, the store menu at least 60% of the board, nothing wider
      than the viewport, 価格 / 割引 (Price / Discount) shown on a line. Verify:
      `test_shop_stack.py` passes (55 passed), `mise run check`.
- [x] 5.2 The plan form's stores are a `<details>` of checkboxes with a counting
      summary, and no field of `#plan-form` or `#new-store` has "name" in its
      `name` attribute. In `test_plan_form`, red first: the static name check,
      the summary count after ticking two stores, and the saved stores (the
      existing database assertion). Verify: `test_shop_stack.py` passes.

## Archive record (2026-12-20)

Evidence for the ticks, all on `main`:

- Groups 1–4 (tasks 1.1–4.2): PR #348, squash-merged as `ad7748d`; Gate 4
  approved by the owner on #341, 2026-12-20.
- Group 5 (tasks 5.1–5.2): PR #352, squash-merged as `4b82a1a`.

### Gate 4 scenario → test table: row added at archive

The scenario → test table for both deltas was given in the Gate 4 report on PR
#348. receipt-details PR #365 (`563249a`, design D29) later added the scenario
"Lines in the order put on the board" to "Checkout records the purchase", which
this change's delta restates, so its row is added here. The owner confirmed on
2026-12-20 that purchase 153's lines were recorded in entry order, matching the
receipt (#253,
<https://github.com/othiym23/manga-db/issues/253#issuecomment-7894691482>).

Key: `wk:` `tests/deploy/test_shop_stack.py`.

| Spec                | Scenario                            | Test                                                              |
| ------------------- | ----------------------------------- | ----------------------------------------------------------------- |
| client/shopping-pwa | Lines in the order put on the board | `wk: test_checkout_same_isbn_twice`, `wk: test_attention_dismiss` |
