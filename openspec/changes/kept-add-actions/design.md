# Design: kept-add-actions

Stub for Gate 1 (docs/workflow.md step 1). Step 2 replaces it with the design
from brainstorming, once the owner has approved the proposal.

## Decisions already made

- **出版社 name variants** (Gate 1 Q2): a variant table with link and suggestion
  side tables, and one view of native and linked variant names, read by
  `_one_publisher` (adds) and `series.classify`. No worker creates a 出版社;
  `体現形.出版社_id` stays NOT NULL. `shop_add_kept_publisher`,
  `shop_add_publisher_choice` and `choose_add_publisher` stay for the "several
  matched" case; an `unknown_publisher` add names its variant in a side table of
  its own.
- **Each owner action is an owner function** (SECURITY DEFINER, for
  `authenticated`), queued through the app's outbox as its own kind, like
  `retry_add`, `choose_add_publisher` and `withdraw_add`.
- **Making from the book settles the add on the server**, with no NDL request,
  through the same steps as `apply_add`; the processor confirms the 体現形
  later (awaiting NDL, Gate 1 Q1).
- **Linking a variant, a separate work and an edition run re-queue the add**,
  and the processor reads the record again on its next pass. Linking re-queues
  every add waiting on that variant.
- **`volume exists without ISBN` is settled by the processor**, writing the ISBN
  onto the existing 体現形 (Gate 1 Q6).
- **Side tables, not columns** (ADR-006).

## Open for the design

- How `describe` matches the 著作 before the 出版社 when the 出版者 is unknown,
  and which "latest ja 体現形" gives the 出版社 (the series search's `_LATEST`
  order is one candidate).
- The variant's normalized unique key, and whether the name view exposes the
  normalized form for matching.
- How the owner function shares `apply_add`'s steps (call it with a built
  `volume`, or factor the shared part out) without recording the ISBN as seen
  before NDL confirms it; `apply_add`'s edition-type argument.
- Where the awaiting-NDL lookup runs in the add tick, and its due date.
- The work-choice side table's shape (separate work, or 著作, edition type and
  an optional 巻次).
- The views of choosable 著作 and of variants for the snapshot, and their size.
- The app's words for the new actions, the variant list and "awaiting NDL".
