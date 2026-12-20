# Design: kept-add-actions

Stub for Gate 1 (docs/workflow.md step 1). Step 2 replaces it with the design
from brainstorming, once the owner has approved the proposal and answered its
questions.

## Decisions already made

- **Three new actions, each an owner function** (SECURITY DEFINER, for
  `authenticated`), queued through the app's outbox as its own kind, like
  `retry_add`, `choose_add_publisher` and `withdraw_add`.
- **Making from the book settles the add on the server**, with no NDL request,
  through the same steps as `apply_add` (bought line, copy status, origin); the
  processor confirms the 体現形 later.
- **Choosing a 出版社 or a separate work re-queues the add**, and the processor
  reads the record again on its next pass, as the existing choose action does.
- **Side tables, not columns** (ADR-006) for the awaiting-NDL mark and the
  separate-work choice.
- **The spec deltas follow the proposal's recommended answers.** If the owner
  answers otherwise, they are rewritten before Gate 2.

## Open for the design

- Questions 1 to 6 in `proposal.md`.
- How the owner function shares `apply_add`'s steps (call it with a built
  `volume`, or factor the shared part out) without recording the ISBN as seen
  before NDL confirms it.
- Where the awaiting-NDL lookup runs in the add tick, and how its due date is
  derived (as `next_retry_at` is from `add_retry_interval()`).
- The view of choosable 著作 for the snapshot, and its size.
- The app's words for the new actions and for "awaiting NDL".
