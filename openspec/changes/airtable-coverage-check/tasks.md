# Tasks: airtable-coverage-check

One item per task in `plan.md`.

## 1. Design and plan

- [x] 1.1 Brainstorm design.md from the Gate 1 answers (Gate 2 approved
      2026-12-23)
- [ ] 1.2 Write plan.md and rewrite this file one checkbox per plan task
      (verify: owner approves at Gate 3)

## 2. Accounting

- [x] 2.1 `Report.loaded`, `merge` and `mark_loaded`, the four new kinds,
      `apply`'s loaded set, and folded twins (plan Task 1)
- [ ] 2.2 The base's table list (failing closed), `EXCLUDED_TABLES` and the
      primary-field fetch, the no-live-request guard; the owner's live capture
      of the table list (plan Task 2)
- [ ] 2.3 `coverage.py`, the printed coverage, the exit status and the summary
      (plan Task 3)
- [ ] 2.4 Failed and unreached steps: discarded and not-run counts (plan Task 4)
- [ ] 2.5 Field coverage: `fields.py`, its test, and the run-time
      `unknown-field` report (plan Task 5)

## 3. Removed links (#61)

- [ ] 3.1 `withdraw`'s `in_scope` and `link-removed`, `LINK_TABLES`, and the
      pen-name, membership and publisher-edge calls (plan Task 6)
- [ ] 3.2 Relations, credits and series memberships; #129 (plan Task 7)

## 4. Cutover

- [ ] 4.1 deploy/README step 11 and the "Cutover from Airtable" section;
      CLAUDE.md's `docs/cutover/` (plan Task 8)

## 5. Verification

- [ ] 5.1 Every check, the scenario → test map, and the draft PR (`Fixes #61`,
      `Fixes #129`) (plan Task 9)
- [ ] 5.2 OWNER-OR-CONTROLLER, with the owner's OK at the time: the dry run
      against live Airtable into a throwaway local database, read-only (verify:
      zero unaccounted records, or each one explained) (plan Task 10)
- [ ] 5.3 Gate 4: the owner reviews the result, then archive the change
      (`/opsx:archive`)

## Scenario → test map

**Every Airtable record is accounted for:**

| Scenario                                              | Test                                                                                  | Task     |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------- | -------- |
| A clean run accounts for every record                 | `test_load_end_to_end.py::test_end_to_end_rerun_is_noop`, run 1                       | 2.3      |
| A merge that loads no record is reported, not lost    | `test_load_end_to_end.py::test_merge_fails_run`                                       | 2.3      |
| A record no loader looked at fails the run            | `test_cli.py::test_unaccounted_records_fail_even_with_allow_skips`                    | 2.3      |
| --allow-skips does not hide an unaccounted record     | the same test                                                                         | 2.3      |
| A table nobody loads fails until it is excluded       | the same test                                                                         | 2.3      |
| A record loaded only by an earlier run is unaccounted | `test_end_to_end_rerun_is_noop`, run 3                                                | 2.3      |
| Excluded tables are counted as they are at the fetch  | `test_end_to_end_rerun_is_noop`, run 2                                                | 2.3      |
| A failed step records what it discarded               | `test_cli.py::test_failed_step_prints_the_database_message`                           | 2.4      |
| Every run writes a coverage summary                   | `test_end_to_end_rerun_is_noop` run 1; `test_failed_step_prints_the_database_message` | 2.3, 2.4 |
| A partial run says so                                 | `test_cli.py::test_step_receives_every_fetched_table`                                 | 2.3      |
| A new field in the schema fails the field check       | `test_cli.py::test_every_schema_field_is_read_or_ignored`                             | 2.5      |
| A field added since the export is noticed             | `test_cli.py::test_step_receives_every_fetched_table`                                 | 2.5      |

**A link removed in Airtable is reported:**

| Scenario                                            | Test                                                                               | Task |
| --------------------------------------------------- | ---------------------------------------------------------------------------------- | ---- |
| A removed pen-name link is removed and reported     | `test_people.py::test_one_sided_link_loads_once_and_rerun_adds_nothing`, run 4     | 3.1  |
| A removed circle membership is removed and reported | `test_circles.py::test_two_authors_one_circle_load_and_rerun_adds_nothing`, run 3  | 3.1  |
| A removed link edited in Postgres is kept           | `test_publishers.py::test_relationship_rerun_is_stable_and_edit_is_kept`, last run | 3.1  |
| A removed link does not fail the run                | the pen-name run 4; `test_ledger.py::test_withdraw_deletes_an_unedited_row`        | 3.1  |
