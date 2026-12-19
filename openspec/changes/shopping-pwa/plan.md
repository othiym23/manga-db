# Shopping PWA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** An installable, offline-capable shopping app at `/shop/` on the API's
tailnet origin, with in-shop purchase recording and a server-side add queue that
an NDL-backed processor in the existing `worker` service settles.

**Architecture:** Three new migrations (purchases and the add queue; the
processor's definer functions; two read views), a Python add processor in
`scripts/discover/` run on a 60 s tick of the existing scheduler, and a no-build
ES-module app in `app/shop/` served by the `ts` sidecar like `/triage/`. The app
reads a snapshot into IndexedDB and sends every write through an on-device
outbox.

**Tech Stack:** PostgreSQL 17 (Supabase), pgTAP, Python 3.14 (psycopg 3,
requests, tomllib), plain ES modules, supabase-js 2.120.0 UMD,
`barcode-detector` 3.2.6 IIFE with `zxing_reader.wasm`, Playwright WebKit,
Tailscale Serve.

**Spec:** `openspec/changes/shopping-pwa/proposal.md` and the deltas under
`openspec/changes/shopping-pwa/specs/` (the authority);
`openspec/changes/shopping-pwa/design.md` (D1–D15, Owner decisions Gate 2).
Executors read the deltas and the design beside this plan.

## Global Constraints

- **Naming (ADR-008, `.claude/rules/schema.md`):** "A name is all English
  (snake_case) or all Japanese, apart from `_id`/`_fk`, PostgreSQL's constraint
  and index names, and codes such as ISBN and JAN." "No new Japanese schema
  identifier is planned." (proposal). New tables, views, functions and enums are
  English: `shop_add`, `shop_add_added`, `shop_add_kept`, `shop_add_purchase`,
  `shop_add_kept_reason`, `shop_add_state`, `purchase_op`, `record_purchase`,
  `apply_add`, `keep_add`, `shop_copy`, `isbn_holding`.
- **`tax_jpy`:** "`購入.tax_jpy`, nullable `numeric(10, 0)`: the consumption tax
  on the receipt." (proposal); "`numeric(10, 0)`, nullable,
  `CHECK (tax_jpy >= 0)`. A COMMENT cites #228." (D2).
- **Japanese first:** "The app's labels SHALL be Japanese, using the glossary's
  terms where it has them, with English available on the same screen." Preset
  labels: "買いたい本 / 古本屋 / 即売会 (English: Want list / Used bookstore /
  Market)" (Gate 2, decision 4).
- **ISBN whole:** "No value SHALL be truncated or elided at any screen width;
  the ISBN MAY be hyphenated."
- **No build:** "It has plain ES modules, no build and no npm." Cards are built
  with `textContent` only (D8).
- **Vendored files:** "Every vendored file in the shopping app SHALL match the
  sha256 recorded for it, and the service worker's precache list SHALL name
  exactly the app's files."
- **NDL:** no NDL request, even read-only, without the owner's OK in that
  session. The owner approved exactly about 3 read-only OpenSearch `isbn=`
  queries for the processor's fixtures, sent through the NDL lock (Task 4). No
  other NDL request is allowed in this change; every other test uses stubs.
  Every agent brief repeats this rule.
- **Migrations:** "A schema change is a new migration; never edit one that has
  been deployed."
- **`manga.sql`:** "`mise run db:dump` regenerates `manga.sql` (never edit it by
  hand; ADR-005)."
- **Markdown:** "`mise run format` (prettier, `.prettierrc`) for **every**
  Markdown file before it is considered done."
- **Transactions:** every writing role is SERIALIZABLE; clients retry SQLSTATE
  `40001` (ADR-007), 3 retries in the app (`withRetry`, as
  `app/triage/triage.js`).
- **Secrets:** never read or print `.env` or a DSN with a password; scripts take
  DSNs from environment variables; logs hold times, counts and reasons only.
