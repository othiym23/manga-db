# Design: till-safety

Light path: the owner approved the proposal, the spec delta, this design and
`tasks.md` together on 2026-12-22, with no `plan.md`, and answered the open
question: the app reopens on 会計 while a receipt is being entered (D5).

## Evidence

Stack tests in WebKit, on main 26190b71:

- **#441, the focus.** A test taps 「＋ その他の明細」 and holds the redraw's
  `shop_copy` read (as `test_cart_tap_spans_redraw` does). It then clicks
  `#tax`, lets the read go, waits 300 ms and types `90`. It **failed**: the
  focus was in the new line's 品名, which held `90`, and `#tax` was `""` with no
  `data-touched`. CI's failure showed the same element, with the same
  attributes. With only the handler's `focus()` switched off, it **passed**
  (`#tax` `90`, 品名 blank).
- **#441, the issue's mechanism.** A test holds a list redraw, fills `#tax`
  without leaving it, and lets the redraw land. It **passed**: the tax stayed
  `90`. The `input` listener (`app.js:729-733`) marks the field touched
  synchronously, so a redraw that comes later can't treat it as untouched.
- **#441, timing.** The flaky test was run 12 more times, instrumented, and
  never failed. In an instrumented run, the click on 「＋ その他の明細」 came at
  195 ms, the test's `fill` of the total put its text in at 203 ms, and the
  focus jumped to 品名 at 208 ms. The jump only has to land between a `fill`'s
  focus and its text.
- **#445.** A test fills in a receipt and calls `page.reload()`. It **failed**:
  the four lines came back, but the store came back
  as 「小売店を選んでください」, and the total, tax, number, 持ち帰り済み, the
  copy line's price and the uncatalogued line's 品名 and price came back blank.

## Decisions

### D1. The new line takes the focus only if the owner hasn't moved

When 「＋ その他の明細」 is tapped, the handler starts watching `pointerdown`,
`focusin` and `input` on the document, in the capture phase. After its redraw,
it focuses the new line's 品名 only if none of them has reached any element
other than the button. A `focusin` means the owner tapped another field. Safari
doesn't focus a button when it is tapped, so a field may keep the focus through
the tap: an `input` means the owner went on typing in it, and a `pointerdown`
means the owner tapped it again, which fires no `focusin`. A touch that starts a
scroll while the redraw is pending also fires `pointerdown`, so it counts as
moving on too: 品名 isn't focused, and the owner taps it, one tap.

The alternatives were:

- **Focus at once, before the redraw.** The new line isn't drawn yet, so there
  is nothing to focus.
- **Draw the new line synchronously.** That would need a second path that draws
  one line without the snapshot reads, beside `renderBoard`. That's more code
  than the fix needs.
- **Never move the focus.** The owner then has to tap 品名 after every tap of
  「＋ その他の明細」, and the bag line at a till is usually typed straight
  away.

That Safari on iOS keeps the focus in a field when a button is tapped comes from
documentation, and hasn't been checked on the phone (live-api-shapes). D1
doesn't depend on it: any of the three events blocks the move in either case.

### D2. The board's fields are saved in one `prefs` record

A `prefs` record, `board`, holds the receipt being entered. For each board-wide
field it keeps the value, whether the owner set it (`touched`), and for the
rate, the 計算値 mark. For each line, keyed by its line key (`copy:<id>`,
`isbn:…`, `jan:…`, `other:…`), it keeps the typed fields. `refreshBoard`, which
runs after every input, change and redraw, writes the record. So do changes the
app makes itself: a tidied amount, 「割引を全明細に」, 「ボードに戻す」. A
record equal to the one last written is not written again.

The alternatives were:

- **Keeping the fields on each line's `cart` entry.** A copy put in the cart on
  another device has no entry. The board-wide fields belong to no line.
- **`sessionStorage`.** It survives a reload, but may not survive iOS evicting
  the app, which is the case that matters. The rest of the board is in IndexedDB
  already.
- **Saving on `pagehide` or `visibilitychange`.** iOS doesn't promise either
  event before it evicts an app, so a write on every change is the safe choice.

### D3. Restored once, before anything is saved

