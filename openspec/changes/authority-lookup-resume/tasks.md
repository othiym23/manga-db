# Tasks

Placeholder (docs/workflow.md, step 1). Step 3 rewrites this file with one
checkbox per `plan.md` task, tests before implementation (TDD).

## 1. Design and plan

- [ ] 1.1 Gate 1: the owner answers design.md's questions and approves the
      proposal and spec delta
- [ ] 1.2 Confirm `authority-lookup-attempts` and `ndl-lock` are archived, and
      re-check this change's spec delta against the merged specs
- [ ] 1.3 Brainstorm design.md (Gate 2)
- [ ] 1.4 Write plan.md and rewrite this file (Gate 3)

## 2. Implementation

- [ ] 2.1 To be written from plan.md: migration with pgTAP first, then the
      loader with pytest first

## 3. Deploy

- [ ] 3.1 OWNER: `deploy:migrate` on euterpe, then a `load:authority` run that
      resumes a person who failed before
