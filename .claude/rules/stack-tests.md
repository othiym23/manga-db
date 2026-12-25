---
paths:
  - "tests/deploy/**"
---

# Stack tests: races that pass locally and fail on CI

CI's runners are slower than the Mac, so a step that races the app passes
locally every time and fails there (PR #541, 2026-12-25).

- After a tap that opens a sheet or dialog, `expect(sheet).to_be_visible()`
  before touching anything in it: `openEditor` awaits IndexedDB before drawing,
  and a radio ticked first is redrawn back.
- Compare a computed style with `expect(locator).to_have_css(...)`, never
  `locator.evaluate("getComputedStyle…")` once: a redraw after a sync pass can
  detach the element, which reports `''`.
- `page.set_viewport_size` also shrinks `100vh`, so it can't tell `vh` from
  `visualViewport` sizing. To model the iOS keyboard, override
  `visualViewport.height`/`offsetTop` on the instance and keep the page size.

## How the stacks run

Each pytest process (xdist worker) brings up its own stack on free ports
(`STACK_API_PORT`, `STACK_DB_PORT` pin them), so stacks from two checkouts run
side by side; `STACK_WORKERS` sets how many the task runs (default 2). Each test
file runs whole on one stack (`--dist loadfile`): split across stacks, the shop
tests' timing races failed a different test on every CI run (PR #452).
