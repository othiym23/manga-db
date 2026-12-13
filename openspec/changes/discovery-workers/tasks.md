# Tasks

Provisional, for Gate 1. After Gate 2, superpowers writing-plans produces
plan.md in this folder, and this file is rewritten as one checkbox per plan
task. Tests are written before implementation (TDD).

## 1. Design and plan

- [ ] 1.1 Brainstorm design.md from the Gate 1 answers, after checking which top
      hosts' series pages list ISBNs (verify: owner approves at Gate 2)
- [ ] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Implementation (detailed in plan.md)

- [ ] 2.1 Migration: `discovery_worker` grants, plus an NDL search source for
      each due 表現形 if kept; pgTAP tests first (verify: `mise run db:test`)
- [ ] 2.2 Discovery: ISBN harvest, lookup, pending volume creation, review list,
      failures and skipped Japanese-exit sources; pytest scenarios first
      (verify: every scenario of ingestion/discovery)
- [ ] 2.3 Scheduled ISBN lookup after discovery (verify: its scenario)
- [ ] 2.4 Compose `worker` service, schedule and deploy/README steps (verify:
      `uv run --locked pytest -m stack tests/deploy/test_stack.py`)
- [ ] 2.5 A read-only probe of a few due sources, then a live run on euterpe
      (verify: report reviewed with the owner)
