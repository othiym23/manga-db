# Receipt Details Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Purchases in yen or dollars with per-line discounts, tax as printed,
uncatalogued lines, past receipts, duplicates and the three why-bought facts;
origin records for every 体現形 and 個別資料; the Airtable purchases loaded; a
reconciliation script for past receipts; and the 会計 board to enter it all.

**Architecture:** Three new migrations: origins (D22) first, so its backfill
reads the old `purchase_item`; then the receipt schema (D1–D12), which reshapes
the purchase tables, carries rows over and replaces `record_purchase` and
`apply_add`; then the derived functions and views (D4, D5, D7, D11). The
discovery worker and the loaders write origins; a new loader step reads
Airtable's 購入; `scripts/receipts/` matches CSV transcriptions and records them
through `record_purchase`; the board (`app/shop/`) sends the new payload.

**Tech Stack:** PostgreSQL 17 (Supabase), pgTAP, Python 3.14 (psycopg 3,
openpyxl new), plain ES modules tested in bun and Playwright WebKit.

**Spec:** `openspec/changes/receipt-details/proposal.md` and the deltas under
`openspec/changes/receipt-details/specs/` (the authority);
`openspec/changes/receipt-details/design.md` (D1–D22, Calls for the owner 1–19)
and `receipt-examples.md`. Executors read the deltas and the design beside this
plan. Where this plan and a delta disagree, the delta wins: stop and say so.

## Global Constraints

- **NDL:** no NDL request, even read-only, without the owner's OK in that
  session. This change needs none: the record identifiers come from the recorded
  live fixtures `tests/discover/fixtures/oai-jpro-book-page.xml` and
  `ndl-isbn-wanted.xml`; every other test uses stubs. Every agent brief repeats
  this rule.
- **No euterpe:** no ssh, no tunnel, no query. Every euterpe step below is
  marked OWNER or Mac (owner present) and runs only at deploy.
- **Airtable:** reads are pre-approved (schema re-export, loader dry runs);
  never write to Airtable; never read or print `.env`.
- **Migrations:** "A schema change is a new migration; never edit one that has
  been deployed." This change's three files are new and undeployed until Task
  12, so a later task may edit an earlier task's file of this change.
- **`manga.sql`:** "`mise run db:dump` regenerates `manga.sql` (never edit it by
  hand; ADR-005)."
- **Names (ADR-008, D17):** every new identifier is English; no glossary row is
  added.
- **Money (schema rule, D2):** amounts `numeric(10, 2)`, never negative, beside
  the `currency` enum (`jpy`, `usd`); "a CHECK can require whole yen" through
  the discriminator; "Sums go through views that group by currency."
- **Keys (ADR-006):** every FK `ON DELETE RESTRICT`; audit columns and
  `update_modified_at()` triggers on every new table; `FD:` lines in
  `COMMENT ON TABLE`; the discriminator FDs `購入_id -> currency` and
  `purchase_line_id -> currency` go in `000_harness.test.sql`'s `fd_exemption`.
- **Grants:** every new function `REVOKE EXECUTE … FROM PUBLIC, anon, …` and an
  explicit `GRANT` (#114 stays open).
- **Transactions (ADR-007):** SERIALIZABLE; Python writers retry 40001 with
  `db.retry_serializable`.
- **Secrets:** DSNs only from `LOAD_DSN`/`MIGRATE_DSN` in the environment, set
  from `op` at call time; never on a command line `mise run` echoes.
- **Owner commands** (README, this plan) are single lines with no `\`.
- **Markdown:** `mise run format` on every changed `.md`, then
  `mise run check:md-lint -- <file>`.
- **VCS:** jj only: `timeout 60 jj commit -m "$(cat <message file>)"` per task,
  messages written to a file; never `git commit`/`checkout`/`rebase`/`stash`/
  `worktree`; ask before `jj git push`.
- **Tests carry their weight** (`~/.claude/rules/tests-carry-their-weight.md`):
  extend an existing test's world before adding a new one; parametrize only over
  different branches.
- **Red checks** (`~/.claude/rules/red-check-disables-only-the-fix.md`): show a
  new test failing by disabling only the mechanism (marked
  `-- DISABLED FOR RED CHECK` in SQL, `# DISABLED FOR RED CHECK` in Python and
  `// DISABLED FOR RED CHECK` in JavaScript), never by stashing or reverting
  files; grep for the marker after restoring, in the directory that holds it. A
  red check must be able to fail: say which case fails and why the disabled form
  gives a different answer.
- **A red tree between tasks (pre-flight C3).** Task 2's schema change makes
  `tests/load/test_stores.py` and `tests/seed/test_seed.py` fail until Task 6,
  and the checkout tests in `tests/deploy/test_shop_stack.py` (run only by
  `mise run check:stack`) until Task 8. Each of those tasks says so. Task 2
  fixes `tests/discover/test_adds.py` itself.
- **Shared name cases (pre-flight D7).** The three cases of D9's name split live
  once, in `tests/store_name_cases.json` (a list of
  `{"title", "english_name", "japanese_name"}`). The migration test (the SQL
  split), `test_stores.py::test_split_name` (Python) and
  `tests/app/test_shop_receipt.py` (which passes the file's cases to bun for
  `splitStoreName`) all read it; none repeats the cases inline.

## Review Focus

1. **A discount at half a cent.** 10% of $44.95 is $4.495, and in IEEE doubles
   `44.95 * 10` is exactly 449.5, so the float form
   `Math.round(price * percent) / 100` also gives $4.50 (checked: no two-decimal
   price at 10% fails). Where floats do fail is 15% of $4.10, which is $0.615:
   half up gives $0.62, the float form $0.61. Expected: $4.50 for 10% of $44.95,
   $0.62 for 15% of $4.10, $1.40 for 10% of $13.99, ¥64 for 10% of ¥635. Test:
   `bun: discountFor half-up`, whose 4.10-at-15 case is the one the red check
   fails (Task 8).
2. **An Airtable store in Canada.** `config.COUNTRY_MAP` maps `Canada` to `ca`,
   which has no default zone (D10), so the fill trigger raises and would fail
   the whole stores step. Expected: that store is reported `SKIPPED` ("no
   default time zone for ca; add it in Studio with a zone") and the step goes
   on. Test: `py: test_stores.py::test_store_without_default_zone_is_skipped`
   (Task 6).
3. **An Airtable purchase linking a copy a board purchase already bought.**
   Expected: the line is not loaded (one purchase line per copy, D3), the
   purchase loads without it, and the report names the copy; no 23505 stops the
   step. Test: `py: test_purchases.py::test_copy_with_a_board_line_is_skipped`
   (Task 7).
4. **A receipt recorded at a store and minute an unreplaced purchase holds**
   (`購入_natural_key`). Expected: that receipt is reported `refused` with the
   other 購入's label, nothing is written for it, and the run goes on to the
   next receipt. Test: `py: test_record.py::test_same_store_and_minute_refused`
   (Task 11).
5. **A board time in a daylight-saving gap** (2026-03-08 02:30 at an
   `America/Los_Angeles` store does not exist). Expected: no error; the purchase
   is recorded at 03:30 PDT, the next existing minute. Test:
   `bun: wallTimeToInstant DST gap` (Task 8).

---

## File Structure

| Path                                                                                                         | Responsibility                                                                                   | Task    |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------ | ------- |
| `supabase/migrations/20261219000100_origins.sql`                                                             | D22: origin enum, tables, `check_origin`, `item_provenance`, backfill, `dismiss_discovered`      | 1       |
| `supabase/migrations/20261219000200_receipt_details.sql`                                                     | D1–D3, D4–D6 tables, D8 table and `is_followed`, D9, D10, `record_purchase`, `apply_add`, grants | 2, 3    |
| `supabase/migrations/20261219000300_purchase_views.sql`                                                      | derived functions, `discovery_began_at`, the five views, `discount_program_savings`              | 4       |
| `supabase/tests/340_provenance.test.sql`                                                                     | catalog/provenance in SQL                                                                        | 1       |
| `supabase/tests/300_purchases.test.sql`                                                                      | catalog/purchases: amounts, lines, stores, past receipts, duplicates, prior and work facts       | 2, 3    |
| `supabase/tests/310_add_processing.test.sql`                                                                 | `apply_add`: line link, work fact, duplicates, origins                                           | 2, 3    |
| `supabase/tests/350_purchase_facts.test.sql`                                                                 | derived totals, labels, the why-bought views, savings                                            | 4       |
| `tests/load/test_receipt_details_migration.py`                                                               | the backfill and the carry-over of old rows (one world)                                          | 1, 2, 6 |
| `tests/store_name_cases.json`                                                                                | D9's three name-split cases, read by the migration test, `test_split_name` and the bun test (D7) | 2, 6, 8 |
| `tests/discover/test_adds.py`                                                                                | the line shape and the store's names, fixed with the schema change (C3)                          | 2       |
| `tests/discover/test_runner.py`                                                                              | the run id the runner passes down (C2)                                                           | 5       |
| `tests/receipts/conftest.py`                                                                                 | `migrated_db` and the `sys.path` for `scripts/load` and `scripts/receipts` (C6)                  | 10      |
| `tests/load/test_provenance_check.py`                                                                        | the deploy check's test (under `tests/load/`, where `migrated_db` is, C6)                        | 12      |
| `scripts/load/ndl.py`, `scripts/discover/*.py`                                                               | record ids, lane and run passed to `create_volume`, origin rows                                  | 5       |
| `scripts/load/ledger.py`, `stores.py`                                                                        | origin on insert; the name split; `repoint`                                                      | 6, 11   |
| `scripts/load/purchases.py`, `__main__.py`, `report.py`, `config.py`                                         | the Airtable purchases step (D21); `config.py` gains the 購入 table and its primary field        | 7       |
| `scripts/seed/seed.py`, `seed/store-layouts.toml`                                                            | the new store columns                                                                            | 6       |
| `app/shop/receipt.js` (new)                                                                                  | pure: money, discounts, store-clock times, name split, old-payload translation                   | 8       |
| `app/shop/cart.js`, `app.js`, `lists.js`, `scan.js`, `i18n.js`, `index.html`, `cache.js`, `sync.js`, `sw.js` | the board (D13)                                                                                  | 8, 9    |
| `scripts/receipts/` (new)                                                                                    | `transcripts.py`, `match.py`, `workbook.py`, `record.py`, `__main__.py`                          | 10, 11  |
| `scripts/deploy/provenance_check.py` (new)                                                                   | the read-only deploy check (Migration plan step 3, Risks 1, 7, 9)                                | 12      |
| `deploy/README.md`, `mise.toml`                                                                              | step 16, restore note, repair recipe; the `receipts:*` and `deploy:provenance-check` tasks       | 11, 12  |
| `pyproject.toml`, `uv.lock`                                                                                  | `openpyxl` (dev group)                                                                           | 11      |

**Plan choices beyond the design** (each small; each listed for the owner at
Gate 3):

- **Three migration files, not one.** Origins come first in their own file, so
  the D22 backfill reads `purchase_item` before D1 reshapes it (the design's
  order, now by file name). The views are a third file. The receipt file is
  written in Task 2 and extended in Task 3.
- **`item_provenance`**, a `security_invoker` view, one row per 個別資料 with
  its origin and its 体現形's and the source records they name. The spec says
  both "SHALL be readable together"; the design names no view for it.
- **`time_zone` is not written to the stores ledger.** D9 said the migration
  adds `time_zone` to each store's ledger `written`, but `ledger._insert` keeps
  only the managed columns (`RETURNING` of `d.values`), and the loader does not
  manage the zone (the trigger fills it, and the owner edits it). So the rewrite
  only replaces `title` with the two names.
- **A JS module `app/shop/receipt.js`** holds the board's pure functions, so bun
  tests them for a few milliseconds each instead of a WebKit test apiece.
- **The board's money fields keep their element names** (`price`, `total`,
  `tax`) and gain siblings; only the payload changes shape.

---

### Task 1: Origin records (schema, backfill, dismissal)

Size: 3 h.

**Files:**

- Create: `supabase/migrations/20261219000100_origins.sql`
- Create: `supabase/tests/340_provenance.test.sql`
- Modify: `supabase/tests/200_triage_dismissal.test.sql`,
  `supabase/tests/000_harness.test.sql` (only if an exemption is needed; none is
  expected: every origin table is keyed by the row it describes)
- Create: `tests/load/test_receipt_details_migration.py`
- Modify: `manga.sql` (db:dump)

**Interfaces:**

