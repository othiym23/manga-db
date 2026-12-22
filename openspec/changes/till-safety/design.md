# Design: till-safety

Light path, if the owner chooses it (proposal.md). Each decision says why, so
the owner can approve or change it.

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

When 「＋ その他の明細」 is tapped, the handler starts watching `focusin` and
`input` on the document. After its redraw, it focuses the new line's 品名 only
if neither event has reached any element other than the button. A `focusin`
means the owner tapped another field. An `input` means the owner went on typing
in the field that already had the focus: Safari doesn't focus a button when it
is tapped, so a field may keep the focus through the tap.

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
doesn't depend on it: an `input` or `focusin` blocks the move in either case.

### D2. The board's fields are saved in one `prefs` record

A `prefs` record, `board`, holds the receipt being entered. For each board-wide
field it keeps the value, whether the owner set it (`touched`), and for the
rate, the 計算値 mark. For each line, keyed by its line key (`copy:<id>`,
`isbn:…`, `jan:…`, `other:…`), it keeps the typed fields. `refreshBoard`, which
runs after every input, change and redraw, writes the record. So do changes the
app makes itself: a tidied amount, 「割引を全明細に」, 「ボードに戻す」.

The alternatives were:

- **Keeping the fields on each line's `cart` entry.** A copy put in the cart on
  another device has no entry. The board-wide fields belong to no line.
- **`sessionStorage`.** It survives a reload, but may not survive iOS evicting
  the app, which is the case that matters. The rest of the board is in IndexedDB
  already.
- **Saving on `pagehide` or `visibilitychange`.** iOS doesn't promise either
  event before it evicts an app, so a write on every change is the safe choice.

### D3. Restored once, before anything is saved

The record is read once per page, as `boardMemory` is. The first `renderBoard`
applies it through the paths that 「ボードに戻す」 uses already. The store goes
through `restoredStore`, the plan through `restoredPlan`, and each line's fields
through `restoredFields`, which fill only blank fields. A field the owner had
touched is set and marked touched again. A field the owner hadn't touched gets
no saved value, so `applyStoreDefaults` and `applyTaxFigures` calculate it
again: the prefilled tax and the calculated rate go on following the total.
Until the record has been applied, `refreshBoard` doesn't write it, so a draw at
launch can't overwrite the receipt with a blank board. Saved fields for a line
that is no longer on the board are dropped.

### D4. A reset board saves a blank record

`resetBoard` runs after a recording and after 「会計をクリア」. It ends in
`refreshBoard`, which saves the board as it now is: blank, with the store and
plan kept only after 「会計をクリア」. Nothing of the old receipt is left to
restore.

## Testing

- `test_board_other_line_keeps_typing` (the focus test above) covers both
  scenarios of the first requirement: with no other tap, the focus goes to
  品名.
- `test_board_kept_across_reload` (the reload test above) covers "A receipt kept
  across a reload". It extends the reload test to check the tax typed without
  leaving the field.
- `test_board_reload_calculated` covers "Calculated fields stay calculated".
- `test_board_reload_forgotten` covers "Nothing kept once recorded or cleared".

The red check for D1 switches off only the `focusin`/`input` guard. For D3, the
red check switches off only the restore.
