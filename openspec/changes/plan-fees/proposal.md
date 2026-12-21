# Proposal: plan-fees

Change issue: #344. Related: #341 (discount-plan, which added the plan editor;
being archived), #316 (purchase-transaction-number, which added the member
number to the plan editor; merged as b912845f), #345 (deleting a plan), #346
(the savings-versus-fee view in the app).

**Light path.** Gate 1 was approved on 2026-12-20 (see "Gate 1 answers"). Gates
2 and 3 are presented together: `design.md`, `plan.md` and `tasks.md` for one
approval.

## Why

The owner, 2026-12-20, while finishing receipt-details: the Kinokuniya
membership ($25 a year) must be entered through a fee field in the plan editor,
not through Studio or SQL, and "I have to renew my Kinokuniya membership every
year." Studio is a bridge, not a place for remembered chores.

A plan's fees are already modelled: `discount_program_fee` has one row per paid
period. What is missing is a way to enter them, see them, and see when the
membership runs out.

### What the code does today

- **The table holds one row per paid period.** `discount_program_fee` is keyed
  by `(discount_program_id, period_start)`, with `period_end`, `currency`,
  `amount` and nullable `notes`; `period_end >= period_start`, and the amount is
  above 0 and whole in yen
  (`supabase/migrations/20261219000200_receipt_details.sql:380-394`). Nothing
  stops two periods of one plan overlapping.
