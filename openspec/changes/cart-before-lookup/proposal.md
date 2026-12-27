# Proposal: cart-before-lookup

Change issue: #548. Light path suggested (docs/workflow.md): app files only, no
schema change, and a few decisions rather than an architecture.

## Why

The owner, 2026-12-27: "I should be able to add a scanned ISBN to the shopping
cart before the worker has looked it up", then, on the first draft: "this one is
lower priority now that ai remembered the scan to add functionality on the
checkout view. what I specifically want to add is the int by buttons, including
add to cart, on the “waiting to add” entries".

An ISBN added from a scan reads 「追加待ち」 until the worker answers, and
offers nothing meanwhile: neither a cart button nor the add's status. In
新刊's 追加した資料 the same add has its status buttons but no way to the cart.
「＋ スキャンして追加」 on 会計 does take the ISBN, by scanning the book again.

## What Changes

- **A 「追加待ち」 scan result gets its buttons:** the add's status (買いたい,
  購入保留中, 調査中), which can be changed there, and 「カゴに入れる」.
- **An add still waiting for the worker gets 「カゴに入れる」 in 新刊's
  追加した資料 too,** beside the status buttons it has.
- **「カゴに入れる」 puts the ISBN on the 会計 board** as an ISBN-only line,
  online or offline. The result or row stays on screen with 「カゴの中 ✓」, and
  a second tap takes the book out again.
- **The line gives way to the copy when the worker answers.** The add becomes a
  copy while its ISBN is in the cart. The board's line then becomes that copy,
  `in cart`, with its place and its typed price kept. Otherwise the shopping
  list would offer the same book again, and buying it twice would record a 複本.

## Non-goals

- 「カゴに入れる」 on 「未登録」 and 「記録あり（リスト外）」 results, which the
  first draft had. 「追加」 makes a 「未登録」 result a 「追加待ち」 one.
- Withdrawing an add the worker hasn't looked up: the server refuses it.
- Adds waiting on the owner (要確認), which have their own actions.
- Adds with no ISBN, and a title for an ISBN the device doesn't know.
- The worker's timing, and the order of NDL lookups (#254).

## Impact

- `app/shop/scan.js`, `adds.js`, `app.js` and `cart.js`; `sw.js`'s version. The
  labels exist already.
- Stack tests in WebKit for the scenarios.
- Specs: `client/shopping-pwa`, 2 requirements added and 2 modified. No
  migration, no change to `record_purchase` or the worker.
- Relies on ADR-003 (the shop app) and on the specs catalog/purchases (ISBN
  lines) and catalog/volume-drafts (adds). No new Japanese identifiers.
- Deploying needs `deploy:sync` from the owner's laptop.
