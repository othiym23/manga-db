# Design: release-pending-copies

Stub for Gate 1 (docs/workflow.md step 1). Step 2 replaces it with the design
from brainstorming, now that the owner has approved the proposal and answered
its questions (Gate 1, 2026-12-19, in `proposal.md`).

## Decisions already made

- **One change for #282, apart from #281.** Pending copies live in the catalogue
  and the daily run; kept adds live in the add queue and the add tick. They
  share only the worker process, and neither design serves the other.
- **Option B** (Gate 1 question 1): `pending` stays, and the daily run moves
  released discovered copies on; the spec deltas follow the Gate 1 answers.
- **The worker's role gets one function, not a grant.** A SECURITY DEFINER
  function owned by `postgres`, granted only to `discovery_worker`, as
  `apply_add` and `keep_add` are; the RLS policy `discovery_inserts_pending`
  (`20261206000600_discovery.sql:142-144`) and the absence of an UPDATE policy
  stay.
- **The step needs no NDL request**, so it runs whether or not the daily run
  gets its first turn at the NDL lock.

## Open for the design

- How "discovered" is read: `item_origin.source = 'discovery'` (receipt-details
  D22, `20261219000100_origins.sql:66-74`) or `NOT is_loaded_manifestation`
  (`20261213000100_discovery_workers.sql:188-208`, what `discovery_candidates`
  uses); they differ for copies whose origin was backfilled, or never was.
- "The nearest earlier 巻": 巻次 is text sorted by the `natural_sort` collation,
  so `25.2` comes before `25.10`; the edition run (edition_type) must match, and
  a 巻 with several 体現形 or copies needs a rule.
- Where the step runs in `scripts/discover/__main__.py` (before the first NDL
  turn, or after the run whatever its outcome), and its report kind.
- The read-only Studio query for question 5's backlog count (a bridge until the
  app shows it, per the owner's Gate 1 caveat).
- The ADR-003 §8 amendment text.
