# Tasks: plan-fees

One item per `plan.md` task, each test-first: write the failing test, watch it
fail for the right reason, then the change. Tick an item only when its behaviour
is implemented and tested. Estimates are for the work itself (design.md,
"Size"). No NDL request, euterpe command or Airtable write is part of any task.

## 1. Schema (about 1.25 hours)

- [x] 1.1 pgTAP F1–F8, N1, N2 and the grants in `300_purchases.test.sql`,
      failing first; migration `20261221000700_plan_fees.sql` (renumbered at
      rebase to the next free slot): btree_gist, the no-overlap constraint,
      `save_discount_program` with `notes` and `fee_changes`, grants, comments;
      `mise run db:dump` (plan Task 1)

## 2. Helpers (about 0.5 hours)

- [x] 2.1 `periodsOf`, `periodStatus`, `nextPeriod`, `periodProblem`,
      `feeChanges` in `receipt.js`, with bun cases failing first (plan Task 2)

## 3. The plan form (about 1.75 hours)

- [x] 3.1 Notes and paid periods in the plan form, synced
      `discount_program_fee`, D7's words; `test_plan_form` extended and
      `test_plan_fees` failing first (plan Task 3)

## 4. The board (about 0.5 hours)

- [ ] 4.1 `#board-lapsed` from the purchase date; its assertions in
      `test_plan_fees` failing first (plan Task 4)

## 5. Deploy step and verify (about 0.5 hours)

- [ ] 5.1 `deploy/README.md` step (provisionally 23, after #354's 22);
      `mise run check`, `db:test`, `check:stack`,
      `openspec validate plan-fees --strict`; the scenario → test table with
      real test names (plan Task 5)
