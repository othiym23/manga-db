# Design: settle-kept-adds

Stub for Gate 1 (docs/workflow.md step 1). Step 2 replaces it with the design
from brainstorming, now that the owner has approved the proposal and answered
its questions (Gate 1, 2026-12-19, in `proposal.md`).

## Decisions already made

- **One change for #280 and #281, apart from #282.** Kept adds and an add's
  status live in the add queue (`shop_add`, `scripts/discover/adds.py`,
  `app/shop/adds.js`); pending copies live in the catalogue and the daily run.
  They share only the worker process, and neither design serves the other.
- **Outcomes stay side tables** (ADR-006), as `shop_add_added` and
  `shop_add_kept` are: `withdrawn` is a third, covered by the deferred
  exclusivity trigger (`20261215000100_shop_purchases.sql:151-185`).
- **The add's status is a NOT NULL column with a default** (`want`), checked to
  `want`, `queued` or `research`.
- **The owner's writes are functions**, SERIALIZABLE (ADR-007), so the app does
  not write `shop_add_kept` directly, and the worker's role gets none of them.
- **Retries stay in the add tick**, through the NDL lock in ordinary turns
  (ADR-012), on today's weekly `not_found` schedule (Gate 1 question 2); no new
  NDL client.
- **The spec deltas follow the Gate 1 answers.**

## Open for the design

- How the next retry date is read: the kept row's `modified_at` plus
  `RETRY_NOT_FOUND`, computed in `shop_add_state`, with the interval kept in one
  place for the worker and the view.
- How the matching 出版社 are recorded (a side table keyed by add and 出版社),
  and whether a later lookup that matches differently replaces them.
- How `describe` uses a chosen 出版社 (`adds.py:303-306` reads it through
  `_one_publisher` today).
- The status labels in the add form: the app's (買いたい / 購入保留中 / 調査中,
  since #299) or #280's (欲しい / 後で / 調べる); confirm with the owner.
- The outbox kinds in `app/shop/sync.js`, and how a refused action (the add was
  settled meanwhile) is shown, as cart writes are.
- Whether `shop_add_state` gains the new columns or a new view is added, given
  that the app syncs it whole (`app/shop/cache.js:41`).
