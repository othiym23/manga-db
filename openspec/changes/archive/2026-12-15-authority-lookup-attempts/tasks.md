# Tasks

One checkbox per plan task (`plan.md`). Tests are written before implementation
(TDD).

## 1. Design and plan

- [x] 1.1 Brainstorm design.md from the Gate 1 answers (Gate 2 approved
      2026-12-13)
- [x] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Implementation

- [x] 2.1 Plan Task 1: `authority_lookup_attempt` migration, pgTAP first
      (verify: `mise run db:test`)
- [x] 2.2 Plan Task 2: remember and skip, `--limit` counts lookups, `--all`,
      summary; pytest first (verify: the six skip scenarios and Review Focus
      1–4)
- [x] 2.3 Plan Task 3: the 23505 race becomes a review line; pytest first
      (verify: "A 典拠ID taken meanwhile goes to review")

## 3. Deploy and backfill

- [x] 3.1 Plan Task 4: `deploy:migrate` on euterpe, then the first two #75
      chunks with the owner (verify: the second chunk requests no ISBN the first
      covered)

Evidence for 3.1 (2026-12-15, owner-accepted in place of a run summary, #62):

- `deploy:migrate` ran on euterpe on 2026-12-13 (#62 comment).
- The backfill ran as several unbounded runs instead of chunks (#75): 12-13,
  12-14 to 12-15 08:01Z (ended by a dropped connection), and 12-15. None
  finished cleanly, so no run printed its "skipped (looked up recently)" count
  (#187, #237).
- A read-only query of `authority_lookup_attempt` on 2026-12-15 shows the later
  runs did not re-request people an earlier run settled. A skip leaves the row
  untouched (`scripts/load/authority.py`, `_skippable`), and a re-request
  rewrites `attempted_at`. Settled rows by the day last attempted: `review` 17
  on 12-13, 80 on 12-14, 28 on 12-15; `no-isbn` 17, 51 and 23. The 165 rows from
  12-13 and 12-14 kept their dates through the runs that followed. Only `failed`
  people (4, with 35 ISBNs) are looked up again, as designed.
