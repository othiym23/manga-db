# Proposal: receipt-details

Change issue: to be filed (the owner files it). Requested by the owner on
2026-12-16; scope widened to past Japanese receipts the same day, before Gate 1.

**Depends on `shopping-pwa` (#83).** Its schema and app are on main (#242), but
its spec deltas are not archived yet: it waits for deploy and Gate 4. This
change's deltas are written against the capabilities as `shopping-pwa` defines
them (`catalog/purchases`, `catalog/volume-drafts`, `client/shopping-pwa`).
`shopping-pwa` will be archived before this change is applied, and this branch
will be rebased onto main after that archive. It is kept apart from the PWA's
deploy and Gate 4 (owner, 2026-12-16).

**Design input:** `receipt-examples.md` in this folder describes nine receipts
(two from Kinokuniya San Francisco, seven from Japan) and what euterpe holds for
their lines (read-only, 2026-12-16).

## Why

The owner wants to smoke-test purchase entry with two receipts from Kinokuniya
San Francisco, paid in dollars, and to learn from them what the schema cannot
hold today:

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
4. **Past receipts.** "I have receipts from almost all my purchases made in
   Japan, and I only added the line-item purchase tracking system at the
   beginning of this year after I got back from that last trip." The copies from
   that trip are in the database, mostly `purchased`, with no purchase line: on
   euterpe there is no 購入 at all between 2025-12-24 and 2026-01-02, while all
   47 ISBNs on the 書泉ブックタワー receipt have `purchased` copies.

Today `record_purchase` takes yen only (`shopping-pwa` listed USD purchases as a
non-goal), a line has a single price, `購入` has `tax_jpy` but no dollar tax,
nothing records what a line's copy was before it became `purchased`, every line
must be a copy, and a copy that is already `purchased` is refused.

## What Changes

- **Dollar receipts on the 会計 board.** The board takes a receipt in yen or in
  dollars. In dollars, the line prices, the receipt total and the tax are
  dollars. The board picks the currency from the store's country
  (`小売店.country`: a `us` store gives dollars, a `jp` store yen), and labels
  every price field with it; the owner can switch it for a receipt (owner,
  2026-12-18, after the first trip's checkout). The board reads its date and
  time on the store's clock, not the device's, and can apply a named percentage
  discount (a loyalty card's) to every line at once, each line still editable
  (owner, 2026-12-18).
- **One receipt currency per purchase** (owner, 2026-12-16). 購入 gets a
  `currency` enum (`jpy`, `usd`). Every amount the receipt prints (total,
  per-rate tax, line prices, discounts) is one `numeric(10, 2)` value in that
  currency, never a yen/dollar column pair at line level. Each line table
  carries a copy of the currency as a composite-FK discriminator,
  `(購入_id, currency)` → `購入 (id, currency)` (ADR-006 §7), so a CHECK can
  require whole yen when it is `jpy`. Sums go through views that group by
  currency. No `money` type, no composite types.
  - **The settled amount** replaces `購入.total_usd`: an amount and its own
    currency (from the same enum), optional and set together, with a CHECK for
    whole yen. So each purchase shows what it cost at the point of sale and as
    settled on the card statement, each currency configurable (owner: "as long
    as we can record both price at point of sale and price as settled on a
    credit card statement, with the relevant currencies of each configurable, I
    don't care how it's recorded on the receipt record"). `effective_rate`
    becomes settled units per receipt unit, defined only when the two currencies
    differ (NULL otherwise, such as a yen receipt paid in cash). The owner wants
    nothing settled per line.
  - This replaces `購入.total_jpy`, `購入.total_usd`, `shopping-pwa`'s
    `購入.tax_jpy` and `購入.shipping_jpy` (now receipt amounts in the
    purchase's currency; owner, 2026-12-16), drops `購入.fees_jpy` with no
    replacement (owner, 2026-12-18: it was meant for packaging and assembly fees
    charged by US services, and nothing populates it), and
    `price_jpy`/`price_usd` on `purchase_item` and `shop_add_purchase`. euterpe
    has no 購入 or `purchase_item` rows yet (read-only check, 2026-12-16), so no
    data migrates; the Airtable purchases loader (#14) is built in this change
    and writes the new shape.
  - This change amends `.claude/rules/schema.md`'s currency rule and ADR-006
    §7's list of discriminator columns accordingly (owner approval 2026-12-16).
- **Price and discounts per line.** Each line records its price as printed and
  any discount printed against it: the amount and its name as printed (for
  example "PROM DISC. 10%"). Both are optional, since a used copy (BOOK-OFF) has
  a price and no list price. The net price is derived, never stored (ADR-006
  §6). Savings can then be summed per store or program and per year.
- **Tax as the receipt prints it.**
  - Per rate: the rate, the base the receipt prints (tax-inclusive, as at
    書泉 and アニメイト, or tax-exclusive, as at 蔦屋 and 丸善ジュンク堂), and
    the tax.
  - Whether the line prices include tax: most Japanese receipts print 税込
    prices, but 紀伊國屋書店 新宿本店 prints 本体価格 and adds the tax, as US
    receipts do.
  - Whether the tax was charged, or only shown: a tax-free (免税) sale prints
    the tax and charges the tax-exclusive amount.
  - A function derives the receipt's total and the amount paid from these, so
    both can be checked against the receipt.
  - **Customs duties** (owner, 2026-12-18: tariffs are now a requirement for
    overseas purchases): a purchase records the duties charged to import it, in
    the receipt's currency, and the derived total includes them. Entered in
    Studio, like shipping; the board, used at a store's till, doesn't show them
    (design D5).
- **Lines that are not catalogued:** bags, goods and 同人誌 with in-store codes,
  magazines with 491 codes, and category-only lines. Each records its code,
  label, quantity and price, and a kind (`magazine`, `doujinshi`, `goods`,
  `bag`, `unknown`; owner, 2026-12-18), and counts in the totals; none creates a
  copy. Leaving them out would leave a gap on most receipts. A 同人誌 line may
  instead name a 同人誌 copy the owner picks.
- **What the owner knew at purchase time.** For each line, `record_purchase`
  records the copy's status just before the purchase (`want`, `queued`,
  `in cart`, `pending`, …), or that the ISBN's 体現形 had no copy the line could
  take (`no_copy_to_attach`), or that the ISBN was in no 体現形
  (`isbn_not_in_database`: the line became a queued add). It is a stored fact,
  filled in by the function; the owner enters nothing. A line whose prior fact
  was never captured (recorded before this change, or loaded from Airtable) has
  no row, and nothing reads that as a value. A receipt entered after the fact
  gets the status at entry time, not at the time on the receipt.
- **Why each line was bought, as three facts** (owner, 2026-12-18), each in a
  relation with a row only once the fact is established (a missing fact is a
  missing row, ADR-006 §3):
  - **Was it on a list?** `on_list` (prior status `research`, `queued`, `want`,
    `in cart`, `out of print`) or `not_on_list` (prior status `pending`, a new
    copy with no copy to attach to, or an ISBN not in the database). No row when
    the prior fact wasn't captured, or the copy was already owned (a past
    receipt on an owned copy);
  - **Its work in the collection:** `followed_series` (the 著作 discovery
    follows), `collected_work` (an existing 著作 it doesn't follow: a finished
    series, an older volume, another edition) or `new_work` (the add processor
    created it). Stored in one table, `purchase_line_work` (owner, 2026-12-18),
    written by `record_purchase` for a copy line when it is recorded, by the add
    processor for a bought add when it is processed, and by the Airtable loader
    and the migration for their lines;
  - **Had discovery found it before the purchase?** `found_before_purchase` or
    `not_found_before_purchase`, only where provenance supports it (owner,
    2026-12-18): read from the origin of the line's 体現形 (below) against the
    purchase's time when discovery created it, and for an ISBN not in the
    database, not found, when the purchase was after discovery began running.
    Every other line (Airtable-origin, manual, no origin, a purchase from before
    discovery existed) has no row.

  A summary view, `purchase_line_why`, joins the three for reading and stores
  nothing (kept by the owner, 2026-12-18). A bought add not yet processed
  (queued or kept) already has the facts true at purchase, `not_on_list` and,
  after discovery began, `not_found_before_purchase`, and waits only for its
  work fact, in a separate view of lines awaiting resolution (owner,
  2026-12-18); the kept-add path is the separate change
  `add-status-and-pending-release` (#280/#281).

- **Origin records** (owner, 2026-12-18: "Provenance is interesting to me, and
  there is value when refining the design of the platform to being able to trace
  the existence of a volume in the collection all the way back to its origin").
  Every 体現形 and 個別資料 records who or what created it, when, and the source
  record: loaded from Airtable (the table and record), discovery (the run, the
  NDL record, and whether the JPRO harvest or the monthly search found it), a
  shop add (the add), checkout or reconciliation (the purchase line), or by
  hand. Each writer records it in the transaction that creates the row,
  including the discovery worker, which is changed and rebuilt; existing rows
  get the origin the database can show, and none where it shows none (design
  D22). Origin for 著作 is a future goal (owner, 2026-12-18; issue #293). A row
  inserted with no origin becomes `manual` at commit, recording the role that
  wrote it, so a mistaken `manual` can be found (design Risks).

- **A purchase's label** (owner, 2026-12-18):
  `YYYY-MM-DD HH:MM <store's English name>`, the Airtable naming pattern
  extended with the time, for scanning the list and as its sort order. Derived,
  never stored (ADR-006 §6): a function over 購入 and its 小売店. The time is
  the store's local time, so a store needs its time zone (Beaverton and New York
  differ, so the country is not enough): a new `小売店` column, an IANA zone
  such as `America/Los_Angeles`, defaulting from the country (`jp` →
  `Asia/Tokyo`, `us` → `America/Los_Angeles`, the owner's home) and editable. An
  online store has the zone its own order records use (design D10).
- **Store names** (owner, 2026-12-18): `小売店.title` is split into an English
  name and a Japanese name, two columns that replace it
  (`Kinokuniya Shinjuku Main Store (紀伊國屋書店 新宿本店)` →
  `Kinokuniya Shinjuku Main Store` and `紀伊國屋書店 新宿本店`). The English
  name is required, and with the location is the store's key.
- **The membership fee.** A discount program (such as the Kinokuniya member
  card) records the fee paid and the period it covers, so a year's discounts can
  be set against the year's fees in one view.
- **Reconciling past receipts** (new capability):
  - A purchase can be recorded as a **past receipt**. Its lines may then attach
    to copies in an owned status (`purchased`, `shelved`, …) that have no
    purchase line, leaving their status as it is.
  - Lines are matched to copies by ISBN where one is printed, and otherwise by
    title and volume number after NFKC normalization (BOOK-OFF prints
    `ｳｨｷｯﾄﾞｽﾎﾟｯﾄ` and `!`) and reading notations such as `(1)`, `(VOLUME1)`,
    `(だい4かん)`. The owner confirms title matches. A category-only line
    (「大人コミック」) needs the owner to pick a copy, or stays unmatched.
  - Before anything is written, the lines that disagree are listed: an ISBN not
    in the database (it becomes a bought add, as the three 丸善ジュンク堂 ISBNs
    and とんがり帽子のアトリエ 2 on the 蔦屋 receipt would); a copy whose status
    says it was not bought (a `queued` copy on the 蔦屋 receipt); a copy already
    on another receipt; a title with no match or several.
  - It runs as a script over CSV transcriptions, writing an xlsx review file the
    owner fills in, then recording each confirmed receipt (owner, 2026-12-18;
    design D14–D16). Receipts run to 52 lines, so not on the phone; a desktop
    page is a follow-up issue.

- **Several copies of one ISBN in one purchase** (owner, 2026-12-18). The board
  lets the same ISBN go on a purchase more than once, to buy a copy for a
  friend; each add after the first asks for confirmation, and cancelling adds
  nothing. Each copy is its own line and its own 個別資料. The first is
  `purchased` and every further one `duplicate`; the owner changes the status of
  a copy they keep. A receipt line with a quantity above 1 becomes that many
  lines.
- **A volume already owned is a `duplicate` too, and can be carted again**
  (owner, 2026-12-18, after Gate 2; found with a volume bought on a 2026-12-11
  receipt and again on 2026-12-18). A line whose 体現形 already has an owned
  copy, from an earlier purchase or the catalogue, gets a `duplicate` copy, so
  whichever purchase is recorded later holds it. The lookup's owned result gets
  「カゴに入れる」, after one confirmation, which puts an ISBN line on the 会計
  board; the board marks lines of owned volumes 複本. A late receipt doesn't
  take a copy that is `in cart`.
- **Loading the Airtable purchases** (owner, 2026-12-18; fixes #14). The loaders
  never loaded Airtable's 購入 table, so euterpe has no purchases. A new loader
  step reads each Airtable purchase and its linked copies into the new shape:
  currency from the totals present or the store's country, one line per copy
  with no price, the date at 12:00 in the store's zone with #14's one-minute
  offsets for same-store, same-day purchases, no fact of what was known before
  the purchase (it was never captured), and `status` mapped one to one. The
  owner-typed name is only checked against the date and store. A reconciled
  receipt replaces the loaded purchase it matches.

### Where "following a series" lives today

There is no follow flag. The discovery worker treats a series as followed when
it is a Japanese 表現形 whose 著作 has a `連載状況` other than `完結` or
`打ち切り` (`scripts/discover/series.py`, design D2 of `discovery-workers`; the
view `due_discovery_source` applies the same filter to `discovery_source`). An
bought add's work is recorded by what the add processor did: created a 著作,
matched an existing one that discovery follows, or matched one it does not
(owner, 2026-12-18; design D8), and a bought copy's by the same test when its
line is recorded. The test is also written as the SQL function `is_followed`,
which `apply_add` calls and a parity test checks against `series.py`.

### The smoke-test receipts

- **Receipt A**, 2026-12-11 12:20: 5 books, list $89.95, discounts −$9.00, tax
  $6.98 (8.625%), total $87.93.
- **Receipt B**, 2026-12-04 13:00: 10 books and 1 magazine, list $211.89,
  discounts −$21.20, tax $16.45, total $207.14.
- Of the 15 book ISBNs, on euterpe today: 2 have `want` copies, 2 have `pending`
  copies (found by the discovery worker on 2026-12-15, after both receipts), and
  11 are absent. One is a 979-8 ISBN (an English-language book); the rest are
  978-4.
- Entered now, the two `pending` copies record `pending` as their status before
  the purchase. They read `not_on_list` and `followed_series`, and, as they were
  created after both receipts' times, `not_found_before_purchase`; the 2 `want`
  copies' 体現形 came from Airtable, so they have no discovery fact; the 11
  absent ISBNs are `not_on_list`, with no discovery fact either (both receipts
  precede discovery's earliest run on record), and wait in the unresolved view
  for their work fact until their adds are processed (design D7).
- The seven Japanese receipts in `receipt-examples.md` are the reconciliation's
  test cases.

## Capabilities

### New Capabilities

- `ingestion/receipt-reconciliation`: matching a past receipt's lines to copies
  already in the catalogue, listing the lines that disagree, and recording the
  confirmed receipt once.
- `catalog/provenance`: the origin of every 体現形 and 個別資料 (its source,
  time and source record), the origins given to existing rows, and tracing a
  copy back to them.

### Modified Capabilities

- `catalog/purchases` (from `shopping-pwa`): amounts in dollars, per-line
  discounts, tax as the receipt prints it with derived totals, uncatalogued
  lines, past receipts attaching to owned copies, the status recorded before the
  purchase, the three facts of why each line was bought (the discovery fact read
  from origins), customs duties, discount programs with their fees, a store's
  English and Japanese names and time zone, a purchase's label, and a copy of a
  volume already owned recorded as `duplicate`.
- `catalog/volume-drafts` (from `shopping-pwa`): a bought add keeps its line's
  amounts in either currency, with its discounts, and its line keeps "ISBN not
  in the database" as its kind before the purchase once processed, and records
  where its work stands; any add records itself as the origin of what it
  creates; a bought add of an owned volume is a `duplicate`.
- `client/shopping-pwa` (from `shopping-pwa`): the 会計 board takes yen or
  dollars (from the store's country, switchable), a discount per line with a
  percentage helper, uncatalogued lines, the tax rate, whether prices exclude
  tax and whether the sale was 免税, an editable date and time read on the
  store's clock, and a new store's English and Japanese names and country; a
  line of an owned volume is marked 複本, and an owned lookup result can be put
  in the cart after a confirmation.
- `ingestion/airtable-loaders`: the store loader splits a store's name into its
  English and Japanese names; a new step loads Airtable's purchases with their
  copies; loaded rows record their origin.
- `ingestion/discovery`: a discovered volume records its origin: the run, the
  NDL record and the lane.

## Impact

- **Schema:** one migration (design D1–D12): the `currency` enum and
  discriminators, replacing the `_jpy`/`_usd` receipt columns; one
  `purchase_line` per receipt line, with the per-line discounts, uncatalogued
  lines and the status-before-purchase fact; the per-rate tax and the receipt's
  basis and customs duties; past receipts in `record_purchase`; the discount
  program and fee tables; the store's names and time zone; the derived totals,
  the label and the views; one work table; the origin tables, their trigger and
  their backfill (design D22); pgTAP tests and a regenerated `manga.sql`.
  Existing purchases are carried over.
- **The add processor:** `apply_add` (SQL) attaches a bought add's existing line
  to its copy, records the line's work, records the origin of what it creates,
  and makes a further copy of an ISBN `duplicate`; `adds.py` doesn't change.
- **The discovery worker** (`scripts/discover/`): the NDL record's identifier is
  read from both parsers, and `create_volume` writes the origin with the run,
  record and lane; `dismiss_discovered` deletes a dismissed row's origin.
- **Loaders:** `volumes.py` and `doujinshi.py` record the origin of each row
  they insert.
- **Airtable purchases:** `scripts/load/purchases.py`, the `購入` entry in
  `config.AIRTABLE_TABLES`, `--only 購入`, and its review report; the Airtable
  schema is re-exported and diffed before it runs (design D21).
- **Store readers:** the stores loader, the seed and `seed/store-layouts.toml`
  read the new name columns.
- **App:** `app/shop/cart.js`, `app.js`, `i18n.js` (labels), and WebKit tests.
- **Reconciliation:** `scripts/receipts/` and two `mise` tasks, with openpyxl as
  a new dependency, and tests built from the seven Japanese receipts. The
  transcriptions in `data/receipts/` are gitignored; test fixtures are cut down
  from them, without staff names or payment references.
- **Deploy:** `deploy:sync` and `deploy:migrate`, after `shopping-pwa`'s own
  deploy, then the owner rebuilds and restarts the worker (`build worker`,
  `up -d worker`, `deploy/README.md` step 12) in the same sitting, away from its
  daily run.
- **Owner:** enters the two dollar receipts as the smoke test, records the
  membership fee in Studio, and confirms the past receipts' matches.

## Relies on / affects

- **ADR-006:** §7 gains the lines' `currency` discriminator; the net price, the
  derived totals and the kinds are computed, not stored; a missing relationship
  (a line with no discount, a discount with no program, a line with no copy) is
  a side table, never a NULL; each origin source's record is a side table of its
  own, checked by a trigger (design D22).
- **ADR-007:** `record_purchase` stays SERIALIZABLE and idempotent by op id.
- **ADR-008:** new names are English (design D17); related to #228 (`tax_jpy`'s
  Japanese name), for which the receipts
  give 消費税等, 内税, 課税対象額 and 免税 as input.
- **ADR-001 §14:** magazines are 著作 with `edition_type = '雑誌'`; this change
  records a magazine line without cataloguing it.
- **Specs:** `ingestion/discovery` (where `pending` copies come from, and the
  followed-series definition); `catalog/collection-model` (the owned statuses).
- **Issues:** #83, #220, #228, #14 (the purchases loader, fixed here), #229
  (online orders rely on shipping in the receipt's currency).
- **Rules:** `.claude/rules/schema.md` (Currency), amended here.

## Non-goals

- A report screen in the app. The views are read in Studio or SQL.
- Per-line tax, or the receipt's per-line taxable flag (`T`, `内`): tax is per
  rate for the whole receipt (design.md, Q5).
- Exchange rates, or converting a dollar receipt to yen.
- Points (none used on any receipt so far; design.md, Q12).
- Recording a 体現形's 本体価格 from the 192 bar (design.md, Q11): an issue.
- A desktop `/receipts/` page for reconciliation: a follow-up issue.
- Scanning a magazine's 491 code onto the 会計 board: an issue after the trip.
- A time zone per purchase, or for where the owner was.
- Cataloguing magazines, goods or in-store-coded 同人誌.
- Online orders and e-commerce (#229), which will rely on this change's shipping
  in the receipt's currency.
- A `fees` amount on 購入 (owner, 2026-12-18): it was meant for packaging and
  assembly fees charged by US services such as Manga Republic, and no Airtable
  purchase has one. A later migration can add it if use cases justify.
- Reconstructing a late receipt's statuses as they stood on its date (beyond the
  discovery fact, which compares the origin's time with the purchase's, design
  D7).
- Origin records for 著作, 表現形 and 巻 (design D22 records them for 体現形
  and 個別資料). Origin for 著作 is a future goal, a later change (owner,
  2026-12-18; issue #293).
- Entering duties or shipping on the 会計 board (design D5).
