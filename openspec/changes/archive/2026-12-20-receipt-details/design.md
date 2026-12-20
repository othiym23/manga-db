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

**Amended with the owner's rulings of 2026-12-18 on the Gate 2 draft:**
unresolved adds get the facts already true at purchase (D7); one table,
`purchase_line_work`, holds the work fact (D7, D8); `purchase_line_why` stays
(D7); origin records for every 体現形 and 個別資料 are in scope, and the
discovery fact is read from them (D22, D7); the Airtable 購入 fields are
answered, and 購入 gains customs duties (D5, D21). Each ruling is marked
**owner, 2026-12-18** where it is applied.

**Second pass, the owner's further rulings of 2026-12-18:** the discovery fact
is a row only where provenance supports it (D7); origin for 著作 is a future
goal, issue #293 (Non-goals, D22); a row inserted with no origin still becomes
`manual` at commit, and the problems that can cause are listed with their
mitigations under Risks (D22); a past receipt keeps its work fact, dated by
`purchase_line_work.created_at` (D7, D8); and `fees` is dropped from the new
schema (D1, D5, D21).

**After Gate 2, the owner's two requirements of 2026-12-18** (found
with 魔法少女ダンデライオン 6, ISBN 9784098735730, copy 2312, bought on
Kinokuniya SF receipt B on 2026-12-11 and again on 2026-12-18): a volume the
owner already has is recorded as `duplicate` also across purchases (D12, D15,
D21), and the lookup can put an owned volume in the cart after a confirmation
(D13). Each is marked **(owner, 2026-12-18, after Gate 2)**, and Claude's
choices inside them are under Calls for the owner, 17 to 19.

**After the 会計 board's smoke test, the owner's three requests of 2026-12-20**
(D23–D25): the tax prefilled from the total and the rate calculated from it,
flagged, with a missing rate never blocking checkout; the board recording a
purchase made at home as brought home; and a confirmation after 「購入を記録」.
Each is marked **(owner, 2026-12-20)**; Claude's choices inside them are said
where they are made.

## Context

