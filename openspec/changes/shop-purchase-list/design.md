# Design: shop-purchase-list (stub)

Replaced at Gate 2. Decisions made so far (proposal, Gate 1 pending):

- The list reads `purchase_summary` and a new `shop_purchase_line` view; it
  writes nothing.
- Both join the snapshot, replaced with it in one transaction.

Left open for Gate 2:

- The header menu: its markup and focus, and whether language and sign-out move
  into it.
- The line view's joins, and whether `authenticated` can read `purchase_item`,
  `shop_add_purchase` and the 体現形 behind it.
- How a queued purchase gives way to its recorded row without a gap or a
  duplicate, given the outbox entry leaves on success and the snapshot refreshes
  in the same pass.
- The queued and refused rows' shape from `meta` and `attention`.
