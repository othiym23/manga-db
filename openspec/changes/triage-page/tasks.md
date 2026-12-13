# Tasks

Provisional, for Gate 1. After Gate 2, superpowers writing-plans produces
plan.md in this folder, and this file is rewritten as one checkbox per plan
task. Tests are written before implementation (TDD).

## 1. Design and plan

- [ ] 1.1 Brainstorm design.md from the Gate 1 answers, after checking that
      Tailscale Serve's `Path` handler serves a directory (verify: owner
      approves at Gate 2)
- [ ] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Implementation (detailed in plan.md)

- [ ] 2.1 Migration: `dismiss_discovered` and its grants; pgTAP first (verify:
      `mise run db:test` and the api-access scenarios)
- [ ] 2.2 The page: sign-in to `aal2`, the list, the actions, the credit line,
      the labels; tests against the local stack first (verify: the
      client/triage-page scenarios)
- [ ] 2.3 Serving and smoke test: Tailscale Serve handler, compose mount,
      `deploy:sync`, README, and the `smoke.py` check (verify: the stack test
      and the deployment scenarios)

## 3. Deploy

- [ ] 3.1 Deploy to euterpe with the owner, then triage the real candidates from
      the iPad (verify: `deploy:smoke`, and a candidate marked `want` from the
      iPad)
