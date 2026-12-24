# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec delta is the
authority, so if a task and the delta disagree, fix the task. Scenario names are
the delta's `#### Scenario:` titles.

No migration, no NDL request.

## 1. Gate

- [x] 1.1 Owner approves the proposal, spec delta, design and tasks together,
      answering owner questions 1–3.

## 2. Implementation (red first)

- [x] 2.1 **Stack tests, red.** Extend the existing tests rather than building
      new worlds, in `tests/deploy/test_shop_stack.py`, WebKit:
  - **The board (390×844):** a new `test_board_reads_at_a_glance`, one world:
    "Receipt number and plan share a row" (bounding boxes), "The date reads in
    the app's language" (both languages; `page.clock` fixed at 2026-12-24
    22:21:11 Asia/Tokyo, a store in Japan), "A time chosen in the picker" (set
    the hidden input's value, dispatch `change`, check the text and the recorded
    `purchased_at`), "No plan, no 編集", "A line reads like a card" (a copy with
    a stored 書影 and mark in the world: the line's `img` sources are
    the 書影 and the mark, not Amazon; computed font weight and size of `.isbn`
    against `.title`), "An ISBN-only line keeps Amazon's cover", and "The remove
    button" (computed border width and `text-decoration`).
  - **`test_plan_form`:** "The sheet leaves the board in place" (the first
    line's box before and after), "Closing keeps the board" and "One deletion
    note".
  - **`test_purchase_list`:** "Statuses don't look like links" (computed colour
    equals `--muted`), "An open purchase without a box" (computed border width 0
    and a background unlike the list's), "One status line" and "No status
    captured at recording".

  Run the file's changed tests alone (`-k`, `-n 1 --dist loadfile`): each fails
  on today's markup.

- [x] 2.2 **The board (D1–D5).**
  - `index.html`: the board head's grid, the 日時 text, no `step`, the line
    template's order.
  - `shop.css`: the rows, the line type, the remove button.
  - `cart.js`: 編集's `hidden`, the 日時 text and `showPicker()` with its
    `focus()` fallback, the copy line's cover and mark through lists.js's
    exported `addImage`.
  - `i18n.js`: the date format.
  - The board tests in 2.1 pass.
  - Red check: disable only the stored-書影 choice for board lines (Amazon
    always), marked `// DISABLED FOR RED CHECK`; see "A line reads like a card"
    fail; restore it, and grep for the marker.
- [x] 2.3 **The plan sheet (D6).** `#plan-form` into `<dialog id="plan-sheet">`;
      open and close in `cart.js`; one `planBlankDeletes` note, in ja and en;
      the `visualViewport` scroll. `test_plan_form` passes, as does the rest of
      the file's plan tests (`test_plan_fees`).
- [x] 2.4 **The purchase list (D7).** `shop.css` status colour and detail
      border; `purchases.js` the trail; remove the unused `atRecording` and
      `nowStatus` keys. `test_purchase_list` passes.
- [ ] 2.5 `mise run shop:version` (done). Post the new and changed labels to
      #423 (the dispatching session, from the report: no GitHub request from an
      implementer).

## 3. Verify

- [ ] 3.1 The changed tests, then `STACK_WORKERS=1 mise run check:stack`;
      `uv run --locked pytest tests/app -q`; `mise run check`;
      `mise exec -- openspec validate shop-checkout-polish --strict`.
- [ ] 3.2 A scenario → test table in the PR, for all 14 scenarios.
- [ ] 3.3 Gate 4 on the iPhone, after `deploy:sync`:
  - 日時 reads in Japanese, and a tap opens the picker;
  - the plan sheet with the keyboard up: the focused field and the open 対象の店
    list stay visible;
  - a board line with a stored cover;
  - 購入履歴's statuses.
- [ ] 3.4 Archive with `/opsx:archive`.
