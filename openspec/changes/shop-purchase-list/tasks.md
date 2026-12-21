# Tasks

Light path: these tasks are the plan (no `plan.md`). Each group writes its tests
first and sees them fail for the right reason (disable only the fix for the red
check), then implements. Hours are the work itself; machine time for `db:test`
and `check:stack` is not counted. About 5 hours in all.

Work in `../manga-db-workspaces/shop-purchase-list` (from `main`). No NDL
request, nothing on euterpe, no `op`, no `.env`. Every task follows the Gate 2
recommendations in `design.md`; a call the owner answers differently changes the
task it names.

## 1. The spec's sent mark (Gate 2 call 3; 0.1 h)

- [x] 1.1 In `specs/client/shopping-pwa/spec.md`, "Purchases waiting to be sent
      are listed as queued": add that a purchase the server has accepted, and
      that the snapshot does not yet hold, stays listed, marked 「同期待ち」,
      and add the scenario "Sent, not yet refreshed". Verify:
      `mise exec -- openspec validate shop-purchase-list --strict`. Dropped if
      the owner keeps 「送信待ち」 for both.

## 2. The line view (D1, D2; 0.75 h)

- [x] 2.1 pgTAP first, in `supabase/tests/350_purchase_facts.test.sql`: one more
      `record_purchase` (a copy line from a `want` copy, a line with a discount,
      and a bag); `results_eq` on its three `shop_purchase_line` rows (kind,
      title, 巻次, price, discount, ISBN, status, prior status, label);
      `count(*)` equal to `purchase_line`'s; in the Grants block, `anon` refused
      (42501) on `shop_purchase_line` and `purchase_summary`, and the
      "authenticated reads the six views" assertion reading seven. Update
      `plan()`. Verify: `mise run db:test` fails only on these. (0.25 h)
- [x] 2.2 `supabase/migrations/20261221000500_shop_purchase_line.sql`
      (renumbered at the rebase): the view (D2), `COMMENT ON VIEW`, the REVOKE
      and GRANT; renumber it if a later migration has landed on `main` first.
      Then `mise run db:dump`. Verify: `mise run db:test` green, including the
      harness's security_invoker and anon checks; `mise run check:sql` clean.
      (0.5 h)

## 3. The list's order (D5; 0.5 h)

- [x] 3.1 Test first: `tests/app/test_shop_purchases.py`, run in bun as
      `test_shop_receipt.py` is. Cases: nothing gives the empty state; refused,
      queued (with a sent entry marked `syncWaiting`) and recorded rows come in
      that order; a US and a Japanese purchase on one day are ordered by
      instant, not by local time; a purchase with no time is last; zero tax and
      discount are left out; `total_differs` is flagged. Verify: it fails, since
      `purchases.js` does not exist. (0.2 h)
- [x] 3.2 `app/shop/purchase-rows.js` (design, Implementation notes):
      `purchaseRows` (pure; imports only `receipt.js`). Verify: the test green.
      (0.3 h)

## 4. The header menu (D8; Gate 2 calls 1, 2; 1 h)

- [x] 4.1 Test first, in `test_language_toggle`
      (`tests/deploy/test_shop_stack.py`): the bar still has three buttons;
      `#menu-button` has `aria-expanded="false"`; a tap opens the menu, sets it
      `true` and focuses 「買い物リスト」; Escape closes it and focuses
      `#menu-button`; the language toggles from inside the menu, in both
      directions; 「購入履歴」 shows `#view-purchases`, has
      `aria-current="page"` and closes the menu; a bar button closes an open
      menu. Verify: it fails on `#menu-button`. (0.3 h)
- [x] 4.2 `app/shop/index.html` (the button, `#menu` with `#lang` and `#signout`
      moved in, and an empty `#view-purchases` panel), `app/shop/app.js` (open,
      close, Escape, outside tap, `showPanel` and `showView` close it,
      `aria-current`), `app/shop/shop.css` (the panel under the button,
      right-aligned, above the content; one control height), `app/shop/i18n.js`
      (`menu`, `menuList`, `purchases`, in both languages). The shop tests that
      click `#lang` or `#signout` (`test_sign_out_keeps_queue` and
      `test_plan_form`) open the menu first, through one helper in
      `test_shop_stack.py`; the triage page's tests (`test_stack.py`) are not
      affected. Verify: those three tests green. (0.7 h)

