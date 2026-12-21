# Design: shop-purchase-list

Light path: this short design is approved together with `tasks.md` (Gates 2 and
3 as one approval), and there is no `plan.md`. Gate 1 was approved on
2026-12-20, with the owner's answers in `proposal.md`. The trip leaves about
2026-12-25, so the change is `pre-trip`.

## Rebased onto main at b912845f

Gates 2 and 3 were approved on 2026-12-20 against affda705, on 4b82a1ac. The
branch was then rebased onto `main` at b912845f, which holds #355 (tax rates,
brought home), #316 (receipt and member numbers) and the receipt-details
archive. The rebase had no conflicts (the branch held only this folder). It
changes these decisions:

- **D1, the migration's number.** The last migration on `main` is
  `20261221000400_purchase_transaction_number.sql`, and no other change in
  flight has a migration. The view's migration takes the next free slot,
  `20261221000500_shop_purchase_line.sql`, not `…000700`, so that a later
  change's migration does not sort before one already deployed
  (`supabase db push` refuses that without `--include-all`).
- **The Migration Plan's step** is step 22 of `deploy/README.md`, after step 21
  (Receipt numbers).
- **D7, a queued purchase's status.** #355 has merged, so `brought_home` is in
  the payload, and `entryRow` derives a status from it (「持ち帰り済み」 when
  true, 「持ち帰り中」 when false; none for an entry queued by an older app).
  The owner (2026-12-20) wants it seen: a queued, sent or refused row shows its
  status beside its mark, so the status is remembered and updated once the books
  are home. This reverses the earlier "mark in place of the status".
- **The receipt number (#316).** `receiptNodes` already prints a queued or
  refused purchase's `store_transaction_id` as 「No. n」, and keeps doing so
  after it moves to `purchases.js`. `purchase_summary` does not carry the
  number, and this change does not alter that view (approved scope), so a
  recorded row shows none. Adding it is a follow-up, if wanted.
- **Line numbers** in Context refer to 4b82a1ac; the functions they name are
  unchanged in substance on b912845f.

## Implementation notes

Small departures from the design, found while building it:

- **`purchaseRows` is in its own module, `purchase-rows.js`.** `purchases.js`
  draws the rows and takes `receiptNodes`, which needs `cache.js`, `lists.js`
  and `cart.js`; none of those loads in bun (they touch IndexedDB or the DOM as
  they load), so the pure function could not share their module and stay
  testable. `purchase-rows.js` imports only `receipt.js`, as D5 asked.
- **`storeZone` and `deviceZone` moved from `cart.js` to `receipt.js`**, so the
  rows can read a store's clock in bun. `cart.js` re-exports both, so no caller
  changes.
- **The dismiss button reads 「消去」, not 「削除」.** The controller ruled that
  the app's existing wording (`i18n.js`, `dismiss`) stands, so D6 and task 6.2
  say 「消去」. Context and the Gate 2 calls keep the older wording where they
  record what was approved.

## Gate 4 changes

The owner tried the deployed app on the phone on 2026-12-20 and asked for eight
fixes (#354; tasks group 8). Item 5 (sync: no flicker, an open purchase stays
open) needs nothing. The decisions:

- **G1. A row's layout (item 1).** The summary is a column: the store (bold),
  with a queued, sent or refused row's mark at its right (this line may wrap
  with a long store name); then `.summary-line.first` with the time and the
  total pushed to the right; then `.summary-line.second` with the tax, the
  discounts and the status, at 0.85 em with tight gaps. Line 2 never wraps
  (review M6): with four-digit amounts in English at 320 px it is about as wide
  as the line. The status keeps its full width (`flex: none`), because
  持ち帰り中 and 持ち帰り済み differ only at the end (re-review); the tax and
  the discount give way with an ellipsis instead, each with its full text in a
  `title` and in the DOM for VoiceOver. `_assert_two_lines` checks the status is
  never clipped, on a 持ち帰り中 and a 持ち帰り済み row with four-digit tax and
  discount. A value left out is no element, so it leaves no gap; a row with none
  of its values has no second line. The ⚠ warning of a total that differs stays
  on a line of its own below, since it is long and rare (old Airtable receipts).
  Checked at 320 and 390 px in both languages.
