# Proposal: shop-purchase-list

Change issue: #354. Gate 1 approved 2026-12-20 (see "Owner's answers"). Related:
#356 (one app with top nav, out of scope), #253 (`receipt-details`, deployed,
not archived), #341 (`discount-plan`), #291 (reconciling past receipts), #353
(attaching scans).

**Light path suggested.** The change is one read view, one snapshot source and
one list on its own view, so this folder would hold the proposal, the spec
deltas, a short `design.md` and `tasks.md`, for one approval (Gates 1 to 3),
with no `plan.md`. The owner chooses (docs/workflow.md, "The light path").

**Deadline.** The trip leaves about 2026-12-25 (milestone due 12-24). Phase
`pre-trip`, at the owner's request.

## Why

The owner, 2026-12-20, during the receipt-details smoke test: "there's no way
for me to review the recorded purchases in the app now". In Japan the owner
records many purchases from the phone, and has no way to check what was recorded
without Studio. Studio is a bridge, not a place for a remembered chore (memory:
studio-is-a-bridge), and it is not reachable from a shop floor.

### What the code does today

- **The app only writes purchases.** `recordPurchase` (`app/shop/cart.js:932`)
  queues a `purchase` entry in the outbox and marks its copies `purchased` in
  the snapshot. The copies then leave `shop_copy` (it lists only copies still to
  buy), so nothing on the device says what a recorded purchase held. The entry's
  `meta` keeps the store's and copies' names, but only until it is sent
  (`app/shop/sync.js`, `enqueue`).
- **Queued and refused purchases are listed, sent ones are not.** `#pending`
  (`#pending-purchases`) lists the receipts waiting in the outbox, and
  `#attention` the refused ones, each with 「ボードに戻す」
  (`app/shop/app.js`, `renderQueue`). Once a purchase is accepted it vanishes
  from the app.
- **The snapshot reads views and tables, whole, in pages** of 1000
  (`app/shop/cache.js`, `SNAPSHOT_SOURCES`), and replaces them all in one
  transaction on every sync (`refreshSnapshot`); `refreshSources` replaces named
  sources alone. Nothing in it is a purchase.
- **The server already derives what a row needs.** `purchase_summary` has one
  row per 購入: `id`, `label`, `local_purchased_at` (on the store's clock),
  `小売店_id`, `status`, `currency`, `total`, `derived_total`, `amount_paid`,
  `tax`, `discounts`, `settled_amount`, `settled_currency`, `effective_rate`,
  `line_count`, `unpriced_line_count` and `total_differs`
  (`supabase/migrations/20261219000300_purchase_views.sql:279-311`). It is
  `security_invoker`, and `authenticated` has `SELECT` on it (same file,
  383-386). The app does not read it yet.
- **Lines have no view the app can read whole.** A line is `purchase_line`
  (`price`, `line_number`, `currency`), plus either `purchase_item` (a copy, by
  `個別資料_id`), `shop_add_purchase` (a bought add) or
  `purchase_line_uncatalogued` (`kind`, `label`, `code`, `quantity`), with
  discounts in `purchase_line_discount`. `authenticated` has `SELECT` on
  `purchase_line`, `purchase_line_uncatalogued` and `purchase_line_discount`
  (`…receipt_details.sql:1937`). Whether it can read `purchase_item`,
  `shop_add_purchase` and the 体現形 behind a copy is a default-privilege grant,
  not one this change has verified; the design checks it first.
- **RLS is not what guards these.** The only tables with row-level security are
  the discovery worker's (`discovery_source`, `個別資料` policies, `ndl_run` and
  its children). The owner's tables are guarded by role grants, so a new view
  needs an explicit `REVOKE ALL … FROM anon, authenticated, discovery_worker`
  then `GRANT SELECT … TO authenticated, service_role`, as `purchase_summary`
  has.
- **In flight.** The receipt-details fix adds a recorded confirmation and a
  「持ち帰り済み」 choice, so a purchase carries a status of `in luggage` or
  `brought home` (enum `purchase_status`: `cart`, `placed`, `shipped`,
  `arrived`, `in luggage`, `brought home`, `shelved`). The list shows that
  status as recorded; it does not set it. `discount-plan` removes the
  per-discount name (a discount is an amount only), so a line's discount shows
  an amount, not a name.

## What Changes

- **A header menu (kebab or burger) and a view of purchases,** newest first, on
  its own view reached from the menu (Gate 1, Q3). Each row shows the store, the
  local date and time (the store's clock), the total in the purchase's currency,
  the tax and the discounts, the purchase's status (`in luggage`,
  `brought home`), and a warning when `total_differs` is set. The menu holds
  only this entry for now; what else moves into it is a Gate 2 call.
- **Tapping a row shows its lines:** each line's title (a copy's work, 巻次
  and publisher as the app already names a copy) or label (an uncatalogued
  line), its price, its discount, and which copy it recorded (the 個別資料, by
  its ISBN and status now).
