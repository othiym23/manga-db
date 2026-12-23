# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec deltas are the
authority, so if a task and a delta disagree, fix the task. Scenario names are
the deltas' `#### Scenario:` titles.

No schema change, no NDL request.

## 1. Gate

- [x] 1.1 Owner approves the proposal, spec deltas, design and tasks together
      (2026-12-22).

## 2. App fixes (red first)

- [x] 2.1 `press.js`: the cart's press guard, shared; `app.js` uses it for
      `#list` and `triage.js` for `#triage-list` (D1). Red check: disable only
      新刊's press check.
- [x] 2.2 `triage.js`: `decide()` invalidates loads in flight when tapped (D2).
      Red check: disable only the early bump.
- [x] 2.3 `app.js` `route()`: load 新刊 when the app view comes up on it (D3).
      Red check: disable only that load.
- [x] 2.4 `app.js`: the remembered view in `localStorage`, read with the old
      `prefs` row as fallback (D4). Red check: the old unawaited put in its
      place.
- [x] 2.5 `mise run shop:version`.

## 3. Test-only fixes

- [x] 3.1 `syncPass` counts passes on `#app[data-passes]`; `_sync_idle` waits
      for it (D5).
- [x] 3.2 `test_owned_result_images` reads its own run's line (D6).
- [x] 3.3 `_from_menu` asserts the menu is shown and reports its trace (D6).
- [x] 3.4 Probes removed from the test file.

## 4. Verify

- [x] 4.1 Each changed stack test alone (`STACK_WORKERS=1`), then the whole shop
      stack file.
- [x] 4.2 `uv run --locked pytest -q`, `mise run check`,
      `mise exec -- openspec validate triage-robustness --strict`.
- [x] 4.3 A scenario → test table below.
- [x] 4.4 `--dist load` decided by CI runs (proposal): moved to #470 by the
      owner's choice, 2026-12-23. That broken wait needs fixing first.

## Scenario → test

All in `tests/deploy/test_shop_stack.py`.

| Scenario                                               | Test                                                                                    |
| ------------------------------------------------------ | --------------------------------------------------------------------------------------- |
| Marking a candidate wanted                             | `test_triage_decisions_set_status`                                                      |
| Queuing a later volume                                 | `test_triage_decisions_set_status`                                                      |
| Dismissing a candidate                                 | `test_triage_decisions_set_status`                                                      |
| Handled elsewhere reaches 要確認                       | `test_triage_stale_cards`                                                               |
| The owner's choice beats the worker's release          | `test_triage_stale_cards`                                                               |
| A replay is not a conflict                             | `test_triage_replay_is_not_a_conflict`                                                  |
| A failed write keeps the candidate                     | `test_triage_refused_dismissal_reaches_attention`                                       |
| A tap that spans a reload                              | `test_triage_decisions_set_status` (「71」)                                             |
| A load already on its way does not bring the card back | `test_triage_decisions_set_status` (「79」)                                             |
| Shown offline                                          | `test_triage_offline_says_so_and_reloads_on_reconnect`; `test_kept_add_actions_offline` |
| Reloads when the network returns                       | `test_triage_offline_says_so_and_reloads_on_reconnect`                                  |
| Launched onto 新刊 while another page holds the sync   | `test_sign_out_keeps_queue` (the reload with the lock held)                             |
| Signed in again on 新刊                                | `test_sign_out_keeps_queue` (the sign-in with the lock held)                            |
| The iPad reopens on 新刊                               | `test_triage_reopen_rule`                                                               |
| The address names 新刊                                 | `test_triage_reopen_rule`                                                               |
| Otherwise the app opens on the shopping list           | `test_triage_reopen_rule`                                                               |
| Closed straight after choosing a view                  | `test_triage_reopen_rule` (`HOLD_IMAGES_RW`)                                            |
