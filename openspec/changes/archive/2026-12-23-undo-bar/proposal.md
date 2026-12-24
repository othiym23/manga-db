# Proposal: undo-bar

**Light path** (docs/workflow.md § The light path): the proposal, the spec
delta, a short `design.md` and `tasks.md` are approved together at one gate. No
`plan.md`. No migration. No NDL request.

## Why

Tapping 「購入済みにする」 on a 同人誌's card in the shopping list (the 即売会
preset) takes the card off the list at once, and nothing on screen undoes it.
undo-bought put 「買いたいに戻す」 only in 検索 (circle browsing and title
search). The owner found this on the iPhone check of undo-bought on 2026-12-23
(#482): the list is where a mistaken tap happens at Comiket 109 (2026-12-29 to
31), so the undo belongs there too (#491).

## What Changes

- **An undo bar** after 「購入済みにする」 on a shopping-list card: 「購入済みに
  しました」 with a 「買いたいに戻す」 button, at the bottom of the screen, left
  of the scan button and clear of the home indicator, for 8 seconds (design D2,
  D6).
- Tapping 「買いたいに戻す」 runs undo-bought's undo for that copy, so it works
  offline too, where it drops the unsent mark (D5 of undo-bought).
- One bar at a time: a second mark replaces it, and the bar then undoes the
  latest mark (D3).
- Announced by VoiceOver as a polite status; its timer pauses while it has focus
  or a finger on it (D2, D5).
- The undo in 検索 stays as it is.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: ADDED "A card marked bought is put back from the undo
  bar".

ADDED, not MODIFIED: no current or pending requirement says the list has no
undo, or that there is no toast. "No toast" is only undo-bought's design D1 and
a proposal non-goal, which this change supersedes for the card path (design.md
Context). **Archive order:** doujinshi-entry (adds 「購入済みにする」), then
undo-bought (adds 「買いたいに戻す」), then undo-bar, so the main spec holds
each requirement before the one that builds on it. No requirement is modified by
two changes, so docs/workflow.md § Two changes modifying one requirement does
not apply.

## Non-goals

- A bar after a mark made in 検索: there the row's button flips to
  「買いたいに戻す」 under the finger (design D4).
- A bar after the entry form's "use the held one", or after any other action (a
  general undo or toast system).
- Undoing a mark after the bar has gone: that is 検索's 「買いたいに戻す」.
- Any server or schema change: the undo is undo-bought's.

## Relies on / affects

- ADRs: none new. Nothing here outlives the change as an architectural decision.
- openspec/changes/undo-bought/design.md D1 (no toast: superseded for the card
  path), D3 (`unmarkBought`), D5 (offline drop under the sync lock), D6.
- openspec/changes/doujinshi-entry/design.md D12 (「購入済みにする」).
- openspec/specs/client/app-design: "Every control has a 44 px tap area", "Every
  string has both languages", "A label stays on one line".
- openspec/specs/client/shopping-pwa: "Scanning starts from a floating button"
  (the bar keeps clear of it).
- docs/domain/glossary.md: 買いたい (`status.want`), 購入済み
  (`status.purchased`). No new Japanese identifier.

## Impact

- `app/shop/index.html` (the bar), `shop.css` (its position), `app.js` (the card
  handler shows it; timer, focus, panel change), `entry-form.js`
  (`openBoughtSheet` reports a mark), `i18n.js` (one label),
  `mise run shop:version`.
- Tests: one stack test in `tests/deploy/test_shop_doujinshi_entry.py`.
- Deploy: `deploy:sync` only.
