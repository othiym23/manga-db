# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec delta is the
authority, so if a task and the delta disagree, fix the task. Scenario names are
the delta's `#### Scenario:` titles.

No migration, no NDL request.

## 1. Gate

- [x] 1.1 Owner approves the proposal, spec delta, design and tasks together.

## 2. Implementation (red first)

- [x] 2.1 **Stack test, red,** `test_undo_bar` in
      `tests/deploy/test_shop_doujinshi_entry.py`, one world (the `doujinshi`
      fixture's `want` and `pending` copies, both on market cards), WebKit with
      an iPhone viewport, `page.clock.install()` for the 8 s: "Put back from the
      bar online", "A second mark replaces the bar", "The bar stays while it has
      focus", "The bar goes by itself", "Clear of the scan button and the home
      indicator" (bounding boxes of `#undo-bar` and `#scan-fab`, and the
      button's box), then offline: "Put back from the bar offline". Add the "Not
      shown for a mark in 検索" assertion to `test_undo_bought`, where circle
      browsing already marks a copy bought. Run the file alone
      (`STACK_WORKERS=1`): it fails on the missing `#undo-bar`.
- [x] 2.2 **The bar (D1–D8).** `index.html` `#undo-bar` (status line and
      button); `shop.css` its position (D6); `entry-form.js`: `markBought`
      returns whether it queued, `openBoughtSheet(row, { onMarked })` calls it
      on confirm (D4); `app.js`: `showUndoBar` / `hideUndoBar` beside
      `showRecorded`, the timer with its pause and restart (D2), replace and
      re-announce (D3), the visually hidden title and focus after the tap (D5),
      hide in `showPanel` (D7), the card handler passing `onMarked`, the bar's
      button calling `unmarkBought`; `i18n.js` `undoBar.done` in ja and en (D8);
      `mise run shop:version`. 2.1's test passes. Red check: disable only the
      `onMarked` call in the card handler, marked `// DISABLED FOR RED CHECK`,
      see "Put back from the bar online" fail, restore, and grep for the marker.
- [ ] 2.3 Post D8's label to #423 (by the dispatching session, from the
      implementation report: no GitHub request from the implementer).

## 3. Verify

- [x] 3.1 The changed stack file alone (`STACK_WORKERS=1`);
      `uv run --locked pytest -q`; `mise run check`;
      `mise exec -- openspec validate undo-bar --strict`.
- [x] 3.2 A scenario → test table below, for all 7 scenarios.
- [x] 3.3 deploy/README: a phone check step for the owner (online and offline:
      mark a card bought, tap the bar; mark one, let it go; VoiceOver hears
      「購入済みにしました」), naming cards by title as the screen shows them.

## Scenario → test

| Spec                | Scenario                                        | Test                                             |
| ------------------- | ----------------------------------------------- | ------------------------------------------------ |
| client/shopping-pwa | Put back from the bar online                    | `test_shop_doujinshi_entry.py::test_undo_bar`    |
| client/shopping-pwa | Put back from the bar offline                   | `test_shop_doujinshi_entry.py::test_undo_bar`    |
| client/shopping-pwa | The bar goes by itself                          | `test_shop_doujinshi_entry.py::test_undo_bar`    |
| client/shopping-pwa | The bar stays while it has focus                | `test_shop_doujinshi_entry.py::test_undo_bar`    |
| client/shopping-pwa | A second mark replaces the bar                  | `test_shop_doujinshi_entry.py::test_undo_bar`    |
| client/shopping-pwa | Clear of the scan button and the home indicator | `test_shop_doujinshi_entry.py::test_undo_bar`    |
| client/shopping-pwa | Not shown for a mark in 検索                    | `test_shop_doujinshi_entry.py::test_undo_bought` |