- **G2. A tap that doesn't open a row (item 2).** **Cause:** every redraw
  replaced every row's element, including the one under the owner's finger, even
  when nothing in it had changed. A sync redraws the list at least twice
  (`changed()` after the snapshot refresh, then `renderQueue` after the pass),
  and while an add waits for the worker (the owner's 「要確認の追加 5」) a sync
  runs every 30 s. A tap that spans a redraw began on an element that is gone by
  the time it ends, so it opens nothing, or opens the old element just as it is
  swapped out (the flicker). Evidence: an instrumented atomic `click()` during a
  redraw, in Playwright's WebKit, ran its `toggle` before the swap
  (`clicked, toggle-old, replace`), so the first hypothesis, `openKeys` read
  before the toggle, does not hold for recorded rows (their build has no task
  between the read and the swap); a `<details>` toggled twice by a click handler
  is ruled out (the list's one click listener acts only on 「ボードに戻す」 and
  「消去」); and a redraw left an open row empty for a moment (0 lines) until
  its new element's `toggle` drew them. How iOS drops a tap whose element is
  replaced mid-gesture cannot be emulated in Playwright (its tap is atomic), so
  the phone check at Gate 4 confirms it. **Fix:** `renderPurchases` keeps the
  element of a row whose key is unchanged (`drawnFrom`): the language (a summary
  can read the same in both, its detail not), the summary's markup, the row's
  data (an outbox entry's payload and meta, not its `attempts` and `last_error`,
  which change on every failed pass), and for a queued, sent or refused row its
  receipt's text, drawn with the row, since it names copies and the plan from
  the snapshot (review I1, M4, M5). It first removes the elements no longer
  listed, then moves only what is out of place, so kept rows after a departed
  one stay attached (review M3); a changed row's new element opens as its old
  one is open in the DOM at that moment (so a tap whose `toggle` has not run yet
  is kept). **Pinned by** `test_purchase_list` (`REDRAW_KEEPS`): after
  concurrent redraws, both rows are the same elements, the open one still open
  with its line (red before the fix: `same: [False, False]`, `lines: 0`); after
  a made-up departed row at the top, none of the kept rows was detached (red
  with removal last: `detached: 2`); and a row whose summary reads the same in
  both languages (no status, tax, discount or warning) shows its open detail in
  English after the switch.
- **G3. Navigation (item 3).** The bottom bar is gone. 検索 and 会計 are menu
  entries between 買い物リスト and 購入履歴, marked `aria-current="page"` like
  them. Scanning starts from `#scan-fab`, a round button 3.5 rem (59.5 px)
  across, the pastel `--primary`, at the bottom right, `1rem` above
  `env(safe-area-inset-bottom)` and inside `env(safe-area-inset-right)`. Its
  icon is an inline SVG barcode (`aria-hidden`); its name is `aria-label` from
  i18n's `scan` (スキャン / "Scan"). It calls `scanInto(null)` and shows the
  scan view, as the bar's スキャン did. It is **hidden** on the sign-in views
  (as the bar was) and **on the scan view**: there it would sit over the
  camera's preview and the ISBN row, and it would only reopen the view it is on.
  The scan view is left through the menu (any view), which replaces the bar's
  "tap the pressed button again to go back to the list". It **stays** on the
  list, 検索, 会計 and 購入履歴 (owner, 2026-12-20, replacing the first plan to
  hide it where it collides): it floats on its own layer, fixed, above the views
  (`z-index` 2, over the content), and may cover what is beneath it while the
  page scrolls. The views share one scroll container, the document, whose bottom
  padding is the button's size, two gaps and `env(safe-area-inset-bottom)`, so
  at the end of any view, the
  会計 board's bottom controls and the purchase list's last row included, the
  last control scrolls clear of it. `test_isbn_not_truncated_320px` pins it on
  the board at 320 px: scrolled to the end, neither the board's last control nor
  the credit line under every view intersects the button (the footer alone keeps
  the board's last control clear, so the credit line is what fails without the
  padding). The sticky header is a stacking context, so the ☰ menu inside it
  paints over the button only if the header does: the header's `z-index` is 3
  (review I2; the first version had 1, and the menu's own 3 ranked only inside
  it). `test_language_toggle` checks it in a 390 × 320 viewport, where the open
  menu reaches the button: the element at the button's centre is the menu.
  Tapping the button hides it, so focus goes to the scan view's heading (not the
  ISBN field, whose keyboard would cover the camera; review M7).
  The 会計 board's own 「＋ スキャンして追加」 still scans onto the board; the
  floating button always looks a volume up.
- **G4. An open purchase set off (item 4).** `.purchase-detail` is drawn on
  `--card` with a `--line` border and the control radius, so its lines are a
  panel whose end is visible: `#ffffff` on `#f6f5f2` in the light theme,
  `#1c1c1f` on `#111113` in the dark one. No new colour.
- **G5. No title (item 6).** A line whose title is unknown (an ISBN-only line
  not yet looked up, or any line missing a title) shows 「-」; its ISBN stays on
  its own line, once. It is the same in both languages, so it is a constant in
  `purchases.js`, not an i18n label.
- **G6. Language (item 7).** The toggle `#lang` is replaced by two menu entries,
  `[data-lang="ja"]` 「日本語」 and `[data-lang="en"]` "English", each with its
  own `lang` attribute and always in its own language (`LANG_NAMES` in
  `i18n.js`). `applyLabels` marks the active one `aria-current="true"`, drawn
  like the current view (the accent text colour, semibold). Choosing one sets
  the language, as the toggle did, and closes the menu; choosing the active one
  changes nothing. Both entries show on the sign-in forms too, where the menu
  held the toggle. The `lang` labels ("EN"/「日本語」) are dropped.
- **G7. Tax (item 8).** The purchase list's detail labels the tax with `tax`
  (「消費税」/"Tax"), as its row already did. `taxIncluded` (「うち消費税」)
  stays on the 会計 board (`cart.js`), whose totals are the owner's own entry
  and not what the owner reported.

## Context

See `proposal.md`, Why. The code as it stands on `main` (4b82a1ac):

- **Views and the header.** `index.html` has one header (`h1`, `#offline`,
  `#images`, and a `nav` with `#lang` and `#signout`), then `#app`, which holds
  `#pull`, the outbox row `#queue` (with `#last-sync`), `#attention`, and four
  `data-view-panel` sections: `list` (the home view), `scan`, `search` and
  `checkout`. `showPanel(name)` (`app.js:206`) toggles `hidden` on the panels
  and `aria-pressed` on the bar's three buttons; tapping the pressed one goes
  back to `list`. There is no hash or pushState routing. `#lang` shows on the
  sign-in forms too; `showView` hides `#signout` there.
