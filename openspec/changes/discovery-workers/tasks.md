# Tasks

Provisional, for Gate 2. After Gate 2, superpowers writing-plans produces
plan.md in this folder, and this file is rewritten as one checkbox per plan
task. Tests are written before implementation (TDD).

## 1. Plan

- [ ] 1.1 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Implementation (detailed in plan.md)

- [ ] 2.1 Migration: grants, RLS policies, `discovery_harvest`,
      `isbn_lookup_attempt`, the two `ingest` functions; pgTAP first (verify:
      `mise run db:test`)
- [ ] 2.2 NDL client pacing, Retry-After, give-up and budget (verify: pytest
      with a fake clock)
- [ ] 2.3 OAI-PMH harvest and parsing on the captured fixture (verify: pytest)
- [ ] 2.4 Matching and volume creation, known, seen and review paths (verify:
      pytest against the throwaway database)
- [ ] 2.5 Monthly search sources and the scheduled ISBN lookup (verify: pytest)
- [ ] 2.6 The run, its report and `mise run discover` (verify: pytest)
- [ ] 2.7 Worker image, compose service, schedule and deploy/README steps
      (verify: `uv run --locked pytest -m stack tests/deploy/test_stack.py`)
- [ ] 2.8 Documents: source-access, bibliographic-data, ADR-003 amendment draft;
      issues filed (verify: `mise run check`)
- [ ] 2.9 Live check, then a first run on euterpe (verify: report reviewed with
      the owner)
