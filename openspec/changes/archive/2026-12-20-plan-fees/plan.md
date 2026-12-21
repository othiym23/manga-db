# plan-fees Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enter a discount plan's paid periods and notes in the shop's plan
form, and note a lapsed membership on the 会計 board.

**Architecture:** `save_discount_program` gains `notes` and `fee_changes`
(explicit adds, changes and deletes, one transaction); an exclusion constraint
refuses overlapping periods for every writer. The shop syncs
`discount_program_fee`; pure helpers in `receipt.js` compute the next period,
the current or lapsed status, and the changes to send.

**Tech Stack:** PostgreSQL 17 (supabase/postgres 17.12.0.006, btree_gist),
pgTAP, vanilla JS PWA, bun (pure-function cases), pytest + Playwright WebKit
(stack tests).

**Spec:** `openspec/changes/plan-fees/proposal.md`,
`specs/catalog/purchases/spec.md`, `specs/client/shopping-pwa/spec.md`; design
in `design.md` (D1–D8). The spec deltas are the authority.

## Global Constraints

- jj only; work in `../manga-db-workspaces/plan-fees` from `main`.
- No NDL request (the hook asks), no euterpe command, no `op`, no `.env`, no
  Airtable write.
- Migration `supabase/migrations/20261221000700_plan_fees.sql`, renumbered at
  rebase to the next free slot (#354 has `000500`, kept-add-actions `000600`).
  Never edit a deployed migration (ADR-005); `manga.sql` only via
  `mise run db:dump`.
- Writers are SERIALIZABLE; the app retries 40001 (ADR-007).
- Error codes (design D1): unknown program or `original_start`, duplicate or
  malformed entry 22023; bad dates or amount 23514; overlap 23P01; HINT
  `fee_changes[N]`, 0-based.
- UI words exactly as design D7, Japanese and English.
- Every Markdown file through `mise run format`; SQL through
  `mise run check:sql`.

## Review Focus

1. **A period edited twice on two devices**: the second save is refused with
   `planFeeGone` and changes nothing. Task 1 F7 covers the server; Task 3's
   stack test deletes a row behind the form's back before saving.
2. **Moving a start date onto the day after a deleted period** in one save
   (delete, then change): must succeed, since the final set is valid. Task 1 F5
   includes it.
3. **Yen amounts typed with full-width digits or a comma** (「１，０００」):
   parsed by `parseMoney` as the board does. Task 3 types one.
4. **The previous app saving a plan after the migration**: periods and notes
   untouched. Task 1 N2.
5. **A purchase date typed before the plan's first period**: no lapsed note
   (design D4). Task 2 case.

---

### Task 1: Schema: notes, fee changes, no overlap

**Files:**

- Create: `supabase/migrations/20261221000700_plan_fees.sql`
- Modify: `supabase/tests/300_purchases.test.sql` (section "Plan fees"; the
  `plan(155)` count at `:4`), `manga.sql` (generated)
- Modify: `supabase/tests/300_purchases.test.sql:1640` (the signature check:
  seven arguments)

**Interfaces:**

- Produces:
  `save_discount_program(program_id integer, name text, rate numeric, store_ids integer[], member_number text DEFAULT NULL, notes text DEFAULT NULL, fee_changes jsonb DEFAULT NULL) RETURNS integer`;
  `fee_changes` entries
  `{original_start?, period_start, period_end, currency, amount, notes?}` or
  `{original_start, delete: true}`, dates `YYYY-MM-DD`, amount a JSON number;
  constraint `discount_program_fee_no_overlap`.

- [ ] **Step 1: Write the failing pgTAP**, in the existing style (`pg_temp.err`
      returns `'<sqlstate> <message>'`), on the Kinokuniya member program the
      section already creates:
  - F1 add `2026-12-19`–`2027-12-18`, usd 25.00, notes `renewed at SF`: the row
    exists with those values; `discount_program_savings` gives fees 25.00 for
    2026 in usd.
  - F2 add `2027-12-19`–`2028-12-18`: two rows.
  - F3 add `2027-06-01`–`2028-05-31`: err `~ '^23P01 '`, HINT `fee_changes[0]`,
    row count unchanged; a direct `INSERT INTO discount_program_fee`
    overlapping: `23P01`.
  - F4 end before start; amount 0; jpy 1000.50: each `~ '^23514 '`, nothing
    written.
  - F5 change the F1 row to 52.00, then change `original_start 2026-12-19` to
    `2026-12-11`–`2027-12-10` usd 25.00: only that row, at 25.00. In one call,
    delete the `2027-12-19` period and change the `2026-12-11` one to end
    `2028-01-31`: succeeds.
  - F6 delete a period: gone; the others and `purchase_discount_program` rows
    unchanged.
  - F7 program 30999 with an add; change of an `original_start` the program
    lacks; delete of one it lacks; the same `original_start` twice: each
    `~ '^22023 '`, nothing written.
  - F8 the same change sent twice: `xmin` of the rows unchanged after the
    second.
  - N1 notes `card in wallet` saved, then `'　'` (U+3000): NULL.
  - N2 notes set, then a five-argument call: notes and periods unchanged.
  - Grants: `authenticated` has INSERT, DELETE on `discount_program_fee`, not
    UPDATE; EXECUTE on the seven-argument function; `anon` none.
- [ ] **Step 2: Run** `mise run db:test`. Expected: the new assertions fail, and
      only those.
- [ ] **Step 3: Write the migration** (design D1, D2, D8):
      `CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions`; the
      constraint;
      `DROP FUNCTION save_discount_program(integer, text, numeric, integer[], text)`;
      the new function copying the current body (migration `…000400:668-737`)
      and adding notes, then fee changes after the stores: parse and check every
      entry against the rows read `FOR UPDATE`, compute the final set, check it
      for overlap, then delete, then insert; COMMENTs; REVOKE from
      `PUBLIC, anon, service_role, discovery_worker`, GRANT to `authenticated`;
      `GRANT INSERT, DELETE ON discount_program_fee TO authenticated`.
- [ ] **Step 4: Run** `mise run db:dump`, then `mise run db:test` and
      `mise run check:sql`. Expected: all pass; `manga.sql` shows the constraint
      and no `CREATE EXTENSION`.
- [ ] **Step 5: Commit**
      `feat(schema): plan fees and notes saved by save_discount_program (#344)`.

### Task 2: Pure helpers in `receipt.js`

**Files:**

- Modify: `app/shop/receipt.js`, `tests/app/test_shop_receipt.py`

**Interfaces:**

- Produces (periods are rows
  `{period_start, period_end, currency, amount, notes}`, dates `YYYY-MM-DD`
  strings):
  - `periodsOf(fees, programId) -> period[]`, newest start first;
  - `periodStatus(periods, date) -> {current: period|null, lapsedAfter: string|null}`;
  - `nextPeriod(periods, today, currency) -> {period_start, period_end, currency, amount: number|null}`;
  - `periodProblem(period) -> null|"planFeeDates"|"planFeeAmountMissing"|"planFeeYen"`;
  - `feeChanges(original: period[], rows: {original_start: string|null, deleted: boolean, period}[]) -> object[]`,
    the design D1 array, unchanged rows left out, deletes first.

- [ ] **Step 1: Write the failing bun cases** in the file's one-process style:
  - `period_status`: periods `2025-12-19/2026-12-18`, `2026-12-19/2027-12-18`:
    `2027-03-01` → current the second, lapsedAfter null; `2028-01-10` →
    lapsedAfter `2027-12-18`; `2026-12-04` → current the first; `2025-01-01` →
    both null; `[]` → both null; a gap date between two periods → lapsedAfter
    the earlier end.
  - `next_period`: latest `2026-12-19/2027-12-18` usd 25 →
    `2027-12-19/2028-12-18` usd 25; none, today `2026-12-21`, usd →
    `2026-12-21/2027-12-20`, amount null; latest ending `2028-02-28` →
    `2028-02-29/2029-02-28`; latest ending `2027-02-27` → start `2027-02-28`,
    end `2028-02-27`; out of order input uses the latest start.
  - `period_problem`: end before start; amount null; 0; jpy 1000.5; jpy 1000 and
    usd 25.5 → null.
  - `fee_changes`: untouched row → `[]`; amount 52 → 25 → one change with
    `original_start`; deleted → `{original_start, delete: true}`; new row → no
    `original_start`; delete listed before change before add.
- [ ] **Step 2: Run** `uv run --locked pytest tests/app/test_shop_receipt.py`.
      Expected: the new cases fail on missing exports.
- [ ] **Step 3: Implement** the five functions. Date arithmetic on `Date.UTC`
      parts, never local time; "+1 year" sets the UTC year and lets 02-29 roll
      to 03-01 (design D3).
- [ ] **Step 4: Run** the same command. Expected: pass.
- [ ] **Step 5: Commit**
      `feat(shop): next period, membership status and fee changes (#344)`.

### Task 3: The plan form's notes and periods

**Files:**

- Modify: `app/shop/index.html` (`#plan-form`, `:315-357`), `app/shop/cart.js`
  (`plans`, `openPlanForm`, `savePlan`, `:394-396`, `:1063-1158`),
  `app/shop/app.js` (snapshot list `:250-267`), `app/shop/cache.js`
  (`SNAPSHOT_SOURCES`), `app/shop/i18n.js`, `app/shop/shop.css`
- Test: `tests/deploy/test_shop_stack.py` (`test_plan_form` extended;
  `test_plan_fees` new)

**Interfaces:**

- Consumes: Task 1's function; Task 2's helpers.
- Produces: `plans.fees` (the `discount_program_fee` rows); `#plan-fees`
  section; `planField("plan_notes")`.

- [ ] **Step 1: Write the failing stack assertions.**
  - In `test_plan_form`, after the member number: notes `card in wallet` saved;
    the DB row reads it; reopening shows it; cleared and saved: NULL.
  - New `test_plan_fees(stack, world, shop_signed_in)`, dates relative to
    `date.today()` (`T`): program P covering `US_STORE` with periods
    `T-400..T-35` usd 52 and `T-34..T+330` usd 25; program L covering `STORE`
    (the world's yen store) with one period ending `T-1`.
    - Board at `US_STORE`: no `#board-lapsed`. 「編集」: rows newest first;
      status 「有効期限 {T+330}」 (`YYYY/MM/DD`);
      `_assert_board_fits(page, "#plan-form")`.
    - 「修正」 the older row, amount 52 → 25, save; DB 25.00. Reopen, 「削除」
      it, save; DB row gone, list one row.
    - 「次の期間を追加」 with dates moved to overlap the current period; save:
      `planFeeOverlap` beside the row, values kept, DB unchanged.
    - Offline: reopen lists the rows; add and
      save: 「保存にはネットワークが必要です」, no request to
      `save_discount_program` (route counter).
    - Behind the form's back, delete P's current row in SQL; 「修正」 it and
      save: `planFeeGone`, nothing written.
    - A new program N with no period: 「編集」 shows no status line;
      「次の期間を追加」 offers `T`..`T+1y-1d`, the board's currency, empty
      amount; type 「２５」 and save: DB row.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/deploy/test_shop_stack.py -k "plan_form or plan_fees"`.
      Expected: fail on the missing fields.
- [ ] **Step 3: Implement** design D5–D7: the snapshot source and `plans.fees`;
      the notes textarea; `#plan-fees` built from `periodsOf` and
      `periodStatus(today)`; rows with 「修正」/「削除」; 「次の期間を追加」 via
      `nextPeriod`; `savePlan` checks `periodProblem` per edited row, sends
      `notes` (always a string) and `fee_changes` from `feeChanges`, maps 23P01
      → `planFeeOverlap`, 23514 → the row's problem, 22023 with a
      `fee_changes[N]` HINT → `planFeeGone`, by the HINT's row; refreshes
      `discount_program_fee` with the other plan tables; the D7 keys.
- [ ] **Step 4: Run** the same command, then `mise run shop:version`. Expected:
      pass; `sw.js` VERSION updated.
- [ ] **Step 5: Commit**
      `feat(shop): a plan's paid periods and notes in the plan form (#344)`.

### Task 4: The board's lapsed note

**Files:**

- Modify: `app/shop/index.html` (`#board-lapsed` after `#board-member`),
  `app/shop/cart.js` (`applyStoreDefaults` `:440-447`), `app/shop/app.js` (the
  board's `input` listener `:401`)
- Test: `tests/deploy/test_shop_stack.py` (`test_plan_fees`, continued)

**Interfaces:**

- Consumes: `plans.fees`, `periodsOf`, `periodStatus`; `planFeeLapsed`.
- Produces: `showPlanLapsed()` in `cart.js`, called where `#board-member` is
  set, on a `purchased_at` input, and after `savePlan` refreshes.

- [ ] **Step 1: Write the failing assertions** in `test_plan_fees`, before the
      form steps: at `STORE` the board's plan is L, chosen, with
      「会員期限切れ（{T-1}まで）」 visible and the percentage still prefilled;
      purchase date set to `T-10`: hidden; back to today: shown; 「編集」 L,
      「次の期間を追加」 shows `T`..`T+1y-1d`, same amount; save: the note is
      gone and L is still the plan. Before Task 3's first-period steps, N (no
      period yet) chosen by hand on the board: no note.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/deploy/test_shop_stack.py -k plan_fees`.
      Expected: fail on `#board-lapsed`.
- [ ] **Step 3: Implement** `showPlanLapsed()` (design D4), the element, and its
      CSS within the board's width.
- [ ] **Step 4: Run** the same command. Expected: pass.
- [ ] **Step 5: Commit**
      `feat(shop): the board notes a lapsed membership (#344)`.

### Task 5: Deploy step and verification

**Files:**

- Modify: `deploy/README.md` (a step after main's latest; provisionally 23,
  "Plan fees", after #354's 22), `openspec/changes/plan-fees/design.md`
  (scenario → test table, implemented)

- [ ] **Step 1: Write the README step** as step 21's shape, every command one
      line: dry run listing `20261221000700_plan_fees.sql` (or its rebased
      number); apply; `deploy:sync`; the owner's check (design "Deploy");
      rollback.
- [ ] **Step 2: Run** `mise run format`, `mise run check`, `mise run db:test`,
      `mise run check:stack`,
      `mise exec -- openspec validate plan-fees --strict`. Expected: all pass.
- [ ] **Step 3: Record** the scenario → test table with real test names in
      `design.md`, and commit `docs(openspec): plan-fees verified (#344)`.
