# Design (pre-design, for Gate 2): ipad-triage-split

Gate 1 was approved on 2026-12-23. This stub records the owner's answers and
what the design must decide. The design is brainstormed for Gate 2 and replaces
the rest of this file, with the alternatives it rejects.

## Context

See `proposal.md` (Why, and the boards). What the code holds today:

- **One rendering of a candidate.** `triage.js` clones `#candidate-card` for
  every candidate, with its four buttons, and wires them by one delegated click
  handler on `#triage-list`. Folds draw their cards on first opening. `draw()`
  replaces every group on each load; open folds are re-opened and their cards
  redrawn.
- **The press guard** (`press.js`, triage-robustness D1) owes a list redraw
  while a press is in progress on `#triage-list`. A decision bumps `loadToken`
  so a load in flight draws nothing (D2).
- **要確認's items** are drawn by `adds.js` (`renderAdds`, `renderVariants`),
  with in-card forms: the 出版社 rows, the work search and the new-著作 form.
- **Layout:** `body` is capped at 40rem, and `shop.css` has no width media
  query. The header and the scan button are the app's, not 新刊's.
- **The remembered view** is in `localStorage` (`shop.view`, triage-robustness
  D4). The sort is a `prefs` record (`triageSort`).
- **The stack tests** run at Playwright's default 1280 × 720 unless a test sets
  a width.

## Constraints

- **Browser floor: Safari 16.** Owner's device: 12.9″ iPad Pro, 1st gen;
  iPadOS 16. That model stops at iPadOS 16, so every CSS and JS feature the
  design uses must work in Safari 16. Gate 2 checks each one.

## Gate 1 answers (owner, 2026-12-23)

The owner took every recommendation in the consolidated list, which merged
Claude Code's questions with two rounds from Claude Design. The hardware
keyboard was answered before Gate 1 (proposal § "The owner's answer").

1. **The split threshold: 1100 CSS px, by window width,** so every landscape
   iPad splits (mini 1133, 11″ 1180–1194, 13″ 1366) and every portrait one stays
   one column. 1000 px would have split a 12.9″ iPad Pro held portrait (1024
   px). The owner's 12.9″ iPad Pro is 1366 px landscape and 1024 portrait.
2. **The list rows:** compact, with no buttons; folds open in place.
3. **The detail pane:** a large cover, every field, and the four actions at its
   foot. When 新刊 opens, the first item is chosen. An empty list shows
   「候補はもうありません」.
4. **Closed folds:** a closed fold is one item in the order. Choosing it, moving
   onto it with ↓, or landing on it after a decision opens it and chooses its
   first candidate. Each case has a scenario.
5. **要確認 items** (unlinked names, kept adds) are selectable like candidates.
   The pane shows the card `adds.js` draws today. 追加した資料 stays as rows.
6. **After a decision,** the next item is chosen, or the one before if it was
   the last. The same rule applies after linking a name or withdrawing a kept
   add from the pane.
7. **The remembered choice** is kept by the item's id (a copy's, an add's or a
   name's) in `localStorage`. If that item is gone, the next is chosen. A sync
   keeps the choice and the scroll position.
8. **Turned to one column with an item chosen,** there is no pane, so the chosen
   card is scrolled into view, and the column otherwise works as today. Turning
   back restores the split with the same choice.
9. **No rule that other views keep their layout** at any width: it would block
   会計's two columns later. The scenario pinning today's one-column views
   stays.
10. **What the owner already owns of the work** (「1–5巻 所蔵」) is a non-goal
    here; see #477.
11. **The full path:** design and plan gates.

## To be designed at Gate 2

- **Two forms of a candidate:** a row template beside the card, or one element
  restyled by the split. Which keeps the decision handler, the folds and the
  press guard working in both.
- **The choice:** how `draw()` keeps it and the scroll position, and how it is
  found again after a reload.
- **The pane:** a candidate's detail drawn fresh, or the card moved into it. For
  a 要確認 item, the `adds.js` card shown in the pane. The pane must not be
  redrawn under a press (#457's mechanism).
- **The split width,** as a CSS media query and its matching `matchMedia` in the
  script, and what happens on a change across it.
- **The header:** whether it spans both panes or sits over the list pane, as the
  boards draw it; and where the scan button goes.
- **The list pane scrolling on its own,** and what that does to the sticky
  headings' offsets and to pull-to-sync.
- **The keys:** the choices themselves, checked against the iPad's own shortcuts
  with a hardware keyboard. Decision keys stay off Space and Return, which
  activate a focused button. A key's repeats are ignored (`event.repeat`).
- **The stack tests' default width:** Playwright's 1280 × 720 is past the split
  width.

## Risks / Trade-offs

- [A second rendering doubles what a later 新刊 change must touch] → The design
  weighs one element with two styles against two templates.
- [iPadOS keyboard behaviour read from docs is a guess] → The keys are checked
  on the owner's iPad before Gate 4.
