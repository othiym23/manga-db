# Tasks

One checkbox per plan task (`plan.md`). Tests are written before implementation
(TDD). Items marked OWNER are run by the owner or need the owner present.

## 1. Design and plan

- [x] 1.1 Brainstorm design.md from the Gate 1 answers (Gate 2 approved
      2026-12-13)
- [x] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)
- [x] 1.3 Plan Task 1: rebase onto main, revise the deltas, design and ADR-011
      for "a link needs a type", and fold the pre-flight rulings (F1–F23) into
      plan.md and this file (verify: `openspec validate related-works --strict`,
      md-lint)

## 2. Schema

The migrations come before the ledger tasks: the ledger split tests need the
体現形 挿絵者 seed (pre-flight F1).

- [x] 2.1 Plan Task 2: migration `work_relations`, pgTAP first (verify:
      `mise run db:test`, `220_work_relations`)
- [x] 2.2 Plan Task 3: migrations `anthology_flag` and `manifestation_credits`,
      pgTAP first (verify: `mise run db:test`, `230_manifestation_credits`)

## 3. Ledger

- [x] 3.1 Plan Task 4: `Desired.clearable`; pytest first (verify:
      `test_clearable_column_moves_credit_in_place`)
- [x] 3.2 Plan Task 5: a row whose sources want different keys splits; pytest
      first (verify: `test_row_splits_when_sources_want_different_keys`,
      `test_split_with_copies_of_one_manifestation`)

## 4. Loader credit and access-point rules

- [x] 4.1 Plan Task 6: a 巻次 that is not a whole number from 1 is skipped and
      fails the run; pytest first (verify:
      `test_volume_not_whole_from_one_is_skipped`,
      `test_volume_zero_fails_the_run`)
- [x] 4.2 Plan Task 7: anthology flag, title-only access point, whole-number
      first creator; pytest first (verify: the six access-point scenarios in
      `test_works.py`; an anthology with only a 巻次 0 volume is UNRESOLVED)
- [x] 4.3 Plan Task 8: anthology and illustrator credits on the 体現形; pytest
      first (verify: the credit and "rows follow a record" scenarios in
      `test_load_volumes.py`)

## 5. Relations

- [x] 5.1 Plan Task 9: `relations.plan` and in-plan precedence; pytest first
      (verify: `test_relations.py` planner tests)
- [x] 5.2 Plan Task 10: loading, the owner-wins guard, GONE; pytest first
      (verify: `test_app_entered_relation_is_kept`,
      `test_pair_loaded_from_another_work_is_kept`)
- [x] 5.3 Plan Task 11: a 関連作品 without a type fails the run; pytest first
      (verify: `test_link_without_category_fails_the_run`)

## 6. Repair tooling

- [x] 6.1 Plan Task 12: one-off `access-points` subcommand, dry run by default;
      pytest first (verify: `test_apply_twice_writes_nothing`)

## 7. Verification and rehearsal

- [x] 7.1 Plan Task 13: full checks, scenario map, drop `著作間の関連_不明` from
      the glossary's 著作間の関連 row, OWNER glossary verification, Gate 4
      (verify: `mise run check`, `mise run db:test`, `uv run --locked pytest`)
- [x] 7.2 Plan Task 14: rehearsal on a restored euterpe backup; OWNER copies the
      dump (verify: the Task 18 figures and an idempotent second run; dump and
      container deleted)

## 8. euterpe repair (OWNER)

- [x] 8.1 Plan Task 15: OWNER: merge, then `deploy:migrate` (verify: the PR
      reads `MERGED`; three files applied)
- [x] 8.1a Plan Task 16, before its run: OWNER OK: re-export
      `airtable_schema.json` and confirm the 作品 fields `アンソロジー`,
      `関連作品` and `関連の種類` exist with those exact names before the
      euterpe load (Task 16); if a name differs, the load treats every 作品 as
      not an anthology and writes no relations, silently.
- [x] 8.2 Plan Task 16: OWNER present: loader run (verify: no MOVED or
      TWIN_DISAGREES on `関連`; failing items reported to the owner)
- [x] 8.3 Plan Task 17: OWNER present: `access-points` dry run, then `--apply`
      (verify: updated count equals groups A and B)
- [x] 8.4 Plan Task 18: verification queries (verify: 0 / 0 / 未幡 16 / relation
      count; comment on #200)

## 9. Cut line A (only if Gate 4 by about 2026-12-18)

Not taken: Task 19 moved to after the trip (plan, Cut lines). The change was
archived on 2026-12-14 with 9.1 open.

- [ ] 9.1 Plan Task 19: `load:authority --person`, then the OWNER-approved
      re-check of the 20 reviews (verify:
      `test_person_bypasses_the_skip_for_those_only`)
