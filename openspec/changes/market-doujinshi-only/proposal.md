# Proposal: market-doujinshi-only

**Light path** (docs/workflow.md § The light path): the proposal, the spec
delta, a short `design.md` and `tasks.md` are approved together at one gate. No
`plan.md`. The owner chose the light path on 2026-12-23. No schema change, no
NDL request.

## Why

The shop's 即売会 (market) preset lists every `want` and `out of print` book
before the 同人誌 (`PRESETS.market` in `app/shop/lists.js`; `renderList` draws
the books' 出版社 groups, then the サークル groups). At Comiket 109 the owner
would have to page past the whole want list to reach the 同人誌, which are what
a comic market sells. The trip starts about 2026-12-25.

## What Changes

The owner's decisions, 2026-12-23:

- **The market lists 同人誌, not wanted books.** It keeps the wanted and
  `pending` 同人誌 grouped by サークル, as doujinshi-entry left them.
- **`out of print` moves to the used bookstore preset.** The owner uses that
  preset at Mandarake, Nakano Broadway and other otaku goods stores as well as
  BOOK-OFF, where out-of-print books turn up; a comic market rarely has them. A
  同人誌 that reappears at an event is a new printing. Example: 「雪子画集 ma
  chérie」 (Gentosha, with an ISBN) is a book, so it is listed at the used
  bookstore, and at a show title search still finds it.
- **Copies `in cart` stay listed at the market, books included,** keeping the
  rule that a cart copy shows in every preset: a circle may sell its commercial
  books. Proposed for the gate: the cart books come first, in one group headed
  「カゴの中」, above the サークル groups (design D2).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: "Presets per kind of shopping" is replaced by "Shopping
  presets, the market for 同人誌" (REMOVED plus ADDED). The used bookstore
  preset gains `out of print`; the market lists only cart books (in their own
  group) and the 同人誌. "Out of print only at the market" becomes "Out of print
  at the used bookstore", and "Committed copies never listed" no longer expects
  the market to list a `want` book.

**Why replaced, not MODIFIED:** `openspec validate` (1.13.2) refuses a MODIFIED
block that drops a current scenario by name, and archive refuses it too
(`diffScenarioNames`), so a reworded scenario title can't go through MODIFIED.
take-ndl-turns-and-resume-lookups replaced a requirement for the same reason.
The rest of the text and every other scenario are carried over unchanged.

**Overlap:** doujinshi-entry (active; part one merged as #479) MODIFIES "Presets
per kind of shopping". The new requirement is written from doujinshi-entry's
text, so it keeps that change's `pending` 同人誌 and its scenario "An announced
同人誌 at the market". Archived in either order, nothing is lost silently
(docs/workflow.md § Two changes modifying one requirement):

- doujinshi-entry first: its text lands, then this change removes it and adds
  the new requirement, which already carries it.
- this change first: doujinshi-entry's archive fails, because the requirement it
  MODIFIES is gone. Its MODIFIED block for presets is then dropped from its
  delta before it archives.

## Impact

- `app/shop/lists.js`: `PRESETS`, and `renderList`'s market cart group.
- `app/shop/i18n.js`: no new label; the group's heading reuses `status.in cart`
  (「カゴの中」 / "In cart").
- `app/shop/app.js` (`renderList`, lines 593–598): unchanged, unless the gate
  changes D4 (the filter).
- Tests: a new bun test `tests/app/test_shop_lists.py`; stack tests in
  `tests/deploy/test_shop_stack.py` and
  `tests/deploy/test_shop_doujinshi_entry.py` that expect books at the market
  (tasks.md).
- `mise run shop:version` for the new app files.
- No schema, loader, deploy or server change.
