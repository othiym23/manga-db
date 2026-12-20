# Settle Kept Adds Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** An add carries the status its copy gets (`want`, `queued`,
`research`), and a kept add asks for the owner in the shop app: counted beside
the unsent count, listed first, with its next lookup date, and retried,
withdrawn or given a 出版社 from the app through the offline write queue.

**Architecture:** One migration adds `shop_add.copy_status`, three side tables
(`shop_add_withdrawn`, `shop_add_kept_publisher`, `shop_add_publisher_choice`),
`add_retry_interval()`, three columns on `shop_add_state`, a four-argument
`keep_add`, an `apply_add` that writes the add's status, four owner functions
(`set_add_status`, `retry_add`, `choose_add_publisher`, `withdraw_add`) and
tighter grants. `scripts/discover/adds.py` reads the due adds through
`next_retry_at`, names the matching 出版社 and uses a chosen one. The shop app
sends the status with an add and queues four new outbox kinds, each replayed as
an RPC.

**Tech Stack:** PostgreSQL 17 (plpgsql, pgTAP), Python 3.14 (psycopg 3, pytest),
plain JS modules (postgrest-js through `db`), IndexedDB, Playwright WebKit.

**Spec:** `openspec/changes/settle-kept-adds/proposal.md` and the deltas
`specs/catalog/volume-drafts/spec.md` and `specs/client/shopping-pwa/spec.md`
(the authority); `design.md` D1–D16 and "Owner's answers to the design calls"
(all five as recommended, binding). Executors read the deltas and the design
beside this plan. Where this plan and a delta disagree, the delta wins: stop and
say so.

## Global Constraints

- **Statuses an add may carry:** `want`, `queued`, `research`; default `want`;
  column `shop_add.copy_status item_status NOT NULL DEFAULT 'want'`, CHECK
  `shop_add_copy_status_check` (D1). Labels are the app's existing `status.*`:
  買いたい / 購入保留中 / 調査中 (design call 1).
- **Outcomes:** `queued`, `added`, `kept`, `withdrawn`; one at a time
  (`shop_add_outcome_exclusive`, 23514 at commit).
- **Retry interval:** `add_retry_interval()` returns `interval '7 days'`, the
  only place it is written (D5). `RETRY_NOT_FOUND` leaves `adds.py`. Weekly,
  without end (Gate 1 question 2).
- **Owner functions (D6):** by the add's op id; lock the `shop_add` row
  `FOR UPDATE`; return the add's state as `text`; a repeat writes nothing.
  Errors: P0002 no such op id; 55000 not in a state the action applies to; 22023
  a 出版社 the kept add does not name. SECURITY DEFINER,
  `SET search_path = public, pg_temp`, owned by `postgres`, EXECUTE for
  `authenticated` only.
- **A bought add** (a `shop_add_purchase` row) never changes status and is never
  withdrawn: 55000 (D2, design call 3).
- **Grants (D6, design call 4):** `authenticated` loses UPDATE and DELETE on
  `shop_add`, `shop_add_added`, `shop_add_kept`, `shop_add_purchase`, and INSERT
  on `shop_add_added` and `shop_add_kept` (ruling R1); keeps SELECT, and INSERT
  on `shop_add` and `shop_add_purchase`. The three new tables: SELECT for
  `authenticated` and `discovery_worker`, nothing else.
- **New labels (D13), ja / en:** `keptAdds` 要確認の追加 / Adds to check;
  `nextLookup` 次回照会 {date} / Next lookup {date}; `lookupSoon` まもなく照会 /
  Lookup due; `retryAdd` 再照会 / Look up again; `choosePublisher`
  出版社を選ぶ / Choose the publisher; `withdrawAdd` 取り下げる / Withdraw;
  `confirmWithdraw`
  この追加を取り下げますか？取り下げると、もう照会しません。 / Withdraw this
  add? It won't be looked up again.; `addState.withdrawn` 取り下げ済み /
  Withdrawn; and `addStatus` 状態 / Status, the status group's accessible name
  only (ruling R5). `{date}` is `M/D` in the device's local time.
- **Styles (D11, D15):** 出版社 buttons and 再照会 carry `class="primary"`;
  取り下げる and the status buttons are plain; pressed is the existing
  `button[aria-pressed="true"]` rule. New CSS uses only `--muted`, `--error`,
  `--line`; never `--accent` or a literal colour.
- **Shop `VERSION`:** after any change under `app/shop/`, run
  `mise run shop:version` before the task's commit
  (`tests/app/test_shop_files.py::test_version_is_content_hash`). No file is
  added under `app/shop/`, so `sw.js` `PRECACHE` is unchanged.
- **Schema snapshot:** `mise run db:dump` after the migration; never edit
  `manga.sql` by hand. Never edit a deployed migration.
- **Hard rules for every executor:** no NDL request of any kind (the tests use
  `StubClient`); nothing on euterpe; no `deploy:*` task; never read `.env` or
  call `op`; no Airtable. Docker (OrbStack) runs only the local test containers.
  Every agent brief repeats this.
- **Tests carry their weight** (`~/.claude/rules/tests-carry-their-weight.md`):
  pgTAP in `300_purchases.test.sql` and `310_add_processing.test.sql`; two new
  pytest tests in `tests/discover/test_adds.py`; one new WebKit test, every
  other browser check an assertion in an existing test.
- **Red checks** (`~/.claude/rules/red-check-disables-only-the-fix.md`): disable
  only the mechanism, marked `-- DISABLED FOR RED CHECK` (SQL),
  `# DISABLED FOR RED CHECK` (Python) or `// DISABLED FOR RED CHECK` (JS);
  restore, then `grep -rn "DISABLED FOR RED CHECK" supabase scripts app tests`
  (no output). A migration edit for a red check is re-run with
  `mise run db:test`.
- **VCS:** jj only, in this change's implementation workspace. Per task: write
  the message to a file, then `timeout 60 jj commit -m "$(cat <file>)"`. Never
  `git commit`/`checkout`/`rebase`/`stash`/`worktree`. On a 1Password signing
  failure retry once, then stop and say so.
- **Markdown:** `mise run format`, then `mise run check:md-lint -- <file>` on
  each changed `.md`.

## Review Focus

1. **A withdrawn add looked up anyway.** If `shop_add_state`'s CASE ever reads
   `queued` before `withdrawn`, the weekly retry sends a request for an add the
   owner gave up on. Expected: a withdrawn `not_found` add kept 8 days ago is
   not due and no request is sent. Test:
   `test_adds.py::test_adds_withdrawn_not_looked_up`, through `_DUE` itself
   (Task 2).
