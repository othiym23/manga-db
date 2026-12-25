# Proposal: shop-card-edit

Change issue: #537. Full path (Gates 1–3 separate).

## Why

Once 新刊 has decided a volume, no view in the shop can change its status again.
On 2026-12-24 the owner wanted SPY×FAMILY vols 1 and 3–5 moved from 購入保留中
to 買いたい, and the change had to be made in the database by hand. Before the
trip (Comiket 109), the owner wants to tap a card and change whatever the app
can change safely as it is configured today.

## What Changes

The inventory behind this proposal is in the change issue's comments: each card,
each write the shop makes, the schema's rules, and what the loader and the
worker overwrite.

- **A tap on a card opens its editor.** This covers a book copy's card on the
  shopping list, in 検索 and on a scan result, and a 同人誌 copy's card on the
  market list and in 検索. The cover and the mark keep opening full size, and
  the card's buttons keep their own actions.
- **Status.** The editor moves a copy among 買いたい (`want`), 購入保留中
  (`queued`) and 調査中 (`research`), and, for a book, 長期品切れ
  (`out of print`). It uses the shop's existing status write: offline through
  the write queue, and only if the copy still has the status the card showed. A
  copy changed elsewhere goes to 要確認 unchanged, as a cart tap does. No
  migration is needed.
- **Statuses the editor shows but doesn't change:**
  - **`in cart`:** the device remembers the copy's earlier status for the cart,
    so the copy has to come out of the cart first (#248).
  - **`purchased` and the owned statuses:** the purchase flow owns them.
- **A discovered `pending` copy** (from discovery) gets its status as a 新刊
  decision, exactly as in 新刊, so that decision is recorded.
- **A `pending` copy loaded from Airtable** (#310) takes a plain status
  change. 新刊 refuses those copies, so today nothing can move them.
- **メモ.** The editor edits the copy's note (`個別資料.notes`), and a card
  shows its note when it has one. The note is already in both of the shop's
  snapshots but has never been shown. This needs a new queued write: offline,
  and only if the note is still the text the editor showed. No migration is
  needed.
- **成人指定.** The editor changes a 同人誌's adult designation. The loader
  keeps owner edits to it, and changing it clears the "unchecked" mark that the
  load set. The cover's blur follows the new value at once. This also needs a
  new queued write, and no migration.
- **A card that leaves its list.** When an edit takes a copy off the list on
  screen, the card leaves, and the app says where it went. For example, a
  `queued` 同人誌 is no longer on the market list.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: adds the card editor and its three fields (status,
  メモ, 成人指定). The cart, the write queue and the image tap keep their
  requirements; the new ones sit beside them.

## Impact

- **Code:**
  - `app/shop/`: lists.js (cards), search.js, scan.js, app.js (the tap
    handling), sync.js (two new queued writes and their settle rules),
    index.html, shop.css and i18n.js (new labels).
- **Tests:** stack tests in `tests/deploy/test_shop_stack.py`, and unit tests in
  `tests/app/`.
- **Schema:** none. The existing grants already allow the owner to update
  `個別資料.status`, `個別資料.notes` and `同人誌.成人指定`.
- **Loader:** none. Edits made in Postgres survive re-runs ("Re-runs keep edits
  made in Postgres"). #324 would widen the loader's take-over to discovered
  `want` and `queued` copies. If it lands, it has to keep a status set in this
  editor (comment on #324).
- **Deploy:** `deploy:sync` only.
- **ADRs and docs relied on:**
  - ADR-003, the trip-first roadmap;
  - ADR-005, migrations as the source of truth (none needed here);
  - `docs/domain/glossary.md` for 個別資料, 同人誌 and 成人指定.
- **Japanese identifiers:** none new. The labels reuse the glossary's
  terms: 個別資料, 同人誌 and 成人指定, plus the status names the app already
  shows (買いたい, 購入保留中, 調査中, 長期品切れ) and メモ.

## Non-goals

- **Volume and work fields** (title, 巻次, 版表示, edition type, 出版社,
  シリーズ, ISBN). They are natural keys shared by every copy of the volume, and
  the loaders and the discovery worker own them.
- **A 同人誌's title, circles and event.** Together they make its access point,
  its natural key. Changing them safely needs an RPC that recomputes the key and
  resolves collisions.
- **Condition, priority and price expectation.** No column holds them today.
- **Location** (`physical_item_details`). It describes owned copies, which no
  shop card shows.
- **An add's note.** The shop can't update `shop_add` directly, so this needs an
  RPC. Answer 4 below decides whether it's filed instead.
- **Purchases and owned statuses.** The purchase flow and the undo bar keep
  them.
- **Editing many cards at once** (#270).

## Owner questions (Gate 1)

1. **Which fields?** Recommended: status, メモ and 成人指定, all without a
   migration. The other choice is status only: fastest before the trip, with
   メモ and 成人指定 filed for later.
2. **A `queued` 同人誌 leaves the market list.** The market lists only want, in
   cart and pending 同人誌. Recommended: the card leaves, the app
   says 「購入保留中にしました（検索で表示されます）」, and the undo bar can put
   it back. The other choice: the market also lists 購入保留中 同人誌 in their
   own group at the bottom.
3. **A discovered `pending` copy, edited from a card** (a scan result, or
   検索). Recommended: the choice counts as a 新刊 decision, as in 新刊. The
   other choice is to show the status read-only and send the owner to 新刊.
4. **An add's note.** Recommended: leave it out and file an issue, since it
   needs an RPC and a migration. The other choice is to include it.
5. **#324.** Recommended: comment there that a take-over must keep a status the
   owner set. The other choice is to leave #324 alone until it's designed.

Design (Gate 2) covers the editor's form: a sheet or an inline expansion, where
each control sits, the undo bar, and how a tap is told apart from a scroll on
iOS (#457). A Claude Design consult is likely there.
