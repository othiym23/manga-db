# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec deltas are the
authority, so if a task and a delta disagree, fix the task. Scenario names are
the deltas' `#### Scenario:` titles.

No schema change, no NDL request.

## 1. Gate

- [x] 1.1 Owner approves the proposal, spec deltas, design and tasks together
      (2026-12-22).

## 2. App fixes (red first)

- [ ] 2.1 `press.js`: the cart's press guard, shared; `app.js` uses it for
      `#list` and `triage.js` for `#triage-list` (D1). Red check: disable only
      新刊's press check.
- [ ] 2.2 `triage.js`: `decide()` invalidates loads in flight when tapped (D2).
      Red check: disable only the early bump.
- [ ] 2.3 `app.js` `route()`: load 新刊 when the app view comes up on it (D3).
      Red check: disable only that load.
- [ ] 2.4 `app.js`: the remembered view in `localStorage`, read with the old
      `prefs` row as fallback (D4). Red check: the old unawaited put in its
      place.
- [ ] 2.5 `mise run shop:version`.

## 3. Test-only fixes

- [ ] 3.1 `syncPass` counts passes on `#app[data-passes]`; `_sync_idle` waits
      for it (D5).
- [ ] 3.2 `test_owned_result_images` reads its own run's line (D6).
- [ ] 3.3 `_from_menu` asserts the menu is shown and reports its trace (D6).
- [ ] 3.4 Probes removed from the test file.

## 4. Verify

- [ ] 4.1 Each changed stack test alone (`STACK_WORKERS=1`), then the whole shop
      stack file.
- [ ] 4.2 `uv run --locked pytest -q`, `mise run check`,
      `mise exec -- openspec validate triage-robustness --strict`.
- [ ] 4.3 A scenario → test table below.
- [ ] 4.4 `--dist load` decided by CI runs (proposal), before archive.
