# Tasks

Provisional, for Gate 1. After Gate 2, superpowers writing-plans produces
plan.md in this folder, and this file is rewritten as one checkbox per plan
task. Implementation starts only after `adopt-creator-authority` has merged.

## 1. Design and plan

- [ ] 1.1 Brainstorm design.md from the Gate 1 answers (verify: owner approves
      at Gate 2)
- [ ] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Implementation (detailed in plan.md)

- [ ] 2.1 Coverage categories, the excluded-tables list and the `unaccounted`
      report kind, test-first (verify: pytest scenarios of "Every Airtable
      record is accounted for")
- [ ] 2.2 Field-coverage test against `airtable_schema.json` and the run-time
      unknown-field report (verify: the two field scenarios pass)
- [ ] 2.3 Removed links reported (and removed, if so decided), test-first
      (verify: pytest scenarios of "A link removed in Airtable is reported")
- [ ] 2.4 deploy/README cutover section and step 11 update (verify:
      `mise run check`)
- [ ] 2.5 Dry run against live Airtable into a throwaway database, read-only
      (verify: zero unaccounted records, or each one explained)