- **Queued purchases.** `enqueue` (`sync.js`) stores
  `{op_id, kind: "purchase", payload, meta, created_at, …}` in `outbox`.
  `pendingPurchases()` lists them. `receiptNodes(item)` (`app.js:1056`) already
  draws one as a receipt (the store, the time on the store's clock, each line
  through `lineText`, the plan, the total) for `#pending-purchases` and
  `#attention`.
- **The gap after a send.** A pass sends each entry, and `settle(entry)` deletes
  it from `outbox` at once. `refreshSnapshot` runs only after the whole loop. If
  that refresh fails (a dropped connection on a shop floor, or the 15 s request
  bound), the pass ends `offline`: the purchase is on the server, but on the
  device it is in neither `outbox` nor the snapshot until the next good sync.
  `changed()` also redraws between `settle` and the refresh, with the purchase
  in neither place.
- **Refused purchases** move from `outbox` to `attention` in one transaction
  (`toAttention`). `#attention` draws each with `receiptNodes`, 「ボードに戻す」
  (`backToBoard`) and 「消去」 (`dismissAttention`, which confirms first for a
  purchase). `SETTLED` cannot clear a purchase, because the snapshot holds no
  `購入`, so a refused purchase stays until it is dismissed.
- **The snapshot** (`cache.js`): `SNAPSHOT_SOURCES`, each read whole in pages of
  1000 on a stable `order`, and written in one transaction by `refreshSnapshot`,
  with sync.js's `OVERLAY` applied in that same transaction.