2. **The owner withdraws while a pass looks the add up.** The pass read the add
   as due and sent its request; `keep_add` (or `apply_add`) then meets a
   withdrawn add. Expected: nothing written, the add still withdrawn, the report
   says `withdrawn`, not `not_found` or `added`. Tests:
   `test_adds_withdrawn_not_looked_up` (the `keep_add` path, Task 2); 310
   `apply_add on a withdrawn add returns NULL` (Task 1).
3. **An add queued on the device before this ships** (payload without
   `copy_status`) replays after the deploy. Expected: accepted, status `want`
   (no `null` sent into a NOT NULL column). Test: an injected old-shape add in
   `test_add_online_sent` (Task 3).
4. **An action on an add the server never had** (its insert refused and
   dismissed, or an op id unknown) answers P0002. Expected: the action goes to
   `attention`; writes behind it still replay. Test: `test_error_classes` gains
   P0002 → `attention` (Task 4).
5. **A `not_found` add whose retry is overdue** (waiting for its NDL turn).
   Expected: 「まもなく照会」, never a past date. Test: `renderAdds` on a past
   `next_retry_at`, evaluated in the page, in `test_kept_adds_ask_for_owner`
   (Task 4).

---

## File Structure

| Path                                                      | Responsibility                                                                                                  | Task    |
| --------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | ------- |
| `supabase/migrations/20261220000100_settle_kept_adds.sql` | D1, D3–D7: column, three tables, exclusivity, view, `keep_add`, `apply_add`, four owner functions               | 1       |
| `supabase/tests/300_purchases.test.sql`                   | the add row: status, CHECK, exclusivity with withdrawn, table grants                                            | 1       |
| `supabase/tests/310_add_processing.test.sql`              | `apply_add` status, `keep_add` 出版社, the four owner functions, function grants                                | 1       |
| `manga.sql`                                               | regenerated (`mise run db:dump`)                                                                                | 1       |
| `scripts/discover/adds.py`                                | `_DUE` by `next_retry_at`; `Add.publisher_id`; matched 出版社 to `keep_add`; chosen 出版社; `withdrawn` outcome | 2       |
| `tests/discover/test_adds.py`                             | two new tests, one extended                                                                                     | 2       |
| `app/shop/adds.js`                                        | `copy_status` on an add; `statusChoice`; the four actions; `knownAdds` overlay, order, count; `renderAdds`      | 3, 4    |
| `app/shop/sync.js`                                        | `copy_status` in `replayAdd`; four RPC kinds; `SETTLED`; P0002; mirror `copy_status`                            | 3, 4    |
| `app/shop/scan.js`                                        | the status group on an untracked result; the status in `shop:add`                                               | 3       |
| `app/shop/app.js`                                         | form group; `#adds` clicks; `#kept-adds` count and jump; attention names                                        | 3, 4    |
| `app/shop/index.html`                                     | `#kept-adds` in the queue strip                                                                                 | 4       |
| `app/shop/i18n.js`, `app/shop/shop.css`, `app/shop/sw.js` | labels; group and action layout; `VERSION`                                                                      | 3, 4    |
| `tests/deploy/test_shop_stack.py`                         | `_clear_world` gains the new tables; five tests extended; one new                                               | 1, 3, 4 |
| `tests/deploy/test_stack.py`                              | `ISBN_ADDS_DUE` reads `state = 'kept'`; cleanup gains the new tables                                            | 1       |
| `deploy/README.md`                                        | step 17: deploying this change                                                                                  | 5       |

### Task 1: The schema: status, withdrawn, named and chosen 出版社, owner functions

Size: 3.5 h.

**Files:**

- Create: `supabase/migrations/20261220000100_settle_kept_adds.sql`
- Modify: `supabase/tests/300_purchases.test.sql`,
  `supabase/tests/310_add_processing.test.sql`, `manga.sql` (generated),
  `tests/deploy/test_shop_stack.py` (`_clear_world` only),
  `tests/deploy/test_stack.py` (`ISBN_ADDS_DUE` and the cleanup tuple only)

**Interfaces:**