## 5. The purchases view (D3, D6, D7; 1.5 h)

- [x] 5.1 Test first: new `test_purchase_list` in
      `tests/deploy/test_shop_stack.py`. It seeds, by SQL through
      `record_purchase`, a recent receipt (a copy bought from `want`, a line
      with a discount, a bag) and a 2019 past receipt whose printed total
      differs from its lines. After 同期, the menu's 「購入履歴」 shows the
      recent one first (store, time on the store's clock, total in its currency,
      tax, discount, 「持ち帰り中」), the 2019 one below with the warning;
      tapping each shows its lines (title and 巻次, price, the discount,
      ISBN, 「記録時 買いたい → 現在 購入済み」; the bag's label and no ISBN)
      and, for the 2019 one, both totals. Then offline, a reload, and the same
      row opens with `#last-sync` shown. Verify: it fails at the first row. (0.4
      h)
- [x] 5.2 `app/shop/cache.js`: the two sources (D3). `app/shop/purchases.js`:
      `renderPurchases` (textContent only), the `<details>` rows and their
      detail drawn on first `toggle`; `receiptNodes`, `lineText` and
      `purchaseStore` moved here from `app.js` unchanged. `app/shop/app.js`:
      `showPanel("purchases")` draws it, and `renderQueue` and the language
      toggle redraw it when shown. `app/shop/i18n.js`: the `purchaseStatus.*`
      labels (D7), the marks, the empty state, 「明細から計算」, 「記録時」,
      「現在」. `app/shop/shop.css`: the rows. `app/shop/sw.js`: `purchases.js`
      in `PRECACHE`, then `mise run shop:version`. Verify: `test_purchase_list`
      green; `uv run --locked pytest tests/app` green (precache, version, bun).
      (1.1 h)

## 6. Queued, sent and refused rows (D4, D9; 1 h)

- [x] 6.1 Tests first. `test_checkout_offline_once`: after its three offline
      purchases, the list shows three 「送信待ち」 rows with their store, time
      and lines. Before the final 同期, a route aborts `purchase_summary`'s GET:
      the pass sends, ends offline, and the list shows the three as
      「同期待ち」, once each. The route is removed and 同期 run again: each
      shows once, recorded, and no 「送信待ち」 or 「同期待ち」 row is left.
      `test_attention_dismiss`: its refused purchases show as 「要確認」 rows at
      the top of the list, with `#attention` hidden on that view; one dismissed
      from the attention list is gone from the list. Verify: both fail on their
      new assertions. (0.35 h)
- [x] 6.2 `app/shop/sync.js`: `settle` writes a purchase to `prefs`
      `sentPurchases` in its transaction; `OVERLAY` clears it in the refresh's
      transaction (D4). `app/shop/purchases.js`: one readonly transaction over
      `snapshot`, `outbox`, `attention` and `prefs`; the refused rows'
      「ボードに戻す」 and 「消去」 by delegation on `data-op-id`, calling
      `backToBoard` and `dismissAttention` as `#attention` does.
      `app/shop/app.js`: `#attention` hidden while the purchases view shows.
      Verify: both tests green, and `test_partial_replay`,
      `test_queue_survives_relaunch` and `test_hung_snapshot_ends_offline` still
      green. (0.65 h)

## 7. Deploy step and verification (0.5 h)

- [x] 7.1 `deploy/README.md`: the next step on `main` at implementation time,
      "Purchase list" (design, Migration Plan): migrate (dry run, then real),
      `deploy:stage-apps`, `deploy:sync`, then the phone checks. One line per
      command. Verify: `mise run check:md-lint -- deploy/README.md`. (0.15 h)
- [x] 7.2 Verify the whole change: `mise run format`, `mise run check`,
      `mise run db:test`, `uv run --locked pytest`, `mise run check:stack`.
      Write the scenario → test table (design, Tests) into the PR body, with
      every `#### Scenario:` of both deltas. Run
      `mise exec -- openspec validate shop-purchase-list --strict`. Verify: all
      green, and the table has no gaps. (0.35 h) Run 2026-12-20: md-lint,
      `openspec validate --strict`, `mise run check`, `db:test` (and
      `--reverse`) and pytest (1350 passed, 95 skipped) green. `check:stack`: 94
      passed, and `test_one_version_after_update` failed once under load, then
      passed 3 of 3 alone (a WebKit timing test; the branch's `sw.js` change is
      the file list, not that test). A first stack run died at setup on a port
      clash with another session's stack.

## 8. Gate 4 fixes (owner, 2026-12-20, on the phone; #354)

The owner's eight items, in their order; item 5 (sync) needs nothing. Design:
"Gate 4 changes". Tests first, red for the right reason, as above. Work in
`../manga-db-workspaces/gate4-purchase-list`.

- [x] 8.1 Item 1, a row's fixed layout: the store, then line 1 (date and time,
      the total at its right) and line 2 (tax, discount, mark, status), with a
      missing value leaving no gap. Test first in `test_purchase_list`: at 320
      and 390 px, in both languages, `.when` and `.total` share line 1 and line
      2's items share one line below it. `purchases.js` (`summaryNode`),
      `shop.css`.
