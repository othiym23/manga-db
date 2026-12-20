# Design: purchase-transaction-number

Stub for Gate 1 (docs/workflow.md step 1). Step 2 replaces it with the design
from brainstorming, once the owner has approved the proposal and answered its
questions.

## Decisions already made

- **No table change.** `購入.store_transaction_id` and `購入_natural_key`
  (`UNIQUE NULLS NOT DISTINCT (小売店_id, purchased_at, store_transaction_id)`)
  already tell numbered purchases apart; the change is a `record_purchase`
  argument, the board's field and receipts:record's call.
- **A new `record_purchase` signature** in a new migration, with the number last
  and `DEFAULT NULL`, so existing callers (the board's old queued payloads,
  receipts:record before its change, tests) keep working. The deployed migration
  `20261219000200_receipt_details.sql` is not edited.
- **The column stays as ADR-006 §4 tolerates it**; its decomposition belongs to
  the post-trip rework.
- **The spec deltas follow the proposal's recommended answers.** If the owner
  answers otherwise, they are rewritten before Gate 2.

## Open for the design

- Questions 1 to 7 in `proposal.md`.
- Where the cleaning lives: in `record_purchase` (as for a new store's names,
  `20261219000200_receipt_details.sql:1102-1105`) with `normalize(…, NFKC)`, and
  whether the board also cleans it for display.
- How `readAll` omits the key when the field is blank, and how the hold in
  `cart.js` (`clashedTime`) becomes a hold on time and number together.
- How `isTimeClash` (`receipt.js:183-187`) tells a numbered clash from an
  unnumbered one: from the refused payload's number, since the 23505 message
  names only the constraint.
- `_holder`'s query in `scripts/receipts/record.py:535-552` matched on the
  number (`IS NOT DISTINCT FROM`).
- The field's `inputmode` and `maxlength`, and where it sits in `.board-head` on
  a phone.
