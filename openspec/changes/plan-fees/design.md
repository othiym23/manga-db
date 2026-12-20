# Design: plan-fees

Change issue: #344. Gate 1 approved by the owner on 2026-12-20, every answer as
recommended (proposal.md, "Gate 1 answers"). Gates 2 and 3 are presented
together: this design and `plan.md` are approved at once.

## Intent

The owner pays Kinokuniya $25 a year for a member card, and renews it at the
register. Today the fee goes in through Studio, which is a bridge, not a place
for remembered chores. This change lets the owner enter a plan's paid periods
and notes in the plan form, see when the membership runs out, and be told on
the 会計 board when the chosen plan has lapsed, without stopping the purchase.

**Goals.** Periods listed, added one year on, corrected and deleted in the plan
form; the plan's notes in the same form; a lapsed note on the board; all of it
readable offline.

**Non-goals** (Gate 1): deleting a plan (#345, Studio); savings against the fee
(#346); reminders; queuing plan edits offline; any change to `record_purchase`
or the outbox.

**Anti-goals.** A lapsed membership never blocks, asks about, or changes the
plan of a purchase. A stale device never deletes a period it has not seen. A
phone still running the previous app does not clear notes or periods when it
saves a plan.

## Approaches

Three ways to save the periods were weighed (stub question 1).

1. **Replace the set** with the plan's 「保存」: `save_discount_program` takes
   every period and replaces the program's rows, as it does for the stores. One
   button and one transaction. Rejected: a period absent from the set is
   deleted, so a phone whose snapshot predates a period saved on the Mac would
   delete it. It also cannot refuse "a period the program does not have" (spec
   scenario), since a missing period is simply added.
2. **A function per action** (add, change, delete), each period with its own
   save and delete buttons. Explicit and small, but the form would have two
   kinds of 「保存」, and saving the plan and two periods is three calls that
   can half-succeed.
3. **Explicit changes in the plan's one save** (chosen): `save_discount_program`
   gains `fee_changes jsonb`, a list of adds, changes and deletes, each change
   and delete naming the period by its original start. One button, one
   transaction, one 40001 retry, and nothing the device did not touch is
   written. A change or delete of a period the program does not have is refused,
   which also catches a stale device.

## Decisions

### D1. `save_discount_program` takes notes and fee changes (stub Q1, Q3)

DROP the five-argument function and CREATE it with two more arguments, both
`DEFAULT NULL`, last:

```sql
save_discount_program(program_id integer, name text, rate numeric,
    store_ids integer[], member_number text DEFAULT NULL,
    notes text DEFAULT NULL, fee_changes jsonb DEFAULT NULL) RETURNS integer
```

- **notes:** NULL leaves `discount_program.notes` unchanged; text trimmed of
  white space (U+3000 included, as the name is) is saved, and blank or white
  space only removes it (NULL in the column). The app always sends a string, so
  a cleared field removes the notes; the previous app sends no `notes`, so it
  leaves them (spec "An older app leaves the notes alone"). This differs from
  `member_number`, where NULL removes; the COMMENT says so. Rejected: an
  overload (PostgREST picks between overloads by argument names, and two
  functions whose defaults overlap are ambiguous to it) and a `keep_notes` flag
  (a third state for one field).
- **fee_changes:** NULL or `[]` changes no period, so the previous app leaves
  them alone. Otherwise a JSON array of objects, applied in one transaction:
  - add: `{"period_start", "period_end", "currency", "amount", "notes"?}`;
  - change: the same plus `"original_start"`, the start the device read;
  - delete: `{"original_start", "delete": true}`.
- **Checks before any write**, each refusal naming the entry by its index in
  `HINT` as `fee_changes[N]` (0-based) so the form can mark that period:
  - an `original_start` the program does not have, the same one twice, or an
    entry with neither shape: 22023;
  - `period_end` before `period_start`, an amount missing, not above 0, or with
    a fraction in yen: 23514 (the table's CHECKs stay as the backstop);
  - the resulting set has two periods sharing a day: 23P01, the message naming
    both periods' dates, the HINT the entry that brought the later one.
- **Applied** as: delete every row named by a change or delete, then insert
  every add and every change's new values. Deleting first means a set that is
  valid at the end is valid at every step, so the immediate exclusion constraint
  (D2) never refuses it midway, and a start date can move without updating the
  primary key in place. A change whose values equal the row's is skipped, so
  saving the same values writes nothing (spec). A changed period's `created_at`
  restarts; nothing reads it.
- A new program (program_id NULL) may carry adds; the form offers none (D5).
- SECURITY INVOKER, SERIALIZABLE as every writer; the app retries 40001
  (ADR-007). `authenticated` gets INSERT and DELETE on `discount_program_fee`
  (it has SELECT); it already has UPDATE on `discount_program`.

### D2. Overlap is refused by an exclusion constraint, and named by the function (stub Q2)

`CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions`, then on
`discount_program_fee`:

```sql
CONSTRAINT discount_program_fee_no_overlap EXCLUDE USING gist (
    discount_program_id WITH =, daterange(period_start, period_end, '[]') WITH &&)
```

- **Available:** `btree_gist.control` ships in `supabase/postgres:17.12.0.006`
  (checked 2026-12-20 in the local image). It is a trusted extension, so the
  migration role can create it; `check:stack` applies the migration through the
  real stack before deploy.
- **Harness:** the extension goes in `extensions`, not `public`, so "anon has no
  privilege in public" never sees its functions; `discount_program_fee` has a
  composite primary key, so the natural-key check does not apply; `manga.sql`
  dumps only `public` and `ingest`, so it gains the constraint and not the
  extension.
- **Why both:** the constraint guards every writer, Studio and SQL included; the
  function's own check (D1) runs first so the app can say which period.
  Rejected: the function check alone, which Studio writes bypass.
- **Existing rows:** euterpe holds one fee row (#253), so the constraint cannot
  fail to build; if it did, the migration rolls back whole.

### D3. "One year on" (stub Q4)

`nextPeriod(periods, today, currency)` in `receipt.js`:

- with periods, from the one with the latest start: start = its end + 1 day; end
  = start + 1 year − 1 day; its amount and currency;
- with none: start = today (the device's date), end as above, the given currency
  (the board's), no amount.

"+1 year" keeps month and day; a start on 02-29 becomes 03-01 the next year, so
the period ends 02-28. The owner can change every field.

### D4. Covered, current, lapsed: one rule for the form and the board (stub Q5)

`periodStatus(periods, date)` in `receipt.js` returns `{current, lapsedAfter}`:

- `current`: the period with `period_start <= date <= period_end`, or null;
- `lapsedAfter`: when there are periods, none covers `date`, and one ended
  before it, the latest such end; otherwise null.

The form calls it with today (the device's date) and shows 「有効期限
2027/12/18」 or 「会員期限切れ（2027/12/18まで）」. The board calls it with the
purchase date as the board shows it (the store's clock: the first ten characters
of `purchased_at`'s value) and shows the lapsed text in `#board-lapsed`, a line
beside `#board-member` under the plan menu, held to the same
`_assert_board_fits` check (#335's narrow phones). It is recomputed wherever
`#board-member` is (`applyStoreDefaults`), on an `input` to the purchase date,
and after a plan save refreshes the snapshot. Nothing else on the board changes:
the plan stays chosen and the default, and the percentage is still prefilled
(Gate 1 answer 1).

A date before the plan's first period has no lapsed note: nothing had lapsed
yet. The spec's "with the last day of the latest period ended before that date"
assumes one exists; the spec's scenario "A purchase dated before the first
period" says so.

### D5. The plan form

- **Notes:** a `<textarea name="plan_notes">` after the member number,
  「メモ（任意）」 with the hint 「空欄で保存すると削除」.
- **Fees:** a `<section id="plan-fees">` after the stores, shown only when the
  form has a saved program (`dataset.programId`): a new plan is saved first
  (spec). It holds the status line (D4), 「次の期間を追加」, and the periods,
  newest first.
- **A period row** shows `2026/12/19〜2027/12/18　$25.00` and its notes, with
  「修正」 and 「削除」. 「修正」 turns the row into fields
  (開始日 and 終了日 as `type=date`; 会費 as a money field with the currency's
  sign; 通貨 as the board's ¥ JPY / $ USD menu; メモ). 「削除」 strikes the row
  and becomes
  「削除を取り消す」. 「次の期間を追加」 puts a new row in fields at the top,
  prefilled by `nextPeriod`.
- **Saving:** 「保存」 checks each edited period on the device first
  (`periodProblem`: dates, missing amount, fraction of a yen), then sends
  `feeChanges(original, rows)`: only the rows added, deleted, or changed from
  what the snapshot held. A refusal marks the row the `HINT` names
  (`aria-invalid` and its message beside it) and keeps every value. Offline,
  「保存にはネットワークが必要です」 as today, and nothing is sent.
- **After a save** the form closes as today, and `refreshSources` reads
  `discount_program_fee` with the other plan tables.

### D6. The snapshot carries the fees

`SNAPSHOT_SOURCES` gains `discount_program_fee`, ordered by
`["discount_program_id", "period_start"]`, and `app.js` reads it into
`plans.fees` beside the other plan tables. The table already has SELECT for
`authenticated`, so the new app reads it against the old schema too; only saving
needs the migration.

### D7. UI words (stub Q6), Japanese and English

| Key                    | 日本語                         | English                          |
| ---------------------- | ------------------------------ | -------------------------------- |
| `planNotes`            | メモ（任意）                   | Notes (optional)                 |
| `planFees`             | 会費                           | Fees                             |
| `planFeeValidUntil`    | 有効期限 {date}                | Valid until {date}               |
| `planFeeLapsed`        | 会員期限切れ（{date}まで）     | Membership lapsed (ended {date}) |
| `planFeeAdd`           | 次の期間を追加                 | Add next period                  |
| `planFeeStart`         | 開始日                         | Starts                           |
| `planFeeEnd`           | 終了日                         | Ends                             |
| `planFeeAmount`        | 会費                           | Fee                              |
| `planFeeChange`        | 修正                           | Change                           |
| `planFeeDelete`        | 削除                           | Delete                           |
| `planFeeUndelete`      | 削除を取り消す                 | Keep                             |
| `planFeeOverlap`       | ほかの期間と重なっています     | Overlaps another period          |
| `planFeeDates`         | 終了日が開始日より前です       | Ends before it starts            |
| `planFeeAmountMissing` | 会費を入れてください           | Enter the fee                    |
| `planFeeYen`           | 円の会費は整数で入れてください | A yen fee is whole yen           |
| `planFeeGone`          | ほかの端末で変更されました     | Changed on another device        |

After `planFeeGone` the form stays open with the row marked, and the snapshot is
read afresh in the background; the owner reopens the plan to see the other
device's periods (owner's Gate 2-3 answer). The hint reuses `memberNumberHint`;
the currency menu reuses `currency.jpy` and `currency.usd`; a period's メモ and
通貨 fields reuse the existing `planNotes` and `currency` keys. Dates read
`2027/12/18` in both languages.
「修正」 rather than a second 「編集」, which already opens the plan.

### D8. Comments (stub Q7)

`discount_program`'s comment says its notes are saved by `save_discount_program`
and drops Studio; `discount_program_fee`'s says periods are saved through
`save_discount_program`'s `fee_changes`, never overlap
(`discount_program_fee_no_overlap`), and keeps its `FD:` line. The function's
comment gains the two arguments and their NULL meanings. Each cites "plan-fees
design D1" or "D2".

## Schema at a glance

New migration `supabase/migrations/20261221000700_plan_fees.sql`. #354
(shop-purchase-list) has taken `000500` and kept-add-actions has reserved
`000600`; the number is renumbered at rebase to whatever is next free when this
merges. No table or column is added.

| Object                           | Change                                           |
| -------------------------------- | ------------------------------------------------ |
| extension `btree_gist`           | created in `extensions` if missing               |
| `discount_program_fee`           | `discount_program_fee_no_overlap`; comment       |
| `discount_program`               | comment                                          |
| `save_discount_program`          | DROP 5 arguments, CREATE 7 (D1); comment; grants |
| grants on `discount_program_fee` | INSERT, DELETE to `authenticated`                |

## Deploy

A `deploy/README.md` step after main's latest (21): provisionally **step 23,
"Plan fees"**, since #354 takes step 22; renumbered at rebase like the
migration. The migration goes before the shop files (the new app sends `notes`
and `fee_changes`, which the old function refuses); the previous app keeps
working against the new function (both arguments default to unchanged). Then
`deploy:sync`; no worker rebuild. The owner's check: 「編集」 on the Kinokuniya
member plan lists the Studio-entered period with its 「有効期限」, and the board
at Kinokuniya SF shows no lapsed note. Rolling back is a new migration restoring
the five-argument function and dropping the constraint, and the previous shop
files.

## Open review findings on the files touched

Searched 2026-12-20
(`gh issue list --state open --search '"<term>" in:title,body'`) for `cart.js`,
`shop/index.html`, `cache.js`, `i18n.js`, `shop.css`, `receipt.js`,
`save_discount_program`, `discount_program_fee`, `plan form`, `plan editor`,
`savePlan`, `openPlanForm`, `300_purchases`, `test_plan_form`,
`test_shop_stack`, `会計`, `board-member`.

- **#295** (flaky `test_cart_undo_restores_status`): **left open.** The cart
  toggle, which this change does not touch.
- **#362** (flaky `test_kept_adds_ask_for_owner`): **left open.** Another stack
  test in the file this change adds to; unrelated.
- **#248** (a copy put back from a refused receipt forgets its status): **left
  open.** The cart's undo path, not the plan form.
- **#335** (polish pass: wrapping, labels too long): **left open.** The new rows
  are held to its rule by `_assert_board_fits` on `#plan-form` with periods
  listed; the pass itself is its own work.
- **#345, #346** are this change's non-goals (Gate 1). **#341, #316** built the
  plan form. **#354, #364** are other 会計 features matched by name only.

Nothing is fixed here.

## Risks

- **btree_gist on euterpe.** If the migration role cannot create it there, the
  migration stops and applies nothing; `check:stack` runs the same migration on
  the same image first.
- **A period changed on two devices.** The second save names an `original_start`
  the first one moved or deleted, and is refused with `planFeeGone`; the form
  stays open, and reopening the plan shows the new rows.
- **The device's date** decides "current" in the form; a phone set to the wrong
  day shows the wrong status line. Nothing is written from it.

## Size

By the real work, by `tasks.md` group, tests included:

| Group                                                                    | Estimate  |
| ------------------------------------------------------------------------ | --------- |
| 1. pgTAP; migration (extension, constraint, function, grants); `db:dump` | 1.25 h    |
| 2. `receipt.js` helpers and their bun cases                              | 0.5 h     |
| 3. The plan form: notes, periods, save, snapshot, words; stack test      | 1.75 h    |
| 4. The board's lapsed note; its stack assertions                         | 0.5 h     |
| 5. README step, full verification                                        | 0.5 h     |
| **Total**                                                                | **4.5 h** |

## Scenario → test plan

Every `#### Scenario:` in the two deltas (27). pgTAP items are in
`supabase/tests/300_purchases.test.sql`, section "Plan fees" (plan Task 1); bun
cases in `tests/app/test_shop_receipt.py` (Task 2); stack tests in
`tests/deploy/test_shop_stack.py` (Tasks 3, 4).

| Delta, scenario                                                  | Test                                                                  |
| ---------------------------------------------------------------- | --------------------------------------------------------------------- |
| purchases: A year's membership recorded                          | pgTAP F1 (with notes; savings view $25.00, 2026, usd)                 |
| purchases: The next year renewed                                 | pgTAP F2                                                              |
| purchases: An overlapping period refused                         | pgTAP F3 (function 23P01 + HINT; direct INSERT 23P01)                 |
| purchases: A period that ends before it starts, or costs nothing | pgTAP F4 (three 23514s, nothing written)                              |
| purchases: A mistaken period corrected                           | pgTAP F5                                                              |
| purchases: A mistaken period deleted                             | pgTAP F6 (other periods and purchases unchanged)                      |
| purchases: A period of an unknown program, or an unknown period  | pgTAP F7 (three 22023s)                                               |
| purchases: A program's notes saved and removed                   | pgTAP N1                                                              |
| purchases: An older app leaves the notes alone                   | pgTAP N2 (five-argument call; periods left too)                       |
| shopping-pwa: A plan created at the board                        | `test_plan_form` (existing)                                           |
| shopping-pwa: A plan's rate set                                  | `test_plan_form` (existing)                                           |
| shopping-pwa: Saving a plan offline                              | `test_plan_form` (existing)                                           |
| shopping-pwa: A plan name already used                           | `test_plan_form` (existing)                                           |
| shopping-pwa: A plan's notes entered                             | `test_plan_form` (added: saved, reopened, cleared)                    |
| shopping-pwa: The periods listed with the current one's end      | `test_receipt_js[periodStatus …]`; `test_plan_fees`                   |
| shopping-pwa: A lapsed membership in the form                    | `test_receipt_js[periodStatus …]`; `test_plan_fees`                   |
| shopping-pwa: The next period prefilled                          | `test_receipt_js[nextPeriod …]`; `test_plan_fees`                     |
| shopping-pwa: The first period                                   | `test_receipt_js[nextPeriod …]`; `test_plan_fees`                     |
| shopping-pwa: A mistaken period edited                           | `test_receipt_js[feeChanges …]`; `test_plan_fees`                     |
| shopping-pwa: A mistaken period deleted                          | `test_receipt_js[feeChanges …]`; `test_plan_fees`                     |
| shopping-pwa: An overlapping period refused in the form          | `test_plan_fees` (row marked, values kept, none saved)                |
| shopping-pwa: Periods offline                                    | `test_plan_fees` (listed offline; refused; none sent)                 |
| shopping-pwa: Shopping under a lapsed membership                 | `test_receipt_js[periodStatus …]`; `test_plan_fees` (note, plan kept) |
| shopping-pwa: Renewed at the register                            | `test_plan_fees` (note gone after the save)                           |
| shopping-pwa: A past receipt inside an old period                | `test_receipt_js[periodStatus …]`; `test_plan_fees`                   |
| shopping-pwa: A purchase dated before the first period           | `test_receipt_js[periodStatus …]`; `test_plan_fees` (no note)         |
| shopping-pwa: A plan with no fees                                | `test_receipt_js[periodStatus …]`; `test_plan_fees`                   |

"Saving a period again with the same values SHALL change nothing" (catalog
requirement text) is pgTAP F8.

## Left to the builder

Element ids inside `#plan-fees`, the CSS for a struck row, where in `cart.js`
the period rows are built, and the wording of the function's exception messages,
within D1's codes and HINTs.
