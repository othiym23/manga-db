# Tasks

One item per `plan.md` task. Check an item only when its behaviour is
implemented and its tests pass.

## 1. Schema

- [x] 1.1 Purchases and the add queue: `tax_jpy`, `shop_add` tables and view,
      `purchase_op`, `record_purchase`, grants (plan Task 1)
- [x] 1.2 Processing an add: `apply_add`, `keep_add`, worker grants (plan
      Task 2)
- [x] 1.3 The app's read views: `shop_copy`, `isbn_holding` (plan Task 3)

## 2. Add processor

- [x] 2.1 NDL `isbn=` lookup and the owner-approved live fixtures (plan Task 4)
- [x] 2.2 The add processor, `scripts/discover/adds.py` (plan Task 5)
- [x] 2.3 The 60 s tick in the worker (plan Task 6)

## 3. App

- [x] 3.1 Shell, sign-in, snapshot and the file checks (plan Task 7)
- [x] 3.2 Presets, store filter, cards and images (plan Task 8)
- [x] 3.3 The outbox and the cart (plan Task 9)
- [x] 3.4 The 会計 board (plan Task 10)
- [x] 3.5 Scan (plan Task 11)
- [x] 3.6 Title search, adds and sync (plan Task 12)
- [x] 3.7 Rebase onto `main` after #66 merges; confirm its objects (plan
      Task 13)
- [x] 3.8 Circles and the market's 同人誌 (plan Task 14)
- [x] 3.9 Stores added at checkout: 「新しい店…」 and `record_purchase`'s new
      store (design D16; owner decision 2026-12-14, no plan task)

## 4. Seed data

- [x] 4.1 Seed task and the reviewed TOML files (plan Task 15)

## 5. Deploy, verify

- [x] 5.1 Deploy wiring and the stack check (plan Task 16)
- [x] 5.2 Verify, PR and the on-device checklist (plan Task 17): PR #242;
      on-device checklist complete and Gate 4 approved by the owner on
      2026-12-18 (#83; item 2 not applicable, item 7's checkout half moved to
      receipt-details #253)
- [x] 5.3 Image saving shown in the header: progress, done, storage full (#259,
      from the Gate 4 on-device check; no plan task)
- [x] 5.4 Scan and title-search results put a listed copy in the cart: its card,
      with 「カゴに入れる」 (#268, from the Gate 4 on-device check; no plan
      task)
- [x] 5.5 Fixes from the first shopping trip (D17): one camera grant per launch
      (#277), a pending copy in the cart (#278), the ISBN field ready for the
      next ISBN with a clear button and `9784` to start (#279); no plan task
- [x] 5.6 A pending copy in the cart offline too (D17, #278): the
      `shop_pending_copy` view and snapshot source; no plan task
- [x] 5.7 Pending copies in title search, and one version after an update (D17):
      the search reads `shop_pending_copy`; the app reloads into a new worker's
      build and looks for one on return to the foreground; no plan task
- [x] 5.8 A storage line above the footer credit: persistent or not, MB used
      (D15 item 6); no plan task