- Produces (SQL):
  - `add_retry_interval() RETURNS interval`, `LANGUAGE sql IMMUTABLE`,
    `interval '7 days'`; comment cites Gate 1 question 2. Default EXECUTE
    (authenticated, discovery_worker, service_role).
  - `shop_add.copy_status` (D1); the table comment's FD line becomes
    `FD: op_id -> isbn, title, note, copy_status`.
  - `shop_add_withdrawn (shop_add_id PK → shop_add, kept_reason shop_add_kept_reason NOT NULL, kept_detail text, created_at, modified_at)`
    with `FD: shop_add_id -> kept_reason, kept_detail` (D3).
  - `shop_add_kept_publisher (shop_add_id → shop_add_kept, 出版社_id → 出版社, PK (shop_add_id, 出版社_id))`
    and
    `shop_add_publisher_choice (shop_add_id PK → shop_add, 出版社_id → 出版社)`
    with `FD: shop_add_id -> 出版社_id` (D4). Index `出版社_id` on both. Every
    FK `ON DELETE RESTRICT`; `set_<table>_modified_at` triggers on all three.
  - `shop_add_outcome_exclusive()` replaced: counts the add's rows in
    `shop_add_added`, `shop_add_kept` and `shop_add_withdrawn`, raises 23514
    when more than one; a third deferred constraint trigger on
    `shop_add_withdrawn`.
  - `shop_add_state` (`CREATE OR REPLACE VIEW`, `security_invoker`): `state`
    CASE order `added`, `withdrawn`, `kept`, else `queued`;
    `reason = coalesce(k.reason, w.kept_reason)`,
    `detail = CASE WHEN k.shop_add_id IS NOT NULL THEN k.detail ELSE w.kept_detail END`;
    appended after `購入_id`: `copy_status`; `next_retry_at timestamptz`
    (`k.modified_at + add_retry_interval()` when `k.reason = 'not_found'`, else
    NULL); `publishers jsonb`
    (`jsonb_agg(jsonb_build_object('出版社_id', p.id, 'native_name', p.native_name) ORDER BY p.native_name, p.id)`
    over the add's `shop_add_kept_publisher` rows; NULL with none).
  - `keep_add(shop_add_id integer, reason shop_add_kept_reason, detail text DEFAULT NULL, publishers integer[] DEFAULT NULL) RETURNS void`:
    the old three-argument function is dropped. Locks the add; P0002; 55000 if
    added; **returns without writing if withdrawn**; upserts the kept row as
    today; deletes the add's `shop_add_kept_publisher` rows and inserts one per
    distinct id in `publishers`. EXECUTE for `discovery_worker` only.
  - `apply_add(integer, jsonb)` (`CREATE OR REPLACE`, the body of
    `20261219000200_receipt_details.sql:1580-1825` with three changes): step 1
    reads `copy_status` with the ISBN and returns NULL for a withdrawn add
    (after the added check, before the kept check); the `not_found` retry
    deletes the add's `shop_add_kept_publisher` rows before its kept row; step
    4's unbought insert writes `v_copy_status` instead of `'want'`. The function
    comment says "a copy with the add's status" where it says "want".
  - `set_add_status(add_op_id uuid, status item_status) RETURNS text`;
    `retry_add(add_op_id uuid) RETURNS text`;
    `choose_add_publisher(add_op_id uuid, 出版社_id integer) RETURNS text`;
    `withdraw_add(add_op_id uuid) RETURNS text`. Checks, in order:

    | Function               | P0002  | then returns without writing | then 55000                             | then 22023         | writes                                                                                         |
    | ---------------------- | ------ | ---------------------------- | -------------------------------------- | ------------------ | ---------------------------------------------------------------------------------------------- |
    | `set_add_status`       | no add | —                            | bought, added or withdrawn             | —                  | `copy_status` unless already that status (23514 from the CHECK for a status outside the three) |
    | `retry_add`            | no add | queued                       | added or withdrawn                     | —                  | deletes kept 出版社 rows, then the kept row                                                    |
    | `choose_add_publisher` | no add | queued with that choice      | added, withdrawn, or queued without it | not a named 出版社 | upserts the choice; deletes kept 出版社 rows, then the kept row                                |
    | `withdraw_add`         | no add | withdrawn                    | bought, added or queued                | —                  | inserts `shop_add_withdrawn` from the kept row; deletes kept 出版社 rows, then the kept row    |

- Produces (tests): `_clear_world` deletes `shop_add_kept_publisher` before
  `shop_add_kept`, and `shop_add_withdrawn` and `shop_add_publisher_choice`
  before `shop_add`; `test_stack.py`'s cleanup tuple gains the same three
  (kept 出版社 first) and `ISBN_ADDS_DUE` reads
  `state = 'queued' OR (state = 'kept' AND reason = 'not_found')`.

- [ ] **Step 1: Write the failing pgTAP cases in `300_purchases.test.sql`**, in
      its `shop_add` section and Grants section; raise `plan()` by the count:
  - Extend `shop_add isbn only: state is queued` to also read `copy_status`
    `want` (results_eq on `(state, copy_status)`).
  - `shop_add for research: accepted, queued, copy_status research` (op id
    `…0106`).
  - `shop_add status outside the choices rejected (23514)`: `copy_status`
    `'in cart'`.
  - `shop_add outcome exclusive: withdrawn and kept together fail at commit`: as
    the existing added-and-kept case, with `shop_add_withdrawn` and
    `shop_add_kept`, add id 30111.
  - Grants: one `is(ARRAY[has_table_privilege(...)], ARRAY[...])` naming
    `authenticated` UPDATE and DELETE on `shop_add`, `shop_add_kept`,
    `shop_add_added`, `shop_add_purchase` (all false), INSERT on `shop_add` and
    `shop_add_purchase` (true), INSERT on `shop_add_kept` (false), SELECT,
    INSERT on each new table (true, false), `discovery_worker` SELECT on each
    new table (true).
  - Grants: `grants shop_add: the owner's replayed add writes once at aal2`: as
    `authenticated` (aal2), the same `INSERT … ON CONFLICT (op_id) DO NOTHING`
    twice; one row.
- [ ] **Step 2: Write the failing pgTAP cases in
      `310_add_processing.test.sql`;** raise `plan()`:
  - Fixtures: after the `shop_add` insert,
    `UPDATE shop_add SET copy_status = 'research' WHERE id = 31101` and
    `'queued' WHERE id = 31103`, noted in the fixture comment. Then extend
    `apply_add known work` with a case
    `apply_add known work: the copy takes the add's status (research)`, and
    change `apply_add known ISBN with no listed or owned copy` to expect
    `'queued'` (the 体現形-exists path takes the add's status too, D7).
  - Change `grants: EXECUTE on apply_add and keep_add …` to name
    `keep_add(integer, shop_add_kept_reason, text, integer[])`.
  - A new section `-- The owner settles a kept add (settle-kept-adds)` with its
    own fixtures: 出版社 31001 `一迅社別館` and 31002 `第三出版`; adds 31140
    (ISBN 9784758000406), 31141 (…0413), 31142 (…0420), 31143 (…0437, bought on
    a new line 31131 of 購入 31096, line 2), op ids `31000000-…-000000000140` to
    `…143`. 31140:
    `INSERT INTO shop_add_kept (shop_add_id, reason, modified_at) VALUES (31140, 'not_found', now() - interval '2 days')`.
    31141: `worker_keep` gains a `publishers integer[] DEFAULT NULL` argument;
    kept `ambiguous`, `'2 publishers'`, `ARRAY[31000, 31001]`. 31142: kept
    `ambiguous`. 31143: kept `not_found`. The first call of each owner function
    runs as `authenticated` (aal2) through `pg_temp.as_role`; checks of a return
    value call the function directly as `postgres`. Cases (descriptions as
    named):
    - `add_retry_interval is 7 days`.
    - `next_retry_at: a not_found add kept 2 days ago is next looked up 5 days from now`
      (equals the kept row's `modified_at + interval '7 days'`, and lies between
      `now() + 4 days 23 h` and `now() + 5 days 1 h`); and
      `next_retry_at: NULL for an ambiguous add` (31142).
    - `keep_add names the matching 出版社: publishers lists both, by name`:
      `publishers` =
      `[{"出版社_id": 31000, "native_name": "一迅社"}, {"出版社_id": 31001, "native_name": "一迅社別館"}]`.
    - `keep_add again replaces the named 出版社`:
      `worker_keep(31141, 'ambiguous', '2 publishers', ARRAY[31001, 31002])`
      leaves exactly 31001, 31002; then restore `ARRAY[31000, 31001]`.
    - `set_add_status: Status of a kept add changed`: as `authenticated` (aal2),
      31140 → `research`; state still `kept`, `copy_status` `research`; a repeat
      returns `kept` and leaves `modified_at` unchanged.
    - `set_add_status: Status of an added add is fixed (55000)`: 31100; its
      `copy_status` and its copy's status unchanged.
    - `set_add_status: Status of a bought add is fixed (55000)`: 31143.
    - `choose_add_publisher: A 出版社 the add does not name is refused (22023)`:
      31141 with 31002; still kept, no choice row.
    - `choose_add_publisher: queued with the choice`: 31141 with 31000 returns
      `queued`; one choice row (31000); no kept or kept 出版社 rows. Repeat
      returns `queued`, writes nothing; 31001 on the queued add → 55000.
    - `retry_add: A kept ambiguous add is retried`: 31142 → `queued`, no kept
      row; a repeat returns `queued`.
    - `withdraw_add: An added add cannot be withdrawn (55000)`: 31100, still
      `added`.
    - `withdraw_add: A bought add cannot be withdrawn (55000)`: 31143, still
      `kept`.
    - `withdraw_add: Withdrawing twice`: 31140 twice; one `shop_add_withdrawn`
      row with `kept_reason` `not_found`, both calls return `withdrawn`;
      `shop_add_state` reads `withdrawn`, reason `not_found`, `next_retry_at`
      NULL.
    - `a withdrawn add stays withdrawn`: `worker_keep(31140, 'not_found')`
      writes nothing (state still `withdrawn`, no kept row), and
      `apply_add on a withdrawn add returns NULL` with no copy written.
    - `withdraw_add: The worker cannot withdraw (42501)`: as `discovery_worker`,
      on 31143.
    - `grants: EXECUTE on the owner's add functions for authenticated only`:
      `has_function_privilege` of the four for `authenticated` (true), and
      `discovery_worker`, `service_role`, `anon` (false).
  - The last case (`SET CONSTRAINTS ALL IMMEDIATE` lives) stays last.
- [ ] **Step 3: Run red.** `mise run db:test` (OrbStack running: `orb start`).
      Expected: FAIL. 300 and 310 report `column "copy_status" does not exist`
      or `function … does not exist`; the snapshot check fails only after
      Step 4.
- [ ] **Step 4: Write the migration** as Interfaces, in this order: function
      `add_retry_interval`; the column and its CHECK and comments; the three
      tables, indexes, triggers and comments (cite ADR-006 in the table
      comments); `shop_add_outcome_exclusive` and its third trigger; the view;
      `DROP FUNCTION keep_add(integer, shop_add_kept_reason, text)` and the new
      `keep_add`; `apply_add`; the four owner functions (each with a
      `COMMENT ON FUNCTION` naming its errors and citing spec
      catalog/volume-drafts and ADR-007); then grants: `REVOKE EXECUTE` on the
      four from `PUBLIC, anon, discovery_worker, service_role`; `REVOKE` and
      `GRANT EXECUTE` on `keep_add` as
      `20261215000200_shop_add_processing.sql:255-261` does;
      `REVOKE UPDATE, DELETE ON shop_add, shop_add_added, shop_add_kept, shop_add_purchase FROM authenticated`;
      `REVOKE INSERT ON shop_add_added, shop_add_kept FROM authenticated`;
      `REVOKE ALL` on the three new tables
      `FROM anon, authenticated, discovery_worker`, then
      `GRANT SELECT … TO authenticated, discovery_worker`. Run
      `mise run check:sql -- supabase/migrations/20261220000100_settle_kept_adds.sql`.
- [ ] **Step 5: Regenerate the snapshot:** `mise run db:dump`.
- [ ] **Step 6: Run green:** `mise run db:test` — PASS, every file, snapshot
      current. Then `mise run db:test --reverse` — PASS.
- [ ] **Step 7: Red check (D3, the view's CASE order):** in the migration,
      comment out the `WHEN w.shop_add_id IS NOT NULL THEN 'withdrawn'` line
      (`-- DISABLED FOR RED CHECK`), so a withdrawn add falls through to
      `queued`. `mise run db:test` — FAIL: `withdraw_add: Withdrawing twice`
      reads `queued`. Restore; grep for the marker; `mise run db:test` — PASS
      (the snapshot matches again).
- [ ] **Step 8: Red check (keep_add on a withdrawn add):** comment out its
      withdrawn return (`-- DISABLED FOR RED CHECK`). `mise run db:test` — FAIL:
      `a withdrawn add stays withdrawn` (a kept row exists for 31140). Restore;
      grep; `mise run db:test` — PASS.
- [ ] **Step 9: Python still green against the new schema:**
      `uv run --locked pytest tests/discover/test_adds.py -q` — PASS (the old
      `_DUE` and the three-argument `keep_add` call still resolve).
- [ ] **Step 10: Commit**
      `feat(schema): an add carries its copy's status; kept adds name their 出版社 and are settled by the owner (#280, #281)`.

### Task 2: The processor: due by `next_retry_at`, named and chosen 出版社, withdrawn

Size: 1 h.

**Files:**

- Modify: `scripts/discover/adds.py`, `tests/discover/test_adds.py`

**Interfaces:**

- Consumes: `shop_add_state.next_retry_at`, `publishers`, `state = 'withdrawn'`;
  `shop_add_publisher_choice`; `keep_add(…, publishers integer[])`;
  `choose_add_publisher`, `retry_add`, `withdraw_add` (called as `postgres` in
  tests) (Task 1).
- Produces:
  - `RETRY_NOT_FOUND` removed;
    `_DUE = "FROM shop_add_state AS s LEFT JOIN shop_add_publisher_choice AS c ON c.shop_add_id = s.shop_add_id WHERE s.state = 'queued' OR s.next_retry_at <= now()"`;
    `has_work` and `due_adds` take no `retry` parameter.
  - `Add(id: int, isbn: str | None, title: str | None, publisher_id: int | None = None)`;
    `due_adds` selects `c."出版社_id"` fourth.
  - `WITHDRAWN = "withdrawn"`.
  - `_Keep(reason, detail=None, publishers: list[int] | None = None)`.
  - `_one_publisher(conn, c, chosen: int | None = None) -> int`: returns
    `chosen` when given, without reading 出版社; otherwise as today, and several
    matches raise `_Keep("ambiguous", f"{n} publishers", publishers=ids)`.
  - `describe(conn, c, publisher_id: int | None = None)`;
    `_decision(conn, isbn, cands, publisher_id=None)`; `settle` passes
    `add.publisher_id`.
  - `_keep(conn, add, reason, detail, publishers=None)` calls
    `keep_add(%s, %s::shop_add_kept_reason, %s, %s::integer[])`.
  - `_outcome(conn, add, copy)` reads `state, reason::text`: `ADDED` for a copy;
    `WITHDRAWN` for state `withdrawn`; else the reason, or `ADDED`. In
    `_write`'s `_Keep` branch, after `_keep`, the outcome is
    `_outcome(conn, add, None)` when that is `WITHDRAWN` (detail None), else the
    keep's reason and detail (ruling R2). The report line is `ADD_KEPT`, detail
    `withdrawn`.

- [ ] **Step 1: Write the failing tests** in `test_adds.py` (a helper
      `op(dsn, add_id)` returns the add's `op_id`):
  - `test_adds_publishers_named`: `publisher(dsn, "集英社")` and
    `publisher(dsn, "集英")` (both match the oneshot record's 集英社); add
    `ONESHOT`; stub as `test_adds_ambiguous`. Pass 1: `settle` → `"ambiguous"`;
    `state` = `("kept", "ambiguous", "2 publishers")`; `publishers` from
    `shop_add_state` names both ids, 集英 first. Then `SELECT retry_add(op)` as
    postgres: the add is in `due_adds` again (spec: A kept ambiguous add is
    retried). Pass 2: `"ambiguous"` again, `client.calls == [ONESHOT, ONESHOT]`.
    Then `choose_add_publisher(op, <集英社 id>)`; `due_adds` gives the add with
    `publisher_id` = that id. Pass 3: `"added"`, and the new 体現形's
    `出版社_id` is 集英社's (spec: A 出版社 is chosen).
  - `test_adds_withdrawn_not_looked_up`: add A (`NOTFOUND`) kept `not_found` 8
    days ago (direct insert, as `test_adds_not_found_retried_after_a_week`);
    `withdraw_add(op(A))`; `adds.has_work(conn)` false;
    `adds.process(conn, client, Report())` is `{}` and `client.calls == []`
    (spec: A withdrawn add is not looked up; Review Focus 1). Add B the same,
    not withdrawn: `(found,) = adds.due_adds(conn)`; then `withdraw_add(op(B))`;
    `adds.settle(conn, StubClient({NOTFOUND: fixture("ndl-isbn-notfound.xml")}), found, report)`
    is `"withdrawn"`; B's state is `withdrawn`; no `shop_add_kept` row for B;
    the report item is `ADD_KEPT` with detail `withdrawn` (Review Focus 2).
  - Extend `test_adds_not_found_retried_after_a_week`: an add kept `ambiguous` 8
    days ago is not in `due_adds` (spec: Other kept adds are not retried).
- [ ] **Step 2: Run red:**
      `uv run --locked pytest tests/discover/test_adds.py -q` (Docker up) —
      FAIL: `test_adds_publishers_named` (`publishers` is NULL: `_one_publisher`
      passes no ids), `test_adds_withdrawn_not_looked_up` (`settle` returns
      `not_found`). The extended week test passes already (no reason but
      `not_found` was ever due); it pins `_DUE`'s rewrite.
- [ ] **Step 3: Implement** as Interfaces. The module docstring's line about
      weekly retries names `add_retry_interval()`.
- [ ] **Step 4: Run green:** `uv run --locked pytest tests/discover -q` and
      `mise run check:py` — PASS.
- [ ] **Step 5: Red check (the chosen 出版社):** in `_one_publisher`, ignore
      `chosen` (`# DISABLED FOR RED CHECK`); `test_adds_publishers_named` fails
      at pass 3 (`"ambiguous"`, not `"added"`). Restore; grep.
- [ ] **Step 6: Commit**
      `feat(discover): adds are due by next_retry_at, name their matching 出版社 and use the owner's choice (#281)`.

### Task 3: The app: an add says which status its copy gets

Size: 1.5 h.

**Files:**

- Modify: `app/shop/adds.js`, `app/shop/sync.js`, `app/shop/scan.js`,
  `app/shop/app.js`, `app/shop/i18n.js`, `app/shop/shop.css`, `app/shop/sw.js`
  (`VERSION`), `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `shop_add.copy_status`, `shop_add_state.copy_status` and `購入_id`,
  `set_add_status` (Task 1).
- Produces, in `adds.js`:
  - `ADD_STATUSES = ["want", "queued", "research"]`.
  - `statusChoice(selected = "want") -> HTMLElement`: a
    `div.add-status[role=radiogroup]` with `aria-label` from `addStatus`,
    holding one `button[type=button][data-status]` per status, labelled by
    `data-i18n="status.<s>"`, `aria-pressed` true on `selected`; a click presses
    that button and unpresses the others.
  - `chosenStatus(group) -> string`: the pressed button's `data-status`.
  - `saveAdd({ isbn, title, note, copy_status = "want" }, send)`: the payload
    and the device's add carry `copy_status`.
  - `setAddStatus(addOpId: string, status: string, label: string, send = syncNow)`:
    `enqueue("add_status", { add_op_id, status }, apply, { label })`, where
    `apply` sets the local add's `copy_status` if the device has it.
  - `knownAdds()`: each add gains `copy_status` (server row, else the local add,
    else `want`) and `bought` (`購入_id != null`); a queued `add_status` entry
    for the add overrides `copy_status` (latest wins).
  - `renderAdds(adds)`: an add that is not bought and whose state is `unsent`,
    `queued` or `kept` gets `statusChoice(add.copy_status)` and
    `data-copy-status`.
- Produces, in `sync.js`: `replayAdd` sends `copy_status` only when the payload
  has one (an older entry sends none: Review Focus 3); `REPLAY.add_status` calls
  `db.rpc("set_add_status", { add_op_id, status })` through `withRetry` and
  `timedRequest`; `SETTLED.add_status` is true when the snapshot's row for
  `add_op_id` has that `copy_status`; `mirrorAdds` copies `copy_status`.
- Produces, in `scan.js`: the untracked result holds `statusChoice()` before
  「追加」, and `shop:add`'s detail is `{ isbn, copy_status }`.
- Produces, in `app.js`: `statusChoice()` inserted into `#add-form` before its
  submit button at load, and pressed back to `want` after a save; the form and
  `shop:add` pass `copy_status` to `saveAdd`; one delegated click on `#adds`: a
  `button[data-status]` whose status differs from the add's calls
  `setAddStatus(li.dataset.opId, status, <title or ISBN>, sync)`;
  `attentionText` names an entry by `payload?.label ?? item.meta?.label ?? …`.

- [ ] **Step 1: Extend the stack tests** (each a few lines in an existing test):
  - `test_add_online_sent`: the server's add has `copy_status` `want` (spec:
    Default is want). Then inject, with `INJECT_OUTBOX`, an `add` entry in the
    old shape
    (`payload: {isbn: _isbn13("978400998879"), title: null, note: null}`, with
    `op_id`, `created_at`, `attempts: 0`, `last_error: null` as
    `test_checkout_offline_once` injects), tap `#send`; the server has that add,
    `copy_status` `want` (Review Focus 3).
  - `test_title_search_offers_add`: before 「追加」, tap
    `form.get_by_role("button", name="調査中")`; the server row is
    `(None, "queued", "research")`; the add's `#adds li` has
    `data-copy-status="research"` and its 調査中 button `aria-pressed="true"`
    (spec: Added for research).
  - `test_add_offline_sent_online`: `_add_scanned` gains a
    `status: str | None = None` argument that taps that label in `#scan-result`
    first; here 購入保留中, offline; once online, one server add with
    `copy_status` `queued` (spec: Chosen offline).
  - `test_add_outcome_shown`: after the kept outcome shows, tap 調査中 in the
    add's row; poll until the server's `copy_status` is `research`; state still
    `kept` (spec: A kept add's status set to research). Its no-button assertion
    is replaced in Task 4.
  - `_server_adds` returns `(id, state, copy_status)`; adjust its callers.
- [ ] **Step 2: Run red:**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -q -k "add_online_sent or title_search_offers_add or add_offline_sent_online or add_outcome_shown"`
      — FAIL: no 調査中 button in the form; `copy_status` `want` where
      `research` or `queued` is expected.
- [ ] **Step 3: Implement** as Interfaces; labels `addStatus` (ja 状態, en
      Status); CSS
      `.add-status { display: flex; flex-wrap: wrap; gap: 0.4rem; }` beside the
      `#adds` rules. `mise run shop:version`.
- [ ] **Step 4: Run green:** the Step 2 command, and
      `uv run --locked pytest tests/app -q` — PASS.
- [ ] **Step 5: Red check:** in `replayAdd`, drop `copy_status` from the upsert
      (`// DISABLED FOR RED CHECK`); `test_title_search_offers_add` fails
      (`want`, not `research`). Restore; grep; `mise run shop:version`.
- [ ] **Step 6: Commit**
      `feat(shop): an add says which status its copy gets (#280)`.

### Task 4: The app: kept adds ask for the owner

Size: 2.5 h (one stack test and its world, and the UI).

**Files:**

- Modify: `app/shop/adds.js`, `app/shop/sync.js`, `app/shop/app.js`,
  `app/shop/index.html`, `app/shop/i18n.js`, `app/shop/shop.css`,
  `app/shop/sw.js` (`VERSION`), `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `shop_add_state.next_retry_at`, `publishers`, `state` `withdrawn`;
  `retry_add`, `choose_add_publisher`, `withdraw_add` (Task 1); `setAddStatus`,
  `statusChoice`, `knownAdds` (Task 3).
- Produces, in `adds.js`:
  - `retryAdd(addOpId, label, send = syncNow)`,
    `chooseAddPublisher(addOpId, publisherId: number, label, send = syncNow)`,
    `withdrawAdd(addOpId, label, send = syncNow)`: `enqueue` kinds `add_retry`
    `{add_op_id}`, `add_publisher` `{add_op_id, 出版社_id}`, `add_withdraw`
    `{add_op_id}`, meta `{label}`.
  - `knownAdds()`: each add gains `next_retry_at`, `publishers` (array or null)
    and `action` (`"retry"`, `"publisher"`, `"withdraw"` or null) from the
    queued entries of those kinds; sorted with the adds `needsOwner` counts
    first, each group newest first.
  - `needsOwner(add) -> boolean`: `state === "kept"`, reason not
    `already_tracked`, no `action`.
  - `renderAdds(adds, now = new Date())`, per add, after the lines it draws
    today: with an `action`, the state line reads `addState.unsent` and the `li`
    has `data-action`, no buttons. A withdrawn add reads `addState.withdrawn`. A
    kept add that `needsOwner`: for `not_found`, `p.next` with `nextLookup`
    (date `M/D` of `next_retry_at`, local) when `next_retry_at` is after `now`,
    else `lookupSoon`; with two or more `publishers`, `p.choose`
    (`choosePublisher`) and one `button.publisher.primary[data-publisher-id]`
    per 出版社, its text the `native_name`; `button.retry.primary` (`retryAdd`)
    unless `title_only`; `button.withdraw` (`withdrawAdd`) unless bought; all
    inside `div.actions`. `already_tracked` keeps its 登録済み reason line and
    gets no buttons.
- Produces, in `sync.js`: `REPLAY` kinds `add_retry` (`retry_add`),
  `add_publisher` (`choose_add_publisher`, args `{add_op_id, 出版社_id}`),
  `add_withdraw` (`withdraw_add`), each an RPC as `add_status`; `SETTLED`:
  `add_retry` and `add_publisher` when the row exists and its state is not
  `kept`, `add_withdraw` when it is `withdrawn`; `DATA_ERROR` gains `^P0002$`.
- Produces, in `index.html`: in `#queue`, after `#unsent`:
  `<p id="kept-adds" role="status" hidden><span data-i18n="keptAdds">要確認の追加</span> <button type="button" id="kept-adds-count">0</button></p>`.
- Produces, in `app.js`: `renderQueue` sets `#kept-adds-count` to the count of
  `knownAdds()` that `needsOwner`, hiding `#kept-adds` at 0; tapping the count
  shows the search panel, awaits `renderSearch()`, then
  `$("#adds").scrollIntoView()`. The `#adds` click handler gains `.retry` →
  `retryAdd`, `.publisher` → `chooseAddPublisher` (with
  `Number(dataset.publisherId)`), `.withdraw` → `window.confirm` of the add's
  title or ISBN, a newline, and `t("confirmWithdraw")`, then `withdrawAdd`.
- CSS: `#kept-adds` as `#unsent` (`--muted`); `#adds .actions` flex, wrap,
  `gap: 0.4rem`; `#adds .next, #adds .choose` `--muted`;
  `#adds li[data-state="withdrawn"] .state` `--muted`.

- [ ] **Step 1: Write the failing stack test**
      `test_kept_adds_ask_for_owner(stack, world, shop_signed_in)`. World, as
      postgres, ISBNs `K = [_isbn13(f"97840099887{n}") for n in range(4)]`,
      `p_a = _publisher(conn, PUBLISHER, "Kaimono")`,
      `p_b = _publisher(conn, PUBLISHER_B, "Kaimono B")`:
  - K0 added, `created_at` now − 3 days, `shop_add_added` onto `world["d"]`;
  - K1 already tracked: `keep_add(id, 'already_tracked')`, created now − 2 days;
  - K2 kept `not_found` 2 days ago (direct `shop_add_kept` insert with
    `modified_at`), created now − 1 day;
  - K3 kept `ambiguous`:
    `keep_add(id, 'ambiguous', '2 publishers', ARRAY[p_a, p_b])`, created now.

  The stack's worker cannot log in outside `test_stack.py`'s worker tests, so
  K3, once queued, is never looked up. Then `_fresh(page)`,
  `_open_search(page)`, and assert:
  - `#kept-adds` visible, `#kept-adds-count` `2`; the first two `#adds li` are
    K3 then K2; K1 shows 登録済み and no button (spec: Kept adds counted and
    listed first).
  - K2's `.next` reads `次回照会 {M/D}`, the date computed in the page from the
    server's `next_retry_at`, which is 5 days from now within a minute (spec:
    Next retry shown).
  - Review Focus 5: `page.evaluate` imports `adds.js` and returns the text of
    `renderAdds([{…K2's add, next_retry_at: <an hour ago>}])[0]`; it contains
    まもなく照会 and no `/`-date.
  - K3 shows 出版社を選ぶ and a button per publisher; tap the one named
    `PUBLISHER_B`; poll until the server's K3 is `queued` and its
    `shop_add_publisher_choice` is `p_b`; the count reads `1` (spec: 出版社
    chosen from the app).
  - Offline: tap K2's 取り下げる, accepting the dialog
    (`page.once("dialog", lambda d: d.accept())`); `#kept-adds` hidden, K2's
    `li` has `data-action="withdraw"`; the server's K2 is still `kept`. Online,
    dispatch `visibilitychange`; poll until it is `withdrawn`; the count stays
    hidden (spec: Withdrawn offline).

- [ ] **Step 2: Extend** `test_add_outcome_shown`: replace
      `expect(item.locator("button")).to_have_count(0)` with 再照会 and
      取り下げる visible, and the count `1`. After its Task 3 status tap,
      `keep_add(add_id, 'ambiguous', NULL)` as postgres, `#send`; tap 再照会;
      poll until the server's state is `queued`; `#kept-adds` hidden (spec:
      Retry from the app). And `test_error_classes` gains
      `classifyError({ code: "P0002", message: "no add" }, 400)` → `"attention"`
      (Review Focus 4).
- [ ] **Step 3: Run red:**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -q -k "kept_adds_ask_for_owner or add_outcome_shown or error_classes"`
      — FAIL: no `#kept-adds`; no 再照会; P0002 is `stop`.
- [ ] **Step 4: Implement** as Interfaces, with the labels of Global Constraints
      in both languages. `mise run shop:version`.
- [ ] **Step 5: Run green:** the Step 3 command, then the whole shop file:
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -q` —
      PASS (the other add, checkout and attention tests run against the new
      grants: design Risks).
- [ ] **Step 6: Red check (the overlay):** in `knownAdds`, skip the outbox
      actions (`// DISABLED FOR RED CHECK`); `test_kept_adds_ask_for_owner`
      fails offline (the count still reads `1` after 取り下げる). Restore; grep;
      `mise run shop:version`.
- [ ] **Step 7: Commit**
      `feat(shop): kept adds are counted, listed first, and retried, withdrawn or given a 出版社 from the app (#281)`.

### Task 5: Verify, and the deploy step

Size: 30 min, plus one `check:stack` run, and the owner's Gate 4.

**Files:**

- Modify: `deploy/README.md` (step 17),
  `openspec/changes/settle-kept-adds/tasks.md` (ticks)

- [ ] **Step 1:** `deploy/README.md` gains `### 17. Settling kept adds`: the
      Owner steps below, in the form of step 16 (each command one line, the DSN
      from `op` inside `env`, `--dry-run` first). `mise run format`;
      `mise run check:md-lint -- deploy/README.md`.
- [ ] **Step 2:** `mise run check`; `mise run db:test`;
      `uv run --locked pytest -q` (the non-stack suite, as CI runs it);
      `mise run check:stack`;
      `mise exec -- openspec validate settle-kept-adds --strict`. All pass.
- [ ] **Step 3:** `grep -rn "DISABLED FOR RED CHECK" supabase scripts app tests`
      and `grep -n "RETRY_NOT_FOUND" -r scripts tests` show nothing.
- [ ] **Step 4:** every row of the Scenario → test table has a passing test;
      paste the table into the completion report, with the stack run's summary
      line. No glossary row is added
      (`jj diff --from main --stat -- docs/domain/` is empty).
- [ ] **Step 5:** anything found and not fixed becomes a sub-issue of #281
      (search first); the other kept cases stay with #309.

## Owner steps (deploy)

After the PR merges (confirm `gh pr view <N> --json state` reads `MERGED` and
`git log origin/main` has the squash commit). Order matters: the new worker
calls `keep_add` with four arguments and reads `next_retry_at`, so the schema
goes first; the old worker runs fine on the new schema meanwhile.

1. **Mac:** `mise run deploy:tunnel`, then `deploy:migrate -- --dry-run` and
   `deploy:migrate` as in step 16 (`MIGRATE_DSN` set by `env` from `op`).
   Expected: `20261220000100_settle_kept_adds.sql` listed, then `applied`.
2. **Mac:** `mise run deploy:sync` (the shop files and the worker's build
   context).
3. **OWNER, on euterpe** (step 12):
   `cd /volume1/docker/manga-megami && sudo /usr/local/bin/docker compose build worker && sudo /usr/local/bin/docker compose up -d worker`,
   then `sudo /usr/local/bin/docker compose logs --tail 20 worker`. Expected:
   `schedule: next run <date>T03:30:00+09:00`, and within a minute an `adds: …`
   summary line, never `adds: failed`.
4. **OWNER, on the phone:** the shop updates through its version check. The
   strip shows 要確認の追加 with a count. Add 2 (9784065462263) shows
   its 次回照会
   date; set it to 調査中. Add 1 (9784825101210): 再照会. After the next add
   tick (a minute), it names its two 出版社: choose one, or, if they are one
   publisher entered twice (Gate 1 question 8), say so and they are merged
   first. The add form and an untracked scan offer 買いたい / 購入保留中 /
   調査中.

## Scenario → test

Key: `300:` / `310:` the pgTAP file; `py:` `tests/discover/test_adds.py`; `wk:`
`tests/deploy/test_shop_stack.py`.

| Spec          | Scenario                                  | Test                                                                                   | Task |
| ------------- | ----------------------------------------- | -------------------------------------------------------------------------------------- | ---- |
| volume-drafts | ISBN-only add                             | `300: shop_add isbn only: state is queued` (+ `copy_status` want)                      | 1    |
| volume-drafts | Add for research                          | `300: shop_add for research`                                                           | 1    |
| volume-drafts | Status outside the add's choices rejected | `300: shop_add status outside the choices rejected (23514)`                            | 1    |
| volume-drafts | Status of a kept add changed              | `310: set_add_status: Status of a kept add changed`                                    | 1    |
| volume-drafts | Status of an added add is fixed           | `310: set_add_status: Status of an added add is fixed (55000)`                         | 1    |
| volume-drafts | Status of a bought add is fixed           | `310: set_add_status: Status of a bought add is fixed (55000)`                         | 1    |
| volume-drafts | Empty add rejected                        | `300: shop_add empty rejected` (existing)                                              | —    |
| volume-drafts | Price barcode rejected                    | `300: shop_add 192 rejected` (existing)                                                | —    |
| volume-drafts | Replayed add                              | `300: shop_add op_id ignore-duplicates` (existing); `300: … writes once at aal2`       | 1    |
| volume-drafts | One outcome at a time                     | `300: shop_add outcome exclusive: withdrawn and kept together fail at commit`          | 1    |
| volume-drafts | Unknown work added                        | `py: test_adds_new_work` (existing; `want` copy on `purchase_list`)                    | —    |
| volume-drafts | The add's status is the copy's            | `310: apply_add known work: the copy takes the add's status (research)`                | 1    |
| volume-drafts | Another volume of a known work            | `py: test_adds_known_work` (existing)                                                  | —    |
| volume-drafts | Already tracked                           | `310: apply_add already tracked` (existing)                                            | —    |
| volume-drafts | Nothing found                             | `py: test_adds_not_found` (existing)                                                   | —    |
| volume-drafts | A not-found add is retried after a week   | `py: test_adds_not_found_retried_after_a_week` (now through `next_retry_at`)           | 2    |
| volume-drafts | A not-found add waits for its next retry  | `py: test_adds_not_found_retried_after_a_week`; `310: next_retry_at … 5 days from now` | 1, 2 |
| volume-drafts | Other kept adds are not retried           | `py: test_adds_not_found_retried_after_a_week` (the ambiguous add)                     | 2    |
| volume-drafts | Ambiguous match                           | `py: test_adds_ambiguous` (existing)                                                   | —    |
| volume-drafts | Several matching 出版社 are named         | `py: test_adds_publishers_named` (pass 1); `310: keep_add names the matching 出版社`   | 1, 2 |
| volume-drafts | Duplicate records of one book are merged  | `py: test_adds_duplicate_records_merged` (existing)                                    | —    |
| volume-drafts | Existing 著作 without a volume number     | `py: test_adds_known_work_no_volume_kept` (existing)                                   | —    |
| volume-drafts | Existing 巻 without an ISBN               | `py: test_adds_volume_without_isbn_kept` (existing)                                    | —    |
| volume-drafts | Title-only add                            | `py: test_adds_title_only_no_request` (existing)                                       | —    |
| volume-drafts | A kept ambiguous add is retried           | `310: retry_add: A kept ambiguous add is retried`; `py: test_adds_publishers_named`    | 1, 2 |
| volume-drafts | A 出版社 is chosen                        | `py: test_adds_publishers_named` (pass 3)                                              | 2    |
| volume-drafts | A 出版社 the add does not name is refused | `310: choose_add_publisher: A 出版社 the add does not name is refused (22023)`         | 1    |
| volume-drafts | A withdrawn add is not looked up          | `py: test_adds_withdrawn_not_looked_up`                                                | 2    |
| volume-drafts | An added add cannot be withdrawn          | `310: withdraw_add: An added add cannot be withdrawn (55000)`                          | 1    |
| volume-drafts | A bought add cannot be withdrawn          | `310: withdraw_add: A bought add cannot be withdrawn (55000)`                          | 1    |
| volume-drafts | Withdrawing twice                         | `310: withdraw_add: Withdrawing twice`                                                 | 1    |
| volume-drafts | The worker cannot withdraw                | `310: withdraw_add: The worker cannot withdraw (42501)`                                | 1    |
| shopping-pwa  | Default is want                           | `wk: test_add_online_sent`                                                             | 3    |
| shopping-pwa  | Added for research                        | `wk: test_title_search_offers_add`                                                     | 3    |
| shopping-pwa  | Chosen offline                            | `wk: test_add_offline_sent_online`                                                     | 3    |
| shopping-pwa  | A kept add's status set to research       | `wk: test_add_outcome_shown`                                                           | 3    |
| shopping-pwa  | Kept adds counted and listed first        | `wk: test_kept_adds_ask_for_owner`                                                     | 4    |
| shopping-pwa  | Next retry shown                          | `wk: test_kept_adds_ask_for_owner`                                                     | 4    |
| shopping-pwa  | Retry from the app                        | `wk: test_add_outcome_shown`                                                           | 4    |
| shopping-pwa  | 出版社 chosen from the app                | `wk: test_kept_adds_ask_for_owner`                                                     | 4    |
| shopping-pwa  | Withdrawn offline                         | `wk: test_kept_adds_ask_for_owner`                                                     | 4    |

41 scenarios, every one with a test: 32 in `catalog/volume-drafts`, 9 in
`client/shopping-pwa`. Thirteen are covered by existing tests unchanged.

## Rulings

Where this plan reads the design one way among several:

- **R1.** `authenticated` also loses INSERT on `shop_add_added` and
  `shop_add_kept`. D6 lists only UPDATE and DELETE, and says INSERT is kept on
  `shop_add` and `shop_add_purchase`; nothing the owner runs writes the other
  two, and design call 4 makes the functions the only way to change an add once
  made.
- **R2.** A pass whose `_Keep` decision meets a withdrawn add reports
  `withdrawn`, as D8 has `_outcome` do for `apply_add`; otherwise the report
  would say `not_found` for an add the owner had just withdrawn.
- **R3.** "The add's status is the copy's" is pinned in 310 by giving two
  fixture adds a status (one on the new-体現形 path, one on the
  体現形-exists path), not by parametrizing `test_adds_new_work` (the design's
  mapping): `apply_add` reads the status, and the processor only passes the
  add's id. One fewer database world.
- **R4.** Three of the design's four new stack tests are folded into existing
  ones or into `test_kept_adds_ask_for_owner`: "Added for research" into
  `test_title_search_offers_add` (the form path; the scan path is "Chosen
  offline"), "Withdrawn offline" into the kept-adds world.
- **R5.** The status group needs an accessible name; it gets `addStatus` (状態 /
  Status), read by screen readers only. Not in D13's list: the owner may rename
  it.
- **R6.** `retry_add` on a queued add returns `queued` without writing (D6's
  "safe to repeat"); it cannot tell a repeat from a first call on a queued add,
  and either way the add is looked up on the next pass.
- **R7.** The status buttons show on an `unsent` add too: its `add_status`
  replays after the add itself (replay order is creation order).

## Other open changes

- **receipt-details archives first** (proposal): this change's "Processing adds
  a found volume to the want list" delta is written against its text. This
  change archives after it.
- **pwa-theme-and-icons** is being implemented and will likely merge first. This
  change's UI uses `class="primary"` and only `--muted`, `--error` and `--line`,
  so its `test_every_token_used_is_defined` passes on the new CSS. Whichever
  merges second rebases over the other's `shop.css`, `index.html` and `sw.js`,
  and reruns `mise run shop:version` (the `VERSION` line always conflicts).
- **Migration name:** if another change lands a migration timestamped after
  `20261220000100` first, rename this one past it before merging (it is not
  deployed until then).

## Sizing

| Task                                | Size    |
| ----------------------------------- | ------- |
| 1. Schema, pgTAP, `manga.sql`       | 3.5 h   |
| 2. Processor and its tests          | 1 h     |
| 3. App: an add's status             | 1.5 h   |
| 4. App: kept adds ask for the owner | 2.5 h   |
| 5. Verify, deploy step              | 30 min  |
| **Total**                           | **9 h** |

As the design's 9 h: its schema and pgTAP rows are Task 1; its app and stack
rows are Tasks 3 and 4; verification is folded from its stack row. The owner's
deploy steps are not in it.