- **The app may only read it.** `authenticated` has SELECT on
  `discount_program_fee` and nothing else
  (`supabase/migrations/20261219000300_purchase_views.sql:387`). The $25
  Kinokuniya fee was entered in Studio on 2026-12-19 (#253).
- **The shop does not sync it.** The snapshot holds `discount_program`,
  `discount_program_rate`, `discount_program_member_number` and
  `discount_program_store`, but not `discount_program_fee`
  (`app/shop/cache.js:26-43`).
- **Plan notes have a column and no editor.** `discount_program.notes` is
  nullable text.
  `save_discount_program(program_id, name, rate, store_ids, member_number)`
  saves the whole plan but "Fees and notes are not changed here" (its comment in
  `manga.sql`; created by
  `supabase/migrations/20261221000400_purchase_transaction_number.sql:668`), and
  the table comment says fees and notes are entered in Studio.
- **The plan editor is online only.** The 会計 board's 「新しいプラン…」 and
  「編集」 open one fieldset (name, rate, member number, stores;
  `app/shop/index.html:315-357`), saved by `savePlan()` through one
  `save_discount_program` call, and refused offline with 「planOffline」
  (`app/shop/cart.js:1091-1158`). This was discount-plan design D5, approved by
  the owner: "Plans are set up rarely, at home; queuing them would need
  device-side ids for a plan a queued purchase refers to". No plan edit goes
  through the outbox today.
- **Nothing uses the period.** The board offers and defaults to a plan whether
  or not its membership is current (`applyStoreDefaults`,
  `app/shop/cart.js:440-443`). Only `discount_program_savings` reads fees,
  summing them by the calendar year their period starts.

## What Changes

- **A plan's paid periods are listed in the plan editor**, newest first: each
  with its dates, amount, currency and notes. Above them, the form says when the
  current period ends, or that the membership has lapsed, and on what date.
- **「次の期間を追加」 (English "Add next period")** adds a period prefilled one
  year on from the last: starting the day after the last period ends, ending a
  year later less a day, with the same amount and currency. With no earlier
  period, it starts today, with the board's currency and no amount.
- **A period can be edited or deleted**, for one entered by mistake: its start,
  end, amount, currency and notes. A period that overlaps another of the same
  plan, ends before it starts, has no amount, or has a fraction of a yen is
  refused, and the form says why.
- **A plan has notes**, entered with its name, rate, member number and stores,
  and saved with them; blank removes them.
- **The board warns about a lapsed membership** (Gate 1 question 1): when the
  board's plan has paid periods and none covers the board's purchase date, the
  board says so beside the plan. The plan stays chosen and stays the store's
  default.
- **Saving needs the network**, as for the rest of the plan form (discount-plan
  D5). Offline, the form says so and saves nothing (Gate 1 question 4: the brief
  for this proposal asked for the outbox "like the other plan edits", but no
  plan edit uses it today).
- **The shop syncs the plan's fees**, so the editor and the board's warning work
  from the snapshot, offline included.
- **Schema:** functions to add, change and delete a paid period, refusing
  overlaps; `save_discount_program` takes the plan's notes; `authenticated` gets
  what those functions need. No new table or column.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/purchases`: a requirement for entering a plan's paid periods and
  notes (ADDED), so "Discount programs and their fees" is left as discount-plan
  writes it.
- `client/shopping-pwa`: "Discount plans are managed in the app" (MODIFIED: it
  now says the app SHALL NOT record or change a plan's fees), and requirements
  for the fee list, the next period, and the board's lapsed-membership warning
  (ADDED).

**Order with discount-plan.** discount-plan (#341) adds "Discount plans are
managed in the app", and its archive is in progress, so that requirement is not
in `openspec/specs/client/shopping-pwa/spec.md` on main (b912845f) yet. The
MODIFIED block carries discount-plan's delta text, which is what main will hold
once that archive lands, as discount-plan did against receipt-details. Its
member-number sentence is not in that text: purchase-transaction-number put it
in its own requirement, "A plan's member number is entered with the plan", which
this change leaves alone. Re-check the block against main after both archives,
before Gate 4.

## Impact

- **Schema** (new migration): fee functions, `save_discount_program` with notes,
  grants, comments on `discount_program` and `discount_program_fee` updated;
  `manga.sql` regenerated; pgTAP in `supabase/tests/300_purchases` or a new
  file.
- **Shop app:** `app/shop/index.html` (the plan form), `cart.js`
  (`openPlanForm`, `savePlan`, the board's plan line), `cache.js` (sync the fee
  table), `i18n.js` (Japanese and English labels), `shop.css`; Python app tests
  and the stack test.
- **Deployment:** a migration through `deploy:migrate`, then `deploy:sync` and
  `deploy:stage-apps`. No worker rebuild.
- **No change** to `record_purchase`, the outbox, the loaders or the discovery
  worker.

### ADRs and domain docs

- ADR-005 (migrations; never edit a deployed one: `save_discount_program`
  changes in a new migration).
- ADR-006 (normal form): `discount_program_fee` keeps its key and `FD:` line;
  notes stay nullable text, the escape valve.
- ADR-007 (SERIALIZABLE writers; the app retries 40001).
- docs/domain: none. A membership fee is the store's, not the publishing
  industry's.

### Japanese identifiers

None in the schema. UI words, for the owner to confirm at Gate 1 or 2:
「会費」 (fee), 「期間」 (period), 「次の期間を追加」 (add next period),
「有効期限」 (valid until), 「期限切れ」 (lapsed), 「メモ」 (notes, as the app
already says it).

## Non-goals

- **Deleting a plan** (#345). Recommended out: see Gate 1 question 3.
- **Savings against the fee in the app** (#346). Recommended later: see Gate 1
  question 2. The view `discount_program_savings` is unchanged.
- **Reminders** to renew before the period ends (a notification or a list
  entry).
- **Fees other than periodic memberships**, such as a one-off card fee with no
  end. A period with the same start and end records one.
- **Using the period in `record_purchase`**: a purchase under a lapsed plan is
  still recorded under it.
- **Queuing plan edits offline**, unless the owner chooses it at Gate 1
  (question 4).

## Gate 1 questions

1. **A lapsed membership on the board.** Should the board warn, or should the
   plan stop being the store's default? **Recommendation: warn, and keep the
   default.** Show 「会員期限切れ（12/19まで）」
   beside the plan when the plan has paid periods and none covers the board's
   purchase date; a plan with no periods (a free card) never warns. Renewal
   usually happens at the register, in the same visit, so dropping the default
   would make the owner re-choose the plan on exactly the receipt that renews
   it. Checking the purchase date, not today, keeps past receipts quiet.
2. **Savings against the fee in the app.** Now or later? **Recommendation:
   later, as #346.** It needs a place to show it (the plan form or a stats
   screen), the view sums by calendar year while periods run from renewal to
   renewal, and it does nothing for the trip. The fee data this change adds is
   what #346 needs.
3. **#345, deleting a plan.** In scope? **Recommendation: out.** It needs its
   own rule for a plan that purchases reference (RESTRICT FKs: refuse, or hide
   the plan and keep its history), and with this change a plan's fees reference
   it too. That decision is unrelated to entering fees, and #344 is pre-trip
   while a mistaken plan can wait.
4. **Offline saving.** The brief asked for fee edits through the outbox "like
   the other plan edits", but plan edits are online only (discount-plan D5).
   **Recommendation: online, as the rest of the form.** One form with one save
   button should not half-queue; renewals are once a year, at a US store with
   network; queuing would need replay rules for a period edited twice offline.
   If the owner wants the outbox, it would cover the fee periods of a plan
   already saved, not new plans.

## Gate 1 answers

The owner, 2026-12-20, on #344. All four match the recommendations, so Gate 1 is
approved.

1. **A lapsed membership warns on the board, and the plan stays the store's
   default**: "I generally deal with this at the register".
2. **The savings-versus-fee view comes later**, under #346: "mostly
   functionality to remind me that it is much, much, much cheaper to do my
   shopping in Japan (unless and until the exemption on paying duties for
   personal purchases while traveling changes)".
3. **Deleting a plan stays in Studio**, out of scope (#345): "That is something
   to require Studio for."
4. **Saving is online only**: "a once-a-year activity at most".