- [x] 8.2 Item 2, a tap that doesn't open a row: find the cause (systematic
      debugging) and pin it with a test that fails first, in
      `test_purchase_list`: a tap that lands while a redraw is being built
      leaves the row open. Then the fix in `purchases.js`.
- [x] 8.3 Item 3, navigation: the bottom bar goes; 検索 and 会計 join the ☰
      menu; a round floating scan button (`#scan-fab`, barcode icon, labelled
      from i18n) opens the scanner as スキャン did, and is hidden off the app
      view and on the scan view (design). Tests first: `test_language_toggle`
      (the menu's entries, the button), `test_isbn_not_truncated_320px` (the
      button, not the bar), and every test that pressed a bar button moved to
      the menu or the button. `index.html`, `app.js`, `shop.css`, `i18n.js`.
- [x] 8.4 Item 4, an open purchase set off: its detail drawn on a tinted
      background (`--card`), in both schemes. Test first in
      `test_purchase_list`. `shop.css`.
- [x] 8.5 Item 6, a line with no title shows 「-」, not its ISBN twice. Test
      first in `test_purchase_list` (an ISBN-only line on the recent receipt).
      `purchases.js` (`lineNode`).
- [x] 8.6 Item 7, language: the toggle becomes two menu entries, 「日本語」 and
      "English", each in its own language, the active one marked `aria-current`
      and highlighted; choosing one switches and closes the menu. Test first in
      `test_language_toggle`; the shop tests that pressed `#lang` choose the
      entry instead. `index.html`, `app.js`, `i18n.js`, `shop.css`.
- [x] 8.7 Item 8, the purchase list's tax reads 「消費税」/"Tax", not
      「うち消費税」; the 会計 board's `taxIncluded` is unchanged. Test first in
      `test_purchase_list`. `purchases.js`.
- [x] 8.8 Verify: spec deltas amended and
      `mise exec -- openspec validate shop-purchase-list --strict`;
      `mise run shop:version`; `uv run --locked pytest tests/app`;
      `mise run check`; `mise run format`; `mise run check:stack`. The scenario
      → test table updated. Run 2026-12-20: `openspec validate --strict`,
      `uv run --locked pytest tests/app` (122 passed), `mise run check` and
      `mise run format` clean. `check:stack`: 94 passed; the first run failed
      `test_manual_sync` (a test edit of mine left it on the scan view; fixed),
      the second failed `test_checkout_same_isbn_twice` once (a cart write not
      sent within its wait, load average about 8), which then passed 3 of 3
      alone, with `test_manual_sync`. Red checks: each item's mechanism switched
      off alone failed its test (item 3's padding through the credit line; item
      2 as design G2 says).
