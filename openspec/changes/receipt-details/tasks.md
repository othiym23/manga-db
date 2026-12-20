# Tasks

One item per task of `plan.md`. Tick an item only when its behaviour is
implemented and tested.

## 1. Schema

- [ ] 1.1 Origin records: tables, `check_origin`, backfill, dismissal (plan
      Task 1)
- [ ] 1.2 Receipt currency, lines, stores' names and zones, the carry-over (plan
      Task 2)
- [ ] 1.3 Past receipts, duplicates, work facts and origins in `record_purchase`
      and `apply_add` (plan Task 3)
- [ ] 1.4 Derived totals, purchase labels and the why-bought views (plan Task 4)

## 2. Writers

- [ ] 2.1 The discovery worker records origins (plan Task 5)
- [ ] 2.2 Store readers and the loaders' origins (plan Task 6)
- [ ] 2.3 The Airtable purchases step (plan Task 7)

## 3. The 会計 board

- [ ] 3.1 Yen or dollars, discounts, tax, the store's clock, new stores, old
      payloads (plan Task 8)
- [ ] 3.2 Further copies, 複本 and carting an owned volume (plan Task 9)

## 4. Reconciliation

- [ ] 4.1 Transcriptions and matching (plan Task 10)
- [ ] 4.2 The review workbook and the record step (plan Task 11)

## 5. Deploy and verify

- [ ] 5.1 Provenance check, restore drill, README step 16 (plan Task 12)
- [ ] 5.2 Verify and open the PR (plan Task 13)

## 6. After the 会計 board's smoke test (owner, 2026-12-20)

- [x] 6.1 The tax prefilled from the total and the rate calculated, flagged,
      never blocking (design D23): `purchase_tax.rate_calculated` and
      `record_purchase` reading it, red first in `300_purchases.test.sql`
      (column, old shape, the worked example); `taxFromTotal` and `rateFromTax`
      in `receipt.js`, red first in `tests/app/test_shop_receipt.py`; the
      board's prefill, 計算値 note, uncalculable note and device memory, red
      first in `test_checkout_dollar_receipt` and `test_checkout_blank_prices`.
- [x] 6.2 A purchase made at home recorded `brought home` (design D24):
      `record_purchase(brought_home)` in the same migration, red first in
      `300_purchases.test.sql`; 「持ち帰り済み」 on the board, its currency
      default and hand choice, red first in `test_checkout_dollar_receipt`; the
      old payload `in luggage` in `test_checkout_offline_once`.
- [x] 6.3 The confirmation after 「購入を記録」 (design D25): queued, then
      recorded, red first in `test_checkout_offline_once` and
      `test_checkout_dollar_receipt`.
- [x] 6.4 `deploy/README.md` step 20; `mise run db:test` (forward and
      `--reverse`), `mise run db:dump`, `mise run shop:version`,
      `uv run --locked pytest`, the touched stack tests, `mise run check`,
      `openspec validate` for this change and `discount-plan`.

## 7. After the scan-to-board smoke test (owner, 2026-12-20)

- [x] 7.1 「＋ スキャンして追加」 on a listed ISBN puts its copy in the cart, as
      「カゴに入れる」 does (design D26): `boardCopy` in `scan.js`, red first in
      `test_checkout_same_isbn_twice`.
- [x] 7.2 An ISBN-only line shows its title and 巻次, Amazon's cover and
      シリーズ新刊 or 新規 (design D27): `isbnFacts` in `scan.js`, `coverNode`
      exported from `adds.js`, red first in `test_checkout_scan_adds_line` and
      `test_cart_owned_from_lookup`.
- [x] 7.3 「会計をクリア」, confirmed, keeping the store and plan (design D28):
      red first in `test_checkout_remove_line`.
- [x] 7.4 `mise run shop:version`, `uv run --locked pytest tests/app`, the
      touched stack tests, `mise run check`, `openspec validate` for this change
      and `discount-plan`.

## 8. After the line-order smoke test (owner, 2026-12-20)

- [x] 8.1 Every board line in the order put on the board, and the purchase's
      line numbers with it (design D29): the copy's time in the `cart` store,
      `boardCopyTimes`, `placeBoardLines` for 「ボードに戻す」, red first in
      `test_checkout_same_isbn_twice`.
- [x] 8.2 An uncatalogued line no longer stops the board's draw (design D28):
      `markDuplicates` skips it, red first in `test_checkout_scan_adds_line`.
- [x] 8.3 One layout for every board line, a copy's cover, captioned
      uncatalogued fields, add buttons one height (design D30): red first in
      `test_checkout_same_isbn_twice` (`_assert_one_line_layout`).
- [x] 8.4 `mise run shop:version`, `uv run --locked pytest tests/app`, the shop
      stack tests, `mise run check`, `openspec validate` for this change and
      `discount-plan`.
