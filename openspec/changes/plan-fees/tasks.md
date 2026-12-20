# Tasks: plan-fees

Placeholder written with the proposal (docs/workflow.md, step 1). After the
design (or, on the light path, with it), this becomes one checkbox per task,
tests first (TDD), each naming its plan task.

## 1. Schema

- [ ] 1.1 pgTAP tests for the paid-period functions and plan notes (every
      scenario in `specs/catalog/purchases/spec.md`), failing first
- [ ] 1.2 Migration: fee functions, `save_discount_program` with notes, grants,
      comments; `mise run db:dump`

## 2. Shop app

- [ ] 2.1 App tests for the fee list, the next period, edit and delete, notes,
      offline refusal, and the board's lapsed note (every scenario in
      `specs/client/shopping-pwa/spec.md`), failing first
- [ ] 2.2 Sync `discount_program_fee`; the plan form's notes and periods; the
      board's lapsed note; Japanese and English labels

## 3. Verify

- [ ] 3.1 Scenario → test mapping, `mise run check`, `mise run db:test`,
      `mise run check:stack`, `openspec validate plan-fees --strict`
