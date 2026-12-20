# Proposal: discount-plan

Change issue: #341. Related: #253 (receipt-details, deployed, not archived),
#309 (the same "no Studio" rule for kept adds), #316 (an optional transaction
number, which also changes `record_purchase` and the 会計 board).

**Light path suggested.** The design is five decisions, not an architecture, so
this folder holds the proposal, the spec deltas, a short `design.md` and
`tasks.md`, for one approval (Gates 1 to 3), with no `plan.md`. The owner
chooses (docs/workflow.md, "The light path").

## Why

On the 会計 board, the discount name is a free-text field on every line. The
owner, 2026-12-20: "Why is this a per-item field in the first place? … I can't
think of a world where there would be two discount plans at play in a single
purchase. This is something that should be chosen at the top level, and ideally
would be coming from a list of defined discount plans, and would default to the
discount plan for the store, once it's chosen."

It matters now: the receipt-details smoke test (#253) enters the two Kinokuniya
San Francisco receipts (2026-12-04, 2026-12-11) on the board in dollars, with
the member discount on every line. The owner put this change before that smoke
test (#341, 2026-12-20). In Japan, fixed book prices (再販制度) make a register
discount unlikely, so the trip itself barely uses it.

### What the code does today

- **Each discount carries its own name.** `purchase_line_discount.name` is
  `NOT NULL` and not blank, "as printed", such as `PROM DISC. 10%`
  (`supabase/migrations/20261219000200_receipt_details.sql:321-349`;
  receipt-details design D4).
- **The program is linked per discount, behind the scenes.**
  `purchase_line_discount_program` links one discount to one `discount_program`
  (`…receipt_details.sql:399-412`). The board sets `program_id` on every
  discount when exactly one program covers the board's store
  (`app/shop/cart.js:574-576`, `627`), so the owner never sees or chooses it.
- **「割引を全明細に」 asks for a name and a percentage** each time, the name
  prefilled from the last one used at the store on this device
  (`cart.js:166-190`, `323-336`, `725-751`). Programs have no rate.
- **Programs are entered only in Studio.** `authenticated` may only read
  `discount_program` and `discount_program_store` (`…receipt_details.sql:1941`).
  The Kinokuniya member program, its store and its $25 fee were entered there on
  2026-12-19 (#253).
- **Nothing reads the name but the attention list.** `purchase_summary` and
  `discount_program_savings` sum amounts only
  (`20261219000300_purchase_views.sql:286-360`); the attention list prints each
  queued discount's name (`app/shop/app.js:899`); `receipts:record` sends the
  transcript's `discount_name`, or `"discount"`
  (`scripts/receipts/record.py:376-379`), and none of the seven Japanese
  receipts has a discount
  (`openspec/changes/receipt-details/receipt-examples.md`, note 6).

## What Changes

- **One discount program per purchase.** A 購入 is made under at most one
  `discount_program`, recorded once for the purchase rather than on each
  discount. Every discount on its lines counts as given under it; a purchase
  under none has its discounts outside any program. The per-discount link table
  is replaced, and its rows carried over (design D1).
- **Programs gain an optional rate** (a percentage, such as 10%).
  「割引を全明細に」 is prefilled with the chosen program's rate, still
  editable, and rounds as today: half up to the currency's unit (design D2).
- **A discount is an amount only.** `purchase_line_discount.name` is dropped;
  `record_purchase` ignores a name still sent by a purchase queued on an older
  app, and takes that purchase's program from its discounts (design D3).
  **BREAKING** for `record_purchase` callers that read back names; there are
  none in the repo.
- **The board chooses the plan at the top.** A 「割引プラン」 menu beside the
  store: the defined programs and none, defaulting to the one program that
  covers the chosen store. Lines take an amount, with no name field (design D4).
- **Plans are managed in the app** (Studio is a bridge): on the 会計 board,
  「新しいプラン…」 and 「編集」 open a form for a program's name, rate and
  stores, saved online through one function. Fees, notes and deleting a program
  stay out (design D5).

**Order with receipt-details.** receipt-details (#253) adds the requirements
these deltas modify, and is not archived yet, so the deltas are written as
MODIFIED against receipt-details' delta text. discount-plan is built and
deployed before receipt-details' smoke test (owner, 2026-12-20), but archives
only after receipt-details. `openspec validate --strict` may report that
archiving would refuse these deltas today; that is this order, and expected.

**Order with #316 (purchase-transaction-number).** That change, at Gate 1 in an
unpushed workspace, also replaces `record_purchase` (a new argument) and
modifies the same two requirements ("Checkout records the purchase", "Recording
a purchase in one step"). Whichever merges second rebases its migration and its
deltas onto the first.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/purchases`: modified "A purchase records its receipt amounts when
  known" (a discount is an amount; what it was given under is the purchase's
  program), "Recording a purchase in one step" (the purchase's program; calls
  queued by the earlier app) and "Discount programs and their fees" (one program
  per purchase, a rate, the function that saves a program, the carried over
  rows). All three are receipt-details' requirements.
- `client/shopping-pwa`: modified "Checkout records the purchase" (the plan
  menu, the default, amounts only, the prefilled rate), receipt-details'
  version; added "Discount plans are managed in the app".

## Impact

- **Schema:** one new migration (ADR-005; nothing deployed is edited): the
  purchase's program, the program's rate, the dropped name and link table with
  their rows carried over, `discount_program_savings` reading the purchase's
  program, `record_purchase` with a program argument, a function that saves a
  program, and grants. pgTAP in `300_purchases`, a carry-over test beside
  `tests/load/test_receipt_details_migration.py`, and a regenerated `manga.sql`.
- **App:** `app/shop/cart.js`, `app.js`, `cache.js`, `receipt.js`, `i18n.js`,
  `index.html`, `shop.css`; tests in `tests/app/test_shop_receipt.py` and
  `tests/deploy/test_shop_stack.py`.
- **Reconciliation:** `scripts/receipts/record.py` stops sending a discount
  name; the transcripts keep their `discount_name` column, unread.
- **Deploy:** `deploy:migrate`, `deploy:stage-apps` and `deploy:sync`, then the
  owner sets the Kinokuniya program's rate to 10% in the app, before the smoke
  test. A new `deploy/README.md` step, and step 16's Studio note for programs
  amended (fees stay in Studio).

## Relies on / affects

- **ADR-005:** a new migration; the deployed receipt-details migration is not
  edited.
- **ADR-006 §3, §5:** the purchase's program and the program's rate are side
  tables keyed by their owner, not nullable columns; dropping the discount name
  removes a column rather than adding a nullable one.
- **ADR-006 §2, §7:** natural keys and `FD:` lines for the new tables; the
  discount's currency discriminator is unchanged.
- **ADR-007:** the new function runs SERIALIZABLE; the app retries on 40001 as
  its other calls do.
- **ADR-008:** every new identifier is English (`purchase_discount_program`,
  `discount_program_rate`, `rate`, `save_discount_program`) apart from the
  existing `購入_id`. No glossary row is needed. The UI words 「割引プラン」 and
  「新しいプラン…」 are labels, not schema identifiers.
- **receipt-details design D4 and D13:** superseded where they record a name per
  discount, link programs per discount, and keep programs in Studio.
- **docs/domain:** none (再販制度 is background only).

## Non-goals

- Several programs in one purchase (design D4).
- Fees in the app: recording, changing or listing `discount_program_fee` rows;
  the $25 Kinokuniya fee is already recorded (a follow-up issue, if the owner
  wants one).
- Deleting or retiring a program, and editing a program's notes.
- Showing `discount_program_savings` in the app.
- A purchase's program set by `receipts:record`: no transcribed receipt has a
  discount.
- Renaming `discount_program` to "plan" in the schema: "plan" is the UI's word.
- Points programs (receipt-details Q12).
