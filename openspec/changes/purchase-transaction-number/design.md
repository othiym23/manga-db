# Design: purchase-transaction-number

**Gate 1 approved 2026-12-19** (comment on #316; answers recorded in
`proposal.md`, "Gate 1 (owner, 2026-12-19)"). The Gate 2 design was first
written 2026-12-19 on `main` at `cb48ce0` (after #306 receipt-details, #308 and
#313), and the owner answered its design calls that day (the section "Owner's
answers to the design calls (2026-12-19)" below); Gate 2 itself was never asked.

**Revised 2026-12-20** on `main` at `4b82a1ac`, for Gates 2 and 3 together on
the light path (docs/workflow.md, "The light path"): `tasks.md` is the plan, and
there is no `plan.md`. What changed on `main` since the first draft:

- **discount-plan** (#341; PRs #348, #352; still active in
  `openspec/changes/discount-plan/`): one discount program per purchase
  (`purchase_discount_program`), a program's rate (`discount_program_rate`),
  `purchase_line_discount.name` dropped, `record_purchase` gaining
  `discount_program_id integer DEFAULT NULL`, and `save_discount_program` with a
  plan editor on the 会計 board (name, rate, stores as checkboxes). Follow-ups
  #344 (a plan's fees and notes in the app) and #345. Read: its design D1–D6 and
  `supabase/migrations/20261221000200_discount_plan.sql`.
- **The tax fix, in flight and unmerged:** adds `purchase_tax.rate_calculated`,
  reads an optional `rate_calculated` in `record_purchase`'s `taxes` payload,
  and shows a "recorded" confirmation on the board. Its migration is expected
  near `20261221000300`. **This design assumes it lands first** (see "Ordering
  with the tax fix, discount-plan and receipt-details").
- **shop-adds-polish, settle-kept-adds, pwa-theme-and-icons and
  private-app-icons** are archived. `button.primary`, `--muted` and `--error`
  now exist in `app/shop/shop.css` (`:9-11`, `:113`).
- **The board's head was relaid** for a phone (discount-plan, "Layout fix after
  deploy", 2026-12-20): the store has a row of its own, then 日時 and 通貨 share
  a row, then the 「割引プラン」 row (`app/shop/shop.css:519-560`).
- **The owner, during the smoke test on 2026-12-20:** "there's no way to enter
  the transaction number on the current form". The owner wants this change
  before the trip (milestone due 2026-12-24).

Inputs re-read for this revision: `proposal.md`, the spec deltas in this folder,
issue #316 with its comments, discount-plan's proposal, design and tasks, its
migration, `app/shop/` (`cart.js`, `app.js`, `receipt.js`, `sync.js`,
`cache.js`, `index.html`, `shop.css`, `i18n.js`, `isbn.js`),
`scripts/receipts/record.py`, `supabase/tests/300_purchases.test.sql`,
`tests/deploy/test_shop_stack.py`, `tests/receipts/test_record.py`,
`deploy/README.md` (step 19 is the last) and `openspec/specs/`.

Each decision says who made it:

- **owner, 2026-12-19:** answered at Gate 1, or to the first draft's design
  calls;
- **design call:** made while writing this design. The ones the owner must
  answer are under "Design calls for Gate 2" at the end.

## Owner decisions carried in (owner, 2026-12-19)

- The field is 「レシート番号（任意）」 / "Receipt no. (optional)". JPRO has no
  term; PayPay's merchant help uses 「レシート番号」 for the register's number.
- `record_purchase` cleans the number: NFKC, trimmed (full-width spaces too),
  blank is none. Free text, no format check, leading zeros kept.
- The same number at the same store at another time is recorded. The board asks
  「会員番号ではありませんか？」 when the receipt number equals the member
  number of a discount program covering the store, offline too, because the
  owner confuses the two on Kinokuniya receipts. How the member number is
  entered was left to this design. _Premise changed 2026-12-20:_ discount-plan
  gives each purchase one plan, defaulting to the store's program; D9 checks
  against that plan (design call G2).
- The clash notice: with no number, ask for the receipt's number, or else other
  seconds; with a number, say this receipt may be recorded already. The board
  holds time and number together.
- `receipts:record` passes the transcription's number.
- No number in the purchase's label.

## Schema at a glance

One migration, `<timestamp>_purchase_transaction_number.sql`, whose timestamp
sorts **after the tax fix's** (expected `20261221000300`; so `20261221000400` or
later). Names in **bold** are new.

| Object                               | Kind     | Key / notes                                                                      |
| ------------------------------------ | -------- | -------------------------------------------------------------------------------- |
| **`clean_printed_number(text)`**     | function | NFKC, then trim; blank is NULL. IMMUTABLE STRICT (D2)                            |
| `record_purchase`                    | function | dropped and created with `store_transaction_id text DEFAULT NULL`, last (D1)     |
| **`discount_program_member_number`** | table    | PK `discount_program_id` → `discount_program`; `member_number` (D4)              |
| **`clean_member_number`**            | trigger  | BEFORE INSERT OR UPDATE: cleans `member_number` (D4)                             |
| `save_discount_program`              | function | dropped and created with `member_number text DEFAULT NULL`, last (D6, design G1) |

No table, column or constraint of 購入 changes: `購入_natural_key` is already
`UNIQUE NULLS NOT DISTINCT (小売店_id, purchased_at, store_transaction_id)`
(`20261206000700_deferred_domains.sql:339-371`). The first draft's
`set_member_number(integer, text)` is gone with D6's revision.

## Decisions

### D1. `record_purchase`: DROP and CREATE, the number last (design call)

- **Choice:** the migration drops the signature the tax fix leaves and creates
  the function again with one more argument,
  `store_transaction_id text DEFAULT NULL`, last. On `main` today the signature
  is discount-plan's 15 arguments:
  `op_id, 小売店_id, purchased_at, currency, lines, total, taxes, prices_exclude_tax, tax_free, past_receipt, new_store_english_name, new_store_japanese_name, new_store_location, new_store_country, discount_program_id`
  _(Rebase, 2026-12-20: the tax fix added `brought_home` 16th; the new function
  has 17. See "Rebased onto `main`" at the end.)_
  (`20261221000200_discount_plan.sql:171-195`). The tax fix reads
  `rate_calculated` inside the `taxes` JSON, so it is expected to keep those 15
  arguments; the first task reads its migration and uses whatever signature it
  leaves. The new one has 17 (rebase).
- **The body is the tax fix's,** copied whole, with three changes: a declared
  `v_number text := clean_printed_number(record_purchase.store_transaction_id)`,
  `store_transaction_id` in the 購入 insert's column list, and `v_number` in its
  values (today `20261221000200_discount_plan.sql:318-330`). The replay check
  (step 1, `:243-250`) stays first, so a replay with a number still returns the
  first call's 購入 before reading anything. The `purchase_op` row is still
  inserted before the 購入, so a concurrent replay is 40001, not 23505 (#245).
- **COMMENT, REVOKE and GRANT** (today `:669-716`, `:797-806`) are written again
  for the new signature: the tax fix's comment, plus one sentence:
  "store_transaction_id, the receipt's transaction number, is cleaned by
  clean_printed_number (NFKC, trimmed, blank is none) and stored on the 購入;
  23505 on 購入_natural_key is the same store, time and number, no number
  matching no number (ADR-006 §2, §4)". Grants: EXECUTE to `authenticated` only,
  revoked from PUBLIC, `anon`, `service_role` and `discovery_worker`, as today.
- **Why DROP, not CREATE OR REPLACE:** an added argument changes the function's
  identity, so CREATE OR REPLACE would make a second overload beside the first.
  Both overloads accept a call that names only the old arguments, because the
  new one's last argument has a default. Postgres refuses such a named call as
  ambiguous (42725), and PostgREST, which resolves an RPC by its argument names,
  refuses it as PGRST203. Every caller that sends no number would break.
  `deploy:migrate` runs each file in one transaction
  (`scripts/deploy/migrate.py:10`, `:85`), so no request sees the function
  missing between the DROP and the CREATE. discount-plan D6 made the same choice
  for the same reason.
- **Why last, with a default:** a call without the argument behaves as today.
  That covers the board's queued payloads (with or without
  `discount_program_id`), `receipts:record` before its change, the pgTAP calls
  by name, the positional call in `tests/receipts/test_record.py:113`, and the
  migration tests (`tests/load/test_receipt_details_migration.py:174`,
  `tests/load/test_discount_plan_migration.py:40`), which call earlier versions.
- **Name:** `store_transaction_id`, the column's own name, English as the column
  is (ADR-008 rule 4; the glossary has no row for the term, and Gate 1 kept the
  column as it is).
- **Inside the body** the argument is always written
  `record_purchase.store_transaction_id`. Unqualified, it would clash with the
  column name in any query (plpgsql's `variable_conflict = error`); the body
  already qualifies `小売店_id` and `discount_program_id` this way.
- **Rejected:** CREATE OR REPLACE (the overload ambiguity above); a separate
  `record_purchase_numbered` function (two functions with one body to keep in
  step, and the client choosing between them); an UPDATE after the insert, as
  `receipts:record` does today (the insert itself is what clashes).

### D2. One cleaning rule: `clean_printed_number(text)` (design call)

```sql
CREATE FUNCTION clean_printed_number(raw text)
RETURNS text
LANGUAGE sql
IMMUTABLE STRICT
AS $$ SELECT nullif(btrim(normalize(raw, NFKC), E' \t\r\n'), '') $$;
```

- **NFKC first, then trim.** NFKC turns U+3000 (the full-width space), U+00A0
  and the spaces U+2000 to U+200A into U+0020, so after it the trim needs only
  space, tab, CR and LF. Full-width digits and letters become ASCII
  (「０１２３」 → `0123`). Spaces inside the number are kept.
- **Used by** `record_purchase` (D1), the member-number trigger (D4),
  `save_discount_program` (D6) and `receipts:record`'s `_holder` (D10), so every
  path cleans one way. `isbn_normalize` (`20261206000000_foundation.sql:45-82`)
  is the precedent for NFKC in an IMMUTABLE function.
- **The app's copy** is `cleanReceiptNumber` in `app/shop/receipt.js`: NFKC,
  then a regular expression that strips only space, tab, CR and LF from both
  ends; an empty result is `null`. Not `String.prototype.trim()`: it also
  removes U+FEFF and U+0085, which the server keeps, and the two must agree
  exactly, because the board's hold (D8) compares the cleaned number with the
  refused one. A shared case file pins them together (D12).
- **Granted** EXECUTE to `authenticated` (record_purchase and
  save_discount_program run as their caller), revoked from PUBLIC and `anon`.
- **Rejected:** cleaning on the board only (receipts:record and #291's page
  would each need their own); the existing store-name trim,
  `btrim(…, E' \t\r\n' || chr(12288))`, without NFKC (Gate 1 answer 2 asks for
  NFKC).

### D3. What the 会計 board sends (owner, 2026-12-19; field details: design call)

- **The payload** is discount-plan's, plus the tax fix's optional
  `rate_calculated`, plus the number when there is one: `小売店_id` (or the four
  `new_store_*`), `purchased_at`, `currency`, `lines`, `total`,
  `taxes: [{rate, tax, rate_calculated?}]`, `prices_exclude_tax`, `tax_free`,
  `discount_program_id` (null for none), and **`store_transaction_id` only when
  the cleaned number is not null** (`readAll`, `cart.js:676-728`). A purchase
  without a number is exactly today's payload. The board sends the cleaned
  number, so the pending list shows what the server will store; the server
  cleans it again, which changes nothing.
- **The field** is a `<label>` in `.board-head` (`app/shop/index.html:268-296`)
  after 通貨 and before the 「割引プラン」 row: an input named
  `store_transaction_id`, `inputmode="numeric"` (the number pad, owner answer
  4), `maxlength="40"`, `autocomplete="off"`, under a label span
  `data-i18n="receiptNumber"`. Since 2026-12-20 the head's grid gives the store
  a row, then 日時 and 通貨 share one (`shop.css:519-533`); a third control in
  that row would squeeze the time on a 390 px phone, which is what the layout
  fix removed. So the field takes **a row of its own** (`grid-column: 1 / -1`),
  under 日時 and 通貨. Its `name` has no "name" in it, so iOS offers no AutoFill
  Contact (discount-plan's layout fix).
- **Blank after a purchase:** `resetBoard` (`cart.js:380-399`) empties it. It
  has no `data-touch` and is not in `prefillBoard` or `rememberBoard`, so it is
  never prefilled or remembered per store. The tax fix's "recorded" confirmation
  appears after the same reset; it does not touch the field.
- **「ボードに戻す」** puts it back: `restoreBoard` (`cart.js:433-460`) sets the
  field from `payload.store_transaction_id`, blank when absent. `backToBoard`'s
  "is the owner typing?" test (`app.js:1166-1178`) also counts a non-blank
  number, so a number being typed is not replaced without the existing confirm.
- **The receipts lists show it:** `receiptNodes` (`app.js:1056-1088`) writes the
  head line as store, time and 「No. 0123」 when the payload has a number,
  before the plan's name (`app.js:1082-1083`), in both the pending list and the
  attention list. 「No.」 is what receipts print, and reads the same in both
  languages.

### D4. The member-number side table (owner, 2026-12-19; name: design call)

```sql
CREATE TABLE discount_program_member_number (
    discount_program_id integer PRIMARY KEY REFERENCES discount_program (id) ON DELETE RESTRICT,
    member_number text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT discount_program_member_number_member_number_check CHECK (member_number <> '')
);
```

- **A side table keyed by the program** (ADR-006 §3): a program without a member
  number has no row, never a NULL. The key is the natural key (no surrogate).
  `member_number` is not unique: one card may serve two programs. This is the
  same shape discount-plan chose for `discount_program_rate` (its D2), which
  confirms the choice: one plan, one optional fact, one side table.
- **COMMENT ON TABLE:** "The owner's member number for a discount program, as
  printed on the member card; a program without one has no row. Saved with the
  program by save_discount_program; the 会計 board asks when a receipt number
  matches the purchase's plan's (ADR-006 §3; spec catalog/purchases)", then
  `FD: discount_program_id -> member_number`, as `discount_program_rate`
  declares its one column (`20261221000200_discount_plan.sql:39-43`).
- **Cleaning by trigger:** BEFORE INSERT OR UPDATE OF `member_number`,
  `clean_member_number` sets the column to `clean_printed_number` of itself; a
  blank number becomes NULL and is refused by NOT NULL (23502). The precedent is
  `normalize_体現形_isbn` (`20261206000100_collection_model.sql:423-429`). A
  trigger rather than a CHECK that the value is already clean, so a number typed
  in Studio in full-width digits is cleaned, not refused. The CHECK on `''`
  stays as a guard should the trigger ever be dropped. Plus the usual
  `set_discount_program_member_number_modified_at` trigger.
- **Name:** English (ADR-008 rule 4). The glossary has no row for 会員番号 or
  for a member program, and the parent table is `discount_program`, whose other
  side table is `discount_program_rate`.
- **Grants:** REVOKE ALL from `anon`, `authenticated` and `discovery_worker`,
  then SELECT, INSERT, UPDATE, DELETE to `authenticated` (save_discount_program
  runs as its caller), as discount-plan does for `discount_program_rate`
  (`:791-793`). No RLS, like `discount_program`: `authenticated` is the owner at
  aal2 (`20261206001400_api_access.sql:87-113`).
- **Rejected:** a nullable `member_number` column on `discount_program` (ADR-006
  §3: a missing fact is a missing row; discount-plan rejected the same for the
  rate); a member number per store (the card belongs to the program, and the
  program already lists its stores).

### D5. The snapshot carries member numbers (design call)

- `app/shop/cache.js` adds a source `discount_program_member_number`
  (`select: "*"`, ordered by `discount_program_id`) to `SNAPSHOT_SOURCES`,
  beside `discount_program`, `discount_program_rate` and
  `discount_program_store` (`cache.js:26-36`), and the comment above them names
  it. The board's caption (D6) and check (D9) read it by the board's plan id.
- `savePlan`'s refresh after a save (`cart.js:919`, `refreshSources([...])`)
  adds the new source, so a saved number is on the device at once.
- **As many rows as programs with a number** (one or two). The numbers are the
  owner's own and sit in the device's IndexedDB with the rest of the snapshot.
- **Rejected:** embedding the numbers in the `discount_program` source (changes
  a row shape the plan menu and editor already read); a view (a new object for a
  lookup by id the device does in a line).

### D6. Where the owner enters a member number: the plan editor (design call G1)

The first draft (2026-12-19) put a member-number line and its own sheet on the
board, queued offline as a new outbox kind, because programs were then entered
only in Studio and the board had no plan UI; the owner chose that, "(a) on the
会計 board". discount-plan (approved 2026-12-20) has since put a plan editor on
the same board, for a plan's name, rate and stores. The member number is one
more fact of the plan, so this revision **recommends entering it in that
editor** (G1 (a)). It is still on the 会計 board, where the owner chose it, and
the plan row shows it beside the receipt number field.

- **The editor** (`#plan-form`, `index.html:300-323`) gains a label after the
  rate: `<span data-i18n="memberNumber">会員番号（任意）</span>` and an input
  named `plan_member`, `inputmode="numeric"` (owner answer 4), `maxlength="40"`,
  `autocomplete="off"`, with the hint 「空欄で保存すると削除」
  under it. `openPlanForm` (`cart.js:825-855`) fills it from the snapshot;
  `savePlan` (`cart.js:869-920`) sends `member_number` through
  `cleanReceiptNumber` (null when blank).
- **The save** is discount-plan's one call, online only, with one more argument:
  `save_discount_program(program_id integer, name text, rate numeric, store_ids integer[], member_number text DEFAULT NULL)`.
  The migration drops the 4-argument signature
  (`20261221000200_discount_plan.sql:718`) and creates the 5-argument one with
  the same body, plus: the number through `clean_printed_number`; NULL (or
  blank) deletes the program's row; otherwise
  `INSERT … ON CONFLICT ON CONSTRAINT discount_program_member_number_pkey DO UPDATE … WHERE x.member_number IS DISTINCT FROM excluded.member_number`,
  so saving the same values again still writes nothing. NULL clears it, exactly
  as a NULL rate removes the rate, so the editor sends the whole plan each time.
  COMMENT (one more clause), REVOKE and GRANT written again, as for D1. Why
  DROP: as D1.
- **The board shows it:** under the plan menu, in the `.plan` row
  (`index.html:287-296`), a muted line 「会員番号 1234 5678」 for the chosen
  plan, hidden when the plan is none or has no number; `refreshBoard` redraws it
  when the plan changes. The owner sees the member number right under the
  receipt number field, which is what the first draft's line was for.
- **Offline:** as for the rest of the plan, the editor says the network is
  needed and saves nothing (discount-plan's "Saving a plan offline"). The number
  is set once, at home, before the trip; the check (D9) itself works offline.
- **What goes:** the first draft's `member` outbox kind, its `REPLAY` and
  `REAPPLY` entries, the `<dialog id="member-number">` sheet and
  `set_member_number`. `sync.js` is unchanged again, as the proposal said.
- **G1 (b), the first draft's D6,** is still buildable: a per-plan line on the
  board with its own sheet, queued offline through a `member` kind and
  `set_member_number`. About 1.25 h more, and a second place to edit one plan's
  facts.

### D7. Old payloads and the C8 path (design call)

- `translateQueuedPurchase` (`receipt.js:161-207`) now turns a yen-only payload
  into the receipt-details shape and an earlier named-discount payload into
  discount-plan's (`withPurchasePlan`). None of these carries a number, none is
  sent with one, and the server's default is NULL. **No change** to it or to
  `inNewShape` (`sync.js:75-79`). `restoreBoard` leaves the field blank for a
  payload without a number.
- With G1 (a) there is no new outbox kind.

### D8. The clash: notice and hold on time and number (owner, 2026-12-19; code: design call)

- **Telling the two clashes apart:** `isTimeClash` (`receipt.js:220-224`)
  becomes `clashKind(reason, payload)`: `null` unless `reason` is 23505 naming
  `購入_natural_key`; then `"numberClash"` when the payload has
  `store_transaction_id`, else `"timeClash"`. The 23505 message names only the
  constraint, so the refused payload decides. `attentionText` (`app.js:1011`)
  and `backToBoard` (`app.js:1231`, `:1240`) use it.
- **Texts** (`i18n.js:64`, `:250`), keeping #308's opening so both read as one
  family:
  - `timeClash`:
    「同じ店・同じ日時（秒まで）の購入がすでに記録されています。別のレシートなら、レシート番号を入力してください。番号がなければ、日時の秒を変えて記録してください。」
    / "A purchase at the same store and time (to the second) is already
    recorded. If this is another receipt, enter its receipt number; if it has
    none, change the time's seconds."
  - `numberClash` (new):
    「同じ店・同じ日時・同じレシート番号の購入がすでに記録されています。このレシートは記録済みかもしれません。」
    / "A purchase at the same store and time with the same receipt number is
    already recorded. This receipt may be recorded already."
- **The hold** (`cart.js:411-427`, checked in `readAll` at `:693-695`):
  `clashedTime` becomes `clashed`, holding the refused second and the cleaned
  number or null. `readAll` marks both `purchased_at` and the number field
  invalid when the board's second and cleaned number both equal it. Changing
  either releases it with no new event wiring, because the comparison runs on
  every redraw. Changing the store still clears it (`app.js:390`), as do
  `resetBoard` (`cart.js:397`) and `chooseBoardStore` (`:425`); `clearTimeClash`
  is renamed `clearClash`. `refreshBoard` sets `aria-invalid` on the number
  field as it does on the time; the existing `#board input[aria-invalid="true"]`
  rule (`shop.css:745`) draws it.
- **Rejected:** reading the number from the 23505 DETAIL: the payload already
  holds it, offline included.

### D9. The confirmation: 「会員番号ではありませんか？」 against the purchase's plan (owner, 2026-12-19; plan: design call G2)

- **Against what** (G2): the board's chosen plan (`form.plan`, which `readAll`
  sends as `discount_program_id`). Gate 1 said "a program covering the store";
  since discount-plan the board's plan defaults to the one program that covers
  the store (`storePlan`, `receipt.js:215-218`), so at Kinokuniya the plan is
  Kinokuniya's unless the owner changed it. Checking the chosen plan asks about
  the card the owner says they are using. With the plan set to none, or to a
  plan without a member number, there is no ask.
- **When:** in the board's submit handler (`app.js:604-622`), after `readBoard`
  and after `recording` is set and the button disabled, before `recordPurchase`:
  when the board has a number and a plan.
  `memberPlanFor(number, planId, members)` (pure, in `receipt.js`) returns the
  plan's member-number row when it matches, or null. It reads
  `discount_program_member_number` from the snapshot in IndexedDB, so it works
  offline. The tax fix's "recorded" confirmation comes after `recordPurchase` in
  the same handler; the dialog sits before it.
- **What matches** (owner answer 3): both numbers as `memberKey`: NFKC, upper
  case, white space and hyphens removed, with the separator set `isbn.js`
  already has (`isbn.js:8-14`: the ASCII hyphen, U+2010 to U+2015, U+2212,
  U+30FC and white space), exported from there. So 「12345678」, 「1234 5678」
  and 「1234-5678」 all match a member number stored as 「1234 5678」.
- **The dialog** (owner answer 2): a `<dialog id="member-check">` opened with
  `showModal`, reading 「会員番号ではありませんか？」 and below it
  「{plan} の会員番号と同じです。」. Two buttons in a `method="dialog"` form:
  「番号を直す」 (`button.primary`, autofocus, value `fix`) and 「このまま記録」
  (value `record`). Escape counts as `fix`. On `fix` the dialog closes, the
  number field is focused and selected, and nothing is queued; on `record` the
  handler goes on as today. Because `recording` is set before the dialog is
  awaited, a second tap meanwhile records nothing twice. `index.html` already
  has one `<dialog>` (`#full`, `:555`), whose styles it shares.
- **Why not `window.confirm`,** which the app uses elsewhere (`app.js:505`,
  `:526`, `:1178`): its buttons are OK and Cancel, and "OK" to "isn't this your
  member number?" reads as "yes, it is", the opposite of "record it".

### D10. `receipts:record` (owner, 2026-12-19)

- **`call_for`** (`scripts/receipts/record.py:383-438`) adds the transcription's
  `store_transaction_id` to the call (None when it has none, the same as the
  default).
- **`_copy_over`** (`record.py:505-532`) today sets the 購入's number to the
  receipt's, or else the replaced purchase's order id. Once the number goes in
  with the insert, that would overwrite the cleaned number with the
  transcription's raw text. It becomes `coalesce(store_transaction_id, …)` with
  the replaced purchases' first order id: the receipt's own number wins, and a
  loaded purchase's order id is still kept when the receipt has none (the
  reconciliation delta's last sentence).
- **`_holder`** (`record.py:535-552`) matches the number: the condition
  `b.store_transaction_id IS NULL` (`:540`) becomes
  `b.store_transaction_id IS NOT DISTINCT FROM clean_printed_number(%s)`, so the
  clashing 購入 is named whether it has a number or not, cleaned by the server's
  own rule. The refusal reads `same store, minute and number as {label}` when
  the receipt has a number, and stays `same store and minute as {label}` when it
  has none.

### D11. The Airtable purchases loader (note; unchanged)

`plan`'s minute offsets (`scripts/load/purchases.py:272-292`) count a minute as
taken when any 購入 at the store holds it (`:506-513`), whatever its number. A
numbered board purchase at noon therefore moves an unnumbered loaded purchase to
12:01, though the key would allow both. That is harmless (a minute of a noon
placeholder), and changing it would move loaded purchases' sticky minutes for no
gain. Left as it is; the proposal's non-goals already exclude the loader.

### D12. Tests (each carries its weight)

**pgTAP, `supabase/tests/300_purchases.test.sql`** (its world exists; the plan
count, `SELECT plan(…)` at `:4`, rises), in a section "Transaction numbers":

1. `has_function` for the 17-argument `record_purchase` and the 5-argument
   `save_discount_program`, `hasnt_function` for the 16- and 4-argument ones;
   `anon` has no EXECUTE on either or on `clean_printed_number`.
2. Two calls at one store and second, numbered `0123` and `0124`: two 購入.
3. One without a number, then `0124` at the same second: both, the first NULL.
4. `0123` twice under different op ids: 23505 on `購入_natural_key`, and a count
   shows nothing of the second written. (The existing no-number clash,
   `:883-894`, stays and covers "No number, same second".)
5. Two full-width spaces: NULL. 「 ０１２３ 」, with U+3000 around: `0123`.
6. `0123` on 2026-12-27 and on 2026-12-28 at one store: both.
7. `0123` twice under one op id: one 購入, and both calls return its id.
8. `save_discount_program` with member number 「１２３４ ５６７８」 (U+3000
   inside) reads `1234 5678`; saved again unchanged, `modified_at` is unchanged;
   saved with NULL, the row is gone; a direct INSERT in full-width digits is
   cleaned by the trigger; a program never given one has no row. The existing
   4-argument named calls in discount-plan's cases still resolve (they pass by
   running).

**Shared cleaning cases, `tests/printed_number_cases.json`** (beside
`tests/store_name_cases.json`, the precedent): about ten `[input, expected]`
pairs (U+3000 around and inside, U+00A0, a tab, full-width digits and letters, a
hyphen, leading zeros, all blank, empty). They run through `cleanReceiptNumber`
in `tests/app/test_shop_receipt.py`'s one bun process, and through
`clean_printed_number` in one query by one test in
`tests/receipts/test_record.py`, which already has `migrated_db`. This is the
cheapest proof that board and server clean alike, which D8's hold relies on.

**bun, `tests/app/test_shop_receipt.py` `CASES`** (no new process): `memberKey`
(the three spellings equal; letters upper-cased); `memberPlanFor` (the chosen
plan's number matches; another plan's number, no plan, or a plan without a
member number, null); `clashKind` (the natural key with and without a number,
`purchase_op_pkey`, another code).

**pytest, `tests/receipts/test_record.py`:**
`test_same_store_and_minute_refused` (`:369-399`) is extended in its own world,
with three record runs:

1. As today: the inserted 購入 and the Animate receipt have no number; refused,
   naming the 購入 ("The same minute without numbers").
2. Both numbered `0012` (the receipt in the test's copy of `receipts.csv`):
   refused, naming the 購入 with "number" ("A numbered receipt clashes").
3. The inserted 購入 renumbered `0011`: the receipt records, with `0012` ("Two
   receipts in one minute", the first being the inserted 購入 rather than a
   second transcription, which would need a second receipt's line files).

Task 4.1 checks first whether editing the transcription between runs makes the
record run skip it as changed since the review; if so, the test re-runs the
review before run 2.

**WebKit, assertions added to existing stack tests** (no new world):

- `test_checkout_offline_once` (`:1704`): the first offline purchase gets the
  number 「 ０１２３」; the pending list shows 「No. 0123」; the field is blank
  after recording; once sent, its 購入 has `0123`, and the second purchase
  (blank) and the old queued one have NULL.
- `test_attention_dismiss` (`:1437`): the existing unnumbered clash item's text
  asks for the number; after 「ボードに戻す」, typing `0124` releases the hold
  (`aria-invalid` false, 購入を記録 enabled) without touching the time. One more
  injected item with `store_transaction_id` `0123` and the same reason: its text
  says the receipt may be recorded already; after 「ボードに戻す」 both fields
  are invalid, and changing the number releases them.
- `test_checkout_dollar_receipt` (`:1820`, the program at a US store, inserted
  in its setup): the setup also inserts the program's member number in
  full-width digits, 「１２３４ ５６７８」 (so the trigger's cleaning is seen by
  the app). With the store's plan chosen, the plan row shows 1234 5678. Offline
  (`set_offline`), typing `12345678` and 購入を記録 opens the dialog;
  「番号を直す」 leaves the pending count as it was and focuses the field. Back
  online, the field cleared, the existing receipt records without a number. At
  the Japan store (plan none), a number records with no dialog: the bag purchase
  at 15:00:00 is numbered `0123`, and a twin bag at the same second numbered
  `0124`; both record.
- `test_plan_form` (`:2081`): the editor's member number: 「１２３４ ５６７８」
  saved, the database reads `1234 5678`, the plan row shows it, 「編集」 shows
  it again; cleared and saved, the row is gone and the plan row shows none. Its
  existing `_assert_board_fits` (`:2040-2080`: controls inside their fieldset
  and nothing wider than the viewport at 320 and 390 px, and no `name` attribute
  containing "name") then covers the new input and the board head's new row with
  no new assertion.
- `test_language_toggle` (`:670`): the receipt number field's label in English.

**Not added:** a WebKit test per scenario or a second stack world; any loader
test (unchanged).

### D13. Deploy

A new `deploy/README.md` step, **the step after the tax fix's** (step 19,
"Discount plans", is the last on `main`; the tax fix may take 20), titled
"Receipt numbers". Every command one line.

1. Mac: `mise run deploy:migrate -- --dry-run`, then the real run, over
   `deploy:tunnel` (as step 19 items 1 and 2 show). Expected: the
   `…_purchase_transaction_number.sql` file listed, then applied.
2. Mac: `mise run deploy:sync` (it runs `deploy:stage-apps` first); the shop's
   new `sw.js` `VERSION` reaches the phone on its next launch. No worker
   rebuild: nothing in `scripts/discover/` changes.
3. Owner, on the phone, online: 会計 → Kinokuniya SF → 「編集」 → 会員番号 →
   保存. The plan row shows the number.
4. Then a receipt with its number on the board, as the smoke test asked
   (2026-12-20).

**Order: migration first, as the owner chose (answer 5).** Updated before the
migration, the app would fail its snapshot refresh on the missing
`discount_program_member_number` (PGRST205; `refreshSnapshot`,
`cache.js:99-112`, writes all sources or none), show オフライン and send
nothing; a numbered purchase would be PGRST202, which `classifyError` keeps
(`sync.js:43-47`, `:48-61`). Nothing is lost or refused, and running the
migration releases it. Both steps run from the Mac in the README's order.

## D14. Spec deltas edited by this design

Validated with
`mise exec -- openspec validate purchase-transaction-number --strict`. Every
delta is ADDED; none modifies a requirement on `main`, so none carries `main`'s
text.

**2026-12-19 (first draft):**

- **client/shopping-pwa, "The board asks when the receipt number is a member
  number":** "equal" reworded to compare "cleaned as the server cleans them, in
  upper case, without white space or hyphens", which its own scenario needs (D9,
  owner answer 3).
- **client/shopping-pwa, a requirement for entering the member number in the
  app** (D6), and **catalog/purchases, "A discount program may record the
  owner's member number":** a blank member number removes it.

**2026-12-20 (this revision):**

- **client/shopping-pwa, "The 会計 board takes the receipt's number":** "beside
  the date and time" becomes "under the date and time": the head's layout fix
  put the field on a row of its own (D3).
- **client/shopping-pwa, "The board asks when the receipt number is a member
  number":** compared against the purchase's discount plan, not every program
  covering the store (D9, G2); scenarios reworded to the plan; "A store without
  a member number" becomes "No plan, or a plan without a member number".
- **client/shopping-pwa, "The owner records a member number in the app"** is
  renamed "A plan's member number is entered with the plan" and rewritten for
  the plan editor, online (D6, G1 (a)); its scenarios are "Entered in the plan
  editor" and "Cleared". With G1 (b) it returns to the first draft's text.
- **catalog/purchases, "A discount program may record the owner's member
  number":** saved with the program by the function that saves a program
  (discount-plan's "Discount programs and their fees"), saving none removes it.
- **Not edited:** `proposal.md` (the Gate 1 record). Its Impact line that
  `sync.js` is unchanged holds again with G1 (a); its deploy expectation is
  corrected in D13.

## Open findings on files this change touches

Searched 2026-12-19 with
`gh issue list -R othiym23/manga-db --state open --search '"<file>" in:title,body'`
for `cart.js`, `receipt.js`, `sync.js`, `app.js`, `i18n.js`, `cache.js`,
`index.html`, `shop.css`, `record_purchase`, `record.py`, `discount_program`,
`300_purchases`, `test_shop_stack`, `test_record`, `test_shop_receipt`,
`store_transaction_id`, `deploy/README` and `restoreBoard`. Not re-run for this
revision (it read only #316); task 1.1 was to re-run it before code, and could
not (see "Rebased onto `main`").

- **#295** (flaky `test_cart_undo_restores_status`): **left open.** The cart
  toggle, which this change does not touch.
- **#314** (a sync pass skipped as `busy` is not retried): **left open.** A
  numbered purchase waits for the next trigger like any other write.
- **#291** (a `/receipts/` page): **left open;** it would pass the number this
  change adds.
- **#114** (default EXECUTE on new functions): **left open.** The new and
  recreated functions grant explicitly.
- **#281, #282** match `deploy/README` only, and are unrelated.
- **#276, #272** were closed by pwa-theme-and-icons and private-app-icons, both
  archived.
- **From discount-plan's search (2026-12-20):** #330 (sync passes), #328 and
  #333 (layout), left open there and here; **#344** (a plan's fees and notes in
  the app) will add fields to the same plan editor as D6, and either order
  works: each adds a label to `#plan-form` and an argument to
  `save_discount_program`, so the second rebases.

## Ordering with the tax fix, discount-plan and receipt-details

- **The tax fix merges first** (assumed). This change's migration sorts after
  its migration (expected `20261221000300`), copies its `record_purchase` body
  and comment, and drops the signature it leaves (expected discount-plan's 15
  arguments). Its "recorded" confirmation and this change's dialog both edit the
  board's submit handler (`app.js:604-622`) and `resetBoard`; this change
  rebases onto it. If this change were to merge first instead, the tax fix would
  rebase the same way: the second one copies the first one's body.
- **discount-plan is merged and deployed, not archived.** Its
  `save_discount_program` is dropped and recreated here (D6).
- **Archive order:** receipt-details, then discount-plan, then this change.
  `ingestion/receipt-reconciliation` is a new capability in receipt-details, not
  yet in `openspec/specs/`, and this change's member-number requirement leans on
  discount-plan's "Discount programs and their fees". This change's deltas are
  all ADDED, so they rewrite none of those changes' MODIFIED text.

## Risks

- **A stuck app if the deploy order is reversed** (D13): the README's order; the
  owner chose to rely on it (answer 5).
- **The member check can fire on a real receipt number** that equals the member
  number. The owner taps 「このまま記録」, and nothing else changes.
- **A plan chosen by hand that is not the card in use** gets no check (G2). The
  plan defaults to the store's, so this needs a deliberate change of plan.
- **A phone still on the old app** that saves a plan after the migration calls
  `save_discount_program` without the member number, which clears it (NULL
  clears, D6). The shop updates itself on launch, and plans are edited rarely;
  if it happens, the plan row shows no number and it is entered again.
- **The number pad** (owner answer 4) cannot type a hyphen or a letter: a
  receipt printing 「0001-0234」 is entered as 「00010234」, which still tells
  two receipts apart. Transcriptions keep the hyphen.

## Size

By the real work, after the gate, by `tasks.md` group (each group's tests
included):

| Part                                                                                | Estimate   |
| ----------------------------------------------------------------------------------- | ---------- |
| 1. Rebase onto the tax fix, read its migration, re-run the findings search          | 0.25 h     |
| 2. pgTAP; migration (cleaning, two functions recreated, side table, triggers); dump | 1.75 h     |
| 3. `receipt.js` helpers, the case file, bun cases, the SQL case test                | 0.5 h      |
| 4. `record.py` and its test                                                         | 0.5 h      |
| 5. The board's field, hold, notices and lists, with three stack tests' assertions   | 1.5 h      |
| 6. Plan editor field, plan-row caption, snapshot source, dialog, two stack tests    | 1.25 h     |
| 7. README step, full verification (one `check:stack` run)                           | 0.5 h      |
| **Total**                                                                           | **6.25 h** |

With G1 (b), about 1.25 h more (the sheet, the `member` kind and its replay,
`set_member_number`, and their tests).

## Scenario → test plan

| Delta, scenario                                                    | Test                                                |
| ------------------------------------------------------------------ | --------------------------------------------------- |
| purchases: Two receipts in one second, numbered                    | pgTAP 2                                             |
| purchases: One numbered, one not                                   | pgTAP 3                                             |
| purchases: The same number twice                                   | pgTAP 4                                             |
| purchases: No number, same second                                  | pgTAP, existing (`300_purchases:883-894`)           |
| purchases: A blank number is none; Full-width digits               | pgTAP 5; case file (bun and SQL)                    |
| purchases: The same number on another day                          | pgTAP 6                                             |
| purchases: Replayed with a number                                  | pgTAP 7                                             |
| purchases: A member number is recorded; without one; blank removes | pgTAP 8                                             |
| shopping-pwa: Two receipts in one second                           | `test_checkout_dollar_receipt` (Japan store twin)   |
| shopping-pwa: No number given                                      | `test_checkout_offline_once`                        |
| shopping-pwa: Numbered offline                                     | `test_checkout_offline_once`                        |
| shopping-pwa: A clash with no number, then numbered                | `test_attention_dismiss`; bun `clashKind`           |
| shopping-pwa: A clash with the same number                         | `test_attention_dismiss`; bun `clashKind`           |
| shopping-pwa: Old queued purchase                                  | `test_checkout_offline_once` (its old payload)      |
| shopping-pwa: Label in English                                     | `test_language_toggle`                              |
| shopping-pwa: The member number typed as the receipt number        | `test_checkout_dollar_receipt`; bun `memberKey`     |
| shopping-pwa: Corrected                                            | `test_checkout_dollar_receipt`                      |
| shopping-pwa: No plan, or a plan without a member number           | `test_checkout_dollar_receipt`; bun `memberPlanFor` |
| shopping-pwa: Offline (the check)                                  | `test_checkout_dollar_receipt` (offline part)       |
| shopping-pwa: Entered in the plan editor; Cleared                  | `test_plan_form`; pgTAP 8                           |
| reconciliation: Two receipts in one minute                         | `test_same_store_and_minute_refused`, run 3         |
| reconciliation: The same minute without numbers                    | `test_same_store_and_minute_refused`, run 1         |
| reconciliation: A numbered receipt clashes                         | `test_same_store_and_minute_refused`, run 2         |

## Scenario → test (implemented, 2026-12-20)

One row per `#### Scenario:` in the three deltas (27).

| Delta, scenario                                             | Test                                                                                                                           |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| purchases: Two receipts in one second, numbered             | pgTAP `300_purchases` "Two receipts in one second, numbered …" (2)                                                             |
| purchases: One numbered, one not                            | pgTAP "One numbered, one not …" (2)                                                                                            |
| purchases: The same number twice                            | pgTAP "The same number twice at one store and second: 23505 …", "… nothing of the second written"                              |
| purchases: No number, same second                           | pgTAP "record_purchase: same store and time is 23505 on 購入_natural_key" (existing)                                           |
| purchases: A blank number is none                           | pgTAP "Two full-width spaces are no number; …"; `test_clean_printed_number_cases`; bun `cleanReceiptNumber` cases              |
| purchases: Full-width digits                                | pgTAP "… 「　０１２３　」 is stored as 0123"; the same case file (bun and SQL)                                                 |
| purchases: The same number on another day                   | pgTAP "The same number on another day …" (2)                                                                                   |
| purchases: Replayed with a number                           | pgTAP "Replayed with a number: one 購入 numbered 0125, and both calls return its id"                                           |
| purchases: A member number is recorded                      | pgTAP "A member number is recorded: …", "… written directly is cleaned by the trigger …"                                       |
| purchases: A program without a member number                | pgTAP "A program without a member number: no row …"                                                                            |
| purchases: A blank member number removes it                 | pgTAP "A blank member number removes it …", "A blank member number written directly is refused …"                              |
| shopping-pwa: Two receipts in one second                    | `test_checkout_dollar_receipt` (the twin bag, 0123 and 0124 at 15:00:00)                                                       |
| shopping-pwa: No number given                               | `test_checkout_offline_once` (the second purchase, NULL; field blank after recording)                                          |
| shopping-pwa: Numbered offline                              | `test_checkout_offline_once` (「 ０１２３」, 「No. 0123」 waiting, `0123` stored once)                                         |
| shopping-pwa: A clash with no number, then numbered         | `test_attention_dismiss` (the unnumbered item; `0124` releases the hold); bun `clashKind no number`                            |
| shopping-pwa: A clash with the same number                  | `test_attention_dismiss` (the numbered item); bun `clashKind numbered`                                                         |
| shopping-pwa: Old queued purchase                           | `test_checkout_offline_once` (the injected old payload, NULL)                                                                  |
| shopping-pwa: Label in English                              | `test_language_toggle`                                                                                                         |
| shopping-pwa: The member number typed as the receipt number | `test_checkout_dollar_receipt` (`12345678` against 1234 5678); bun `memberKey`, `memberPlanFor` cases                          |
| shopping-pwa: Corrected                                     | `test_checkout_dollar_receipt` (「番号を直す」: nothing queued, field focused)                                                 |
| shopping-pwa: No plan, or a plan without a member number    | `test_checkout_dollar_receipt` (Japan store, no plan, no ask); bun `memberPlanFor no plan`, `… a plan without a member number` |
| shopping-pwa: Offline (the check)                           | `test_checkout_dollar_receipt` (asked with the context offline)                                                                |
| shopping-pwa: Entered in the plan editor                    | `test_plan_form` (saved cleaned, caption, 「編集」 shows it); the ask itself in `test_checkout_dollar_receipt`                 |
| shopping-pwa: Cleared                                       | `test_plan_form` (row gone, caption hidden); no ask without a row: bun `memberPlanFor a plan without a member number`          |
| reconciliation: Two receipts in one minute                  | `test_same_store_and_minute_refused`, run 3                                                                                    |
| reconciliation: The same minute without numbers             | `test_same_store_and_minute_refused`, run 1                                                                                    |
| reconciliation: A numbered receipt clashes                  | `test_same_store_and_minute_refused`, run 2                                                                                    |

## Design calls (first draft, 2026-12-19)

Made while writing the first draft; the owner answered them the same day (next
section). Kept as asked.

1. **How you enter your member number.** The confirmation needs the program's
   member number (Kinokuniya's, say). The program and its stores are entered in
   Studio once, as now.
   - (a) On the 会計 board. At a store a program covers, a line under the date
     reads 「Kinokuniya　会員番号 1234 5678　変更」 (or 「会員番号を登録」). Tap
     it, type the number, 保存. Works offline and is sent with the other writes;
     saving it blank removes it. **Recommended:** done at the till where you
     notice it, no Studio, and seeing the number on the board helps tell it from
     the receipt's.
   - (b) A 「会員カード」 button in the header, opening a list of every program
     with its number. The same saving, one more screen, away from the board.
   - (c) Studio for now, like the program itself: a table edit, and no way to
     fix it at the till. About 1.5 h less work.

2. **The confirmation's buttons.** When the receipt number matches the member
   number, the board asks 「会員番号ではありませんか？」.
   - (a) A small dialog with two labelled buttons, 「番号を直す」
     (highlighted) and 「このまま記録」. **Recommended:** each says what it
     does.
   - (b) The phone's own OK/Cancel box, like the app's other confirmations. "OK"
     to "isn't this your member number?" reads as "yes, it is", which here would
     have to mean "fix it": easy to tap the wrong one.

3. **What counts as "the same number".** Member cards print 「1234 5678」; you
   may type 「12345678」.
   - (a) Ignore spaces and hyphens (and full-width forms) when comparing.
     **Recommended:** the spec's own example needs it. This rewords the
     requirement, which said "equals".
   - (b) Exact match after the usual cleaning, and drop 「12345678」 from the
     example: typing it without the space would then never be caught.

4. **The keyboard for the receipt number** (and for the member number).
   - (a) The number pad. **Recommended:** fastest at the till, and digits alone
     tell two receipts apart. A hyphen or letter can't be typed, so
     「0001-0234」 is entered as 「00010234」.
   - (b) The full keyboard: anything printed can be typed, but you switch to
     digits every time.

5. **If the app is updated before the database.** A deploy runs the migration
   first, then copies the app. Done the other way round, the app would show
   オフライン and send nothing until the migration ran. Nothing would be lost.
   - (a) Rely on the order: both steps run from the Mac, in the README's order.
     **Recommended:** no extra code; the mistake is visible and harmless.
   - (b) Also make the app tolerate a missing member-number table (no
     confirmation until it exists), so other writes still go through. About 15
     minutes and a few lines, against a mistake the order already prevents.

## Owner's answers to the design calls (2026-12-19)

1. Member number entered on the 会計 board: (a).
2. The confirmation's buttons 「番号を直す」 / 「このまま記録」: recommendation
   accepted.
3. Ignore spaces and hyphens when comparing: recommendation accepted.
4. The number pad for both numbers: (a).
5. Rely on the deploy order (migration first): (a).

On the masked-number risk: the owner says Kinokuniya prints the member number
prominently on every receipt, "which is how I get confused", so the check is
worth having as designed.

**Where discount-plan (approved 2026-12-20) changed a premise:**

- **Answer 1** chose the board over Studio and over a header list, when the
  board had no plan UI and programs were Studio-only. The board now has a plan
  editor; G1 asks whether the number goes there (still on the 会計 board) or
  keeps its own line and sheet.
- **Answers 2 to 5** stand unchanged. Answer 4's number pad applies to the
  editor's member-number input too.
- **Gate 1 answer 4's** "a program covering the store" becomes the purchase's
  one plan (G2).

## Design calls for Gate 2

Only what the owner must answer. Everything else above follows from approved
answers or from discount-plan.

- **G1. Where the member number is entered** (D6).
  - (a) In the plan editor, beside name, rate and stores (「編集」 →
    会員番号（任意） → 保存), online like the rest of the plan; the plan row on
    the board shows it under the receipt number. **Recommended:** one place for
    a plan's facts, no second editor, no new outbox kind; set once at home.
  - (b) As answered on 2026-12-19: a line per plan on the board with its own
    sheet, saved offline through the outbox. About 1.25 h more.
- **G2. What the 「会員番号ではありませんか？」 check compares against** (D9).
  - (a) The purchase's chosen plan only. **Recommended:** the plan defaults to
    the store's program, so at Kinokuniya it is the Kinokuniya card; with the
    plan set to none there is no card in play, and no ask.
  - (b) Every program covering the store, as Gate 1 worded it, whatever plan is
    chosen. Catches a number typed after the plan was changed by hand, at the
    cost of asking about a card the purchase isn't using.

## Approval

Gates 2 and 3 approved by the owner on 2026-12-20, light path (design.md and
tasks.md together), with the recommended answers to the design calls:

- **G1:** the member number is entered in the plan editor, beside the name, rate
  and stores, and saved online with the plan.
- **G2:** the 「会員番号ではありませんか？」 check compares against the
  purchase's chosen plan only.

Implementation starts once the receipt-details tax fix is merged.

## Rebased onto `main` at `563249a8` (2026-12-20, implementation)

The branch was rebased onto `main` with the tax fix (receipt-details D23, D24,
migration `20261221000300_tax_rate_calculated.sql`), the scan follow-up (#361),
the 日時 width fix (#363) and #365 (board line order D29, one line layout D30,
the uncatalogued draw fix, `¥ JPY` / `$ USD`). The rebase had no conflicts in
the change folder. Decisions it changed:

- **D1: 17 arguments, not 16.** The tax fix added
  `brought_home boolean DEFAULT NULL` (D24) as `record_purchase`'s 16th
  argument, not only `rate_calculated` inside `taxes`. The migration drops that
  16-argument signature and creates the function with `store_transaction_id`
  17th, every earlier argument's name, order and default kept; the body is
  `20261221000300`'s, copied whole.
- **Migration name:** `20261221000400_purchase_transaction_number.sql`.
- **D13: README step 21,** after step 20 ("Tax rates, brought home and the
  recorded line").
- **Trigger function grants (D4):** `clean_member_number()` has EXECUTE revoked
  from every role, as `shop_add_isbn_normalize()` does (migration
  `20261211000400`'s rule); `000_harness` refuses an `anon` EXECUTE.
- **Open-findings search (task 1.1) not re-run:** the implementation session had
  no network beyond local Docker, so `gh` was not run. The 2026-12-19 list below
  stands unchecked.
