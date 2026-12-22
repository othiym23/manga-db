# Tasks

Light path, if the owner chooses it: no `plan.md`, and `design.md` is the
design. The spec delta is the authority, so if a task and the delta disagree,
fix the task. Scenario names are the delta's `#### Scenario:` titles.

Size: about 3 hours. No schema change, no NDL request.

## 1. Reproduce (red first)

- [ ] 1.1 Stack test `test_board_other_line_keeps_typing`: hold the redraw
      after 「＋ その他の明細」, click the tax, let the redraw go, then type.
      Run it on main, and record that the text lands in 品名 (design Evidence).
- [ ] 1.2 Stack tests `test_board_kept_across_reload`,
      `test_board_reload_calculated` and `test_board_reload_forgotten`. Run them
      on main, and record which fail and how.

## 2. The focus (#441)

- [ ] 2.1 `app.js`: 「＋ その他の明細」 focuses the new 品名 only when no
      `focusin` or `input` has reached another element since the tap (D1).
- [ ] 2.2 Red check: switch off only the guard, see 1.1 fail, and restore it.

## 3. The board across a reload (#445)

- [ ] 3.1 `cart.js`: the `board` record in `prefs`, written by `refreshBoard`
      once the saved record has been applied (D2, D3).
- [ ] 3.2 `cart.js`: the first `renderBoard` restores it through
      `restoredStore`, `restoredPlan` and `restoredFields`. Only touched fields
      are restored as touched, and lines no longer on the board are dropped
      (D3).
- [ ] 3.3 Red check: switch off only the restore, see 1.2 fail, and restore it.
- [ ] 3.4 Correct the comment above `registerServiceWorker` (`app.js`), which
      says the reload comes "before much is typed".
- [ ] 3.5 `mise run shop:version`.

## 4. Verify

- [ ] 4.1 `mise run format`, `mise run check`,
      `uv run --locked pytest tests/app`, and
      `mise exec -- openspec validate till-safety --strict`.
- [ ] 4.2 The new tests, then `test_checkout_remove_line` and the other checkout
      and 「ボードに戻す」 stack tests, then the whole shop stack file once.
- [ ] 4.3 A scenario → test table in the PR.
- [ ] 4.4 On the phone, at Gate 4: type a receipt, and close the app from the
      app switcher, then open it again. That reloads the page as an eviction
      would. The stack test's `page.reload()` only stands in for it.
