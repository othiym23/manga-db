# Tasks

Light path, approved by the owner on 2026-12-22: no `plan.md`, and `design.md`
is the design. The spec delta is the authority, so if a task and the delta
disagree, fix the task. Scenario names are the delta's `#### Scenario:` titles.

Size: about 3 hours. No schema change, no NDL request.

## 1. Reproduce (red first)

- [ ] 1.1 Stack test `test_board_other_line_keeps_typing`: hold the redraw
      after 「＋ その他の明細」, click the tax, let the redraw go, then type.
      Run it on main, and record that the text lands in 品名 (design Evidence).
- [ ] 1.2 Stack test `test_board_kept_across_reload`. Run it on main, and record
      what fails and how.
- [ ] 1.3 Extend `test_board_kept_across_reload`: the board is shown after the
      reload with no menu tap (D5); the purchase is recorded, and after a reload
      the app opens on the list with the total blank; a total typed and cleared
      with 「会計をクリア」 is blank after a further reload.
- [ ] 1.4 Extend `test_checkout_dollar_receipt` with a reload at the worked
      example ("Calculated fields stay calculated").
- [ ] 1.5 `RESET_DEVICE` deletes the `board` record, so one test's receipt
      doesn't reach the next.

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
- [ ] 3.3 Red check: switch off only the restore, see 1.2 to 1.4 fail, and
      restore it.
- [ ] 3.4 Correct the comment above `registerServiceWorker` (`app.js`), which
      says the reload comes "before much is typed".

## 4. Reopening on 会計 (owner's answer)

- [ ] 4.1 `app.js`: `showPanel` remembers `checkout` as the view, and `boot`
      opens the board when it was last shown and a receipt is being entered
      (`cart.js`, D5).
- [ ] 4.2 Red check: switch off only the choice of 会計 at launch, see 1.3 fail,
      and restore it.
- [ ] 4.3 `mise run shop:version`.

## 5. Verify

- [ ] 5.1 `mise run format`, `mise run check`,
      `uv run --locked pytest tests/app`, and
      `mise exec -- openspec validate till-safety --strict`.
- [ ] 5.2 The new tests, then `test_triage_reopen_rule`,
      `test_checkout_remove_line` and the other checkout and 「ボードに戻す」
      stack tests, then the whole shop stack file once.
- [ ] 5.3 The scenario → test table (design, Testing), copied into the PR.
- [ ] 5.4 On the phone, at Gate 4: type a receipt, and close the app from the
      app switcher, then open it again. It should open on 会計 with the receipt
      as it was. That reloads the page as an eviction would; the stack test's
      `page.reload()` only stands in for it.
