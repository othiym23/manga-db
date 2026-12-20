# Proposal: shop-purchase-list

Change issue: #354. Related: #253 (`receipt-details`, deployed, not archived),
#341 (`discount-plan`), #291 (reconciling past receipts), #353 (attaching
scans).

**Light path suggested.** The change is one read view, one snapshot source and
one list on the 会計 view, so this folder would hold the proposal, the spec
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

- **A list of recent purchases on the 会計 view,** newest first, below the
  board. Each row shows the store, the local date and time (the store's clock),
  the total in the purchase's currency, the tax and the discounts, the
  purchase's status (`in luggage`, `brought home`), and a warning when
  `total_differs` is set.
- **Tapping a row shows its lines:** each line's title (a copy's work, 巻次
  and publisher as the app already names a copy) or label (an uncatalogued
  line), its price, its discount, and which copy it recorded (the 個別資料, by
  its ISBN and status now).
- **A snapshot source for it.** `purchase_summary`, narrowed to the retention
  window and ordered for stable paging, joins `SNAPSHOT_SOURCES`; a second
  source holds the lines of those purchases. Both are read in the same pass as
  the rest, so the list works offline from the cached snapshot and is as fresh
  as the last sync. The 会計 view says when it was last synced, as the rest of
  the app already does (`#last-sync`).
- **One new read view for lines.** `shop_purchase_line`: one row per line of a
  purchase in the window, with its 購入 id, line number, price, currency,
  discount total, kind (copy, add, uncatalogued), label or title, and the copy's
  id, ISBN and status. A read-only view, `security_invoker`, granted to
  `authenticated` and `service_role` alone. One new migration, one pgTAP file,
  and `manga.sql` regenerated.
- **Purchases still in the outbox show as queued,** above the sent ones, from
  the entry's own payload and `meta` (store, time, currency, lines), marked
  「送信待ち」. They leave the list's queued group when the sync accepts them
  and the refreshed snapshot holds the purchase (design: no gap, no duplicate).
- **Refused purchases:** see Open question 2. The recommendation is to show them
  in the list, marked 「要確認」, from the device's `attention` store, linking
  to the existing 「ボードに戻す」 flow.

**Not in this change:** editing a recorded purchase, correcting its status from
the app, reconciling past receipts (#291), attaching scans (#353), and any write
to the server. The list reads; nothing it does changes a purchase.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa` (`openspec/specs/client/shopping-pwa/spec.md`): adds
  requirements for the purchase list, its rows, its lines, its offline behavior,
  and how long the device keeps it. It does not touch **Checkout records the
  purchase**, which `receipt-details` and `discount-plan` both modify.
- `catalog/purchases`: adds one requirement for the line read view the app uses
  (`shop_purchase_line`) and the grants on it and on `purchase_summary`.

## Impact

- **Schema:** one migration (a read view and its grants). Nothing stored; no
  table changes. `mise run db:test` (pgTAP, snapshot) and `check:sql` apply.
- **App:** `app/shop/cache.js` (two sources, a retention filter),
  `app/shop/app.js` and `index.html` (the list and the line detail under
  `#view-checkout`), `app/shop/i18n.js` (Japanese first, English), `shop.css`, a
  small `purchases.js` that builds rows (textContent only, as the cards do), and
  `sw.js`'s asset list if the new module needs listing. The outbox (`sync.js`)
  is read, not changed.
- **Dependencies on in-flight changes:** `receipt-details` (the schema is
  deployed; its fix supplies the status values shown) and `discount-plan` (the
  discount has no name). Both are deltas to **Checkout records the purchase**;
  this change's requirements are new and don't edit it. Whichever archives
  first, this change's text stands.
- **Size on the device:** one row per purchase and a handful of lines each,
  inside the existing 1000-row page. The owner's trip volume is dozens of
  purchases, not thousands. A past-receipt load (#291, the Airtable loader)
  could add hundreds, which is why the window is bounded (Open question 1).
- **Deploy:** a migration through `deploy:migrate` over `deploy:tunnel`, then
  `deploy:stage-apps` and `deploy:sync` for the app; the owner's root steps on
  euterpe (`deploy/README.md`). No NDL traffic.
- **Verification on the phone:** the list's offline behavior and its queued rows
  depend on IndexedDB and the service worker, so Gate 4 is a phone check, not
  only tests (API and platform behavior is a hypothesis until seen on the
  device: `live-api-shapes`).

## Open questions for the owner (Gate 1)

1. **How far back does the device keep the list?** (From the issue.) The
   options: the trip (since a date), the last N, or all of them.
   **Recommendation: the last 30 days, at most 200 purchases, newest first.** It
   covers the trip and the weeks after (receipts are checked on return), stays
   inside one 1000-row page with the lines, and keeps a #291 load of past
   receipts out of the phone. "All of them" costs little today but grows with
   that load; "the trip" needs a date typed into config before leaving. The
   window is one filter on the source, so changing it later is a small edit.
2. **Does a purchase the server refused show in the list as well as in the
   attention list?** (From the issue.) **Recommendation: yes, as a row marked
   「要確認」 at the top, from the device's `attention` store, with the same
   「ボードに戻す」.** The owner reads this list to ask "did it record?", and a
   refused purchase is the "no" answer; leaving it out makes the list look
   complete when it isn't. The attention list stays as it is, and dismissing
   there removes the row here.
3. **Where does the list sit?** **Recommendation: on the 会計 view, under the
   board, collapsed to the newest 10 with 「もっと見る」.** After recording a
   purchase the owner stays on the view and sees it appear (as queued, then
   sent). A separate tab would add a fourth button to the bar (スキャン, 検索,
   会計) for something used only after checkout.
4. **What does a line show for the copy it recorded?** The issue says "the copy
   each one recorded". **Recommendation: the copy's ISBN and its status now**
   (usually `purchased`, later `shelved` or whatever the owner set), plus its
   prior status as recorded (`want`, `queued`, `pending`). The prior status says
   why it was bought, which is what a review on the phone asks; the ISBN settles
   which edition. Titles come from the 体現形, not the owner's note.
5. **Do the lines of sent purchases need to be on the device for every row in
   the window,** or only for the newest few? **Recommendation: every row in the
   window.** Offline is the case that matters in Japan, a tap that needs the
   network fails exactly when it is wanted, and the lines of 200 purchases are
   well inside one fetch.
6. **Totals as recorded or as derived?** `purchase_summary` carries both
   (`total` printed, `derived_total` computed). **Recommendation: show the
   printed total (the owner's receipt), and the warning when `total_differs`;
   show `derived_total` only inside the tapped detail.** A second figure on
   every row crowds a phone.

Everything above is a recommendation; nothing here is decided until the owner
answers.
