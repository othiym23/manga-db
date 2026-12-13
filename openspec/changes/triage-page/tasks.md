# Tasks

One checkbox per plan task (`plan.md`). Tests are written before implementation
(TDD).

## 1. Design and plan

- [x] 1.1 Brainstorm design.md from the Gate 1 answers (Gate 2 approved
      2026-12-13)
- [x] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Implementation

- [x] 2.1 Plan Task 1: `dismiss_discovered` migration, pgTAP first (verify: the
      api-access scenarios, `mise run db:test`)
- [x] 2.2 Plan Task 2: the page and vendored supabase-js (verify: `tests/app`,
      `mise run check`)
- [x] 2.3 Plan Task 3: WebKit page tests against the local stack (verify: the
      client/triage-page scenarios)
- [ ] 2.3b Plan Task 3b: the `queued` action (owner amendment 2026-12-13;
      verify: "Queuing a later volume")
- [ ] 2.4 Plan Task 4: Tailscale Serve handler, compose mount, `deploy:sync`,
      smoke check, README (verify: the deployment scenarios, the stack test)

## 3. Deploy

- [ ] 3.1 Plan Task 5: deploy to euterpe with the owner, then triage a real
      candidate from the iPad (verify: `deploy:smoke`, a `want` from the iPad)
