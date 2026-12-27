# Proposal: cart-before-lookup

Change issue: #548. Light path suggested (docs/workflow.md): app files only, no
schema change, and a few decisions rather than an architecture.

## Why

The owner, 2026-12-27: "I should be able to add a scanned ISBN to the shopping
cart before the worker has looked it up."

In a shop, a scan is often of a book the database has never seen. Today that
result can't lead to the cart:

- 「未登録」 offers only 「追加」, which queues a lookup;
- 「追加待ち」, shown until the worker answers, offers nothing;
- 「カゴに入れる」 appears only once the worker has made the volume and its
  copy. Offline, or when the add is kept for the owner, that isn't during the
  shopping trip.

The one way round it is to open 会計 and scan the book again with 「＋
スキャンして追加」. That works because the board already keeps ISBN-only lines,
offline too, and recording a purchase already accepts an ISBN no record has: it
queues the lookup, linked to the purchase. The scan result just doesn't offer
it.

## What Changes

- **「カゴに入れる」 on a result with no copy:** 「未登録」, 「追加待ち」 and
  「記録あり（リスト外）」. It puts the ISBN on the 会計 board as an ISBN-only
  line, online or offline, and writes nothing to the database until the purchase
  is recorded.
- **The result stays on screen,** as a wanted book's does. Its band reads
  「カゴの中」 and its button 「カゴの中 ✓」, and a second tap takes the book
  out again. Scanning the ISBN again shows the same.
- **The line gives way to the copy when the answer arrives.** If the owner had
  also tapped 「追加」, the worker makes a `want` copy while the ISBN is in the
  cart. The board's line then becomes that copy, `in cart`, with its place and
  its typed price kept. Otherwise the shopping list would offer the same book
  again, and buying it twice would record a 複本.

## Non-goals

- A title for an ISBN the device doesn't know. The line shows its ISBN and
  「新規」, as board lines do now.
- 491 magazine codes, which already have 「カゴに入れる」 where an issue can be
  created.
- Owned volumes, which keep their confirmation and go to 会計.
- The worker's timing, and the order of NDL lookups (#254).

## Impact

- `app/shop/scan.js`, `app.js` and `cart.js`; `sw.js`'s version. The labels
  exist already.
- Stack tests in WebKit for the scenarios.
- Specs: `client/shopping-pwa`, 2 requirements added and 2 modified. No
  migration, no change to `record_purchase` or the worker.
- Relies on ADR-003 (the shop app) and on the specs catalog/purchases (ISBN
  lines) and catalog/volume-drafts (bought adds). No new Japanese identifiers.
- Deploying needs `deploy:sync` from the owner's laptop.
