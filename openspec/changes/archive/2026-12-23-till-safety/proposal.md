# Proposal: till-safety

Change issues: #441 and #445. Light path suggested (docs/workflow.md): both
fixes are a few decisions, not an architecture. This proposal, its spec delta, a
short `design.md` and `tasks.md` go to the owner together. If the owner prefers
the full path, this is Gate 1, and `design.md` and `tasks.md` are drafts.

## Why

The owner leaves for Japan around 2026-12-25 and will type receipts into the
会計 board at real tills. Both bugs were reproduced on main (26190b71) with
stack tests in WebKit.

**#441: typed text lands in the wrong field.** 「＋ その他の明細」 adds an
uncatalogued line, waits for the list and the board to be redrawn, and then
moves the focus to the new line's 品名 (`app/shop/app.js:842-848`). If the owner
has gone on to another field before that redraw ends, the focus jumps away and
what they type next goes into 品名. The stack test taps 「＋ その他の明細」,
holds the redraw's snapshot read, clicks the tax, lets the read go and types
`90`. The tax stays empty and 品名 holds `90`. The failure matches the CI
flake's: `#tax` empty, with no `data-touched`. With only the `focus()` call
switched off, the same test passes.

`test_checkout_remove_line` hits this because Playwright's `fill` focuses a
field and inserts its text in two steps. In a passing run the jump came 13 ms
after the click, 5 ms after the test's next field had taken its text. On a
loaded CI runner it came between the tax field's focus and its text. The issue
suggested a sync redraw overwriting the tax instead. That was tested and
refuted: a redraw held between the fill and the blur keeps the tax (`¥90`),
because the `input` event marks the field as touched before any redraw can run.

The risk at a till depends on how long that redraw takes on the phone. That
hasn't been measured: in the stack it was about 13 ms, but a redraw reads the
whole snapshot, and a sync in progress can make it wait.

**#445: a reload empties the receipt.** The board keeps its lines in IndexedDB,
but none of its typed fields. The stack test fills in a receipt and reloads the
page: the lines come back, but the store, the receipt total, the tax, the
receipt number, 「持ち帰り済み」, the copy line's price and the uncatalogued
line's 品名 and price all come back blank. Only that line's kind and quantity of
1 survive, and those are the defaults. iOS reloads a backgrounded home-screen
app it has evicted, which can happen while the camera, a payment app or LINE is
open at the till. A deploy also makes the app reload into the new build when it
returns to the foreground. This hasn't been seen on the phone: the stack test
reloads the page directly.

## What Changes

- **New requirement: "Adding a line leaves the owner's typing where it is."**
  「＋ その他の明細」 SHALL move the focus to the new line's 品名 only when the
  owner hasn't moved it since the tap.
- **New requirement: "The 会計 board is kept across a reload."** Every field of
  the receipt being entered SHALL be kept on the device as it is typed, and the
  board SHALL show it again after a reload. Fields the owner hasn't set, such as
  a tax calculated from the total, SHALL still be calculated after the reload.
  Recording the purchase or 「会計をクリア」 SHALL forget them.
- **Modified requirement: "The app reopens on 新刊 when it was shown last."**
  After a reload, the app SHALL also reopen on 会計 when the board was shown
  last while a receipt was being entered there (owner, 2026-12-22). A board with
  no line and nothing typed still reopens on the list.
- **App code:** `app.js` (the 「＋ その他の明細」 handler; the view remembered
  as 会計, and chosen at launch), `cart.js` (saving the board from
  `refreshBoard`, restoring it when the board is first drawn, forgetting it in
  `resetBoard`), and `sw.js` (VERSION).
- **Tests:** two stack tests that fail on main, one for each added requirement.
  The reload test also covers the reopening on 会計 and the "forgotten"
  scenario, and the dollar checkout test gains a reload for the calculated
  fields. `test_checkout_remove_line` is left as it is: once the focus is fixed,
  it no longer has this race.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: two requirements added, and "The app reopens on 新刊
  when it was shown last" modified.

## Non-goals

- **The forms opened from the board.** A 「新しい店…」 or plan form open at the
  reload is not kept. Their fields are saved only when the form is submitted.
- **A refused receipt's held time and number** (purchase-transaction-number D8).
  After 「ボードに戻す」 and a reload, the board no longer holds them invalid.
  If they are sent unchanged, the server refuses them again, as it did the first
  time, so nothing is recorded twice.
- **Other focus moves that come after an await.** Two other `focus()` calls on
  the board come after an await, and in both the owner is still where the focus
  goes. `addStoreFromBoard` focuses the English name when the new store can't be
  added, and the owner is still in that form. 「番号を直す」 focuses the receipt
  number once the owner has answered the member-number dialog. The sign-in's
  TOTP field is not on the board.
- **Measuring the redraw on the phone.** It decides how often #441 would hit the
  owner, but the fix doesn't depend on it.

## The owner's answer

The question was whether, after a reload, the app should reopen on 会計 while a
receipt is being entered there, as it reopens on 新刊. The owner answered
**yes** on 2026-12-22, when approving the change on the light path. The modified
requirement says when a receipt counts as being entered (design D5).

## Impact

- Specs: `client/shopping-pwa` (two requirements added, one modified). The
  receipt number is kept only for the receipt being entered, so "SHALL NOT be
  prefilled or remembered for a store" in "The 会計 board takes the receipt's
  number" still holds.
- Code: `app/shop/app.js`, `app/shop/cart.js`, `app/shop/sw.js` (VERSION).
  IndexedDB gains one `prefs` record, with no schema version change.
- Tests: `tests/deploy/test_shop_stack.py`.
- ADRs and `docs/domain/`: none relied on or affected. No new Japanese
  identifiers.
- No schema change, no NDL request, and no deploy step beyond the usual
  `deploy:sync`.
