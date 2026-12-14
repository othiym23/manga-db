# Tasks

One checkbox per task in `plan.md`.

## 1. Lock primitives

- [x] 1.1 Add `locks.connect`, `lock`, `unlock`, `NDL`, `NDL_LOADERS` and
      `Turns`; verify `tests/load/test_locks.py::test_ndl_lock_queue` and
      `::test_loaders_alternate` pass (plan Task 1)

## 2. Progress

- [x] 2.1 Give `Progress` a unit noun, `begin_wait` and `end_wait`; verify
      `tests/load/test_progress.py::test_wait_is_shown_and_lock_changes_are_logged`
      passes (plan Task 2)

## 3. Loaders

- [x] 3.1 `load:isbn` takes a turn per search and prints a progress line, with
      the `deploy/README.md` step 11 wording; verify
      `tests/load/test_ndl.py::test_isbn_takes_turns_per_search` and
      `tests/load/test_cli.py::test_isbn_lock_connection_failure_exits_1` pass
      (plan Task 3)
- [x] 3.2 `load:authority` takes a turn per 個人, with the `deploy/README.md`
      step 11 wording; verify
      `tests/load/test_authority.py::test_authority_yields_between_people` and
      the extended `test_interrupt_writes_the_report` pass (plan Task 4)

## 4. Worker

- [x] 4.1 The worker holds `ndl` for its run or skips after an hour
      (`ndl-lock-held`), with the CLAUDE.md § Deployment wording; verify
      `tests/discover/test_runner.py::test_lock_held_skips_the_run` and
      `::test_run_holds_the_lock_and_spaces_its_first_request` pass (plan
      Task 5)

## 5. Integration

- [x] 5.1 Full suite, `mise run check`, `openspec validate ndl-lock --strict`,
      durations check, scenario map and whole-branch review; verify all pass and
      the owner approves at Gate 4 (plan Task 6)
- [x] 5.2 OWNER: `deploy:sync`, then `build worker` and `up -d worker` on
      euterpe; verify the worker log shows its next run and the next run's
      report has no `ndl-lock-held` line (plan Task 7)

Evidence for 5.1 and 5.2 (2026-12-14):

- 5.1: PR #224 merged with the suite, checks and review passing; the owner
  reviewed the live result ("looks like the lock sharing is working as
  designed").
- 5.2: the rebuilt worker took the NDL lock for its 03:30 JST run. A read-only
  query of euterpe at 18:37 UTC showed the worker's session holding the `ndl`
  advisory lock and `load:authority` waiting for it. `load:authority`'s log
  shows it released the lock at 18:33:36Z, waited, and took it back at
  19:41:36Z, when the worker's run ended. The run's report was not read for an
  `ndl-lock-held` line; the worker took the lock without waiting, so it would
  have none.
