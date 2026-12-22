# Proposal: cart-tap-race

Change issue: #295. Light path (docs/workflow.md): the owner asked on 2026-12-22
to "reproduce and fix the cart race", and that request stands in for Gate 1.
This proposal, its spec delta, `design.md` and `tasks.md` go to the owner
together.

## Why

Cart taps in the stack tests are sometimes lost. The button never shows as
pressed, and nothing is queued (#295: `test_cart_undo_restores_status`,
`test_queue_survives_relaunch`, `test_status_pill` in #424). PR #424 hid this
with `_sync_idle`, which waits until no sync pass runs before a test clicks.

The suspected cause was a stale snapshot: a tap during a pass's snapshot read,
drawn over by that read. It is refuted. A stack test that holds the read and
taps during it passes on main, because `sync.js`'s `OVERLAY` re-applies the
queued writes in the same transaction that stores the fresh rows. A double tap
on the in-flight guard doesn't lose a write either.

The real cause, reproduced on main: `renderList` replaces every card on each
redraw. When a press starts on a cart button and a pass's redraw replaces that
button before the press ends, WebKit dispatches `mousedown` to the old button,
`mouseup` to the new one, and **no `click` at all**. So the tap vanishes: no
write is queued, the card stays as it was, and the owner gets no sign of it.

Playwright sends the press and the release as separate messages, so a loaded CI
runner hits this. A finger on the iPhone may not, because iOS fires the mouse
events together after `touchend`. That comes from documentation and has not been
checked on the device. A mouse or trackpad can hit it, since a real click holds
the button down for tens of milliseconds.

## What Changes

- **"Putting a copy in the cart", modified.** A tap SHALL count even when a sync
  pass redraws the list between the press and the release. All the existing
  scenarios are kept, and one is added: "A tap that spans a redraw".
- **App code:** `app.js` puts off a list redraw while a press on the list is in
  progress, and runs it once the press ends and its click has been dispatched. A
  press older than 5 s no longer holds a redraw (design D1–D3).
- **Tests:** a stack test that presses, lets a pass redraw and then releases. It
  fails on main. The `_sync_idle` waits that only hid this are removed, and the
  comment on `_sync_idle` is corrected.

## Not in this change

- Keeping each card's DOM identity across redraws, so that no redraw replaces a
  card. That is the root fix, and it would also stop the redraw flicker that
  #295 measured (5–6 redraws in 300 ms at launch). It rewrites the list's
  renderer, which is more than this fix needs. Scan and search results are
  redrawn by their own functions and are not covered.
- #295's other flakes (`test_checkout_remove_line`'s `#tax`,
  `test_amazon_cover_on_cards`). They are not this mechanism, so #295 stays open
  for them.

## Impact

- Specs: `client/shopping-pwa` (one requirement modified).
- Code: `app/shop/app.js`, `app/shop/sw.js` (VERSION).
- Tests: one stack test added in `tests/deploy/test_shop_stack.py`, and some
  `_sync_idle` waits removed there.
- No schema change, no NDL request, and no deploy step beyond the usual
  `deploy:sync`.