- **`purchase_summary`** (`20261219000300_purchase_views.sql:279-311`) has one
  row per 購入: `label`, `local_purchased_at` (`timestamp without time zone`, on
  the store's clock), `小売店_id`, `status`, `currency`, `total`,
  `derived_total`, `amount_paid`, `tax`, `discounts`, `settled_*`,
  `effective_rate`, `line_count`, `unpriced_line_count` and `total_differs`. It
  is `security_invoker`. `anon`, `authenticated` and `discovery_worker` lost
  everything on it, and `authenticated` and `service_role` got `SELECT` back
  (same file, 379-386). It has no `purchased_at` instant and no `op_id`.
- **What `authenticated` can read for the line view.** This was checked in the
  migrations, not against a live server:
  - `purchase_line`, `purchase_line_uncatalogued`, `purchase_line_discount` and
    `purchase_line_prior_status` have an explicit `SELECT`
    (`20261219000200_receipt_details.sql:1928-1941`).
  - `purchase_item`, `個別資料`, `体現形`, `巻`, `表現形`, `著作`, `出版社`,
    `同人誌` and `shop_add` have the default grant
    (`20261206001400_api_access.sql`: `GRANT … ON ALL TABLES`, and
    `ALTER DEFAULT PRIVILEGES … TO authenticated` for later tables). No later
    migration revokes it from `authenticated`.
  - `shop_add_purchase` has an explicit `SELECT`
    (`20261215000200_shop_add_processing.sql:11`). `UPDATE` and `DELETE` were
    revoked later; `SELECT` stays. `shop_add_found` has an explicit `SELECT`
    (`20261221000100_shop_add_found.sql:182`).
  - **RLS:** `個別資料` has row-level security. Its policy `owner_full_access`
    lets `authenticated` read every row (`USING (true)`), so a
    `security_invoker` view sees every copy. No other table joined here has RLS.
- **A line** is a copy (`purchase_item`), a bought add (`shop_add_purchase`),
  both once the add is processed, or uncatalogued. `check_purchase_line` holds
  that at commit. Each side table is keyed or unique on `purchase_line_id`, as
  is `purchase_line_prior_status`. A copy is a 体現形's or a 同人誌's
  (`個別資料_target_check`). Airtable's purchases (`scripts/load/purchases.py`)
  have one line per linked copy, with no price and no prior status: about 150
  purchases and up to about 1,500 lines.
- **`体現形_一覧`** left-joins `体現形_シリーズ`, so a 体現形 in two シリーズ
  gives two rows. The line view does not use it (D2).

## Goals / Non-Goals

**Goals:** on the phone, and offline, the owner sees every purchase that is
recorded, queued or refused, each once, newest first, and what each one held.
The list is reached from a header menu that later changes can add to.

**Non-goals** (beyond the proposal's):

- No write to the server from the list.
- No re-record, edit or status change of a recorded or queued purchase.
- No new IndexedDB store or version.
- No single app with top navigation (#356's second half).
- No plan name on a recorded purchase: `purchase_discount_program` is not in the
  snapshot. That is a follow-up, if wanted.

## Decisions

### D1. Migration `20261221000700_shop_purchase_line.sql`

(Superseded: the migration is `20261221000500_shop_purchase_line.sql`; see
"Rebased onto main" above.)

The name sorts after the migrations in flight: #355 (`…000300`), #316 (about
`…000400`) and #297 (`…000500`, `…000600`). Nothing depends on the number. If
this change lands first, renumbering it to the next free slot is fine, as long
as that happens before it is deployed. The migration adds one view, its comment
and its grants. It changes no table and no existing view.

### D2. `shop_purchase_line`: one row per line, joined directly

`CREATE VIEW shop_purchase_line WITH (security_invoker = true)` gives one row
per `purchase_line`, with these columns:

| Column             | From                                                                                                                            |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------- |
| `purchase_line_id` | `purchase_line.id`                                                                                                              |
| `購入_id`          | `purchase_line.購入_id`                                                                                                         |
| `line_number`      | `purchase_line.line_number`                                                                                                     |
| `currency`         | `purchase_line.currency`                                                                                                        |
| `price`            | `purchase_line.price` (NULL: not entered)                                                                                       |
| `discount`         | the sum of `purchase_line_discount.amount`, `0` when it has none                                                                |
| `kind`             | `'copy'` when a `purchase_item` exists; else `'add'` when a `shop_add_purchase` exists; else the `uncatalogued_kind`, as text   |
| `title`            | a copy's `著作.title` or `同人誌.title`; an add's `shop_add.title`, else `shop_add_found.title`; an uncatalogued line's `label` |
| `巻次`             | a copy's `巻.巻次` (NULL otherwise)                                                                                             |
| `出版社`           | a copy's `出版社.native_name` (NULL otherwise), as `体現形_一覧` names it                                                       |
| `code`, `quantity` | an uncatalogued line's (NULL otherwise)                                                                                         |
| `個別資料_id`      | `purchase_item`'s copy                                                                                                          |
| `isbn`             | a copy's `体現形.isbn`, else the add's `shop_add.isbn`                                                                          |
| `status`           | the copy's `個別資料.status` now                                                                                                |
| `prior_status`     | `purchase_line_prior_status.status` (NULL: not captured)                                                                        |

`kind` is `text`, not an enum, because it mixes two vocabularies. Every join is
to a table with at most one row per line (`purchase_item`, `shop_add_purchase`,
`purchase_line_uncatalogued`, `purchase_line_prior_status`), or to a parent by
its primary key, plus one grouped subquery for the discounts. So the view cannot
repeat a line, and a pgTAP assertion pins
`count(*) = (SELECT count(*) FROM purchase_line)`. The view joins `体現形` →
`巻` → `表現形` → `著作` and `体現形` → `出版社` directly, not through
`体現形_一覧`, whose シリーズ join would repeat a line. The Japanese column
names are ones the schema already uses (`巻次`, `出版社`, `個別資料_id`,
`購入_id`), so no glossary row is needed (ADR-008).

The grants are `purchase_summary`'s: `REVOKE ALL ON shop_purchase_line` from
`anon`, `authenticated` and `discovery_worker`, then `GRANT SELECT` to
`authenticated` and `service_role`. `COMMENT ON VIEW` names the spec and this
design.

_Alternatives._ (a) PostgREST embedding from `purchase_line`
(`select=*, purchase_item(…), …`). Rejected: it nests one level per relation,
and a copy's title is four joins away, so the device would rebuild what one view
gives. (b) Lines as a JSON array on a new `shop_purchase` view. Rejected: it is
a second view where one is enough, and rows page more simply than arrays.

### D3. Two snapshot sources, with every purchase

In `SNAPSHOT_SOURCES`, after `shop_add_state`:

- `{ name: "purchase_summary", select: "*", order: "id" }`;
- `{ name: "shop_purchase_line", select: "*", order: ["購入_id", "line_number"] }`.

Both are read with the rest and replaced in the same transaction
(`refreshSnapshot`), with no window and no cap (Gate 1, Q1). Size today: about
150 purchases and 1,500 lines, so the lines take two pages a sync. At about 200
bytes a line, that is about 300 KB a sync, in the pass that already runs. An app
deployed before the migration fails its snapshot on the missing view, which
classifies as `stop`, so every pass ends offline. So **the migration is deployed
before the app** (Migration Plan).

### D4. A sent purchase stays shown until the snapshot holds it

This closes the gap described in Context. For a purchase, `settle(entry)` also
writes the entry under the `prefs` key `sentPurchases` (an object, op id →
entry), in the same transaction that deletes it from `outbox`. `OVERLAY`, which
already runs inside `refreshSnapshot`'s transaction, adds `prefs` to its stores
and deletes `sentPurchases` there.

A pass sends before it fetches, and one pass runs at a time across tabs (the Web
Lock). So every entry in `sentPurchases` when the overlay runs was accepted
before the fetch began, and the rows being written hold it. The purchase moves
from "sent" to "recorded" in one transaction, with no gap and no duplicate, and
the server's rows need no `op_id`.

Nothing else in `sync.js` changes: the outbox, its counts, replay and sign-out's
confirm see the same entries as before. A refused purchase never reaches
`settle`. A `replayed` outcome (a purchase already recorded under its op id)
settles in the same way.

The list reads `snapshot`, `outbox`, `attention` and `prefs` in **one readonly
transaction**, so a render never sees the stores half before and half after a
refresh.

_Alternatives._ (a) Add `op_id` to `purchase_summary`, and drop queued rows
whose op id is recorded. Rejected: it fixes the duplicate but not the gap. (b)
Keep the entry in `outbox`, marked `sent`. Rejected: every reader of the outbox
(the counts, replay, sign-out's confirm, `backToBoard`'s other purchases) would
need to skip it. (c) A new `sent` store. Rejected: it needs an IndexedDB version
bump for one small value.

### D5. The list: three groups, each newest first

(The pure function lives in `purchase-rows.js`, not `purchases.js`; see the
implementation notes.)

A new module, `purchases.js`, has a pure function
`purchaseRows({ recorded, lines, queued, sent, refused, stores })`. It returns
row models in order, with label keys rather than text, so bun can test it
without a DOM:

1. **要確認:** `attention` items of kind `purchase`.
2. **送信待ち:** `outbox` purchases, and the `sentPurchases` entries, which are
   marked 「同期待ち」 (sent, not yet in the snapshot; Gate 2 call 3).
3. **Recorded:** the `purchase_summary` rows.

Within each group, the newest comes first, by instant. A queued entry's instant
is its `payload.purchased_at`. A recorded row's is its `local_purchased_at`,
read on its store's `time_zone` (from the `小売店` snapshot) with
`wallTimeToInstant` (`receipt.js`). Sorting by local time alone would misorder a
US purchase and a Japanese one made on the same day. A purchase with no time
(some Airtable rows) goes last; ties are broken by `id`, descending. With no row
at all, the view shows 「記録された購入はありません」.

### D6. A row and its lines: a `<details>` per purchase

Each purchase is one `<li>` holding a `<details>`. Its `<summary>` is the row:

- the store's name (`storeLabel`);
- the date and time on the store's clock (`YYYY/M/D HH:MM`);
- the printed total in its currency (`formatMoney`), or 「未入力」 when it is
  NULL;
- 「税」 and 「割引」, each only when it is not zero;
- the status label (D7);
- a ⚠ with 「明細の合計と違います」 when `total_differs`.

A queued, sent or refused row shows its mark (「送信待ち」, 「同期待ち」 or
「要確認」) and its status (D7), both, the status after the mark; an entry
queued by an older app has no status to show.

Opening the `<details>` draws the detail on its first `toggle`, once:

- **A recorded purchase:** its lines from `shop_purchase_line`, in `line_number`
  order. A line shows `title` with `巻次`, and `出版社` on a muted line (an
  uncatalogued line shows its label and 「×n」). Then its price, or
  「未入力」, and 「割引 −¥110」 when `discount > 0`. A copy also shows its ISBN
  and 「記録時 買いたい → 現在 本棚」; the first half is left out when
  `prior_status` is NULL. Under the lines come 「レシートの合計」 (`total`),
  「明細から計算」 (`derived_total`) when `total_differs`, 「うち消費税」
  (`tax`), and the settled amount when it is set.
- **A queued or refused purchase:** `receiptNodes(item)`, as
  `#pending-purchases` and `#attention` already draw it. It moves from `app.js`
  into `purchases.js`, with `lineText` and `purchaseStore`, so the three places
  share one drawing. A refused row also has 「ボードに戻す」 and 「消去」 (Gate
  2 call 5; see the implementation notes for the wording).

`<details>` is a disclosure that works from the keyboard and with a screen
reader, needs no script to open, and needs no way back.

_Alternative._ A detail view, or a `<dialog>` per purchase. Rejected: it adds a
navigation state, and a way back, that the app does not have (no hash routing),
for what is a short list of lines.

### D7. Purchase status labels

New keys `purchaseStatus.<value>` cover all seven `purchase_status` values,
because Airtable's purchases carry the older ones:

| Value          | 日本語       | English      |
| -------------- | ------------ | ------------ |
| `cart`         | カート       | In cart      |
| `placed`       | 注文済み     | Ordered      |
| `shipped`      | 発送済み     | Shipped      |
| `arrived`      | 到着済み     | Arrived      |
| `in luggage`   | 持ち帰り中   | In luggage   |
| `brought home` | 持ち帰り済み | Already home |
| `shelved`      | 配架済み     | Shelved      |

`持ち帰り済み` and "Already home" are #355's labels. A NULL status shows
nothing. These are UI labels, not schema identifiers, so ADR-008 does not apply;
the owner reads them at Gate 2 (call 6). A queued purchase's status comes from
the payload's `brought_home` (「持ち帰り済み」 or 「持ち帰り中」), and it shows
none for an entry queued by an older app.

### D8. The header menu: a disclosure button in the header's right corner

The header's `nav` becomes one button and one panel:

```html
<button
  type="button"
  id="menu-button"
  aria-expanded="false"
  aria-controls="menu"
  data-i18n-label="menu"
  aria-label="メニュー"
>
  ☰
</button>
<div id="menu" hidden>
  <button type="button" data-menu="list">買い物リスト</button>
  <button type="button" data-menu="purchases">購入履歴</button>
  <hr />
  <button type="button" id="lang">EN</button>
  <button type="button" id="signout" hidden>サインアウト</button>
</div>
```

- **The pattern** is the WAI-ARIA disclosure (a button with `aria-expanded` and
  `aria-controls`), not `role="menu"`. A menu role promises arrow-key focus
  movement and typeahead, which a panel of four entries does not need. The
  entries stay ordinary buttons, in tab order.
- **Opening** sets `aria-expanded="true"`, shows `#menu` under the button,
  right-aligned and above the content, and focuses its first visible entry.
- **Closing:** choosing an entry; Escape, which returns focus to `#menu-button`;
  a tap, or focus, outside the panel and the button; and any `showPanel` or
  `showView` call. Each sets `aria-expanded="false"`.
- **The entries.** 「買い物リスト」 shows `list`, and 「購入履歴」 shows
  `purchases`. The current view's entry has `aria-current="page"`. Both are
  hidden outside the app view (on the sign-in forms). The language toggle and
  sign-out keep their ids and handlers, so their listeners and tests carry over
  unchanged.
- **The bar** keeps its three buttons. On the purchases view none is pressed,
  and tapping one opens its view, as now.
- **The purchases view** is a new
  `<section id="view-purchases" data-view-panel="purchases" hidden>`, with an
  `h2` 「購入履歴」 and a `ul`. `showPanel("purchases")` draws it. `renderQueue`
  (run on every outbox or attention change and every sync) and the language
  toggle redraw it when it is shown, as they already redraw the search view.
  `#last-sync`, in the outbox row above every view, is the "last synced" time
  the spec asks for, so the view adds none.

_Alternatives._ (a) The Popover API (`popover`, `popovertarget`) gives light
dismiss and Escape for free. But it needs iOS 17, Safari lacks the anchor
positioning that would place it, and its behaviour on the phone is unverified
(`live-api-shapes`). Rejected for now; #356 can revisit it. (b) A kebab (⋮)
would work equally well. A burger reads as "navigation", which is what #356
grows this into. The glyph is Gate 2 call 1.

### D9. On the purchases view, `#attention` is hidden

`#attention` sits above every view. On the purchases view it would show each
refused purchase twice, a few lines apart. So `showPanel("purchases")` hides it.
The list's 要確認 rows carry the same two buttons, handled by the same code
(`backToBoard`, and `dismissAttention` with its confirm) by delegation on
`data-op-id`. A refused write that is not a purchase (a cart status, an add) is
then not shown on this view; it still shows on every other view. Dismissing in
the attention list removes the row here, as the spec asks, and the reverse holds
too: both read one store.

## Gate 2 calls

Each call has a recommendation, and `tasks.md` follows the recommendations.

1. **What moves into the menu.** Recommended: the language toggle and sign-out
   both move, beside 「買い物リスト」 and 「購入履歴」, so the header holds the
   title, the status lines and one button. The language costs one more tap, but
   it is set once. Sign-out is rare and is better out of the thumb's way. On the
   sign-in forms, the menu shows only the language toggle. For the glyph, ☰ (a
   burger) is recommended over ⋮, because #356 grows the menu into navigation.
2. **The menu's markup and accessibility.** Recommended: D8, the disclosure
   pattern. A `button` with `aria-expanded` and `aria-controls`; focus to the
   first entry on opening; Escape closes and returns focus to the button; a tap
   outside closes; and the current view's entry has `aria-current="page"`. Not
   `role="menu"`, and not the Popover API.
3. **A purchase both sent and in the outbox.** It cannot be both. An entry
   leaves `outbox` in the transaction that records it as sent (D4), and leaves
   `sentPurchases` in the transaction that writes the snapshot holding it.
   Recommended: D4, with the list read in one transaction. One judgement is
   left: the mark on a purchase that was sent but not yet refreshed.
   Recommended: 「同期待ち」 ("Waiting for sync"), not 「送信待ち」, because the
   outbox count reads 0 by then and the server has the purchase. That adds one
   sentence to the delta's "Purchases waiting to be sent are listed as queued"
   (task 1.1). If you would rather keep 「送信待ち」 for both, task 1.1 is
   dropped.
4. **The line detail.** Recommended: D6, a `<details>` per row, drawn on first
   opening. Each line shows its title, 巻次 and 出版社 (or its label and
   quantity), its price or 「未入力」, its discount, and for a copy its ISBN and
   its status when recorded and now. Under the lines: the printed and derived
   totals, the tax and the settled amount.
5. **Writing from this view.** Recommended: the refused rows' 「ボードに戻す」
   and 「削除」 are in scope. The spec asks for the first, and the second
   follows from D9. Both act only on the device's `attention` store, through the
   existing functions, and send nothing. Re-recording, editing, or putting a
   recorded or queued purchase back on the board is out of scope: a recorded
   purchase needs edits on the server (#291), and a queued one is in flight.
6. **The status labels (D7).** Recommended as listed. Please correct any
   Japanese you would not say, especially 「持ち帰り中」 and 「配架済み」.

No ADR is proposed. The menu is a UI pattern that #356 will settle, and the
snapshot rule (every source whole, in one transaction) is unchanged.

## Tests

Tests carry their weight: assertions go into tests that already build the world.
There is one new stack test, because no existing test reads a recorded purchase
back in the app.

| Scenario (delta)                                                                                                                                                    | Test                                                                                                                                                                                                                                                                                                                                     |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Lines of one purchase (catalog/purchases)                                                                                                                           | `350_purchase_facts.test.sql`: one more `record_purchase` with a copy line (prior `want`), a discounted line and a bag; `results_eq` on its three rows; and `count(*)` equal to `purchase_line`'s                                                                                                                                        |
| Anonymous access refused                                                                                                                                            | 350's Grants block: `anon` gets 42501 on `shop_purchase_line` and `purchase_summary`; the "authenticated reads the six views" assertion reads seven                                                                                                                                                                                      |
| Opening the list; Bottom bar unchanged                                                                                                                              | `test_language_toggle`: three bar buttons; the menu opens (`aria-expanded`) with focus on its first entry; Escape closes it and focus returns; the language toggles from the menu; 「購入履歴」 shows the view and closes the menu; a bar button closes it too                                                                           |
| A recorded purchase appears; A total that does not match its lines; Old purchases stay; A copy line; A line not in the catalogue; A discounted line; Offline review | new `test_purchase_list`: seeds by SQL (`record_purchase`) a recent receipt (a copy bought from `want`, a discounted line, a bag) and a 2019 past receipt whose printed total differs; syncs; checks the rows' order and text, the warning and each line; then offline, reloads, opens the list and a row again, with `#last-sync` shown |
| Nothing recorded                                                                                                                                                    | `tests/app/test_shop_purchases.py` (bun): `purchaseRows` of nothing is the empty state                                                                                                                                                                                                                                                   |
| Recorded offline; Sent                                                                                                                                              | `test_checkout_offline_once`: after its three offline purchases, the list shows three 「送信待ち」 rows with their store, time and lines, and 「持ち帰り中」 beside the mark on the two the board recorded; after 同期, each shows once, recorded, and no 「送信待ち」 row is left                                                       |
| D4: sent, refresh failed                                                                                                                                            | `test_checkout_offline_once`: before the final 同期, `purchase_summary`'s GET is aborted, so the pass sends and ends offline; the rows show 「同期待ち」, once each; 同期 again, and each shows once, recorded                                                                                                                           |
| Refused; Dismissed                                                                                                                                                  | `test_attention_dismiss`: its injected refused purchases show as 「要確認」 rows at the top of the list, with `#attention` hidden there; one dismissed in the attention list is gone from the list                                                                                                                                       |

The bun file covers only the branches of `purchaseRows`: the three groups in
order; a US and a Japanese purchase on one day, ordered by instant rather than
local time; a purchase with no time, last; zero tax and discount left out; and
`total_differs` flagged. That is about 6 cases, in one bun process, as in
`test_shop_receipt.py`.

`tests/app/test_shop_files.py` already fails until `purchases.js` is in
`sw.js`'s `PRECACHE` and `VERSION` is regenerated (`mise run shop:version`).

## Scenario → test (implemented)

Every `#### Scenario:` of both deltas (17: 2 in catalog/purchases, 15 in
client/shopping-pwa), checked against the tests as built.

| #   | Scenario (delta)                             | Test                                                                                                                                                   |
| --- | -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | Lines of one purchase (catalog/purchases)    | `supabase/tests/350_purchase_facts.test.sql`: `shop_purchase_line` rows for a copy line, a discounted line and a bag; count equals `purchase_line`     |
| 2   | Anonymous access refused (catalog/purchases) | `350_purchase_facts.test.sql`, Grants block: `anon` gets 42501 on `shop_purchase_line` and `purchase_summary`                                          |
| 3   | Opening the list (client/shopping-pwa)       | `tests/deploy/test_shop_stack.py::test_language_toggle`: the menu opens with focus on its first entry; 「購入履歴」 shows the view and closes the menu |
| 4   | Bottom bar unchanged                         | `test_language_toggle`: three bar buttons; Escape closes the menu; a bar button closes it too                                                          |
| 5   | A recorded purchase appears                  | `test_shop_stack.py::test_purchase_list`: rows' order and text for a recent receipt                                                                    |
| 6   | A total that does not match its lines        | `test_purchase_list`: the 2019 receipt whose printed total differs shows the warning                                                                   |
| 7   | Old purchases stay                           | `test_purchase_list`: the 2019 past receipt is listed after the recent one                                                                             |
| 8   | Nothing recorded                             | `tests/app/test_shop_purchases.py::test_purchase_rows` (case "nothing: no rows, the empty state", bun)                                                 |
| 9   | A copy line                                  | `test_purchase_list`: the copy bought from `want` shows its title, 巻次 and statuses                                                                   |
| 10  | A line not in the catalogue                  | `test_purchase_list`: the bag line shows its text only                                                                                                 |
| 11  | A discounted line                            | `test_purchase_list`: the discounted line shows its discount                                                                                           |
| 12  | Offline review                               | `test_purchase_list`: offline, reload, open the list and a row again, with `#last-sync` shown                                                          |
| 13  | Recorded offline                             | `test_shop_stack.py::test_checkout_offline_once`: three 「送信待ち」 rows with store, time, lines and 持ち帰り status                                  |
| 14  | Sent                                         | `test_checkout_offline_once`: after 同期, each shows once, recorded, and no 「送信待ち」 row is left                                                   |
| 15  | Sent, not yet refreshed                      | `test_checkout_offline_once`: with `purchase_summary`'s GET aborted, the three show 「同期待ち」 once each                                             |
| 16  | Refused                                      | `test_shop_stack.py::test_attention_dismiss`: refused purchases show as 「要確認」 rows at the top, `#attention` hidden                                |
| 17  | Dismissed                                    | `test_attention_dismiss`: a purchase dismissed from the attention list is gone from the list                                                           |

Gate 4 (tasks group 8) changed or added these scenarios (client/shopping-pwa):

| #   | Scenario (delta)                          | Test                                                                                                                                                                                                                                                    |
| --- | ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 3   | Opening the list                          | `test_shop_stack.py::test_language_toggle`: 「購入履歴」 shows the view, closes the menu and is marked current                                                                                                                                          |
| 4   | Views from the menu (was "Bottom bar")    | `test_language_toggle`: no `#bar`; the menu's four views; 検索 and 会計 shown from it, each marked current                                                                                                                                              |
| 18  | Scan from the floating button             | `test_language_toggle`: `#scan-fab` labelled スキャン/"Scan" opens the scan view and is hidden there; `test_camera_off_away_from_scan`: the camera is asked for from it                                                                                 |
| 19  | Clear of the content's end                | `test_isbn_not_truncated_320px`: at 320 px, ≥ 56 px, round, inside the viewport, over no card; on the 会計 board at its end, clear of the last control and the credit line                                                                              |
| 20  | Every row laid out alike                  | `test_purchase_list` (`_assert_two_lines`): both rows, with four-digit amounts, at 320 and 390 px, in English and Japanese, each summary line one line high; `test_checkout_offline_once`: the three queued rows (mark and status) at 320 px in English |
| 21  | A line with no title                      | `test_purchase_list`: the ISBN-only line's title 「-」, its ISBN once                                                                                                                                                                                   |
| 22  | An open purchase set off                  | `test_purchase_list`: `.purchase-detail` painted `--card`, not `--bg`, in both schemes                                                                                                                                                                  |
| 23  | A tap during a sync                       | `test_purchase_list` (`REDRAW_KEEPS`): redraws keep the rows' elements, the open one open with its line; a departed row's removal detaches none of them; a row whose summary reads the same in both languages has its detail redrawn in English         |
| 24  | Language toggle (MODIFIED Japanese first) | `test_language_toggle`: "English" switches, is marked `aria-current`, both entries keep their own language and `lang`; `_check_theme_offline`: the active entry highlighted                                                                             |
| 25  | Back to Japanese                          | `test_language_toggle`: 「日本語」 switches back, is marked current, and the menu closes                                                                                                                                                                |
| 26  | An add waiting for the worker, in English | `test_language_toggle` (unchanged)                                                                                                                                                                                                                      |

The tax label (「消費税」 in the detail) is part of scenario 5's requirement
text; `test_purchase_list` checks it ("消費税 ¥149", no 「うち」, "Tax ¥149").

The design's "D4: sent, refresh failed" row is scenario 15. `purchaseRows`'
other bun cases (order by instant, no time last, zero tax and discount left out,
`total_differs`) pin the same scenarios' branches and add no scenario.

## Risks / Trade-offs

- **[The app before the migration]** The new sources fail on a server without
  the view, and every sync then ends offline. → The migration goes first:
  `deploy:migrate`, then `deploy:sync` (Migration Plan).
- **[Conflicts with work in flight]** #355 edits `index.html`, `app.js`,
  `cart.js`, `i18n.js`, `shop.css` and `sw.js`; the scan follow-up and #316 edit
  the 会計 board. This change touches the header, a new panel, `renderQueue` and
  `receiptNodes`, not the board. → Rebase after each of them merges. The
  overlaps are textual: `i18n.js` keys, `sw.js`'s list and version, and
  `index.html`.
- **[`receiptNodes` moves]** Moving it into `purchases.js` touches
  `#pending-purchases` and `#attention`, which `test_checkout_offline_once` and
  `test_attention_dismiss` already cover. → Move it unchanged first, run both
  tests, then build on it.
- **[Lines grow with magazines]** #297 may add a line kind (a 号). → The view's
  `kind` and `title` would then need one more branch, in a new migration. Noted
  for #297's design.
- **[Snapshot size]** Every line, on every sync: about 300 KB today. → Accepted
  (Gate 1, Q1). A delta sync would be a separate change.
- **[A purchase the old app sent]** `sentPurchases` starts empty after the
  update. A purchase the old app sent was already in the snapshot, or will be
  after the next sync. → Nothing needed.
- **[The disclosure on iOS]** `<details>` and the menu's focus handling are
  standard, but the phone check at Gate 4 covers VoiceOver reaching the menu and
  a row.

## Migration Plan

(Step 22 of `deploy/README.md` is written; the migration's name is
`20261221000500_shop_purchase_line.sql`, as in "Rebased onto main".)

`deploy/README.md` gets the next step on `main` at implementation time (20 if
#355 has merged by then), written like step 19. Every command is one line.

1. Mac: `mise run deploy:tunnel`, then `mise run deploy:migrate -- --dry-run`,
   then `mise run deploy:migrate` (`20261221000700_shop_purchase_line.sql`, or
   its renumbered name). The old app keeps working, since it reads no new
   source.
2. Mac: `mise run deploy:stage-apps`, then `mise run deploy:sync`.
3. Owner on the phone: the app updates. ☰ → 「購入履歴」: the recent purchases
   are at the top, the smoke test's receipt among them. Tap one and read its
   lines. Go offline, open the list again and tap a row. Record a purchase
   offline: it shows 「送信待ち」. Go online and 同期: it shows once, recorded.

There is no root step on euterpe and no NDL request. Rollback: `deploy:sync` the
previous app; the view can stay.

## Open review findings on the files touched

From `gh issue list --state open` on 2026-12-20, for `app.js`, `sync.js`,
`cache.js`, `index.html`, `shop.css` and `i18n.js`:

- #314 (a pass skipped because another tab holds the sync lock is not retried):
  **left open**. D4 relies on the lock and does not change it.
- #295 (a flaky `test_cart_undo_restores_status`): **left open**, unrelated.
- #335 (the polish pass for a native feel): **left open**. The menu's labels are
  short, and every button keeps the one control height (shop-adds-polish D9).
- #356: this change is its first step (a menu for more views). The single app is
  **left open** there.
- #248 and #249 (stores and statuses after 「ボードに戻す」): **left open**. D9
  reuses `backToBoard` unchanged.
