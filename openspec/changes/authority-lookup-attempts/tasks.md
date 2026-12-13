# Tasks

Provisional, for Gate 1. After Gate 2, superpowers writing-plans produces
plan.md in this folder, and this file is rewritten as one checkbox per plan
task. Tests are written before implementation (TDD).

## 1. Design and plan

- [ ] 1.1 Brainstorm design.md from the Gate 1 answers (verify: owner approves
      at Gate 2)
- [ ] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Implementation (detailed in plan.md)

- [ ] 2.1 Migration: `authority_lookup_attempt` with its grants and comments;
      pgTAP tests first; regenerate `manga.sql` (verify: `mise run db:test`)
- [ ] 2.2 `load:authority` remembers and skips lookups, `--limit` counts
      lookups, an option ignores the history, and the summary counts skips;
      pytest scenarios first (verify: the new scenarios of
      ingestion/airtable-loaders)
- [ ] 2.3 The 23505 race becomes a review line; a pytest scenario first (verify:
      "A 典拠ID taken meanwhile goes to review")

## 3. Deploy and backfill

- [ ] 3.1 `deploy:migrate` on euterpe, then the first #75 chunk with the owner
      (verify: a second chunk makes no request for people the first settled)