- **Commands for the owner** (README, task steps) are single lines, with no `\`
  continuations.
- **VCS:** jj only (`jj commit -m …` per task in the workspace); never
  `git commit`/`checkout`/`rebase`/`stash`/`worktree`; ask before `jj git push`.

## Review Focus

1. **Two purchases at one 小売店 with the same `purchased_at`** collide on
   `購入_natural_key`
   (`UNIQUE NULLS NOT DISTINCT (小売店_id, purchased_at, store_transaction_id)`).
   Expected: the board prefills the time to the second, and a collision goes to
   the attention list with its reason; it is never retried as a replay (the
   client treats `23505` as a replay only when the message names
   `purchase_op_pkey`). Tests:
   `pg: record_purchase: same store and time is 23505 on 購入_natural_key` (Task
   1), `wk: test_error_classes` (Task 9).
2. **カゴから外す or undo when this device doesn't know the earlier status**
   (the copy went `in cart` in Studio, on the other device, or before a
   reinstall). Expected: it returns to `want`. Test:
   `wk: test_cart_undo_unknown_earlier_status_returns_want` (Task 9).
3. **A bought add whose ISBN gains a 体現形 before processing** (discovery
   created it meanwhile). Expected: the purchase line lands on that 体現形's
   lowest accepted copy (or a new `purchased` copy), as `record_purchase`'s ISBN
   rule does; it is never kept as `already_tracked` with the line lost. Test:
   `pg: apply_add: bought add with a known ISBN records the line` (Task 2).
4. **Signing out, or a lapsed session, with writes or adds still queued.**
   Expected: the outbox and adds survive (the spec's "survive … signing in
   again"); 「サインアウト」 asks first when anything is queued and never clears
   them. Test: `wk: test_sign_out_keeps_queue` (Task 9).
5. **An image the transform can't serve** (an SVG 結合商標, which `image_mime`
   allows; an imgproxy error). Expected: the original is downloaded instead, the
   mark still shows, and no image failure blocks the list. Test:
   `wk: test_svg_mark_shown_untransformed` (Task 8).

---

## File Structure

| Path                                                         | Responsibility                                                                 | Task     |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------ | -------- |
| `supabase/migrations/20261215000100_shop_purchases.sql`      | `tax_jpy`, add queue tables and view, `purchase_op`, `record_purchase`, grants | 1        |
| `supabase/migrations/20261215000200_shop_add_processing.sql` | `apply_add`, `keep_add`, worker grants                                         | 2        |
| `supabase/migrations/20261215000300_shop_views.sql`          | `shop_copy`, `isbn_holding`                                                    | 3        |
| `supabase/tests/210_purchases.test.sql`                      | catalog/purchases, add-queue checks, owner grants                              | 1        |
| `supabase/tests/220_add_processing.test.sql`                 | `apply_add`/`keep_add`, worker grants                                          | 2        |
| `supabase/tests/230_shop_views.test.sql`                     | view rows, arrays = `section_purchase_list`                                    | 3        |
| `scripts/load/ndl.py`                                        | `Candidate` gains fields; `Client.isbn_search`; `Unreadable`                   | 4        |
| `scripts/discover/adds.py`                                   | the processor (D7)                                                             | 5        |
| `scripts/discover/schedule.py`, `__main__.py`                | 60 s tick; `adds` and `capture-isbn` commands                                  | 4, 6     |
| `scripts/app/shop_files.py`                                  | precache/vendor checks, `content_version`, `--write-version`                   | 7        |
| `app/shop/*`                                                 | the app (D8)                                                                   | 7–12, 14 |
| `tests/deploy/conftest.py`                                   | session-scoped `stack`, `owner`, `webkit`, `fresh_code` moved here             | 7        |
| `tests/deploy/test_shop_stack.py`                            | every `wk:` test (marker `stack`)                                              | 7–14, 16 |
| `scripts/seed/`, `seed/*.toml`                               | seed task and reviewed data (D13)                                              | 15       |
| `deploy/*`, `scripts/deploy/smoke.py`                        | serve, mount, sync, smoke, README step 15                                      | 16       |

Plan choices beyond the design (each small, each flagged in the Gate 3 reply):

- **Three migrations and three pgTAP files** rather than one each, so each
  schema task is reviewable alone. Named after #66's `20261214…` files, so they
  apply after them.
- **The `wk:` tests live in `tests/deploy/test_shop_stack.py`**, not
  `tests/app/`: the `stack` fixtures are module-scoped in `test_stack.py`, so
  Task 7 moves them to `tests/deploy/conftest.py` at session scope, and one
  stack serves both files.
- **Browser contexts block service workers** (`service_workers="block"`):
  Playwright routes no service-worker request in WebKit, so a live worker would
  fetch `/shop/…` past the route. The routed files stand in for the precache;
  the real offline shell is on-device checklist item 1.
- **`isbn_holding` also lists 体現形 with copies but no ISBN** (`isbn` NULL), so
  title search finds owned volumes that lack an ISBN (spec: "search the cached
  titles of … owned copies").
- **The worker reads `shop_add_added`, `shop_add_kept`, `shop_add_purchase`**
  too: `shop_add_state` is `security_invoker`, so its reader needs the base
  tables. It still has no write grant on any of them.
- **`購入_total_jpy_check CHECK (total_jpy >= 0)`** is added beside the tax
  check (spec: "neither SHALL be negative"; D2 checks only tax).

---

### Task 1: Purchases and the add queue (schema)

Size: 2 h.

**Files:**

- Create: `supabase/migrations/20261215000100_shop_purchases.sql`
- Create: `supabase/tests/210_purchases.test.sql`
- Modify: `manga.sql` (only through `mise run db:dump`)

**Interfaces:**

- Produces:
  - `購入.tax_jpy numeric(10,0)`, `購入_tax_jpy_check CHECK (tax_jpy >= 0)`,
    `購入_total_jpy_check CHECK (total_jpy >= 0)`.
  - `CREATE TYPE shop_add_kept_reason AS ENUM ('not_found', 'ambiguous', 'unknown_publisher', 'title_only', 'already_tracked')`.
  - `shop_add (id serial PK, op_id uuid NOT NULL UNIQUE, isbn text, title text, note text, audit columns)`;
    checks `shop_add_isbn_check` (`isbn13_is_valid(isbn) AND isbn ~ '^97[89]'`),
    `shop_add_target_check` (`num_nonnulls(isbn, title) >= 1`),
    `shop_add_title_check` (`btrim(title) <> ''`); BEFORE INSERT OR UPDATE
    trigger `shop_add_isbn_normalize()` calls `isbn_normalize` and raises
    `22023`, DETAIL `price_barcode`, HINT
    `上段のバーコードをスキャンしてください` for `192…`, as `isbn_lookup` does.
    COMMENT `FD: op_id -> isbn, title, note`.
  - `shop_add_added (shop_add_id PK → shop_add, 個別資料_id NOT NULL UNIQUE → 個別資料)`;
    `shop_add_kept (shop_add_id PK, reason shop_add_kept_reason NOT NULL, detail text)`
    with `FD: shop_add_id -> reason, detail`;
    `shop_add_purchase (shop_add_id PK, 購入_id NOT NULL, price_jpy numeric(10,0) CHECK (price_jpy >= 0))`
    with `FD: shop_add_id -> 購入_id, price_jpy`. All FKs `ON DELETE RESTRICT`,
    audit columns and `update_modified_at` triggers.
  - Constraint trigger `shop_add_outcome_exclusive()` on `shop_add_added` and
    `shop_add_kept`, `DEFERRABLE INITIALLY DEFERRED`, raising `23514` when one
    add has both.
  - View `shop_add_state` (security_invoker):
    `shop_add_id, op_id, isbn, title, note, created_at, state text ('queued'|'added'|'kept'), reason, detail, 個別資料_id, 購入_id`.
  - `purchase_op (op_id uuid PRIMARY KEY, 購入_id integer NOT NULL UNIQUE REFERENCES 購入 ON DELETE RESTRICT)`.
  - `record_purchase(op_id uuid, 小売店_id integer, purchased_at timestamptz, lines jsonb, total_jpy numeric DEFAULT NULL, tax_jpy numeric DEFAULT NULL) RETURNS integer`,
    `SECURITY INVOKER` plpgsql, `SET search_path = public, pg_temp`. Lines:
    `{"個別資料_id": n, "price_jpy": n|null}` or
    `{"isbn": s, "price_jpy": n|null}`. Accepted copy statuses: `pending`,
    `research`, `queued`, `want`, `in cart`, `out of print`. Errors: `55000`
    DETAIL `個別資料_id=N status=S`; `22023` (bad ISBN, `192`, empty `lines`);
    `23503` (unknown 小売店). Revoke EXECUTE from
    `PUBLIC, anon, service_role, discovery_worker`; grant to `authenticated`.
  - `REVOKE ALL ON shop_add, shop_add_added, shop_add_kept, shop_add_purchase, purchase_op, shop_add_state FROM discovery_worker`
    (Task 2 grants it SELECT).

- [ ] **Step 1: Write the failing pgTAP file**
      `supabase/tests/210_purchases.test.sql` (`BEGIN; … ROLLBACK;`,
      `pg_temp.as_role` and
      `GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE` as in
      `200_triage_dismissal.test.sql`; owner calls run as `authenticated` with
      claims `{"role":"authenticated","aal":"aal2"}`). Assertions, by
      description:
  - `tax_jpy: column numeric(10,0), nullable` (`col_type_is`, `col_is_null`)
  - `purchase amounts optional`: a call with no prices, total or tax returns an
    id; the 購入 has `total_jpy`, `tax_jpy` NULL
  - `negative tax rejected`: `INSERT INTO 購入 … tax_jpy = -1` throws `23514`;
    `record_purchase(…, tax_jpy => -1)` throws `23514`
  - `record_purchase two copies`: two `in cart` copies, prices 660 and NULL →
    one 購入, `status = 'in luggage'`, two `purchase_item` rows (660, NULL),
    both copies `purchased`, `purchase_date = purchased_at`
  - `record_purchase refuses bought copy`: one `in cart` and one `purchased`
    copy → throws `55000` with DETAIL `個別資料_id=<second> status=purchased`;
    counts of 購入, `purchase_item`, `purchase_op` unchanged; the first copy
    still `in cart`
  - `record_purchase idempotent`: same `op_id` twice → both return the same id;
    one 購入, one `purchase_op` row
  - `isbn line wanted`: ISBN of a 体現形 with copies 1 `shelved`, 2 `want`, 3
    `want` → copy 2 `purchased`, line recorded for copy 2
  - `isbn line new copy`: only copy `shelved` → a new copy (`copy_number` 2),
    `purchased`, with the line
  - `isbn line queues add`: unknown valid ISBN at 500 → one `shop_add` with that
    ISBN, `shop_add_state.state = 'queued'`, `shop_add_purchase` at 500 linked
    to the 購入
  - `isbn line 192 refused`: a `192…` line throws `22023`; nothing written
  - `record_purchase: same store and time is 23505 on 購入_natural_key` (Review
    Focus 1): two op ids, one store, one `purchased_at` → the second throws
    `23505`, message names `購入_natural_key`
  - `shop_add isbn only`: insert `isbn = '4-08-882079-7'` (ISBN-10) → stored
    `9784088820798`, state `queued`
  - `shop_add empty rejected`: neither ISBN nor title → `23514`; title `'  '` →
    `23514`
  - `shop_add 192 rejected`: `22023`
  - `shop_add op_id ignore-duplicates`: second insert with the same `op_id` and
    `ON CONFLICT (op_id) DO NOTHING` → one row (the PostgREST
    `resolution=ignore-duplicates` form)
  - `shop_add outcome exclusive`: rows in both side tables → `23514` at commit
    (`SET CONSTRAINTS ALL IMMEDIATE`)
  - `grants record_purchase`: aal2 call succeeds (Owner records a purchase);
    `anon` → `42501`; `discovery_worker` → `42501`; an aal1 statement
    `SELECT require_second_factor(); SELECT record_purchase(…)` → `42501` (Other
    roles cannot record a purchase); 購入 count unchanged after each
  - `grants shop_add`: aal2 insert succeeds, state `queued` (Owner queues an
    add); `discovery_worker` insert → `42501` (Worker cannot queue an add)

- [ ] **Step 2: Run** `mise run db:test` — Expected: FAIL in
      `210_purchases.test.sql` (`record_purchase` does not exist).
- [ ] **Step 3: Write the migration** with the interfaces above. Steps of
      `record_purchase`: (1) `op_id` in `purchase_op` → return its 購入; (2)
      insert 購入 and `purchase_op`; (3) each line in array order (copy lines
      lock with `FOR UPDATE`; ISBN lines by the purchases spec, lowest
      `copy_number` first, copies already used by an earlier line skipped); (4)
      copies `purchased`, `purchase_date = purchased_at`. COMMENTs cite the spec
      and ADR-006/007 where they explain a construct.
- [ ] **Step 4: Run** `mise run db:test` — Expected: PASS except the snapshot
      check; then `mise run db:dump`, rerun, PASS. `mise run check:sql` passes.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(schema): record_purchase, tax_jpy and the add queue (#83)"`

### Task 2: Processing an add (schema)

Size: 2 h.

**Files:**

- Create: `supabase/migrations/20261215000200_shop_add_processing.sql`
- Create: `supabase/tests/220_add_processing.test.sql`
- Modify: `manga.sql` (db:dump)

**Interfaces:**

- Consumes: Task 1's tables and enum.
- Produces:
  - `apply_add(shop_add_id integer, volume jsonb DEFAULT NULL) RETURNS integer`:
    the new or used `個別資料_id`, or NULL when the add was kept.
    `SECURITY DEFINER`, owner `postgres`, `SET search_path = public, pg_temp`;
    EXECUTE revoked from `PUBLIC, anon, authenticated, service_role`, granted to
    `discovery_worker`. `volume` keys: `著作_id` (optional), `title`, `読み`
    (katakana or null), `著作_ap`, `表現形_ap`, `巻次`, `版表示` (default
    `通常版`), `出版社_id`, `出版者`, `release_date` (`YYYY-MM-DD` or null),
    `シリーズ_id` (or null). Raises `P0002` (no such add), `22023`
    (no 体現形 has the ISBN and `volume` is NULL).
  - `keep_add(shop_add_id integer, reason shop_add_kept_reason, detail text DEFAULT NULL) RETURNS void`:
    same security; upserts `shop_add_kept` (a repeat touches `modified_at`);
    `55000` on an `added` add.
  - Grants:
    `GRANT SELECT ON shop_add, shop_add_added, shop_add_kept, shop_add_purchase, shop_add_state TO discovery_worker`.

- [ ] **Step 1: Write the failing pgTAP file** `220_add_processing.test.sql`,
      calls as `discovery_worker` through `pg_temp.as_role`. Fixture `volume`
      JSON fixed in the file. Assertions:
  - `apply_add new work`: `volume` without `著作_id` → one new 著作 (title,
    `著作_ap`), its ja 表現形 (`is_original`, `表現形_ap`), `edition_run`
    (`単行本`), 巻 (`巻次`), 体現形 (`冊子`, ISBN, `通常版`, 出版社, 出版者,
    `release_date`), `体現形_シリーズ` row; a `want` copy visible in
    `purchase_list`; `seen_identifier ('ndl_search', isbn)`;
    `shop_add_state.state = 'added'` with that `個別資料_id`
  - `apply_add known work`: `volume.著作_id` given → the 巻 belongs to that
    著作's ja 表現形; no new 著作
  - `apply_add no series match`: `シリーズ_id` null → `体現形_シリーズ_未確認`
    row, no `体現形_シリーズ`
  - `apply_add already tracked`: ISBN on a 体現形 whose copy is `shelved` →
    returns NULL; no copy created; kept, reason `already_tracked`
  - `apply_add known ISBN with no listed or owned copy`: the 体現形's only copy
    is `damaged` → a `want` copy is created, state `added`
  - `apply_add purchased with line`: add linked by `shop_add_purchase` at 500 →
    copy `purchased`, `purchase_date` = the 購入's `purchased_at`,
    `purchase_item` (購入, copy, 500)
  - `apply_add: bought add with a known ISBN records the line` (Review Focus 3):
    linked add whose ISBN now has a 体現形 with a `want` copy → that copy
    `purchased` with the line; state `added`; no `already_tracked`
  - `apply_add second call is a no-op`: a settled add → returns NULL, row counts
    unchanged
  - `apply_add replaces not_found`: kept `not_found`, then applied → state
    `added`, no `shop_add_kept` row
  - `keep_add`: state `kept`, reason and detail stored; a second
    `keep_add(…, 'not_found')` advances `modified_at` (set it back first with
    `UPDATE … SET modified_at = now() - interval '8 days'` as postgres)
  - `grants keep_add` (Worker settles an add): succeeds as `discovery_worker`;
    `authenticated` aal2 → `42501`
  - `worker cannot update shop_add` (Worker cannot rewrite an add):
    `UPDATE shop_add SET isbn = …` as `discovery_worker` → `42501`; `DELETE` →
    `42501`
  - `worker reads shop_add_state`: `SELECT count(*)` as `discovery_worker`
    succeeds
- [ ] **Step 2: Run** `mise run db:test` — Expected: FAIL (`apply_add` does not
      exist).
- [ ] **Step 3: Write the migration.** `apply_add` order (D6): lock the add
      (`FOR UPDATE`); settled → NULL (a `not_found` kept row is deleted and
      processing continues); ISBN on a 体現形 → the Review Focus 3 rule for a
      bought add, else the already-tracked rule (`is_owned(status)` or a
      `purchase_list` status) → `keep_add(already_tracked)` and NULL; else
      create rows from `volume` (`edition_run … ON CONFLICT DO NOTHING`; reuse a
      巻 for (表現形, `単行本`, 巻次) when one exists); copy `want`, or
      `purchased` + `purchase_item` when linked; `seen_identifier`;
      `shop_add_added`.
- [ ] **Step 4: Run** `mise run db:test`, `mise run db:dump`, rerun — PASS;
      `mise run check:sql` passes.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(schema): apply_add and keep_add for the add processor (#83)"`

### Task 3: The app's read views (schema)

Size: 1 h.

**Files:**

- Create: `supabase/migrations/20261215000300_shop_views.sql`
- Create: `supabase/tests/230_shop_views.test.sql`
- Modify: `manga.sql` (db:dump)

**Interfaces:**

- Produces (both `security_invoker`,
  `REVOKE ALL … FROM anon, discovery_worker`):
  - `shop_copy`: every `purchase_list` column, for copies whose status is
    `research`, `queued`, `want`, `in cart` or `out of print`, plus `著作の読み`
    (著作.読み), `シリーズの読み`, `cover_path` (main 書影 `image_path`, bucket
    `cover_image`), `mark_path` and `mark_mime` (from `体現形_実効_結合商標`,
    bucket `composite_mark`), `term_ids int[]` (`巻_実効_統制語` of the copy's
    巻; `'{}'` when none), `series_ids int[]` (シリーズ of every 体現形 of the
    same 巻 and 版表示; `'{}'` when none).
  - `isbn_holding`: one row per 体現形 that has an ISBN or any copy: `isbn`
    (nullable), `体現形_id`, `著作の優先タイトル`, `巻次`, `版表示`, `出版社`,
    `item_statuses item_status[]` (`'{}'` when none).

- [ ] **Step 1: Write the failing pgTAP file**:
  - `shop_copy excludes proxy/ordered`: copies `want`, `proxy request`,
    `ordered`, `pending` → only the `want` copy
  - `shop_copy includes out of print and in cart`
  - `shop_copy arrays = section_purchase_list`: for a section with one term and
    one シリーズ, the copies whose
    `term_ids && section terms OR series_ids && section series` (statuses in
    both views) equal `section_purchase_list` rows for that section, by `set_eq`
  - `shop_copy cover and mark paths`: main 書影 path; mark falls back to the
    出版社 mark when no シリーズ mark
  - `isbn_holding owned without ISBN`: a 体現形 with no ISBN and a `shelved`
    copy has a row, `isbn` NULL, `item_statuses = '{shelved}'`
- [ ] **Step 2: Run** `mise run db:test` — Expected: FAIL.
- [ ] **Step 3: Write the migration** (views and COMMENTs citing D10).
- [ ] **Step 4: Run** `mise run db:test`, `mise run db:dump`, rerun — PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(schema): shop_copy and isbn_holding views (#83)"`

### Task 4: NDL ISBN lookup and the live fixtures

Size: 1 h, plus the owner's presence for the capture.

**NDL rule for this task:** the owner approved exactly about 3 read-only
OpenSearch `isbn=` queries (a wanted volume, a one-shot, an unknown ISBN),
through the NDL lock. Ask the owner in the session before running Step 1, name
the three ISBNs, and send nothing else. No other NDL request is allowed in this
change. Every test uses the saved files.

**Files:**

- Modify: `scripts/load/ndl.py`
- Modify: `scripts/discover/__main__.py` (`capture-isbn` subcommand)
- Create: `tests/discover/fixtures/ndl-isbn-wanted.xml`, `ndl-isbn-oneshot.xml`,
  `ndl-isbn-unknown.xml`
- Modify: `tests/discover/fixtures/README.md`
- Create: `tests/discover/test_ndl_isbn.py`

**Interfaces:**

- Produces:
  - `Candidate` gains `creators: tuple[str, ...] = ()`,
    `title_reading: str | None = None`, `series_title: str | None = None`,
    `issued: str | None = None`, parsed from `dc:creator`,
    `dcndl:titleTranscription`, `dcndl:seriesTitle`, `dcterms:issued` (add the
    `dcterms` namespace).
  - `class Unreadable(Exception)`: a 200 reply that can't be parsed.
  - `Client.isbn_search(self, isbn: str) -> list[Candidate] | None`: one GET of
    `ENDPOINT` with `{"isbn": isbn, "cnt": PAGE}`; None when no reply (as
    `get`); raises `Unreadable` after calling `failed()`.
  - `discover capture-isbn --out DIR ISBN [ISBN [ISBN]]`: at most 3 ISBNs
    (argparse refuses more), `LOAD_DSN`, takes its turn with `locks.Turns`,
    writes each raw body to `DIR/ndl-isbn-<ISBN>.xml`.

- [ ] **Step 1 (owner present, after the OK):** choose the three ISBNs (a 体現形
      with a `want` copy, from the Airtable dump; a one-shot manga; a valid,
      unassigned ISBN) and run, with `deploy:tunnel` up and `LOAD_DSN` set from
      `op`:
      `uv run --locked python scripts/discover capture-isbn --out data/captures/2026-12-<dd> <isbn1> <isbn2> <isbn3>`.
      Implement the subcommand first (no request in its tests: a fake session).
      Copy the files into `tests/discover/fixtures/` under the names above and
      record query, date and what each shows in the README, as
      `tests/load/fixtures/ndl/README.md` does.
- [ ] **Step 2: Write the failing tests** in `test_ndl_isbn.py`:
  - `test_parse_reads_creator_reading_series_issued`: on the wanted fixture, the
    matching candidate has non-empty `creators`, `title_reading`, `issued` (the
    values as captured)
  - `test_isbn_search_one_request`: fake session serving the one-shot file →
    `requests_made == 1`, params `isbn`, `cnt`; candidates contain the ISBN
  - `test_isbn_search_unknown_is_empty`: unknown fixture → `[]`
  - `test_isbn_search_unreadable_raises`: body `b"<html>"` → `Unreadable`,
    `failures == 1`
  - `test_capture_refuses_four_isbns`: `parse([... 4 ISBNs])` exits 2
  - existing `tests/load/test_ndl*.py` still pass (defaults keep old fixtures
    parsing)
- [ ] **Step 3: Run**
      `uv run --locked pytest tests/discover/test_ndl_isbn.py -v` — FAIL;
      implement; rerun — PASS; `uv run --locked pytest tests/load -q` PASS.
- [ ] **Step 4: Commit**
      `jj commit -m "feat(discover): NDL isbn= lookup and live fixtures (#83)"`

### Task 5: The add processor

Size: 2½ h.

**Files:**

- Create: `scripts/discover/adds.py`
- Modify: `scripts/load/report.py` (`Kind.ADD_ADDED = "add-added"`,
  `Kind.ADD_KEPT = "add-kept"`)
- Modify: `tests/discover/conftest.py` (move `worker_dsn` here from
  `test_create.py`)
- Create: `tests/discover/test_adds.py`

**Interfaces:**

- Consumes: `apply_add`, `keep_add`, `shop_add_state` (Tasks 1–2);
  `Client.isbn_search`, `Unreadable`, `Candidate` fields (Task 4); `ndl._norm`,
  `_publisher_matches`, `_title_proper`, `_strip_marker`, `volume_of`,
  `bare_volume`; `access_points.assign`; `db.retry_serializable`; `locks.lock`,
  `locks.NDL`.
- Produces:
  - `LIMIT = 20`, `BUDGET = 20`, `RETRY_NOT_FOUND = timedelta(days=7)`.
  - `@dataclass(frozen=True) class Add: id: int; isbn: str | None; title: str | None`
  - `has_work(conn) -> bool`: one `EXISTS` over queued adds and `not_found` adds
    older than `RETRY_NOT_FOUND`.
  - `due_adds(conn, limit: int = LIMIT) -> list[Add]`: same set, oldest
    `created_at`, then `id`.
  - `distinct_records(cands: list[Candidate], isbn: str) -> list[Candidate]`:
    those whose `isbns` contain `isbn`, merged when `_norm` title, volume and
    publisher agree (D7 step 4).
  - `settle(conn, client, add: Add, report: Report) -> str`: one add, D7 steps
    1–9; returns `"added"`, a kept reason, or `"stopped"` (no reply: the add
    stays queued and the pass ends).
  - `process(conn, lock_conn, client, report, limit: int = LIMIT) -> dict[str, int]`:
    `locks.lock(lock_conn, locks.NDL, timeout=60)` (False → `{}` and a
    `NDL_LOCK_HELD` report line); `client.space_from_now()`; settle each due
    add; counts by outcome.

- [ ] **Step 1: Write the failing tests** in `test_adds.py`, against
      `migrated_db` as `discovery_worker` (`worker_dsn`), with
      `StubClient(replies: dict[str, bytes | None])` whose `isbn_search` parses
      the fixture files and records `calls: list[str]`. Seeds as postgres.
  - `test_adds_new_work`: one-shot fixture, its 出版社 seeded, no matching
    著作 → add `added`; new 著作 whose `典拠形アクセス・ポイント` is title plus
    first creator; 表現形 AP `"{著作 AP}. 日本語"`; 巻次 `1` when no volume is
    readable (Gate 2, decision 2); the copy is in `purchase_list` as `want`
  - `test_adds_known_work`: wanted fixture with a seeded 著作 of the same title
    → the new 巻 is under that 著作's 表現形; no new 著作
  - `test_adds_known_isbn_no_request`: ISBN already on a 体現形 (`shelved` copy)
    → `calls == []`, kept `already_tracked`
  - `test_adds_not_found`: unknown fixture → kept `not_found`; 著作, 巻,
    体現形, 個別資料 counts unchanged
  - `test_adds_ambiguous`: one-shot fixture, two 著作 with its title → kept
    `ambiguous`; nothing else written
  - `test_adds_duplicate_records_merged`: the stub returns an NDL and a JPRO
    record with the same title, volume and 出版社 → processed as one match
    (added, not kept)
  - `test_adds_known_work_no_volume_kept`: one 著作 with the record's title,
    record has no readable volume → kept `ambiguous`; nothing written
  - `test_adds_volume_without_isbn_kept`: the record matches a 巻 that exists
    without an ISBN → kept `ambiguous`; nothing written
  - `test_adds_unknown_publisher`: one-shot fixture, publisher not seeded → kept
    `unknown_publisher`, detail = the record's publisher
  - `test_adds_title_only_no_request`: title-only add → `calls == []`, kept
    `title_only`
  - `test_adds_bought`: unknown-work fixture, add linked by `shop_add_purchase`
    at 500 → copy `purchased`, `purchase_item` at 500
  - `test_adds_unreadable_reply_kept_not_found`: stub raises `Unreadable` → kept
    `not_found`, detail `unreadable reply`
  - `test_adds_no_reply_stays_queued`: stub returns None → state `queued`, pass
    returns `{"stopped": 1}`
  - `test_adds_not_found_retried_after_a_week`: `not_found` with `modified_at` 8
    days ago is due; 6 days ago is not (`due_adds`)
  - `test_adds_skips_when_lock_held`: another connection holds `locks.NDL` →
    `process` returns `{}` within the timeout (patch `timeout` to 1 s)
- [ ] **Step 2: Run** `uv run --locked pytest tests/discover/test_adds.py -v` —
      FAIL (no module `adds`).
- [ ] **Step 3: Implement** `adds.py` with the signatures above; each write goes
      through `db.retry_serializable(work, on_retry=conn.rollback)` and commits;
      logs hold counts and reasons, never a DSN.
- [ ] **Step 4: Run** the tests — PASS;
      `uv run --locked pytest tests/discover -q` PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(discover): process queued adds (#83)"`

### Task 6: The 60 s tick in the worker

Size: 45 min.

**Files:**

- Modify: `scripts/discover/schedule.py`, `scripts/discover/__main__.py`
- Modify: `tests/discover/test_schedule.py`

**Interfaces:**

- Consumes: `adds.has_work`, `adds.process` (Task 5).
- Produces:
  - `loop(run_once, at, sleep, now, tick: Callable[[], None] | None = None, every: float = 60.0) -> NoReturn`:
    with no `tick`, unchanged. With one: each iteration runs `run_once` if the
    daily run is due, else `tick()`; then sleeps `min(every, due - now)`. A
    raising `tick` is logged as `schedule: tick failed (<Type>)` and the loop
    goes on. `schedule: next run …` is printed only when `due` changes.
  - `discover adds [--limit N] [--report-dir DIR]`: one pass now.
  - `run_adds(args) -> int`: `DISCOVER_DSN`; data and lock connections, closed
    at the end; skips without connecting to NDL when `has_work` is False; writes
    `adds-<timestamp>.csv` only when it settled at least one add.
  - `run_scheduled` passes `tick=lambda: run_adds(parse(["adds"]))`.
- [ ] **Step 1: Write the failing tests**:
  - `test_tick_runs_between_daily_runs`: start 03:28 JST, `every=60` → ticks at
    03:28 and 03:29, `run_once` at 03:30, ticks resume at 03:31
  - `test_due_run_wins_over_tick`: an iteration where the run is due calls
    `run_once` and not `tick`
  - `test_failing_tick_logged_and_loop_continues`: tick raises `ValueError` →
    stderr has `schedule: tick failed (ValueError)`, next tick still runs
  - existing loop tests pass unchanged (no `tick`)
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/discover/test_schedule.py -v` — FAIL.
- [ ] **Step 3: Implement**; `discover --help` lists `adds`.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(discover): poll the add queue every 60 s (#83)"`

### Task 7: App shell, sign-in, snapshot and the file checks

Size: 3 h.

**Files:**

- Create: `app/shop/index.html`, `shop.css`, `app.js`, `auth.js`, `idb.js`,
  `cache.js`, `i18n.js`, `sw.js`, `manifest.json`, `icon-192.png`,
  `icon-512.png`, `vendor/supabase.js` (copy of triage's), `vendor/README.md`
- Create: `scripts/app/shop_files.py`, `tests/app/test_shop_files.py`
- Modify: `.gitignore` (`app/shop/config.js`), `mise.toml` (`shop:version`)
- Modify: `tests/deploy/conftest.py`, `tests/deploy/test_stack.py` (fixtures
  moved, session scope; `test_stack.py` imports `API`, `EMAIL`, `PASSWORD`,
  `fresh_code` from conftest)
- Create: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Produces (JS, ES modules):
  - `auth.js`: `export const db`
    (`createClient(origin, anonKey, {auth: {storageKey: "manga-megami-shop"}})`);
    `assuranceView(): Promise<"signin"|"otp"|"nofactor"|"app">`;
    `leftAfterAuthError(status: number): Promise<boolean>`;
    `signIn(email, password)`, `verifyCode(code)`, `signOut()` (ported from
    `triage.js`; full-width code digits normalized as triage does).
  - `idb.js`: `openShopDb(): Promise<IDBDatabase>` (name `shop`, version 1,
    stores `snapshot`, `outbox` (keyPath `op_id`, index `created_at`),
    `attention` (keyPath `op_id`), `adds` (keyPath `op_id`), `images`, `prefs`,
    `cart`); `get(store, key)`, `put(store, value, key?)`, `del(store, key)`,
    `all(store, index?)`, `tx(stores, mode, fn)`.
  - `cache.js`: `SNAPSHOT_SOURCES: Array<{name, select}>` (`shop_copy`,
    `isbn_holding`, `統制語` roles 対象利用者/著作の形式, `出版社`, `シリーズ`,
    `小売店`, `小売店_売場` with `売場_統制語(統制語_id)` and
    `売場_シリーズ(シリーズ_id)`, `shop_add_state`);
    `refreshSnapshot(): Promise<void>`; `snapshot(name): Promise<Row[]>`;
    `fetchedAt(): Promise<Date|null>`.
  - `i18n.js`: `LABELS = {ja, en}`, `t(key)`, `setLang("ja"|"en")`,
    `applyLabels(root)`. Pinned labels: `scan` スキャン/Scan, `search`
    検索/Search, `checkout` 会計/Checkout, `presetWant` 買いたい本/Want list,
    `presetUsed`
    古本屋/Used bookstore, `presetMarket` 即売会/Market, `offline`
    オフライン/Offline.
  - `app.js`: boot (cached data renders before auth resolves, D12); views
    switched by toggling `hidden` (no hash or pushState); language toggle in
    `prefs`; `navigator.serviceWorker.register("./sw.js")` with errors caught;
    `navigator.storage.persist()`.
  - `sw.js`: `const VERSION = "<12 hex>"`, `const PRECACHE = [...]`; install
    caches the list, activate deletes other versions, fetch cache-first for
    `/shop/` only.
  - `index.html`: every view's markup; bottom bar `#bar` with buttons
    `data-view="scan|search|checkout"`; `#offline`; `#credit` holding
    `smoke.CREDIT` (the app shows NDL/JPRO-derived records); the
    `import("./app.js")` loader after `#message` in `<body>` (#171).
  - `scripts/app/shop_files.py`: `precache_problems(root: Path) -> list[str]`,
    `vendor_problems(root: Path) -> list[str]`,
    `content_version(root: Path) -> str` (first 12 hex of sha256 over the sorted
    precached committed files, i.e. `PRECACHE` − `config.js`), CLI
    `--write-version`. The rule: `PRECACHE` = the folder's files + `config.js` −
    `sw.js` − `vendor/README.md`. `vendor/README.md` has a table
    `| File | Package | Version | Source | sha256 |`.
  - `mise run shop:version`:
    `uv run --locked python scripts/app/shop_files.py --write-version`.
  - Stack helpers in `test_shop_stack.py`: `SHOP = f"{API}/shop/"`,
    `_shop_context(webkit, stack)` (serves `app/shop/` at `/shop/**` with
    config.js, as `_triage_context`; `service_workers="block"`), `shop_page`
    (signed-out), `shop_aal2_context` (module scope), `shop_signed_in`,
    `_world(stack) -> dict` and `_clear_world(stack)` (rows titled `買物試験…`;
    assertions look only at those rows).

- [ ] **Step 1: Write the failing tests.** `tests/app/test_shop_files.py`:
  - `test_precache_matches`: the real folder → `precache_problems == []`; a tmp
    copy plus `extra.js` → `["extra.js is not in PRECACHE"]` (Unlisted file)
  - `test_vendor_pins`: real folder → `[]`; tmp copy with one byte changed in
    `vendor/supabase.js` → one problem naming `vendor/supabase.js` (Vendored
    file changed)
  - `test_version_is_content_hash`: `VERSION` in `sw.js` ==
    `content_version(app/shop)`
  - `test_shop_config_js_ignored`: `git check-ignore -q app/shop/config.js`
  - `test_shop_loader_script_is_in_the_body` (as triage's)
    `tests/deploy/test_shop_stack.py`:
  - `test_password_alone_shows_nothing`: password, no code → `#otp` visible,
    zero `article.card` once settled
  - `test_launch_offline_shows_cache`: signed in, world loaded, then
    `context.set_offline(True)` and reload → the want list's world cards show,
    `#offline` visible
  - `test_language_toggle`: toggle → `#bar` buttons read `Scan`, `Search`,
    `Checkout`; again → スキャン, 検索, 会計
  - `test_shop_credit_line`: `#credit` has `smoke.CREDIT`
- [ ] **Step 2: Run** `uv run --locked pytest tests/app/test_shop_files.py -v`
      and `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -v` —
      FAIL.
- [ ] **Step 3: Implement** the files; run `mise run shop:version`.
- [ ] **Step 4: Run** both commands, and
      `uv run --locked pytest -m stack tests/deploy/test_stack.py -q` (fixtures
      moved) — PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(app): shop shell, sign-in and snapshot (#83)"`

### Task 8: Presets, store filter, cards and images

Size: 3 h.

**Files:**

- Create: `app/shop/lists.js`
- Modify: `app/shop/cache.js` (images), `index.html`, `shop.css`, `i18n.js`,
  `sw.js` (PRECACHE, VERSION via `shop:version`)
- Modify: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `snapshot`, `db` (Task 7).
- Produces:
  - `PRESETS = {want: ["want","in cart"], used: ["want","queued","research","in cart"], market: ["want","out of print","in cart"]}`.
  - `rowsFor(preset: string, copies: Row[], filter: Filter): Row[]`, sorted by
    `compareRows(preset)`: want → 出版社, シリーズ (none last), 著作 (reading
    else title), 巻次, 版表示; used and market → 出版社, 著作, 巻次.
    `Intl.Collator("ja", {numeric: true})`.
  - `Filter = {section: Section | null, free: {terms: int[], publishers: int[], series: int[]}}`;
    `matchesSection(row, section)` (`term_ids` ∩ section terms ≠ ∅ or
    `series_ids` ∩ section series ≠ ∅); `matchesFree(row, free)` (OR within a
    kind, AND across kinds; a 出版社 chip compares `出版社_id`, a term chip
    `term_ids`).
  - `renderList(preset, rows)`: group headings `h2.group-publisher`, and for
    want `h3.group-series`; `renderCard(row): HTMLElement` (`article.card`,
    `data-copy-id`, `data-status`; fields title, 巻次, 版表示, 出版社,
    シリーズ, and the ISBN as its 13 digits, unhyphenated;
    `overflow-wrap: anywhere`, no `text-overflow`, no `white-space: nowrap`).
  - `cache.js`: `cacheImages(paths: Array<{bucket, path, mime}>)`: download with
    `{transform: {width: 600}}`, on error or `image/svg+xml` the original;
    `imageUrl(path): Promise<string|null>` (object URL); `pruneImages(keep)`.
  - The filter in `prefs` (`filter`), never sent to the server.
- [ ] **Step 1: Write the failing tests** (world: 出版社 A and B; A's copies in
      two シリーズ; B none; a `want` copy at 巻次 `25.2` and `25.10`; copies in
      every status; 書泉ブックタワー with a section listing 百合;
      a 百合 著作 and a 少年 著作; terms 青年):
  - `test_presets_hide_committed`: `want`, `proxy request`, `ordered` copies →
    each preset lists the `want` copy and neither other
  - `test_want_list_order`: headings A then B; under A the two シリーズ in
    order; `25.2` before `25.10`
  - `test_out_of_print_market_only`
  - `test_queued_used_bookstore_only`
  - `test_store_section_filter`: choose 書泉ブックタワー's 百合 section → only
    the 百合 著作's cards
  - `test_free_filter`: used preset, no store, chips 青年 and one 出版社 → only
    cards with both
  - `test_clear_filter`: clear → the preset's full count again
  - `test_isbn_not_truncated_320px`: viewport 320 wide, long title → card text
    contains the 13 digits (hyphens removed); for every element in the card
    `scrollWidth <= clientWidth` and computed `text-overflow` is not `ellipsis`
  - `test_cover_and_mark`: a valid PNG cover (generated with `zlib`, uploaded to
    `cover_image` with the service key) and a シリーズ mark → `img.cover` is the
    card's first child and `img.mark` its last; tapping the cover opens `#full`
    with an `img`
  - `test_no_cover_no_placeholder`: no 書影 → no `img.cover`, no element in its
    slot
  - `test_svg_mark_shown_untransformed` (Review Focus 5): an SVG mark →
    `img.mark` has a `blob:` src
- [ ] **Step 2: Run**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "presets or order or market or bookstore or filter or isbn or cover or mark" -v`
      — FAIL.
- [ ] **Step 3: Implement**; `mise run shop:version`.
- [ ] **Step 4: Run** — PASS; `uv run --locked pytest tests/app -q` PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(app): presets, store filter and cards (#83)"`

### Task 9: The outbox and the cart

Size: 2½ h.

**Files:**

- Create: `app/shop/sync.js`, `app/shop/cart.js`
- Modify: `app/shop/lists.js` (button), `app.js` (sync triggers), `index.html`,
  `i18n.js`, `shop.css`, `sw.js`
- Modify: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `db`, `leftAfterAuthError`, idb, `refreshSnapshot` (Task 7);
  `renderCard` (Task 8).
- Produces:
  - `sync.js`:
    `enqueue(kind: "status"|"purchase"|"add", payload, applyLocal: (tx) => void): Promise<string>`
    (op id from `crypto.randomUUID()`; queue and local change in one IDB
    transaction); `syncNow(): Promise<{sent: number, left: number}>` (single
    flight with `navigator.locks.request("shop-sync", {ifAvailable: true})`,
    module flag fallback; probe `rpc("transaction_isolation")` with a 5 s
    timeout; replay in `created_at` order; then `refreshSnapshot`, then re-apply
    what is still queued); `withRetry(request)` (3 retries on `40001`, as
    triage);
    `classifyError(error, status): "retry"|"replayed"|"auth"|"stop"|"attention"`
    (network → `stop`; 401/403 → `auth`; `40001` → `retry`; `23505` naming
    `purchase_op_pkey` → `replayed`; other 4xx data errors → `attention`);
    `pendingCount(): Promise<{writes: number, adds: number}>`;
    `attentionList(): Promise<Item[]>`. Triggers: launch, `visibilitychange` to
    visible, `online`, after any successful request, `#send`.
  - Status replay:
    `db.from("個別資料").update({status: to}).eq("id", id).eq("status", from).select("id,status")`;
    zero rows → re-read: already `to` → done, else `attention` with both values
    (D5).
  - `cart.js`: `toggleCart(row)`: to `in cart` from the shown status (saved in
    store `cart` as copy id → from), or back to the saved status, or `want` when
    none is saved (Review Focus 2). Labels `addToCart` 「カゴに入れる」 / Add to
    cart, `inCart` 「カゴの中 ✓」 / In cart ✓ (`aria-pressed="true"`).
  - `#pending` shows the waiting writes; `#attention` lists items with reason.
  - Sign-out asks (`confirm`) when `pendingCount` is non-zero and never clears
    `outbox`, `adds` or `attention`.
- [ ] **Step 1: Write the failing tests**:
  - `test_cart_add`: tap 「カゴに入れる」 on a `want` copy → DB `in cart`;
    button 「カゴの中 ✓」, `aria-pressed="true"`
  - `test_cart_undo_restores_status`: a `queued` copy in, then out → DB `queued`
  - `test_cart_conflict_needs_attention`: card shows `want`, DB set `purchased`
    meanwhile → stays `purchased`; `#attention` lists it with both statuses
  - `test_queue_survives_relaunch`: offline, two copies in the cart, close the
    page; online, new page → both `in cart` in the DB, `#pending` shows 0
  - `test_partial_replay`: three writes queued; `page.route` aborts the second
    PATCH once → the first is sent once (count PATCHes per copy), the other two
    still queued in order
  - `test_40001_retried`: the first PATCH answered with `{"code":"40001"}`
    status 400 → applied once, queue empty
  - `test_refused_write_attention`: a PATCH answered 400
    `{"code":"22P02", "message":"…"}` → leaves the queue, in `#attention` with
    the message
  - `test_cart_undo_unknown_earlier_status_returns_want` (Review Focus 2): the
    copy set `in cart` in the DB, `cart` store empty → undo → `want`
  - `test_sign_out_keeps_queue` (Review Focus 4): offline, one write queued,
    sign out (accept the confirm), sign in again online → the write is applied
  - `test_error_classes` (Review Focus 1): `page.evaluate` on `classifyError`
    for `40001`, `23505` with `purchase_op_pkey`, `23505` with
    `購入_natural_key`, 401, `TypeError` → `retry`, `replayed`, `attention`,
    `auth`, `stop`
- [ ] **Step 2: Run**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "cart or queue or replay or 40001 or refused or sign_out or error_classes" -v`
      — FAIL.
- [ ] **Step 3: Implement**; `mise run shop:version`.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(app): offline write queue and the cart (#83)"`

### Task 10: The 会計 board

Size: 1½ h.

**Files:**

- Modify: `app/shop/cart.js`, `index.html`, `i18n.js`, `shop.css`, `sw.js`
- Modify: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `enqueue("purchase", …)`, `toggleCart` (Task 9); the store filter's
  `section.小売店_id` (Task 8).
- Produces:
  - `boardTotals(lines: Array<{price_jpy: number|null}>, receipt: number|null): {linesSum: number, receipt: number|null}`.
  - `recordPurchase(board): Promise<string>`: payload
    `{op_id, 小売店_id, purchased_at, lines, total_jpy, tax_jpy}` for
    `rpc("record_purchase", …)`; local copies set `purchased`, cart cleared.
  - Board fields: store `<select>` prefilled from the filter; time
    `<input type="datetime-local" step="1">` prefilled with now to the second; a
    price per line; receipt total; tax. Labels: 「購入を記録」 / Record
    purchase, 「明細の合計」 / Sum of lines, 「レシートの合計」 / Receipt total,
    「うち消費税」 / Of which tax, 「カゴから外す」 / Remove from cart. Money
    inputs accept full-width digits and `¥`/`,` (normalized with NFKC).
    「購入を記録」 is enabled with every money field blank; it needs a store and
    at least one line.
- [ ] **Step 1: Write the failing tests**:
  - `test_checkout_blank_prices`: two copies in the cart, price 660 on one,
    store chosen, record → both `purchased`; one 購入 at that store; prices 660
    and NULL; `total_jpy`, `tax_jpy` NULL
  - `test_checkout_totals`: lines `660`, `７７０` and receipt `¥1,430`
    → 明細の合計
    `¥1,430` beside レシートの合計 `¥1,430`
  - `test_checkout_offline_once`: offline, record; online, sync twice → one
    購入, one `purchase_op` row
  - `test_checkout_remove_line`: 「カゴから外す」 on a line that was `queued` →
    the line leaves the board and the copy is `queued` again (spec text; no
    scenario)
- [ ] **Step 2: Run**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k checkout -v`
      — FAIL.
- [ ] **Step 3: Implement**; `mise run shop:version`.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(app): the 会計 board records a purchase (#83)"`

### Task 11: Scan

Size: 2 h.

**Files:**

- Create: `app/shop/scan.js`
- Create: `app/shop/vendor/barcode-detector.iife.js`,
  `app/shop/vendor/zxing_reader.wasm` (downloaded from registry.npmjs.org; rows
  added to `vendor/README.md`)
- Create: `tests/deploy/fixtures/ean13-978-192.png`, generated once by
  `tests/deploy/make_barcode_fixture.py` (EAN-13 bars drawn with `zlib` PNG
  output, no new dependency)
- Modify: `index.html` (classic
  `<script src="vendor/barcode-detector.iife.js">`,
  `<video playsinline muted>`), `cart.js` (「＋ スキャンして追加」), `i18n.js`,
  `sw.js`, `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `snapshot("isbn_holding")`, adds in IDB, `db` (Task 7); `cart.js`
  board (Task 10).
- Produces:
  - `normalizeIsbn(raw: string): string | null` (NFKC, hyphens and spaces
    removed, ISBN-10 → 13, check digit verified; mirrors `isbn_normalize`).
  - `handleCodes(codes: string[]): void`: what the camera loop calls with each
    frame's codes, and the tests call directly; it runs `acceptCode` and shows
    the hint or the result.
  - `acceptCode(raw: string, last: string|null): {isbn: string|null, hint: "upper"|null, last: string}`:
    accepts `^97[89]\d{10}$` only on two identical reads in a row; drops `^192`,
    `^491`; a lone `192` gives `hint: "upper"`
    (「上段のバーコードをスキャンしてください」).
  - `detectFrame(source): Promise<string[]>` over `BarcodeDetector` (native if
    present, else `BarcodeDetectionAPI.BarcodeDetector` after
    `prepareZXingModule({overrides: {locateFile: () => "vendor/zxing_reader.wasm"}})`),
    `formats: ["ean_13"]`; 978 preferred when both codes are in frame.
  - `startCamera()`/`stopCamera()` (rear camera, ideal width 1920 with no
    minimum, falling back to the rear camera alone on `OverconstrainedError`;
    one stream, stopped on `visibilitychange`/`pagehide`).
  - `lookupIsbn(isbn): Promise<{kind: "owned"|"listed"|"waiting"|"untracked", status?: string}>`:
    online `rpc("isbn_lookup")` plus `shop_add_state`; offline the snapshot and
    the local adds. `#isbn-input` always available.
  - On the 会計 board, 「＋ スキャンして追加」 / + Scan to add: a scanned or
    typed ISBN becomes an ISBN-only line, price blank (online or offline).
- [ ] **Step 1: Write the failing tests**:
  - `test_scan_wanted_online`: decode the fixture PNG in the page with
    `detectFrame(await createImageBitmap(blob))` → exactly the 978 code (the 192
    code dropped); `handleCodes` with it twice; its 体現形 has a `want` copy →
    `data-kind="listed"`, `data-status="want"`
  - `test_typed_isbn_owned_offline`: offline, type `９７８-４…` (full-width,
    hyphenated) of a `shelved` 体現形 → `data-kind="owned"`
  - `test_price_barcode_hint`: `handleCodes(["1920979006001"])` twice → hint
    text 「上段のバーコードをスキャンしてください」, no result element
  - `test_untracked_offers_add`: an unknown ISBN → `data-kind="untracked"` and a
    visible 「追加」 button
  - `test_checkout_scan_adds_line`: board, 「＋ スキャンして追加」, type an
    untracked ISBN → an ISBN-only line with an empty price
  - `tests/app/test_shop_files.py::test_vendor_pins` now covers the two new
    files; add `test_wasm_matches_zxing_sha256`: the wasm's sha256 equals the
    `ZXING_WASM_SHA256` recorded in `vendor/README.md` from the zxing-wasm
    version that barcode-detector 3.2.6 pins
- [ ] **Step 2: Run**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "scan or typed or price or untracked" -v`
      — FAIL.
- [ ] **Step 3: Implement**; `mise run shop:version`.
- [ ] **Step 4: Run** — PASS; `uv run --locked pytest tests/app -q` PASS.
- [ ] **Step 5: Commit** `jj commit -m "feat(app): scan and type ISBNs (#83)"`

### Task 12: Title search, adds and sync

Size: 2 h.

**Files:**

- Create: `app/shop/search.js`, `app/shop/adds.js`
- Modify: `sync.js` (`add` replay), `index.html`, `i18n.js`, `shop.css`,
  `sw.js`, `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `enqueue`, `syncNow`, `pendingCount` (Task 9); `lookupIsbn` (Task
  11); snapshot `shop_copy`, `isbn_holding`, `shop_add_state`.
- Produces:
  - `searchTitles(query: string, sources: {copies, holdings, adds}): Match[]`:
    NFKC, lower-cased substring match on 著作 title (and add title); each match
    carries its status (copy status, owned, or the add's state).
  - `saveAdd({isbn, title, note}): Promise<string>`: into store `adds` and the
    outbox as kind `add`, then `syncNow()` at once.
  - Add replay:
    `db.from("shop_add").upsert({op_id, isbn, title, note}, {onConflict: "op_id", ignoreDuplicates: true})`;
    the local add is marked sent only after success; outcomes mirrored from
    `shop_add_state` on each refresh.
  - `#unsent-adds` shows the unsent count; `#sync` 「同期」 / Sync runs
    `syncNow()`. Outcome labels: 「処理待ち」/Queued, 「追加済み」/Added,
    「保留」/Kept; reasons `not_found` 「該当なし」/not found, `ambiguous`
    「候補が複数」/ambiguous, `unknown_publisher` 「未登録の出版社」/unknown
    publisher, `title_only` 「書名のみ」/title only, `already_tracked`
    「登録済み」/already tracked. Kept adds are listed with their reason; no
    取り下げる button (Gate 2, decision 3).
- [ ] **Step 1: Write the failing tests**:
  - `test_title_search_found`: part of the title of a 著作 with a `queued` copy
    → a result for that copy with `data-status="queued"`
  - `test_title_search_offers_add`: no match → 「追加」 with the title prefilled
  - `test_add_offline_sent_online`: offline, add an untracked ISBN; online,
    `visibilitychange` → one `shop_add` with that ISBN, state `queued`;
    `#unsent-adds` shows 0
  - `test_add_online_sent`: online add → one `queued` add on the server,
    `#unsent-adds` 0
  - `test_manual_sync`: first `shop_add` POST aborted by `page.route` → unsent
    1; tap 同期 → sent, 0
  - `test_add_outcome_shown`: as postgres, `keep_add` the sent add with
    `not_found`; refresh → the add shows 「保留」 and 「該当なし」
    (`data-reason="not_found"`)
- [ ] **Step 2: Run**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "title_search or add_" -v`
      — FAIL.
- [ ] **Step 3: Implement**; `mise run shop:version`.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(app): title search and queued adds (#83)"`

### Task 13: Rebase onto #66

Size: 30 min (plus the wait for #66's merge).

**Files:**

- Modify: `manga.sql` (db:dump after the rebase)

- [ ] **Step 1:** Rebase onto `main` after #66 merges; confirm the objects
      exist. Check that #66's PR reads `MERGED` (`gh pr view <N> --json state`)
      and `git log origin/main` has its squash commit; `jj git fetch`;
      `jj rebase -b @ -d main@origin`; then confirm in a fresh
      `mise run db:test` database (or `manga.sql`) that `同人誌_一覧`,
      `doujinshi_purchase_list`, `circle_or_title_lookup(text)` and
      `サークル_即売会_回次` (with `参加日`, `配置場所`) exist and that
      `authenticated` may read them. If placements (cut line A1) did not ship,
      drop `test_circle_placement` and say so at Gate 4.
- [ ] **Step 2:** Confirm the three `20261215…` migrations still sort after
      #66's; resolve `manga.sql` only by `mise run db:dump`; run
      `mise run db:test` — PASS; `uv run --locked pytest -q` PASS.
- [ ] **Step 3: Commit**
      `jj commit -m "chore: rebase shopping-pwa onto doujinshi (#66, #83)"`

### Task 14: Circles and the market's 同人誌 (#66)

Size: 1½ h.

**Files:**

- Modify: `app/shop/cache.js` (sources `doujinshi_purchase_list`, `同人誌_一覧`,
  `サークル` (`id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形`),
  `サークル_即売会_回次` with `即売会_回次(回次, 即売会(優先名称))`,
  `stand_in_circle`), `lists.js`, `search.js`, `index.html`, `i18n.js`, `sw.js`
- Modify: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: Task 13's objects; `renderList`, `PRESETS` (Task 8); `searchTitles`
  (Task 12).
- Produces:
  - market preset: books, then `doujinshi_purchase_list` rows with status `want`
    or `in cart`, grouped by first サークル (`h2.group-circle`), then title;
    `renderDoujinshiCard(row)` (title, サークル, 即売会 and 回次; cart button as
    books).
  - `searchCircles(query, circles): Circle[]`: offline mirror of
    `circle_or_title_lookup`'s circle match (NFKC, lower-cased, name, reading or
    romanized name; circles in `stand_in_circle`, cached as a source, never
    match); online the RPC.
  - `circleBooks(circleId): Array<{row, state: "owned"|"wanted"|"neither", status?}>`
    from `同人誌_一覧` (`所蔵`, `item_statuses`).
  - Placement line: 参加日 and 配置場所 for each `サークル_即売会_回次` row.
  - `searchTitles` gains 同人誌 titles.
- [ ] **Step 1: Write the failing tests** (world: サークル 「試験サークル」,
      romanized `Shiken Circle`, one `shelved` and one `want` 同人誌; a
      placement at コミックマーケット 109 on 2026-12-30 at `め-01a`):
  - `test_market_lists_doujinshi_by_circle`: the `want` 同人誌 under its
    サークル heading in the market preset, absent from the want list
  - `test_circle_books`: search `shiken` → both 同人誌, one 「所蔵」 (owned),
    one 「買いたい」 (wanted)
  - `test_circle_placement`: shows `2026-12-30` (as 12月30日) and `め-01a`
  - `test_circles_offline`: offline, search the cached サークル → its 同人誌
    listed
- [ ] **Step 2: Run**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "circle or doujinshi" -v`
      — FAIL.
- [ ] **Step 3: Implement**; `mise run shop:version`.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(app): browse circles and wanted 同人誌 (#83)"`

### Task 15: Seed data

Size: 3½ h (task 1½ h; drafting the data 2 h), then the owner's review.

Fetching the three stores' public floor guides and the labels' pages is approved
(Gate 1, decision 3). No NDL request. Names of シリーズ come from the Airtable
dump in `data/` (reads pre-approved).

**Files:**

- Create: `scripts/seed/__main__.py`, `scripts/seed/seed.py`
- Create: `seed/classification.toml`, `seed/store-layouts.toml`
- Create: `tests/seed/__init__.py`, `tests/seed/test_seed.py`
- Modify: `mise.toml` (`[tasks.seed]`: `uv run --locked python scripts/seed`,
  description names `LOAD_DSN` and `--dry-run`)

**Interfaces:**

- Produces:
  - File shapes (TOML, comments cite each source and its date):

    ```toml
    [[vocabulary]]
    name = "対象利用者"
    maintainer = "owner"
    authority_level = "personal"
    role = "対象利用者"
    source_url = "…"
    retrieved_on = 2026-12-14
    terms = ["少年", "青年", "少女", "女性"]

    [[series_terms]]
    publisher = "一迅社"
    series = "百合姫コミックス"
    terms = ["女性", "百合"]

    [[work_overrides]]
    access_point = "…"
    term = "青年"
    excluded = false

    [[store]]
    title = "書泉ブックタワー"
    store_location = "秋葉原"
    [[store.section]]
    floor_label = "…"
    name = "百合"
    display_order = 1
    terms = ["百合"]
    series = [["一迅社", "百合姫コミックス"]]
    ```

  - `load(path: Path) -> dict`;
    `apply(conn, data: dict, dry_run: bool) -> SeedReport` with `inserted`,
    `updated`, `removed`, `unresolved: list[str]` (as `"シリーズ 一迅社/…"`).
    Upserts by natural key (`vocabulary (maintainer, name)`,
    `統制語 (vocabulary_id, label)`, `小売店 (title, store_location)`,
    `小売店_売場 (小売店_id, floor_label, name)`); `付与` overrides with source
    `所有者` (the enum's value; D13's "owner"); for each named section and
    シリーズ, link rows (`売場_統制語`, `売場_シリーズ`, `シリーズ_統制語`) made
    to match the file exactly; rows the file doesn't name are untouched.
    `--dry-run` rolls back and prints the same report.
- [ ] **Step 1: Write the failing tests** against `migrated_db` as postgres:
  - `test_seed_rerun_changes_nothing`: apply twice → second report all zero
  - `test_section_links_match_file`: move 百合 from section 1 to section 2 in
    the data → its link leaves 1 and joins 2 (`removed == 1`, `inserted == 1`)
  - `test_unnamed_rows_untouched`: a 小売店 and a `シリーズ_統制語` row not in
    the file survive
  - `test_unknown_series_reported`: an unknown シリーズ → in `unresolved`,
    nothing else fails
  - `test_dry_run_writes_nothing`
- [ ] **Step 2: Run** `uv run --locked pytest tests/seed -v` — FAIL.
- [ ] **Step 3: Implement** the task; draft the two TOML files (about 30
      シリーズ, the three stores' sections; the 対象利用者 vocabulary is
      `personal` or `platform` level with provenance, per the glossary's 女性
      row).
- [ ] **Step 4: Run** the tests — PASS. The owner reviews the two TOML files
      (they are applied on euterpe in Task 16, step 6).
- [ ] **Step 5: Commit**
      `jj commit -m "feat(seed): classification and store layouts, re-runnable (#83)"`

### Task 16: Deploy wiring and the stack check

Size: 1½ h.

**Files:**

- Modify: `deploy/tailscale/serve.json` (`"/shop/": {"Path": "/srv/shop"}`
  before `/`)
- Modify: `deploy/compose.yaml` (`ts`: `./shop:/srv/shop:ro`, with a comment as
  triage's)
- Modify: `mise.toml` (`deploy:sync` sources gain `app/shop` after `app/triage`;
  description updated)
- Modify: `scripts/deploy/smoke.py` (`shop_app_served`, `CHECKS` entry
  `("shop app served", shop_app_served)`)
- Modify: `deploy/README.md` (step 15)
- Modify: `tests/deploy/test_compose.py`, `test_deploy_tasks.py`,
  `test_smoke.py`, `test_stack.py`

**Interfaces:**

- Produces: `shop_app_served(ctx)`: `/shop` → 302 to `/shop/`; `/shop/` → 200;
  `/shop/sw.js` → 200; `/shop/vendor/zxing_reader.wasm` content type
  `application/wasm`; `/shop/config.js` contains the anon key (never printed).
  Each failure raises `CheckFailed` naming the path.
- [ ] **Step 1: Write the failing tests**:
  - `test_compose.py`: `test_serve_config_only_api_and_apps` (3 handlers);
    `test_shop_served_by_ts` (`/shop/` → `/srv/shop`, no `/shop`, mount
    read-only, source ends `/shop`)
  - `test_deploy_tasks.py`: `test_sync_sources_and_target` ends
    `["deploy/", "app/triage", "app/shop", …]`; `--exclude=config.js` still
    present
  - `test_smoke.py`: `test_shop_app_served` (App served), `test_shop_wasm_type`
    (Decoder type: `application/octet-stream` → `FAIL shop app served`),
    `test_shop_missing_fails` (App missing fails the smoke test: `/shop/` 404 →
    `FAIL shop app served`), `test_shop_without_slash_must_redirect`
  - `test_stack.py`: `test_smoke_passes` skips `"shop app served"` too;
    `test_worker_settles_title_only_add`: insert a title-only `shop_add` as
    postgres → within 90 s `shop_add_state.state = 'kept'`, reason `title_only`
    (the real worker, its role and the tick; no NDL)
- [ ] **Step 2: Run** `uv run --locked pytest tests/deploy -q` — FAIL.
- [ ] **Step 3: Implement**; README step 15, every owner command one line:
  1. `mise run deploy:migrate` with `--dry-run` first, over `deploy:tunnel`.
  2. Mac: `mise run deploy:sync` (copies `app/shop/`, never `config.js`).
  3. OWNER: `sudo mkdir -p /volume1/docker/manga-megami/shop`, then the step
     13.3 one-liner with `shop/config.js` for `triage/config.js`, then
     `sudo /usr/local/bin/docker compose up -d --force-recreate ts`.
  4. OWNER: `sudo /usr/local/bin/docker compose build worker` and
     `sudo /usr/local/bin/docker compose up -d worker`; logs show the tick.
  5. Mac: `mise run deploy:smoke` passes `shop app served`.
  6. Mac: `mise run seed -- --dry-run`, then `mise run seed`, after the owner
     approves the seed files.
  7. iPhone and iPad: install `/shop/` to the Home Screen, one sign-in per app.
- [ ] **Step 4: Run** `uv run --locked pytest tests/deploy -q` and
      `uv run --locked pytest -m stack tests/deploy -q` — PASS (minutes).
- [ ] **Step 5: Commit**
      `jj commit -m "feat(deploy): serve /shop/ and smoke-check it (#83)"`

### Task 17: Verify, on-device checklist, PR

Size: 1 h, plus the owner's Gate 4 trial.

- [ ] **Step 1:** Full checks: `mise run check`, `mise run db:test`,
      `uv run --locked pytest -q`,
      `uv run --locked pytest -m stack tests/deploy -q`,
      `mise exec -- openspec validate shopping-pwa --strict`. All pass.
- [ ] **Step 2:** Every row of the scenario → test table below has a passing
      test; paste the table into the completion report.
- [ ] **Step 3:** `git diff main -- docs/domain/glossary.md` is empty (no new
      rows, so no glossary checklist); `mise run format` on every changed
      Markdown file.
- [ ] **Step 4:** File follow-ups as sub-issues of #83 (search first). Ask
      before `jj git push`; open the PR with "Part of #83" and `Fixes #220`.
      Check CI with `gh run list --branch rei/shopping-pwa --limit 1` and
      `gh run watch <id> --exit-status`.
- [ ] **Step 5:** Hand the owner the on-device checklist (D15), iPhone and iPad:
      (1) install, sign in, airplane mode, relaunch: the list shows; (2) the
      `/triage/` storage check (D12); (3) a 20-volume scan trial (glossy,
      curved, obi on), counting misreads and time to read; (4) camera prompts on
      launch and resume; (5) after more than an hour, send a write: still
      `aal2`?; (6) `persisted()` and storage use after the image cache fills;
      (7) one real checkout and one add, end to end. Gate 4.

---

## Scenario → test

Key: `pg:` a pgTAP description in `supabase/tests/<file>`, `py:` a pytest test,
`wk:` `tests/deploy/test_shop_stack.py`.

| Spec                  | Scenario                                   | Test                                                                                       | Task |
| --------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------ | ---- |
| client/shopping-pwa   | Password alone shows nothing               | `wk: test_password_alone_shows_nothing`                                                    | 7    |
| client/shopping-pwa   | Launch with no network                     | `wk: test_launch_offline_shows_cache`                                                      | 7    |
| client/shopping-pwa   | Committed copies never listed              | `wk: test_presets_hide_committed`; `pg (230): shop_copy excludes proxy/ordered`            | 8, 3 |
| client/shopping-pwa   | Want list in shelf order                   | `wk: test_want_list_order`                                                                 | 8    |
| client/shopping-pwa   | Out of print only at the market            | `wk: test_out_of_print_market_only`                                                        | 8    |
| client/shopping-pwa   | Queued at the used bookstore               | `wk: test_queued_used_bookstore_only`                                                      | 8    |
| client/shopping-pwa   | Wanted doujinshi at the market             | `wk: test_market_lists_doujinshi_by_circle`                                                | 14   |
| client/shopping-pwa   | A circle's books                           | `wk: test_circle_books`                                                                    | 14   |
| client/shopping-pwa   | Placement shown                            | `wk: test_circle_placement`                                                                | 14   |
| client/shopping-pwa   | Circles offline                            | `wk: test_circles_offline`                                                                 | 14   |
| client/shopping-pwa   | A reference store's section                | `wk: test_store_section_filter`; `pg (230): shop_copy arrays = section_purchase_list`      | 8, 3 |
| client/shopping-pwa   | An ad-hoc filter for an unknown store      | `wk: test_free_filter`                                                                     | 8    |
| client/shopping-pwa   | Clearing the filter                        | `wk: test_clear_filter`                                                                    | 8    |
| client/shopping-pwa   | ISBN whole on a narrow screen              | `wk: test_isbn_not_truncated_320px`                                                        | 8    |
| client/shopping-pwa   | Cover and mark                             | `wk: test_cover_and_mark`                                                                  | 8    |
| client/shopping-pwa   | No cover                                   | `wk: test_no_cover_no_placeholder`                                                         | 8    |
| client/shopping-pwa   | Into the cart                              | `wk: test_cart_add`                                                                        | 9    |
| client/shopping-pwa   | Out of the cart again                      | `wk: test_cart_undo_restores_status`                                                       | 9    |
| client/shopping-pwa   | Changed elsewhere                          | `wk: test_cart_conflict_needs_attention`                                                   | 9    |
| client/shopping-pwa   | Recording with blank prices                | `wk: test_checkout_blank_prices`                                                           | 10   |
| client/shopping-pwa   | Totals compared                            | `wk: test_checkout_totals`                                                                 | 10   |
| client/shopping-pwa   | Checkout offline                           | `wk: test_checkout_offline_once`                                                           | 10   |
| client/shopping-pwa   | Queue survives a relaunch                  | `wk: test_queue_survives_relaunch`                                                         | 9    |
| client/shopping-pwa   | Partial failure keeps the rest             | `wk: test_partial_replay`                                                                  | 9    |
| client/shopping-pwa   | Serialization failure retried              | `wk: test_40001_retried`                                                                   | 9    |
| client/shopping-pwa   | Refused write kept for attention           | `wk: test_refused_write_attention`                                                         | 9    |
| client/shopping-pwa   | Wanted volume scanned online               | `wk: test_scan_wanted_online`                                                              | 11   |
| client/shopping-pwa   | Owned volume checked offline               | `wk: test_typed_isbn_owned_offline`                                                        | 11   |
| client/shopping-pwa   | Price barcode                              | `wk: test_price_barcode_hint`                                                              | 11   |
| client/shopping-pwa   | Untracked volume                           | `wk: test_untracked_offers_add`                                                            | 11   |
| client/shopping-pwa   | Title found                                | `wk: test_title_search_found`                                                              | 12   |
| client/shopping-pwa   | Nothing found                              | `wk: test_title_search_offers_add`                                                         | 12   |
| client/shopping-pwa   | Add saved offline, sent when back online   | `wk: test_add_offline_sent_online`                                                         | 12   |
| client/shopping-pwa   | Add made online is sent at once            | `wk: test_add_online_sent`                                                                 | 12   |
| client/shopping-pwa   | Manual sync                                | `wk: test_manual_sync`                                                                     | 12   |
| client/shopping-pwa   | Outcome shown                              | `wk: test_add_outcome_shown`                                                               | 12   |
| client/shopping-pwa   | Scanned into the checkout                  | `wk: test_checkout_scan_adds_line`                                                         | 11   |
| client/shopping-pwa   | Language toggle                            | `wk: test_language_toggle`                                                                 | 7    |
| catalog/purchases     | Purchase with no amounts                   | `pg (210): purchase amounts optional`                                                      | 1    |
| catalog/purchases     | Negative tax rejected                      | `pg (210): negative tax rejected`                                                          | 1    |
| catalog/purchases     | Two copies bought                          | `pg (210): record_purchase two copies`                                                     | 1    |
| catalog/purchases     | A copy already bought                      | `pg (210): record_purchase refuses bought copy`                                            | 1    |
| catalog/purchases     | Replayed after a lost response             | `pg (210): record_purchase idempotent`                                                     | 1    |
| catalog/purchases     | ISBN of a wanted volume                    | `pg (210): isbn line wanted`                                                               | 1    |
| catalog/purchases     | ISBN of a known volume with no wanted copy | `pg (210): isbn line new copy`                                                             | 1    |
| catalog/purchases     | Unknown ISBN                               | `pg (210): isbn line queues add`                                                           | 1    |
| catalog/purchases     | Price barcode in a line                    | `pg (210): isbn line 192 refused`                                                          | 1    |
| catalog/volume-drafts | ISBN-only add                              | `pg (210): shop_add isbn only`                                                             | 1    |
| catalog/volume-drafts | Empty add rejected                         | `pg (210): shop_add empty rejected`                                                        | 1    |
| catalog/volume-drafts | Price barcode rejected                     | `pg (210): shop_add 192 rejected`                                                          | 1    |
| catalog/volume-drafts | Replayed add                               | `pg (210): shop_add op_id ignore-duplicates`                                               | 1    |
| catalog/volume-drafts | Unknown work added                         | `py: tests/discover/test_adds.py::test_adds_new_work`; `pg (220): apply_add new work`      | 5, 2 |
| catalog/volume-drafts | Another volume of a known work             | `py: test_adds.py::test_adds_known_work`; `pg (220): apply_add known work`                 | 5, 2 |
| catalog/volume-drafts | Already tracked                            | `pg (220): apply_add already tracked`; `py: test_adds.py::test_adds_known_isbn_no_request` | 2, 5 |
| catalog/volume-drafts | Nothing found                              | `py: test_adds.py::test_adds_not_found`                                                    | 5    |
| catalog/volume-drafts | Ambiguous match                            | `py: test_adds.py::test_adds_ambiguous`                                                    | 5    |
| catalog/volume-drafts | Title-only add                             | `py: test_adds.py::test_adds_title_only_no_request`                                        | 5    |
| catalog/volume-drafts | Duplicate records of one book are merged   | `py: test_adds.py::test_adds_duplicate_records_merged`                                     | 5    |
| catalog/volume-drafts | Existing 著作 without a volume number      | `py: test_adds.py::test_adds_known_work_no_volume_kept`                                    | 5    |
| catalog/volume-drafts | Existing 巻 without an ISBN                | `py: test_adds.py::test_adds_volume_without_isbn_kept`                                     | 5    |
| catalog/volume-drafts | Bought add processed                       | `pg (220): apply_add purchased with line`; `py: test_adds.py::test_adds_bought`            | 2, 5 |
| catalog/volume-drafts | Bought add whose volume arrived first      | `pg (310): apply_add: bought add with a known ISBN records the line`                       | 2    |
| platform/api-access   | Owner records a purchase                   | `pg (210): grants record_purchase`                                                         | 1    |
| platform/api-access   | Other roles cannot record a purchase       | `pg (210): grants record_purchase`                                                         | 1    |
| platform/api-access   | Owner queues an add                        | `pg (210): grants shop_add`                                                                | 1    |
| platform/api-access   | Worker cannot queue an add                 | `pg (210): grants shop_add`                                                                | 1    |
| platform/api-access   | Worker settles an add                      | `pg (220): grants keep_add`                                                                | 2    |
| platform/api-access   | Worker cannot rewrite an add               | `pg (220): worker cannot update shop_add`                                                  | 2    |
| platform/deployment   | App served                                 | `py: tests/deploy/test_smoke.py::test_shop_app_served`                                     | 16   |
| platform/deployment   | Decoder type                               | `py: tests/deploy/test_smoke.py::test_shop_wasm_type`                                      | 16   |
| platform/deployment   | App missing fails the smoke test           | `py: tests/deploy/test_smoke.py::test_shop_missing_fails`                                  | 16   |
| platform/deployment   | Unlisted file                              | `py: tests/app/test_shop_files.py::test_precache_matches`                                  | 7    |
| platform/deployment   | Vendored file changed                      | `py: tests/app/test_shop_files.py::test_vendor_pins`                                       | 7    |

## Gate 3 rulings (owner, 2026-12-13)

- **Duplicate NDL records:** the spec was amended to match D7: records agreeing
  on title, volume and 出版社 are merged before deciding "ambiguous".
- **Extra kept cases:** the spec now names an existing 著作 with no readable
  volume number, and a 巻 that exists without an ISBN, as "ambiguous".
