# Tasks

Light path: no `plan.md`; these tasks are the plan (design.md, revised
2026-12-20). Each is test-first: write the failing test, watch it fail for the
right reason, then the change. Tick an item only when its behaviour is
implemented and tested. Estimates are for the work itself. The tasks follow the
recommendations of design calls G1 (a) and G2 (a); with G1 (b), group 6 takes
the first draft's D6 instead (about 1.25 h more). No NDL request, euterpe
command or Airtable write is part of any task.

## 1. Before code (about 15 minutes)

- [x] 1.1 Rebase onto `main` with the tax fix merged. Read its migration (about
      `supabase/migrations/20261221000300_*.sql`): note the `record_purchase`
      signature it leaves (expected discount-plan's 15 arguments), its body and
      COMMENT, and its board changes (`app/shop/app.js` submit handler,
      `cart.js` `resetBoard`). If the signature differs from D1's, fix D1 and
      this list before going on. Re-run the open-findings search of design.md
      for the files below, and note new findings there. Verify:
      `jj log -r 'main@origin'` shows the tax fix; the findings note is dated.
      _Done 2026-12-20 on `563249a8`: the signature is 16 arguments
      (`brought_home` added), so the new one has 17 (design.md, "Rebased onto
      `main`"). The findings search was not re-run (no network in the
      implementation session)._

## 2. Schema (about 1.75 hours)

- [x] 2.1 pgTAP first, in `supabase/tests/300_purchases.test.sql`, a section
      "Transaction numbers" with D12's items 1-8 (the plan count at `:4`
      raised): the 17-argument `record_purchase` and 5-argument
      `save_discount_program` exist and the old signatures don't; no `anon`
      EXECUTE on them or `clean_printed_number`; numbered pairs at one second;
      numbered beside unnumbered; the same number refused (23505 on
      `購入_natural_key`, nothing written); blank and full-width cleaning; the
      same number on another day; a numbered replay; the member number saved
      cleaned, saved again unchanged (`modified_at` the same), removed by NULL,
      cleaned by the trigger on a direct INSERT. Verify: `mise run db:test`
      fails on the new assertions, and only those, before the migration.
- [x] 2.2 The migration
      `supabase/migrations/<timestamp>_purchase_transaction_number.sql`, its
      timestamp after the tax fix's (design D1, D2, D4, D6):
      `clean_printed_number` with its grants; `record_purchase` dropped (the
      signature from 1.1) and created with
      `store_transaction_id text DEFAULT NULL` last, the tax fix's body with
      `v_number` in the 購入 insert, its COMMENT with the new sentence, REVOKE
      and GRANT; `discount_program_member_number` with its CHECK,
      `clean_member_number` and `modified_at` triggers, `COMMENT … (ADR-006 §3)`
      and `FD:` line, REVOKE ALL then the grants of D4; `save_discount_program`
      dropped (4 arguments) and created with `member_number text DEFAULT NULL`
      last, its COMMENT, REVOKE and GRANT. Then `mise run db:dump`. Verify:
      `mise run db:test` passes (forward and `--reverse`); `mise run check:sql`
      is clean; the existing discount-plan cases that call
      `save_discount_program` with four named arguments still pass.

## 3. Cleaning and matching helpers (about 30 minutes)

- [x] 3.1 Tests first: `tests/printed_number_cases.json` (about ten
      `[input, expected]` pairs, D12), run through `cleanReceiptNumber` in
      `tests/app/test_shop_receipt.py`'s bun `CASES`, and through
      `clean_printed_number` by one new test in `tests/receipts/test_record.py`
      (one query over all pairs, on `migrated_db`). Add bun cases for
      `memberKey`, `memberPlanFor` and `clashKind` (D12). Verify:
      `uv run --locked pytest tests/app/test_shop_receipt.py tests/receipts/test_record.py`
      fails on the missing exports; the SQL case test passes after 2.2.
- [x] 3.2 `app/shop/receipt.js`: `cleanReceiptNumber`, `memberKey` (with
      `SEPARATORS` exported from `app/shop/isbn.js`),
      `memberPlanFor(number, planId, members)` and `clashKind(reason, payload)`
      replacing `isTimeClash` (D2, D8, D9). Verify: the 3.1 tests pass.
      _`isTimeClash` stayed, as a wrapper of `clashKind`, until 5.2 moved the
      board to `clashKind`, so no commit leaves the app importing a missing
      export._

## 4. receipts:record (about 30 minutes)

