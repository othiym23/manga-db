# Design: cart-before-lookup

Short design for the light path.

## Decisions

**D1. The cart holds an ISBN-only line, and nothing is sent.** The button calls
`addBoardIsbn`, as 「＋ スキャンして追加」 does for an unknown ISBN. The add
itself is untouched and goes on waiting for the worker.

**D2. The result or row stays on show,** redrawn from the board's lines, so the
owner can go on to the next book. A listed copy's button works this way.

- _Rejected: open 会計,_ as the owned and magazine results do. Those come after
  a question; this one is tapped at the shelf, book after book.

**D3. One set of controls for both places.** The scan result finds the ISBN's
open add (`shop_add_state` online; the snapshot and the device's own adds
offline) and draws the status choice that 追加した資料's rows have, with the
same handler (`setAddStatus`). 「カゴの中 ✓」 is read from the board: pressed
while the ISBN has a line. A tap removes the newest one. A bought add gets no
controls: its status is fixed, and the book is already paid for.

**D4. A line becomes its copy on refresh.** After a sync refreshes the snapshot,
each ISBN-only line whose ISBN now has a cartable copy (`boardCopy`, the rule
the board's own scan uses) is replaced by that copy:

- one IndexedDB transaction queues the copy's compare-and-set to `in cart`,
  saves its earlier status, deletes the ISBN line, and writes the copy's line
  with the ISBN line's `added_at`;
- the line's typed fields move to the new line key, in the kept board too;
- two lines of one ISBN take one copy each; a line with no copy left stays;
- nothing is replaced while a purchase is being recorded or cleared.

If the purchase is recorded first, no replacement is needed: `record_purchase`
gives an ISBN line the volume's buyable copy, and a bought add processed after
the `want` add takes the `want` copy.

- _Rejected: leave the line and only say 「カゴの中」 on the list's card._ Every
  view with a cart button would need to know about the board's lines, and the
  copy's status in the database would still be `want`.

## Risks

- **The swap happens while the owner types a price.** The redraw has to keep the
  focus and the caret (requirement "Adding a line leaves the owner's typing
  where it is"). It gets its own test.
- **The add is kept for the owner.** The ISBN stays a line, and the purchase
  queues a second add. When the owner settles one, the other follows existing
  rules: a bought add takes the copy, and the other is kept as 登録済み.

## Open review findings on these files

Not fixed here: #457 (taps landing on another card, 新刊) and #248 (a refused
receipt's copy forgets its earlier status).
