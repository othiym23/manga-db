# Design: shop-card-edit (stub until Gate 2)

This file is a stub, as the full path calls for at Gate 1. The brainstorm after
Gate 1 replaces it.

## Decided by the proposal (pending Gate 1)

- **Writes.** Status uses the existing queued `status` write: a compare-and-set
  on `個別資料.status`, with the cart's settle and attention rules. メモ and
  成人指定 each get a new queued write with a compare-and-set on the old value.
  A discovered `pending` copy uses the queued `triage` write
  (`decide_candidate`).
- **No migration.** The existing grants allow the owner to update
  `個別資料.status`, `個別資料.notes` and `同人誌.成人指定`.
- **Read-only.** `in cart`, `purchased` and the owned statuses are shown in the
  editor but not changed there.

## Open for the design (Gate 2)

- **The editor's form.** A bottom sheet, a dialog, or the card expanding in
  place. Where status, メモ and 成人指定 sit, the save model (immediate per
  control, or one save), and the iPad split. A Claude Design consult is likely
  here.
- **Taps.** Which parts of a card open the editor; how a tap is told apart from
  a scroll, or from a redraw that shifts the list (#457); keyboard access, and
  where focus goes.
- **Undo.** Whether a status edit goes through the undo bar (undo-bar), and how
  undo interacts with the compare-and-set.
- **Settling.** The new writes' local re-apply and settle-on-refresh rules
  (sync.js `REAPPLY`, `SETTLED`), and how they show in 要確認.
- **The list.** How the list redraws when a card leaves it, and the wording of
  the announcement.
- **Successors.** `release_pending_copies` makes the next volume `want` or
  `queued` from the nearest earlier one, so a status edit changes how a later
  volume is released. Say so in the design; no code change.