- [x] 4.1 Test first: extend `test_same_store_and_minute_refused` in
      `tests/receipts/test_record.py` (`:369-399`) with D12's three runs. First
      check whether editing the transcription between runs makes the record run
      skip it as changed since the review; if so, re-run the review before
      run 2. Verify: runs 2 and 3 fail before 4.2. _Editing the number does not
      make the run skip the receipt (`changes` compares lines only), so no
      second review. Before 4.2, run 2 failed (refused, naming "another
      purchase"); run 3 would have passed then, since the old `_copy_over` set
      the number after the insert, so its red evidence is run 2 only._
- [x] 4.2 `scripts/receipts/record.py` (D10): `call_for` passes
      `store_transaction_id`; `_copy_over` keeps the 購入's number and falls
      back to the replaced purchase's order id with `coalesce`; `_holder`
      matches by `clean_printed_number` and its message says "number" when the
      receipt has one. Verify:
      `uv run --locked pytest tests/receipts/test_record.py`.

## 5. The receipt number on the board (about 1.5 hours)

- [x] 5.1 Stack assertions first, in `tests/deploy/test_shop_stack.py` (D12):
      `test_checkout_offline_once` (`:1704`; 「 ０１２３」, 「No. 0123」 in the
      pending list, blank after recording, `0123` stored, the others NULL),
      `test_attention_dismiss` (`:1437`; the two clash texts, the hold on time
      and number, released by changing the number), `test_language_toggle`
      (`:670`; the English label). Verify: they fail under
      `mise run check:stack` for the missing field. _`test_attention_dismiss`
      also gained one numbered refused item (D12), and its unnumbered one checks
      that a number releases the hold and a blank one holds again._
- [x] 5.2 The field and its flow (D3, D8): `app/shop/index.html` (the label in
      `.board-head`, `inputmode="numeric"`, `maxlength="40"`), `shop.css` (its
      own row, `grid-column: 1 / -1`), `cart.js` (`readAll` adds
      `store_transaction_id` only when not null; `resetBoard` empties it;
      `restoreBoard` sets it; `clashedTime` → `clashed` with time and number;
      `clearTimeClash` → `clearClash`; `aria-invalid` on the field), `app.js`
      (`attentionText` and `backToBoard` through `clashKind`; the "typing" test
      counts the field; `receiptNodes` shows 「No. …」), `i18n.js`
      (`receiptNumber`, the new `timeClash`, `numberClash`, in both languages),
      and `sw.js` `VERSION` by `mise run shop:version`. Verify: the 5.1 tests
      and the rest of `test_shop_stack.py` pass under `mise run check:stack`.

## 6. The member number: plan editor and check (about 1.25 hours)

- [x] 6.1 Stack assertions first (D12): `test_plan_form` (`:2081`; the editor's
      member number saved cleaned, shown on the plan row and on reopening,
      cleared); `test_checkout_dollar_receipt` (`:1820`; the setup inserts the
      member number in full-width digits; the plan row shows it; offline,
      `12345678` opens the dialog, 「番号を直す」 queues nothing and focuses the
      field; at the Japan store with no plan, `0123` and `0124` at one second
      both record, no dialog). The fixture's clean-up (`:206-226`) also deletes
      `discount_program_member_number` rows. Verify: they fail under
      `mise run check:stack`. _The member caption is `#board-member`, a
      full-width row of the board head under the plan row; the twin bag's
      at-store rows were added to the test's existing expected list._
- [x] 6.2 The editor, caption and dialog (D5, D6, D9): `app/shop/cache.js` (the
      `discount_program_member_number` source); `index.html` (the `plan_member`
      input and hint in `#plan-form`, the caption in `.plan`, the
      `<dialog id="member-check">`); `cart.js` (`openPlanForm` fills it,
      `savePlan` sends `member_number` and refreshes the new source too,
      `refreshBoard` draws the caption); `app.js` (the submit handler awaits the
      dialog after `recording` is set, before `recordPurchase`; `fix` focuses
      and selects the field); `i18n.js` (`memberNumber`, the hint, the dialog's
      texts); `shop.css` (the caption in `--muted`); `sw.js` `VERSION`. Verify:
      the 6.1 tests pass; `_assert_board_fits` still passes for `#plan-form` at
      320 and 390 px.

## 7. Deploy notes and verify (about 30 minutes)

- [x] 7.1 `deploy/README.md`: a new step after the tax fix's, "Receipt numbers"
      (D13): `deploy:migrate` dry run then apply over the tunnel, `deploy:sync`,
      then on the phone the Kinokuniya plan's member number through 「編集」,
      then a numbered receipt. Every command one line, secrets only through `op`
      as step 19 does. Verify: `mise run check:md-lint -- deploy/README.md`.
- [x] 7.2 Verify: `mise run check`, `mise run db:test`, `mise run check:stack`,
      `uv run --locked pytest`,
      `mise exec -- openspec validate purchase-transaction-number --strict`; the
      scenario → test table of design.md for every `#### Scenario:` in the three
      deltas, with test names, in the Gate 4 report. Verify: all pass, and every
      scenario has a row. _2026-12-20: README step 21; `check`, `db:test`
      (forward and `--reverse`), two `db:dump` runs with no change, `pytest`
      (1343 passed, 94 skipped), `check:stack` (94 passed), and
      `openspec validate --strict` for this change, receipt-details and
      discount-plan all pass. The table is design.md's "Scenario → test
      (implemented)", 27 rows._

## Archive record (2026-12-20)

Evidence for the ticks (all 13 were ticked by the implementation PR; none ticked
at archive): PR #370, squash-merged as `b912845f`, with its Gate 4 report;
deployed to euterpe on 2026-12-20 (migration 20261221000400 applied, shop
`sw.js` VERSION `01b99279212d` matches), recorded on #316.

Gate 4 record: the owner checked the receipt number field on the phone on
2026-12-20, and it shows and takes input. Submitting a real receipt from the
phone moved to follow-up #382 by the owner's choice; on the stack, submission is
covered by `test_checkout_dollar_receipt`, `test_same_store_and_minute_refused`
and pgTAP for `record_purchase`'s 17th argument. The scenario → test table is
design.md's "Scenario → test (implemented)" (27 rows).
