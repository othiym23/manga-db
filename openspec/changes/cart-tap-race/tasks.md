# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec delta is the
authority, so if a task and the delta disagree, fix the task. Scenario names are
the delta's `#### Scenario:` titles.

Size: about 2 hours. No schema change, no NDL request.

## 1. Reproduce (red first)

- [ ] 1.1 Stack test `test_cart_tap_spans_redraw`: hold the snapshot read, press
      the cart button, let a pass's redraw land, then release. Run it on
      unchanged main, and record that the tap is lost.

## 2. The fix

- [ ] 2.1 `app.js`: put off `renderList` while a press on `#list` is in
      progress, marking `#list` `aria-busy`. Run the owed redraw after the click
      once the press ends, or once it is 5 s old (design D1–D3).
- [ ] 2.2 Red check: disable only the deferral, see the test fail, and restore
      it.
- [ ] 2.3 Remove the `_sync_idle` waits that only hid this, and correct the
      comment on `_sync_idle`.
- [ ] 2.4 `mise run shop:version`, so the service worker picks up the change.

## 3. Verify

- [ ] 3.1 `mise run format`, `mise run check`,
      `uv run --locked pytest tests/app`, and
      `mise exec -- openspec validate cart-tap-race --strict`.
- [ ] 3.2 The new test, and the cart, status-pill, queue and undo stack tests.
      Then the whole shop stack file once.
- [ ] 3.3 A scenario → test table in the PR.
