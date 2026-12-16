# Proposal: receipt-details

Change issue: to be filed (the owner files it). Requested by the owner on
2026-12-16.

**Depends on `shopping-pwa` (#83).** Its schema and app are on main (#242), but
its spec deltas are not archived yet: it waits for deploy and Gate 4. This
change's deltas are written against the capabilities as `shopping-pwa` defines
them (`catalog/purchases`, `catalog/volume-drafts`, `client/shopping-pwa`).
`shopping-pwa` will be archived before this change is applied, and this branch
will be rebased onto main after that archive. It is kept apart from the PWA's
deploy and Gate 4 (owner, 2026-12-16).

## Why

The owner wants to smoke-test purchase entry with two receipts from Kinokuniya
San Francisco, paid in dollars, and to learn three things from them that the
schema cannot hold today:

1. **What the member discount is worth.** Each receipt line prints the list
   price and then the discount as a negative amount ("PROM DISC. 10%"). The
   owner pays a fee for the membership card, and wants to set a year's savings
   against it: "I am almost certainly getting far more value out of it than I
   pay for it, but that would be nice to quantify."
2. **How often a purchase was not on the list.** "I'm mostly interested in how
   often I end up buying things that weren't on my list because they looked
   interesting or they were new volumes of series I'm already tracking that
   hadn't made it to the shopping list yet." That needs, per line, whether the
   ISBN was already in the database at purchase time, and in what status.
3. **Sales tax apart from the price.** US receipts add tax on top of the shelf
   price, and the Airtable base never recorded it for dollar receipts.

Today `record_purchase` takes yen only (`shopping-pwa` listed USD purchases as a
non-goal), a line has a single price, `購入` has `tax_jpy` but no dollar tax,
and nothing records what a line's copy was before it became `purchased`.

## What Changes

- **Dollar receipts on the 会計 board.** The board takes a receipt in yen or in
  dollars. In dollars, the line prices, the receipt total and the tax are
  dollars. Amounts are kept in separate `_usd`/`_jpy` columns, never a value and
  a currency code (`.claude/rules/schema.md`). `購入.total_usd` and
  `purchase_item.price_usd` already exist; `record_purchase` and the add link
  (`shop_add_purchase`, yen only today) gain the dollar side.
- **List price and discounts per line.** Each line records its price as printed
  and any discount printed against it: the amount and its name as printed (for
  example "PROM DISC. 10%"). The net price is derived, never stored (ADR-006
  §6). Savings can then be summed per store or program and per year.
- **Tax apart from the total:** `購入.tax_usd`, beside `tax_jpy`.
- **What the owner knew at purchase time.** For each line, `record_purchase`
  records the copy's status just before the purchase (`want`, `queued`,
  `in cart`, `pending`, …), or that the ISBN named a known volume with no copy
  on a list, or that the ISBN was unknown (the line became a queued add). It is
  a stored fact, filled in by the function; the owner enters nothing. A receipt
  entered after the fact gets the status at entry time, not at the time on the
  receipt.
- **A view of why each line was bought,** derived from that fact:
  - **planned:** the copy was on a list (`research`, `queued`, `want`,
    `in cart`, `out of print`);
  - **tracked series, not yet on the list:** the copy was `pending`, found by
    the discovery worker and not yet triaged;
  - **known volume, not on a list:** the ISBN's 体現形 existed with no copy on a
    list (a second copy, say);
  - **unknown ISBN:** the line queued an add. Once the add is processed, it
    splits into **missed new volume of a followed series** and **impulse (not a
    followed series)**. An add that is kept stays **unknown ISBN**.
- **The membership fee.** A discount program (such as the Kinokuniya member
  card) records the fee paid and the period it covers, so a year's discounts can
  be set against the year's fees in one view.

### Where "following a series" lives today

There is no follow flag. The discovery worker treats a series as followed when
it is a Japanese 表現形 whose 著作 has a `連載状況` other than `完結` or
`打ち切り` (`scripts/discover/series.py`, design D2 of `discovery-workers`; the
view `due_discovery_source` applies the same filter to `discovery_source`).
Which signal splits an unknown-ISBN line is open for Gate 2 (design.md, Q7).

### The smoke-test receipts

- **Receipt A**, 2026-12-11 12:20: 5 books, list $89.95, discounts −$9.00, tax
  $6.98 (8.625%), total $87.93.
- **Receipt B**, 2026-12-04 13:00: 10 books and 1 magazine, list $211.89,
  discounts −$21.20, tax $16.45, total $207.14.
- Of the 15 book ISBNs, on euterpe today: 2 have `want` copies, 2 have `pending`
  copies (found by the discovery worker on 2026-12-15, after both receipts), and
  11 are absent. One is a 979-8 ISBN (an English-language book); the rest are
  978-4.
- Entered now, the two `pending` copies count as "tracked series, not yet on the
  list", although on the receipts' dates their ISBNs were unknown. That is the
  late-entry rule above.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/purchases` (from `shopping-pwa`): amounts in dollars, per-line
  discounts, `tax_usd`, the status recorded before the purchase, the view of why
  each line was bought, and discount programs with their fees.
- `catalog/volume-drafts` (from `shopping-pwa`): a bought add keeps its line's
  amounts in either currency, with its discounts, and its line keeps "unknown
  ISBN" as its status before the purchase once processed.
- `client/shopping-pwa` (from `shopping-pwa`): the 会計 board takes yen or
  dollars, a discount per line, and an editable date and time for a receipt
  entered later; its totals check adds the tax for dollar receipts.

## Impact

- **Schema:** one migration: `購入.tax_usd`; per-line discounts; the
  status-before-purchase fact for `purchase_item` lines and for bought adds; the
  discount program and fee tables (shape at Gate 2); `record_purchase`'s new
  arguments; the view; pgTAP tests and a regenerated `manga.sql`.
- **The add processor** (`scripts/discover/`): writes the dollar amounts and
  discounts of a bought add's line, and keeps its status-before fact.
- **App:** `app/shop/cart.js`, `app.js`, `i18n.js` (labels), and WebKit tests.
- **Deploy:** `deploy:migrate`, `deploy:sync`, and a worker rebuild, after
  `shopping-pwa`'s own deploy.
- **Owner:** enters the two receipts as the smoke test, and records the
  membership fee in Studio.

## Relies on / affects

- **ADR-006:** the net price and the derived kinds are computed, not stored; a
  missing relationship (a line with no discount, a discount with no program) is
  a side table, never a NULL.
- **ADR-007:** `record_purchase` stays SERIALIZABLE and idempotent by op id.
- **ADR-008:** new names stay English unless a sourced glossary row backs a
  Japanese one (design.md, Q3); related to #228 (`tax_jpy`'s Japanese name).
- **Specs:** `ingestion/discovery` (where `pending` copies come from, and the
  followed-series definition).
- **Issues:** #83, #220, #228.

## Non-goals

- A report screen in the app. The view is read in Studio or SQL.
- Per-line tax, or the receipt's taxable flag (`T`): tax is per purchase
  (design.md, Q5).
- Exchange rates, or converting a dollar receipt to yen.
- Online orders and e-commerce (#229).
- Reconstructing a late receipt's statuses as they stood on its date (beyond
  what design.md Q6 may derive).
- Changing the Airtable loaders' purchase data.
