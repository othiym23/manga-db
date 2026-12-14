# Tasks

Placeholder (docs/workflow.md, step 1). Step 3 rewrites this file with one
checkbox per `plan.md` task, tests before implementation (TDD).

## 1. Design and plan

- [x] 1.1 Gate 1: the owner answers design.md's questions and approves the
      proposal and spec delta (2026-12-14, #237)
- [ ] 1.2 Confirm `authority-lookup-attempts` and `ndl-lock` are archived, and
      re-check this change's spec deltas against the merged specs (`ndl-lock`
      archived 2026-12-14; deltas written against it)
- [ ] 1.3 Brainstorm design.md (Gate 2), including the scope widened to every
      NDL client (owner, 2026-12-14)
- [ ] 1.4 Write plan.md and rewrite this file (Gate 3)

## 2. Implementation

- [ ] 2.1 To be written from plan.md: migration with pgTAP first, then the
      loader with pytest first

## 3. Deploy

- [ ] 3.1 OWNER: `deploy:migrate` on euterpe, then the worker rebuild
      (`deploy/README.md` step 12), then a `load:authority` run that resumes a
      person who failed before, across the worker's window