- Produces (design D22, names exact):
  - `CREATE TYPE origin_source AS ENUM ('airtable_load', 'discovery', 'shop_add', 'checkout', 'reconciliation', 'manual')`.
  - `release_origin (体現形_id PK → 体現形, source, originated_at, created_by, created_via, audit)`,
    CHECK `source NOT IN ('checkout', 'reconciliation')`; `item_origin` the same
    keyed by `個別資料_id`. `created_by` default
    `COALESCE(NULLIF(current_setting('role'), 'none'), session_user)`,
    `created_via` default `current_setting('application_name')`.
  - `release_origin_airtable`, `item_origin_airtable` (row id, `source_table`
    not blank, `airtable_record` CHECK `^rec[A-Za-z0-9]{14}$`; PK all three).
  - `release_origin_harvest (体現形_id PK → release_origin, ndl_run_id → ndl_run, record_identifier)`
    with `record_identifier text` nullable, not blank when given (G2: every
    discovery origin has its run and lane; the record id is kept where the
    source gives one); `release_origin_search` adds
    `discovery_source_id → discovery_source`;
    `release_origin_shop_add (体現形_id PK, shop_add_id UNIQUE → shop_add_added)`;
    `item_origin_shop_add (個別資料_id PK → item_origin, shop_add_id UNIQUE, FK (shop_add_id, 個別資料_id) → shop_add_added)`,
    with `shop_add_added` replacing its `UNIQUE (個別資料_id)`
    (`shop_add_added_個別資料_id_key`, from 20261215000100) by
    `UNIQUE (shop_add_id, 個別資料_id)` in this migration (C10): two adds can be
    added onto one copy, a non-bought add's `want` copy and a later bought add
    that takes it (D12, D22). Before dropping the old key, grep the migrations
    and `scripts/` for an `ON CONFLICT (個別資料_id)` that names it.
  - `check_origin()`: SECURITY DEFINER,
    `CONSTRAINT TRIGGER … DEFERRABLE INITIALLY DEFERRED`, AFTER INSERT
    on 体現形 and 個別資料 and AFTER INSERT OR UPDATE on each origin table; the
    rules of D22 "One origin per row, enforced"; 23514 naming the row.
  - `item_provenance` (security_invoker): `個別資料_id`, `item_source`,
    `item_originated_at`, `item_created_by`, `購入_id` (through the old
    `purchase_item (購入_id, 個別資料_id, …)`; it has no `purchase_line_id` yet,
    C1), `item_shop_add_id`, `体現形_id`, `release_source`,
    `release_originated_at`, `ndl_run_id`, `record_identifier`, `lane`
    (`harvest`|`search`|NULL), `discovery_source_id`, `release_shop_add_id`,
    `airtable_records text[]` (`source_table:record`, both levels). Task 2
    begins with `DROP VIEW item_provenance` (a view over `purchase_item` blocks
    its `ALTER`) and recreates it over the new shape with `purchase_line_id`
    added. This task's test touches no purchase column.
  - `dismiss_discovered(integer)` (still SECURITY INVOKER) deletes
    `item_origin`, and with the 体現形 its lane row and `release_origin`, before
    the rows. `authenticated` gets DELETE on `item_origin`, `release_origin`,
    `release_origin_harvest`, `release_origin_search`, as it has
    on 体現形 and 個別資料 for this function.
  - Grants: `discovery_worker` INSERT on `release_origin`, `item_origin`,
    `release_origin_harvest`, `release_origin_search`; `authenticated` SELECT on
    every origin table and the view, INSERT on `item_origin` (Task 3's
    `record_purchase` runs as the caller).

- [ ] **Step 1: Write the failing pgTAP file** `340_provenance.test.sql`
      (`BEGIN; … ROLLBACK;`, `pg_temp.as_role` as in `310`). Assertions, by
      description:
  - `origin tables: release_origin and item_origin keyed by their row; side tables exist`
  - `A row made by hand: a 個別資料 inserted with no origin is manual at commit, at its created_at, created_by postgres`
    (`SET CONSTRAINTS ALL IMMEDIATE` to fire the deferred trigger)
  - `A forgotten writer can be found: a copy inserted as discovery_worker with no origin is manual, created_by discovery_worker`
  - `Two origins rejected: a second release_origin for one 体現形 is 23505`
  - `A shop-add origin without its add rejected: item_origin shop_add with no side row is 23514 at commit`
  - `side row under another source rejected: a harvest row under airtable_load is 23514`
  - `A lane row without a record id: a release_origin_harvest row with NULL record_identifier commits (run kept); a blank one is 23514`
    (G2)
  - `shop_add_added key: two adds on one copy are two rows; the same add and copy twice is 23505`
    (C10: with the old UNIQUE (個別資料_id) the second add is 23505)
  - `discovery copy needs a discovery 体現形: 23514`
  - `A manual origin corrected: UPDATE to airtable_load plus a release_origin_airtable row commits; modified_at > created_at; created_by unchanged`
    (D1: `update_modified_at()` uses `now()`, the transaction's start, so the
    test inserts the manual origin with an explicit
    `created_at = now() - interval '1 day'` before the `UPDATE`; with the
    default `created_at` both stamps are equal and the assertion cannot pass)
  - `A correction missing its side row: the same UPDATE alone is 23514 at commit`
  - `item_provenance: a hand-made copy of a harvested 体現形 shows both origins, the run, the record and lane harvest`
    (the checkout half of "A copy bought at checkout of a discovered volume" is
    asserted in Task 3)
  - `grants: discovery_worker inserts release_origin; authenticated cannot insert release_origin (42501)`
  - In `200_triage_dismissal.test.sql`, extend the existing dismissal of a lone
    `pending` copy:
    `A dismissed candidate: the copy, the 体現形 and both origins are gone`.
- [ ] **Step 2: Write the failing migration test**
      `tests/load/test_receipt_details_migration.py::test_old_rows_carried_over`
      (pattern of `test_creator_names_migration.py`: copy migrations named
      before `20261219000100` to a temp dir, `migrate.main`, seed, copy the
      rest, `migrate.main` again). Seed one row by each old path, in one
      transaction each, as the old writers did: a discovered volume
      (`create_volume`'s inserts plus `seen_identifier`), a processed add
      (`apply_add` through the old function), a board purchase whose ISBN line
      made a copy (old `record_purchase`), a ledger-loaded 体現形 and copy with
      two `load_source` records (twins), a discovered row then named in the
      ledger (adopted), and a hand-made 体現形. Assert each row's origin:
      `shop_add` with its side rows, `checkout`, `discovery` (no lane row),
      `airtable_load` naming both records, `discovery` kept for the adopted row,
      and none for the hand-made one ("A discovered volume before origins",
      "Twin records", "A row nothing accounts for"). Tasks 2 and 6 add their
      assertions to this same world.
- [ ] **Step 3: Run** `mise run db:test` and
      `uv run --locked pytest tests/load/test_receipt_details_migration.py -q` —
      Expected: FAIL (`release_origin` does not exist).
- [ ] **Step 4: Write the migration**: types, tables, comments (`COMMENT ON`
      cites catalog/provenance and D22; `discovery_began_at`'s run-retention
      note waits for Task 4), `check_origin`, the view, grants,
      `dismiss_discovered` (`CREATE OR REPLACE`, same signature), then the
      backfill in D22's order (shop add, checkout, discovery, Airtable; nothing
      else), writing `created_by`/`created_via` = `migration`. The backfill
      inserts its rows in a statement before any new row exists, so the trigger
      checks them like any write.
- [ ] **Step 5: Run** both commands — Expected: PASS except the snapshot check;
      `mise run db:dump`, rerun, PASS. `mise run check:sql` passes.
- [ ] **Step 6: Red check:** comment out the `manual` fill in `check_origin`
      (`-- DISABLED FOR RED CHECK`), `mise run db:test`: "A row made by hand"
      fails; restore, `grep -rn "DISABLED FOR RED CHECK" supabase` is empty.
- [ ] **Step 7: Commit**
      `feat(schema): origin records for 体現形 and 個別資料 (#253)`.

### Task 2: Receipt currency, lines, stores and the carry-over (schema)

Size: 4 h.

**Files:**

- Create: `supabase/migrations/20261219000200_receipt_details.sql`
- Modify: `supabase/tests/300_purchases.test.sql`, `310_add_processing.test.sql`
  (the new signature and line shape), `000_harness.test.sql` (FD exemptions),
  and the tests that insert `小売店 (title)`: `050_store_layout`,
  `090_deferred_domains`, `095_read_surfaces`, `110_apply_naming_rule`,
  `320_shop_views`
- Modify: `tests/load/test_receipt_details_migration.py`
- Modify: `tests/discover/test_adds.py` (C3, below),
  `tests/store_name_cases.json` (create; D7)
- Modify: `manga.sql` (db:dump)

**Interfaces:**

- Consumes: Task 1's tables. The migration's first statement is
  `DROP VIEW item_provenance` (C1), and the view is recreated at its end over
  the new `purchase_item` with the full column list, `purchase_line_id`
  included.