The record is read once per page, as `boardMemory` is, and the list's draw
awaits both reads before `renderBoard`. The first `renderBoard` applies it
through the paths that 「ボードに戻す」 uses already. The store goes through
`restoredStore`, the plan through `restoredPlan`, and each line's fields through
`restoredFields`, which fill only blank fields. A field the owner had touched is
set and marked touched again. A field the owner hadn't touched gets no saved
value, so `applyStoreDefaults` and `applyTaxFigures` calculate it again: the
prefilled tax and the calculated rate go on following the total. Restored money
fields are tidied (¥90), as leaving the field would tidy them. Until the record
has been applied, `refreshBoard` doesn't write it, so a draw at launch can't
overwrite the receipt with a blank board. If the read fails, the record may
still hold a receipt, so it is not written until the owner has typed something
on the board. Saved fields for a line that is no longer on the board are
dropped.

### D4. A reset board saves a blank record

`resetBoard` runs after a recording and after 「会計をクリア」. It ends in
`refreshBoard`, which saves the board as it now is: blank, with the store and
plan kept only after 「会計をクリア」. Nothing of the old receipt is left to
restore.

Both handlers await IndexedDB before `resetBoard` (the list's redraw, and for a
clear, each line's removal), and a reload in that window must not bring the
receipt back. So the record is forgotten first. A recording deletes it in
`recordPurchase`'s own transaction, the one that queues the purchase (`enqueue`
covers `prefs`). A clear writes a record holding only the store and plan before
its first await. Until `resetBoard`, `refreshBoard` writes nothing, since the
board still shows the old receipt. A recording or clear that fails is kept
again. Once the purchase is queued, `resetBoard` runs in a `finally`, so a
redraw that fails afterwards can't leave the board unkept for the rest of the
page.

### D5. The app reopens on 会計 while a receipt is being entered

`showPanel` remembers the view in `localStorage` (key `shop.view`, where
triage-robustness D4 moved it from the `prefs` row) as `triage`, `checkout` or
`list` (every other view is `list`, as before). It is written as the view is
shown, so it never waits behind the device's IndexedDB writes. At launch, `boot`
reads it with `rememberedView()` and opens 新刊 for `triage`, as before. For
`checkout` it opens the 会計 board only if a receipt is being entered there, and
the list otherwise.

A receipt is **being entered** when the kept `board` record (D2) holds a line,
or a board-wide field of the receipt that the owner set other than the store and
the plan: a field marked as theirs (the time, currency, tax, rate,
「価格は税抜」, 「持ち帰り済み」 or the discount percentage), a receipt total or
number that isn't blank, or 「免税」 ticked. The store and the plan are left out
because 「会計をクリア」 keeps them (D4): a cleared board holds no receipt.
After a recording or a clear, the board has no line and none of those fields, so
the app reopens on the list. A record from before this change, or none, holds
nothing, so the list it is.

The alternatives were:

- **Reopening on 会計 whenever it was shown last.** The empty board would greet
  the owner after any visit to it, and the current spec's "Otherwise the app
  opens on the shopping list" exists for that case.
- **Counting the store as typing.** After 「会計をクリア」 the store stays
  chosen, so the app would reopen on an empty board.

## Testing

Each `#### Scenario:` in the delta, and the test that covers it, is in the table
below. New assertions go into existing tests where one already builds the world
they need.

| Scenario                                           | Test                                                                                          |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| The new line takes the focus                       | `test_board_other_line_keeps_typing` (its second tap)                                         |
| The owner has moved on                             | `test_board_other_line_keeps_typing`                                                          |
| A receipt kept across a reload                     | `test_board_kept_across_reload`                                                               |
| Calculated fields stay calculated                  | `test_checkout_dollar_receipt` (a reload at the worked example)                               |
| Nothing kept once recorded or cleared              | `test_board_kept_across_reload` (after the first reload)                                      |
| The iPad reopens on 新刊                           | `test_triage_reopen_rule` (unchanged)                                                         |
| The address names 新刊                             | `test_triage_reopen_rule` (unchanged)                                                         |
| The app reopens on 会計 while a receipt is entered | `test_board_kept_across_reload` (the board is shown after the reload, with no menu tap)       |
| Otherwise the app opens on the shopping list       | `test_triage_reopen_rule` (an empty board), `test_board_kept_across_reload` (after recording) |
| Closed straight after choosing a view              | `test_triage_reopen_rule` (triage-robustness's; an empty board)                               |

The red checks for D1 switch off only the `input` guard, and then only the
`pointerdown` guard. For D3, the red check switches off only the restore. For
D4, it switches off only the forgetting in `recordPurchase`, and for D5 only the
choice of 会計 at launch.
