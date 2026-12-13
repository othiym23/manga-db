# Tasks

One checkbox per plan task (`plan.md`). Tests are written before implementation
(TDD).

## 1. Design and plan

- [x] 1.1 Brainstorm design.md from the Gate 1 answers (Gate 2 approved
      2026-12-13)
- [x] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Implementation

- [ ] 2.1 Plan Task 1: `authority_lookup_attempt` migration, pgTAP first
      (verify: `mise run db:test`)
- [ ] 2.2 Plan Task 2: remember and skip, `--limit` counts lookups, `--all`,
      summary; pytest first (verify: the six skip scenarios and Review Focus
      1–4)
- [ ] 2.3 Plan Task 3: the 23505 race becomes a review line; pytest first
      (verify: "A 典拠ID taken meanwhile goes to review")

## 3. Deploy and backfill

- [ ] 3.1 Plan Task 4: `deploy:migrate` on euterpe, then the first two #75
      chunks with the owner (verify: the second chunk requests no ISBN the first
      covered)
