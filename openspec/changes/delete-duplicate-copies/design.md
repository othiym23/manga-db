# Design: delete-duplicate-copies

Stub until Gate 1. Step 2 replaces it.

## Decided so far

- The check and the deletion are database functions, and the deletion repeats
  the check in its own transaction. The app's view of the list can be old.
- Only an unbought copy is deleted, so no purchase line ever has to move.
- The deletion goes through the app's write queue with an operation id, like
  every other write. Only the check needs a connection.

## Open for the design

- One function or two, and how much `dismiss_discovered` (which already deletes
  a copy and its unused volume) can share.
- Whether the functions run with the owner's rights. The worker's ISBN guard,
  the シリーズ triggers and the loader's ledger each limit who may write what.
- How ISBNs move: `体現形.isbn` is unique, so the old row gives it up first.
  When a third copy still uses the old row, the ISBN has to stay there.
- What the loader does when a kept volume's ISBN no longer matches its Airtable
  record, and what its report says.
- How titles are compared. The worker, the loader and the receipt matcher each
  have a normalizer in Python, and this one runs in SQL.
- The layout of the comparison sheet at 320 px, and the English labels (#423).
- Open review findings on `edit.js`, `sync.js` and `lists.js`: which to fix
  here.
