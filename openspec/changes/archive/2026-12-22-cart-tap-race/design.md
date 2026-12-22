# Design: cart-tap-race

Light path. Each decision says why, so the owner can approve or change it.

## Evidence

The stack tests were run in WebKit, on main db66e348:

- A tap while the pass's `shop_copy` read was held, with the read let go
  afterwards. It **passed**: the card stayed in the cart, and the write reached
  the database. `refreshSnapshot` runs `OVERLAY.apply` in the same transaction
  as its puts, so every queued write is applied again over the fresh rows.
  `renderList` reads IndexedDB afresh.
- A `dblclick` on the cart button. It **passed**: the copy went into the cart,
  and nothing was dropped. `toggleCart`'s `busy` guard is cleared before the tap
  redraws the list. The handler disables the pressed button, so a second click
  on it does nothing.
- A press, then a redraw of the list by a sync pass, then the release. It
  **failed** twice. The page recorded `mousedown` on the old button, `mouseup`
  on its replacement, and no `click`. The copy stayed `want`, with the outbox
  and the attention list empty.

## Decisions

### D1. Put off a list redraw while a press on the list is in progress

A `pointerdown` inside `#list` marks a press as in progress. While it is,
`renderList` leaves the DOM alone and records that a redraw is owed. The press
is checked where a redraw writes, after its IndexedDB reads and before its first
DOM write, since a press may begin while the reads run. A generation counter
lets only the latest redraw write; an earlier one still reading gives way to it.
Its callers await it as before: the promise resolves when the owed redraw has
run, with that redraw's count. While a redraw is owed, `#list` carries
`aria-busy="true"`, which says the region is about to change. The stack test
waits on it.

The alternatives were:

- **Keep each card's DOM identity**, updating cards in place. That is the root
  fix, but it rewrites the list's renderer.
- **Toggle on `pointerup`** instead of `click`. That is smaller, but keyboard
  and assistive-technology activation still need `click`, so it would need two
  paths into one action.

Putting off the redraw keeps the one `click` path, and keyboard activation is
unchanged. A redraw waits at most for the press's length.

### D2. Run the owed redraw after the click

`pointerup`, `pointercancel` or `lostpointercapture` ends the press. The
listeners are on `document`, because the pointer may leave the list before it is
released. The owed redraw runs in a `setTimeout(…, 0)`. With a mouse, the
`pointerup`, `mouseup` and `click` of one release are dispatched in one task, so
the click reaches the button the press began on before the list is replaced. On
iOS the click comes later, from the tap gesture, and is hit-tested at the touch
point, so it lands on whatever button is there then. A tap's own handler then
redraws as before, once the press has ended.

### D3. A press older than 5 s holds nothing

A stuck pointer, such as a lost `pointerup` or a long press that never ends,
must not freeze the list. A press marked more than 5 s ago is ignored. A redraw
owed when the press began runs once those 5 s are up, whether or not the press
has ended.

## Testing

`test_cart_tap_spans_redraw` (stack, WebKit) makes the timing deterministic:

1. Hold open each IndexedDB transaction that reads `shop_copy` from the
   snapshot, by chaining reads on it, until the test lets go. A readwrite hold
   on the store won't do: WebKit runs one readwrite transaction at a time, so it
   would hold the app's writes too.
2. Start a redraw with no pointer (「欲しい」 again, from the keyboard), and
   wait until its read is held.
3. Press on a1's 「カゴに入れる」 with `mouse.down`, then let the reads go.
4. Wait until the redraw has either replaced the list or been put off
   (`#list[aria-busy=true]`).
5. Release with `mouse.up`.
6. Expect the button pressed and the database at `in cart`.

The red check disables only the press check at the write.

With the fix, the `_sync_idle` waits that only kept a redraw away from a click
are removed. The others still wait for something else, and they are listed in
the PR.
