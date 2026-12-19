# Design: settle-kept-adds

Stub for Gate 1 (docs/workflow.md step 1). Step 2 replaces it with the design
from brainstorming, once the owner has approved the proposal and answered its
questions.

## Decisions already made

- **One change for #281, apart from #282.** Kept adds live in the add queue
  (`shop_add`, `scripts/discover/adds.py`, `app/shop/adds.js`); pending copies
  live in the catalogue and the daily run. They share only the worker process,
  and neither design serves the other.
- **Outcomes stay side tables** (ADR-006), as `shop_add_added` and
  `shop_add_kept` are: `withdrawn` is a third, covered by the deferred
  exclusivity trigger (`20261215000100_shop_purchases.sql:151-185`).
- **The owner's writes are functions**, SERIALIZABLE (ADR-007), so the app does
  not write `shop_add_kept` directly, and the worker's role gets none of them.
- **Retries stay in the add tick**, through the NDL lock in ordinary turns
  (ADR-012); no new NDL client.
- **The spec deltas follow the proposal's recommended answers.** If the owner
  answers otherwise, they are rewritten before Gate 2.

## Open for the design

- Questions 1 to 8 in `proposal.md`.
- How a retried add's 30 days are dated: from the add, from the retry, or from a
  retry row of its own.
- How the matching 出版社 are recorded (a side table keyed by add and 出版社),
  and whether a later lookup that matches differently replaces them.
- How `describe` uses a chosen 出版社 (`adds.py:303-306` reads it through
  `_one_publisher` today).
- The outbox kinds in `app/shop/sync.js`, and how a refused action (the add was
  settled meanwhile) is shown, as cart writes are.
- Whether `shop_add_state` gains the new columns or a new view is added, given
  that the app syncs it whole (`app/shop/cache.js:41`).
