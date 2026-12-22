# Tasks

Light path: no `plan.md`. `design.md` is the design; the spec delta is the
authority, so if a task and the delta disagree, fix the task. Scenario names are
the delta's `#### Scenario:` titles.

Size: about 2 hours. No schema change, no NDL request.

## 1. Reproduce (red first)

- [ ] 1.1 Stack test `test_offline_retried_without_a_tap`: a launch, a return to
      the foreground and a launch with no network, each while the first API
      requests fail; run it on unchanged main and record that オフライン stays.

## 2. The retry

- [ ] 2.1 `sync.js`: `RETRY_DELAYS_MS` and `retryDelay(step)`; a bun test over
      the delays and the stop.
- [ ] 2.2 `app.js`: the retry timer, armed from `syncPass` on an `offline`
      result and from `route()`'s offline branch; cleared on hide, sign-out and
      leaving the app view; the rule with `scheduleRepeat` (design D3).
- [ ] 2.3 `mise run shop:version`, so the deployed worker picks up the change.

## 3. Verify

- [ ] 3.1 `mise run format`, `mise run check`,
      `uv run --locked pytest tests/app`.
- [ ] 3.2 The new test and the offline, pull, repeat and launch stack tests;
      then the whole shop stack file once.
- [ ] 3.3 Scenario → test table in the PR.