- `shopping-pwa` (#83) put `購入`, `purchase_item`, `purchase_op`, `shop_add`,
  `shop_add_purchase`, `record_purchase`, `apply_add` and the 会計 board on main
  (#242, migrations `20261215000100`–`300`). It was archived in #300
  (2026-12-18), and this branch is rebased onto that main, so its capabilities
  are main specs and this change's deltas to them are `MODIFIED`.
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
- **Nothing records who created a 体現形 or 個別資料** (read from main's
  `manga.sql` and `scripts/`, 2026-12-18). What each writer leaves behind:
  - **Discovery** (`scripts/discover/create.py`, `create_volume`) inserts the
    巻, 体現形, シリーズ links and a `pending` 個別資料, and records the ISBN in
    `seen_identifier`, all in one transaction, so
    `seen_identifier.first_seen_at` equals the 体現形's and the copy's
    `created_at`. It keeps nothing of the NDL record (`oai._record` drops the
    OAI header's `identifier`; the OpenSearch parser drops `guid`) or of the
    lane: the harvest and the monthly search both call `harvest.handle`, which
    only names the lane in the report CSV (`source_table` `jpro-book` or
    `ndl_search`) under `data/review/` on euterpe. The run is an `ndl_run` row
    (`client = 'discover'`), whose id the worker holds as `NdlRun.id`, but no
    catalogue row points at it.
  - **The add processor's** `apply_add` (SQL, SECURITY DEFINER) inserts a
    体現形 and/or a copy, and `shop_add_added (shop_add_id, 個別資料_id)` and a
    `seen_identifier` row in the same transaction. `shop_add_added` also records
    an add that _matched_ an existing copy, so it is not a record of creation.
  - **`record_purchase`** inserts a copy for an ISBN line with no copy to take,
    with its `purchase_item` row in the same transaction.
  - **The loaders** (`volumes.py`, `doujinshi.py`) record every row they write
    in `ingest.load_source` (`source_table`, `source_record`, `target_table`,
    `target_key`), including the discovered rows they adopt ("Discovered volumes
    are adopted, not duplicated"), so the ledger says which record a row is
    loaded from, not who created it. `ingest` is invisible to PostgREST.
  - **Studio** inserts leave nothing.
  - `dismiss_discovered` deletes a discovered copy and its 体現形.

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
  board, the first `purchased` and the others `duplicate` (D12, D13); and a
  volume the owner already has, from an earlier purchase or the catalogue, is
  recorded as `duplicate` too, whichever purchase is recorded later (owner,
  2026-12-18, after Gate 2; D12), with a lookup that carts an owned volume after
  a confirmation (D13);
- every 体現形 and 個別資料 created from now on records its origin (who or what
  created it, when, and the source record), existing rows get one where it can
  be told, and a volume in the collection can be traced back to it (D22; owner,
  2026-12-18).

**Non-goals:** those in the proposal (a report screen, exchange rates, points,
cataloguing magazines, goods and in-store-coded 同人誌, online orders #229,
changing the Airtable loaders' purchase data). Also:

- **A desktop `/receipts/` page** for reconciliation (owner, 2026-12-18): the
  follow-up issue #291. The matching rules live in one module (D15), so a page
  can reuse them.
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
- **Origin for 著作, 表現形 and 巻** (Claude, Gate 2): D22 records it for 体現形
  and 個別資料, the levels the owner named and the ones a purchase line reaches.
  A 巻 or 表現形 is traced through its 体現形.
- **Origin for 著作 is a future goal** (owner, 2026-12-18): a later change; see
  issue #293. This change does not record which add or run created a 著作; a
  bought add's `new_work` fact (D8) is the only trace of it.
- **A `fees` column** (owner, 2026-12-18): the earlier `fees` was meant for
  packaging and assembly fees charged by US services, such as Manga Republic,
  that assemble collections from Japan. No Airtable purchase populates it, so
  the new schema leaves it out; a later migration can add it if use cases
  justify (D5, D21).
- **Duties and shipping on the board** (Claude, Gate 2): entered in Studio until
  online orders (#229) get their own entry (D5).

## Schema at a glance

One migration, `<timestamp>_receipt_details.sql` (the plan picks the timestamp).
Names in **bold** are new.

| Object                                                    | Kind     | Key                                                                    | Notes                                                                                                                                                                                     |
| --------------------------------------------------------- | -------- | ---------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **`currency`**                                            | enum     |                                                                        | `jpy`, `usd` (D2)                                                                                                                                                                         |
| `購入`                                                    | table    | `id`; natural key unchanged; **UNIQUE (`id`, `currency`)**             | `currency`, `total`, `shipping`, **`duties`**, `settled_amount`, `settled_currency`, `prices_exclude_tax`, `tax_free`; the `_jpy`/`_usd` columns and `fees_jpy` dropped (D1, D2, D5, D21) |
| **`purchase_line`**                                       | table    | `id`; UNIQUE (`購入_id`, `line_number`); UNIQUE (`id`, `currency`)     | every receipt line: its price, in the 購入's currency (D3)                                                                                                                                |
| `purchase_item`                                           | table    | `purchase_line_id`; UNIQUE `個別資料_id`                               | reshaped: a line that is a copy (D3)                                                                                                                                                      |
| `shop_add_purchase`                                       | table    | `shop_add_id`; UNIQUE `purchase_line_id`                               | reshaped: a line that queued an add (D3)                                                                                                                                                  |
| **`purchase_line_uncatalogued`**                          | side     | `purchase_line_id`                                                     | `kind`, `label`, `code`, `quantity` (D3)                                                                                                                                                  |
| **`uncatalogued_kind`**                                   | enum     |                                                                        | `magazine`, `doujinshi`, `goods`, `bag`, `unknown` (D3)                                                                                                                                   |
| **`purchase_line_discount`**                              | table    | `id`; UNIQUE (`purchase_line_id`, `position`)                          | amount and printed name, in the line's currency (D4)                                                                                                                                      |
| **`discount_program`**                                    | table    | `id`; UNIQUE `name`                                                    | a member card or other program (D4)                                                                                                                                                       |
| **`discount_program_store`**                              | link     | (`discount_program_id`, `小売店_id`)                                   | the stores a program covers (D4)                                                                                                                                                          |
| **`discount_program_fee`**                                | table    | (`discount_program_id`, `period_start`)                                | `period_end`, `currency`, `amount` (D4)                                                                                                                                                   |
| **`purchase_line_discount_program`**                      | side     | `purchase_line_discount_id`                                            | the program a discount was given under (D4)                                                                                                                                               |
| **`purchase_tax`**                                        | table    | (`購入_id`, `rate`); UNIQUE (`購入_id`, `rate`, `currency`)            | the tax per rate (D5)                                                                                                                                                                     |
| **`purchase_tax_base`**                                   | side     | (`購入_id`, `rate`)                                                    | the base as printed, and whether it includes the tax (D5)                                                                                                                                 |
| **`purchase_line_prior_status`**                          | side     | `purchase_line_id`                                                     | the copy's status just before the call; no row when not captured (D6)                                                                                                                     |
| **`purchase_line_prior_kind`**                            | side     | `purchase_line_id`                                                     | `no_copy_to_attach` or `isbn_not_in_database`; no row when not captured (D6)                                                                                                              |
| **`prior_kind`**                                          | enum     |                                                                        | those two values (D6)                                                                                                                                                                     |
| **`purchase_line_work`**                                  | table    | `purchase_line_id`                                                     | `work line_work`: the line's work, written by `record_purchase`, `apply_add`, the purchases loader and D1 (D7, D8)                                                                        |
| **`line_listing`**, **`line_work`**                       | enum     |                                                                        | `on_list`, `not_on_list`; `followed_series`, `collected_work`, `new_work` (D7)                                                                                                            |
| **`line_discovery`**                                      | enum     |                                                                        | `found_before_purchase`, `not_found_before_purchase` (D7)                                                                                                                                 |
| `小売店`                                                  | table    | `id`; **UNIQUE NULLS NOT DISTINCT (`english_name`, `store_location`)** | `title` replaced by **`english_name`**, **`japanese_name`**; **`time_zone`** (D9, D10)                                                                                                    |
| **`net_price(purchase_line)`**                            | function |                                                                        | price less discounts (D4)                                                                                                                                                                 |
| **`tax(購入)`**                                           | function |                                                                        | the sum of its tax rows (D5)                                                                                                                                                              |
| **`derived_total(購入)`**, **`amount_paid(購入)`**        | function |                                                                        | from the lines, tax, shipping and duties (D5)                                                                                                                                             |
| `effective_rate(購入)`                                    | function |                                                                        | redefined: settled per receipt unit (D2)                                                                                                                                                  |
| **`local_purchased_at(購入)`**                            | function |                                                                        | the time on the store's clock (D11)                                                                                                                                                       |
| **`label(購入)`**                                         | function |                                                                        | `YYYY-MM-DD HH:MM <english_name>` (D11)                                                                                                                                                   |
| **`default_time_zone(territory)`**                        | function |                                                                        | a country's default zone (D10)                                                                                                                                                            |
| **`is_followed(著作)`**                                   | function |                                                                        | discovery's followed-series test, in SQL (D8)                                                                                                                                             |
| **`discovery_began_at()`**                                | function |                                                                        | the earliest `discover` `ndl_run`: when discovery began running (D7)                                                                                                                      |
| **`fill_store_time_zone`**                                | trigger  | BEFORE INSERT OR UPDATE OF `time_zone` on `小売店`                     | defaults and checks the zone (D10)                                                                                                                                                        |
| **`check_purchase_line`**                                 | trigger  | deferred constraint trigger                                            | each line's shape, prior fact, work fact and discounts (D3, D4, D6, D8)                                                                                                                   |
| `record_purchase`                                         | function |                                                                        | new signature; a further copy of an ISBN, or a copy of one the owner already has, is `duplicate`; writes the work row and a new copy's origin (D12, D22)                                  |
| `apply_add`                                               | function |                                                                        | links the add's existing line; writes its `purchase_line_work` row and the origin of what it creates; a further copy of an ISBN, or of an owned one, is `duplicate` (D3, D8, D12, D22)    |
| **`purchase_line_listing`**                               | view     |                                                                        | was the line on a list: a row only when established (D7)                                                                                                                                  |
| **`purchase_line_discovery`**                             | view     |                                                                        | a row only where origin or the start of discovery supports it (D7)                                                                                                                        |
| **`purchase_line_why`**                                   | view     |                                                                        | the listing and discovery views and the work table, joined onto the line for reading, with the work fact's `created_at` as `work_recorded_at`; not materialized (D7)                      |
| **`purchase_line_unresolved`**                            | view     |                                                                        | bought adds still `queued` or `kept`: lines awaiting resolution (D7)                                                                                                                      |
| **`purchase_summary`**                                    | view     |                                                                        | one row per 購入: label, totals, checks (D11)                                                                                                                                             |
| **`discount_program_savings`**                            | view     |                                                                        | per program, year and currency: discounts and fees (D4)                                                                                                                                   |
| **`origin_source`**                                       | enum     |                                                                        | `airtable_load`, `discovery`, `shop_add`, `checkout`, `reconciliation`, `manual` (D22)                                                                                                    |
| **`release_origin`**                                      | table    | `体現形_id`                                                            | `source`, `originated_at`, `created_by`, `created_via`: who created the 体現形, when, and the role that wrote the row (D22)                                                               |
| **`item_origin`**                                         | table    | `個別資料_id`                                                          | `source`, `originated_at`, `created_by`, `created_via`: who created the copy, when, and the role that wrote the row (D22)                                                                 |
| **`release_origin_airtable`**, **`item_origin_airtable`** | side     | (row id, `source_table`, `airtable_record`)                            | the Airtable record(s) a loaded row came from (D22)                                                                                                                                       |
| **`release_origin_harvest`**                              | side     | `体現形_id`                                                            | `ndl_run_id`, `record_identifier`: the JPRO record discovery harvested (D22)                                                                                                              |
| **`release_origin_search`**                               | side     | `体現形_id`                                                            | `ndl_run_id`, `discovery_source_id`, `record_identifier`: the monthly search's record (D22)                                                                                               |
| **`release_origin_shop_add`**                             | side     | `体現形_id`; UNIQUE `shop_add_id`                                      | the add that created the 体現形 (D22)                                                                                                                                                     |
| **`item_origin_shop_add`**                                | side     | `個別資料_id`; UNIQUE `shop_add_id`                                    | the add that created the copy (D22)                                                                                                                                                       |
| **`check_origin`**                                        | trigger  | deferred constraint trigger                                            | fills `manual` for a row inserted with no origin; checks side rows against the source (D22)                                                                                               |
| `dismiss_discovered`                                      | function |                                                                        | also deletes the dismissed rows' origin (D22)                                                                                                                                             |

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
  board writes yen only); `total := total_jpy` (or `total_usd`); `shipping` from
  `shipping_jpy`. `tax_jpy` becomes one `purchase_tax` row at rate 10 with no
  base (the board's only rate). A 購入
  with both `total_jpy` and `total_usd` becomes `jpy` with `total_usd` as its
  settled amount in `usd`.
- **Lines:** each `purchase_item` row becomes a `purchase_line` (numbered per
  購入 by `created_at`, then `個別資料_id`) with `price := price_jpy`, or
  `price_usd` on a `usd` 購入, and a `purchase_item` row pointing at it; each
  `shop_add_purchase` row likewise, numbered after them. They get no prior
  status or kind (D6: not captured), except a bought add's, which gets
  `isbn_not_in_database` (it can only have come from an ISBN no 体現形 had), so
  a carried-over bought add reads `not_on_list`, and `not_found_before_purchase`
  too when its purchase was after discovery began (D7). A copy line that is not
  a bought add's gets its `purchase_line_work` row, evaluated by `is_followed`
  when the migration runs (D8; the row's `created_at` is the migration's time);
  an add line already processed gets no work row (nothing recorded it).
- **Origins** (D22) are backfilled first, before the lines are reshaped, so the
  `checkout` signature can still read `purchase_item.created_at`.
- **Stores:** D9's split, applied to every 小売店 and to the ledger's records of
  the stores loader.
- **Old columns** go last: `total_jpy`, `total_usd`, `tax_jpy`, `shipping_jpy`,
  `fees_jpy` on 購入; `price_jpy`, `price_usd` on `purchase_item`; `price_jpy`
  on `shop_add_purchase`; `title` on 小売店. The old `record_purchase` signature
  is dropped (D12). `fees_jpy` has no new home (owner, 2026-12-18; D5). Nothing
  writes it, but the migration first raises if any 購入 has a value in it,
  rather than drop data without a word (Claude, Gate 2). Likewise it raises,
  naming each, for an amount in the currency a 購入 is not carried into:
  `tax_jpy` or `shipping_jpy` on a `usd` 購入, `price_jpy` on a line of one
  (`purchase_item` or `shop_add_purchase`), or `price_usd` on a line of a `jpy`
  購入; and for a bought add the old `apply_add` processed, whose one line takes
  the add's price, a copy priced otherwise (`price_jpy` differing from the add's
  on a `jpy` 購入, any `price_usd` on a `usd` one) (receipt-details Task 2 and 3
  reviews).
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
  negative: `total`, `shipping`, `duties` (D5). Each has a CHECK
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
  check in `record_purchase`. It is also what keeps an older receipt reconciled
  late from taking a copy a newer purchase has already bought: that copy has its
  line, so the older receipt's line for the same ISBN gets a new copy (owner,
  2026-12-18, after Gate 2; D12).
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
  `uncatalogued_kind`: `magazine`, `doujinshi`, `goods`, `bag`, `unknown`. The
  why-bought views leave out bags and goods, as every uncatalogued line.
- **A 同人誌 line may name a 同人誌 copy** the owner picks (owner, 2026-12-18):
  it is then a `purchase_item` line to that 個別資料 (whose exclusive FK points
  at the 同人誌), not an uncatalogued one. Its in-store code is not kept
  (Claude, Gate 2: the transcription keeps it; the copy is the fact that
  matters).
- **Shape, checked at commit** by the deferred constraint trigger
  `check_purchase_line()` on `purchase_line`, `purchase_item`,
  `shop_add_purchase`, `purchase_line_uncatalogued`, the prior tables,
  `purchase_line_work` and `purchase_line_discount`. For each line touched: it
  is uncatalogued, or it is a copy or an add (or both), never neither and never
  uncatalogued and another; and D4's, D6's and D8's rules. Fails with 23514
  naming the line.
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
    `prices_exclude_tax`, plus `shipping` and `duties` when set. NULL when it
    has no lines, any line has no price, or the prices exclude tax and `tax` is
    NULL. Shipping (shipping and handling) is added because an online order's
    total includes it (#229); the spec's requirement says so (Claude, Gate 2).
    Duties are added because the owner pays them for the purchase (owner,
    2026-12-18).
  - `amount_paid(購入)`: `derived_total`, less `tax` when `tax_free`.
  - Checked against the spec's receipts: 書泉 ¥56,815 / ¥56,815; 蔦屋 ¥6,017;
    紀伊國屋 新宿本店 ¥6,870 + ¥687 = ¥7,557; SHIBUYA TSUTAYA ¥14,382 and
    ¥13,075 paid; receipt A $80.95 + $6.98 = $87.93.
- **Customs duties** (owner, 2026-12-18: "tariffs are now a requirement for
  overseas purchases"): 購入 gains `duties numeric(10, 2)`, optional, never
  negative, whole yen on a yen receipt, in the receipt's currency like
  `shipping`: the tariffs and customs duties charged to import the purchase. It
  is one amount per purchase, not per rate or line: a carrier's bill gives one.
  Named `duties`, not `tariff` (Claude, Gate 2): a tariff is the schedule of
  rates, and the amount charged under it is the duty, which is the word on a
  carrier's or customs bill ("duties and taxes"). `purchase_summary` shows it.
  - **Not on the board** (Claude, Gate 2): the board is for checkout in a store,
    where no duty is charged, and it has no shipping field either. Duties and
    shipping are entered in Studio until online orders (#229) get an entry form,
    which should show both; showing duties on every board receipt would add a
    field that is always blank.
  - The Airtable purchases loader maps nothing to it (D21): Airtable 購入 has no
    such field.
- **No `fees` column** (owner, 2026-12-18): "fees" was meant for packaging and
  assembly fees charged by US services such as Manga Republic, which assemble
  collections from Japan. It is not populated in any Airtable purchase, so the
  new schema leaves it out and the migration drops `fees_jpy` (D1; euterpe has
  no 購入 rows). A later migration can add it if use cases justify.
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

### D7. Why each line was bought: three facts, each present only once established (owner, 2026-12-18; amended by the owner's rulings of 2026-12-18)

The earlier single view of reasons (one `reason` column) mixed three questions,
and several of its values were not facts about the world: they said what the
database knew, or that it knew nothing. The owner's ruling replaces it with
three facts. Each is a relation whose rows are true statements, and a line with
no row for a fact is a line about which that fact was not established (ADR-006
§3: a missing relationship is a missing row, never a NULL).

**The shape: two views and a table, one per fact, and a summary view for
reading.**

- `purchase_line_listing` (view): was the line on a list? One row per line where
  that is established. The column `listing` has the enum `line_listing`:
  `on_list` or `not_on_list`.
- `purchase_line_work` (**table**; owner, 2026-12-18): its work in the
  collection. The column `work` has the enum `line_work`: `followed_series`,
  `collected_work` or `new_work`. It is stored, not derived, because it is a
  snapshot that `連載状況` can't rebuild (D8). Its `created_at` is the date the
  fact was evaluated (owner, 2026-12-18), which `purchase_line_why` shows as
  `work_recorded_at`.
- `purchase_line_discovery` (view): had discovery found it before the purchase?
  The column `discovery` has the enum `line_discovery`: `found_before_purchase`
  or `not_found_before_purchase`. A row only where provenance supports it
  (below; owner, 2026-12-18).
- `purchase_line_why` (view, not materialized; kept by the owner, 2026-12-18):
  left-joins the three onto the line, for reading. A NULL in it means "no row
  for that fact", and the view stores nothing. It also shows the work fact's
  `created_at` as `work_recorded_at`, and the origin source of the line's
  体現形.
- `purchase_line_unresolved` (view): the lines awaiting resolution (below).

The two fact views have `purchase_line_id`, `購入_id` and the fact column; the
table has `purchase_line_id` and `work`; `purchase_line_why` and
`purchase_line_unresolved` add `label`, `local_purchased_at`, `小売店_id`, the
copy and the add.

**Why this shape.** One question gets one relation, and its answers are values
of one column: `on_list` and `not_on_list` are the two answers to "was it on a
list?", and a row says the question was answered. One relation with three
columns would put a NULL in every column the line has no fact for, which is the
missing fact ADR-006 forbids; six relations, one per value, would repeat every
key and join for no gain. Every value reads as a sentence about the line ("the
line was `not_on_list`", "its 著作 was a `new_work`") and not as a state of the
database. The summary view is a convenience for reading and is derived, so its
NULLs are a display of absence, not stored.

**Which lines are in them.** A catalogued line: a `purchase_item` line (a copy,
including a bought add once processed, which then has both a `shop_add_purchase`
and a `purchase_item`), or a bought add's line before it is processed.
Uncatalogued lines never appear. **A bought add not yet processed** (`queued` or
`kept`) has the facts already true at purchase: `not_on_list`, from its prior
kind `isbn_not_in_database` (the ISBN was in no 体現形 at the call, so it was on
no list), and, when the purchase was after discovery began running,
`not_found_before_purchase` from the same prior kind (discovery had not found
it; below). Only its work fact waits for processing, and it stays in
`purchase_line_unresolved` until then (owner, 2026-12-18).

**1. Was it on a list? (`purchase_line_listing`)**

| `listing`     | When                                                                                                               |
| ------------- | ------------------------------------------------------------------------------------------------------------------ |
| `on_list`     | prior status `research`, `queued`, `want`, `in cart` or `out of print`                                             |
| `not_on_list` | prior status `pending`; or prior kind `no_copy_to_attach`; or prior kind `isbn_not_in_database` (processed or not) |

No row when the prior fact was not captured (a line from Airtable, or recorded
before this change), and none when the prior status is an owned one: a past
receipt attached to a copy that was already `purchased` or `shelved` says
nothing about whether it had been on a list (the owner has not ruled otherwise;
left as is, 2026-12-18). The owned status stays stored (D6). A late `pending`
line is `not_on_list` like any `pending` line: `pending` copies are made by
discovery and not yet triaged onto a list.

**2. Its work in the collection (`purchase_line_work`, a table)**

| `work`            | A bought add (a line with a `shop_add_purchase`)             | A copy line (no add)              |
| ----------------- | ------------------------------------------------------------ | --------------------------------- |
| `followed_series` | `apply_add` sent it to an existing 著作 that `is_followed`   | its 著作 `is_followed`            |
| `collected_work`  | `apply_add` sent it to an existing 著作 that is not followed | its 著作 is not followed          |
| `new_work`        | `apply_add` created the 著作 for it                          | never: a copy that exists has one |

The writers, each when it writes the line or settles the add (D8):
`record_purchase` for its copy lines that are not bought adds; `apply_add` for a
bought add's line, when it processes the add; the Airtable purchases loader
(D21) and D1's carry-over for their copy lines. An add not yet processed has no
row, and is in the unresolved view. A line with no row has no work fact (a
同人誌 copy has no 著作; an add processed before this change recorded nothing).
Airtable lines get only this fact. A past receipt keeps its work fact, as of the
day it was evaluated (owner, 2026-12-18, option (a)): the row's `created_at` is
that date, which for a past receipt is the reconciliation date and not the
purchase date, and `purchase_line_why` shows it as `work_recorded_at`.

**3. Had discovery found it before the purchase? (`purchase_line_discovery`)**

A row only where provenance supports it (owner, 2026-12-18: "only add facts with
provenance. Don't add a line just to have an entry."). The fact is read from
origin records (D22). "Discovery found it" means discovery created the
line's 体現形: a copy discovery creates always comes with its 体現形, and a copy
made later for a discovered 体現形 (by `record_purchase`, the add processor or
the loader adopting it) was still found by discovery.

| `discovery`                 | When                                                                                                                                                                                                                                                      |
| --------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `found_before_purchase`     | the copy's 体現形 has origin `discovery` with `originated_at` before the purchase's time                                                                                                                                                                  |
| `not_found_before_purchase` | the copy's 体現形 has origin `discovery` with `originated_at` at or after the purchase's time (a receipt entered late); or the line's prior kind is `isbn_not_in_database` (processed or not) **and** the purchase's time is after `discovery_began_at()` |

**Every other line has no row:** an uncatalogued line; a 同人誌 copy (no
体現形); a copy whose 体現形 has origin `airtable_load`, `shop_add`, `manual` or
none, whatever the purchase's date (an Airtable-origin volume bought in 2019,
and an Airtable-origin `want` copy bought after discovery began, each have no
discovery row); an unknown ISBN bought before discovery began. The origin rule
is taken first, so a line never has two rows.

- **When discovery began** (`discovery_began_at()`, Claude, Gate 2: the owner
  said "after discovery began running" and left the definition to the design):
  `min(ndl_run.started_at) WHERE client = 'discover'`, the start of the worker's
  earliest daily run on record, NULL (so no row by the prior-kind rule) when
  there is none. Why this fact:
  - an `ndl_run` row is written once, never updated, before the run's first
    request and so before any record it handles, and a run's origin rows
    reference it with RESTRICT;
  - it is a database fact anyone can read back, not a date typed into a view;
  - it errs toward leaving a fact out, not asserting a false one. `ndl_run` came
    with ADR-012 (migration `20261216000100`, 2026-12-16), after the worker's
    first runs (the recorded harvest fixture is from 2026-12-13), so a purchase
    between the worker's first run and the first `ndl_run` row reads as "before
    discovery began" and gets no row. The earliest such row on euterpe was not
    queried; the deploy check reads it (Migration plan step 3).
  - **Rejected:** a documented date in the view (the first run's date on euterpe
    is not known here, and a constant in a view is a hidden fact); the earliest
    `discovery` origin (a dismissed candidate's origin is deleted, so the start
    would move later and rows would flip); the earliest `seen_identifier` for
    `ndl_search` (`apply_add` writes those too).
  - A clean-up of old runs must keep the earliest `discover` row; its COMMENT
    says so.
- **A listed copy now gets a row only from its origin** (owner, 2026-12-18): a
  `want` copy that discovery created and the owner moved onto a list is
  `found_before_purchase` when discovery created it before the purchase; a
  `want` copy the owner entered in Airtable has no discovery row.
- **The two rules agree for a bought add.** Its prior kind gives
  `not_found_before_purchase` at the call (when after discovery began); once
  processed, its 体現形's origin is `shop_add`, or `discovery` dated after the
  call, which is after the purchase: the second reads
  `not_found_before_purchase` too, and the first still has no row of its own to
  conflict. The prior-kind rule is what gives an unprocessed add the fact at
  once, and the view takes the origin rule first so a line never has two rows.
- **Late entry, kept consistent:** the comparison is with the purchase's time,
  not the time of entry. A receipt dated 2026-12-04 and entered on 2026-12-16
  for a copy whose 体現形 discovery created on 2026-12-15 is
  `not_found_before_purchase`.
- **The old "missed volume"** is the reading `followed_series` with
  `not_found_before_purchase` in `purchase_line_why`. It now counts only lines
  with provenance for it: a volume the owner entered in Airtable before
  discovery existed no longer reads as missed, so no filter on the origin source
  is needed, though `purchase_line_why` still shows it.

**Unresolved lines (`purchase_line_unresolved`).** One row per bought add that
is `queued` or `kept`: the line, its 購入, label, time and store, the add and
its status. Once the processor adds it, the line leaves the view and gets its
work row. What happens to a `kept` add (a not-found ISBN the owner keeps)
belongs to the separate change `add-status-and-pending-release` (#280/#281);
this view only reads the add's status, and that change decides whether a kept
add ever resolves.

- **A `duplicate` line** (a further copy of an ISBN in one purchase, D12) gets
  its facts like any other line, from what was known before its own line and
  from its own copy's 体現形, and not from the status it ends in: the views read
  `purchase_line_prior_status`, `purchase_line_prior_kind` and the origin
  tables, never the copy's current status. A further copy that is a new
  個別資料 has prior kind `no_copy_to_attach` (`not_on_list`; its discovery
  fact, if any, from its 体現形's origin, as the first copy's); one that took a
  `want` copy is `on_list`; a further copy of an unknown ISBN is an unresolved
  add like the first.
- **A `duplicate` of a volume the owner already has** (owner, 2026-12-18, after
  Gate 2; D12) is the same: its facts come from what the call found for its own
  line, never from the other copy being owned or from the status it ends in. A
  new copy is `no_copy_to_attach`, so `not_on_list`; a carted copy that ends
  `duplicate` because another copy is owned keeps its prior status `in cart`, so
  `on_list`. Neither line gets a "prior status is owned" outcome, because an
  owned copy is taken only by a past receipt's line, which keeps its status and
  so is not a `duplicate`; that case is the one already ruled above (no listing
  row). That the 体現形 was owned elsewhere is not a fact about the line, and no
  view reads it.
- Values are English snake case, as the views' other names (ADR-008).

**The two dollar receipts (A and B), recorded on 2026-12-16** with 15 book
lines: 2 ISBNs with `want` copies, 2 with `pending` copies whose 体現形
discovery created on 2026-12-15 (entered after that, and dated earlier), and 11
unknown ISBNs:

- the 2 `want` lines: `on_list`; a work row, `followed_series` or
  `collected_work` as `is_followed` gave when the call ran, dated 2026-12-16;
  and no discovery row, their 体現形 being loaded from Airtable (a `want` copy
  that discovery had created would have `found_before_purchase` when created
  before the receipt's time);
- the 2 `pending` lines: `not_on_list`, `followed_series` (discovery only
  creates `pending` copies for followed series), and `not_found_before_purchase`
  (discovery created their 体現形 after the purchases' times: the origin is the
  evidence);
- the 11 unknown lines: `not_on_list`, no work row, in
  `purchase_line_unresolved`, and **no discovery row**: both receipts
  (2026-12-04 and 2026-12-11) precede the earliest `discover` `ndl_run`, which
  cannot be earlier than 2026-12-16, so discovery had not begun running as far
  as the database shows (estimated from the migration's date; euterpe not
  queried). Each gets its work row when its add is processed.

**Rejected:** one `reason` column of mixed values; one relation with three
nullable columns as the only form; an "unknown" or "not recorded" value for a
fact not established; a status-based "after the fact" value (it is not a reason,
only a fact not captured); a per-line "was it a followed series" flag evaluated
by the view over the live `連載状況` (it would move when the series ends); the
`pending` copy's `created_at` as the discovery time (an audit column, and silent
for a listed copy); holding back an unprocessed add's listing and discovery
facts until processing (they are true at purchase; owner, 2026-12-18); a
discovery row for every line, which would have said `not_found_before_purchase`
of Airtable-origin volumes and of purchases from before discovery existed
(owner, 2026-12-18); leaving a past receipt's work fact out (option (b); the
owner chose (a), keep it and date it).

### D8. The work fact: one table, written when a line is recorded or an add is processed (Q7: owner, 2026-12-18; one table: owner, 2026-12-18)

The add processor matches a 著作 on its title alone (`scripts/discover/adds.py`,
`_one_work`), so an add that goes to an existing 著作 is not always a new volume
of a series the owner follows: it may fill a gap in an older volume of a
finished series, or be another edition (特装版, 新装版). The work fact records
which of three it was, once, and never changes afterwards (a later change to
`連載状況` doesn't move it).

**`purchase_line_work`** (owner, 2026-12-18):
`purchase_line_id integer PRIMARY KEY REFERENCES purchase_line`,
`work line_work NOT NULL`, `created_at`, `modified_at`. It replaces the four
side tables of the Gate 2 draft (`shop_add_new_work`, `shop_add_followed_work`,
`shop_add_collected_work`, `purchase_line_copy_work`), and the draft's view of
the same name: the table is the fact. `FD:` none beyond the key. Its
`created_at` is when the fact was evaluated (owner, 2026-12-18: past receipts
keep the work fact, and the date it was evaluated is recorded). For a receipt
entered late or a past receipt reconciled, that is the entry or reconciliation
date, not the purchase date, because `連載状況` keeps no history. No separate
column; `purchase_line_why` shows it as `work_recorded_at`, so a reader sees how
far the fact is from the purchase.

- **Writers:**
  - `record_purchase`: for each copy line it records that is not a bought add's
    (a bought add's line has no copy yet), `followed_series` when `is_followed`
    holds for the 著作 of the copy's 体現形 when the call runs, else
    `collected_work`. A 同人誌 copy has no 著作 and gets no row.
  - `apply_add`, for a bought add, when it processes it: `new_work` in the
    branch where `volume` has no `著作_id` and the function inserts a 著作;
    `followed_series` when the add went to an existing 著作 for which
    `is_followed` holds at that moment; `collected_work` when it went to an
    existing 著作 for which it does not.
  - The Airtable purchases loader (D21) and D1's carry-over, for their copy
    lines, as `record_purchase` does, when they run.
- **Rules,** in `check_purchase_line` (D3): a work row only on a catalogued line
  (never uncatalogued); `new_work` only on a line that is a bought add's (a copy
  that exists has a 著作). `record_purchase` and `apply_add` each write exactly
  one row per line they settle; a pgTAP test pins it, since a CHECK can't
  (loaded and carried-over add lines have none).
- **"At purchase time"** is the honest moment, and the nearest reachable one is
  the moment the line is recorded or the add processed: `連載状況` keeps no
  history, so the state on the receipt's date can't be rebuilt, and for a
  receipt entered late the fact is as of entry (as D6's prior status is). A past
  receipt's fact is kept, not left out (owner, 2026-12-18, option (a)), and
  dated by `created_at`: for a past receipt, the reconciliation date.

**Why the name `purchase_line_work`, not `purchase_fact`** (the owner asked what
is wrong with `purchase_fact`; Claude, Gate 2, for the owner to overrule):
`purchase_fact` is too generic. Every row of every relation is a fact, so the
word names nothing, and this table holds one of the three facts about a line,
not the purchase's facts: the other two are the views `purchase_line_listing`
and `purchase_line_discovery`, which a name like `purchase_fact` would seem to
include. `purchase_line_work` says what the row is keyed by (a purchase line)
and which fact it holds (its work), and matches its two siblings' names.

**BCNF, and the dependencies a single table could hide** (owner's request,
2026-12-18):

- **Within the table:** its only determinant is `purchase_line_id`, the key; a
  table of a key and one attribute is in BCNF.
- **An add bought on two lines?** Impossible: `shop_add_purchase` is keyed by
  `shop_add_id` with `purchase_line_id` UNIQUE (D3), so an add has at most one
  line and a line at most one add. Two lines of one unknown ISBN are two adds
  (D12). Keying the fact by the line instead of the add therefore loses nothing
  and repeats nothing: line and add determine each other.
- **A bought add after processing** has both `shop_add_purchase` and
  `purchase_item` on one line, and one work row, written once by `apply_add`;
  `record_purchase` never writes one for a bought add's line. No line can get
  two values from two writers.
- **Does the value depend on something outside the key?** It was computed from
  the 著作's `連載状況` and 体現形 at the write time, which is not a column; it
  is a snapshot, so it is not functionally determined by any current column, and
  storing it is not a redundancy. Two lines of one 著作 written at different
  times can differ, which is the point.
- **An add not bought at all** (queued from the shop app without a purchase) has
  no line, so `apply_add` records no work fact for it. Does anything else need
  the old `shop_add_new_work` for such an add? Checked: no view or function
  reads it but the why-bought views, and those are about purchase lines. What a
  non-bought add created is now in its origin rows (D22:
  `release_origin_shop_add`, `item_origin_shop_add`). Whether it created the
  **著作** is not recorded for a non-bought add, because origin stops at the
  体現形 (Non-goals; a 著作 origin is a later change, #293); if its want copy is
  bought later, that line's work is read when it is recorded (`followed_series`
  or `collected_work`), which is true then: the 著作 existed at that purchase.
  Listed under "Calls for the owner".

**The predicate, `is_followed(著作)`** (STABLE SQL, over the row type, as
ADR-006 §6 wants), is read off `scripts/discover/series.py`, where it is the
inline SQL `_LATEST` that `load_runs` runs (design D2 of `discovery-workers`): a
著作 is followed when it has a Japanese 表現形 (`language = 'ja'`) with at least
one 体現形 under it (a Run exists only then), and its `連載状況` is neither
`完結` nor `打ち切り`. The migration adds the function and grants `EXECUTE` to
`authenticated`, `discovery_worker` and `service_role`. `series.py` is not
changed (Claude, Gate 2: the worker is rebuilt for D22 anyway, but making
`_LATEST` call the function changes how discovery picks series, which is not
this change's business): a parity test pins that `is_followed` and `_LATEST`
agree on an ongoing work, a finished work, a cancelled work, a work with no `ja`
表現形 and a work with no 体現形. A later change may make `_LATEST` call the
function, so that the worker and `apply_add` share one definition.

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
  four side tables, three keyed by the add and one by the line (the Gate 2
  draft: one fact in four places, with exclusivity held by a test; owner,
  2026-12-18); a view named `purchase_line_work` over them.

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
    purchase line, then a buyable copy that is not `in cart`, then makes a new
    copy, as the spec says. A copy `in cart` is the board's, waiting for the
    next purchase (owner, 2026-12-18, after Gate 2; Claude's call, 18 under
    Calls for the owner): a receipt reconciled late must not take it, or the
    board's line for it would be refused as already bought. A line that names
    the copy (`use copy`) still takes it;
  - a copy that already has a purchase line is refused with 55000, DETAIL
    `個別資料_id=N has a purchase line`, before the UNIQUE key would raise
    23505; this holds on any receipt, not only a past one (a copy put back in a
    buyable status after its purchase is refused the same way);
  - **the 購入's status is `brought home`**, not `in luggage` (Claude, Gate 2: a
    past receipt's books are home already; `in luggage` stays for the board, per
    Q6's recommendation, not objected to at Gate 2 prep 2026-12-18).
- **Prior facts** are written as D6 says, from the status read under
  `FOR UPDATE`, and a copy line's `purchase_line_work` row as D8 says.
- **A new copy's origin** (D22): each copy the call creates (an ISBN line with
  no copy to take, or a further copy) gets an `item_origin` row, source
  `checkout`, or `reconciliation` when `past_receipt` is true (only the
  reconciliation's record step passes it, D16). Its purchase line is found
  through its `purchase_item` row, which the call writes in the same
  transaction.
- **Idempotent by op id,** SERIALIZABLE, SECURITY INVOKER, granted to
  `authenticated` (the board) only, as today; the reconciliation runs as
  `postgres` over `LOAD_DSN` (D16). The COMMENT ON says a concurrent replay is
  40001, retried (fixes #245's comment half). To make that true, the call writes
  its `purchase_op` row before its 購入 (the FK to 購入 deferred for that
  statement), so a concurrent replay collides on the key its replay check read,
  which SERIALIZABLE reports as 40001; written after the 購入, the replay met
  `購入_natural_key` first, a plain 23505 (Task 3 review, checked with two
  sessions).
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
  - **Status** (owner, 2026-12-18; extended across purchases by the owner,
    2026-12-18, after Gate 2): the call reads, for each 体現形 it touches,
    whether any copy of it is owned (`is_owned`) **before the call changes
    anything**, in the same read that locks the copies (D6). Then, for
    each 体現形: if a copy was owned, every line of the call that sets a status
    gives its copy `duplicate` (glossary 複本); if none was, the lowest-numbered
    such line gives its copy `purchased` and every further line `duplicate`. A
    new copy created for a line that sets a status is inserted with that status.
    The owned copy may come from an earlier purchase or from the catalogue (an
    Airtable copy with no purchase line). A `duplicate` is not itself owned, so
    it never makes a later line a duplicate. If the owner wants to keep more
    than one copy, they change the status afterwards. On a past receipt, a copy
    in an owned status keeps its status (as for any line), and counts as the
    owned copy: only a copy the call sets, or creates, for a further line is
    `duplicate`.
  - **Which copy is the original** (owner, 2026-12-18, after Gate 2; Claude's
    call, 17 under Calls for the owner): the one **recorded first** keeps
    `purchased`, and whichever purchase is recorded later gets the `duplicate`,
    whatever the receipts' dates. Recording an older receipt after a newer
    purchase therefore makes the older line the `duplicate`, and the owner swaps
    the two statuses in Studio if the other copy is the one they keep.
    Reordering by purchase time was rejected: the call would have to rewrite the
    status of a copy an earlier call (or the owner) already settled, perhaps
    shelved since, which a status that is a fact about the copy now shouldn't
    have done to it; the two copies are identical, so which one is called the
    duplicate says nothing about the books; and a call's result would depend on
    rows it never reads (every other purchase's date), where "owned when the
    call ran" is one read under the lock. The date of each purchase stays on its
    line, so a swap loses nothing.
  - **The owner's case** (魔法少女ダンデライオン 6, copy 2312): today's purchase
    is recorded first with 2312 `in cart`, so 2312 becomes `purchased`, with its
    line. Receipt B is reconciled afterwards: its ISBN line finds 2312 owned but
    with a purchase line (so not "an owned copy with no purchase line"), and not
    buyable, so it takes nothing, creates a new copy and, the 体現形 having an
    owned copy, makes it `duplicate`. If B is reconciled first while 2312 is
    still `in cart`, B's line skips it (above) and creates a copy, which is
    `purchased`; today's purchase then records 2312 as `duplicate`. If 2312 is
    `pending` and not carted, whichever is recorded first takes it and the other
    makes a new copy, `duplicate`. In every order, the one-line-per-copy key
    (D3) means no copy is on two receipts, and no call is refused.
  - `duplicate` is not owned (`is_owned`) and not buyable (`is_buyable`), so
    owned counts leave a `duplicate` copy out until the owner changes it, and a
    past receipt can't attach to one.
  - **Concurrent calls:** two purchases recording different copies of one 体現形
    at once each read "no owned copy" and each write a status: a write skew,
    which SERIALIZABLE (ADR-007) detects, so one call fails with 40001 and is
    retried, and finds the other's copy owned. No lock beyond the copy locks is
    added, and no test pins the race (the existing retry paths cover it).
  - **The why-bought views** are unaffected: they read the prior status and
    kind, and the work rows, not the status the call set (D7).
- **`apply_add`:** for a bought add, instead of inserting a `purchase_item` at
  the add's price, it inserts `purchase_item (purchase_line_id, 個別資料_id)`
  for the add's existing line, and the line's `purchase_line_work` row (D8). For
  any add, bought or not, it writes the origin of each row it creates: a
  new 体現形 gets `release_origin` `shop_add` and a `release_origin_shop_add`
  row; a new copy gets `item_origin` `shop_add` and an `item_origin_shop_add`
  row (D22). A copy or 体現形 it only matches keeps its own origin. The add's
  copy is `purchased`, or `duplicate` when an earlier line of the same purchase
  is a copy of that 体現形 or an add of the same ISBN (by line number, not by
  the order the adds are processed), **or when the 体現形 has an owned copy that
  is not this line's own** (owner, 2026-12-18, after Gate 2): the add processed
  later is the duplicate, as the call recorded later is for `record_purchase`.
  Two bought adds of one ISBN from two purchases are the case: the second
  processed finds the first's `purchased` copy. A copy that is `in cart` is not
  taken by a bought add, for the reason a past receipt doesn't take it (above).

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
- **A line the board marks 「複本」** (owner, 2026-12-18, after Gate 2; Claude's
  call, 19 under Calls for the owner): a board line, a copy or an ISBN line,
  shows the mark (the existing `status.duplicate` label, 複本 / Duplicate) when
  the snapshot shows an owned copy of its ISBN (`shop_copy` and `isbn_holding`
  rows with an `is_owned` status, the set `scan.js` already holds as `OWNED`),
  or when it is a further line of an ISBN already on the board. It is a hint,
  with no dialog: the owner is standing at the till with the receipt, so the
  books are bought, and the cart step below has already confirmed an owned
  volume. The server decides the status (D12), so a stale snapshot can only make
  the mark wrong, never the record. 同人誌 lines have no ISBN and no mark.
- **Carting an owned volume from the lookup** (owner, 2026-12-18, after Gate 2):
  in `scan.js`, `renderResult` gives a result of kind `owned` a
  「カゴに入れる」 button (`button.cart-owned`, dispatching `shop:cart-owned`
  with the ISBN, as 「追加」 dispatches `shop:add`). `app.js` handles it by
  asking `window.confirm` with
  `confirmCartOwned`: 「この巻はすでに持っています。もう一冊カゴに入れますか？」
  (en "You already own this volume. Put another copy in the cart?"), in both
  languages of `i18n.js`. Cancel does nothing: no line, no notice, the result as
  it was. OK calls `addBoardIsbn(isbn)` and shows the board,
  as 「＋ スキャンして追加」
  does.
  - **The cart path is an ISBN line on the board,** not a new 個別資料 made at
    once (Claude's call, 19). The board already holds ISBN lines offline, as
    `cart`-store entries; `record_purchase` already makes the copy for one and,
    by D12, makes it `duplicate` because the volume is owned. Making a copy
    `in cart` at the tap would need a new function, a queued op and its refusal
    path, and an abandoned tap would leave a stray `in cart` 個別資料
    to remove. The line has the cart's visible behaviour: it is on the board,
    survives a restart, and 「カゴから外す」 takes it off.
  - **One dialog per action.** A tap that finds the ISBN already in this
    purchase (an ISBN line, or a copy `in cart`) would also meet
    `confirmAnotherCopy`. It doesn't: the tap asks one `window.confirm` whose
    text is `confirmCartOwned`, followed on a new line by `confirmAnotherCopy`'s
    sentence (with its `{n}`) when the count is above zero. Cancel anywhere adds
    nothing. `confirmAnotherCopy` still guards the board's own
    「＋ スキャンして追加」 path, where an owned volume asks nothing more: the
    line is marked 複本 (above).
  - **Where it shows:** only a result of kind `owned`. A listed volume already
    has 「カゴに入れる」 on its card (the list), and an untracked one
    has 「追加」. The lookup works offline, from the snapshot, so does the
    button.
  - Two WebKit stack tests, no more: one taps 「カゴに入れる」 on an owned
    volume, cancels (nothing on the board), taps again and confirms (an ISBN
    line, the board shown, one dialog each time); the recorded-status check of
    the stack test above gets a second purchase of an owned ISBN, `duplicate`.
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
  is being reshaped, so #244 (キャンセル blanks the store) is fixed here, with
  one assertion. #243 (Enter on キャンセル adds the store) was fixed by PR #294;
  its assertion in `test_checkout_offline_once` must keep passing on the new
  form.
- **Queued payloads in the old shape** (`total_jpy`, `tax_jpy`, `price_jpy`,
  `new_store_title`) are translated before sending: `currency: 'jpy'`, `total`,
  one `taxes` row at rate 10 for `tax_jpy`, `price` per line, and
  `new_store_english_name` from the title by D9's split. So a purchase queued
  offline on the old version still records after the update. 「ボードに戻す」
  restores the new shape: currency, discounts, uncatalogued lines and taxes. The
  pending count opens to the queued receipts, each with its total.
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
  past receipt's ISBN line would take (D12), with no confirmation needed: an
  owned copy with no purchase line, else a buyable copy that is not `in cart`,
  else none, and the record step makes a new copy. An ISBN in no 体現形 is
  listed as "will become a bought add".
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
- **A title with no volume** whose normalized title (at least four characters)
  starts a 著作's title or 読み (SHIBUYA TSUTAYA prints manga titles with no
  volume): no proposal, and that 著作's copies of any volume with no purchase
  line, owned or buyable, are its candidates, listed as "no volume on the
  receipt: pick the copy". "A category only" is kept for a title no 著作
  matches (Task 10 review).
- **Quantity above 1** on a book line becomes that many lines, the price split
  evenly; a price that doesn't split evenly is listed. A discount on such a line
  is split the same way, each part taking its share (a remainder to the first
  parts, as for the price; a part whose share is 0 has no discount), so each
  line's net price is its share of the printed net (Claude, Task 11). A title
  line's later part whose only candidate an earlier part of the line took is
  listed as "taken by an earlier part of this line". Several lines of one ISBN
  are several copies (D12): the first takes the copy a past receipt's ISBN line
  would take, and each further line the next such copy, else a new copy, which
  is `duplicate` when the 体現形 has an owned copy by then, including one bought
  on a newer purchase (D12). The receipt is the confirmation, so no dialog; the
  review's Notes column says "quantity 2: two copies".
- **Listed disagreements**, with the reason: ISBN in no 体現形; copy in a status
  that says it was not bought (`queued`, `want`, …: it will become `purchased`);
  every candidate already has a purchase line; no title match or several; the
  copy's purchase date differs from the receipt's date; the receipt's lines
  don't add up to its printed total (D5's `derived_total` computed in Python);
  and, as a warning only, a 税込 price that isn't floor(本体価格 × 1.1) for the
  `addon`'s 本体価格.
- **Three notes, listed but not stops** (owner, 2026-12-18, after Gate 2; the
  further-copy note added at Task 10's review), so the owner sees what the
  record step will do: "owned copy bought on another purchase: a new `duplicate`
  copy will be made" for an ISBN line whose 体現形
  has an owned copy and no copy for the line to take (the owner's 2312 case); "a
  further copy of one ISBN: a new `duplicate` copy will be made" for a further
  line of an ISBN an earlier line of the receipt has taken a copy of, with none
  left to take (D12's several copies of one ISBN); and "copy in the cart left
  for the board" when the only candidate is in the cart. The Receipts sheet
  counts them apart from the lines that disagree. A swap of which copy is the
  `duplicate` is a Studio edit after recording.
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
    disagree. Yellow: **Record** (`yes` or blank), **Leave copies** (below) and
    Notes.
  - **Lines:** one row per line: receipt, line, code, printed title, price,
    discount, the proposal (copy id, title, 巻次, status), the reason it is
    listed, up to five candidates (`copy id: title 巻次 status`). Yellow:
    **Decision** (a fixed list: `accept`, `use copy`, `not a book`,
    `leave unmatched`), **copy id** (for `use copy`, including a 同人誌 copy),
    **kind** (for `not a book`), Notes. ISBN lines with nothing listed come with
    `accept` filled in; title and category lines come blank. A line the
    transcription marks as not a book comes with `not a book` and its kind. In
    the record run a blank Decision is `accept` on an ISBN line with nothing
    listed and on a line marked not a book; on any other line it stops the
    receipt (Claude, Task 11).
  - **A replaced purchase's copies the receipt doesn't take** would lose their
    purchase line when the receipt replaces it. The review counts a proposed
    copy as taken; the record run counts one only on a line whose decision is
    `accept` (a blank that defaults to it included), plus each copy a `use copy`
    names. The Receipts row lists the copies left off under "leaves its
    purchase", counts them as a disagreement, and keeps the list in a hidden
    column. The record run skips the receipt when the list, recomputed from the
    proposals, differs from the hidden one (as for a changed proposal), and,
    naming them, while any copy is left off and the owner has not put `yes`
    under **Leave copies** (yellow) on that row. A copy the owner's own override
    leaves off (a `use copy` on a replaced copy's line) is named in the skip,
    and that `yes` covers it too. The report names the copies left (controller
    rulings, Task 11 review).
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
`tax_free`, `total`, `shipping`, `duties`, `settled_amount`, `settled_currency`,
`purchase_line_prior_status`, `purchase_line_prior_kind`, `prior_kind`,
`no_copy_to_attach`, `isbn_not_in_database`, `purchase_line_work`,
`line_listing`, `line_work`, `line_discovery`, `on_list`, `not_on_list`,
`followed_series`, `collected_work`, `new_work`, `found_before_purchase`,
`not_found_before_purchase`, `is_followed`, `english_name`, `japanese_name`,
`time_zone`, `default_time_zone`, `fill_store_time_zone`, `check_purchase_line`,
`net_price`, `derived_total`, `amount_paid`, `local_purchased_at`,
`purchase_line_listing`, `purchase_line_discovery`, `purchase_line_why`,
`purchase_line_unresolved`, `purchase_summary`, `discount_program_savings`; for
origins (D22) `origin_source` and its values `airtable_load`, `discovery`,
`shop_add`, `checkout`, `reconciliation`, `manual`, `originated_at`,
`release_origin`, `item_origin`, `release_origin_airtable`,
`item_origin_airtable`, `source_table`, `airtable_record`,
`release_origin_harvest`, `release_origin_search`, `record_identifier`,
`release_origin_shop_add`, `item_origin_shop_add`, `check_origin`, `created_by`,
`created_via`, `discovery_began_at`, `work_recorded_at`. "Release" and "item"
are the English words the schema already uses for 体現形 and
個別資料 (`physical_release_details`, `physical_item_details`); a name like
`体現形_origin` would mix the two languages (ADR-008). `duties` is the amount
charged under a tariff (D5). A US receipt's terms don't map onto Japanese retail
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
line supertype is a pattern within this change's tables, not a policy. D22's
origin tables add no discriminator: their side tables are checked by the trigger
`check_origin`, ADR-006 rule 3's default, so §7 needs no new entry.

### D20. Open findings on the files this change touches (docs/workflow.md rule 6)

Swept again for the plan (2026-12-18), with
`gh issue list -R othiym23/manga-db --state open --search "<name> in:title,body"`
over every file the plan touches and its main functions (`record_purchase`,
`apply_add`, `dismiss_discovered`, `create_volume`, `is_followed`, `小売店`,
`購入`, `shop_add`, `seen_identifier`, the board's labels).

- **Fixed here:** #246 (`record_purchase`'s blank-name check misses U+3000; the
  new-store code is rewritten, D12); #245, its `record_purchase` COMMENT ON half
  (the comment is rewritten, D12; the design-doc half was `shopping-pwa`'s
  `design.md`, now archived unchanged in #300, so nothing is left to fix there);
  #244 (the new-store form is reshaped, D13); #14 (the purchases loader, D21).
  #243 is not in this list: PR #294 fixed it before this plan.
- **Left open, each because this change doesn't rewrite the code it names:**
  - #248 (a copy put back from a refused receipt forgets its earlier status) and
    #249 (a device store never bought at stays): the cart undo and the device
    store list don't change here.
  - #295 (flaky `test_cart_undo_restores_status`): the cart undo path in
    `cart.js`/`app.js` is not rewritten; the board tests here don't use it.
  - #114 (default EXECUTE on new functions; no allow-list check in the harness):
    every new function here revokes and grants explicitly, but the harness check
    is its own work.
  - #280 (an add can't say the status of its new copy): the separate change
    `add-status-and-pending-release`, which also edits `apply_add`; whichever
    merges second rebases its `apply_add` onto the other's.
  - #270 (triage: filter and act on every match): a triage feature;
    `dismiss_discovered` only gains the origin deletes.
  - #291 (a `/receipts/` page): the follow-up this design's Non-goals name.
  - #137 and #138 (`ledger.py`: empty or repeated natural keys, jsonb columns):
    `ledger._insert` gains the origin write only. The purchases step asserts its
    natural keys are distinct before calling `ledger.apply` (D21's offsets make
    them so), so #137's "silently takes the last" can't hide a collision there.
  - #149, #168, #124, #123, #131 (`volumes.py` planning and adoption): the step
    gains origin writes through `ledger`, not new planning.
  - #223 (`doujinshi.py` circle positions): untouched.
  - #154, #240, #271 (`ndl.py` paging, edition markers, ISBN lookup):
    `ndl.parse` only also reads `guid`.
  - #25 (Airtable store names that collide): the split (D9) keeps the twin rule;
    a split that makes two English names collide is reported as `MERGED`, as
    today.
  - #251 (a store's stock-lookup link): `store-layouts.toml` only renames its
    keys.
  - #111 (a README pattern that puts a secret in `env`'s argv): the new README
    steps reuse step 11's `LOAD_DSN` pattern, which #111 will change everywhere
    at once.
  - #228 (the tax column's Japanese name): `tax_jpy` is dropped, but the names
    stay English (D17); #228 now asks about `purchase_tax`.
  - #19, #20 (ADR-006 natural keys and discriminator tables), #110 (`backup.sh`
    retention), #272 (app icons), #263 (renaming the repo), #297 and #298
    (magazines in the shop app), #54 (Airtable data fixes), #293 (著作 origins),
    #229 (online orders): matched a name only, or are later work this change
    prepares for.

### D21. Loading the Airtable purchases (owner, 2026-12-18; fixes #14)

The Airtable 購入 table was never loaded: the loaders read only each volume's
`購入日 (from purchase)`. This change loads it (owner, 2026-12-18), so the
purchases the owner recorded in Airtable exist in the new shape, with their
copies attached. The fields below are read from `airtable_schema.json` in the
repository (refreshed 2026-12-04), not from the Airtable API.

**The source table** (`tblUYSZt2peIFw2Xa`): `name` (text; the owner types
`YYYY-MM-DD <English store name>`), `store order ID`, `date` (a date, no time),
`status` (`cart`, `placed`, `shipped`, `arrived`, `in luggage`, `brought home`,
`shelved`: the seven values of `purchase_status`, mapped one to one; owner,
2026-12-18), `販売店` (a link to one store), `shipping method` (eight choices,
the rows of `shipping_methods`), `shipping` (shipping and handling on a
mail-order purchase; owner, 2026-12-18), `fees` (not loaded, below), `total ¥`
(all yen, whole) and `total $` (dollars), `order page`, `notes`, and four links:
`volumes` (→ 紙単行本), `LN volumes` (→ 書籍), `issues` (→ 号) and `電子の巻`
(→ 電子単行本). `Created` (a created-time field) and `cover (from volumes)` (a
lookup) are not loaded.

**The mapping:**

| Airtable                    | 購入 or line                                                                                                                                                                            |
| --------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `販売店`                    | `小売店_id`, through the stores step's ledger rows. No store: the record is skipped and reported (`小売店_id` is NOT NULL)                                                              |
| `date`                      | `purchased_at`, below                                                                                                                                                                   |
| `store order ID`            | `store_transaction_id`                                                                                                                                                                  |
| `order page`, `notes`       | `order_url`, `notes`                                                                                                                                                                    |
| `status`, `shipping method` | `status` (one to one), `shipping_method` (a choice with no row in `shipping_methods` is reported and left empty)                                                                        |
| `total ¥` and `total $`     | `currency`, `total`, and the settled amount, below                                                                                                                                      |
| `shipping`                  | `shipping`, in yen (shipping and handling)                                                                                                                                              |
| `fees`                      | not loaded: reported when non-empty (below)                                                                                                                                             |
| (none)                      | `duties`: Airtable has no such field (D5)                                                                                                                                               |
| `volumes`, `LN volumes`     | one `purchase_line` per linked copy, with a `purchase_item`, a `purchase_line_work` row and no price (no prior fact, and no discovery fact unless the copy's 体現形 is discovery's, D7) |
| `issues`, `電子の巻`        | not loaded (no 個別資料 is loaded for them); the count per purchase is reported                                                                                                         |

- **`fees` is not loaded** (owner, 2026-12-18: "fees" meant packaging and
  assembly fees charged by US services such as Manga Republic; it is not
  populated in any Airtable purchase). The loader loads nothing from it and
  reports any purchase where it is non-empty, with the record id and the value.
  The owner believes there are none.
- **Currency** (D2): when only `total $` is set, `usd`; when only `total ¥` or
  `shipping` is set, `jpy`; when both totals are set, the store's country gives
  the receipt currency (`us` → `usd`, any other → `jpy`), the other total
  becomes the settled amount in its own currency (what the card was charged, as
  on the card statement: owner, 2026-12-18, for a yen purchase with `total $`),
  as D1 does for old rows; when neither is set, the store's country. Airtable's
  `shipping` is yen: on a `usd` receipt it is not loaded, and is appended to the
  notes and reported.
- **Lines, and prices as printed (Q1):** Airtable has no price per line, so each
  line's `price` is NULL and `total` is the printed total; `derived_total` is
  then NULL and `total_differs` is false (D11). Lines are numbered in 個別資料
  id order (deterministic). Each linked record gives its copy through the ledger
  (`target_keys` of the volumes step for `個別資料`); a link whose copy is not
  in the ledger is reported. A copy can be on only one purchase line (D3): when
  two Airtable purchases link one copy (a rebought volume, or two twin records
  merged into one copy), the earlier purchase (by `date`, then record id) keeps
  the line and the other is reported as `skipped`. The line has no prior fact
  (D6: not captured), so it has no listing fact, and no discovery fact unless
  discovery created its
  体現形 (D7): an Airtable-origin 体現形 has none, however late the purchase. It
  gets a `purchase_line_work` row, from `is_followed` on the copy's 著作 when
  the loader runs (D8): `followed_series` or `collected_work`. The loader never
  changes a copy's status, and creates no copy, so it writes no origin. It makes
  no `duplicate` either (owner, 2026-12-18, after Gate 2): a volume the owner
  recorded twice in Airtable is two copies, each linked as Airtable has it and
  each with the status it already has, so the duplicate rule (D12) applies to
  `record_purchase` and `apply_add` only.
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
  (`moved`, only in the run that first writes the purchase: `purchased_at` is
  sticky, so a later run's offset changes nothing; issue #304), links not loaded
  (`issues`, `電子の巻`), unmapped shipping methods, shipping in yen on a dollar
  receipt, any non-empty `fees`, and the name check.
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
  that matches no loaded purchase is recorded as before. The purchases step
  knows a replaced record by its 購入 having a `purchase_op` row (only
  `record_purchase` writes one) and writes nothing for it. It is still planned
  with the other records, so it keeps its minute in created order and the
  unreplaced purchases of that store and day keep theirs. It claims no copy,
  though: a copy later linked to the purchase it was really bought on goes
  there. Of its links, only those to copies on no purchase line are reported (a
  copy left off the receipt, or one linked in Airtable since; the report says to
  unlink it or link it to its real purchase); links to copies on the receipt's
  lines, or on another purchase, stay quiet, since the receipt's lines differ
  from Airtable's links by design. An edit in Airtable to a replaced record's
  fields (order id, notes, status, …) is neither written nor reported; that is
  raised at Gate 4 (Claude, Task 11; controller ruling at its review). When
  several records are repointed to one
  購入, `ledger.repoint` keeps one `load_target` row for it (C9).

### D22. Origin records for every 体現形 and 個別資料 (owner, 2026-12-18)

The owner: "Provenance is interesting to me, and there is value when refining
the design of the platform to being able to trace the existence of a volume in
the collection all the way back to its origin." Every 体現形 and 個別資料
created from now on records who or what created it, when, and the source record
it came from; existing rows get the same where the database can tell (below).

**Both levels** (Claude, Gate 2, as the ruling expected). Their creators differ:
`record_purchase` makes a second copy of an Airtable-loaded 体現形, `apply_add`
makes a copy of a 体現形 discovery found first, the loader adds a copy beside a
discovered one, and Studio can add either. A copy's origin therefore can't be
read off its 体現形's, nor the other way round. The purchase views (D7) read the
体現形's; a trace from a copy reads its own, then its 体現形's.

**Origin for 著作 is a future goal** (owner, 2026-12-18): a later change; see
issue #293. Nothing here records which add or run created a 著作.

**The sources** (enum `origin_source`):

| Source           | Creates                     | Who                                                                | The source record                                                                                                        |
| ---------------- | --------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| `airtable_load`  | 体現形, 個別資料            | the volumes and doujinshi loader steps                             | the Airtable table and record id(s): `*_origin_airtable`                                                                 |
| `discovery`      | 体現形, 個別資料 (together) | the discovery worker's `create_volume`, from the harvest or search | for the 体現形: the `ndl_run` and NDL record, in `release_origin_harvest` or `release_origin_search`; the copy shares it |
| `shop_add`       | 体現形 and/or 個別資料      | `apply_add`, settling a shop add                                   | the add: `release_origin_shop_add`, `item_origin_shop_add`                                                               |
| `checkout`       | 個別資料                    | `record_purchase` from the board                                   | the copy's purchase line, through its `purchase_item` row                                                                |
| `reconciliation` | 個別資料                    | `record_purchase` with `past_receipt` (the record step, D16)       | the same; the receipt is the 購入's `purchase_op` (op id `uuid5` of the receipt id)                                      |
| `manual`         | 体現形, 個別資料            | anything else: Studio, SQL by hand                                 | none                                                                                                                     |

- **Discovery is one source, with the lane in a side table** (Claude, Gate 2,
  refining the ruling's "discovery harvest" and "discovery search"): a source
  value must be true of every row that has it, and the backfill can tell that
  discovery created a row (below) but not which lane did. So `discovery` is the
  source, and the lane is a side table each, written by the worker from now on:
  a `release_origin_harvest` row (JPRO through NDL's OAI-PMH) or a
  `release_origin_search` row (the monthly NDL search). A backfilled discovery
  row has neither: its lane was not captured (ADR-006 §3).

**Tables** (all keyed by the row they describe, so no surrogate and no
natural-key exemption; every FK `ON DELETE RESTRICT`; audit columns and
`modified_at` triggers as every table):

- **`release_origin`**: `体現形_id integer PRIMARY KEY REFERENCES 体現形`,
  `source origin_source NOT NULL` (CHECK not `checkout` or `reconciliation`:
  `record_purchase` never creates a 体現形),
  `originated_at timestamptz NOT NULL`, `created_by text NOT NULL`,
  `created_via text NOT NULL` (below).
  `FD: 体現形_id -> source, originated_at, created_by, created_via`.
- **`item_origin`**: `個別資料_id integer PRIMARY KEY REFERENCES 個別資料`,
  `source origin_source NOT NULL`, `originated_at timestamptz NOT NULL`,
  `created_by text NOT NULL`, `created_via text NOT NULL`.
  `FD: 個別資料_id -> source, originated_at, created_by, created_via`.
- **`release_origin_airtable`**, **`item_origin_airtable`**: the row's id → its
  origin, `source_table text NOT NULL` (not blank: `紙単行本`, `書籍`, `同人誌`,
  …), `airtable_record text NOT NULL` (CHECK `^rec[A-Za-z0-9]{14}$`, as
  `ingest.load_source`); primary key (row id, `source_table`,
  `airtable_record`). Several rows for one origin only when twin records were
  loaded into one row before this change (the backfill writes every ledger
  record that points at it); a load from now on writes the one record that
  created the row. All-key tables: no `FD:` line.
- **`release_origin_harvest`**:
  `体現形_id integer PRIMARY KEY REFERENCES release_origin`,
  `ndl_run_id integer NOT NULL REFERENCES ndl_run`, `record_identifier text`
  (not blank when given, G2): the OAI header's identifier, such as
  `oai:ndlsearch.ndl.go.jp:R100000137-I9784049525755` (the recorded live reply
  in `tests/discover/fixtures/oai-jpro-book-page.xml`).
  `FD: 体現形_id -> ndl_run_id, record_identifier`.
- **`release_origin_search`**:
  `体現形_id integer PRIMARY KEY REFERENCES release_origin`,
  `ndl_run_id integer NOT NULL REFERENCES ndl_run`,
  `discovery_source_id integer NOT NULL REFERENCES discovery_source` (the
  `ndl_search` source searched), `record_identifier text` (not blank when given,
  G2): the OpenSearch item's `guid`, such as
  `https://ndlsearch.ndl.go.jp/books/R100000002-I034383003` (recorded live reply
  `tests/discover/fixtures/ndl-isbn-wanted.xml`).
  `FD: 体現形_id -> ndl_run_id, discovery_source_id, record_identifier`.
- **`release_origin_shop_add`**:
  `体現形_id integer PRIMARY KEY REFERENCES release_origin`,
  `shop_add_id integer NOT NULL UNIQUE REFERENCES shop_add_added` (an add
  creates at most one 体現形, and only an added add creates one).
  `FD: 体現形_id -> shop_add_id`.
- **`item_origin_shop_add`**:
  `個別資料_id integer PRIMARY KEY REFERENCES item_origin`,
  `shop_add_id integer NOT NULL UNIQUE`, and
  `FOREIGN KEY (shop_add_id, 個別資料_id) REFERENCES shop_add_added (shop_add_id, 個別資料_id)`,
  for which `shop_add_added` gains `UNIQUE (shop_add_id, 個別資料_id)` (a
  superkey; its key is `shop_add_id`) and gives up its `UNIQUE (個別資料_id)`,
  which would refuse the second add onto one copy (pre-flight C10). The FK says
  the creating add was added onto this copy. The add is stored, not read off
  `shop_add_added`, because `shop_add_added` also records adds that matched an
  existing copy, and two adds can be added onto one copy: a non-bought add
  creates a `want` copy, and a later bought add of that ISBN takes it (D12).
  `FD: 個別資料_id -> shop_add_id`.
- **No side table for a discovered copy** (Claude, Gate 2): `create_volume`
  creates a copy only with its 体現形, so the run and NDL record of a copy with
  origin `discovery` are its 体現形's; storing them twice would repeat a fact.
  `check_origin` requires such a copy's 体現形 to have origin `discovery`.
- **No side table for `checkout` or `reconciliation`** (Claude, Gate 2): a copy
  has at most one purchase line, ever (`purchase_item` UNIQUE `個別資料_id`,
  D3), and `record_purchase` writes it in the transaction that creates the copy,
  so the line that created the copy is its `purchase_item` row. `check_origin`
  requires one.

**Who wrote the row** (owner, 2026-12-18, so that a `manual` written by mistake
can be told from one typed by hand; Risks 1). Both origin tables carry:

- `created_by`, default
  `COALESCE(NULLIF(current_setting('role'), 'none'), session_user)`: the role
  the statement ran as. PostgREST sets the role per request, so `session_user`
  alone would read `authenticator` for every board call; the `role` setting is
  `authenticated` there, `discovery_worker` for the worker, and `postgres` for
  Studio, the loaders and scripts. `check_origin` is SECURITY DEFINER, which
  changes `current_user` and not these two, so its `manual` fills carry the
  caller's role. The backfill writes `migration`. (A hypothesis about how the
  setting reads under PostgREST until a pgTAP test shows it.)
- `created_via`, default `current_setting('application_name')`: the connection's
  application name (`psql`, Studio's, a script's own), which tells Studio from a
  one-off script running as the same role. The client sets it, so it is a label
  and not a security fact. The backfill writes `migration` (Claude, Gate 2: the
  owner asked for the role; this second column costs one `text` and is the only
  handle on bulk scripts, Risks 3).

**`originated_at`** is when the source created the row in this database: every
writer sets it to `now()` in the creating transaction, which equals the row's
`created_at`; the backfill copies the row's `created_at`. It is a column, not a
read of `created_at` (Claude, Gate 2): the discovery fact (D7) compares it with
a purchase's time, and an audit column is bookkeeping that a restore or a
hand-fix in Studio may change without meaning to change a fact. The cost is one
value stored twice across two tables; reading `created_at` instead is listed
under "Calls for the owner".

**One origin per row, enforced:** the primary keys give at most one; the
deferred constraint trigger **`check_origin`** (SECURITY DEFINER, so the
worker's narrow grants don't matter; AFTER INSERT on 体現形 and 個別資料, AFTER
INSERT OR UPDATE on `release_origin` and `item_origin`, and AFTER INSERT, UPDATE
OR DELETE on the side tables) gives exactly one for every row inserted from now
on, and checks the side rows. A deleted side row's parent is checked, and a side
row moved to another parent is checked under both (issue #302). At commit, for
each row touched:

- a 体現形 or 個別資料 inserted in the transaction with no origin row gets one,
  `manual`, at its `created_at` (owner, 2026-12-18: keep this, and list the
  problems it can cause, which Risks does. Why not refuse the commit: it would
  make every hand-made row in Studio need a hand-made origin row. Every writer
  in the platform writes its own, a pgTAP test per writer pins its source and
  `created_by`, and the `created_by` column and a deploy check find a `manual`
  written by a writer's role);
- an `airtable_load` origin has at least one Airtable side row, and a `shop_add`
  origin exactly one shop-add side row; no side row is under another source; a
  `discovery` 体現形 has at most one of the harvest and search rows;
- a `discovery` copy's 体現形 has origin `discovery`; a `checkout` or
  `reconciliation` copy has a `purchase_item` row.

It fails with 23514 naming the row. Rows that existed before the migration are
not touched by it, so a row the backfill could not attribute stays without an
origin. Origin rows are written once and never updated by any writer; Studio can
correct one, and no trigger forbids it.

**Writers, each in the transaction that creates the row:**

- **The discovery worker** (`scripts/discover/`; the worker is rebuilt):
  - `ndl.Candidate` gains `record_id: str | None`; `oai._record` reads the OAI
    header's `identifier`, and `ndl.parse` the OpenSearch item's `guid`. Both
    shapes are in the recorded live fixtures (2026-12-13 and 2026-12-14), so no
    new NDL request is needed to build or test this.
  - `harvest.handle` gains the lane: the harvest passes `harvest`, and
    `search.check_sources` passes `search` and the source's id. The run id is
    the worker's `NdlRun.id`, which `client.gate.run.ensure()` creates (it is
    `None` until then, so the earlier "exists before the first request" was
    wrong, pre-flight C2); `runner.run` calls `ensure()` and passes it down.
  - `create.create_volume` takes the origin and, after the copy, inserts
    `release_origin` (`discovery`, `now()`), the harvest or search row, and
    `item_origin` (`discovery`, `now()`), before its commit. A record with no
    identifier (none seen) gets the lane row with a NULL `record_identifier`,
    and a report line: the discovery delta governs this decision, and every
    discovery origin records its run and lane (pre-flight G2).
  - Grants: `discovery_worker` gets INSERT on `release_origin`, `item_origin`,
    `release_origin_harvest` and `release_origin_search`, and nothing else new.
  - Tests: the harvest and the search each create a volume and read its three
    origin rows; a refused creation (the review path) leaves none.
- **`apply_add`** (SQL; no change to `adds.py`): D12.
- **`record_purchase`** (SQL): D12.
- **The loaders** (`scripts/load/volumes.py`, `doujinshi.py`): for each 体現形
  or 個別資料 a step inserts (not one it updates, and not a discovered one it
  adopts, which keeps `discovery`), `airtable_load` and one Airtable side row
  with the step's source table and the record id, through the same `ledger`
  write. The purchases step (D21) creates no rows of either table.
- **`dismiss_discovered`**: deletes the copy's `item_origin`, and when it
  deletes the 体現形, its lane row and `release_origin`, first (every FK is
  RESTRICT). The dismissed ISBN stays in `seen_identifier`, as today. The
  function runs as its caller (the triage page), so that role needs DELETE on
  those tables, or the function becomes SECURITY DEFINER; the plan picks
  whichever matches its grants on 個別資料 and 体現形 today.

**The backfill** (in the migration, first, before D1 reshapes the lines; no
euterpe query was made to design it). Each step takes only rows no earlier step
took, and relies on writers that insert related rows in one transaction, whose
`created_at` and `first_seen_at` all equal that transaction's `now()`:

1. **`shop_add`:** a 体現形 holding the copy of a `shop_add_added` row whose
   `created_at` equals the 体現形's `created_at`, and a copy whose
   `shop_add_added` row has the copy's `created_at` (`apply_add` creates them
   and that row together); the side rows name that add.
2. **`checkout`** (copies only): a copy whose `purchase_item.created_at` equals
   its own `created_at` (`record_purchase` created it). Step 1 runs first
   because `apply_add` also writes `purchase_item` in its transaction.
3. **`discovery`:** a 体現形 whose ISBN is in `seen_identifier` (`ndl_search`)
   with `first_seen_at` equal to the 体現形's `created_at` (`create_volume`
   records it in the same transaction; `apply_add` does too, which is why step 1
   runs first; the loaders never write `seen_identifier`), and a copy of such
   a 体現形 with the same `created_at`. No lane row: the run and the NDL record
   were never kept. Runs before the loaders' step because a discovered row the
   loader adopted is in the ledger too.
4. **`airtable_load`:** a row named by `ingest.load_source` (`target_table`
   `体現形` or `個別資料`, `target_key` `{"id": n}`), with a side row for each
   record that names it.
5. **Anything else gets no origin**, not `manual`: nothing says it was made by
   hand. Expected (estimated from the code; euterpe not queried): rows the owner
   added in Studio since the load; discovered 体現形 whose ISBN was edited
   afterwards (the step 3 match is lost; their copies too); and a loaded row
   whose ledger rows moved to another target ("A record's rows follow it when
   its target changes"). Of about 3,000 copies and their 体現形, that should be
   zero to a few dozen; the deploy's read-only check counts and lists them
   (Migration plan step 3), and the owner may give them `manual` or a true
   origin in Studio.

The migration's own test applies the migrations before this one, writes one row
by each old path (a discovered volume, a processed add, a board purchase with an
ISBN line that made a copy, a ledger-loaded row, a discovered row then adopted
in the ledger, and a hand-made row), applies this migration, and reads each
row's origin.

**The discovery fact** (D7) reads `release_origin` for the line's copy's
体現形: `discovery` before the purchase's time is `found_before_purchase`;
`discovery` at or after it is `not_found_before_purchase`; any other source, or
none, gives no row from the origin (the other route to a row is the prior kind
against `discovery_began_at()`, D7).

**For the plan** (tasks it carries; owner, 2026-12-18):

- `deploy/README.md`, "Restore a backup": a note that the dump is custom-format
  (`pg_dump -Fc`) and `restore.sh` runs `pg_restore --single-transaction`, which
  must stay, and that a data-only restore must use `--disable-triggers` (Risks
  5); and the repair recipe (Risks 4).
- `test_restore_drill`: after the restore, the origin row counts per source
  equal the dump's, and no `manual` row exists that the dump lacked.
- `scripts/` read-only check for the deploy and for periodic use (Risks 1, 7,
  9).
- A pgTAP test per writer (discovery worker, `apply_add`, `record_purchase`,
  each loader step) for its origin's source and `created_by`.

**Rejected:** origin columns on 体現形 and 個別資料 (a nullable source record
per source, NULLs for every other source; ADR-006 §3); one origin table with an
exclusive FK to either level (the exactly-one-FK pattern ADR-006 §4 wants gone);
an origin "event" table with a surrogate key shared by the rows one event
created (no natural key for a hand-made event, so an exemption); composite-FK
discriminators from the side tables to `(row id, source)` (ADR-006 rule 3 wants
triggers unless the owner approves an exception, and a trigger already runs at
commit); deriving the lane from the report CSVs on euterpe (they give the lane,
not the run or the NDL record, and live outside the database); recording origin
for 著作, 表現形 and 巻 (Non-goals; 著作 is #293); `check_origin` skipping when
`session_replication_role = 'replica'` as the restore mitigation (it helps only
if the restore sets that role, one more thing to forget, where `restore.sh`
already runs single-transaction).

### D23. The tax prefilled from the total, and the rate calculated (owner, 2026-12-20)

The owner, at the smoke test: "I have no idea what the tax rate is, and the app
should be able to prefill the tax paid and calculate the tax rate by subtracting
the subtotal (minus discounts applied) from the receipt total. In any case, not
entering a tax rate shouldn't block checkout." US receipts (Kinokuniya SF) print
TAX and TOTAL, never the rate. The owner approved recording a calculated rate
with a flag that says it was calculated, not printed. The worked example: lines
$11.99 − $1.20 and $8.99 − $0.90, a net of $18.88; tax $1.63; total $20.51; 1.63
/ 18.88 = 8.633%, where San Francisco's rate is 8.625%. A rate read back from
rounded cents is near the real one, not it, which is why it is flagged.

- **The tax, prefilled** (`taxFromTotal` in `receipt.js`): when the prices
  exclude tax, a receipt total is entered, every line has a price, and the owner
  has not typed in the tax field, the board fills it with the total less the
  lines' net (prices less discounts), in integer minor units (whole yen, cents).
  A result of zero or less prefills nothing, and clears an earlier prefill. The
  owner's own typing in the field (`data-touch`) wins until the board is reset.
- **Prices that include tax: no prefill** (Claude's call). There the total is
  the net, so total − net is 0; the tax inside it (内税) is a figure the receipt
  prints, and working it out would need the rate (the unknown) and the store's
  rounding (per receipt or per line, floor or round), which differ between
  stores. Yen receipts print the tax, so the owner copies it.
- **The rate, calculated** (`rateFromTax`): when a tax is known and every line
  has a price, the rate field is filled with tax ÷ base × 100, rounded half up
  to 3 places, where the base is the net when the prices exclude tax and the net
  less the tax when they include it. It is filled when the field is blank and
  untouched after the store's defaults (dollars at a store with no remembered
  rate), when the owner empties it (on leaving the field, so typing is never
  overwritten mid-keystroke), or when it already holds a calculated rate (so it
  follows the tax and the lines). Beside the field, 「計算値」
  (English "calculated") shows that it wasn't typed. No rate is calculated from
  a base of zero or less, or one of 100% or more (`purchase_tax.rate` is under
  100).
- **A typed rate is the owner's:** typing in the field clears the mark, and the
  purchase sends `rate_calculated: false`. The calculated rate goes as
  `{"rate", "tax", "rate_calculated": true}`.
- **A rate that can't be calculated never blocks** (Claude's call, the brief's
  first option). A tax with a blank rate and nothing to calculate it from (a
  line with no price, say) no longer marks the rate invalid. The board records
  no `purchase_tax` row, keeps the receipt total, and says so beside the rate:
  「税率なし：税額は記録しません」 (English "No rate: the tax isn't recorded").
  明細の合計 then treats the tax as unentered. Why not otherwise: a rate of 0 or
  the yen default of 10 would record a false fact, and a nullable rate would
  break `purchase_tax`'s key `(購入_id, rate)`. The owner can still add the tax
  in Studio, or type a rate.
- **Schema** (migration `20261221000300_tax_rate_calculated.sql`):
  `purchase_tax.rate_calculated boolean NOT NULL DEFAULT false`, commented with
  this section. `record_purchase` reads an optional `rate_calculated` in each
  `taxes` element, false when absent, so a purchase queued by the earlier app
  records as before. It depends on the row's key, so no `FD:` line. No view
  lists tax rows (`purchase_summary` and `derived_total` read the sum through
  `tax(購入)`), so no view changes.
- **Device memory** (D13): only a typed rate is remembered for a store.
  `rememberBoard` skips a tax row with `rate_calculated`, so a calculated rate
  never becomes the next receipt's default.
- **A refused purchase put back** keeps its tax and rate; a calculated rate
  comes back marked, and is recalculated from the board as it is drawn. A tax
  sent with no rate (so not in the payload) is kept in the queued entry's `meta`
  as `unrecorded_tax` and comes back with its rate blank (Claude, after review):
  the payload's total can't give it back when the prices include tax, and the
  payload goes to `record_purchase` as it is, so it can't carry a key the
  function doesn't take.

### D24. A purchase made at home is recorded brought home (owner, 2026-12-20)

The owner, after recording a Kinokuniya SF receipt of 2026-12-18 on the board:
"the board should offer brought home, because that order is, in fact, at home".
The board recorded every purchase `in luggage`, which is right only on a trip.

- **The control:** a checkbox 「持ち帰り済み」 (English "Already home"),
  `name="brought_home"`, beside 「価格は税抜」 and 「免税」. Ticked, the
  purchase is recorded `brought home`; unticked, `in luggage`.
- **Its default** (Claude's call, the brief's suggestion): ticked in dollars and
  unticked in yen, following the board's currency like the other currency-driven
  defaults (D13): the owner shops in dollars at home and in yen on a trip. A
  choice made by hand wins until the board is reset (`data-touch`, as for the
  rate and 「価格は税抜」), and a refused purchase put back restores its choice;
  one queued by the earlier app, which has none, comes back unticked, as the
  server would record it (`in luggage`).
- **Not `past_receipt`.** That argument also lets lines attach to owned copies,
  prefers an owned copy for an ISBN line, and gives new copies the origin
  `reconciliation` (D12, D16, D22): all wrong for a purchase at the till.
  `record_purchase` instead takes `brought_home boolean DEFAULT NULL`: true
  records the 購入 `brought home`, false `in luggage`, and NULL keeps the
  earlier rule (brought home only for a past receipt), so a call queued by the
  earlier app, or `scripts/receipts/record.py`, records as it did. It sets only
  the 購入's status; a copy the call makes still has origin `checkout`.
- The signature changes, so the migration drops and creates the function, with
  its grants (EXECUTE for `authenticated` only) and comment.
- Purchase 151 on euterpe, recorded `in luggage` from home, is left for the
  owner to decide.

### D25. A confirmation after 「購入を記録」 (owner, 2026-12-20)

The owner: "I recorded the purchase, but I got no visual confirmation that it
had been recorded, aside from the form resetting."

- **Where:** `#board-recorded`, a line under 「購入を記録」 with `role="status"`
  and `aria-live="polite"`. Like `#pull`, its text is written only when it
  changes, so a screen reader announces each state once.
- **Queued:** as soon as the purchase is in the write queue (offline, or before
  the sync answers): 「送信待ちに入れました」 (English "Queued to send").
- **Recorded:** when a sync pass ends with the purchase gone from the queue and
  not among the refused writes: `記録しました：{store} {M/D HH:mm} · {total}`
  (English `Recorded: {store} {M/D HH:mm} · {total}`). The store is as the menu
  shows it; the time is on the store's clock, as typed; the total is the receipt
  total when one was typed, else 明細の合計 when every line has a price (and the
  tax is entered when the prices exclude it), else left out with its "·".
- **Later acceptance** (kept simple): the page remembers the purchases it showed
  as queued, in memory. After any sync pass, one accepted shows the recorded
  line if the 会計 board is open; one refused is dropped, and the attention list
  handles it as before. A reload forgets them.
- **It goes away:** hidden 6 seconds after it was last written. It appears with
  a short fade, none under `prefers-reduced-motion: reduce`.

### D26. 「＋ スキャンして追加」 on a listed ISBN puts its copy on the board (owner, 2026-12-20)

The owner, at the smoke test: "when I scan an item using the "+ Scan to add"
button, it only brings in the ISBN for the item, which makes it difficult to go
back later and add prices", of a light novel on the want list. The board made an
ISBN-only line for every scan, matched to a list copy only when the purchase was
recorded.

- **What it does now:** when the snapshot's `shop_copy` holds a copy of the ISBN
  that is `research`, `queued`, `want` or `out of print`, the scan puts that
  copy in the cart, as
  「カゴに入れる」 on the scan view's card does (`toggleCart`: a compare-and-set
  from the status shown, through the write queue, offline too). The board then
  lists it as a copy line, with its title. Otherwise the scan makes an ISBN-only
  line, as before.
- **Which copy, of several** (Claude's call): the first in the scan view's card
  order (`listedCopies`: copy id order) with one of those statuses. That is the
  first card's 「カゴに入れる」; the scan view leaves the choice to the owner,
  and the board takes the first, since nothing else tells the copies apart at
  the till.
- **Only a copy `shop_copy` lists** (research, queued, want, out of print) is
  taken, by an allow-list (`CARTABLE`), not by leaving out `in cart`. A copy
  just bought stays in the device's `shop_copy` as `purchased` until the next
  refresh (offline, until the network returns); carting it again would let the
  status write move a bought copy back to `in cart` on the server and the second
  purchase be refused (review C1). Such a scan makes an ISBN-only line instead.
  `proxy request` and `ordered` copies are not in `shop_copy`, so never taken.
- **Not a pending copy.** A `pending` copy is on no list (`shop_copy` leaves it
  out), so its ISBN stays an ISBN-only line, labelled シリーズ新刊 (D27);
  `record_purchase` still takes the pending copy for it, as `is_buyable` says.
- **A further copy** asks first as before (`confirmCount` counts the copy now
  `in cart`); once confirmed, the next listed copy not in the cart is taken, and
  when none is left, an ISBN-only line, marked 複本.
- `scan.js` exports `boardCopy(isbn)`, built on `listedCopies`, so the scan view
  and the board read one lookup.
- **Left as they are** (review, 2026-12-20): a scan result left open on the scan
  view isn't redrawn after a scan onto the board, so its card shows the old
  status until next drawn (M4; a tap on it settles harmlessly); and `isbnFacts`
  reads `isbn_holding` on every list draw, even with no ISBN-only line (M5).

### D27. An ISBN-only line shows what's known (owner, 2026-12-20)

The owner: "there's no indication of whether it's on a list, or new, or
whatever". An ISBN-only line showed its ISBN and nothing else.

- **Title:** the catalogue title and 巻次 when the snapshot's `isbn_holding` has
  the ISBN (`titleOf`, as the scan view's result shows it); else the title line
  is hidden.
- **Cover:** Amazon's cover by ISBN-10, through `adds.js`'s `coverNode`
  (shop-adds-polish D13), now exported: online only, never stored, the host's 1
  × 1 placeholder or a failed load hidden, in a fixed box so a missing cover
  moves nothing. #283 will move the helper to `cover.js`; this change doesn't.
  The line's body takes the whole row, so the title isn't squeezed beside the
  price fields on a phone.
- **Label** (`.kind`): from the scan view's own `classify` over the snapshot's
  `isbn_holding` statuses (`isbnFacts` in `scan.js`), with no new
  classification:
  - listed with status `pending` (the discovery worker's new volume of a
    followed series; spec ingestion/discovery, "New volumes enter as
    pending"): 「シリーズ新刊」 ("New in series");
  - owned: no label, since the line's 「複本」 mark already says it (D13), and
    one word twice would be noise;
  - untracked, waiting to be added, or known with no copy: 「新規」 ("New");
  - listed with any other status: no label. With D26 that is only a further copy
    of a listed volume, which the 複本 mark already flags.
- **Offline:** all from the snapshot, so the line reads the same offline; only
  the cover needs the network. Each redraw rewrites the title and label in
  place, so a refreshed snapshot shows on lines already drawn.

### D28. 「会計をクリア」 (owner, 2026-12-20)

The owner: "there should also be a button to clear the current checkout (with
confirmation before clearing)".

- **The button:** 「会計をクリア」 (English "Clear checkout"), `#clear-board`,
  beside 「購入を記録」. It asks with `window.confirm`, the app's existing
  pattern for the board (`confirmAnotherCopy`, `confirmCartOwned`,
  `confirmReplaceBoard`): 「入力中の会計をクリアしますか？カゴの本は元の状態に戻ります。」
  (English "Clear this checkout? Copies in the cart go back to their earlier
  status."). Cancel changes nothing.
- **What it clears:** every line. A copy line leaves as with 「カゴから外す」:
  the copy goes back to the status it had before the cart, through the write
  queue; ISBN-only and uncatalogued lines leave the device's `cart` store. Then
  the board resets as after a recording (`resetBoard`): the totals, tax, rate
  and its marks, 「価格は税抜」, 「免税」, 「持ち帰り済み」, the discount
  percentage, the time (back to now) and the currency follow the store's
  defaults again, and the confirmation line is hidden.
- **What it keeps:** the chosen store and plan, each as it was chosen (a
  hand-chosen one stays the owner's choice).
- **Not locked against 「購入を記録」** (review M2, left): a tap on
  「購入を記録」 within the same few tens of milliseconds as a confirmed clear
  can race it; a refused status write then goes to the attention list.
- **A line that fails** to clear (a quota error, say) stops the clear, and the
  board is redrawn with what is left (review M3).
- **An uncatalogued line has no 複本 mark** (fixed 2026-12-20, after the owner
  saw
  `null is not an object (evaluating 'li.querySelector(".mark") .hidden = …')`
  on the phone): `markDuplicates` read the mark of every line, but an
  uncatalogued line's body, and the mark in it, is removed when drawn. Each draw
  with such a line threw there, so the ISBN-only lines' title and label (D27),
  the store menu and the rest of the draw never ran: an ISBN-only line showed
  its cover but no 新規, and a scan with such a line on the board never returned
  to the board. It now skips uncatalogued lines.
- **What reaches the server** (Claude's reading of "nothing is sent"): no
  purchase and no deletion. The copies' way back out of the cart is the only
  write, the same one 「カゴから外す」 queues; without it they would stay
  `in cart` and come straight back onto the board.

### D29. Board lines in the order put on the board (owner, 2026-12-20)

The owner, at the smoke test: "items seem to be sorted in no particular order in
the receipt. my expectation is that each newly-added item is added to below the
previously-added item, so I can compare the checkout view to the receipt for
reconciliation". The board drew the copies `in cart` first, in the
used-bookstore preset's shelf order, then the 同人誌 copies, then the ISBN-only
lines, then the uncatalogued lines, only the last two in the order added. Since
D26 a scan of a listed ISBN carts its copy, so scans landed in shelf order.

- **One order:** every line, of every kind, in the order it was put on the
  board, oldest at the top. `renderBoard` sorts all lines by their time, stably,
  so lines of one time keep the order they are given in.
- **Where a copy's time is kept** (Claude's call): in the `cart` store, under
  `copy:<id>` (the copy's board line key) as `{key, copy, added_at}`, beside the
  earlier status, which stays under the copy's id as a plain value, so
  `get("cart", id)` reads as before. Not in prefs: the `cart` store is in the
  write queue's transaction (`enqueue`), so `toggleCart` writes the time with
  the status write and the earlier status, and removes it with them; and the
  refusal of a cart write (`toAttention`) and `recordPurchase` already delete
  from it in their own transactions. ISBN-only and uncatalogued lines already
  carry `added_at`. `boardEntries` skips the time records, which have neither an
  `isbn` nor `other`.
- **Removed** with the copy: 「カゴから外す」 and 「会計をクリア」 (both through
  `toggleCart`), a refused cart write, and a recorded purchase.
- **A copy with no time** (carted on another device, in Studio, or before this
  change) goes first, in today's order: books in shelf order, then 同人誌 in
  market order (decided before the change).
- **「ボードに戻す」:** the refused receipt's lines come back in its line order,
  after any lines on the board. `placeBoardLines` gives each a time from now, a
  millisecond apart, in payload order, after `backToBoard` has put them on: a
  copy carted again, one put back to `in cart` by `restoreLocalCart`, and one
  still in the cart all get one.
- **The purchase's line numbers** were already the board's order: `readAll`
  reads the lines from the drawn list, and `record_purchase` numbers them by
  array position (D12). Drawing in the new order is enough.
- **Typed fields and focus** are kept as before: the redraw leaves the lines in
  place when the sorted keys match those drawn.
- **Left as it is:** a copy taken out of the cart on another device leaves its
  time record here until carted and uncarted on this device; carted again
  elsewhere, it would be placed by the stale time. It is one small record, and
  nothing reads it while the copy is not `in cart`.
- **Also left** (review M2, M3): a refused purchase that is dismissed, not put
  back, has lost its copies' times at recording, so once a refresh shows them
  `in cart` again they come back first, as untimed lines. A second
  「ボードに戻す」 of a receipt kept in the attention list (some line couldn't
  go back) times its lines afresh, so they move below lines added since, in
  their receipt order still.

### D30. One layout for every board line (owner, 2026-12-20)

The owner, with an iPhone screenshot: "inconsistent layout between line items",
and of an uncatalogued line: "awkward input (also unclear of what it's for)". A
copy line put its title and ISBN in a narrow column beside 価格 and 割引, so the
ISBN broke mid-number; an ISBN-only line (D27) had its body across the row; an
uncatalogued line squeezed its four fields, uncaptioned, beside the prices, the
code field over 「価格」 and the quantity out of sight. 「＋ その他の明細」 was
taller than 「＋ スキャンして追加」 beside it.

- **One layout** (`shop.css`), for copy, 同人誌, ISBN-only and uncatalogued
  lines alike: the body across the row (cover box at the right, then title, ISBN
  and any label, or an uncatalogued line's fields); 価格 and 割引 side by side
  on the row below, in two equal columns, so every line's price has one left
  edge; then 「カゴから外す」. An ISBN never breaks (`white-space: nowrap`).
- **A copy line with an ISBN** gets Amazon's cover through `coverNode`, as an
  ISBN-only line does (two lines in `copyLine`). A 同人誌 copy has no ISBN, so
  no box.
- **An uncatalogued line's fields** each sit under a visible caption, as
  価格/割引 do, from the existing keys: 種類 (`kind`) and 数量 (`quantity`,
  about four characters wide) side by side, then 品名 (`itemLabel`; English
  "Item", was "Label") and コード（任意） (`code`) each across the row. The
  code's placeholder is a hint, 「JAN・雑誌コード」 ("JAN or magazine code", new
  key `codeHint`). The captions are the fields' `<label>`s, so the duplicate
  `aria-label`s and placeholders are dropped.
- **The add buttons:** the vertical margin was on 「＋ スキャンして追加」, and
  the flex row stretched 「＋ その他の明細」 beside it to the margin's height;
  the margin is now the row's (`.board-add`).
- **The currency menu** (owner, 2026-12-20: "I'd prefer `$ USD` and `¥ JPY` in
  both languages"): 「¥ JPY」 and 「$ USD」 in Japanese and English alike,
  replacing ¥ 円 / $ ドル and ¥ yen / $ dollars.
- **Not in the spec:** the requirement says what a line shows, not where; the
  layout is design only.
- **Test:** `_assert_one_line_layout` in `test_checkout_same_isbn_twice`, at 320
  and 390 px: one left edge for every price, no ISBN on two rows, the add
  buttons one height, and an uncatalogued line's fields inside the line, clear
  of each other and of the prices, each with a visible caption.

## Sizing

By the real work:

| Part                                                                                                                                                            | Estimate      |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------- |
| Migration (D1–D12), pgTAP tests incl. the data carry-over, harness exemptions, `manga.sql`                                                                      | 1 day         |
| Store-name readers: loader, seed and TOML, ledger rewrite, test updates                                                                                         | 0.25 day      |
| Board (D13), with stack tests                                                                                                                                   | 0.75 day      |
| Reconciliation (D14–D16), with fixtures from the seven receipts; converting the TSVs                                                                            | 0.75 day      |
| Airtable purchases loader (D21), with the schema re-export and the replace step                                                                                 | 0.5 day       |
| Origin records (D22): tables, `check_origin`, the backfill and its migration test, the writes in `apply_add`, `record_purchase` and `dismiss_discovered`, pgTAP | 0.5 day       |
| Discovery worker (D22): record ids from both parsers, the lane and run passed down, `create_volume`'s origin rows, tests                                        | 0.25 day      |
| Loaders' origin writes (D22): volumes and doujinshi steps, insert versus adopt, tests                                                                           | 0.25 day      |
| **Total**                                                                                                                                                       | **4.25 days** |

The ruling's other changes cost nothing to speak of: one work table is simpler
than four, and `duties` is one column and one term in `derived_total`. The
reconciliation is the part to move after the trip if time runs short: the board
and the schema are what the dollar smoke test and trip purchases need. Origins
can't be split off the schema without losing the discovery fact (D7).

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
- [The older receipt's copy is the `duplicate`, when it is reconciled after a
  newer purchase] → by design (D12): the later-recorded copy is the duplicate,
  and a swap is two status edits in Studio; the reconciliation lists the case
  before recording (D15).
- [A stale snapshot marks a board line 複本 wrongly, or misses it] → the mark is
  a hint; the status is decided in the database when the purchase is recorded
  (D12, D13).
- [A bought copy of an owned volume that is also a real first copy, such as a
  copy bought for a friend] → it is a `duplicate` until the owner changes it, as
  for several copies in one purchase.
- [Lines recorded before this change, and loaded lines, have no listing or
  discovery fact] → only trip purchases made before the deploy and Airtable
  purchases; their copies' statuses before purchase are gone, and the views
  leave them out rather than say anything.
- [A copy line's work fact is as of the day it was recorded, not the day of the
  purchase] → `連載状況` has no history; a receipt entered late is read at entry
  (D8). The fact is kept and dated (owner, 2026-12-18): `work_recorded_at` in
  `purchase_line_why` is `purchase_line_work.created_at`, which for a past
  receipt is the reconciliation date.
- [The old worker runs after the migration and before its rebuild: its
  discovered volumes commit with no origin, and `check_origin` makes them
  `manual`] → migrate and rebuild the worker in one sitting, away from its daily
  run at 03:30 JST (Migration plan step 2). The add tick is unaffected:
  `apply_add` is SQL and writes its origins after the migration.
- [The backfill attributes a row wrongly, or not at all] → each step is an exact
  match on one transaction's time, and only the listed writers insert related
  rows in one transaction; unattributed rows are counted and listed at deploy,
  and the migration test covers each old path (D22).
- [`discovery_began_at()` reads the earliest `discover` `ndl_run`, which began
  on 2026-12-16 or later, so purchases between the worker's first run and then
  get no discovery row from the prior-kind rule] → a fact left out and never a
  false one; a clean-up of old runs must keep the earliest, which the function's
  COMMENT says; the deploy check reads the value (D7).
- [Origin rows hold `ndl_run`, `discovery_source` and `shop_add_added` rows with
  RESTRICT keys] → nothing deletes those today; a future clean-up of old runs
  would have to keep the ones origins name.

- [A row inserted with no origin becomes `manual` at commit (owner, 2026-12-18:
  keep it)] → the problems it can cause later, each with its mitigation:
  1. **Silent mislabelling.** A new writer that forgets its origin gets `manual`
     without error, which looks like the owner's hand entry. Mitigation: every
     origin row records `created_by` (role) and `created_via` (application), so
     a `manual` by `discovery_worker`, `authenticated` or `service_role` is
     detectable; a read-only check, run at each deploy and on request, lists
     `manual` origins whose `created_by` is not `postgres` (the owner's Studio
     role) or `migration`; a pgTAP test per writer asserts its source and role.
  2. **The deploy window.** The old worker running between migrate and rebuild
     writes volumes that `check_origin` makes `manual`, by `discovery_worker`.
     Mitigation: the Migration plan, step 2 (one sitting, away from 03:30 JST),
     and item 1's check finds any that slipped through; item 4 repairs them (to
     `discovery`, with no lane row, as the backfill does).
  3. **Bulk SQL in Studio's editor and one-off scripts** are all `manual`, with
     the same role as typing. Mitigation: `created_via` separates Studio from
     `psql` or a script that names itself; a script that is really a writer (a
     new loader) must write its own origin and get its own test (item 1);
     otherwise accepted: hand entry and an owner's script are the same fact.
  4. **Repairing a wrong `manual` later** needs the side rows and must pass the
     trigger. Recipe, in one transaction: `UPDATE` the origin row's `source`
     (and `originated_at` if known), then `INSERT` the side row the new source
     needs (`release_origin_airtable`, a harvest or search row, or a shop-add
     row); the deferred `check_origin` runs at commit, over both.
     Delete-and-insert works too, in one transaction. `created_by` keeps the
     first writer and `modified_at` records the repair. The recipe goes in
     `deploy/README.md`; a function waits until a second repair needs one.
  5. **Backup restore.** `pg_restore` without `--single-transaction` commits a
     table's rows before the origin tables are restored; a trigger that then
     fired would add `manual` rows that collide with the restored origin rows'
     primary keys and fail the restore. Checked: `backup.sh` writes a
     custom-format dump (`pg_dump -Fc`) and `restore.sh` runs
     `pg_restore --clean --if-exists --exit-on-error --single-transaction`, into
     a fresh database. A full restore creates triggers in pg_dump's post-data
     section, after the data, so none fires during the load (from pg_dump's
     section order; the drill below confirms it), and in one transaction a
     data-only restore's deferred trigger would run after every table is loaded.
     Chosen mitigation: **keep `--single-transaction`** (and
     `--disable-triggers` for any data-only restore), say so in
     `deploy/README.md`'s "Restore a backup" as a task, and extend
     `test_restore_drill` to compare origin counts per source before and after
     and fail on any new `manual`.
  6. **Deletes.** `dismiss_discovered` deletes the origin rows first (every FK
     is `ON DELETE RESTRICT`; D22), and so must any future delete of a 体現形 or
     個別資料, in Studio or code. Mitigation: the RESTRICT error is loud, not
     silent; the repair recipe's note covers Studio; a function that deletes a
     体現形 or 個別資料 gets a pgTAP test that its origin goes with it.
  7. **Origin rows are editable** (Studio can correct one, and the recipe in
     item 4 does), so provenance can be rewritten without a trace. Mitigation:
     `modified_at` differs from `created_at` after any edit, and the check lists
     origin rows edited after creation.
  8. **A late failure.** `check_origin` is deferred, so a bad origin (a source
     with no side row) aborts the whole transaction at commit, such as a long
     loader batch. Mitigation: writers write the row and its origin together and
     each writer's test pins it; at about 3,000 rows a rerun is cheap.
  9. **A disabled trigger writes no `manual` at all.** A script that runs with
     `session_replication_role = 'replica'` or `DISABLE TRIGGER` leaves rows
     with no origin, not `manual`. Mitigation: the check also lists rows with no
     origin created after the migration (expected none), and the deploy step
     lists the older unattributed ones (D22).

## Migration plan

1. Done: `shopping-pwa` was archived in #300, and this branch is rebased onto
   that main. Rebase again onto main before the PR.
2. In one sitting, away from the worker's daily run (03:30 JST, 10:30 PST):
   `mise run deploy:sync`, then `deploy:migrate` over `deploy:tunnel`, then the
   owner's `build worker` and `up -d worker` (`deploy/README.md` step 12): the
   worker's `create_volume` writes origins from this change on (D22). The add
   tick needs nothing new (`apply_add` is SQL). The shop app updates through its
   version check.
3. Read-only check: stores whose `english_name` has kana or kanji; any
   `purchase_line` rows with no prior status or kind (trip purchases carried
   over) and `purchase_line_unresolved` rows; the count of `release_origin` and
   `item_origin` rows per source, and the 体現形 and 個別資料 with no origin,
   listed (D22's step 5); the value of `discovery_began_at()`; `manual` origins
   whose `created_by` is not `postgres` or `migration`, origin rows edited after
   creation, and rows with no origin created after the migration (expected none;
   Risks 1, 7, 9). The owner fixes store names in Studio, and may give an
   unattributed row an origin there.
4. After the worker's next daily run: its report's `discovered` lines each have
   a `release_origin` `discovery` row with a harvest or search row (read-only).
5. Airtable purchases: re-export the Airtable schema and diff it against
   `airtable_schema.json`; then `mise run load -- --only 購入` (the owner's
   Airtable credentials), and read its review report (D21).
6. The owner records the Kinokuniya member program, its stores and fee in
   Studio, then enters receipts A and B on the board (the smoke test).
7. Reconciliation: `receipts:review`, the owner fills in the xlsx,
   `receipts:record` (dry run), then `receipts:record -- --apply`; each receipt
   replaces the loaded purchase it matches (D21).

Rollback before step 6 is a new migration (and the previous worker image); after
it, the new tables hold data that the old shape can't (dollars, discounts, past
receipts).

## Questions → decisions

| Q   | Subject                                   | Decision                                                                                                                                                                                                           | Decided by                                                                          |
| --- | ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------- |
| Q1  | Price semantics                           | price as printed, net derived (D3, D4)                                                                                                                                                                             | owner, 2026-12-16                                                                   |
| Q2  | Programs and fees                         | program and fee tables (D4)                                                                                                                                                                                        | recommendation, not objected to at Gate 2 prep 2026-12-18                           |
| Q3  | Japanese names                            | English now; #228 researches (D17)                                                                                                                                                                                 | recommendation, not objected to at Gate 2 prep 2026-12-18                           |
| Q4  | Uncatalogued lines                        | kind vocabulary; 同人誌 copy may be named; 491 board an issue (D3)                                                                                                                                                 | owner, 2026-12-18                                                                   |
| Q5  | Per-line taxable flag                     | out of scope                                                                                                                                                                                                       | recommendation, not objected to at Gate 2 prep 2026-12-18                           |
| Q6  | Old receipts: zone                        | a zone per 小売店 (D10)                                                                                                                                                                                            | owner, 2026-12-18                                                                   |
| Q6  | Old receipts: late entry                  | a late `pending` line is `not_on_list`, `followed_series`, and `not_found_before_purchase`, the discovery fact read from its 体現形's origin against the purchase's time (D7, D22)                                 | owner, 2026-12-18                                                                   |
| Q6  | Old receipts: purchase status             | board stays `in luggage` (D12)                                                                                                                                                                                     | recommendation, not objected to at Gate 2 prep 2026-12-18                           |
| Q7  | Followed-series signal                    | one table, `purchase_line_work`, written by `record_purchase`, `apply_add`, the purchases loader and D1, kept for past receipts and dated by `created_at` (D7, D8)                                                 | owner, 2026-12-18                                                                   |
| —   | Why each line was bought                  | three facts, a row only when established; an unresolved add has `not_on_list` at once, and `not_found_before_purchase` when the purchase was after discovery began, and stays in its own view until processed (D7) | owner, 2026-12-18                                                                   |
| —   | Summary view                              | `purchase_line_why` kept, not materialized (D7)                                                                                                                                                                    | owner, 2026-12-18                                                                   |
| Q8  | Lines from the cart                       | record `in cart` (D6)                                                                                                                                                                                              | recommendation, not objected to at Gate 2 prep 2026-12-18                           |
| Q9  | Percentage discount helper                | on the board (D13)                                                                                                                                                                                                 | owner, 2026-12-18 (loyalty-card discount entry)                                     |
| Q10 | Where reconciliation happens              | script + xlsx review, CSV transcriptions (D14–D16)                                                                                                                                                                 | owner, 2026-12-18                                                                   |
| Q11 | 本体価格 from the 192 bar                 | out of scope; an issue                                                                                                                                                                                             | recommendation, not objected to at Gate 2 prep 2026-12-18                           |
| Q12 | Points                                    | out of scope                                                                                                                                                                                                       | recommendation, not objected to at Gate 2 prep 2026-12-18                           |
| Q13 | Per-rate tax                              | rate rows, `tax_jpy` dropped (D5)                                                                                                                                                                                  | owner, 2026-12-16                                                                   |
| —   | Store names                               | `english_name`, `japanese_name`; `title` dropped (D9)                                                                                                                                                              | owner, 2026-12-18 (split); Claude, Gate 2 (drop, key, required)                     |
| —   | Purchase label                            | derived, store's local time, sort order (D11)                                                                                                                                                                      | owner, 2026-12-18                                                                   |
| —   | Board currency                            | from the store's country, switchable (D13)                                                                                                                                                                         | owner, 2026-12-18                                                                   |
| —   | Several copies of one ISBN                | confirm on every further add; first `purchased`, further `duplicate` (D3, D12, D13)                                                                                                                                | owner, 2026-12-18                                                                   |
| —   | A volume already owned                    | a line's copy is `duplicate` when the 体現形 has an owned copy before the call, from any purchase or the catalogue; the one recorded later is the duplicate (D12, D15)                                             | owner, 2026-12-18, after Gate 2 (rule); Claude (which copy, the skip of `in cart`)  |
| —   | Cart an owned volume from the lookup      | 「カゴに入れる」 on an owned result, one confirm, an ISBN line on the board; the board marks owned lines 複本 (D13)                                                                                                | owner, 2026-12-18, after Gate 2 (requirement); Claude (the path, the mark)          |
| —   | Airtable purchases                        | loaded in this change, 12:00 local plus offsets, lines at first insert (D21)                                                                                                                                       | owner, 2026-12-18 (scope); Claude, Gate 2 (the mapping details)                     |
| —   | Airtable 購入 `status`, `fees`, `total $` | `status` one to one; `fees` is not loaded (reported when non-empty); a total in the other currency is the settled amount (D21)                                                                                     | owner, 2026-12-18                                                                   |
| —   | Tariffs                                   | `duties` on 購入, in `derived_total`; not on the board (D5)                                                                                                                                                        | owner, 2026-12-18 (requirement); Claude, Gate 2 (name, board)                       |
| —   | Origin records                            | `release_origin`, `item_origin` and side tables per source, backfilled; the worker writes them; the discovery fact reads them (D7, D22)                                                                            | owner, 2026-12-18 (scope); Claude, Gate 2 (the structure)                           |
| —   | Discovery fact only with provenance       | a row only from a `discovery` origin, or an unknown ISBN bought after discovery began; Airtable-origin and earlier lines have none (D7)                                                                            | owner, 2026-12-18 (rule); Claude, Gate 2 (the start: earliest `discover` `ndl_run`) |
| —   | Origin for 著作                           | a future goal, a later change, #293 (D22)                                                                                                                                                                          | owner, 2026-12-18                                                                   |
| —   | A row with no origin                      | becomes `manual` at commit; the problems and mitigations are listed under Risks; `created_by` and `created_via` record who wrote the row                                                                           | owner, 2026-12-18 (keep); Claude, Gate 2 (the columns, the restore choice)          |
| —   | Past receipts' work fact                  | kept, and dated by `purchase_line_work.created_at`, shown as `work_recorded_at` (D7, D8)                                                                                                                           | owner, 2026-12-18 (option (a))                                                      |
| —   | `fees` on 購入                            | dropped from the new schema; a later migration can add it (D5, D21)                                                                                                                                                | owner, 2026-12-18                                                                   |

## Calls for the owner

Made while writing this design. The owner has seen none of them as decisions.
The owner's rulings of 2026-12-18 removed the calls they settled: the Airtable
`shipping` and `fees` question, the work table's "written at" column, what
"found by discovery" means, and the `manual` fill.

1. **Online stores keep a stored zone** rather than "the owner's zone at
   purchase" (D10): their order records print the store's clock, and nothing
   records where the owner was.
2. **`title` is dropped,** and **the English name is required** (D9), also on
   the board's new-store form; a Japanese-only store gets its Japanese name as a
   placeholder English name until fixed.
3. **One purchase line per copy, ever** (`UNIQUE (個別資料_id)`, D3). D22 now
   leans on it: a copy made at checkout finds its line through it.
4. **A past receipt's 購入 is `brought home`** (D12).
5. **The migration carries existing purchases over** rather than refusing (D1);
   their lines have no prior status or kind, and their copy lines get a work
   fact evaluated when the migration runs (D1, D8). It does refuse one thing: a
   non-null `fees_jpy`, which nothing writes and which would otherwise be
   dropped unseen.
6. **A line supertype `purchase_line`** (D3), so a bought add's line becomes its
   copy's line when processed, keeping its price, discounts and prior fact.
7. **`derived_total` adds shipping and duties** (D5).
8. **Default zones for countries other than `jp` and `us`** (D10).
9. **A 同人誌 copy line drops its in-store code** (D3).
10. **`is_followed` requires a 体現形 and a `ja` 表現形,** as discovery's
    `_LATEST` does, and is evaluated before the add's own 体現形 is inserted
    (D8). It is a SQL copy of `series.py`'s rule with a parity test, and
    `series.py` is not changed, although the worker is now rebuilt; a second add
    of one new ISBN in one purchase reads `followed_series` (D8's edge).
11. **The Airtable loader (D21):**
    - noon (12:00 local) as the loaded time;
    - lines written only when the purchase is first inserted, with later link
      changes reported;
    - `issues` and `電子の巻` links not loaded (no 個別資料 exist for them),
      only counted in the report;
    - `shipping` (yen only in Airtable) on a dollar receipt put in the notes
      rather than loaded;
    - lines have no price (Airtable has none per line);
    - a receipt replaces the loaded purchases it shares a copy with, and keeps
      their order id, URL, shipping method and notes;
    - `Created` is not loaded; it only orders same-day collisions.
12. **The why-bought facts (D6, D7, D8):**
    - **Prior kinds named** `no_copy_to_attach` and `isbn_not_in_database`, with
      no "not recorded" value (no row instead).
    - **Past-receipt lines on an owned copy** get no listing row (the owner is
      being consulted; left as is, 2026-12-18).
    - **D1 evaluates `is_followed`** for carried-over copy lines when the
      migration runs.
13. **The work table** (D8):
    - **Named `purchase_line_work`,** not `purchase_fact`, for the reason D8
      gives: too generic, and it holds one of a line's three facts.
    - **A non-bought add records no work fact,** and whether it created the
      著作 is not recorded at all; origin for 著作 is a later change (#293).
14. **When discovery began** (D7): `discovery_began_at()` is the earliest
    `discover` `ndl_run`, so a purchase from before 2026-12-16 or so, and
    receipts A and B's 11 unknown lines, have no discovery row. The alternatives
    (a typed date, the earliest discovery origin) are in D7. Say if you would
    rather name the date.
15. **Origin records** (D22):
    - **Both levels,** 体現形 and 個別資料; none for 著作, 表現形 or 巻.
    - **`discovery` is one source, the lane a side table** (harvest or search),
      rather than two source values, because the backfill can't tell the lanes
      apart. Backfilled discovery rows have no lane row, and no run or NDL
      record: those were never kept.
    - **`reconciliation`** is a copy created by `record_purchase` with
      `past_receipt`; `checkout` is one created without it.
    - **No side table** for a discovered copy (its 体現形's run and record are
      its own) or for a copy made at checkout (its one purchase line is the line
      that made it).
    - **The add is stored on `item_origin_shop_add`,** with a composite FK to
      `shop_add_added`, because two adds can be added onto one copy.
    - **Several Airtable records** may be an origin's source, for twin records
      loaded into one row before this change.
    - **`originated_at` is a column,** not a read of `created_at`, which it
      equals for every new row; the alternative is to read `created_at`.
    - **`created_by` and `created_via`** on every origin row (a second column
      beyond the role you asked for), to tell a mistaken `manual` from a typed
      one, and Studio from a script.
    - **Restores are protected by `restore.sh`'s `--single-transaction`,** kept
      and documented, not by a replica-role skip in the trigger (Risks 5).
    - **Backfill by same-transaction timestamps,** in the order add, checkout,
      discovery, loader; rows matching none get no origin (estimated at zero to
      a few dozen, counted at deploy). The lanes could be filled from the
      worker's report CSVs on euterpe; not designed here.
    - **Side tables checked by a trigger,** not composite-FK discriminators, so
      ADR-006 §7 gets no new entry.
    - **Origin rows are not made immutable;** Studio can correct one, and the
      check lists the edited ones.
16. **Duties** (D5):
    - **Named `duties`,** the amount charged under a tariff.
    - **Not on the board;** entered in Studio with shipping until online orders
      (#229).
    - **In the receipt's currency,** as ruled. A yen order from Japan has its
      duty billed by the carrier in dollars, so entering it means converting it
      to yen by hand (or the owner rules that duties carry their own currency,
      as the settled amount does).
17. **The later-recorded copy is the `duplicate`** (D12; the owner's rule of
    2026-12-18 for owned volumes, after Gate 2): when an older receipt is
    reconciled after a newer purchase, the older line gets the `duplicate`, and
    the owner swaps statuses in Studio if they keep the other. The alternative,
    reordering by purchase time, is rejected in D12.
18. **A past receipt, and a bought add, never take a copy `in cart`** (D12): the
    cart is the board's, and a late receipt that took the carted copy would make
    the board's purchase of it fail. A line that names the copy still takes it.
    Without this, the owner's 2312 case fails if B is reconciled while 2312 is
    still in the cart.
19. **Carting an owned volume is an ISBN line on the board,** not a new copy at
    the tap (D13), and **the board marks owned lines 複本 with no dialog**
    (D13). One `window.confirm` per tap, with the within-purchase sentence added
    to it when the ISBN is already in this purchase.
