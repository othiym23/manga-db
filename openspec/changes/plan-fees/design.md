# Design: plan-fees (stub)

Stub written with the proposal (docs/workflow.md, step 1). After Gate 1, the
superpowers brainstorming step replaces it, or, on the light path, it becomes
the short design approved with `tasks.md`.

## Decisions already made

- **No new table or column.** `discount_program_fee` already holds one row per
  paid period, keyed by `(discount_program_id, period_start)`, with currency,
  amount and notes; `discount_program.notes` holds the plan's notes.
- **Writes go through functions, SECURITY INVOKER**, as `save_discount_program`
  does (discount-plan D5): `authenticated` gets the table privileges those
  functions need, and EXECUTE on them. SERIALIZABLE, and the app retries 40001
  (ADR-007).
- **Online only**, as the rest of the plan form (discount-plan D5), unless the
  owner chooses otherwise at Gate 1 (question 4).
- **The snapshot gains `discount_program_fee`**, refreshed after a plan or
  period save as the other plan tables are (`refreshSources`).
- **Overlap is refused** in the function, so the board's "covers the date" check
  never sees two periods for one day.
- **Notes default to "unchanged"** when `save_discount_program` is called
  without them, so a cached older app that saves a plan does not clear them.
- **Nothing in `record_purchase` or the outbox changes.**

## Questions left open

1. **One save or per-period saves.** Save the periods with the plan's 「保存」
   (the whole plan each time, as for the stores: a `fees jsonb` argument to
   `save_discount_program`, replacing the set), or give each period its own save
   and delete (separate functions, keyed by the program and the period's
   original start)? The spec allows either. Per-period functions keep
   `save_discount_program` small and make "edit the start date" explicit; one
   save matches the form's single button.
2. **How overlap is enforced.** A check in the function(s), or an exclusion
   constraint
   (`EXCLUDE USING gist (discount_program_id WITH =, daterange(period_start, period_end, '[]') WITH &&)`,
   needing `btree_gist`)? The constraint also guards Studio and SQL writes;
   check that `btree_gist` is available in `supabase/postgres:17.12.0.006`, and
   that `db:test`'s natural-key check accepts it.
3. **Keeping notes unchanged by default.** `save_discount_program` gains
   `notes text DEFAULT NULL` but NULL already means "remove" for the member
   number. Options: a separate `keep_notes`-style sentinel, a new overload with
   notes (the old signature kept for cached apps), or an empty-string
   convention. ADR-005: the change is a new migration.
4. **"One year on" arithmetic.** The next period starts the day after the last
   ends and ends `start + 1 year - 1 day`. A last period that ended on 02-29, or
   one shorter or longer than a year, still prefills a year; the owner can
   change it.
5. **Where the lapsed note sits.** Beside the plan menu, with `#board-member`
   (purchase-transaction-number D6), on narrow phones (#335).
6. **UI words.** 「会費」, 「期間」, 「次の期間を追加」, 「有効期限」,
   「会員期限切れ（12/19まで）」, 「メモ」; English "Fee", "Period", "Add next
   period", "Valid until", "Membership lapsed (ended 12/19)", "Notes".
7. **Comments.** The comments on `discount_program` and `discount_program_fee`
   say fees and notes are entered in Studio; they change to name the functions.

## Open review findings on the files touched

To list at design time (docs/workflow.md, "Tracking on GitHub", rule 6): search
the board's Findings view for `app/shop/cart.js`, `app/shop/index.html`,
`app/shop/cache.js` and the discount-plan migrations.
