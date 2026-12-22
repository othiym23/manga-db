# Tasks

Light path: no `plan.md`. `design.md` is the design; the spec delta is the
authority, so if a task and the delta disagree, fix the task. Scenario names are
the delta's `#### Scenario:` titles.

Size: about 2 hours. No schema change, no NDL request.

## 1. Reproduce (red first)

- [x] 1.1 Stack test `test_offline_retried_without_a_tap`: a launch, a return to
      the foreground and a launch with no network, each while the first API
      requests fail; run it on unchanged main and record that オフライン stays.

## 2. The retry

- [x] 2.1 `sync.js`: `RETRY_DELAYS_MS` and `retryDelay(step)`; the stack test
      pins the delays and the stop on Playwright's clock.
- [x] 2.2 `app.js`: the retry timer, armed from `syncPass` on an `offline`
      result and from `route()`'s offline branch; cleared on hide, sign-out and
      leaving the app view; the rule with `scheduleRepeat` (design D3).
- [x] 2.3 `mise run shop:version`, so the service worker picks up the change.

## 3. Verify

- [x] 3.1 `mise run format`, `mise run check`,
      `uv run --locked pytest tests/app`.
- [x] 3.2 The new test and the offline, pull, repeat and launch stack tests;
      then the whole shop stack file once.
- [x] 3.3 Scenario → test table in the PR (#426, comment).