- Produces (design D1–D6, D8 table, D9, D10, D12 signature):
  - `CREATE TYPE currency AS ENUM ('jpy', 'usd')`;
    `uncatalogued_kind ('magazine', 'doujinshi', 'goods', 'bag', 'unknown')`;
    `prior_kind ('no_copy_to_attach', 'isbn_not_in_database')`;
    `line_work ('followed_series', 'collected_work', 'new_work')`.
  - 購入: `currency NOT NULL`, `total`, `shipping`, `duties`, `settled_amount`,
    `settled_currency`, `prices_exclude_tax`, `tax_free`,
    `UNIQUE (id, currency)`, the whole-yen and non-negative CHECKs (D2);
    `total_jpy`, `total_usd`, `tax_jpy`, `shipping_jpy`, `fees_jpy` dropped.
  - `purchase_line`, `purchase_item (purchase_line_id PK, 個別資料_id UNIQUE)`,
    `shop_add_purchase (shop_add_id PK, purchase_line_id UNIQUE)`,
    `purchase_line_uncatalogued`, `purchase_line_discount`, `discount_program`,
    `discount_program_store`, `discount_program_fee`,
    `purchase_line_discount_program`, `purchase_tax`, `purchase_tax_base`,
    `purchase_line_prior_status`, `purchase_line_prior_kind`,
    `purchase_line_work`, each as D3–D6 and D8 give them.
  - `check_purchase_line()`: deferred constraint trigger on the line tables
    (D3), with D4's and D6's rules and D8's work rules; 23514 naming the line.
  - `is_followed(著作) RETURNS boolean` STABLE, `_LATEST`'s rule (D8); EXECUTE
    to `authenticated`, `discovery_worker`, `service_role`.
  - 小売店: `english_name NOT NULL`, `japanese_name`, `time_zone NOT NULL`,
    natural key `UNIQUE NULLS NOT DISTINCT (english_name, store_location)`,
    `title` dropped; `default_time_zone(territory) RETURNS text IMMUTABLE`
    (D10's table); trigger `fill_store_time_zone` (23502 naming the store with
    no zone; 22023 for a name not in `pg_timezone_names`). The split is a
    `pg_temp` function inside the migration, so the schema keeps no copy of it.
  - The ledger rewrite: `ingest.load_target` rows for `小売店`: `title` replaced
    by the two names in `from_source` and `written`.
  - The zone guard (C11): before it fills any zone, the migration raises, naming
    each store, when a store's country has no default zone (`ca`, `mx`), as the
    `fees_jpy` guard does; the trigger's 23502 stays for new rows (the scenario
    "A country with several zones").
  - `tests/discover/test_adds.py` (C3, the file this change's schema breaks):
    its setup's `INSERT INTO "小売店" (title)` (line 399) becomes
    `english_name`; its
    `INSERT INTO shop_add_purchase (shop_add_id, 購入_id, price_jpy)` (line 409)
    first inserts a `purchase_line` for the 購入 and then
    `shop_add_purchase (shop_add_id, purchase_line_id)`, and its reads of
    `price_jpy` read the line's `price`.
  - `record_purchase(op_id uuid, 小売店_id integer, purchased_at timestamptz, currency currency, lines jsonb, total numeric DEFAULT NULL, taxes jsonb DEFAULT '[]', prices_exclude_tax boolean DEFAULT false, tax_free boolean DEFAULT false, past_receipt boolean DEFAULT false, new_store_english_name text DEFAULT NULL, new_store_japanese_name text DEFAULT NULL, new_store_location text DEFAULT NULL, new_store_country territory DEFAULT NULL) RETURNS integer`
    (D12), the old signature dropped. This task: lines of all three kinds,
    discounts with `program_id`, taxes with bases, the new store, the prior
    facts, every copy `purchased`, status `in luggage`; `past_receipt` is
    accepted and changes nothing yet (Task 3). The trim uses
    `btrim(x, E' \t\r\n' || chr(12288))` or a regex over `[[:space:]]` and
    U+3000 (#246).
  - `apply_add(integer, jsonb)`, same signature: a bought add links its existing
    line (`purchase_item (purchase_line_id, 個別資料_id)`) instead of inserting
    a priced item. Nothing else changes here.
  - Grants: `authenticated` INSERT and SELECT on every table `record_purchase`
    writes, SELECT on `discount_program` and `discount_program_store` (the
    board's snapshot); `discovery_worker` INSERT on `purchase_item` and SELECT
    on `purchase_line`, as it had on the old shape.

- [ ] **Step 1: Write the failing pgTAP assertions** in `300_purchases.test.sql`
      (rewrite the existing calls to the new signature; keep each existing
      description, so the scenario table still finds them). New, by description:
  - `Dollar receipt with tax apart: currency usd, total 87.93, one tax row 6.98`
  - `Yen receipt settled in dollars / Dollar … / Yen …: settled amount and currency stored`
    (one block, three rows; the rate is Task 4's)
  - `Settled currency without an amount rejected: 23514`
  - `An online order's shipping in the receipt's currency: shipping 15.00 on a usd 購入`
  - `Duties on an overseas order: duties 1200 on a jpy 購入`;
    `Negative duties rejected: 23514`
  - `Fractional yen rejected: a line at 660.50 on a jpy 購入 is 22023 from record_purchase and 23514 by INSERT`
  - `A line in another currency rejected: a usd purchase_line on a jpy 購入 is 23503`
  - `Line with a member discount: price 13.99, one discount 1.40 named PROM DISC. 10%`
  - `Used copy with a price only: 440 with no discount row`
  - `Discount larger than the price rejected: 23514 naming the line`;
    `Discount on a line with no price rejected: 23514`
  - `Dollar receipt recorded: receipt A's five lines sum to 89.95 and 9.00 in discounts; total 87.93, tax 6.98`
  - `Currency given once: NULL currency is 22023; nothing written`
  - `New store created with the purchase: Manga Shinten (まんが新店) at 神保町, country jp, time zone Asia/Tokyo`
    (replaces the まんが新店 store of the existing block)
  - `New store name of full-width spaces: 22023, says blank (#246)`
  - `Unknown ISBN on a dollar receipt: the add's line is usd 44.99 with its discount`
  - `A bag on the receipt` and `Several of one item`, `A magazine by its code`:
    uncatalogued lines stored with kind, label, code, quantity and price; no
    copy created
  - Prior facts: `A wanted copy: want`; `A discovered copy: pending`;
    `A copy from the cart: in cart`;
    `A volume already owned is recorded as 複本: prior no_copy_to_attach` (one
    block, built here: a volume with one `shelved` copy plus an ISBN line; Task
    3 adds the new copy's status and "shelved copy unchanged" to this same
    block, D6); `An unknown ISBN: isbn_not_in_database`;
    `Receipt entered after the fact: pending, the status at the call`;
    `one prior fact per copy or ISBN line, none on an uncatalogued line`
  - Stores:
    `A combined name split / An English name alone / A Japanese name alone` are
    the migration test's (Step 2); here
    `Same English name and location rejected: 23505`,
    `Japanese store: Asia/Tokyo`, `American store: America/Los_Angeles`,
    `Zone set by hand: America/New_York`, `Not a time zone: 22023`,
    `A country with several zones: 23502 naming the store`
  - `is_followed: ongoing, finished (完結), cancelled (打ち切り), no ja 表現形, no 体現形`
    (five rows, one `results_eq`)
- [ ] **Step 2: Extend the migration test** world (Task 1's) with the old shapes
      D1 carries: a board purchase with `total_jpy`, `tax_jpy`, a copy line at
      660, an ISBN line that made a copy, an unprocessed bought add, an add
      processed by the old `apply_add`; a 購入 with both totals; stores
      `Kinokuniya Shinjuku Main Store (紀伊國屋書店 新宿本店)`, `Kinokuniya SF`
      (country `us`) and `まんが新店`, with ledger `load_target` rows. Before
      applying the new files, also insert a 購入 with `fees_jpy = 100` and
      assert `migrate.main` fails naming `fees_jpy`; delete it and apply again.
      Likewise insert a store with country `ca` and assert `migrate.main` fails
      naming that store (C11); delete it and apply again. Seed the split stores
      from `tests/store_name_cases.json` (the combined, English-alone and
      Japanese-alone titles; D7) beside `Kinokuniya SF`. Assert: currencies and
      totals; one `purchase_tax` at rate 10; the lines numbered by `created_at`
      then copy id, adds after; prior kind `isbn_not_in_database` only on add
      lines; a work row on the copy lines only; the split names and zones; the
      ledger rows carry the names and no `title`.
- [ ] **Step 3: Run** `mise run db:test` and the migration test — FAIL.
- [ ] **Step 4: Write the migration** in D1's order (types, new columns, new
      tables, carry-over, stores, functions, old columns last), and redefine
      `item_provenance` over the new `purchase_item`. Add the FD exemptions
      (`purchase_line`, `purchase_tax`, `purchase_tax_base`:
      `購入_id -> currency`; `purchase_line_discount`:
      `purchase_line_id -> currency`), each citing ADR-006 §7 and D19.
- [ ] **Step 5: Run** `mise run db:test`, the migration test and
      `uv run --locked pytest tests/tooling/test_db_tasks.py -q` (its pre-naming
      fixture inserts a 小売店 by `title`, which the split must carry) and
      `uv run --locked pytest tests/discover/test_adds.py -q` — PASS after
      `mise run db:dump`. `mise run check:sql` passes. The tree stays red for
      `tests/load/test_stores.py` and `tests/seed/test_seed.py` until Task 6 and
      for the checkout tests of `test_shop_stack.py` until Task 8.
- [ ] **Step 6: Red check:** make `check_purchase_line` return before the
      discount rule (`-- DISABLED FOR RED CHECK`): "Discount larger than the
      price rejected" fails; restore and grep.
- [ ] **Step 7: Commit**
      `feat(schema): receipts in yen or dollars, line discounts, tax as printed, store names and zones (#253)`.

### Task 3: Past receipts, duplicates, work facts and writers' origins (schema)

Size: 3 h.

**Files:**

- Modify: `supabase/migrations/20261219000200_receipt_details.sql` (Task 2's,
  undeployed)
- Modify: `supabase/tests/300_purchases.test.sql`,
  `310_add_processing.test.sql`, `340_provenance.test.sql`
- Modify: `manga.sql` (`tests/discover/test_adds.py` was fixed in Task 2)

**Interfaces:**

- Consumes: Task 2's `record_purchase`, `apply_add`, `is_followed`,
  `purchase_line_work`; Task 1's origin tables.
- Produces, in `record_purchase` (D12): copy lines reserve their copies first;
  ISBN lines in line order take the lowest-numbered accepted copy not taken by
  an earlier line; on a past receipt, an owned copy with no line first, never an
  `in cart` copy unless named; 55000 DETAIL `個別資料_id=N has a purchase line`;
  the 購入 `brought home`; the owned-before-the-call read under the same locks;
  `duplicate` per D12; a `purchase_line_work` row per copy line that is not a
  bought add's; an `item_origin` (`checkout`, or `reconciliation` when
  `past_receipt`) for each copy it creates. COMMENT ON rewritten, saying a
  concurrent replay is 40001, retried (#245).
- Produces, in `apply_add` (D8, D12, D22): the bought add's work row (`new_work`
  when it inserts the 著作; else `is_followed` evaluated before its
  own 体現形 is inserted); `duplicate` when an earlier line of the purchase
  holds that 体現形 or ISBN, or another owned copy exists; never an `in cart`
  copy; `release_origin`/`release_origin_shop_add` and
  `item_origin`/`item_origin_shop_add` for what it creates, for any add.

- [ ] **Step 1: Write the failing assertions.** In `300_purchases.test.sql`:
  - `Copies already marked purchased (アニメイト梅田店): past receipt, three purchased copies, one 購入 brought home, statuses kept`
  - `A shelved copy keeps its status (代官山 蔦屋書店)`;
    `A queued copy that was bought: purchased, prior status queued`;
    `A copy already on another receipt: 55000, nothing written`
  - `A copy already bought: still refused off a past receipt` (existing block,
    reworded)
  - `ISBN of a known volume with no wanted copy: only copy damaged, new copy purchased`
    (existing `isbn line new copy` block, changed from `shelved`)
  - `Two copies of one ISBN in one purchase: damaged only copy, two new copies, purchased then duplicate`
  - `A volume already owned is recorded as 複本: new copy duplicate, no_copy_to_attach, shelved copy unchanged`
    (Task 2's block, extended: add the new copy's status `duplicate` and the
    shelved copy unchanged to the world Task 2 built; no second world, D6. The
    scenarios' `not_on_list` and `on_list` lines are view facts, asserted in
    Task 4, D8)
  - `An owned volume's carted copy is a duplicate: in cart copy duplicate, prior in cart`
    (its line reads `on_list` in Task 4's `A further copy keeps its own facts`)
  - `A later-reconciled receipt doesn't take a copy bought on a newer purchase: new copy duplicate, the first copy keeps its line`
  - `A past receipt leaves a carted copy for the board: new copy purchased, carted copy still in cart`
  - `A carted copy and a second copy of its ISBN: carted purchased, second new copy duplicate`
  - `A bought copy records its work: followed_series`;
    `A past receipt keeps its work fact, dated: followed_series, created_at the call's time`
    (pin `now()` by comparing with `transaction_timestamp()`)
  - `A second copy at checkout: item_origin checkout, created_by authenticated; 体現形 origin unchanged`;
    `A copy made by reconciliation: item_origin reconciliation`
  - `record_purchase writes exactly one prior fact and at most one work row per catalogued line`
    (counts over receipt A's lines)
  - In `310_add_processing.test.sql` (extend existing blocks):
    `apply_add new work: … the 体現形 and copy have origin shop_add naming the add`
    ("Unknown work added", "An add creates a volume");
    `Bought add on a dollar receipt processed: the line keeps usd 44.99 and its discount, prior isbn_not_in_database`;
    `A processed add records where its work stands: followed_series, collected_work, new_work`;
    `An add that is not bought records no work: no work row; origins shop_add`;
    `A matched copy keeps its origin: the pending copy keeps discovery`;
    `Two bought adds of one ISBN: purchased then duplicate`;
    `A bought add takes the want copy an earlier add made: two shop_add_added rows for one copy, one purchase line`
    (C10; Task 1's `UNIQUE (shop_add_id, 個別資料_id)` allows it, the old key
    raised 23505);
    `A bought add of a volume already owned: new copy duplicate, the line is that copy's`;
    `One work fact per line: one row, written by apply_add`.
  - In `340_provenance.test.sql`:
    `A copy bought at checkout of a discovered volume: item_provenance gives the line, the 購入, the run and the record`.
- [ ] **Step 2: Run** `mise run db:test` — FAIL on the new descriptions.
- [ ] **Step 3: Implement** in the migration file. `record_purchase` order:
      replay check; store; 購入; lock every named copy and every copy of every
      ISBN line's 体現形 (`FOR UPDATE`, by id); read owned-before per
      体現形; then lines in order.
- [ ] **Step 4: Run** `mise run db:test`, `mise run db:dump`, rerun; and
      `uv run --locked pytest tests/discover/test_adds.py -q` — PASS.
- [ ] **Step 5: Red check:** in `record_purchase`, skip the owned-before read
      (`-- DISABLED FOR RED CHECK`): "A volume already owned is recorded as
      複本" fails with `purchased`; restore and grep.
- [ ] **Step 6: Commit**
      `feat(schema): past receipts, duplicates, work facts and origins in record_purchase and apply_add (#253)`.

### Task 4: Derived totals, labels and the why-bought views (schema)

Size: 2 h.

**Files:**

- Create: `supabase/migrations/20261219000300_purchase_views.sql`
- Create: `supabase/tests/350_purchase_facts.test.sql`
- Modify: `manga.sql`

**Interfaces:**

- Consumes: Tasks 1–3.
- Produces (STABLE SQL over the row type, granted to `authenticated` and
  `service_role`):
  - `net_price(purchase_line) RETURNS numeric`, `tax(購入) RETURNS numeric`,
    `derived_total(購入)`, `amount_paid(購入)`,
    `effective_rate(購入) RETURNS numeric(12, 4)` (replaced: settled per receipt
    unit, D2), `local_purchased_at(購入) RETURNS timestamp`,
    `label(購入) RETURNS text`, `discovery_began_at() RETURNS timestamptz`
    (COMMENT: a clean-up of `ndl_run` must keep the earliest `discover` row).
  - Views (security_invoker):
    `purchase_line_listing (purchase_line_id, 購入_id, listing line_listing)`,
    `purchase_line_discovery (purchase_line_id, 購入_id, discovery line_discovery)`,
    `purchase_line_why`, `purchase_line_unresolved`, `purchase_summary`,
    `discount_program_savings (discount_program_id, year, currency, discounts, fees)`,
    with the columns D7, D11 and D4 list; enums `line_listing`,
    `line_discovery`.

- [ ] **Step 1: Write the failing pgTAP file.** One fixture world: stores
      Kinokuniya SF (`us`) and Kinokuniya Shinjuku Main Store; a `discover`
      `ndl_run` started 2026-12-16; receipts A and B recorded with the two
      `want` lines (体現形 origin `airtable_load`), two `pending` lines
      (体現形 origin `discovery` 2026-12-15) and unknown ISBNs. The world also
      holds (C13) a `discount_program` (Kinokuniya member), its
      `discount_program_store` link to Kinokuniya SF, a `discount_program_fee`
      of 20.00 for 2026, and `purchase_line_discount_program` rows putting
      receipt A's five discounts under it; receipt B has none; and one discount
      on a Kinokuniya Shinjuku line outside any program. For D8 it also holds a
      second copy of a volume the owner already has (`shelved`) and one of a
      volume with a carted copy (`in cart`), both `duplicate`. Assertions, by
      description:
  - The derived totals, one `results_eq` per scenario:
    `Tax-inclusive prices and base (書泉ブックタワー)`,
    `Tax-inclusive prices, tax-exclusive base (代官山 蔦屋書店)`,
    `Prices before tax (紀伊國屋書店 新宿本店)`,
    `Tax-free sale (SHIBUYA TSUTAYA)`, `Dollar receipt with tax added`,
    `Line with a member discount: net price 12.59` (13.99 less 1.40, C12),
    `Shipping counts in the total`, `Duties count in the total`,
    `A line with no price`, `A bag on the receipt: derived total 671`,
    `A magazine by its code: net 8.09 in the total`
  - `Yen receipt settled in dollars: effective rate 0.0064`;
    `Dollar receipt settled in dollars` and `Yen receipt settled in yen`: NULL
    (the table cites these descriptions, C12)
  - Labels: `A San Francisco receipt`, `A Tokyo receipt`, `The zone corrected`
    (UPDATE the zone, label three hours later), `The list in label order`
    (`purchase_summary ORDER BY label`, with `total_differs`)
  - `The two dollar receipts` (the scenario's every fact, as one `results_eq`
    over `purchase_line_why`), `A discovered copy bought after it was found`,
    `A listed copy discovery found first`, `A listed copy the owner entered`,
    `An Airtable-origin volume bought in 2019`,
    `An Airtable-origin want copy bought after discovery began`,
    `An unknown ISBN bought after discovery began`,
    `An unknown ISBN bought before discovery began`,
    `A volume with no known origin`, `A bag is not covered`,
    `A further copy keeps its own facts` (D8: the shelved-copy 複本's line reads
    `not_on_list`, the carted copy's `on_list`; these are the facts of "A volume
    already owned is recorded as 複本" and "An owned volume's carted copy is a
    duplicate"), `A reconciled line: work, no listing, no discovery`,
    `A kept add awaits resolution` (`keep_add(…, 'not_found')`),
    `A processed add of each work kind` and `A queued add has no work record`
    (lines leave `purchase_line_unresolved` after `apply_add`, keep their
    facts), `Collected work later followed` (UPDATE 連載状況; still
    `collected_work`), `A line from before the fact was kept: no listing row` (a
    line inserted without a prior fact)
  - `A year's savings against the fee: 2026, usd, discounts 9.00, fees 20.00`;
    `Discount outside any program: counted in net_price, in no program's row`
- [ ] **Step 2: Run** `mise run db:test` — FAIL (functions do not exist).
- [ ] **Step 3: Write the migration.** `purchase_line_discovery` takes the
      origin rule first and the prior-kind rule only where the origin gives no
      row (D7), so a line never has two rows.
- [ ] **Step 4: Run** `mise run db:test`, `mise run db:dump`, rerun — PASS.
- [ ] **Step 5: Red check:** drop the origin-first guard
      (`-- DISABLED FOR RED CHECK`): a processed add gets two discovery rows and
      "A processed add of each work kind" fails; restore and grep.
- [ ] **Step 6: Commit**
      `feat(schema): derived totals, purchase labels and the why-bought views (#253)`.

### Task 5: The discovery worker records origins

Size: 2 h.

**Files:**

- Modify: `scripts/load/ndl.py` (`Candidate.record_id: str | None = None`;
  `parse` reads the item's `guid`), `scripts/discover/oai.py` (`_record` reads
  the header `identifier`), `scripts/discover/harvest.py`,
  `scripts/discover/search.py`, `scripts/discover/runner.py`,
  `scripts/discover/create.py`
- Test: `tests/discover/test_oai.py`, `test_ndl_isbn.py`, `test_create.py`,
  `test_search.py`, `test_harvest.py`, `test_runner.py` (C2)

**Interfaces:**

- Produces:
  - `@dataclass(frozen=True) class Origin: run_id: int; lane: Literal["harvest", "search"]; source_id: int | None = None`
    in `create.py`. It has no record id: `Candidate.record_id` is the one place
    the parsers put it (D7).
  - `create_volume(conn, run: Run, volume: str, isbn: str, issued: str | None, origin: Origin, record_id: str | None = None) -> int`:
    after the copy, `release_origin` and `item_origin` (`discovery`, `now()`)
    and always the lane row (`release_origin_harvest` or `_search`) with the run
    and, for search, the source; `record_identifier` is `record_id`, NULL when
    the source gave none, and the caller reports that record. The discovery
    delta wins over D22's "no lane row" (G2): a discovery origin always has its
    run and lane. If a case truly cannot carry them, the implementer stops and
    reports.
  - `harvest.handle(…, *, source=SOURCE, origin: Origin)` passes the candidate's
    `record_id`; `search.check_sources(…, run_id: int)`;
    `harvest.harvest(…, run_id: int)`.
  - `runner.run` takes the id with `client.gate.run.ensure()` when the gate has
    a `run` (the discover CLI's `locks.Gate`; `NdlRun.id` is `None` until
    `ensure()`, so "exists before the first request", D22, was wrong), and
    passes it to `harvest` and `check_sources`. `LocalGate` has no `run`:
    `tests/discover/test_runner.py` gives its gate a stub `run` whose `ensure()`
    returns the id of an `ndl_run` row the test inserted.

- [ ] **Step 1: Write the failing tests:**
  - `test_oai.py::test_parse_first_page`: extend, the first record's `record_id`
    is `oai:ndlsearch.ndl.go.jp:R100000137-I9784049525755`.
  - `test_ndl_isbn.py::test_parse_reads_creator_reading_series_issued`: extend,
    `record_id` is the item's `guid` from `ndl-isbn-wanted.xml`.
  - `test_create.py::test_creates_volume_manifestation_copy`: extend with an
    `Origin(run_id, "harvest")` and a record id: `release_origin` and
    `item_origin` are `discovery`, `created_by = 'discovery_worker'` (the
    fixture connects as that role), one `release_origin_harvest` row naming the
    run and record ("A harvested volume", "A harvested record becomes a
    candidate with its origin"); a second volume created in the same test with
    `Origin(run_id, "search", source_id)` and `record_id=None` has a
    `release_origin_search` row with the run, the source and NULL
    `record_identifier` (G2).
  - `test_runner.py` (the existing run test): extend, with the stub `run`, the
    run id reaches `harvest` and `check_sources` (C2).
  - `test_create.py::test_refused_insert_rolls_back`: extend, no origin row ("A
    refused creation leaves no origin").
  - `test_search.py::test_search_volume_records_its_source` (new; the stub
    client's reply creates one volume): a `release_origin_search` row with the
    run, the `guid` and the source's id ("A volume from the monthly search", "A
    search result becomes a candidate with its origin").
- [ ] **Step 2: Run** `uv run --locked pytest tests/discover -q` — FAIL.
- [ ] **Step 3: Implement**, passing the run id down from `runner.run`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/discover -q` and
      `mise run check:py` — PASS.
- [ ] **Step 5: Red check:** in `create_volume`, skip the lane insert
      (`# DISABLED FOR RED CHECK`): the harvest assertion fails; restore and
      grep.
- [ ] **Step 6: Commit**
      `feat(discover): discovered volumes record their run, NDL record and lane (#253)`.

### Task 6: Store readers and the loaders' origins

Size: 3½ h.

**Files:**

- Modify: `scripts/load/stores.py`, `scripts/load/ledger.py`,
  `scripts/seed/seed.py`, `seed/store-layouts.toml`
- Test: `tests/load/test_stores.py`, `test_load_volumes.py`,
  `test_discovered_adoption.py` (its discovered fixture rows gain a `discovery`
  origin, as `create_volume` now writes), `test_doujinshi.py`,
  `test_load_end_to_end.py`, `tests/seed/test_seed.py`,
  `tests/load/test_receipt_details_migration.py`

**Interfaces:**

- Produces:
  - `stores.split_name(title: str) -> tuple[str, str | None]`: D9's three cases
    (bracket with kana or kanji, no Japanese, Japanese only), on the NFC trimmed
    title. Natural key `{"english_name", "store_location"}`; values
    `english_name`, `japanese_name`, `store_location`, `homepage_url`,
    `country`, `notes` (no `time_zone`). A country for which
    `SELECT default_time_zone(%s)` returns NULL is reported `SKIPPED` (Review
    Focus 2); the list of countries lives only in the database (D7).
  - `ledger._insert`: when `d.target_table` is `体現形` or `個別資料`, also
    inserts `release_origin`/`item_origin` (`airtable_load`, `now()`) and one
    `*_origin_airtable` row (`d.source_table`, `d.source_record`), in the same
    transaction. `_adopt` and updates write none.
  - Seed TOML: `english_name =`, `japanese_name =`, optional `country`,
    `time_zone`; `seed.py` matches on `(english_name, store_location)` (the
    `title` uses at its lines 209, 289 and 295 change too).

- [ ] **Step 1: Write the failing tests:**
  - `test_stores.py::test_store_row_uses_小売店_columns`: the new columns.
  - `test_stores.py::test_split_name` parametrized over the cases of
    `tests/store_name_cases.json` (D7; "A combined name loaded").
  - `test_stores.py::test_store_without_default_zone_is_skipped` (Review Focus
    2).
  - `test_receipt_details_migration.py::test_old_rows_carried_over`: after the
    migration, `stores.load` with the world's Airtable records updates no row
    and reports no `KEPT_EDITED` ("Re-run after the split").
  - `test_load_volumes.py::test_japanese_volume_all_five_levels`: extend, the
    体現形 and copy have origin `airtable_load` naming `紙単行本` and the record
    ("A loaded volume", "A new volume loaded").
  - `test_discovered_adoption.py::test_record_with_same_isbn_adopts_discovered_copy`:
    extend, both rows keep `discovery` ("A discovered volume adopted by the
    loaders", "An adopted volume keeps discovery").
  - `test_doujinshi.py`: extend its first DB load test, the copy's origin names
    `同人誌` and the record.
  - `tests/seed/test_seed.py`: its `title` inserts and reads become
    `english_name`.
- [ ] **Step 2: Run** `uv run --locked pytest tests/load tests/seed -q` — FAIL
      (`test_stores.py` and `tests/seed` have been red since Task 2, C3).
- [ ] **Step 3: Implement.** Rewrite `seed/store-layouts.toml`'s six `title =`
      lines (lines 36, 116, 141, 159, 172, 176: Shosen Book Tower, animate
      Ikebukuro, Kinokuniya Shinjuku Main Store, Junkudo Ikebukuro Main Store,
      Comiket, COMITIA; C7) by D9's split (for example
      `english_name = "Shosen Book Tower"` and
      `japanese_name = "書泉ブックタワー"`).
- [ ] **Step 4: Run** `uv run --locked pytest tests/load tests/seed -q` and
      `mise run check:py` — PASS.
- [ ] **Step 5: Red check:** return early from the origin write in
      `ledger._insert` (`# DISABLED FOR RED CHECK`): the volumes assertion fails
      (the copy is `manual`); restore and grep.
- [ ] **Step 6: Commit**
      `feat(load): stores split their names; loaded rows record their origin (#253)`.

### Task 7: The Airtable purchases step (D21)

Size: 4 h.

**Files:**

- Modify: `airtable_schema.json` (re-exported), `scripts/load/config.py`
  (`"購入": "tblUYSZt2peIFw2Xa"` after `書籍`;
  `PRIMARY_FIELD["購入"] = "name"`), `scripts/load/__main__.py` (`STEPS`),
  `scripts/load/report.py` (`Kind.NAME_MISMATCH`)
- Create: `scripts/load/purchases.py`, `tests/load/test_purchases.py`

**Interfaces:**

- Consumes: ledger rows of `stores` (小売店) and `紙単行本`/`書籍` (個別資料).
- Produces:
  - `purchases.plan(records: list[dict], stores: dict[str, StoreRow], copies: dict[str, int], taken: set[tuple[int, datetime]], report: Report) -> tuple[list[Desired], dict[str, list[int]]]`
    (the 購入 rows, and each record's copy ids in 個別資料 id order).
    `StoreRow(id: int, country: str, time_zone: str, english_name: str, japanese_name: str | None)`
    (C4: there is no Airtable title once `title` leaves the ledger; the name
    check compares the store part of the purchase's `name` with `english_name`
    or `japanese_name`).
    `Desired(source_table="購入", target_table="購入", natural={小売店_id, purchased_at, store_transaction_id}, sticky=frozenset({"purchased_at"}))`.
  - `purchases.load(conn, records, report) -> dict[str, int]`: reads the ledger,
    plans, asserts the natural keys are distinct (#137), applies, then writes
    lines only for records whose 購入 is new in this run (`target_keys` before
    and after): `purchase_line` (no price), `purchase_item`,
    `purchase_line_work` by `is_followed`. Stops with a message when the stores
    or volumes ledger rows are absent.

- [ ] **Step 1: Re-export the Airtable schema** (pre-approved read):
      `uv run --locked python scripts/airtable-schema-export.py` from the main
      checkout, copy `airtable_schema.json` over the workspace's, and read
      `jj diff airtable_schema.json`. Any new field on 購入 or the tables it
      links: stop and ask the owner how it maps before Step 2.
- [ ] **Step 2: Write the failing tests** (pure `plan` tests use record dicts;
      the DB tests use `migrated_db`):
  - `test_plan_noon_in_the_store_zone`: Kinokuniya Shinjuku, 2025-12-27 →
    `2025-12-27T03:00Z` (part of "A purchase with its copies")
  - `test_collision_offsets`: three, no order id → 12:00, 12:01, 12:02 by
    `Created` then record id; `test_order_id_keeps_noon`; a minute in `taken` is
    skipped ("Collision offsets", "An order id tells purchases apart")
  - `test_same_order_id_same_day_merged`
  - `test_currency_rules` parametrized: only `total $`; only `total ¥`; both at
    a `us` store (usd, settled jpy); both at a `jp` store; neither ("A dollar
    purchase")
  - `test_name_mismatch_reported` ("The name disagrees")
  - `test_no_store_skipped` ("No store"); `test_fees_reported` ("Fees are not
    loaded"); `test_issues_and_digital_counted` ("Linked issues are counted");
    `test_shipping_in_yen_on_a_dollar_receipt_goes_to_notes`
  - `test_copy_on_two_purchases_earlier_keeps_it` ("A copy on two purchases")
  - DB: `test_load_purchase_with_copies` (three lines, no price, no prior fact,
    a work row each, no status change, no discovery row in
    `purchase_line_discovery`), then a second `load` writes nothing and reports
    no edit ("Re-run"), then `UPDATE 購入 SET purchased_at = …` and a third
    `load` inserts no second 購入
  - DB: `test_copy_with_a_board_line_is_skipped` (Review Focus 3)
- [ ] **Step 3: Run** `uv run --locked pytest tests/load/test_purchases.py -q` —
      FAIL.
- [ ] **Step 4: Implement** the step and register it.
- [ ] **Step 5: Run** `uv run --locked pytest tests/load -q` and
      `mise run check:py` — PASS.
- [ ] **Step 6: Red check:** drop the offset (`# DISABLED FOR RED CHECK`):
      `test_collision_offsets` fails; restore and grep.
- [ ] **Step 7: Commit**
      `feat(load): load Airtable purchases with their copies (#14, #253)`.

### Task 8: The 会計 board in yen or dollars

Size: 4 h.

**Files:**

- Create: `app/shop/receipt.js`, `tests/app/test_shop_receipt.py` (bun, as
  `test_shop_isbn.py`)
- Modify: `app/shop/cart.js`, `app.js`, `lists.js`, `i18n.js`, `index.html`,
  `cache.js` (snapshot gains `discount_program`, `discount_program_store`),
  `sync.js` (translates a queued old payload where entries leave the outbox, in
  `queued()`, so the pending list, the restore of a queued purchase to the board
  and the replay all see the new shape, C8), `sw.js` and the content version
  (`mise run shop:version`)
- Test: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Produces, in `receipt.js` (pure, no DOM):
  - `parseMoney(text: string, currency: "jpy"|"usd"): number | null` (NaN when
    invalid; yen whole, up to 8 digits; dollars up to 2 decimals and 8 digits
    before the point).
  - `formatMoney(amount: number, currency): string` (`¥1,430`, `$87.93`).
  - `discountFor(price: number, percent: number, currency): number`, half up in
    minor units with integer arithmetic.
  - `wallTimeToInstant(local: string, zone: string): Date` and
    `instantToWallTime(instant: Date, zone: string): string`
    (`YYYY-MM-DDTHH:MM`, `Intl.DateTimeFormat`; a gap time moves forward).
  - `splitStoreName(title: string): {english_name, japanese_name}` (D9).
  - `translateQueuedPurchase(payload: object): object`: an old payload
    (`total_jpy`, `tax_jpy`, `price_jpy`, `new_store_title`) to the new one; a
    new one unchanged.
  - `boardTotal(lines, tax, pricesExcludeTax): number | null` (明細の合計).
- Produces, the board payload (D12's argument names):
  `{op_id, 小売店_id | new_store_english_name, new_store_japanese_name, new_store_location, new_store_country, purchased_at, currency, lines: [{個別資料_id | isbn | uncatalogued, price, discounts}], total, taxes, prices_exclude_tax, tax_free}`.
- `lists.js`: `storeLabel(store)` is `english_name (japanese_name) location`;
  `storeKey(english_name, location)` and `sameStore` match on those.

- [ ] **Step 1: Write the failing bun tests** (`CASES` as in
      `test_shop_isbn.py`, one bun process):
  - `parseMoney`: `"1,430"` jpy → 1430; `"12.50"` jpy → NaN; `"12.50"` usd →
    12.5; `"123456789"` jpy → NaN; blank → null
  - `discountFor half-up`: 44.99 at 10 → 4.5; 44.95 at 10 → 4.5; 13.99 at 10 →
    1.40; 4.10 at 15 → 0.62; 638 jpy at 10 → 64; 635 jpy at 10 → 64 (Review
    Focus 1). Only 4.10 at 15 separates integer minor-unit arithmetic from the
    float form (D2).
  - `wallTimeToInstant`: `2026-12-04T13:00` in `America/Los_Angeles` →
    `2026-12-04T21:00:00Z`; `wallTimeToInstant DST gap`: `2026-03-08T02:30` →
    `2026-03-08T10:30:00Z` (Review Focus 5)
  - `splitStoreName`: the three D9 cases
  - `translateQueuedPurchase`: an old yen payload with `tax_jpy` 130 and
    `new_store_title` `Manga Shinten (まんが新店)` gives `currency: "jpy"`, one
    `taxes` row at rate 10, `price` per line and the split names; and the same
    for the payload of a restored queued board (C8). The split names come from
    `tests/store_name_cases.json`, which the test passes to bun (D7)
- [ ] **Step 2: Write the failing WebKit tests** in `test_shop_stack.py` (the
      `STORE` fixture gains `english_name`; its `小売店` SQL uses it; these
      tests have been red since Task 2, C3). Two new worlds, not three (G1):
  - `test_checkout_dollar_receipt` (new): a device clock in `Asia/Tokyo`
    (`timezone_id`), Kinokuniya SF (`us`), price fields labelled `$`, receipt
    A's five prices, 「割引を全明細に」 PROM DISC. 10% at 10 (discounts $1.40,
    $2.70, $1.20, $1.40, $2.30; one line then edited and restored), tax $6.98 at
    8.625, total $87.93, time 2026-12-04 13:00: 明細の合計 $87.93; the record is
    usd, `purchased_at` 21:00 UTC, label `2026-12-04 13:00 <store>` ("Dollar
    receipt totals compared", "Currency follows the store", "Discount on every
    line", "A receipt entered later", "Time on the store's clock"); then, in the
    same test, afterwards (G1): switch to a `jp` store, whose board is `¥`;
    switch it to `$` and it keeps `$` until recorded, then the board is `¥`;
    then a book at ¥660
    and 「＋ その他の明細」 袋 「レジ袋（中）」 ¥11: 明細の合計
    ¥671, two lines recorded, no copy for the bag ("Currency switched for one
    receipt", "A bag on the board")
  - `test_checkout_blank_prices`, `test_checkout_totals`: adjust to the new
    payload; unchanged assertions
  - `test_checkout_offline_once`: the new store is `Manga Shinten` (まんが新店);
    add: choosing 「新しい店…」 then キャンセル restores the previous store and
    its untouched state (#244); the #243 Enter assertion keeps passing; and (G1,
    C8) an old-shape `record_purchase` entry written into the outbox store while
    offline: the pending list shows its yen total, and online it becomes
    one 購入, `jpy` ("Checkout offline", "New store at checkout, offline", "An
    old queued purchase")
- [ ] **Step 3: Run** `uv run --locked pytest tests/app -q` and
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -q -k "checkout or queued"`
      — FAIL.
- [ ] **Step 4: Implement**; i18n keys Japanese first with English beside (D13's
      labels); `mise run shop:version`.
- [ ] **Step 5: Run** the two commands, and
      `uv run --locked pytest tests/app/test_shop_files.py -q` (precache and
      version) — PASS.
- [ ] **Step 6: Red check:** make `discountFor` use
      `Math.round(price * percent) / 100` (`// DISABLED FOR RED CHECK`): the
      4.10-at-15 case fails (0.61 for 0.62); the 44.95 case does not, so do not
      name it (D2); restore and `grep -rn "DISABLED FOR RED CHECK" app`.
- [ ] **Step 7: Commit**
      `feat(shop): the 会計 board takes dollars, discounts, tax rates and the store's clock (#253, fixes #244)`.

### Task 9: Further copies, 複本 and carting an owned volume

Size: 2 h.

**Files:**

- Modify: `app/shop/app.js` (`#scan-to-board` asks `confirmAnotherCopy`;
  `shop:cart-owned` handler), `scan.js` (`renderResult`: `button.cart-owned` for
  kind `owned`), `cart.js` (the 複本 mark), `i18n.js` (`confirmAnotherCopy`,
  `confirmCartOwned`; `sameIsbnOnBoard` and `sameIsbnInCart` removed)
- Test: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: Task 8's board; `addBoardIsbn(isbn)`; scan.js's `OWNED` set.
- Produces: `confirmCount(isbn): number` in `cart.js` (ISBN lines plus `in cart`
  copies of it); `isOwnedIsbn(isbn): boolean` from the snapshot.

- [ ] **Step 1: Write the failing WebKit tests:**
  - `test_checkout_same_isbn_twice` (rewrite): scan → no dialog; scan again →
    dialog, cancel → one line; scan a third time → dialog naming (1), confirm →
    two lines; record → `purchased` and `duplicate`. Then a world copy put
    `in cart`, and its ISBN typed → the dialog shows ("A second copy of an ISBN
    asks first", "A carted copy counts")
  - `test_cart_owned_from_lookup` (new; one `shelved` copy): scan-to-board its
    ISBN → no dialog, the line marked 「複本」; lookup → 「カゴに入れる」 →
    cancel → board unchanged, nothing queued; tap again → one dialog with both
    sentences → confirm → the board is shown with two lines; record → both new
    copies `duplicate`, the `shelved` copy unchanged ("An owned volume is
    marked 複本", "Cart an owned volume from the lookup, confirmed",
    "…cancelled", "One dialog when the volume is already in this purchase")
  - `test_typed_isbn_owned_offline`: extend, `button.cart-owned` is shown
    offline, and `button.cart` still is not ("Owned volume scanned", "Owned
    volume checked offline")
- [ ] **Step 2: Run**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -q -k "same_isbn or owned"`
      — FAIL.
- [ ] **Step 3: Implement**; `mise run shop:version`.
- [ ] **Step 4: Run** the same command and `tests/app` — PASS.
- [ ] **Step 5: Red check:** skip the `confirmCount` check in `#scan-to-board`
      (`// DISABLED FOR RED CHECK`): the rewritten test fails at the second
      scan; restore and grep.
- [ ] **Step 6: Commit**
      `feat(shop): confirm further copies, mark 複本, cart an owned volume (#253)`.

### Task 10: Reconciliation: transcriptions and matching

Size: 3 h.

**Files:**

- Create: `scripts/receipts/__init__.py`, `transcripts.py`, `match.py`
- Create: `tests/receipts/__init__.py`, `tests/receipts/conftest.py` (C6: like
  `tests/discover/conftest.py`, it loads `migrated_db` from
  `tests/load/conftest.py` and puts `scripts/load` and `scripts/receipts` on
  `sys.path`), `tests/receipts/test_match.py`, `tests/receipts/fixtures/` (cut
  down from the seven receipts: no staff names, no payment references)
- Data (gitignored, main checkout): `data/receipts/receipts.csv`, `taxes.csv`,
  one `<receipt>.csv` per receipt, converted from the seven TSVs; the headers
  (store, time, total, tax) from `receipt-examples.md`

**Interfaces:**

- Produces:
  - `transcripts.read(dir: Path) -> list[Receipt]`;
    `Receipt(id, store, store_location, japanese_name, country, purchased_at: datetime (naive, store clock), currency, total: Decimal | None, prices_exclude_tax, tax_free, store_transaction_id, notes, taxes: list[Tax], lines: list[Line])`,
    `Tax(rate, tax, base, base_includes_tax)`,
    `Line(line, code, addon, category, title, volume, qty, price, discount, discount_name, kind)`;
    a malformed file raises `TranscriptError(file, row, reason)`.
  - `match.normalize_title(s: str) -> str` (NFKC, no white space, casefold).
  - `match.read_volume(title: str, volume: str | None) -> tuple[str, str | None]`.
  - `match.Copy(id, manifestation_id, isbn, work_title, work_reading, volume, status, has_line, purchase_date, doujinshi: bool)`;
    `match.Catalogue(copies: list[Copy], manifestation_by_isbn: dict[str, int], owned_manifestations: set[int])`.
  - `match.Proposal(receipt: str, line: int, part: int, kind: Literal["isbn","title","category","uncatalogued"], copy_id: int | None, reasons: list[str], notes: list[str], candidates: list[Copy])`;
    `match.match_receipt(receipt: Receipt, catalogue: Catalogue) -> list[Proposal]`
    (quantity split into parts; D12's take order for ISBN lines; reasons and
    notes as D15 words them).
  - `match.derived_total(receipt: Receipt) -> Decimal | None` (D5's rule).

- [ ] **Step 1: Convert the transcriptions** with a throwaway script in the main
      checkout's `data/oneoff/` (gitignored); spot-check each receipt's line
      count against `receipt-examples.md`. Cut the fixtures.
- [ ] **Step 2: Write the failing tests** (pure; a `Catalogue` built in the
      test):
  - `test_half_width_title_with_volume` (`ｳｨｷｯﾄﾞｽﾎﾟｯﾄ(VOLUME1)`, "Half-width
    title with a volume notation")
  - `test_volume_in_hiragana` (`(だい4かん)` → 4); `test_leading_volume_number`
    (`2 凪のお暇`)
  - `test_category_only_line_has_no_proposal` ("Category-only line")
  - `test_isbn_line_needs_no_confirmation` ("ISBN line")
  - `test_quantity_two_is_two_copies` (¥1,320 → two at ¥660; "Two of one book");
    `test_uneven_split_listed`
  - `test_daikanyama_tsutaya_listed` (the fixture: the `queued` copy and
    9784065101384 listed; "代官山 蔦屋書店")
  - `test_maruzen_junkudo_future_adds` ("丸善ジュンク堂書店 梅田店")
  - `test_owned_elsewhere_and_cart_notes` (the two D15 notes, not reasons)
  - `test_derived_total_matches_the_receipts` parametrized over the seven
    fixtures' printed totals
  - `test_malformed_transcript_names_the_row`
- [ ] **Step 3: Run** `uv run --locked pytest tests/receipts -q` — FAIL.
- [ ] **Step 4: Implement.**
- [ ] **Step 5: Run** `uv run --locked pytest tests/receipts -q` and
      `mise run check:py` — PASS.
- [ ] **Step 6: Red check:** skip NFKC in `normalize_title`
      (`# DISABLED FOR RED CHECK`): the half-width test fails; restore and grep.
- [ ] **Step 7: Commit**
      `feat(receipts): read receipt transcriptions and match their lines (#253)`.

### Task 11: Reconciliation: the review workbook and the record step

Size: 3 h.

**Files:**

- Create: `scripts/receipts/workbook.py`, `record.py`, `__main__.py`
- Modify: `scripts/load/ledger.py` (`repoint`), `mise.toml` (`receipts:review`,
  `receipts:record`), `pyproject.toml` and `uv.lock` (`openpyxl` in the dev
  group: `uv add --dev openpyxl`)
- Create: `tests/receipts/test_review.py`, `tests/receipts/test_record.py`

**Interfaces:**

- Consumes: Task 10's `transcripts` and `match`; `record_purchase` (Task 3);
  `purchase_summary` (Task 4); the loaded 購入 ledger rows (Task 7).
- Produces:
  - `workbook.write_review(path: Path, receipts, proposals, loaded: dict[str, list[LoadedPurchase]]) -> None`
    (sheets About, Receipts, Lines; yellow fill on Record, Decision, copy id,
    kind, Notes; a Decision data validation
    `accept,use copy,not a book,leave unmatched`; a hidden column with each
    proposal as JSON).
  - `workbook.read_review(path: Path) -> Review` (per receipt `record: bool`;
    per line `decision`, `copy_id`, `kind`, `seen: dict`).
  - `record.catalogue(conn) -> match.Catalogue` (read-only transaction).
  - `record.stores(conn) -> dict[tuple[str, str | None], StoreInfo]` (read-only;
    key `(english_name, store_location)`), `StoreInfo(id: int, time_zone: str)`
    (C5).
  - `record.call_for(receipt, proposals, review, stores) -> dict`
    (`record_purchase`'s named arguments, `past_receipt` true,
    `op_id = uuid5(RECEIPT_NAMESPACE, receipt.id)`): a known store gives
    `小売店_id`; a new one gives `new_store_*` and takes its zone from
    `SELECT default_time_zone(country)`. The store-clock `purchased_at` is
    converted with `zoneinfo`; an ambiguous or nonexistent local time raises
    `TranscriptError` (D14, D16 step 2).
  - `record.record(conn, receipt, call, replaced: list[int], *, apply: bool) -> Outcome`
    (`recorded`, `replayed`, `skipped`, `refused`, with the reason and the
    `purchase_summary` row); in one SERIALIZABLE transaction, retried on 40001:
    delete each replaced 購入's prior facts, work rows, items, discounts,
    uncatalogued rows, lines, tax rows and the 購入; call; copy
    `store_transaction_id`, `order_url`, `shipping_method`, `notes` and a later
    `status` onto the new 購入; `ledger.repoint`.
  - `ledger.repoint(conn, target_table: str, old_keys: list[dict], new_key: dict) -> None`:
    moves each old key's `load_source` rows to the new key, keeps one
    `load_target` row for it (the others are deleted once their sources have
    moved, since two old keys collapsing onto one new key would collide on
    `load_target`'s primary key), and refreshes `written` from the row (C9: "A
    receipt may replace several loaded purchases").
  - CLI: `review [--dir data/receipts] [--out data/review]`,
    `record <review.xlsx> [--dir data/receipts] [--apply]`; reports to
    `data/review/receipts-record-<UTC timestamp>.csv`. `LOAD_DSN` from the
    environment only.

- [ ] **Step 1: Write the failing tests** (`migrated_db`; the fixtures of Task
      10 loaded as copies; no NDL, no network):
  - `test_review.py::test_review_writes_nothing` (row counts of every table
    unchanged; no `pg_stat_xact` clause, which sees only its own backend, D5;
    the workbook has a row per receipt and per line; "A review writes nothing to
    the database")
  - `test_review.py::test_round_trip` (write, fill a Decision with openpyxl,
    read back)
  - `test_record.py::test_dry_run_writes_nothing` ("A record run without apply")
  - `test_record.py::test_confirmed_twice_records_once` (アニメイト梅田店:
    one 購入, three lines, the second run `replayed`; "Confirmed twice")
  - `test_record.py::test_changed_catalogue_skips_the_receipt` (a proposed copy
    bought by `record_purchase` after the review; "The catalogue changed since
    the review")
  - `test_record.py::test_undecided_title_line_skips` ("A title line left
    undecided")
  - `test_record.py::test_doujinshi_copy_named` (`use copy` on a 同人誌 copy at
    ¥2,750; "A 同人誌 picked by the owner")
  - `test_record.py::test_receipt_replaces_loaded_purchase` (two loaded 購入
    at 12:00 and 12:01, an Airtable purchase split in two, with 40 of the
    receipt's copies between them, one store order id: after apply, one 購入 at
    the receipt's time with all lines and the order id, one `load_target` row
    (C9); then `purchases.load` with the same records writes nothing and reports
    no edit; "A receipt replaces the loaded purchase", "The loader runs again")
  - `test_record.py::test_same_day_no_shared_copy_left` ("Same day, no shared
    copy")
  - `test_record.py::test_same_store_and_minute_refused` (Review Focus 4)
- [ ] **Step 2: Run** `uv run --locked pytest tests/receipts -q` — FAIL.
- [ ] **Step 3: Implement**; add the two `mise.toml` tasks
      (`run = "uv run --locked python scripts/receipts review"` and `… record`).
- [ ] **Step 4: Run** `uv run --locked pytest tests/receipts tests/load -q` and
      `mise run check` — PASS.
- [ ] **Step 5: Red check:** skip `ledger.repoint` (`# DISABLED FOR RED CHECK`):
      the loader rerun in `test_receipt_replaces_loaded_purchase` inserts a
      second 購入 (the new key has no ledger row); restore and grep.
- [ ] **Step 6: Commit**
      `feat(receipts): review workbook and the record step, replacing loaded purchases (#253)`.

### Task 12: Deploy check, restore drill and the README

Size: 1½ h.

**Files:**

- Create: `scripts/deploy/provenance_check.py`,
  `tests/load/test_provenance_check.py` (C6: `migrated_db` is in
  `tests/load/conftest.py`; the test puts `scripts/deploy` on `sys.path`)
- Modify: `mise.toml` (`deploy:provenance-check`), `tests/deploy/test_stack.py`
  (`test_restore_drill`), `deploy/README.md`

**Interfaces:**

- Produces: `provenance_check.main(argv) -> int`, read-only over `LOAD_DSN`
  (`SET TRANSACTION READ ONLY`), printing: stores whose `english_name` has kana
  or kanji; purchase lines with no prior fact; `purchase_line_unresolved` rows;
  origin counts per source at each level; 体現形 and 個別資料 with no origin
  (with their ids); `discovery_began_at()`; `manual` origins whose `created_by`
  is not `postgres` or `migration`; origin rows with `modified_at > created_at`;
  rows with no origin created after the migration. Exit 0 always (a report, not
  a gate), 2 on a connection error.

- [ ] **Step 1: Write the failing tests:** `test_provenance_check.py` (one
      `migrated_db` world with one row per listed kind; the output names each);
      `test_restore_drill`: before the backup it inserts one 体現形 and copy
      with a non-manual origin and one with an Airtable side row (the stack's
      database holds none, so empty counts would be 0 = 0 and the test could not
      fail, D3), asserts those counts are non-zero, and after the restore
      `SELECT source, count(*) FROM release_origin` and `item_origin` are equal
      to the counts before, and no `manual` origin exists that the dump lacked
      ("A nightly backup restored").
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_provenance_check.py -q` — FAIL.
- [ ] **Step 3: Implement**, and write `deploy/README.md`:
  - **Step 16, receipt details**, every command one line; the owner's steps are
    those under "Owner steps on euterpe" below. It lists the zone guard (C11):
    the migration stops, naming each store whose country has no default zone
    (`ca`, `mx`), and the owner fixes those rows before deploying.
  - **Restore a backup:** the dump is custom-format (`pg_dump -Fc`);
    `restore.sh`'s `--single-transaction` must stay; a data-only restore needs
    `--disable-triggers` (Risks 5).
  - **Repairing an origin:** the one-transaction recipe (Risks 4).
- [ ] **Step 4: Run** the unit test, then `mise run check:stack` (minutes;
      includes `test_restore_drill` and the board tests) — PASS.
- [ ] **Step 5: Commit**
      `docs(deploy): receipt details deploy, origin repair, restore note; a provenance check (#253)`.

### Task 13: Verify and open the PR

Size: 1 h, plus the owner's Gate 4.

- [ ] **Step 1:** `mise run check`, `mise run db:test`,
      `uv run --locked pytest -q`, `mise run check:stack`,
      `mise exec -- openspec validate receipt-details --strict`. All pass.
- [ ] **Step 2:** Every row of the scenario → test table below has a passing
      test; paste the table into the completion report.
- [ ] **Step 3:** `git diff main -- docs/domain/glossary.md` is empty (no new
      rows, so no glossary checklist). `mise run format` on every changed
      Markdown file.
- [ ] **Step 4:** File what was found and not fixed as sub-issues of #253
      (search first). Rebase onto main (`jj git fetch`, `jj rebase`), set
      bookmark `rei/receipt-details`, push, open the PR with "Part of #253",
      `Fixes #14`, `Fixes #244`, `Fixes #245`, `Fixes #246`; check CI with
      `gh run list --branch rei/receipt-details --limit 1` and
      `gh run watch <id> --exit-status`. The PR body says that D22's sentence
      about the run id and its "no lane row" were corrected (C2, G2), that
      `shop_add_added`'s key changed (C10), and that the squash message is
      written by hand.

## Owner steps on euterpe

In one sitting, away from the worker's 03:30 JST (10:30 PST) run. Commands are
single lines (README step 16 carries them in full).

1. **Mac (owner present):** `mise run deploy:tunnel` in one terminal; in
   another, `deploy:migrate -- --dry-run` with `MIGRATE_DSN` from `op` as README
   step 5 does. Expected: the three new files listed, nothing applied.
2. **Mac:** the same without `--dry-run`. Expected: `applied` for each of the
   three files.
3. **Mac:** `mise run deploy:sync`.
4. **OWNER:** `sudo /usr/local/bin/docker compose build worker`, then
   `sudo /usr/local/bin/docker compose up -d worker`; the log shows the next
   run. The shop app updates through its version check.
5. **Mac:** `mise run deploy:provenance-check` with `LOAD_DSN` from `op`.
   Expected: no `manual` origin by `discovery_worker`, `authenticated` or
   `service_role`; the unattributed rows listed for the owner; the value of
   `discovery_began_at()`. **OWNER:** gives each listed store an English name in
   Studio.
6. **After the worker's next run:** the check again: each `discovered` line of
   its report has a `discovery` origin with a harvest or search row.
7. **Mac:** re-export the Airtable schema and diff it (Task 7, Step 1, again if
   Airtable changed since), then `mise run load -- --only 購入` with the loader
   environment of README step 11; read its review report.
8. **OWNER:** records the Kinokuniya member program, its stores and its fee in
   Studio.
9. **OWNER, the smoke test:** enters receipts A (2026-12-11 12:20) and B
   (2026-12-04 13:00) on the board in dollars, with their discounts and tax.
   Then, read-only: `purchase_summary` shows both labels and no `total_differs`;
   `purchase_line_why` shows the facts of "The two dollar receipts". This is
   also `shopping-pwa`'s on-device checklist item 7 (a real checkout, end to
   end).
10. **Mac, then OWNER:** `mise run receipts:review` with `LOAD_DSN`; the owner
    fills in the workbook; `mise run receipts:record -- <file>` (dry run); then
    the same with `--apply`. Each recorded receipt replaces the loaded purchase
    it matches.

## Scenario → test

Key: `pg (NNN):` a pgTAP description in `supabase/tests/NNN_*.test.sql`; `py:` a
pytest test; `bun:` a case in `tests/app/test_shop_receipt.py`; `wk:`
`tests/deploy/test_shop_stack.py`; `mig:`
`tests/load/test_receipt_details_migration.py::test_old_rows_carried_over`.

| Spec                             | Scenario                                                                  | Test                                                                                                                                                         | Task    |
| -------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------- |
| catalog/provenance               | A harvested volume                                                        | `py: tests/discover/test_create.py::test_creates_volume_manifestation_copy`                                                                                  | 5       |
| catalog/provenance               | A volume from the monthly search                                          | `py: tests/discover/test_search.py::test_search_volume_records_its_source`                                                                                   | 5       |
| catalog/provenance               | A loaded volume                                                           | `py: tests/load/test_load_volumes.py::test_japanese_volume_all_five_levels`                                                                                  | 6       |
| catalog/provenance               | A discovered volume adopted by the loaders                                | `py: tests/load/test_discovered_adoption.py::test_record_with_same_isbn_adopts_discovered_copy`                                                              | 6       |
| catalog/provenance               | An add creates a volume                                                   | `pg (310): apply_add new work: … origin shop_add naming the add`                                                                                             | 3       |
| catalog/provenance               | A second copy at checkout                                                 | `pg (300): A second copy at checkout`                                                                                                                        | 3       |
| catalog/provenance               | A copy made by reconciliation                                             | `pg (300): A copy made by reconciliation`                                                                                                                    | 3       |
| catalog/provenance               | A row made by hand                                                        | `pg (340): A row made by hand`                                                                                                                               | 1       |
| catalog/provenance               | A forgotten writer can be found                                           | `pg (340): A forgotten writer can be found`                                                                                                                  | 1       |
| catalog/provenance               | Two origins rejected                                                      | `pg (340): Two origins rejected`                                                                                                                             | 1       |
| catalog/provenance               | A shop-add origin without its add rejected                                | `pg (340): A shop-add origin without its add rejected`                                                                                                       | 1       |
| catalog/provenance               | A discovered volume before origins                                        | `mig`                                                                                                                                                        | 1       |
| catalog/provenance               | Twin records                                                              | `mig`                                                                                                                                                        | 1       |
| catalog/provenance               | A row nothing accounts for                                                | `mig`; `py: tests/load/test_provenance_check.py` (listed)                                                                                                    | 1, 12   |
| catalog/provenance               | A nightly backup restored                                                 | `py: tests/deploy/test_stack.py::test_restore_drill`                                                                                                         | 12      |
| catalog/provenance               | A manual origin corrected                                                 | `pg (340): A manual origin corrected`                                                                                                                        | 1       |
| catalog/provenance               | A correction missing its side row                                         | `pg (340): A correction missing its side row`                                                                                                                | 1       |
| catalog/provenance               | A copy bought at checkout of a discovered volume                          | `pg (340): A copy bought at checkout of a discovered volume`                                                                                                 | 3       |
| catalog/provenance               | A dismissed candidate                                                     | `pg (200): A dismissed candidate`                                                                                                                            | 1       |
| catalog/purchases                | Purchase with no amounts                                                  | `pg (300): purchase amounts optional`                                                                                                                        | 2       |
| catalog/purchases                | Negative tax rejected                                                     | `pg (300): negative tax rejected`                                                                                                                            | 2       |
| catalog/purchases                | Dollar receipt with tax apart                                             | `pg (300): Dollar receipt with tax apart`                                                                                                                    | 2       |
| catalog/purchases                | Yen receipt settled in dollars                                            | `pg (300): Yen receipt settled in dollars / Dollar … / Yen …: settled amount and currency stored`; `pg (350): Yen receipt settled in dollars`                | 2, 4    |
| catalog/purchases                | Dollar receipt settled in dollars                                         | `pg (300): Yen receipt settled in dollars / Dollar … / Yen …: settled amount and currency stored`; `pg (350): Dollar receipt settled in dollars`             | 2, 4    |
| catalog/purchases                | Yen receipt settled in yen                                                | `pg (300): Yen receipt settled in dollars / Dollar … / Yen …: settled amount and currency stored`; `pg (350): Yen receipt settled in yen`                    | 2, 4    |
| catalog/purchases                | Settled currency without an amount rejected                               | `pg (300): Settled currency without an amount rejected`                                                                                                      | 2       |
| catalog/purchases                | An online order's shipping in the receipt's currency                      | `pg (300): An online order's shipping in the receipt's currency`                                                                                             | 2       |
| catalog/purchases                | Duties on an overseas order                                               | `pg (300): Duties on an overseas order`                                                                                                                      | 2       |
| catalog/purchases                | Negative duties rejected                                                  | `pg (300): Negative duties rejected`                                                                                                                         | 2       |
| catalog/purchases                | Fractional yen rejected                                                   | `pg (300): Fractional yen rejected`                                                                                                                          | 2       |
| catalog/purchases                | A line in another currency rejected                                       | `pg (300): A line in another currency rejected`                                                                                                              | 2       |
| catalog/purchases                | Line with a member discount                                               | `pg (300): Line with a member discount`; `pg (350): Line with a member discount: net price 12.59`                                                            | 2, 4    |
| catalog/purchases                | Used copy with a price only                                               | `pg (300): Used copy with a price only`                                                                                                                      | 2       |
| catalog/purchases                | Discount larger than the price rejected                                   | `pg (300): Discount larger than the price rejected`                                                                                                          | 2       |
| catalog/purchases                | Discount on a line with no price rejected                                 | `pg (300): Discount on a line with no price rejected`                                                                                                        | 2       |
| catalog/purchases                | Two copies bought                                                         | `pg (300): record_purchase two copies`                                                                                                                       | 2       |
| catalog/purchases                | Dollar receipt recorded                                                   | `pg (300): Dollar receipt recorded`                                                                                                                          | 2       |
| catalog/purchases                | Currency given once                                                       | `pg (300): Currency given once`                                                                                                                              | 2       |
| catalog/purchases                | New store created with the purchase                                       | `pg (300): New store created with the purchase`                                                                                                              | 2       |
| catalog/purchases                | Same new store twice reuses the row                                       | `pg (300): Same new store twice reuses the row`                                                                                                              | 2       |
| catalog/purchases                | New store name of full-width spaces                                       | `pg (300): New store name of full-width spaces`                                                                                                              | 2       |
| catalog/purchases                | Store given twice or not at all                                           | `pg (300): new store: neither … / both …`                                                                                                                    | 2       |
| catalog/purchases                | A copy already bought                                                     | `pg (300): record_purchase refuses bought copy`                                                                                                              | 3       |
| catalog/purchases                | ISBN of a wanted volume                                                   | `pg (300): isbn line wanted`                                                                                                                                 | 2       |
| catalog/purchases                | ISBN of a known volume with no wanted copy                                | `pg (300): ISBN of a known volume with no wanted copy`                                                                                                       | 3       |
| catalog/purchases                | Unknown ISBN                                                              | `pg (300): isbn line queues add`                                                                                                                             | 2       |
| catalog/purchases                | Unknown ISBN on a dollar receipt                                          | `pg (300): Unknown ISBN on a dollar receipt`                                                                                                                 | 2       |
| catalog/purchases                | Price barcode in a line                                                   | `pg (300): isbn line 192 refused`                                                                                                                            | 2       |
| catalog/purchases                | Two copies of one ISBN in one purchase                                    | `pg (300): Two copies of one ISBN in one purchase`                                                                                                           | 3       |
| catalog/purchases                | A volume already owned is recorded as 複本                                | `pg (300): A volume already owned is recorded as 複本` (built in Task 2, extended in Task 3); `pg (350): A further copy keeps its own facts` (`not_on_list`) | 2, 3, 4 |
| catalog/purchases                | An owned volume's carted copy is a duplicate                              | `pg (300): An owned volume's carted copy is a duplicate`; `pg (350): A further copy keeps its own facts` (`on_list`)                                         | 3, 4    |
| catalog/purchases                | A later-reconciled receipt doesn't take a copy bought on a newer purchase | `pg (300): A later-reconciled receipt …`                                                                                                                     | 3       |
| catalog/purchases                | A past receipt leaves a carted copy for the board                         | `pg (300): A past receipt leaves a carted copy for the board`                                                                                                | 3       |
| catalog/purchases                | A carted copy and a second copy of its ISBN                               | `pg (300): A carted copy and a second copy of its ISBN`                                                                                                      | 3       |
| catalog/purchases                | Tax-inclusive prices and base (書泉ブックタワー)                          | `pg (350): Tax-inclusive prices and base`                                                                                                                    | 4       |
| catalog/purchases                | Tax-inclusive prices, tax-exclusive base (代官山 蔦屋書店)                | `pg (350): Tax-inclusive prices, tax-exclusive base`                                                                                                         | 4       |
| catalog/purchases                | Prices before tax (紀伊國屋書店 新宿本店)                                 | `pg (350): Prices before tax`                                                                                                                                | 4       |
| catalog/purchases                | Tax-free sale (SHIBUYA TSUTAYA)                                           | `pg (350): Tax-free sale`                                                                                                                                    | 4       |
| catalog/purchases                | Dollar receipt with tax added                                             | `pg (350): Dollar receipt with tax added`                                                                                                                    | 4       |
| catalog/purchases                | Shipping counts in the total                                              | `pg (350): Shipping counts in the total`                                                                                                                     | 4       |
| catalog/purchases                | Duties count in the total                                                 | `pg (350): Duties count in the total`                                                                                                                        | 4       |
| catalog/purchases                | A line with no price                                                      | `pg (350): A line with no price`                                                                                                                             | 4       |
| catalog/purchases                | A bag on the receipt                                                      | `pg (300): A bag on the receipt`; `pg (350): derived total 671`                                                                                              | 2, 4    |
| catalog/purchases                | Several of one item                                                       | `pg (300): Several of one item`                                                                                                                              | 2       |
| catalog/purchases                | A magazine by its code                                                    | `pg (300): A magazine by its code`; `pg (350): net 8.09 in the total`                                                                                        | 2, 4    |
| catalog/purchases                | Copies already marked purchased (アニメイト梅田店)                        | `pg (300): Copies already marked purchased`                                                                                                                  | 3       |
| catalog/purchases                | A shelved copy keeps its status (代官山 蔦屋書店)                         | `pg (300): A shelved copy keeps its status`                                                                                                                  | 3       |
| catalog/purchases                | A queued copy that was bought                                             | `pg (300): A queued copy that was bought`                                                                                                                    | 3       |
| catalog/purchases                | A copy already on another receipt                                         | `pg (300): A copy already on another receipt`                                                                                                                | 3       |
| catalog/purchases                | A wanted copy                                                             | `pg (300): A wanted copy`                                                                                                                                    | 2       |
| catalog/purchases                | A discovered copy                                                         | `pg (300): A discovered copy`                                                                                                                                | 2       |
| catalog/purchases                | A copy from the cart                                                      | `pg (300): A copy from the cart`                                                                                                                             | 2       |
| catalog/purchases                | A second copy of an owned volume                                          | `pg (300): A volume already owned is recorded as 複本` (the prior `no_copy_to_attach`)                                                                       | 2       |
| catalog/purchases                | An unknown ISBN                                                           | `pg (300): An unknown ISBN`                                                                                                                                  | 2       |
| catalog/purchases                | Receipt entered after the fact                                            | `pg (300): Receipt entered after the fact`                                                                                                                   | 2       |
| catalog/purchases                | A line from before the fact was kept                                      | `mig` (carried-over lines); `pg (350): A line from before the fact was kept`                                                                                 | 2, 4    |
| catalog/purchases                | The two dollar receipts                                                   | `pg (350): The two dollar receipts`                                                                                                                          | 4       |
| catalog/purchases                | A discovered copy bought after it was found                               | `pg (350): A discovered copy bought after it was found`                                                                                                      | 4       |
| catalog/purchases                | A listed copy discovery found first                                       | `pg (350): A listed copy discovery found first`                                                                                                              | 4       |
| catalog/purchases                | A listed copy the owner entered                                           | `pg (350): A listed copy the owner entered`                                                                                                                  | 4       |
| catalog/purchases                | An Airtable-origin volume bought in 2019                                  | `pg (350): An Airtable-origin volume bought in 2019`                                                                                                         | 4       |
| catalog/purchases                | An Airtable-origin want copy bought after discovery began                 | `pg (350): An Airtable-origin want copy bought after discovery began`                                                                                        | 4       |
| catalog/purchases                | An unknown ISBN bought after discovery began                              | `pg (350): An unknown ISBN bought after discovery began`                                                                                                     | 4       |
| catalog/purchases                | An unknown ISBN bought before discovery began                             | `pg (350): An unknown ISBN bought before discovery began`                                                                                                    | 4       |
| catalog/purchases                | A volume with no known origin                                             | `pg (350): A volume with no known origin`                                                                                                                    | 4       |
| catalog/purchases                | A bag is not covered                                                      | `pg (350): A bag is not covered`                                                                                                                             | 4       |
| catalog/purchases                | A processed add of each work kind                                         | `pg (350): A processed add of each work kind`                                                                                                                | 4       |
| catalog/purchases                | Collected work later followed                                             | `pg (350): Collected work later followed`                                                                                                                    | 4       |
| catalog/purchases                | A further copy keeps its own facts                                        | `pg (350): A further copy keeps its own facts`                                                                                                               | 4       |
| catalog/purchases                | A kept add awaits resolution                                              | `pg (350): A kept add awaits resolution`                                                                                                                     | 4       |
| catalog/purchases                | A reconciled line                                                         | `pg (350): A reconciled line`                                                                                                                                | 4       |
| catalog/purchases                | A bought copy records its work                                            | `pg (300): A bought copy records its work`                                                                                                                   | 3       |
| catalog/purchases                | A past receipt keeps its work fact, dated                                 | `pg (300): A past receipt keeps its work fact, dated`                                                                                                        | 3       |
| catalog/purchases                | One work fact per line                                                    | `pg (310): One work fact per line`                                                                                                                           | 3       |
| catalog/purchases                | A year's savings against the fee                                          | `pg (350): A year's savings against the fee`                                                                                                                 | 4       |
| catalog/purchases                | Discount outside any program                                              | `pg (350): Discount outside any program`                                                                                                                     | 4       |
| catalog/purchases                | A combined name split                                                     | `mig`                                                                                                                                                        | 2       |
| catalog/purchases                | An English name alone                                                     | `mig`                                                                                                                                                        | 2       |
| catalog/purchases                | A Japanese name alone                                                     | `mig`; `py: tests/load/test_provenance_check.py` (listed)                                                                                                    | 2, 12   |
| catalog/purchases                | Same English name and location rejected                                   | `pg (300): Same English name and location rejected`                                                                                                          | 2       |
| catalog/purchases                | Japanese store                                                            | `pg (300): Japanese store`                                                                                                                                   | 2       |
| catalog/purchases                | American store                                                            | `pg (300): American store`                                                                                                                                   | 2       |
| catalog/purchases                | Zone set by hand                                                          | `pg (300): Zone set by hand`                                                                                                                                 | 2       |
| catalog/purchases                | Not a time zone                                                           | `pg (300): Not a time zone`                                                                                                                                  | 2       |
| catalog/purchases                | A country with several zones                                              | `pg (300): A country with several zones`                                                                                                                     | 2       |
| catalog/purchases                | A San Francisco receipt                                                   | `pg (350): A San Francisco receipt`                                                                                                                          | 4       |
| catalog/purchases                | A Tokyo receipt                                                           | `pg (350): A Tokyo receipt`                                                                                                                                  | 4       |
| catalog/purchases                | The zone corrected                                                        | `pg (350): The zone corrected`                                                                                                                               | 4       |
| catalog/purchases                | The list in label order                                                   | `pg (350): The list in label order`                                                                                                                          | 4       |
| catalog/volume-drafts            | Unknown work added                                                        | `pg (310): apply_add new work`; `py: tests/discover/test_adds.py::test_adds_new_work`                                                                        | 3       |
| catalog/volume-drafts            | Another volume of a known work                                            | `pg (310): apply_add known work`; `py: test_adds.py::test_adds_known_work` (existing)                                                                        | —       |
| catalog/volume-drafts            | Already tracked                                                           | `pg (310): apply_add already tracked` (existing)                                                                                                             | —       |
| catalog/volume-drafts            | Bought add processed                                                      | `pg (310): apply_add purchased with line`                                                                                                                    | 2       |
| catalog/volume-drafts            | Bought add whose volume arrived first                                     | `pg (310): apply_add: bought add with a known ISBN records the line`                                                                                         | 2       |
| catalog/volume-drafts            | Bought add on a dollar receipt processed                                  | `pg (310): Bought add on a dollar receipt processed`                                                                                                         | 3       |
| catalog/volume-drafts            | A processed add records where its work stands                             | `pg (310): A processed add records where its work stands`                                                                                                    | 3       |
| catalog/volume-drafts            | A queued add has no work record                                           | `pg (350): A queued add has no work record`                                                                                                                  | 4       |
| catalog/volume-drafts            | An add that is not bought records no work                                 | `pg (310): An add that is not bought records no work`                                                                                                        | 3       |
| catalog/volume-drafts            | A matched copy keeps its origin                                           | `pg (310): A matched copy keeps its origin`                                                                                                                  | 3       |
| catalog/volume-drafts            | Two bought adds of one ISBN                                               | `pg (310): Two bought adds of one ISBN`                                                                                                                      | 3       |
| catalog/volume-drafts            | A bought add of a volume already owned                                    | `pg (310): A bought add of a volume already owned`                                                                                                           | 3       |
| client/shopping-pwa              | Recording with blank prices                                               | `wk: test_checkout_blank_prices`                                                                                                                             | 8       |
| client/shopping-pwa              | Totals compared                                                           | `wk: test_checkout_totals`                                                                                                                                   | 8       |
| client/shopping-pwa              | Dollar receipt totals compared                                            | `wk: test_checkout_dollar_receipt`                                                                                                                           | 8       |
| client/shopping-pwa              | A bag on the board                                                        | `wk: test_checkout_dollar_receipt`                                                                                                                           | 8       |
| client/shopping-pwa              | A receipt entered later                                                   | `wk: test_checkout_dollar_receipt`                                                                                                                           | 8       |
| client/shopping-pwa              | Time on the store's clock                                                 | `wk: test_checkout_dollar_receipt`; `bun: wallTimeToInstant`                                                                                                 | 8       |
| client/shopping-pwa              | Currency follows the store                                                | `wk: test_checkout_dollar_receipt`                                                                                                                           | 8       |
| client/shopping-pwa              | Currency switched for one receipt                                         | `wk: test_checkout_dollar_receipt`                                                                                                                           | 8       |
| client/shopping-pwa              | Discount on every line                                                    | `wk: test_checkout_dollar_receipt`; `bun: discountFor half-up`                                                                                               | 8       |
| client/shopping-pwa              | An old queued purchase                                                    | `wk: test_checkout_offline_once`; `bun: translateQueuedPurchase`                                                                                             | 8       |
| client/shopping-pwa              | A second copy of an ISBN asks first                                       | `wk: test_checkout_same_isbn_twice`                                                                                                                          | 9       |
| client/shopping-pwa              | A carted copy counts                                                      | `wk: test_checkout_same_isbn_twice`                                                                                                                          | 9       |
| client/shopping-pwa              | An owned volume is marked 複本                                            | `wk: test_cart_owned_from_lookup`                                                                                                                            | 9       |
| client/shopping-pwa              | Checkout offline                                                          | `wk: test_checkout_offline_once`                                                                                                                             | 8       |
| client/shopping-pwa              | New store at checkout, offline                                            | `wk: test_checkout_offline_once`                                                                                                                             | 8       |
| client/shopping-pwa              | A listed volume scanned onto the board                                    | `wk: test_checkout_same_isbn_twice`                                                                                                                          | 7.1     |
| client/shopping-pwa              | An ISBN-only line shows what's known                                      | `wk: test_checkout_scan_adds_line`; `wk: test_cart_owned_from_lookup`                                                                                        | 7.2     |
| client/shopping-pwa              | Clearing the checkout                                                     | `wk: test_checkout_remove_line`                                                                                                                              | 7.3     |
| client/shopping-pwa              | Lines in the order put on the board                                       | `wk: test_checkout_same_isbn_twice`, `wk: test_attention_dismiss`                                                                                            | 8.1     |
| client/shopping-pwa              | Wanted volume scanned online                                              | `wk: test_scan_wanted_online` (existing)                                                                                                                     | —       |
| client/shopping-pwa              | Owned volume checked offline                                              | `wk: test_typed_isbn_owned_offline`                                                                                                                          | 9       |
| client/shopping-pwa              | Price barcode                                                             | `wk: test_price_barcode_hint` (existing)                                                                                                                     | —       |
| client/shopping-pwa              | Untracked volume                                                          | `wk: test_untracked_offers_add` (existing)                                                                                                                   | —       |
| client/shopping-pwa              | Wanted volume put in the cart from a scan                                 | `wk: test_scan_wanted_online` (existing, `_cart_from_result`)                                                                                                | —       |
| client/shopping-pwa              | Camera asked for once                                                     | `wk: test_camera_asked_once_per_launch` (existing)                                                                                                           | —       |
| client/shopping-pwa              | ISBN field ready for the next ISBN                                        | `wk: test_untracked_offers_add` (existing, #279 block)                                                                                                       | —       |
| client/shopping-pwa              | Owned volume scanned                                                      | `wk: test_typed_isbn_owned_offline`; `wk: test_cart_owned_from_lookup`                                                                                       | 9       |
| client/shopping-pwa              | Cart an owned volume from the lookup, confirmed                           | `wk: test_cart_owned_from_lookup`                                                                                                                            | 9       |
| client/shopping-pwa              | Cart an owned volume from the lookup, cancelled                           | `wk: test_cart_owned_from_lookup`                                                                                                                            | 9       |
| client/shopping-pwa              | One dialog when the volume is already in this purchase                    | `wk: test_cart_owned_from_lookup`                                                                                                                            | 9       |
| ingestion/airtable-loaders       | A combined name loaded                                                    | `py: tests/load/test_stores.py::test_split_name`                                                                                                             | 6       |
| ingestion/airtable-loaders       | Re-run after the split                                                    | `mig` (stores rerun after the migration)                                                                                                                     | 6       |
| ingestion/airtable-loaders       | A purchase with its copies                                                | `py: test_purchases.py::test_load_purchase_with_copies`, `::test_plan_noon_in_the_store_zone`                                                                | 7       |
| ingestion/airtable-loaders       | Collision offsets                                                         | `py: test_purchases.py::test_collision_offsets`                                                                                                              | 7       |
| ingestion/airtable-loaders       | An order id tells purchases apart                                         | `py: test_purchases.py::test_order_id_keeps_noon`                                                                                                            | 7       |
| ingestion/airtable-loaders       | A dollar purchase                                                         | `py: test_purchases.py::test_currency_rules`                                                                                                                 | 7       |
| ingestion/airtable-loaders       | The name disagrees                                                        | `py: test_purchases.py::test_name_mismatch_reported`                                                                                                         | 7       |
| ingestion/airtable-loaders       | A copy on two purchases                                                   | `py: test_purchases.py::test_copy_on_two_purchases_earlier_keeps_it`                                                                                         | 7       |
| ingestion/airtable-loaders       | No store                                                                  | `py: test_purchases.py::test_no_store_skipped`                                                                                                               | 7       |
| ingestion/airtable-loaders       | Linked issues are counted                                                 | `py: test_purchases.py::test_issues_and_digital_counted`                                                                                                     | 7       |
| ingestion/airtable-loaders       | Fees are not loaded                                                       | `py: test_purchases.py::test_fees_reported`                                                                                                                  | 7       |
| ingestion/airtable-loaders       | Re-run                                                                    | `py: test_purchases.py::test_load_purchase_with_copies` (second load)                                                                                        | 7       |
| ingestion/airtable-loaders       | A new volume loaded                                                       | `py: tests/load/test_load_volumes.py::test_japanese_volume_all_five_levels`                                                                                  | 6       |
| ingestion/airtable-loaders       | An adopted volume keeps discovery                                         | `py: tests/load/test_discovered_adoption.py::test_record_with_same_isbn_adopts_discovered_copy`                                                              | 6       |
| ingestion/discovery              | A harvested record becomes a candidate with its origin                    | `py: tests/discover/test_create.py::test_creates_volume_manifestation_copy`                                                                                  | 5       |
| ingestion/discovery              | A search result becomes a candidate with its origin                       | `py: tests/discover/test_search.py::test_search_volume_records_its_source`                                                                                   | 5       |
| ingestion/discovery              | A refused creation leaves no origin                                       | `py: tests/discover/test_create.py::test_refused_insert_rolls_back`                                                                                          | 5       |
| ingestion/receipt-reconciliation | A review writes nothing to the database                                   | `py: tests/receipts/test_review.py::test_review_writes_nothing`                                                                                              | 11      |
| ingestion/receipt-reconciliation | A record run without apply                                                | `py: tests/receipts/test_record.py::test_dry_run_writes_nothing`                                                                                             | 11      |
| ingestion/receipt-reconciliation | The catalogue changed since the review                                    | `py: test_record.py::test_changed_catalogue_skips_the_receipt`                                                                                               | 11      |
| ingestion/receipt-reconciliation | A title line left undecided                                               | `py: test_record.py::test_undecided_title_line_skips`                                                                                                        | 11      |
| ingestion/receipt-reconciliation | Half-width title with a volume notation (BOOK-OFF 秋葉原駅前店)           | `py: tests/receipts/test_match.py::test_half_width_title_with_volume`                                                                                        | 10      |
| ingestion/receipt-reconciliation | Volume in hiragana                                                        | `py: test_match.py::test_volume_in_hiragana`                                                                                                                 | 10      |
| ingestion/receipt-reconciliation | Category-only line                                                        | `py: test_match.py::test_category_only_line_has_no_proposal`                                                                                                 | 10      |
| ingestion/receipt-reconciliation | A 同人誌 picked by the owner                                              | `py: test_record.py::test_doujinshi_copy_named`                                                                                                              | 11      |
| ingestion/receipt-reconciliation | Two of one book                                                           | `py: test_match.py::test_quantity_two_is_two_copies`                                                                                                         | 10      |
| ingestion/receipt-reconciliation | ISBN line                                                                 | `py: test_match.py::test_isbn_line_needs_no_confirmation`                                                                                                    | 10      |
| ingestion/receipt-reconciliation | 代官山 蔦屋書店                                                           | `py: test_match.py::test_daikanyama_tsutaya_listed`                                                                                                          | 10      |
| ingestion/receipt-reconciliation | 丸善ジュンク堂書店 梅田店                                                 | `py: test_match.py::test_maruzen_junkudo_future_adds`                                                                                                        | 10      |
| ingestion/receipt-reconciliation | Confirmed twice                                                           | `py: test_record.py::test_confirmed_twice_records_once`                                                                                                      | 11      |
| ingestion/receipt-reconciliation | A receipt replaces the loaded purchase                                    | `py: test_record.py::test_receipt_replaces_loaded_purchase`                                                                                                  | 11      |
| ingestion/receipt-reconciliation | Same day, no shared copy                                                  | `py: test_record.py::test_same_day_no_shared_copy_left`                                                                                                      | 11      |
| ingestion/receipt-reconciliation | The loader runs again                                                     | `py: test_record.py::test_receipt_replaces_loaded_purchase` (loader rerun)                                                                                   | 11      |

180 scenarios, every one with a test. A `—` in the Task column is an unchanged
scenario whose existing test this change must keep passing.

## Sizing

| Task                                              | Size     |
| ------------------------------------------------- | -------- |
| 1. Origin records (schema, backfill, dismissal)   | 3 h      |
| 2. Currency, lines, stores, carry-over (schema)   | 4 h      |
| 3. Past receipts, duplicates, work facts (schema) | 3 h      |
| 4. Derived totals, labels, why-bought views       | 2 h      |
| 5. Discovery worker origins                       | 2 h      |
| 6. Store readers and loaders' origins             | 3½ h     |
| 7. Airtable purchases step                        | 4 h      |
| 8. The board in yen or dollars                    | 4 h      |
| 9. Further copies, 複本, carting an owned volume  | 2 h      |
| 10. Reconciliation: transcriptions and matching   | 3 h      |
| 11. Reconciliation: review and record             | 3 h      |
| 12. Deploy check, restore drill, README           | 1½ h     |
| 13. Verify and PR                                 | 1 h      |
| **Total**                                         | **36 h** |

36 h is about 4½ working days. Against the design's 4¼ days plus 0.15 for the
duplicate additions (about 35 h): Tasks 1–4 are the design's migration and
origin rows (12 h), Tasks 5–11 its other rows (21½ h), and Tasks 12–13 (2½ h)
are the deploy check, the restore drill and the verification, which the design
listed as tasks without pricing them. The owner's euterpe steps and Gate 4 are
not in it.
