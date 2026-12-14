# Tasks

One checkbox per task in `plan.md`.

## 1. Design and plan

- [x] 1.1 Gate 1: the owner answers design.md's questions and approves the
      proposal and spec delta (2026-12-14, #237)
- [ ] 1.2 Confirm `authority-lookup-attempts` (#62) is archived, and re-check
      this change's spec deltas against the merged specs (`ndl-lock` archived
      2026-12-14; deltas written against it) (plan Task 1, Step 0)
- [x] 1.3 Gate 2: design.md D1–D14, with the scope widened to every NDL client
      (owner, 2026-12-14, #237)
- [x] 1.4 Gate 3: the owner approves plan.md and ADR-012 (Proposed)

## 2. Schema

- [ ] 2.1 Migration for `ndl_pause`, `ndl_holder`, `ndl_run`, `ndl_turn`,
      `ndl_run_end` and the views `ndl_run_status`, `ndl_lock_queue`; verify
      `supabase/tests/330_ndl_turns.test.sql` passes in `mise run db:test` (plan
      Task 1)
- [ ] 2.2 Migration for `authority_reply`, `authority_reply_creator`,
      `authority_run` and the view `authority_person_progress`; verify
      `supabase/tests/331_authority_replies.test.sql` passes (plan Task 2)

## 3. The turn gate

- [ ] 3.1 `ndl.Client` asks a gate before each request; `locks.LocalGate`;
      `Progress.took` and `pausing`; verify
      `tests/load/test_ndl.py::test_named_wait_past_the_limit_stops_the_client`
      and `tests/load/test_progress.py::test_wait_pause_and_take_are_shown` pass
      (plan Task 3)
- [ ] 3.2 `locks.Gate`, `NdlRun` and the records; verify
      `tests/load/test_locks.py::test_turns_alternate_in_queue_order`,
      `::test_refusal_ends_the_turn_and_pauses_all` and
      `::test_turn_records_and_views` pass (plan Task 4)

## 4. Clients

- [ ] 4.1 `load:isbn` and `load:authority` send in turns, with the
      `deploy/README.md` step 11 wording; verify
      `tests/load/test_ndl.py::test_long_search_is_split_between_turns` and
      `tests/load/test_authority.py::test_authority_yields_within_a_person` pass
      (plan Task 5)
- [ ] 4.2 The worker's daily run sends in turns, with the CLAUDE.md § Deployment
      and step 12 wording; verify
      `tests/discover/test_runner.py::test_worker_and_loader_alternate`,
      `::test_turn_waits_expire` and
      `tests/discover/test_harvest.py::test_harvest_list_is_one_turn` pass (plan
      Task 6)
- [ ] 4.3 The add tick sends in turns, `LOCK_TIMEOUT` 300 s, fixes #247; verify
      `tests/discover/test_adds.py::test_adds_lock_wait_leaves_ndl_adds_queued`
      and
      `tests/discover/test_adds_command.py::test_client_failure_closes_the_lock_connection`
      pass (plan Task 7)

## 5. load:authority

- [ ] 5.1 Keep each ISBN's reply and resume a failed 個人; verify
      `tests/load/test_authority.py::test_failed_lookup_resumes_from_kept_replies`
      and `::test_reply_store_round_trips_empty_records` pass (plan Task 8)
- [ ] 5.2 Record each run's people counts and print the summary by outcome, also
      on Ctrl-C (fixes #187); verify
      `tests/load/test_authority.py::test_run_record_while_running` and
      `::test_summary_counts` pass (plan Task 9)

## 6. Integration

- [ ] 6.1 Stack test: the worker writes its NDL records in the compose stack;
      verify `mise run check:stack` passes (plan Task 10)
- [ ] 6.2 Full suite, `mise run db:test`, `mise run check`,
      `openspec validate take-ndl-turns-and-resume-lookups --strict`, durations
      check, scenario map and whole-branch review; verify all pass and the owner
      approves at Gate 4 (plan Task 11)

## 7. Deploy

- [ ] 7.1 OWNER: `deploy:migrate` (dry run, then apply), `deploy:sync`, then
      `build worker` and `up -d worker` on euterpe; then a `load:authority` run
      across the worker's window shows alternating turns and a resumed 個人
      (plan Task 12)