- **A snapshot source for it.** `purchase_summary`, ordered for stable paging,
  joins `SNAPSHOT_SOURCES`, with every purchase and no window; a second source
  holds their lines. Both are read in the same pass as the rest, so the list
  works offline from the cached snapshot and is as fresh as the last sync. The
  view says when it was last synced, as the rest of the app already does
  (`#last-sync`).
- **One new read view for lines.** `shop_purchase_line`: one row per line of a
  purchase, with its 購入 id, line number, price, currency, discount total, kind
  (copy, add, uncatalogued), label or title, and the copy's id, ISBN and status.
  A read-only view, `security_invoker`, granted to `authenticated` and
  `service_role` alone. One new migration, one pgTAP file, and `manga.sql`
  regenerated.
- **Purchases still in the outbox show as queued,** above the sent ones, from
  the entry's own payload and `meta` (store, time, currency, lines), marked
  「送信待ち」. They leave the queued group when the sync accepts them and the
  refreshed snapshot holds the purchase (design: no gap, no duplicate).
- **Refused purchases show** as 「要確認」 rows at the top, from the device's
  `attention` store, with the existing 「ボードに戻す」 (Gate 1, Q2).

**Not in this change:** editing a recorded purchase, correcting its status from
the app, reconciling past receipts (#291), attaching scans (#353), and any write
to the server. The list reads; nothing it does changes a purchase.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa` (`openspec/specs/client/shopping-pwa/spec.md`): adds
  requirements for the header menu, the purchase list view, its rows, its lines,
  and its offline behavior. It does not touch **Checkout records the purchase**,
  which `receipt-details` and `discount-plan` both modify.
- `catalog/purchases`: adds one requirement for the line read view the app uses
  (`shop_purchase_line`) and the grants on it and on `purchase_summary`.

## Impact

- **Schema:** one migration (a read view and its grants). Nothing stored; no
  table changes. `mise run db:test` (pgTAP, snapshot) and `check:sql` apply.
- **App:** `app/shop/cache.js` (two sources), `app/shop/app.js` and `index.html`
  (a header menu, and a new view for the list and its line detail, as a
  `data-view-panel` beside the existing ones), `app/shop/i18n.js` (Japanese
  first, English), `shop.css`, a small `purchases.js` that builds rows
  (textContent only, as the cards do), and `sw.js`'s asset list if the new
  module needs listing. The bottom bar keeps its three buttons. The outbox
  (`sync.js`) is read, not changed.
- **Dependencies on in-flight changes:** `receipt-details` (the schema is
  deployed; its fix supplies the status values shown) and `discount-plan` (the
  discount has no name). Both are deltas to **Checkout records the purchase**;
  this change's requirements are new and don't edit it. Whichever archives
  first, this change's text stands.
- **Size on the device:** every purchase is kept (Gate 1, Q1): about 150 loaded
  from Airtable plus the new ones, each with a handful of lines. Rows are read
  in pages of 1000 and replaced with the snapshot on each sync, so the list's
  cost is one more pair of sources, not a new mechanism.
- **Deploy:** a migration through `deploy:migrate` over `deploy:tunnel`, then
  `deploy:stage-apps` and `deploy:sync` for the app; the owner's root steps on
  euterpe (`deploy/README.md`). No NDL traffic.
- **Verification on the phone:** the list's offline behavior and its queued rows
  depend on IndexedDB and the service worker, so Gate 4 is a phone check, not
  only tests (API and platform behavior is a hypothesis until seen on the
  device: `live-api-shapes`).

## Owner's answers (Gate 1, 2026-12-20)

Gate 1 is approved with these answers.

1. **How far back:** "Everything." The device keeps every purchase, with no
   30-day window and no cap. Size: about 150 purchases loaded from Airtable,
   plus the owner's new ones, and their lines. That is a few hundred rows of
   purchases and lines, read in pages of 1000 as every source is
   (`fetchSource`), and replaced with the snapshot on each sync.
2. **Refused purchases:** yes, at the top of the list as 「要確認」 rows with
   「ボードに戻す」, as recommended. Dismissing one in the attention list
   removes the row.
3. **Where the list sits:** its own view, not under the board and not a fourth
   bottom button. The owner: "We need a kebab or burger menu instead of shoving
   more things into buttons at the bottom (also I'd eventually like there to be
   top nav that folds triage and shopping into a single app), and yes, the
   receipt list should have its own view."
   - A new menu (kebab or burger) in the shop app's header reaches the view. The
     menu is in scope here, as the way to reach it.
   - Moving other things into the menu (language, sign-out) is a design call at
     Gate 2, not decided here.
   - A single app with top navigation folding triage and shopping together is
     out of scope: #356.
4. **A line's copy:** accepted. The copy's ISBN, its status now and the status
   it had when recorded (when captured). Titles come from the 体現形.
5. **Lines on the device:** accepted. Every purchase's lines, so a tap works
   offline.
6. **Totals:** accepted. The printed total on the row, with the warning when
   `total_differs`; `derived_total` only in the tapped detail.
