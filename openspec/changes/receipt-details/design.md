# Design: receipt-details

Step 2 of the change (2026-12-18). The scope is the proposal the owner approved
at Gate 1 on 2026-12-18 (comment on #253). The requirements are the spec deltas
in this folder; `receipt-examples.md` is the design input. This document says
how to build them.

Every question the Gate 1 stub left open (Q1–Q13) is now a decision. Each says
who decided it:

- **owner, 2026-12-16** or **owner, 2026-12-18:** the owner's ruling;
- **recommendation, not objected to at Gate 2 prep 2026-12-18:** Claude's
  recommendation from the stub, which the owner did not object to; open to
  change at Gate 2;
- **Claude, Gate 2:** a call made while writing this design that the owner has
  not seen. These are also listed under "Calls for the owner" at the end.

The table at the end maps each question to its decision.

## Context

- `shopping-pwa` (#83) put `購入`, `purchase_item`, `purchase_op`, `shop_add`,
  `shop_add_purchase`, `record_purchase`, `apply_add` and the 会計 board on main
  (#242, migrations `20261215000100`–`300`). Its deltas are not archived yet;
  this branch is rebased onto main after that archive.
- Today a 購入 has `total_jpy`, `total_usd`, `tax_jpy`, `shipping_jpy` and
  `fees_jpy`; a line (`purchase_item`, keyed by `(購入_id, 個別資料_id)`) has
  `price_jpy` and `price_usd`; a bought add (`shop_add_purchase`) has
  `price_jpy`. `record_purchase` takes yen only and refuses a copy that is not
  buyable (`is_buyable`: `pending`, `research`, `queued`, `want`, `in cart`,
  `out of print`).
- `小売店` has `title` (NOT NULL), `store_location`, `homepage_url`, `notes` and
  `country` (`territory`, default `jp`), with the natural key
  `UNIQUE NULLS NOT DISTINCT (title, store_location)`. Live titles look like
  `Kinokuniya Shinjuku Main Store (紀伊國屋書店 新宿本店)`, `Kinokuniya SF`,
  `Comiket (コミケット)` and `cdjapan`. `title` is read by `record_purchase`
  (new stores), the stores loader (`scripts/load/stores.py`), the seed
  (`scripts/seed/seed.py`, `seed/store-layouts.toml`), the shop app (`lists.js`
  `storeLabel`/`storeKey`/`sameStore`, `cart.js`, `app.js`) and tests. No view
  reads it.
- euterpe has no 購入 or `purchase_item` rows (read-only check, 2026-12-16): the
  Airtable 購入 table was never loaded (the loaders read only each volume's
  `購入日 (from purchase)`; #14 is the purchases loader, open, and D21 builds
  it). This change may deploy after the trip, though, when the 会計 board will
  have written trip purchases in the old shape, so the migration carries rows
  over (D1).
- The 会計 board (`app/shop/cart.js`) reads every money field as whole yen
  (`parseYen`), reads the `datetime-local` input in the device's zone
  (`new Date(form.purchased_at.value)`), and sends
  `{小売店_id | new_store_title, new_store_location, purchased_at, lines, total_jpy, tax_jpy}`
  through the outbox. Queued payloads outlive an app update.
- Nothing in the repo builds an xlsx today. The authority review workbook (#255)
  is a one-off script in the main checkout's gitignored
  `data/oneoff/authority_review_xlsx.py` (openpyxl): yellow columns to fill, a
  Decision column with a fixed list, an About sheet, written read-only. It has
  no read-back step. D16 follows that shape and adds the read-back.
- The receipt transcriptions are seven TSVs in the main checkout's
  `data/receipts/`, each with its own columns (`category`, `price_jpy`, `code`,
  `addon`, `title`, `qty`, `volume`), and nothing about the receipt itself (the
  store, time, total or tax).

## Goals / Non-Goals

**Goals:** the spec deltas, in one migration, the board changes and a
reconciliation script, so that:

- the two Kinokuniya San Francisco receipts can be entered on the board in
  dollars, with their discounts and tax, and the two `want` lines come out
  "planned";
- the seven Japanese receipts in `receipt-examples.md` can be reconciled from
  CSV transcriptions through an xlsx the owner fills in, and recorded once each;
- a purchase has a readable label, `YYYY-MM-DD HH:MM <English store name>`, in
  the store's local time;
- the purchases already in Airtable are loaded into the new shape, one 購入 per
  Airtable purchase with a line per linked copy (D21; fixes #14);
- one purchase can hold several copies of one ISBN, after a confirmation on the
  board, the first `purchased` and the others `duplicate` (D12, D13).

**Non-goals:** those in the proposal (a report screen, exchange rates, points,
cataloguing magazines, goods and in-store-coded 同人誌, online orders #229,
changing the Airtable loaders' purchase data). Also:

- **A desktop `/receipts/` page** for reconciliation (owner, 2026-12-18): a
  follow-up issue, which the owner files. The matching rules live in one module
  (D15), so a page can reuse them.
- **Scanning a 491 code onto the board as a magazine line** (Q4; owner,
  2026-12-18): an issue after the trip, which the owner files. On the board, a
  magazine is an uncatalogued line typed by hand.
- **The per-line taxable flag** (`T`, 「内」) (Q5; recommendation, not objected
  to at Gate 2 prep 2026-12-18). Tax is per purchase and rate.
- **A 体現形's 本体価格 from the 192 bar or JPRO** (Q11; recommendation, not
  objected to at Gate 2 prep 2026-12-18): an issue, which the owner files. No
  existing issue covers it (`gh issue list --state all --search "本体価格"`
  finds only #228, the tax column's name). The transcriptions keep the second
  code in their `addon` column, and the review only warns when a price disagrees
  with it (D15).
- **Points** (Q12; recommendation, not objected to at Gate 2 prep 2026-12-18).
  Should they appear, they are a discount program whose "discount" is a payment,
  which D4's tables can take later.
- **A per-purchase time zone,** or one for where the owner was (D10).
- **Several discounts per line on the board.** The schema takes several; the
  board enters one per line, which covers every receipt so far.

## Schema at a glance

One migration, `<timestamp>_receipt_details.sql` (the plan picks the timestamp).
Names in **bold** are new.

| Object                                             | Kind     | Key                                                                    | Notes                                                                                                                                                                          |
| -------------------------------------------------- | -------- | ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **`currency`**                                     | enum     |                                                                        | `jpy`, `usd` (D2)                                                                                                                                                              |
| `購入`                                             | table    | `id`; natural key unchanged; **UNIQUE (`id`, `currency`)**             | `currency`, `total`, `shipping`, `fees`, `settled_amount`, `settled_currency`, `prices_exclude_tax`, `tax_free`; the `_jpy`/`_usd` columns dropped (D2, D5)                    |
| **`purchase_line`**                                | table    | `id`; UNIQUE (`購入_id`, `line_number`); UNIQUE (`id`, `currency`)     | every receipt line: its price, in the 購入's currency (D3)                                                                                                                     |
| `purchase_item`                                    | table    | `purchase_line_id`; UNIQUE `個別資料_id`                               | reshaped: a line that is a copy (D3)                                                                                                                                           |
| `shop_add_purchase`                                | table    | `shop_add_id`; UNIQUE `purchase_line_id`                               | reshaped: a line that queued an add (D3)                                                                                                                                       |
| **`purchase_line_uncatalogued`**                   | side     | `purchase_line_id`                                                     | `kind`, `label`, `code`, `quantity` (D3)                                                                                                                                       |
| **`uncatalogued_kind`**                            | enum     |                                                                        | `magazine`, `doujinshi`, `goods`, `bag`, `unknown` (D3)                                                                                                                        |
| **`purchase_line_discount`**                       | table    | `id`; UNIQUE (`purchase_line_id`, `position`)                          | amount and printed name, in the line's currency (D4)                                                                                                                           |
| **`discount_program`**                             | table    | `id`; UNIQUE `name`                                                    | a member card or other program (D4)                                                                                                                                            |
| **`discount_program_store`**                       | link     | (`discount_program_id`, `小売店_id`)                                   | the stores a program covers (D4)                                                                                                                                               |
| **`discount_program_fee`**                         | table    | (`discount_program_id`, `period_start`)                                | `period_end`, `currency`, `amount` (D4)                                                                                                                                        |
| **`purchase_line_discount_program`**               | side     | `purchase_line_discount_id`                                            | the program a discount was given under (D4)                                                                                                                                    |
| **`purchase_tax`**                                 | table    | (`購入_id`, `rate`); UNIQUE (`購入_id`, `rate`, `currency`)            | the tax per rate (D5)                                                                                                                                                          |
| **`purchase_tax_base`**                            | side     | (`購入_id`, `rate`)                                                    | the base as printed, and whether it includes the tax (D5)                                                                                                                      |
| **`purchase_line_prior_status`**                   | side     | `purchase_line_id`                                                     | the copy's status just before the call; no row when not captured (D6)                                                                                                          |
| **`purchase_line_prior_kind`**                     | side     | `purchase_line_id`                                                     | `no_copy_to_attach` or `isbn_not_in_database`; no row when not captured (D6)                                                                                                   |
| **`prior_kind`**                                   | enum     |                                                                        | those two values (D6)                                                                                                                                                          |
| **`shop_add_new_work`**                            | side     | `shop_add_id`                                                          | the processor created the 著作 for this add (D8)                                                                                                                               |
| **`shop_add_followed_work`**                       | side     | `shop_add_id`                                                          | the add went to a 著作 that discovery follows (D8)                                                                                                                             |
| **`shop_add_collected_work`**                      | side     | `shop_add_id`                                                          | the add went to an existing 著作 that discovery doesn't follow (D8)                                                                                                            |
| **`purchase_line_copy_work`**                      | side     | `purchase_line_id`                                                     | `work`: a copy line's 著作 was followed or not when recorded (D8)                                                                                                              |
| **`line_listing`**, **`line_work`**                | enum     |                                                                        | `on_list`, `not_on_list`; `followed_series`, `collected_work`, `new_work` (D7)                                                                                                 |
| **`line_discovery`**                               | enum     |                                                                        | `found_before_purchase`, `not_found_before_purchase` (D7)                                                                                                                      |
| `小売店`                                           | table    | `id`; **UNIQUE NULLS NOT DISTINCT (`english_name`, `store_location`)** | `title` replaced by **`english_name`**, **`japanese_name`**; **`time_zone`** (D9, D10)                                                                                         |
| **`net_price(purchase_line)`**                     | function |                                                                        | price less discounts (D4)                                                                                                                                                      |
| **`tax(購入)`**                                    | function |                                                                        | the sum of its tax rows (D5)                                                                                                                                                   |
| **`derived_total(購入)`**, **`amount_paid(購入)`** | function |                                                                        | from the lines, tax, shipping and fees (D5)                                                                                                                                    |
| `effective_rate(購入)`                             | function |                                                                        | redefined: settled per receipt unit (D2)                                                                                                                                       |
| **`local_purchased_at(購入)`**                     | function |                                                                        | the time on the store's clock (D11)                                                                                                                                            |
| **`label(購入)`**                                  | function |                                                                        | `YYYY-MM-DD HH:MM <english_name>` (D11)                                                                                                                                        |
| **`default_time_zone(territory)`**                 | function |                                                                        | a country's default zone (D10)                                                                                                                                                 |
| **`is_followed(著作)`**                            | function |                                                                        | discovery's followed-series test, in SQL (D8)                                                                                                                                  |
| **`fill_store_time_zone`**                         | trigger  | BEFORE INSERT OR UPDATE OF `time_zone` on `小売店`                     | defaults and checks the zone (D10)                                                                                                                                             |
| **`check_purchase_line`**                          | trigger  | deferred constraint trigger                                            | each line's shape, prior fact and discounts (D3, D4, D6)                                                                                                                       |
| `record_purchase`                                  | function |                                                                        | new signature; a further copy of an ISBN in one purchase is `duplicate` (D12)                                                                                                  |
| `apply_add`                                        | function |                                                                        | links the add's existing line; records one of `shop_add_new_work`, `shop_add_followed_work`, `shop_add_collected_work`; a further copy of an ISBN is `duplicate` (D3, D8, D12) |
| **`purchase_line_listing`**                        | view     |                                                                        | was the line on a list: a row only when established (D7)                                                                                                                       |
| **`purchase_line_work`**                           | view     |                                                                        | the line's work: followed, collected or new (D7)                                                                                                                               |
| **`purchase_line_discovery`**                      | view     |                                                                        | had discovery found it before the purchase (D7)                                                                                                                                |
| **`purchase_line_why`**                            | view     |                                                                        | the three above joined onto the line, for reading (D7)                                                                                                                         |
| **`purchase_line_unresolved`**                     | view     |                                                                        | bought adds still `queued` or `kept`: lines awaiting resolution (D7)                                                                                                           |
| **`purchase_summary`**                             | view     |                                                                        | one row per 購入: label, totals, checks (D11)                                                                                                                                  |
| **`discount_program_savings`**                     | view     |                                                                        | per program, year and currency: discounts and fees (D4)                                                                                                                        |

Every FK is `ON DELETE RESTRICT`; every entity and link table gets `created_at`,
`modified_at` and a `set_…_modified_at` trigger; FK columns get an index where a
key doesn't cover them. `COMMENT ON` text cites `catalog/purchases` and, where
it explains a construct, ADR-006 §6 (derived values) or §7 (the `currency`
discriminators). Every new function gets explicit `GRANT EXECUTE` and
`REVOKE … FROM PUBLIC` (#114 stays open; D20).

## Decisions

### D1. One migration, which carries existing rows over

The migration reshapes 購入 and its lines in place and moves any rows it finds;
it does not refuse a non-empty table. euterpe had none on 2026-12-16, but the
trip starts on 2026-12-25 and this change may deploy after it, when the board
will have written purchases in the old shape.

- **購入:** `currency := 'usd'` where only `total_usd` is set, else `'jpy'` (the
  board writes yen only); `total := total_jpy` (or `total_usd`); `shipping`,
  `fees` from the `_jpy` columns. `tax_jpy` becomes one `purchase_tax` row at
  rate 10 with no base (the board's only rate). A 購入
  with both `total_jpy` and `total_usd` becomes `jpy` with `total_usd` as its
  settled amount in `usd`.
- **Lines:** each `purchase_item` row becomes a `purchase_line` (numbered per
  購入 by `created_at`, then `個別資料_id`) with `price := price_jpy`, and a
  `purchase_item` row pointing at it; each `shop_add_purchase` row likewise,
  numbered after them. They get no prior status or kind (D6: not captured),
  except a bought add's, which gets `isbn_not_in_database` (it can only have
  come from an ISBN no 体現形 had). A copy line gets its
  `purchase_line_copy_work` row, evaluated by `is_followed` when the migration
  runs (D8); an add line already processed gets no work row (nothing recorded
  it).
- **Stores:** D9's split, applied to every 小売店 and to the ledger's records of
  the stores loader.
- **Old columns** go last: `total_jpy`, `total_usd`, `tax_jpy`, `shipping_jpy`,
  `fees_jpy` on 購入; `price_jpy`, `price_usd` on `purchase_item`; `price_jpy`
  on `shop_add_purchase`; `title` on 小売店. The old `record_purchase` signature
  is dropped (D12).
- **Tested** by applying the migrations up to `20261215000300`, inserting a
  board-shaped purchase with an ISBN line, a copy line and tax, and a store
  titled `X (Y)`, then this migration, and checking the result (`db:test`'s
  `--migrations` flag, as the doujinshi guard tests did).

**Rejected:** a guard that refuses non-empty tables (it would block the deploy
after the trip); dropping and recreating the tables (loses trip purchases).

### D2. The receipt currency on 購入 (owner, 2026-12-16)

- `CREATE TYPE currency AS ENUM ('jpy', 'usd')`.
- 購入 gains `currency currency NOT NULL` and `UNIQUE (id, currency)`, the
  target of the line tables' discriminator FKs. A 購入's currency can't change
  while it has lines or tax rows (the FKs are `ON UPDATE NO ACTION`); to fix
  one, delete its lines in Studio first.
- Amounts in the receipt's currency, all `numeric(10, 2)`, optional, and never
  negative: `total`, `shipping`, `fees`. Each has a CHECK
  `currency <> 'jpy' OR x = trunc(x)` (whole yen).
- The settled amount: `settled_amount numeric(10, 2)` and
  `settled_currency currency`, with CHECK
  `num_nonnulls(settled_amount, settled_currency) IN (0, 2)`, CHECK
  `settled_amount >= 0`, and the whole-yen CHECK on `settled_currency`. The
  settled currency is a fact of its own, not a discriminator (ADR-006 §7).
  Studio is where it is entered; neither the board nor the reconciliation sets
  it.
- `effective_rate(購入)`: `settled_amount / total`, as `numeric(12, 4)`, when
  `settled_currency <> currency` and both are positive; NULL otherwise.
  The 紀伊國屋書店 新宿本店 receipt's ¥7,557 settled as $48.37 gives 0.0064.
- **Why:** the owner's ruling (decision 8 of the stub): one value in the
  receipt's currency, never a pair; settled amount and currency configurable.

### D3. Lines: one `purchase_line` per receipt line, with three kinds (Q4: owner, 2026-12-18)

A discount, a prior fact and the three why-bought facts each belong to a receipt
line, and a line can be a copy, a bought add, or something not catalogued. One
supertype keeps those facts in one place.

- **`purchase_line`:** `id serial`, `購入_id integer NOT NULL`,
  `currency currency NOT NULL`, `line_number integer NOT NULL CHECK (> 0)`,
  `price numeric(10, 2)` (NULL when not entered; ADR-006 §4 tolerates it, as it
  did `price_jpy`), CHECK `price >= 0`, the whole-yen CHECK.
  - FK `(購入_id, currency)` → `購入 (id, currency)`.
  - Natural key `UNIQUE (購入_id, line_number)`: the line's place on the
    receipt, as `record_purchase` receives them.
  - `UNIQUE (id, currency)` for the discount's discriminator FK.
  - `FD: 購入_id -> currency`, in the harness's FD exemptions (ADR-006 §7).
- **`purchase_item`** becomes `purchase_line_id integer PRIMARY KEY` →
  `purchase_line`, `個別資料_id integer NOT NULL UNIQUE` → `個別資料`. **One
  purchase line per copy, ever** (Claude, Gate 2): a copy is one physical
  object, bought once; a copy that is resold and bought back is a new
  個別資料. This makes "a copy already on another receipt" a key, not only a
  check in `record_purchase`.
- **`shop_add_purchase`** becomes `shop_add_id integer PRIMARY KEY` →
  `shop_add`, `purchase_line_id integer NOT NULL UNIQUE` → `purchase_line`. When
  `apply_add` settles a bought add, it inserts the `purchase_item` row for **the
  same line**: the price, discounts and prior fact stay where they are, and
  nothing is copied. The line is then both an add's and a copy's.
- **`purchase_line_uncatalogued`:** `purchase_line_id integer PRIMARY KEY`,
  `kind uncatalogued_kind NOT NULL`, `label text NOT NULL` (as printed, not
  blank), `code text` (as printed, digits only, CHECK `code ~ '^[0-9]+$'`),
  `quantity integer NOT NULL DEFAULT 1 CHECK (quantity >= 1)`. The line's price
  is the amount printed for all of them (SHIBUYA TSUTAYA: quantity 3, ¥2,640).
  `uncatalogued_kind`: `magazine`, `doujinshi`, `goods`, `bag`, `unknown`.
  Savings and the why-bought views leave out bags and goods by kind.
- **A 同人誌 line may name a 同人誌 copy** the owner picks (owner, 2026-12-18):
  it is then a `purchase_item` line to that 個別資料 (whose exclusive FK points
  at the 同人誌), not an uncatalogued one. Its in-store code is not kept
  (Claude, Gate 2: the transcription keeps it; the copy is the fact that
  matters).
- **Shape, checked at commit** by the deferred constraint trigger
  `check_purchase_line()` on `purchase_line`, `purchase_item`,
  `shop_add_purchase`, `purchase_line_uncatalogued`, the prior tables and
  `purchase_line_discount`. For each line touched: it is uncatalogued, or it is
  a copy or an add (or both), never neither and never uncatalogued and another;
  and D4's and D6's rules. Fails with 23514 naming the line.
- A line on the board or a receipt with quantity 2 of one ISBN becomes two
  lines, one per copy (the reconciliation splits it, D15; the board adds each
  after a confirmation, D13). Several lines of one ISBN in one 購入 are allowed
  (owner, 2026-12-18): each is its own 個別資料, so `UNIQUE (個別資料_id)`
  holds; D12 says which copy each takes and what status it gets.
- **Rejected:** a price and currency on each of three line tables, with a
  discount table per kind or an exclusive FK from one discount table to three
  (repeats every rule three times); copying a bought add's price and discounts
  onto a new `purchase_item` row when it is processed (two stored copies of one
  fact); the label and code alone with the kind read from the code's prefix (Q4
  (b): a bag and goods both have in-store codes).

### D4. Discounts, net price, and programs with fees (Q1: owner, 2026-12-16; Q2: recommendation, not objected to at Gate 2 prep 2026-12-18)

- **`purchase_line_discount`:** `id serial`,
  `purchase_line_id integer NOT NULL`, `position smallint NOT NULL CHECK (> 0)`,
  `currency currency NOT NULL`,
  `amount numeric(10, 2) NOT NULL CHECK (amount > 0)`, the whole-yen CHECK,
  `name text NOT NULL` (as printed, not blank, such as `PROM DISC. 10%`).
  - FK `(purchase_line_id, currency)` → `purchase_line (id, currency)`, so the
    currency is the line's, which is the 購入's.
  - Natural key `UNIQUE (purchase_line_id, position)`.
  - `FD: purchase_line_id -> currency`, an FD exemption (ADR-006 §7, D19).
- **Rules** (in `check_purchase_line`): a line with a discount has a price, and
  its discounts don't sum to more than its price.
- **`net_price(purchase_line)`:** `price` less the sum of its discounts; NULL
  when `price` is NULL. Computed, not stored (ADR-006 §6).
- **Programs:**
  - `discount_program`: `id serial`, `name text NOT NULL UNIQUE` (not blank),
    `notes text`.
  - `discount_program_store`: `(discount_program_id, 小売店_id)` primary key:
    the stores a program covers (a chain's card covers several stores, and not
    紀伊國屋書店 新宿本店).
  - `discount_program_fee`: `discount_program_id`, `period_start date`,
    `period_end date` (CHECK `period_end >= period_start`),
    `currency currency NOT NULL` (the fee's own; not a discriminator),
    `amount numeric(10, 2) NOT NULL CHECK (amount > 0)`, the whole-yen CHECK,
    `notes`. Primary key `(discount_program_id, period_start)`.
  - `purchase_line_discount_program`: `purchase_line_discount_id` primary key →
    `purchase_line_discount`, `discount_program_id NOT NULL`. A discount outside
    any program has no row (ADR-006 §3).
- The owner records programs, their stores and fees in Studio. The board links a
  discount to a program when the board's store is covered by exactly one program
  (D13); otherwise none, and the owner can add the row in Studio.
- **`discount_program_savings`:** per program, calendar year and currency: the
  sum of its discounts on lines bought that year (the year of
  `local_purchased_at`, D11) and the sum of fees whose `period_start` falls in
  that year. A full outer join of the two, so a year with fees and no discounts
  shows.
- **Why (b) over (a) free text:** a printed name can vary between receipts and
  stores; the fee needs a period and a currency, which a name can't carry. (c),
  the fee as a 購入, has nowhere for the period and is about copies.

### D5. Tax as the receipt prints it, and the derived totals (Q13: owner, 2026-12-16)

- **`purchase_tax`:** `購入_id`, `rate numeric(6, 3) NOT NULL` (CHECK
  `rate >= 0 AND rate < 100`; 10.000, 8.000, 8.625),
  `currency currency NOT NULL`, `tax numeric(10, 2) NOT NULL CHECK (tax >= 0)`,
  the whole-yen CHECK. Primary key `(購入_id, rate)`; FK `(購入_id, currency)` →
  `購入`; `UNIQUE (購入_id, rate, currency)` for the base's FK.
  `FD: 購入_id -> currency` (exemption).
- **`purchase_tax_base`:** `(購入_id, rate)` primary key, `currency`,
  `base numeric(10, 2) NOT NULL CHECK (base >= 0)`, the whole-yen CHECK,
  `base_includes_tax boolean NOT NULL DEFAULT false`. FK
  `(購入_id, rate, currency)` → `purchase_tax`. A side table because the board
  enters a tax with no base (ADR-006 §3).
  - 書泉: rate 10, base ¥56,815 including tax, tax ¥5,165; rate 8, base ¥0, tax
    ¥0. 蔦屋: rate 10, base ¥5,470 excluding tax, tax ¥547.
- **On 購入:** `prices_exclude_tax boolean NOT NULL DEFAULT false` (true at
  紀伊國屋書店 新宿本店 and in the US) and
  `tax_free boolean NOT NULL DEFAULT false` (免税: the tax is printed, not
  charged). Named so that false is the usual Japanese receipt, as the schema's
  boolean rule wants.
- **Functions** (STABLE, over the row type; computed, not stored):
  - `tax(購入)`: the sum of `purchase_tax.tax`; NULL when it has none.
  - `derived_total(購入)`: the sum of the lines' `net_price`, plus `tax` when
    `prices_exclude_tax`, plus `shipping` and `fees` when set. NULL when it has
    no lines, any line has no price, or the prices exclude tax and `tax` is
    NULL. Shipping and fees are added because an online order's total includes
    them (#229); the spec's requirement says so (Claude, Gate 2).
  - `amount_paid(購入)`: `derived_total`, less `tax` when `tax_free`.
  - Checked against the spec's receipts: 書泉 ¥56,815 / ¥56,815; 蔦屋 ¥6,017;
    紀伊國屋 新宿本店 ¥6,870 + ¥687 = ¥7,557; SHIBUYA TSUTAYA ¥14,382 and
    ¥13,075 paid; receipt A $80.95 + $6.98 = $87.93.
- **Why (a) per-rate rows:** the owner's ruling; `購入.tax_jpy` would be a
  stored sum of them.

### D6. What was known before the purchase (decided at Gate 1; Q8: recommendation, not objected to at Gate 2 prep 2026-12-18; the prior kinds renamed to facts, and the "not recorded" value dropped: Claude, 2026-12-18, under the owner's ruling)

Two side tables, one per kind of fact, keyed by the line; a row asserts it
(ADR-006 §3). A line whose prior fact was never captured has no row in either:
there is no "not recorded" value, because that is not a fact about the world.

- **`purchase_line_prior_status`** (`purchase_line_id` primary key,
  `status item_status NOT NULL`): the copy's status just before the call, for a
  copy line and for an ISBN line that took an existing copy. A past receipt that
  attaches a line to an owned copy stores that owned status, which is true, but
  D7 draws no "was it on a list" fact from it.
- **`purchase_line_prior_kind`** (`purchase_line_id` primary key,
  `kind prior_kind NOT NULL`), `prior_kind` being:
  - `no_copy_to_attach`: an ISBN line whose 体現形 existed but had no copy the
    line could take (none buyable and, on a past receipt, no owned copy without
    a purchase line either), so the call created a new copy. It says what the
    call found, where the earlier name (a "known volume") described the
    database's knowledge;
  - `isbn_not_in_database`: an ISBN line that queued an add. The earlier name
    said the ISBN was "unknown", which says nobody knew; this is a check anyone
    can repeat against the 体現形 table as it stood at the call.
  - There is no "not recorded" value. A line recorded before this change (D1),
    or loaded from Airtable (D21), has neither row, and that absence means "not
    captured", which no view turns into a value.
- `check_purchase_line` requires **at most one** of the two for a copy or add
  line (never both), and none for an uncatalogued line. `record_purchase` writes
  exactly one for every copy or ISBN line it records; a pgTAP test pins that,
  because a CHECK can't (loaded and carried-over lines have none).
- `record_purchase` writes it from the status it locked (`FOR UPDATE`), before
  it changes the copy. It is the status at the time of the call, also for a late
  receipt. It never changes afterwards: `apply_add` leaves a bought add's
  `isbn_not_in_database` row as it is.
- **Q8 (a):** a copy carted from a list records `in cart`, which counts as on a
  list (D7). The status before the cart is lost; a scan at checkout, the usual
  path for an unplanned book, gives an ISBN line, which records `pending`
  directly.
- **Rejected:** one table with a kind and a nullable status (a NULL for a
  missing fact); copying the `item_status` labels into a wider enum (two
  vocabularies to keep in step); a "not recorded" value, and prior-kind names
  that describe the database's knowledge and not what happened at the till.

### D7. Why each line was bought: three facts, each present only once established (owner, 2026-12-18)

The earlier single view of reasons (one `reason` column) mixed three questions,
and several of its values were not facts about the world: they said what the
database knew, or that it knew nothing. The owner's ruling replaces it with
three facts. Each is a relation whose rows are true statements, and a line with
no row for a fact is a line about which that fact was not established (ADR-006
§3: a missing relationship is a missing row, never a NULL).

**The shape: three views, one per fact, and a summary view for reading.**

- `purchase_line_listing`: was the line on a list? One row per line where that
  is established. The column `listing` has the enum `line_listing`: `on_list` or
  `not_on_list`.
- `purchase_line_work`: its work in the collection. The column `work` has the
  enum `line_work`: `followed_series`, `collected_work` or `new_work`.
- `purchase_line_discovery`: had discovery found it before the purchase? The
  column `discovery` has the enum `line_discovery`: `found_before_purchase` or
  `not_found_before_purchase`.
- `purchase_line_why`: a reading view that left-joins the three onto the line. A
  NULL in it means "no row in that view", and the view stores nothing.
- `purchase_line_unresolved`: the lines awaiting resolution (below).

Each of the three fact views has `purchase_line_id` and `購入_id`, and the fact
column; `purchase_line_why` and `purchase_line_unresolved` add `label`,
`local_purchased_at`, `小売店_id`, the copy and the add.

**Why this shape.** One question gets one relation, and its answers are values
of one column: `on_list` and `not_on_list` are the two answers to "was it on a
list?", and a row says the question was answered. One view with three columns
would put a NULL in every column the line has no fact for, which is the missing
fact ADR-006 forbids; six views, one per value, would repeat every key and join
for no gain. Every value reads as a sentence about the line ("the line was
`not_on_list`", "its 著作 was a `new_work`") and not as a state of the database.
The summary view is a convenience for reading and is derived, so its NULLs are a
display of absence, not stored; see "Calls for the owner" for the alternative.

**Which lines are in the views.** A line is in the three fact views once it is a
catalogued copy's line: a `purchase_item` line, including a bought add after it
is processed (it then has both a `shop_add_purchase` and a `purchase_item`).
Uncatalogued lines never appear. A bought add that is still `queued` or `kept`
has no `purchase_item`, so it is in none of the three; it is in
`purchase_line_unresolved` only: its facts wait for the add to be added.

**1. Was it on a list? (`purchase_line_listing`)**

| `listing`     | When                                                                                                                                   |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `on_list`     | prior status `research`, `queued`, `want`, `in cart` or `out of print`                                                                 |
| `not_on_list` | prior status `pending`; or prior kind `no_copy_to_attach`; or prior kind `isbn_not_in_database` (a processed add's ISBN was not known) |

No row when the prior fact was not captured (a line from Airtable, or recorded
before this change), and none when the prior status is an owned one: a past
receipt attached to a copy that was already `purchased` or `shelved` says
nothing about whether it had been on a list. That used to be a reason of its
own; it is now simply a fact not established, and the owned status stays stored
(D6). A late `pending` line is `not_on_list` like any `pending` line: `pending`
copies are made by discovery and not yet triaged onto a list. Late entry no
longer matters here; it only matters to the discovery fact.

**2. Its work in the collection (`purchase_line_work`)**

| `work`            | A bought add (a line with a `shop_add_purchase`)                   | A copy line (no add)                          |
| ----------------- | ------------------------------------------------------------------ | --------------------------------------------- |
| `followed_series` | a `shop_add_followed_work` row: it went to a 著作 that is followed | a `purchase_line_copy_work` row of that value |
| `collected_work`  | a `shop_add_collected_work` row: an existing 著作, not followed    | a `purchase_line_copy_work` row of that value |
| `new_work`        | a `shop_add_new_work` row: the processor created the 著作          | never: a copy that exists has a 著作          |

The add side is recorded when the add is processed, as D8 says; an add not yet
processed has no row, and is in the unresolved view. The copy side is recorded
by `record_purchase`, by the Airtable purchases loader (D21) and by D1's
carry-over, each when it writes the line: it is the honest moment short of the
time on the receipt, which cannot be rebuilt (`連載状況` has no history), and
for a receipt entered late it is the entry time, as D6's prior status is. A line
with no `purchase_line_copy_work` row (a 同人誌 copy has no 著作) has no work
row. Airtable lines get only this fact.

**3. Had discovery found it before the purchase? (`purchase_line_discovery`)**

| `discovery`                 | When                                                                                                                                                                                                                      |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `found_before_purchase`     | prior status `pending`, and the copy's `created_at` is before the purchase's time                                                                                                                                         |
| `not_found_before_purchase` | prior status `pending`, and the copy's `created_at` is at or after the purchase's time (a receipt entered late); or prior kind `isbn_not_in_database` (the ISBN was in no 体現形 at the call, so before the purchase too) |

- **Which lines get a row.** Only the lines whose provenance is known. Discovery
  makes `pending` copies, so a `pending` copy's `created_at` says when discovery
  found the ISBN. Loaded rows don't: every 体現形 and copy from Airtable has the
  load date (early 2026-12) as `created_at`, so a wider rule would turn receipt
  B's `want` lines (2026-12-04) and every past receipt's `queued` line into "not
  found". A copy that discovery created and the owner then moved onto a list
  (`want`, `queued`) leaves no trace of who created it, so **a listed copy gets
  no discovery row** (nothing records a copy's origin; an origin fact would be a
  new table written by the discovery worker, which is out of scope here and
  listed under "Calls for the owner"). A line with prior kind
  `no_copy_to_attach` or with no prior row has none either.
- **Only meaningful for followed series?** The fact is established for every
  line named above, followed or not; discovery follows a series by `is_followed`
  (D8), and the old "missed volume" is the reading `followed_series` with
  `not_found_before_purchase`, a join the owner can do in `purchase_line_why`.
- **The late-entry rule** looks only at a `pending` copy's `created_at` (Claude,
  Gate 2, narrowing the stub's "copy or 体現形"; kept).

**Unresolved lines (`purchase_line_unresolved`).** One row per bought add that
is `queued` or `kept`: the line, its 購入, label, time and store, the add and
its status. Once the processor adds it, the line leaves the view and gets its
rows in the three. What happens to a `kept` add (a not-found ISBN the owner
keeps) belongs to the separate change `add-status-and-pending-release`
(#280/#281); this view only reads the add's status, and that change decides
whether a kept add ever resolves.

- **A `duplicate` line** (a further copy of an ISBN in one purchase, D12) gets
  its facts like any other line, from what was known before its own line, and
  not from the status it ends in: the views read `purchase_line_prior_status`,
  `purchase_line_prior_kind` and the work rows, never the copy's current status.
  A further copy that is a new 個別資料 has prior kind `no_copy_to_attach`
  (`not_on_list`; no discovery row); one that took a `want` copy is `on_list`; a
  further copy of an unknown ISBN is an unresolved add like the first.
- Values are English snake case, as the views' other names (ADR-008).

**The two dollar receipts (A and B), recorded on 2026-12-16** with 15 book
lines: 2 ISBNs with `want` copies, 2 with `pending` copies created on 2026-12-15
(entered after the copies were created, and dated earlier), and 11 unknown
ISBNs:

- the 2 `want` lines: `on_list`; a work row, `followed_series` or
  `collected_work` as `is_followed` gave when the call ran; no discovery row;
- the 2 `pending` lines: `not_on_list`, `followed_series` (discovery only
  creates `pending` copies for followed series), and `not_found_before_purchase`
  (the copies were created after the purchases' times);
- the 11 unknown lines: in `purchase_line_unresolved` and in none of the three,
  until their adds are processed; each then gets `not_on_list` and
  `not_found_before_purchase`, and its work fact from the processor.

This settles the former "Calls for the owner" item 3 (whether a late `pending`
line reads as a followed series or an unknown ISBN): the line is `not_on_list`
and `followed_series`, and discovery's part follows the `created_at` rule.

**Rejected:** one `reason` column of mixed values; a view with three nullable
columns as the only form; an "unknown" or "not recorded" value for a fact not
established; a status-based "after the fact" value (it is not a reason, only a
fact not captured); a per-line "was it a followed series" stored flag evaluated
by the view over the live `連載状況` (it would move when the series ends).

### D8. The work facts, recorded when an add is processed or a copy is bought (Q7: owner, 2026-12-18; three work facts: owner, 2026-12-18)

The add processor matches a 著作 on its title alone (`scripts/discover/adds.py`,
`_one_work`), so an add that goes to an existing 著作 is not always a new volume
of a series the owner follows: it may fill a gap in an older volume of a
finished series, or be another edition (特装版, 新装版). `apply_add` therefore
records one of three facts, at processing time and never changed afterwards (a
later change to `連載状況` doesn't move it):

- **`shop_add_new_work (shop_add_id integer PRIMARY KEY REFERENCES shop_add_added)`**,
  inserted in the branch where `volume` has no `著作_id` and the function
  inserts a 著作 (as before): the add created the 著作.
- **`shop_add_followed_work (shop_add_id integer PRIMARY KEY REFERENCES shop_add_added)`**,
  inserted when the add went to an existing 著作 for which `is_followed` holds
  at that moment: discovery follows it, so "discovery should have found it". A
  missing relationship is a row in a side table (ADR-006 §3), not a NULL or a
  nullable boolean.
- **`shop_add_collected_work (shop_add_id integer PRIMARY KEY REFERENCES shop_add_added)`**,
  inserted when the add went to an existing 著作 for which `is_followed` does
  not hold (a finished series, an older volume, another edition): the owner is
  collecting a work discovery doesn't follow. It is a row of its own, so that no
  row in any of the three means "not captured" (an add processed before this
  change), and never "collected" (Claude, 2026-12-18: the owner's ruling names
  the fact, and absence can't stand for it).

The three tables are exclusive, because `apply_add` writes exactly one. A pgTAP
test pins it.

**A copy line's work fact** is a fourth side table, since a copy bought without
an add has no `shop_add`: **`purchase_line_copy_work`**
(`purchase_line_id integer PRIMARY KEY`,
`work line_work NOT NULL CHECK (work <> 'new_work')`). `record_purchase` writes
it for every copy line it records, `followed_series` when `is_followed` holds
for the 著作 of the copy's 体現形 when the call runs, otherwise
`collected_work`; a 同人誌 copy has no 著作 and no row. The Airtable purchases
loader (D21) and D1's carry-over write it for their copy lines the same way,
when they run. It is never written for a line that is also a bought add's: the
add-side table is that line's fact, before and after the add is processed. "At
purchase time" is the honest moment, and the nearest reachable one is the moment
the line is recorded: `連載状況` keeps no history, so the state on the receipt's
date can't be rebuilt, and for a receipt entered late the fact is as of entry
(as D6's prior status is). One table over four (a `purchase_line_work` written
by `record_purchase` and `apply_add` alike) would be simpler, and drops the
owner-seen `shop_add_*` names; see "Calls for the owner".

**The predicate, `is_followed(著作)`** (STABLE SQL, over the row type, as
ADR-006 §6 wants), is read off `scripts/discover/series.py`, where it is the
inline SQL `_LATEST` that `load_runs` runs (design D2 of `discovery-workers`): a
著作 is followed when it has a Japanese 表現形 (`language = 'ja'`) with at least
one 体現形 under it (a Run exists only then), and its `連載状況` is neither
`完結` nor `打ち切り`. The migration adds the function and grants `EXECUTE` to
`authenticated`, `discovery_worker` and `service_role`. `series.py` is not
changed in this change (no worker rebuild, D12): a parity test pins that
`is_followed` and `_LATEST` agree on an ongoing work, a finished work, a
cancelled work, a work with no `ja` 表現形 and a work with no 体現形. A later
change may make `_LATEST` call the function, so that the worker and `apply_add`
share one definition.

- **When it is evaluated:** for an add that creates a new 体現形, before the
  add's own 体現形 is inserted (a 著作 with a `ja` 表現形 and no 体現形 yet is
  not one discovery follows); for an add whose 体現形 already exists by the time
  it is processed (discovery found it first), on that 体現形's 著作, which is
  followed by construction.
- **An edge, accepted:** two bought adds of one unknown ISBN in one purchase
  (D12) are processed one after the other. The second finds the 体現形 the first
  created, in a 著作 the first created, which is `連載中` and so followed: the
  second reads `followed_series` and the first `new_work`. The first is the fact
  that matters; the second is a further copy (`duplicate`).
- **Rejected:** discovery's definition read live (Q7 (a): changes with
  `連載状況`, and misses a finished series the owner is still collecting); a
  follow flag on 著作 (Q7 (c): a new owner-maintained fact, for one view); a
  nullable boolean on `shop_add_added` (a NULL for a missing fact, ADR-006 §3);
  reading "no row" as `collected_work` (absence is "not captured").

### D9. Store names: `english_name` and `japanese_name` replace `title` (owner, 2026-12-18)

- 小売店 gains `english_name text NOT NULL` (not blank) and `japanese_name text`
  (not blank when set), and **drops `title`**: `title` would be determined by
  the two names (ADR-006: no two stored values with a dependency), and nothing
  needs it once the readers below change.
- **The split** (migration, and the stores loader for Airtable names), on the
  trimmed title:
  - `^(.*\S)\s*[(（](.+)[)）]$`, where the part in brackets has a kana or kanji
    character: `english_name` is the part before, `japanese_name` the part
    inside. `Kinokuniya Shinjuku Main Store (紀伊國屋書店 新宿本店)` →
    `Kinokuniya Shinjuku Main Store` / `紀伊國屋書店 新宿本店`;
    `Comiket (コミケット)` → `Comiket` / `コミケット`.
  - Otherwise, a title with no kana or kanji is the English name alone:
    `Kinokuniya SF`, `cdjapan`.
  - Otherwise (a Japanese-only title, such as a store typed at checkout during
    the trip) the title becomes **both** names, and the deploy step lists such
    stores for the owner to give an English name in Studio (Claude, Gate 2:
    `english_name` must be NOT NULL for the key; a failed migration would be
    worse than a placeholder the owner fixes).
- **Natural key:** `UNIQUE NULLS NOT DISTINCT (english_name, store_location)`,
  replacing `(title, store_location)`.
- **English name required** (Claude, Gate 2): it is the key, and the label needs
  it. The alternative, at least one of the two names with the label falling back
  to the Japanese one, has no NOT NULL column for the harness's key rule.
- **Readers that change:**
  - `record_purchase`: a new store is given by English name (required), Japanese
    name, location and country (D12), and found by the new key.
  - The stores loader: `name` → the split; natural key
    `{english_name, store_location}`. The migration rewrites the ledger's
    records for 小売店 (`ingest.load_target.from_source` and `written`: `title`
    replaced by the two names, and `time_zone` added to `written`), so the next
    `mise run load -- --only stores` sees no change instead of reporting every
    store as edited.
  - The seed: `seed/store-layouts.toml`'s `title =` becomes `english_name =` and
    `japanese_name =`, matched on `(english_name, store_location)`; optional
    `country` and `time_zone`.
  - The shop app (D13): `storeLabel` shows `english_name (japanese_name)` and
    the location, which reproduces today's menu text; `storeKey` and `sameStore`
    match on `english_name` and location.
  - Tests that name `title` (pgTAP 050, 090, 095, 110, 300, 310, 320; pytest
    seed, load, discover, deploy).
- **Names:** `english_name` follows `stand_in_circle.english_name`;
  `japanese_name` is its pair. Both English (ADR-008; no glossary row needed).

### D10. A store's time zone (Q6 time zone: owner, 2026-12-18, option (c))

- 小売店 gains `time_zone text NOT NULL`, an IANA name.
- **`default_time_zone(territory)`** (IMMUTABLE): `jp` → `Asia/Tokyo`, `us` →
  `America/Los_Angeles` (the owner's home), `kr` → `Asia/Seoul`, `tw` →
  `Asia/Taipei`, `cn` → `Asia/Shanghai`, `uk` → `Europe/London`, `de` →
  `Europe/Berlin`, `fr` → `Europe/Paris`, `es` → `Europe/Madrid`; NULL for `ca`
  and `mx`, which span several zones (Claude, Gate 2: the owner named only `jp`
  and `us`; the rest are each country's single or capital zone).
- **`fill_store_time_zone`**, BEFORE INSERT OR UPDATE OF `time_zone`: on insert,
  a NULL `time_zone` takes `default_time_zone(country)`, and a store with
  neither raises 23502 naming the store. Any zone written must be in
  `pg_timezone_names` (else 22023). Changing `country` later does not change the
  zone. A trigger, not a CHECK, because the zone list is a catalogue view.
- The migration fills every existing store from its country.
- **Online stores take a stored zone of their own** (Claude, Gate 2, against the
  caller's first idea of "the owner's zone at purchase"): Amazon US →
  `America/Los_Angeles`; cdjapan and Amazon JP → `Asia/Tokyo`, which is what
  their `jp`/`us` country already gives. Why:
  - The label is for finding a purchase against its receipt or order record, and
    an online store's order page and confirmation email print the time on the
    store's (or the account's) clock: cdjapan and Amazon JP in JST, Amazon US in
    Pacific time for the owner's account. A per-store zone reproduces what they
    print.
  - "The owner's zone at purchase" is a fact nothing records. It would need a
    zone on every 購入 and a zone picker on the board, for the one case where
    the owner orders online while travelling, which the store's own records
    don't follow either.
  - Good enough: for the owner's home in California, a US online order's label
    and the owner's clock agree.
- **The board** reads its `datetime-local` input in the board store's zone, not
  the device's (D13).

### D11. A purchase's label and the purchase list (owner, 2026-12-18)

- **`local_purchased_at(購入)`** (STABLE): `purchased_at AT TIME ZONE` the
  store's `time_zone`, a `timestamp` on the store's clock.
- **`label(購入)`** (STABLE):
  `to_char(local_purchased_at, 'YYYY-MM-DD HH24:MI') || ' ' || english_name`.
  `2026-12-11 12:20 Kinokuniya SF` for receipt A (stored as
  `2026-12-11 20:20+00`). NULL when `purchased_at` is NULL (an open cart).
  Derived, never stored (ADR-006 §6). PostgREST serves it as a computed field.
  Editing a store's zone moves its purchases' labels, which is the point of
  editing it.
- **Sort order:** the label sorts as the list should (local date and time, then
  store), so `purchase_summary` is read `ORDER BY label`. Two stores in
  different zones sort by their own clocks, not by instant; for one owner,
  shopping in one place at a time, the two orders differ only across a flight.
- **`purchase_summary`:** one row per 購入: `id`, `label`, `local_purchased_at`,
  `小売店_id`, `status`, `currency`, `total`, `derived_total`, `amount_paid`,
  `tax`, the sum of its discounts, `settled_amount`, `settled_currency`,
  `effective_rate`, the number of lines and of lines with no price, and
  `total_differs` (`total` and `derived_total` both set and different). It is
  the list for Studio and SQL, and the check the reconciliation reads back
  (D16).
- **The Airtable 購入 `name`** (owner-typed `YYYY-MM-DD <English store name>`)
  is replaced by the label. The purchases loader (D21) uses it only to
  cross-check its store link and date. Its date-only times become 12:00 in the
  store's zone plus #14's one-minute offsets, so their labels read `12:00`,
  `12:01`, … until corrected from receipts.

### D12. `record_purchase`'s new signature

```sql
record_purchase(
    op_id uuid,
    小売店_id integer,
    purchased_at timestamptz,
    currency currency,
    lines jsonb,
    total numeric DEFAULT NULL,
    taxes jsonb DEFAULT '[]',
    prices_exclude_tax boolean DEFAULT false,
    tax_free boolean DEFAULT false,
    past_receipt boolean DEFAULT false,
    new_store_english_name text DEFAULT NULL,
    new_store_japanese_name text DEFAULT NULL,
    new_store_location text DEFAULT NULL,
    new_store_country territory DEFAULT NULL
) RETURNS integer
```

- **Lines:** each is one of `{"個別資料_id": n}`, `{"isbn": s}` or
  `{"uncatalogued": {"kind": k, "label": s, "code": s|null, "quantity": n}}`,
  plus `"price": n|null` and
  `"discounts": [{"amount": n, "name": s, "program_id": n|null}]` (optional).
  Line numbers are array positions, from 1.
- **Taxes:**
  `[{"rate": n, "tax": n, "base": n|null, "base_includes_tax": bool}]`; a base
  writes a `purchase_tax_base` row.
- **Currency** has no default: a call without one, or with another value, is
  refused (22023 for NULL; PostgREST refuses an unknown enum value as 22P02).
- **Amounts:** negative, or fractional yen, refuse the call (22023), naming the
  line; the table CHECKs back this up for writes from Studio.
- **A new store:** `new_store_english_name` (required; trimmed of Unicode white
  space, including U+3000, which fixes #246), `new_store_japanese_name`,
  `new_store_location` (blank is none) and `new_store_country` (default `jp`).
  Found by `(english_name, store_location)` or created, with its zone from
  `default_time_zone`. Exactly one of `小売店_id` and the new store's English
  name, as today.
- **A past receipt:**
  - a copy line is also accepted when the copy is owned (`is_owned`) and has no
    `purchase_item` row; its status and purchase date stay, except that a NULL
    purchase date takes the purchase's time;
  - an ISBN line first takes the 体現形's lowest-numbered owned copy with no
    purchase line, then a buyable one, then makes a new copy, as the spec says;
  - a copy that already has a purchase line is refused with 55000, DETAIL
    `個別資料_id=N has a purchase line`, before the UNIQUE key would raise
    23505;
  - **the 購入's status is `brought home`**, not `in luggage` (Claude, Gate 2: a
    past receipt's books are home already; `in luggage` stays for the board, per
    Q6's recommendation, not objected to at Gate 2 prep 2026-12-18).
- **Prior facts** are written as D6 says, from the status read under
  `FOR UPDATE`, and a copy line's `purchase_line_copy_work` row as D8 says.
- **Idempotent by op id,** SERIALIZABLE, SECURITY INVOKER, granted to
  `authenticated` (the board) only, as today; the reconciliation runs as
  `postgres` over `LOAD_DSN` (D16). The COMMENT ON says a concurrent replay is
  40001, retried (fixes #245's comment half).
- **The old signature is dropped** in the same migration. A board payload queued
  before the update is translated by the app (D13).
- **Several copies of one ISBN in one purchase** (owner, 2026-12-18): a call may
  hold more than one line of one ISBN, and a line that names a copy may share a
  体現形 with an ISBN line (the board's carted copy plus a scanned second copy).
  - **Which copy each takes:** lines that name a copy reserve those copies
    first. Then each ISBN line, in line order, takes the lowest-numbered copy of
    its 体現形 that the call accepts (D12's past-receipt rules) and that no
    earlier line of the call has taken; with none left, it creates a new
    個別資料. So a carted copy plus a scanned ISBN line gives the scan a new
    copy, never the carted one a second time. Each line has its own price and
    discounts, and its own prior fact (D6).
  - **Status** (owner, 2026-12-18): for each 体現形, the lowest-numbered line of
    the call that sets a status gives its copy `purchased`, and every further
    line of that 体現形 gives its copy `duplicate` (glossary 複本). A new copy
    created for a further line is inserted as `duplicate`. If the owner wants to
    keep more than one copy, they change the status afterwards. On a past
    receipt, a copy in an owned status keeps its status (as for any line); only
    a new copy made for a further line is `duplicate`.
  - `duplicate` is not owned (`is_owned`) and not buyable (`is_buyable`), so
    owned counts leave a `duplicate` copy out until the owner changes it, and a
    past receipt can't attach to one.
  - **The why-bought views** are unaffected: they read the prior status and
    kind, and the work rows, not the status the call set (D7).
- **`apply_add`:** for a bought add, instead of inserting a `purchase_item` at
  the add's price, it inserts `purchase_item (purchase_line_id, 個別資料_id)`
  for the add's existing line; and one of D8's `shop_add_new_work`,
  `shop_add_followed_work` or `shop_add_collected_work` rows. The add's copy is
  `purchased`, or `duplicate` when an earlier line of the same purchase is a
  copy of that 体現形 or an add of the same ISBN (by line number, not by the
  order the adds are processed).

### D13. The 会計 board

All in `app/shop/cart.js`, `app.js`, `lists.js`, `i18n.js` and `index.html`,
with WebKit stack tests (`tests/deploy/test_shop_stack.py`).

- **Currency** (owner, 2026-12-18): when the store is chosen, the board takes
  `usd` for a `us` store and `jpy` for any other, unless the owner has switched
  it for this receipt (a ¥/$ switch, marked touched like the store and time, and
  reset with the board). Every money field is labelled with the currency's sign
  (its label and placeholder), and 明細の合計 is formatted in it (`¥1,430`,
  `$87.93`).
  - `parseYen` becomes `parseMoney(text, currency)`: yen as today but at most 8
    digits (`numeric(10, 2)`); dollars with up to 2 decimals and at most 8
    digits before the point. Switching currency re-reads the typed text, so
    `12.50` turns invalid in yen.
- **Time in the store's zone** (owner, 2026-12-18): the `datetime-local` value
  is read as wall time in the board store's `time_zone` (a device store: its
  country's default) and converted to an instant with `Intl.DateTimeFormat` (no
  library); the prefilled "now" is shown on the store's clock. Changing the
  store keeps a time the owner typed and re-reads it in the new zone (the
  receipt prints the store's clock). With no store chosen, the device's zone.
  The attention list shows a refused receipt's time the same way.
- **Discount per line** (Q9 and the owner's loyalty-card request, 2026-12-18):
  each line has a price, an optional discount amount and a discount name. A
  「割引を全明細に」 (en "Discount every line") helper takes a name (prefilled
  with the last name used at this store, kept on the device) and a percentage,
  and fills each priced line's discount with the price × percentage, rounded
  half up to the currency's unit (10% of $44.99 is $4.50; 10% of ¥638 is ¥64).
  Each line stays editable. The stored value is the amount, as printed. A
  discount goes to the store's program when exactly one covers the store
  (`discount_program_store`, read into the snapshot with `discount_program`).
- **Uncatalogued lines:** 「＋ その他の明細」 (en "Other line") adds a line with
  a kind (雑誌, 同人誌, グッズ, 袋, その他), a label, an optional code, a
  quantity (default 1) and a price.
- **A further copy of an ISBN asks first** (owner, 2026-12-18: "sometimes I want
  to buy multiple copies of the same volume to get a copy for a friend"). An
  ISBN can go on the board more than once. The first time it is added, nothing
  is asked. Each time it is added after that, the board asks with
  `window.confirm`, as its other confirmations do (`confirmReplaceBoard`,
  `confirmDismissPurchase`): 「このISBNは、この購入にすでに{n}冊あります。同じ購入に複数冊を記録しますか？」
  (en "This ISBN is already in this purchase ({n}). Record multiple copies in
  this purchase?"), key `confirmAnotherCopy` in both languages of `i18n.js`.
  - **When:** the ISBN is already on the board as an ISBN line, or a copy of it
    is `in cart` in the snapshot (which the board lists as a copy line); `{n}`
    counts both. It covers a scan and a typed ISBN alike, since both end in the
    `#scan-to-board` handler (`app.js`), which asks before `addBoardIsbn`.
  - **Cancel** adds nothing: no line, no notice, the board as it was.
  - **Confirm** adds a line under its own key (`addBoardIsbn` already makes one
    per call), with its own price and discount. The two notices
    (`sameIsbnOnBoard`, `sameIsbnInCart`) that said so without asking are
    replaced by the dialog and removed if nothing else uses them.
  - **What is sent:** the board's copy lines and ISBN lines as now.
    `record_purchase` (D12) gives the extra line a new copy, since the carted
    copy is taken by its own line, and sets the further copy `duplicate`.
  - A WebKit stack test scans one ISBN twice (the dialog appears on the second
    only; cancel adds nothing, confirm adds a second line), and one asserts the
    recorded statuses (`purchased`, `duplicate`).
- **Tax:** the tax field gains a rate (prefilled 10 in yen; in dollars, the last
  rate used at this store, kept on the device; required when a tax is entered),
  and two switches: 「価格は税抜」 ("prices exclude tax": off in yen, on in
  dollars, by default) and 「免税」 ("tax-free"). The board sends one `taxes`
  row with no base.
- **明細の合計** is the sum of the net prices, plus the tax when prices exclude
  it, beside the receipt total, as the spec says.
- **The new-store form**
  (「新しい店…」): 店名（英語） (required), 店名（日本語）
  (optional), 支店・場所 (optional) and 国 (`jp`, `us`; default `jp`). The form
  is being reshaped, so #243 (Enter on キャンセル adds the store) and #244
  (キャンセル blanks the store) are fixed here, one assertion each.
- **Queued payloads in the old shape** (`total_jpy`, `tax_jpy`, `price_jpy`,
  `new_store_title`) are translated before sending: `currency: 'jpy'`, `total`,
  one `taxes` row at rate 10 for `tax_jpy`, `price` per line, and
  `new_store_english_name` from the title by D9's split. So a purchase queued
  offline on the old version still records after the update. 「ボードに戻す」
  restores the new shape: currency, discounts, uncatalogued lines and taxes.
- **i18n:** new keys for each label above, Japanese first, English beside.

### D14. Reconciliation: the transcriptions (Q10: owner, 2026-12-18)

A script and a review file, not the shop app (owner, 2026-12-18). The
transcriptions are CSV (owner, 2026-12-18), UTF-8, with a header row, in the
main checkout's gitignored `data/receipts/`:

- **`receipts.csv`**, one row per receipt: `receipt` (the id, also the lines
  file's stem: `2025-12-25-shosen-book-tower`), `store` (English name),
  `store_location`, `japanese_name` and `country` (both only for a store not in
  the database), `purchased_at` (`YYYY-MM-DD HH:MM`, on the store's clock),
  `currency` (`jpy`, `usd`), `total`, `prices_exclude_tax` (`yes`/`no`),
  `tax_free` (`yes`/`no`), `store_transaction_id`, `notes`.
- **`taxes.csv`**, one row per receipt and rate: `receipt`, `rate`, `tax`,
  `base`, `base_includes_tax` (`yes`/`no`, blank with no base).
- **`<receipt>.csv`**, one row per printed line, in order: `line`, `code` (ISBN,
  491 or in-store code, or blank), `addon` (the second bar or 本体価格 as
  printed, or blank), `category` (as printed), `title` (as printed), `volume`
  (blank to read it from the title), `qty` (default 1), `price`, `discount`,
  `discount_name`, `kind` (blank for a book; else an `uncatalogued_kind`).
- The seven TSVs are converted once to this shape (a task in the plan; the
  receipts' headers come from `receipt-examples.md` and the photos). Test
  fixtures are cut-down copies in `tests/receipts/fixtures/`, without staff
  names or payment references.
- **Why three files:** each is a plain table the owner can open in a
  spreadsheet; a receipt with two tax rates needs no repeated columns.

### D15. Reconciliation: matching (`scripts/receipts/match.py`)

Pure functions, tested without a database; the catalogue is passed in as rows.
The module is what a later `/receipts/` page would reuse.

- **A line with an ISBN** (13 digits, 978/979, valid check digit): the copy a
  past receipt's ISBN line would take (D12), with no confirmation needed. An
  ISBN in no 体現形 is listed as "will become a bought add".
- **A line with a title and no ISBN:**
  - Normalize both sides the same way: NFKC (half-width katakana and ASCII
    punctuation to full width), then drop white space and fold case.
  - Read the volume from the `volume` column, else from the title: `(1)`,
    `(VOLUME1)`, `(だい4かん)` (hiragana numerals read as digits), a leading
    number (`2 凪のお暇`), or a trailing one (`SHY 33`).
  - Candidates are copies with no purchase line, in an owned or buyable status,
    whose 巻次 equals the volume, and whose 著作 title or 読み equals the line's
    title or starts with it (receipts truncate titles), at least four
    characters. One candidate is a proposal; none or several are listed.
  - A title proposal waits for the owner's confirmation (spec).
- **A category-only line** (no code and a title that is only a category, such
  as 「大人コミック」; the transcription's `kind` blank and `title` empty, or
  the category in `title` with `volume` blank and no candidate): no proposal.
- **Quantity above 1** on a book line becomes that many lines, the price split
  evenly; a price that doesn't split evenly is listed. Several lines of one ISBN
  are several copies (D12): the first takes the copy a past receipt's ISBN line
  would take, and each further line the next such copy, else a new `duplicate`
  copy. The receipt is the confirmation, so no dialog; the review's Notes column
  says "quantity 2: two copies".
- **Listed disagreements**, with the reason: ISBN in no 体現形; copy in a status
  that says it was not bought (`queued`, `want`, …: it will become `purchased`);
  every candidate already has a purchase line; no title match or several; the
  copy's purchase date differs from the receipt's date; the receipt's lines
  don't add up to its printed total (D5's `derived_total` computed in Python);
  and, as a warning only, a 税込 price that isn't floor(本体価格 × 1.1) for the
  `addon`'s 本体価格.
- **Store:** found by `(english_name, store_location)`; a store not in the
  database is listed as "new store", created when the receipt is recorded.

### D16. Reconciliation: the review file and the record step

Two tasks, each a single command (`mise.toml`), reading `LOAD_DSN` from the
environment (set from `op` at call time, never on the command line) over
`deploy:tunnel`, like the loaders:

- **`mise run receipts:review`** reads the CSVs, reads the catalogue in a
  read-only transaction, runs D15, and writes
  `data/review/receipts-<UTC timestamp>.xlsx` with openpyxl (a new dev
  dependency), in the authority workbook's shape:
  - **About:** what to fill in, the decision list, an example row, and the
    commands.
  - **Receipts:** one row per receipt: id, store (or "new store"), local time,
    currency, printed total, derived total, difference, the count of lines that
    disagree. Yellow: **Record** (`yes` or blank) and Notes.
  - **Lines:** one row per line: receipt, line, code, printed title, price,
    discount, the proposal (copy id, title, 巻次, status), the reason it is
    listed, up to five candidates (`copy id: title 巻次 status`). Yellow:
    **Decision** (a fixed list: `accept`, `use copy`, `not a book`,
    `leave unmatched`), **copy id** (for `use copy`, including a 同人誌 copy),
    **kind** (for `not a book`), Notes. ISBN lines with nothing listed come with
    `accept` filled in; title and category lines come blank.
  - A hidden column holds each line's proposal as the review saw it, to detect a
    change before recording.
- **`mise run receipts:record -- <review.xlsx>`** is a dry run unless given
  `--apply` (the owner's rule after the 2026-12-13 `deploy:migrate` slip). For
  each receipt marked `yes`:
  1. Re-read its CSVs and re-run D15 against the database. If any line's
     proposal differs from the hidden column, or a title or category line has no
     Decision, stop that receipt and say which lines.
  2. Build the `record_purchase` call: `past_receipt := true`; the time from the
     CSV on the store's clock; `leave unmatched` and `not a book` lines as
     uncatalogued lines (`unknown` for an unmatched book); `use copy` as that
     copy's line.
  3. With `--apply`, call it in its own SERIALIZABLE transaction, retried on
     40001, under `op_id = uuid5(<fixed namespace>, receipt id)`, so recording a
     receipt twice writes nothing new. A transcription fixed after recording is
     corrected in Studio, not re-recorded.
  4. Report each receipt (recorded, replayed, skipped, refused) and the
     `purchase_summary` row it produced to
     `data/review/receipts-record-<UTC timestamp>.csv`.
- **A loaded purchase of the same store and day** (D21) is replaced by the
  receipt: the review shows it in the Receipts row, and the record step retires
  it in the same transaction (D21).
- The record step sends no NDL request. A bought add it queues is looked up
  later by the worker's add processor, as any add is.
- **Rejected:** TSV (owner, 2026-12-18); the shop app's board with a
  past-receipt switch (a phone is a poor tool for 52 lines); a desktop page
  (follow-up issue).

### D17. Names (Q3: recommendation, not objected to at Gate 2 prep 2026-12-18)

All new names are English (ADR-008): `currency`, `purchase_line`, `price`,
`line_number`, `purchase_line_discount`, `position`, `name`, `discount_program`,
`discount_program_store`, `discount_program_fee`, `period_start`, `period_end`,
`purchase_line_discount_program`, `purchase_line_uncatalogued`,
`uncatalogued_kind`, `label`, `code`, `quantity`, `purchase_tax`, `rate`, `tax`,
`purchase_tax_base`, `base`, `base_includes_tax`, `prices_exclude_tax`,
`tax_free`, `total`, `shipping`, `fees`, `settled_amount`, `settled_currency`,
`purchase_line_prior_status`, `purchase_line_prior_kind`, `prior_kind`,
`no_copy_to_attach`, `isbn_not_in_database`, `shop_add_new_work`,
`shop_add_followed_work`, `shop_add_collected_work`, `purchase_line_copy_work`,
`line_listing`, `line_work`, `line_discovery`, `on_list`, `not_on_list`,
`followed_series`, `collected_work`, `new_work`, `found_before_purchase`,
`not_found_before_purchase`, `is_followed`, `english_name`, `japanese_name`,
`time_zone`, `default_time_zone`, `fill_store_time_zone`, `check_purchase_line`,
`net_price`, `derived_total`, `amount_paid`, `local_purchased_at`,
`purchase_line_listing`, `purchase_line_work`, `purchase_line_discovery`,
`purchase_line_why`, `purchase_line_unresolved`, `purchase_summary`,
`discount_program_savings`. A US receipt's terms don't map onto Japanese retail
terms, and #228 owns the receipt-vocabulary research
(消費税等, 内税, 課税対象額, 免税, 定価, 割引).

### D18. Out of scope, by question

Q5 (per-line taxable flag), Q11 (本体価格), Q12 (points): see Non-goals. Q4's
491 scanning: Non-goals. Q10's page: Non-goals.

### D19. ADR-006 §7 and the schema rule

The branch already amends ADR-006 §7 and `.claude/rules/schema.md`'s Currency
rule (owner, 2026-12-16). This design changes which tables carry the
discriminator: `purchase_line`, `purchase_line_discount`, `purchase_tax` and
`purchase_tax_base`, not `purchase_item` or `shop_add_purchase` (which hold no
amounts any more). The discount's determinant is `purchase_line_id`, its FK
`(purchase_line_id, currency)` → `purchase_line (id, currency)`; the others' is
`購入_id`. ADR-006 §7's list is edited to match in this commit. No new ADR: the
line supertype is a pattern within this change's tables, not a policy.

### D20. Open findings on the files this change touches (docs/workflow.md rule 6)

- **Fixed here:** #246 (`record_purchase`'s blank-name check misses U+3000; the
  new-store code is rewritten, D12), #245 (`record_purchase`'s COMMENT ON race
  wording; the comment is rewritten, D12; the design-doc half is
  `shopping-pwa`'s, fixed before its archive), #243 and #244 (the new-store form
  is reshaped, D13).
- **Left open:** #248 (a copy put back from a refused receipt forgets its
  earlier status) and #249 (a device store never bought at stays): neither
  changes with this design. #114 (default EXECUTE on new functions): every new
  function here grants explicitly.

### D21. Loading the Airtable purchases (owner, 2026-12-18; fixes #14)

The Airtable 購入 table was never loaded: the loaders read only each volume's
`購入日 (from purchase)`. This change loads it (owner, 2026-12-18), so the
purchases the owner recorded in Airtable exist in the new shape, with their
copies attached. The fields below are read from `airtable_schema.json` in the
repository (refreshed 2026-12-04), not from the Airtable API.

**The source table** (`tblUYSZt2peIFw2Xa`): `name` (text; the owner types
`YYYY-MM-DD <English store name>`), `store order ID`, `date` (a date, no time),
`status` (`cart`, `placed`, `shipped`, `arrived`, `in luggage`, `brought home`,
`shelved`: the values of `purchase_status`), `販売店` (a link to one store),
`shipping method` (eight choices, the rows of `shipping_methods`), `shipping`,
`fees`, `total ¥` (all yen, whole) and `total $` (dollars), `order page`,
`notes`, and four links: `volumes` (→ 紙単行本), `LN volumes` (→ 書籍), `issues`
(→ 号) and `電子の巻` (→ 電子単行本). `Created` (a created-time field) and
`cover (from volumes)` (a lookup) are not loaded.

**The mapping:**

| Airtable                    | 購入 or line                                                                                                               |
| --------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `販売店`                    | `小売店_id`, through the stores step's ledger rows. No store: the record is skipped and reported (`小売店_id` is NOT NULL) |
| `date`                      | `purchased_at`, below                                                                                                      |
| `store order ID`            | `store_transaction_id`                                                                                                     |
| `order page`, `notes`       | `order_url`, `notes`                                                                                                       |
| `status`, `shipping method` | `status`, `shipping_method` (a choice with no row in `shipping_methods` is reported and left empty)                        |
| `total ¥` and `total $`     | `currency`, `total`, and the settled amount, below                                                                         |
| `shipping`, `fees`          | `shipping`, `fees`, in yen                                                                                                 |
| `volumes`, `LN volumes`     | one `purchase_line` per linked copy, with a `purchase_item`, a `purchase_line_copy_work` row and no price (no prior fact)  |
| `issues`, `電子の巻`        | not loaded (no 個別資料 is loaded for them); the count per purchase is reported                                            |

- **Currency** (D2): when only `total $` is set, `usd`; when only `total ¥`,
  `shipping` or `fees` is set, `jpy`; when both totals are set, the store's
  country gives the receipt currency (`us` → `usd`, any other → `jpy`), the
  other total becomes the settled amount in its own currency (what the card was
  charged), as D1 does for old rows; when neither is set, the store's country.
  Airtable's `shipping` and `fees` are yen: on a `usd` receipt they are not
  loaded, and are appended to the notes and reported.
- **Lines, and prices as printed (Q1):** Airtable has no price per line, so each
  line's `price` is NULL and `total` is the printed total; `derived_total` is
  then NULL and `total_differs` is false (D11). Lines are numbered in 個別資料
  id order (deterministic). Each linked record gives its copy through the ledger
  (`target_keys` of the volumes step for `個別資料`); a link whose copy is not
  in the ledger is reported. A copy can be on only one purchase line (D3): when
  two Airtable purchases link one copy (a rebought volume, or two twin records
  merged into one copy), the earlier purchase (by `date`, then record id) keeps
  the line and the other is reported as `skipped`. The line has no prior fact
  (D6: not captured), so it is in none of the listing and discovery views; it
  gets a `purchase_line_copy_work` row, from `is_followed` on the copy's 著作
  when the loader runs (D8), so `purchase_line_work` reads `followed_series` or
  `collected_work`; the loader never changes a copy's status.
- **Time** (Q6, D10): `date` becomes **12:00 on that day in the store's time
  zone**. Noon is never ambiguous (no zone's daylight-saving switch falls at
  midday, and Japan has none), and it is half a day from either midnight, so a
  store whose zone is a few hours wrong, or a date the owner typed on another
  clock, still reads as the same calendar day in the label; midnight would flip
  the day. #14's rule then applies: within one store and local day, the
  purchases with no `store order ID` take 12:00, 12:01, 12:02, … in order of
  `Created` and then record id, because the natural key (`小売店_id`,
  `purchased_at`, `store_transaction_id`) would otherwise collide; a purchase
  with a `store order ID` keeps 12:00 (the order id tells it apart), and two of
  them with the same order id on the same day are one purchase, reported
  `merged`, like twin stores. A minute taken by a row already in the table (a
  board purchase typed at exactly that time) is skipped to the next. The owner
  corrects the times from receipts, which the reconciliation does (below).
- **The name check:** the owner-typed `name` is not stored (D11). The loader
  compares its date with `date` and its store part, folded as the store title
  split does (NFKC, white space and case), with the store's `english_name` or
  its Airtable title, and reports a disagreement (`twin-disagrees` is the
  nearest existing kind; the plan names a new one, `name-mismatch`) with both
  values. It never changes a loaded value because of it.
- **How it fits `scripts/load/`:** a new step module `purchases.py`, source
  table `購入` (id `tblUYSZt2peIFw2Xa` added to `config.AIRTABLE_TABLES`, after
  the stores and the two volume tables, because it reads their ledger rows, as
  `works` reads `出版社`'s). `mise run load -- --only 購入` runs it alone (it
  needs the ledger rows of the stores and copies, and stops with a message when
  they are absent). Rows go through `ledger.apply` as
  `Desired(source_table="購入", target_table="購入", natural={小売店_id, purchased_at, store_transaction_id})`,
  with `purchased_at` **sticky** (written once, then the owner's: a correction
  from a receipt is not "edited in Postgres" on every run) and the lines written
  after their parent's key is known, as the volumes step writes 個別資料 under
  体現形. Lines are written **when the purchase is first inserted**; later runs
  report a link added or removed in Airtable and change no line. The ledger
  finds a row by the primary key it recorded, so a corrected `purchased_at` does
  not insert a second 購入 (a test pins it). The step writes the review report
  (`data/review/…`, as every step) with: `skipped` (no store, a copy already on
  another purchase), `merged` (a repeated order id), the collision offsets
  (`moved`), links not loaded (`issues`, `電子の巻`), unmapped shipping methods,
  shipping or fees in yen on a dollar receipt, and the name check.
- **Before it runs** (an implementation task, not a design question, CLAUDE.md
  goal 2): re-export the Airtable schema, diff it against
  `airtable_schema.json`, and adapt the step to any new field on 購入 or the
  tables it links.
- **With the receipt reconciliation (D14–D16):** a receipt and a loaded purchase
  can be one event. For a receipt marked `yes`, the review finds the loaded
  purchases (those with a ledger row from `購入`) at the same store whose local
  day is the receipt's. Of those, the ones that share a copy with a line of the
  receipt are **replaced** by it: a receipt can replace several (an Airtable
  purchase split in two), and one that shares no copy is left alone and listed
  ("same store and day, no shared copy"). The record step, in the one
  SERIALIZABLE transaction in which it records the receipt: deletes the replaced
  purchase's prior facts, work facts, items, lines, tax rows and
  the 購入 (children first; every FK is RESTRICT); calls `record_purchase` with
  `past_receipt` (its lines attach to the same copies, now with no purchase
  line, or to the owner's other choices); copies the replaced purchase's
  Airtable-only facts onto the new 購入
  (`store_transaction_id`, `order_url`, `shipping_method`, `notes`, and `status`
  unless the past receipt's `brought home` is later) with an `UPDATE`; and
  repoints every replaced record's ledger rows (`ingest.load_source`) to the new
  購入, so the next `load --only 購入` finds its row, plans no lines (they are
  written at first insert only) and reports no change. The receipt's time
  replaces the loaded 12:00, which is how reconciliation corrects it. The new
  購入's natural key is the receipt's (store, time, no transaction id unless the
  copy-over sets one), so it cannot collide with the row it replaced. A receipt
  that matches no loaded purchase is recorded as before.

## Sizing

By the real work:

| Part                                                                                       | Estimate      |
| ------------------------------------------------------------------------------------------ | ------------- |
| Migration (D1–D12), pgTAP tests incl. the data carry-over, harness exemptions, `manga.sql` | 1 day         |
| Store-name readers: loader, seed and TOML, ledger rewrite, test updates                    | 0.25 day      |
| Board (D13), with stack tests                                                              | 0.75 day      |
| Reconciliation (D14–D16), with fixtures from the seven receipts; converting the TSVs       | 0.75 day      |
| Airtable purchases loader (D21), with the schema re-export and the replace step            | 0.5 day       |
| **Total**                                                                                  | **3.25 days** |

The reconciliation is the part to move after the trip if time runs short: the
board and the schema are what the dollar smoke test and trip purchases need.

## Risks / Trade-offs

- [A store typed at checkout with a Japanese name only gets that name as its
  English name] → the deploy step lists stores whose `english_name` has kana or
  kanji; the owner fixes them in Studio.
- [The board reads the time in the wrong zone if a store's zone is wrong] → the
  zone is visible in Studio and editable; the label shows the local time, so a
  wrong zone shows as a wrong label.
- [A purchase queued on the old app fails after the update] → the app translates
  old payloads (D13); one stack test queues an old-shape payload.
- [Title matching proposes the wrong copy] → title proposals need the owner's
  Decision; the record step stops on any line whose proposal changed since the
  review.
- [`UNIQUE (個別資料_id)` on `purchase_item` refuses a real second purchase of
  one copy] → none is known; a resold-and-rebought copy is a new 個別資料. If
  the owner wants that case, the key becomes a check in `record_purchase`.
- [A loaded purchase and its receipt disagree on which copies it held] → the
  review lists both sets, the receipt wins, and a loaded purchase with no shared
  copy is left alone (D21).
- [A `duplicate` copy drops out of owned counts] → by design (owner,
  2026-12-18); the owner changes the status of a copy they keep.
- [Lines recorded before this change, and loaded lines, have no listing or
  discovery fact] → only trip purchases made before the deploy and Airtable
  purchases; their copies' statuses before purchase are gone, and the views
  leave them out rather than say anything.
- [A copy line's work fact is as of the day it was recorded, not the day of the
  purchase] → `連載状況` has no history; a receipt entered late is read at entry
  (D8).

## Migration plan

1. After `shopping-pwa` is deployed and archived, rebase onto main.
2. `mise run deploy:sync`, then `deploy:migrate` over `deploy:tunnel`. No worker
   rebuild: `apply_add` is SQL, and `scripts/discover/` doesn't change. The shop
   app updates through its version check.
3. Read-only check: stores whose `english_name` has kana or kanji; any
   `purchase_line` rows with no prior status or kind (trip purchases carried
   over) and `purchase_line_unresolved` rows. The owner fixes store names in
   Studio.
4. Airtable purchases: re-export the Airtable schema and diff it against
   `airtable_schema.json`; then `mise run load -- --only 購入` (the owner's
   Airtable credentials), and read its review report (D21).
5. The owner records the Kinokuniya member program, its stores and fee in
   Studio, then enters receipts A and B on the board (the smoke test).
6. Reconciliation: `receipts:review`, the owner fills in the xlsx,
   `receipts:record` (dry run), then `receipts:record -- --apply`; each receipt
   replaces the loaded purchase it matches (D21).

Rollback before step 5 is a new migration; after it, the new tables hold data
that the old shape can't (dollars, discounts, past receipts).

## Questions → decisions

| Q   | Subject                       | Decision                                                                                                                                                  | Decided by                                                      |
| --- | ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| Q1  | Price semantics               | price as printed, net derived (D3, D4)                                                                                                                    | owner, 2026-12-16                                               |
| Q2  | Programs and fees             | program and fee tables (D4)                                                                                                                               | recommendation, not objected to at Gate 2 prep 2026-12-18       |
| Q3  | Japanese names                | English now; #228 researches (D17)                                                                                                                        | recommendation, not objected to at Gate 2 prep 2026-12-18       |
| Q4  | Uncatalogued lines            | kind vocabulary; 同人誌 copy may be named; 491 board an issue (D3)                                                                                        | owner, 2026-12-18                                               |
| Q5  | Per-line taxable flag         | out of scope                                                                                                                                              | recommendation, not objected to at Gate 2 prep 2026-12-18       |
| Q6  | Old receipts: zone            | a zone per 小売店 (D10)                                                                                                                                   | owner, 2026-12-18                                               |
| Q6  | Old receipts: late entry      | a late `pending` line is `not_on_list`, `followed_series`, and `not_found_before_purchase` by the `created_at` rule (D7)                                  | owner, 2026-12-18                                               |
| Q6  | Old receipts: purchase status | board stays `in luggage` (D12)                                                                                                                            | recommendation, not objected to at Gate 2 prep 2026-12-18       |
| Q7  | Followed-series signal        | `shop_add_new_work`, `shop_add_followed_work`, `shop_add_collected_work`, recorded by the add processor; copy lines by `purchase_line_copy_work` (D7, D8) | owner, 2026-12-18                                               |
| —   | Why each line was bought      | three facts in three views, a row only when established; unresolved adds in their own view (D7)                                                           | owner, 2026-12-18                                               |
| Q8  | Lines from the cart           | record `in cart` (D6)                                                                                                                                     | recommendation, not objected to at Gate 2 prep 2026-12-18       |
| Q9  | Percentage discount helper    | on the board (D13)                                                                                                                                        | owner, 2026-12-18 (loyalty-card discount entry)                 |
| Q10 | Where reconciliation happens  | script + xlsx review, CSV transcriptions (D14–D16)                                                                                                        | owner, 2026-12-18                                               |
| Q11 | 本体価格 from the 192 bar     | out of scope; an issue                                                                                                                                    | recommendation, not objected to at Gate 2 prep 2026-12-18       |
| Q12 | Points                        | out of scope                                                                                                                                              | recommendation, not objected to at Gate 2 prep 2026-12-18       |
| Q13 | Per-rate tax                  | rate rows, `tax_jpy` dropped (D5)                                                                                                                         | owner, 2026-12-16                                               |
| —   | Store names                   | `english_name`, `japanese_name`; `title` dropped (D9)                                                                                                     | owner, 2026-12-18 (split); Claude, Gate 2 (drop, key, required) |
| —   | Purchase label                | derived, store's local time, sort order (D11)                                                                                                             | owner, 2026-12-18                                               |
| —   | Board currency                | from the store's country, switchable (D13)                                                                                                                | owner, 2026-12-18                                               |
| —   | Several copies of one ISBN    | confirm on every further add; first `purchased`, further `duplicate` (D3, D12, D13)                                                                       | owner, 2026-12-18                                               |
| —   | Airtable purchases            | loaded in this change, 12:00 local plus offsets, lines at first insert (D21)                                                                              | owner, 2026-12-18 (scope); Claude, Gate 2 (the mapping details) |

## Calls for the owner

Made while writing this design; none has been seen by the owner.

1. **Online stores keep a stored zone** rather than "the owner's zone at
   purchase" (D10): their order records print the store's clock, and nothing
   records where the owner was.
2. **`title` is dropped,** and **the English name is required** (D9), also on
   the board's new-store form; a Japanese-only store gets its Japanese name as a
   placeholder English name until fixed.
3. **One purchase line per copy, ever** (`UNIQUE (個別資料_id)`, D3).
4. **A past receipt's 購入 is `brought home`** (D12).
5. **The migration carries existing purchases over** rather than refusing (D1);
   their lines have no prior status or kind, and their copy lines get a work
   fact evaluated when the migration runs (D1, D8).
6. **A line supertype `purchase_line`** (D3), so a bought add's line becomes its
   copy's line when processed, keeping its price, discounts and prior fact.
7. **`derived_total` adds shipping and fees** (D5).
8. **Default zones for countries other than `jp` and `us`** (D10).
9. **A 同人誌 copy line drops its in-store code** (D3).
10. **`is_followed` requires a 体現形 and a `ja` 表現形,** as discovery's
    `_LATEST` does, and is evaluated before the add's own 体現形 is inserted
    (D8). It is a SQL copy of `series.py`'s rule with a parity test, and
    `series.py` is not changed; a second add of one new ISBN in one purchase
    reads `followed_series` (D8's edge).
11. **The Airtable loader (D21):**
    - noon (12:00 local) as the loaded time;
    - lines written only when the purchase is first inserted, with later link
      changes reported;
    - `issues` and `電子の巻` links not loaded (no 個別資料 exist for them),
      only counted in the report;
    - `shipping` and `fees` (yen only in Airtable) on a dollar receipt put in
      the notes rather than loaded;
    - lines have no price (Airtable has none per line);
    - a receipt replaces the loaded purchases it shares a copy with, and keeps
      their order id, URL, shipping method and notes.
12. **Airtable fields only the owner can explain:**
    - `status` on a purchase (`placed`, `shipped`, …): is it the order's state
      when last edited, or does it still mean anything for old purchases? It
      loads as written.
    - `fees`: card or import fees? It loads into `fees` as yen.
    - `total $` on a store in Japan, or `total ¥` on a store in the United
      States: what the card was charged (a settled amount, as designed), or the
      receipt's own total in a second currency?
    - `Created`: not loaded; it only orders same-day collisions.
13. **The why-bought facts (D6, D7, D8), made while applying the owner's ruling
    of 2026-12-18:**
    - **Prior kinds renamed** to `no_copy_to_attach` and `isbn_not_in_database`,
      and the "not recorded" value dropped (no row instead).
    - **Unresolved adds are in none of the three fact views,** reading "appears
      only in the unresolved view" literally, although `not_on_list` and
      `not_found_before_purchase` are already true for them at purchase. The
      alternative gives them those two rows at once.
    - **Past-receipt lines on an owned copy** (a past receipt on an owned copy)
      get no listing and no discovery row, only the work fact: whether the copy
      had been on a list is lost.
    - **A listed copy gets no discovery row,** because nothing records who
      created a copy. A fact of origin would be a new table written by the
      discovery worker; offered as an issue, not designed here.
    - **`purchase_line_copy_work`** records a copy line's work at the moment the
      line is written (call, loader run or migration), not the receipt's date,
      which can't be rebuilt. It is a fourth side table beside the three
      `shop_add_*` ones, and a `shop_add_collected_work` table (a positive row)
      is added so that an add processed before this change reads "not captured".
      One table, `purchase_line_work`, written by `record_purchase` and
      `apply_add` alike, would replace all four; the owner-seen `shop_add_*`
      names stay unless the owner prefers it.
    - **`purchase_line_why`**, the joined reading view, shows NULL for a fact
      with no row. It stores nothing, but if the owner reads NULL as a missing
      fact in a relation, it is dropped and the three views are read directly.
    - **D1 evaluates `is_followed`** for carried-over copy lines when the
      migration runs.
