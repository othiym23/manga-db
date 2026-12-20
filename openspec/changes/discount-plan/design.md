# Design: discount-plan

A short design for the light path: five decisions, each with a recommendation
for the owner to settle at the gate, and what follows from them. See
`proposal.md` for why, and the spec deltas for the behaviour.

## Context

- receipt-details (#253) is deployed on euterpe and not archived. Its design D4
  and migration `20261219000200_receipt_details.sql` define
  `purchase_line_discount` (amount, `name NOT NULL`), `discount_program`
  (`name`, `notes`), `discount_program_store`, `discount_program_fee` and
  `purchase_line_discount_program` (one discount → one program).
  `20261219000300_purchase_views.sql` defines `net_price`, `purchase_summary`
  and `discount_program_savings`.
- On euterpe (from #253's checklist, not read for this design): the Kinokuniya
  member program, its store and a $25 fee, entered in Studio on 2026-12-19. The
  smoke test has not run, no loader writes discounts, and `receipts:record` has
  not run, so there are probably no discount rows yet. The migration handles any
  that exist (D1).
- `record_purchase` runs as its caller (`authenticated`), which has INSERT on
  the tables it writes. Every board write goes through the outbox, keyed by an
  op id; the board works offline.
- The app reads `discount_program` and `discount_program_store` into its
  snapshot (`app/shop/cache.js:27-35`).

## Goals / Non-Goals

**Goals:** the plan chosen once per purchase, at the top of the board,
defaulting from the store; programs with a rate that fills every line; plans
editable in the app; the smoke test on the new board before the trip.

**Non-goals:** see the proposal. Also: no change to `net_price`,
`check_purchase_line`, the discount's currency discriminator, or the
reconciliation matching.

## Decisions

### D1. The purchase's program is a side table; the per-discount link goes

**Recommendation:** a new table `purchase_discount_program`:
`購入_id integer PRIMARY KEY REFERENCES 購入 (id) ON DELETE RESTRICT`,
`discount_program_id integer NOT NULL REFERENCES discount_program (id) ON DELETE RESTRICT`,
audit columns and trigger, an index on `discount_program_id`,
`FD: 購入_id -> discount_program_id`. A 購入 under no program has no row.

The migration carries `purchase_line_discount_program` over and drops it:

1. For each 購入 whose discounts link to exactly one program, insert that
   program's row. A 購入 whose discounts link to two programs refuses the
   migration with 23514, naming each such 購入 (expected none: euterpe has one
   program).
2. Discounts with no link on a 購入 that has a linked one join that program,
   which is what "one program per purchase" means. Discounts on a 購入 with no
   link stay outside any program; the migration does not guess from the store.
3. Redefine `discount_program_savings` to join discounts through
   `purchase_line.購入_id` to `purchase_discount_program`, keeping its columns,
   then drop `purchase_line_discount_program`.

**Why:** ADR-006 §3 puts a relationship that may be missing in a table keyed by
the dependent row, never in a nullable column, so not a nullable
`購入.discount_program_id`. Keeping the per-discount link beside it would store
one fact twice (every discount's program is its purchase's), and still let two
programs into one purchase.

**Rejected:** (a) keep only the per-discount link, the board setting the same
program on every discount: the plan of a purchase with no discount yet can't be
recorded, and nothing stops two programs; (b) both tables, with a trigger
keeping them in step: two copies of one fact; (c) a nullable column on 購入:
ADR-006 §3.

### D2. A program's rate, in a side table; the helper uses it

**Recommendation:** `discount_program_rate`:
`discount_program_id integer PRIMARY KEY REFERENCES discount_program (id) ON DELETE RESTRICT`,
`rate numeric(6, 3) NOT NULL CHECK (rate > 0 AND rate <= 100)` (a percentage, as
`purchase_tax.rate` is), audit columns and trigger,
`FD: discount_program_id -> rate`. A program with no row has no rate.

On the board, choosing a plan prefills 「割引を全明細に」's percentage with its
rate (blank with none); the owner may still change it for one receipt, and the
button fills each priced line as today, through `discountFor` (half up to the
currency's unit: 10% of $44.99 is $4.50, of ¥638 is ¥64). The percentage field
stays because some receipts will differ (a double-discount day), and a program
may have no single rate.

**Why a side table:** ADR-006 §5 asks new work to avoid adding nullable
attributes where an easy decomposition exists, and this is one. The existing
Kinokuniya program has no rate after the migration; the owner sets it in the app
(D5), which is also the README step.

**Rejected:** a nullable `discount_program.rate` (simpler by one join, but adds
to ADR-006's post-trip rework); `rate NOT NULL` (the migration would have to
invent the Kinokuniya rate, and a program with no single rate couldn't be
recorded).

### D3. The discount's name is dropped

**Recommendation:** drop `purchase_line_discount.name` and its CHECK, and remove
`name` from the table's `FD:` lines. The migration raises a NOTICE with the
number of names it dropped, so the deploy log shows whether any existed.

- `record_purchase` takes `"discounts": [{"amount": n}]`. A `name` key, sent by
  a purchase queued on the earlier app, is accepted and ignored (D6).
- `scripts/receipts/record.py` stops sending `name`. The transcripts keep their
  `discount_name` column, which nothing reads; the review workbook never showed
  it.
- The attention list shows a queued discount as 「割引 −$1.40」, with the plan's
  name once on the purchase's line when it has one, not per discount.

**Why:** the owner's question ("why is this a per-item field?") has no answer in
the data: the only printed name so far, Kinokuniya's `PROM DISC. 10%`, repeats
the program on every line, and none of the seven Japanese receipts has a
discount. Keeping it `NOT NULL` makes the board invent a value; making it
nullable adds a tolerated nullable column (ADR-006 §4–5) for a fact nobody
reads. Reconciliation matches lines by code and title, never by the discount's
name (`scripts/receipts/match.py`).

**Rejected:** (a) fill it from the plan's name (a copy of the program's name on
every row, stale after a rename); (b) nullable, kept for printed names
(described above); (c) a `purchase_line_discount_name` side table: no reader.

### D4. Lines take an amount; one program per purchase, enforced

**Recommendation:** each line has an optional discount amount and no name; a
line with no amount has no discount. The schema enforces one program per
purchase by `purchase_discount_program`'s primary key, not permissively.

- The board's plan menu (「割引プラン」, beside the store and currency): none,
  then each program by name, with its rate when it has one ("Kinokuniya member
  (10%)"). On choosing a store, the plan defaults to the one program covering it
  (as today's `covering.length === 1` rule), else none, unless the owner has
  touched the menu since the board was reset; changing the store re-applies the
  default on the same terms. Choosing a plan doesn't change lines already
  discounted.
- The plan is recorded with the purchase even when no line has a discount (the
  owner chose it; `discount_program_savings` sums only discounts, so it counts
  nothing).
- A plan may be chosen at a store it doesn't cover: the owner's choice wins; the
  store list only sets the default.
- The device's per-store memory of discount names (`memory.discountNames`) goes;
  the default comes from the server's `discount_program_store`.

**Why enforced:** the owner can't think of a case, and none of nine receipts has
one. A primary key is the cheapest rule to keep and the easiest to widen: if a
case appears, a later migration moves the key to
`(購入_id, discount_program_id)` and puts the program back on each discount.
Permissive now would mean keeping the per-discount link (D1's rejected (b)).

### D5. Plan editing on the 会計 board, online, name, rate and stores

**Recommendation:**

- **Where:** on the 会計 board, where the need appears. The plan menu ends with
  「新しいプラン…」 (as the store menu ends with 「新しい店…」), and an
  「編集」 button beside it opens the chosen plan. Both open one fieldset under
  the board head: name (required), rate (%, optional), and the stores it covers
  as a `<select multiple>` of the recorded 小売店, labelled as the store menu
  labels them (stores kept only on the device can't be covered until recorded).
- **Saving:** online only, through one call:
  `save_discount_program(program_id integer, name text, rate numeric, store_ids integer[]) RETURNS integer`.
  `program_id` NULL creates; otherwise it updates that program. It trims the
  name (blank refused, 22023), sets or removes the rate row, and replaces the
  store set (inserts the missing, deletes the rest), in one SERIALIZABLE
  transaction, returning the id. A taken name is refused with 23505, shown as
  "name taken". Saving the same values again changes nothing. SECURITY INVOKER,
  as `record_purchase` is: `authenticated` gains INSERT, UPDATE on
  `discount_program`, INSERT, UPDATE, DELETE on `discount_program_rate`, INSERT,
  DELETE on `discount_program_store`, and EXECUTE on the function.
- **After a save:** the snapshot's two program tables (and the new rate table)
  are refreshed, the menu redrawn, and the saved plan chosen when it alone
  covers the board's store and the owner hasn't touched the menu.
- **Offline:** the form says the network is needed and saves nothing. Plans are
  set up rarely, at home; queuing them would need device-side ids for a plan a
  queued purchase refers to, as new stores have, which is more than the trip
  needs.

**Left out:** fees (the $25 Kinokuniya fee is in; the next is a year away),
notes, deleting or retiring a program (RESTRICT FKs make deletion fail once a
purchase uses it, so it would need a retired flag), and showing
`discount_program_savings` in the app. Each can be a follow-up issue if the
owner wants it; fees are the one remaining Studio bridge for programs.

**Rejected:** a separate view in the bottom bar (more navigation for a rare
task); queued offline saves (above); direct PostgREST table writes from the app
(three requests that can half-succeed, against one transaction).

### D6. `record_purchase` gains the purchase's program, and reads old calls

`record_purchase` is dropped and recreated (a new argument at the end,
`discount_program_id integer DEFAULT NULL`, so PostgREST still resolves calls
that omit it; grants re-issued). It:

- writes the `purchase_discount_program` row when the argument is given (an
  unknown id fails on the FK, 23503);
- validates each discount as `{"amount": n}` with an optional, ignored `name`
  and an optional `program_id` (the earlier app's shape);
- for a call with no program argument, takes the program from the discounts'
  `program_id`s when they all agree; two different ones, or one that differs
  from the argument, refuse the call (22023), naming the line.

The board sends the plan as the argument and amounts only. A purchase already
queued on a phone before the deploy replays under the new function with its
discounts' program, as the old board set it.

## Open findings on the files this change touches (workflow rule 6)

Searched open issues (2026-12-20) for `cart.js`, `app.js`, `cache.js`,
`i18n.js`, `index.html`, `receipt.js`, `sync.js`, `shop.css`, `record_purchase`,
`record.py`, `test_shop_stack`, `discount`, `discount_program`, `割引`, `会計`,
`Studio`, `purchase_summary`, `check_purchase_line`, `renderBoard`, `readLine`,
`discountFor`.

- **#295** (flaky `test_cart_undo_restores_status`): left open; the cart toggle,
  not the board's discounts.
- **#314, #330** (sync passes), **#332** (camera): left open; other parts of
  `app.js`.
- **#328** (outbox row cramped), **#333** (button sizes): left open; layout
  passes on their own. The new fieldset uses the existing form styles.
- **#316** (transaction number): left open; a separate change at Gate 1 that
  also replaces `record_purchase` and edits the board. Whichever merges second
  rebases (proposal).
- **#248** (a copy put back from a refused receipt): left open; refusals, not
  discounts.
- **#291** (a `/receipts/` page), **#297** (magazines): left open; unrelated.
- **#309** (kept adds' Studio cases): left open; the same rule applied to
  another feature.
- **#253:** this change's predecessor; this change ticks its "#341 merged and
  deployed" box.

## Risks / Trade-offs

- [A purchase queued before the deploy replays against the new function] → D6
  reads the old shape; a test replays a recorded old payload.
- [Two changes replace `record_purchase` before the trip (#316)] → the second to
  merge rebases; the carry-over test and the old-payload test catch a lost
  argument.
- [The Kinokuniya program has no rate after the deploy] → the README step sets
  it in the app before the smoke test; without it the helper asks for the
  percentage, as today.
- [Dropping the name loses printed names already on euterpe] → probably none
  (Context); the migration's NOTICE gives the count.
- [A store covered by two programs gets no default] → the owner picks; the rule
  is the one the board uses today.

## Migration Plan

1. `deploy:migrate` (dry run, then apply) over `deploy:tunnel`; its log shows
   the NOTICE count of dropped names.
2. `deploy:stage-apps`, then `deploy:sync`.
3. In the app: 会計 → choose Kinokuniya SF → 「編集」 → rate 10 → save.
4. The receipt-details smoke test (#253) on the new board.

**Rollback:** a new migration that recreates the link table and the name column
from the purchase's program (names as the program's name); the app files from
the previous commit. Once the smoke test has recorded purchases, those come back
with the program's name on each discount.

## Layout fix after deploy (owner-reported 2026-12-20)

On an iPhone (about 390 px, English) right after deploy: the plan form's Rate
input ran past its fieldset and under Plan name; the store menu was squeezed to
"Kinc" beside the date-time and currency; and a line's price and discount had no
visible caption. The fix is CSS and markup only: the inputs and selects of
`#plan-form` and `#new-store` fill their grid column (`width: 100%`, labels
`min-width: 0`); `.board-head` gives the store its own row, with the time and
currency sharing the next; each line's two money fields sit in a label with a
visible 価格 / 割引 caption. Two more the same day: the plan form's native
multiple select (iOS draws it as "6 Items" with round marks) became a
`<details>` of real checkboxes whose summary counts them (対象の店：2店), and
the form fields' `name` attributes no longer contain "name" (`plan_title`,
`new_store_english`, `new_store_japanese`), because iOS offered AutoFill Contact
on them. The payloads and `save_discount_program`'s input are unchanged. No
requirement states the layout, so no spec changes. Pinned in `test_plan_form`.

## Open questions for the owner

1. **D1:** a side table for the purchase's program, and the per-discount link
   dropped with its rows carried over: agreed?
2. **D2:** the rate in its own table (recommended) or a nullable column on
   `discount_program`?
3. **D3:** drop the discount's printed name (recommended), or keep it nullable
   for receipts that print one?
4. **D4:** one program per purchase enforced by the schema (recommended), or
   left permissive?
5. **D5:** plan editing on the 会計 board, online only, with name, rate and
   stores; fees, notes, deletion and the savings view left out. Want any of
   those as follow-up issues (fees especially)?
6. **UI words:** 「割引プラン」 / "Discount plan" for the
   menu, 「新しいプラン…」
   and 「編集」 for the form: right?

## Approval

The owner approved Gates 1–3 on the light path on 2026-12-20 (#341): every
recommendation in D1–D6, and the UI words 「割引プラン」 / "Discount plan",
「新しいプラン…」 and 「編集」. The editor features left out (fees and notes,
deleting a plan, showing savings) are #344, #345 and #346.
