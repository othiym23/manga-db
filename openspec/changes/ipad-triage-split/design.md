# Design (pre-design, for Gate 2): ipad-triage-split

This is a stub written at Gate 1. It lists what the proposal already settles and
what the design must decide. The design is brainstormed after Gate 1 and
replaces this file, with the alternatives it rejects.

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

## Settled at Gate 1

- What the proposal's What Changes and the owner's answer (2026-12-23) say. The
  rest follows the owner's answers to its questions.

## For the design to decide

- **Two forms of a candidate:** a row template beside the card, or one element
  restyled by the split. Which keeps the decision handler, the folds and the
  press guard working in both.
- **The choice:** where it lives (by copy id), how `draw()` keeps it and the
  scroll position, and how it is found again after a reload.
- **The pane:** a candidate's detail drawn fresh, or the card moved into it. For
  a 要確認 item, the `adds.js` card shown in the pane. The pane must not be
  redrawn under a press (#457's mechanism).
- **The split width,** as a CSS media query and its matching `matchMedia` in the
  script, and what happens on a change across it.
- **The header and the scan button** in the split: over the list pane, as the
  boards draw it, or across both panes.
- **The keys** for ↑/↓ and for each decision, checked against the iPad's own
  shortcuts with a hardware keyboard, and how a key's repeat is ignored.
- **The stack tests' default width** (proposal question 1).

## Risks / Trade-offs

- [A second rendering doubles what a later 新刊 change must touch] → The design
  weighs one element with two styles against two templates.
- [iPadOS keyboard behaviour read from docs is a guess] → The keys are checked
  on the owner's iPad before Gate 4.
