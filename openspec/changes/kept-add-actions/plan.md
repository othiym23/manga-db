# kept-add-actions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner settles the kept adds of a shopping trip from the shop app,
offline: link a printed 出版社 name (or create the 出版社), make a volume from
the book, choose a separate work or an edition run. The processor settles
`volume exists without ISBN` itself, and keeps a title match no label or
出版社 confirms (#292).

**Architecture:** One migration adds 出版社 name variants (a table, link and
suggestion side tables, and a name view), the work-choice and awaiting-NDL side
tables, and SECURITY DEFINER owner functions. `apply_add` gains edition types,
the without-ISBN branch and the awaiting mark. The add worker and discovery
match 出版社 through the view and record unlinked variants. The shop app draws
the actions from `shop_add_state.offers` and queues each as an outbox kind. The
add processor confirms a title match by the record's label or 出版社 before it
files a record under an existing 著作 (#292, D16).

**Tech Stack:** PostgreSQL 17 (supabase/postgres 17.12.0.006), pgTAP, Python
3.14 with psycopg 3 and pytest, vanilla JS PWA (bun for unit runs, WebKit
through Playwright for the stack).

**Spec:** `openspec/changes/kept-add-actions/proposal.md`, the spec deltas under
`openspec/changes/kept-add-actions/specs/`, and `design.md` (D1 to D17). The
deltas are the authority.

## Global Constraints

- **Version control.** Use jj only: `jj commit -m …` per task, in the workspace
  `../manga-db-workspaces/kept-add-actions` (made from main). Never use git
  write commands.
- **No NDL requests** from tests or by hand. Every NDL reply in tests is a stub,
  or a stored live reply already in `tests/discover/fixtures/` or
  `tests/load/fixtures/ndl/`. The hook `.claude/hooks/ndl-ask.sh` gates any real
  request.
- **The migration:** `supabase/migrations/20261221000600_kept_add_actions.sql`.
  Number it one after main's latest at the time (main's latest is `000400`,
  #370). Never edit a deployed migration.
- **`manga.sql`** comes only from `mise run db:dump`.
- **SQL.**
  - sqlfluff (`mise run check:sql`).
  - Every FK is `ON DELETE RESTRICT`.
  - Every table has `created_at`, `modified_at` and the `update_modified_at()`
    trigger.
  - Every table has a `COMMENT ON TABLE`, with `FD:` lines where non-key columns
    exist.
  - Every function is SECURITY DEFINER, owned by postgres, with
    `SET search_path = public, pg_temp`. Its COMMENT lists its errors and cites
    the spec and the D number.
- **Names.** New table and column names are English (ADR-008): no sourced term
  for "variant".
- **Owner functions** return text states (`queued`, `added`, `linked`). A repeat
  writes nothing.
- **Error codes:**
  - P0002: no such add or variant;
  - 55000: the action doesn't apply to the state;
  - 22023: a bad argument, or an action the reason doesn't offer;
  - 23505: the ISBN is on a 体現形 already;
  - 23503: no such 出版社 or 著作.
- **Markdown** passes `mise run format`. Python passes ruff, via
  `mise run check`.
- **Tests carry their weight.** Prefer assertions in an existing test's world
  over a new world. At most two new stack tests.

## Review Focus

1. **A replayed action after the state moved on.** The outbox replays `add_make`
   after the worker's weekly retry already added the add. Expected: `added`, no
   second 体現形 (Task 3, `make: replay after the worker added`).
2. **Linking a variant while an add naming it is mid-lookup.** The worker's
   `keep_add` for the same add runs after the owner's link. Expected: the add is
   kept again only if the new lookup keeps it, and the link stands (Task 1,
   `link then keep_add again`).
3. **Printed 出版者 with several names, one a linked variant and one another
   house's native name** (「ＫＡＤＯＫＡＷＡ / 講談社」). Expected: two 出版社
   match, so the add is `ambiguous` with `2 publishers`, never silently filed
   (Task 5, `test_adds_variant_and_other_house_ambiguous`).
4. **A 巻次 typed with full-width digits or spaces** (「 ２ 」 for an existing
   巻 「2」). Expected: the existing 巻 is used, not a new 巻 「２」 (Task 3,
   `make: full-width 巻次 finds 巻 2`).
5. **A light novel printed by an unknown 出版者, titled like a followed manga.**
   The known-series shortcut (D4 step 5) must not file it under the manga's
   出版社. Expected: kept `ambiguous`/`work unconfirmed`, the variant recorded
   with no suggestion, nothing created (Task 5,
   `test_adds_title_match_unconfirmed[unknown_publisher]`).
6. **Make from the book on a 巻 known without its ISBN.** Expected: the ISBN is
   written onto that 体現形, which keeps its 出版社 and シリーズ, and no second
   体現形 (Task 3, `make: ISBN-less 体現形 takes the ISBN`).
7. **A variant whose normalized key equals an existing 出版社's native name.**
   It can't arise from the worker, but `create_publisher_for_variant` with the
   variant's own name equal to an existing 出版社 must link, not duplicate (Task
   1, `create: existing native name links`, covers it).

---

### Task 1: Variants, the name view, link and create, kept variant, backfill

**Files:**

- Create: `supabase/migrations/20261221000600_kept_add_actions.sql` (part 1)
- Create: `supabase/tests/370_kept_add_actions.test.sql`
- Modify: `supabase/tests/000_harness.test.sql`, only if a schema-wide list must
  name the new tables

**Interfaces:**

- Produces:
  - **Function:** `publisher_name_key(text) RETURNS text` (IMMUTABLE).
  - **Tables:**
    - `publisher_variant(id, name)`, with the unique index on
      `publisher_name_key(name)`;
    - `publisher_variant_link(variant_id, 出版社_id)`;
    - `publisher_variant_suggestion(variant_id, 出版社_id)`;
    - `shop_add_kept_variant(shop_add_id, variant_id)`.
  - **View:** `publisher_name(出版社_id, name, kind)`.
  - **Worker functions:**
    - `record_publisher_variant(name text, suggested integer DEFAULT NULL) RETURNS jsonb`,
      giving `{id, recorded}`;
    - `keep_add(shop_add_id integer, reason shop_add_kept_reason, detail text, publishers integer[], found jsonb, variant integer)`,
      all DEFAULT NULL after reason.
  - **Owner functions:**
    - `link_publisher_variant(variant_id integer, 出版社_id integer) RETURNS text`;
    - `create_publisher_for_variant(variant_id integer, native_name text, english_name text) RETURNS text`.
  - **Internal functions:** `clear_kept(shop_add_id integer)` and
    `_link_variant(variant_id integer, 出版社_id integer)`.
  - **Rewritten to call `clear_kept`:** `retry_add`, `choose_add_publisher` and
    `withdraw_add`, by CREATE OR REPLACE.

- [ ] **Step 1: Write the failing pgTAP cases** in
      `370_kept_add_actions.test.sql`. Follow 310's harness: the helpers
      `as_role` and `error_of`, and fixtures in their own id block, 37000 and
      up. Each case is one `ok`/`is`/`throws_ok`:
  - `name view: linked variant` — 出版社 105-like row 「角川書店」 + linked
    「ＫＡＤＯＫＡＷＡ」: `publisher_name` has both rows for that id, kinds
    `native`, `variant`.
  - `name view: unlinked absent` — an unlinked variant suggesting it is not in
    `publisher_name`.
  - `variant recorded once` — `record_publisher_variant('ＫＡＤＯＫＡＷＡ')`
    then `('KADOKAWA')`: one row, second returns the same id and
    `recorded = false`.
  - `suggestion only when unlinked and none` — a second suggestion is ignored; a
    suggestion for a linked variant is ignored.
  - `link clears suggestion` — link to the suggested 出版社: link row, no
    suggestion row, returns `linked`.
  - `link queues waiting adds` — two adds kept `unknown_publisher` naming the
    variant: after the link both are `queued` in `shop_add_state`.
  - `link twice` — second call returns `linked`; `xmin` of the link row
    unchanged.
  - `relink refused` — linking to another 出版社 raises 55000, link unchanged.
  - `create and link` — 「新星社」/"Shinseisha": one 出版社 with that native
    name, variant linked to it, waiting add `queued`.
  - `create: existing native name links` — native name of an existing 出版社:
    count of 出版社 unchanged, linked to it.
  - `create: empty english name` — 22023.
  - `link then keep_add again` — after the link,
    `keep_add(add, 'unknown_publisher', …, variant)` as the worker keeps it
    again with its kept variant row. The variant stays linked.
  - `worker cannot link or create` — as discovery_worker, both owner functions
    and `INSERT INTO 出版社` fail with 42501.
  - `owner cannot write variant tables` — as authenticated, INSERT into each new
    table fails 42501.
  - `retry/withdraw/choose clear the kept variant` — a kept add with a variant
    row: each of the three succeeds (FK no longer blocks).
  - `backfill` — after the migration's backfill statement is re-run against a
    fixture add kept `unknown_publisher` with found 出版者 「ＫＡＤＯＫＡＷＡ」:
    one unlinked variant, one `shop_add_kept_variant` row. Put the backfill in a
    `DO` block or a SQL function `_backfill_kept_variants()`, with no grant,
    called once by the migration, so the test can call it.
- [ ] **Step 2: Run it and see it fail.** Run `mise run db:test`. Expected: the
      370 cases fail on missing relations and functions; 000 to 360 pass.
- [ ] **Step 3: Write migration part 1.** Follow design D1, D2, D3, D13 and D14.
      The fallback in D1 applies only if `CREATE UNIQUE INDEX` refuses
      `normalize()`; if it does, stop and ask the owner for the FD exemption.
- [ ] **Step 4: Run it and see it pass.** Run `mise run db:test`. Expected: all
      files pass. The snapshot check fails until Task 3's `db:dump`.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(schema): 出版社 name variants and the name view (#309)"`

### Task 2: Work choices, `kept_add_offers`, and the new `shop_add_state` columns

**Files:**

- Modify: `supabase/migrations/20261221000600_kept_add_actions.sql` (part 2)
- Modify: `supabase/tests/370_kept_add_actions.test.sql`
- Create: `tests/discover/test_offers.py`

**Interfaces:**

- Consumes: `clear_kept` (Task 1).
- Produces:
  - **Function:**
    `kept_add_offers(reason shop_add_kept_reason, detail text) RETURNS text[]`,
    a subset of `{choose, link, make, separate, run}`.
    - `make` is included only with an ISBN check done by the caller.
    - `kept_add_offers` gives `make` for `not_found`, and for `ambiguous` with
      `several works`, `no volume`, `work unconfirmed`, `volume unclear` or
      `^\d+ records$`.
    - `separate` is for `several works`, `no volume`, `work unconfirmed` or
      `^spin-off:`.
    - `run` is for `^edition (新装版|文庫版|完全版|愛蔵版)$`.
    - `link` is for `unknown_publisher`.
    - `choose` is for `^\d+ publishers$`.
  - **Tables:** `shop_add_separate_work(shop_add_id)`,
    `shop_add_run_choice(shop_add_id, 著作_id, edition_type)` and
    `shop_add_run_volume(shop_add_id, 巻次)`.
  - **Owner functions:** `choose_add_separate_work(add_op_id uuid) RETURNS text`
    and
    `file_add_under_run(add_op_id uuid, 著作_id integer, edition_type edition_type, 巻次 text DEFAULT NULL) RETURNS text`.
  - **`shop_add_state` columns, appended:**
    - `variant jsonb`;
    - `work_choice jsonb`, as `{kind: 'separate'}` or
      `{kind: 'run', 著作_id, edition_type, 巻次|null}`;
    - `offers text[]`, which is `kept_add_offers` with `make` dropped unless the
      ISBN begins `9784`;
    - `awaiting_ndl boolean`, false until Task 3's table exists. Append it in
      Task 3 if it is simpler to create the view once there.

- [ ] **Step 1: Write the failing tests.**
  - pgTAP:
    - `separate work` — an add kept `ambiguous`/`several works`: returns
      `queued`, the row exists, the add is queued.
    - `separate twice` — `queued`, no write.
    - `separate refused for edition detail` — 22023.
    - `run: existing` — `edition 新装版`, 著作 with ja 表現形: choice and
      `queued`.
    - `run with 巻次` — the volume row is `'2'`.
    - `run: wrong type` — `文庫版` for detail `edition 新装版`: 22023.
    - `run then separate` — the run rows are gone.
    - `offers` — one `is()` per detail string in the list above.
    - `offers 9798 drops make` — `shop_add_state.offers` for a 9798 add kept
      `not_found` is `{}`.
    - `owner only` — both functions as discovery_worker: 42501.
  - pytest `test_offers.py::test_every_keep_detail_is_known`: collect every
    `_Keep(` reason and literal or f-string detail prefix in
    `scripts/discover/adds.py`, with `ast`. Assert each is matched by the
    pattern list in `kept_add_offers`, read from the migration text, or is in an
    explicit `NO_OFFER` set: `database refused`, `volume exists without ISBN`,
    `title_only`, `already_tracked` and `unreadable reply`. The test fails when
    the worker adds a detail the server doesn't know.
- [ ] **Step 2: Run them and see them fail.** Run `mise run db:test` and
      `uv run --locked pytest tests/discover/test_offers.py -q`. Expected: FAIL.
- [ ] **Step 3: Write migration part 2.** Follow design D5 and D3's view
      columns.
- [ ] **Step 4: Run them again and see them pass.** Same commands. Expected:
      PASS.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(schema): separate-work and edition-run choices (#309)"`

### Task 3: `apply_add`, awaiting NDL, make from the book, snapshot views

**Files:**

- Modify: `supabase/migrations/20261221000600_kept_add_actions.sql` (part 3)
- Modify: `supabase/tests/370_kept_add_actions.test.sql`
- Modify: `manga.sql`, through `mise run db:dump`

**Interfaces:**

- Consumes: `clear_kept` and `kept_add_offers`.
- Produces:
  - **`apply_add(shop_add_id integer, volume jsonb)`** (same signature). The
    volume now takes:
    - `edition_type` (default `単行本`);
    - `体現形_id`, the without-ISBN branch;
    - `awaiting_ndl` (boolean), honoured by both the new-体現形 path and the
      without-ISBN branch (D7 step 3, D8).
  - **Table:** `release_awaiting_ndl(体現形_id, next_lookup_at)`.
  - **Worker functions:**
    `note_release_unconfirmed(体現形_id integer) RETURNS void` and
    `confirm_release(体現形_id integer, found jsonb) RETURNS void`, where
    `found` is `{release_date, 出版者, シリーズ_id}`.
  - **Owner function:**
    `make_add_from_book(add_op_id uuid, 著作_id integer, 巻次 text, 出版社_id integer) RETURNS text`.
  - **Views:**
    - `shop_work(著作_id, title, 読み, followed, latest_volume_designation, 出版社_id, シリーズ_id, edition_types)`;
    - `shop_publisher_variant(id, name, suggested_publisher_id, suggested_name)`.
  - **`shop_add_state.awaiting_ndl`.**
  - **Warnings (D17):** table `shop_add_warning`; internal `_warn_add`; worker
    function
    `record_add_warning(shop_add_id integer, kind text, detail text) RETURNS void`;
    `shop_add_state.warnings jsonb`, appended.

- [ ] **Step 1: Write the failing pgTAP cases.**
  - Edition types:
    - `edition run: existing` — volume
      `{著作_id, 巻次: '3', edition_type: '新装版', …}` on a 表現形 with
      a 新装版 run of 巻 1 and 2: a 新装版 巻 3; the 単行本 巻 count is
      unchanged.
    - `edition run: new` — `文庫版` on a 単行本-only 表現形: the `edition_run`
      row exists and holds 巻 1.
  - The without-ISBN branch:
    - `without ISBN: want` — not bought, a `want` copy: ISBN set, seen, copy
      count unchanged, `shop_add_added` names the want copy.
    - `without ISBN: shelved` — a new `duplicate` copy, which is the add's.
    - `without ISBN: stored` — `duplicate` (reading (d)).
    - `without ISBN: duplicate only` — `duplicate`.
    - `without ISBN: bought, boxed` — the line's copy is a new `duplicate` at
      the line's price.
    - `without ISBN: bought, want` — the want copy becomes `purchased` on the
      line.
    - `without ISBN: ISBN already set` — 22023.
  - Make from the book:
    - `make: bought` — a 9784… add kept `not_found` on a ¥700 line: 巻 2 is
      created, its 体現形 has the ISBN, the copy is `purchased` on that line,
      the add is `added`, `release_awaiting_ndl` has a row, and the ISBN is not
      in `seen_identifier`.
    - `make: research` — kept `ambiguous`/`several works`, status `research`: a
      `research` copy under 巻 3.
    - `make: 9798` — 22023, the add still kept.
    - `make: ISBN taken` — 23505, the add still kept.
    - `make twice` — `added`, one 体現形 and one copy.
    - `make: replay after the worker added` — the add is added by `apply_add`
      first, then `make_add_from_book` is called: `added`, still one 体現形.
    - `make: full-width 巻次 finds 巻 2` — 「 ２ 」 uses the existing 巻 2.
    - `make: ISBN-less 体現形 takes the ISBN` — a bought add kept `not_found`,
      and 巻 2 has one 通常版 体現形 with no ISBN and a `want` copy, of
      another 出版社 than the one passed: the 体現形 count is unchanged; that
      体現形 has the ISBN and keeps its 出版社; the want copy is `purchased` on
      the line; `release_awaiting_ndl` has its row; the ISBN is not in
      `seen_identifier`; the add is `added`; and it has one `publisher_differs`
      warning naming both 出版社 (D17), also in `shop_add_state.warnings`.
    - `make: same 出版社 no warning` — the same world with the 体現形's own
      出版社 passed: `added`, no warning row.
    - `make twice` also asserts the warning count stays one (extend its world
      with the reuse case rather than adding a test).
    - `make: several ISBN-less 体現形` — two such 体現形 on 巻 2: 22023, the add
      still kept.
    - `make: series from latest of that 出版社` — the 体現形_シリーズ is the
      latest 体現形's シリーズ; with another 出版社 it is 未確認.
    - `make: worker refused` — as discovery_worker: 42501.
  - Warnings:
    - `warning: nobody else writes` — as authenticated, INSERT and DELETE on
      `shop_add_warning`: 42501; as discovery_worker,
      `record_add_warning(…, 'publisher_differs', …)`: 22023, and the same call
      as authenticated: 42501.
    - `warning: worker writes its kind once` — `record_add_warning` with
      `publisher_only_match` twice: one row.
  - Awaiting NDL:
    - `confirm fills only empty` — a 体現形 with no release_date and 出版者
      「秋田書店」 set: `confirm_release` with `2027-01-09` and 「別社」 sets
      the date, keeps 「秋田書店」, records seen, and deletes the mark.
    - `confirm series` — 未確認 replaced by the given シリーズ.
    - `unconfirmed waits a week` — `next_lookup_at` is about `now() + 7 days`.
    - `owner cannot end the wait` — `DELETE FROM release_awaiting_ndl` as
      authenticated: 42501.
    - `awaiting shown` — `shop_add_state.awaiting_ndl` is true for the made add.
  - Views:
    - `shop_work: followed and latest` — a followed 著作 row has
      `followed = true`, and `出版社_id` is its latest 体現形's.
    - `shop_publisher_variant: unlinked only` — a linked variant is absent.
- [ ] **Step 2: Run it and see it fail.** Run `mise run db:test`. Expected: the
      new cases FAIL.
- [ ] **Step 3: Write migration part 3.** Follow design D6 to D9 and D11. The
      bought branch's owned test becomes
      `is_owned(c.status) OR c.status = 'duplicate'` in both bought paths.
      `make_add_from_book` looks for the ISBN-less 体現形 (D7 step 3) after its
      checks, and before it picks the シリーズ.
- [ ] **Step 4: Run it and see it pass.** Run `mise run db:test`, then
      `mise run db:dump`, then `mise run db:test` again (the snapshot check
      included). Expected: PASS.
- [ ] **Step 5: Check the SQL.** Run `mise run check:sql`. Expected: clean.
- [ ] **Step 6: Commit.**
      `jj commit -m "feat(schema): make from the book, awaiting NDL, edition runs and the ISBN-less 体現形 (#309)"`

### Task 4: A title match is confirmed (#292)

**Files:**

- Modify: `scripts/discover/adds.py`
- Modify: `tests/discover/test_adds.py`

**Interfaces:**

- Consumes: `体現形_シリーズ`, `シリーズ`, and `_one_publisher`'s 出版社 (the
  owner's choice or the one match; Task 5 widens it to a set that may be empty).
- Produces:
  - `_confirmed(conn, work_id: int, c: Candidate, publisher_ids: frozenset[int]) -> Literal["label", "出版社", "both"] | None`
    (`None` is unconfirmed; `"出版社"` means the 出版社 agreed and the label is
    unknown, which is D17's warning case; Task 5 raises it);
  - the keep detail `work unconfirmed`, already in `kept_add_offers` (Task 2).

- [ ] **Step 1: Write the failing test.** The record is the stored live reply
      `tests/load/fixtures/ndl/kusuriya-lightnovel.xml` (captured 2026-12-08,
      README in that folder). The stub answers the light novel's ISBN
      9784074108213 with the whole reply: 「薬屋のひとりごと 2」, label
      ヒーロー文庫, 出版者 主婦の友社, NDC 913.6. `distinct_records` keeps the
      one record that holds the ISBN. No NDL request is needed or made.
  - `test_adds_title_match_unconfirmed`, parametrized over the branches that
    differ. In both, the 著作 「薬屋のひとりごと」 has 巻 1, a 体現形 in the
    シリーズ ビッグガンガンコミックス.
    - `other_publisher`: that 体現形 is of スクウェア・エニックス, and
      主婦の友社 is a 出版社. The 出版社 signal disagrees.
    - `same_publisher_other_label`: that 体現形 is of 主婦の友社, which also has
      a シリーズ ヒーロー文庫. The label disagrees, though the 出版社 agrees.

    Each: kept `ambiguous`/`work unconfirmed`, and `counts` unchanged.

  - The basis `_confirmed` returns is pinned by Task 5's warning assertions
    (`test_adds_known_work`, `test_adds_unknown_publisher_known_work`), which
    run through `process`; Task 4 adds no test for it.

  - Give the worlds of `test_adds_known_work`, `test_adds_volume_in_title` and
    `test_adds_known_work_no_volume_kept` a volume of the record's 出版社, of
    another number than the record's and with an ISBN of its own (the `volume`
    helper), since a 著作 with no 体現形 is never confirmed. Their expected
    outcomes do not change. `test_adds_known_work` then covers "The
    出版社 confirms" (its record's label YKコミックス is no シリーズ: unknown).
- [ ] **Step 2: Run it and see it fail.** Run
      `uv run --locked pytest tests/discover/test_adds.py -q`. Expected: both
      cases FAIL with `added` (today's title-only match). The three reworked
      worlds pass already.
- [ ] **Step 3: Implement.** Follow design D16. Call `_confirmed` in `describe`
      right after `_one_work` returns a 著作, before the no-volume check. The
      one query reads the 著作's ja 体現形 with their `出版社_id` and シリーズ
      names; the other reads every シリーズ name once.
- [ ] **Step 4: Run it and see it pass.** Run
      `uv run --locked pytest tests/discover -q`. Expected: PASS, including
      every existing test.
- [ ] **Step 5: Commit.**
      `jj commit -m "fix(discovery): a title match needs the label or the 出版社 to agree (#292)"`

### Task 5: The add processor (`scripts/discover/adds.py`)

**Files:**

- Modify: `scripts/discover/adds.py`
- Modify: `scripts/load/report.py` (`Kind.ADD_WARNING`)
- Modify: `tests/discover/test_adds.py`

**Interfaces:**

- Consumes:
  - `_confirmed` (Task 4), now given D4 step 1's set, which is empty for an
    unknown 出版者;
  - `record_add_warning` (Task 3);
  - `publisher_name`;
  - `record_publisher_variant`;
  - `keep_add(…, variant)`;
  - `apply_add` volume keys `edition_type` and `体現形_id`;
  - the choice tables.
- Produces:
  - `Add(id, isbn, title, publisher_id=None, separate_work=False, run=None)`;
  - `RunChoice(work_id: int, edition_type: str, volume: str | None)`;
  - `Variant(name: str, suggested: int | None)`;
  - `_Keep.variant: str | None`;
  - `describe(conn, c, add: Add) -> tuple[dict, Variant | None, str | None]`,
    the third being the warning detail (set when `_confirmed` returned
    `"出版社"` and the owner chose no 著作). The callers `_decision` and
    `settle` pass the `Add`. `_write` calls
    `record_add_warning(add.id, 'publisher_only_match', detail)` after
    `apply_add` in the same transaction, and adds a `Kind.ADD_WARNING` line to
    the run's report.
  - `_existing_volume(conn, work_id, number, edition, edition_type) -> str | tuple[Literal["体現形"], int]`;
  - `_latest_publisher(conn, work_id) -> int | None`.

- [ ] **Step 1: Write the failing tests.** Use the existing `db` fixture and the
      stub client.
  - `test_adds_linked_variant_matches`, parametrized over the printed 出版者
    「ＫＡＤＯＫＡＷＡ」 and 「ＫＡＤＯＫＡＷＡ / 角川書店」 (two names of one
    出版社) — a linked 「ＫＡＤＯＫＡＷＡ」 on 出版社 P (native 角川書店): the
    add is `added`, and its 体現形 has 出版社 P and the printed 出版者.
  - `test_adds_unknown_publisher_known_work` — volume 1 of P in P's シリーズ
    「カドコミ」, and the record is volume 2 labelled 「カドコミ」 and printed
    「ＫＡＤＯＫＡＷＡ」: `added`, 出版社 P, 出版社 count unchanged, and the
    variant is unlinked with suggestion P. The label confirmed it, so there is
    no `shop_add_warning` row.
  - In `test_adds_known_work` (its record's label is no シリーズ, so only the
    出版社 agrees; Task 4's reworked world), assert one `publisher_only_match`
    row whose detail names the 出版社 and the 出版者, and one `ADD_WARNING` line
    in the report. No new test or world.
  - Add the case `unknown_publisher` to Task 4's
    `test_adds_title_match_unconfirmed`: no 出版社 matches 主婦の友社, so
    nothing agrees. Kept `ambiguous`/`work unconfirmed`, nothing created, and an
    unlinked variant 「主婦の友社」 with no suggestion.
  - `test_adds_unknown_publisher_new_work` — 「管狐のモナカ ２」 printed
    「ＫＡＤＯＫＡＷＡ」, no 著作: kept `unknown_publisher`, the kept variant
    row names 「ＫＡＤＯＫＡＷＡ」, and there is no suggestion.
  - `test_adds_variant_and_other_house_ambiguous` — Review Focus 3.
  - `test_adds_linked_then_requeued_added` — after `link_publisher_variant`,
    `process` with the same record: `added` under P.
  - `test_adds_separate_work` — two 著作 share the title, with a separate-work
    row: a new 著作, `added`.
  - `test_adds_separate_work_spinoff_title` — the record is 「試験 : 外伝」: the
    new 著作's title is 「試験 : 外伝」.
  - `test_adds_run_existing` — 「試験 新装版 3」, a run choice for 新装版:
    新装版 巻 3, and the 単行本 巻 are unchanged.
  - `test_adds_run_new` — 「試験 文庫版 1」: a 文庫版 run with 巻 1.
  - `test_adds_run_typed_volume` — 「試験 愛蔵版」, run volume `2`: 愛蔵版 巻 2.
  - `test_adds_run_no_volume_kept` — 「試験 愛蔵版」 with no typed 巻次: kept
    `ambiguous`.
  - Rewrite `test_adds_volume_without_isbn_kept` as
    `test_adds_volume_without_isbn_takes_isbn`, parametrized over the copy
    statuses that take different branches: `want` and `shelved`. The bought
    cases are in Task 3's pgTAP.
  - `test_adds_several_without_isbn_kept` — two ISBN-less 通常版 体現形 of 巻
    4: kept `ambiguous`.
- [ ] **Step 2: Run them and see them fail.** Run
      `uv run --locked pytest tests/discover/test_adds.py -q`. Expected: the new
      tests FAIL.
- [ ] **Step 3: Implement.** Follow design D4. `due_adds` joins
      `shop_add_separate_work`, `shop_add_run_choice` and `shop_add_run_volume`.
      `_write` calls `record_publisher_variant` before `apply_add` or `keep_add`
      when a variant is carried.
- [ ] **Step 4: Run them and see them pass.** Run
      `uv run --locked pytest tests/discover -q`. Expected: PASS, including
      every existing test in `test_adds.py`.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(discovery): adds match 出版社 through variants, take the owner's work choice (#309)"`

### Task 6: The awaiting-NDL lookup in the add tick

**Files:**

- Modify: `scripts/discover/adds.py`, `scripts/load/report.py` (Kind) and
  `scripts/discover/__main__.py` (call `confirm_releases` after `process`, if
  the tick lives there)
- Modify: `tests/discover/test_adds.py`

**Interfaces:**

- Consumes: `note_release_unconfirmed` and `confirm_release` (Task 3).
- Produces:
  - `confirm_releases(conn, client, report, limit=LIMIT, offline=False) -> dict[str, int]`;
  - `Kind.RELEASE_CONFIRMED = "release-confirmed"`;
  - `Kind.RELEASE_DIFFERS = "release-differs"`;
  - `Kind.PUBLISHER_VARIANT = "publisher-variant"`.

- [ ] **Step 1: Write the failing tests.**
  - `test_release_confirmed` — a made 体現形 awaiting NDL, and the stub's record
    gives `2027-01-09` and 「秋田書店」: the date is set, 出版者 set, the ISBN
    seen, no mark, and one `release-confirmed` line.
  - `test_release_still_missing_waits` — the stub has no record: no write but
    `next_lookup_at`. A second `confirm_releases` at once sends no request
    (`client.requests_made` unchanged).
  - `test_release_differs_reported` — the record reads volume 3 of another
    出版社: 巻次 still 2, 出版社 unchanged, the mark gone, and one
    `release-differs` line naming `2 → 3` and both 出版社.
  - `test_has_work_counts_due_marks` — no queued add, one due mark: `has_work`
    is true.
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** Follow design D6.
- [ ] **Step 4: Run them and see them pass.** Run
      `uv run --locked pytest tests/discover -q`. Expected: PASS.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(discovery): a volume made from the book is confirmed by NDL (#309)"`

### Task 7: Discovery classifies through the names and records variants

**Files:**

- Modify: `scripts/discover/series.py`, `scripts/discover/harvest.py`,
  `scripts/discover/search.py` (pass `names`) and `scripts/discover/runner.py`
  (load `names` once)
- Modify: `tests/discover/test_series.py` and `tests/discover/test_harvest.py`

**Interfaces:**

- Consumes: `publisher_name` and `record_publisher_variant`.
- Produces:
  - `Run.publisher_names: tuple[str, ...]`;
  - `load_names(conn) -> list[tuple[int, str]]`;
  - `classify(record, runs, known, seen, names)`, with the new `Outcome.kind`
    `"variant"` and `Outcome.suggested: int | None`;
  - `Tally.variants`.

- [ ] **Step 1: Write the failing tests.**
  - `test_series.py`, pure:
    - `test_linked_variant_creates` — a run whose `publisher_names` holds
      「ＫＡＤＯＫＡＷＡ」, a record printed so: `create`.
    - `test_unknown_publisher_is_variant` — no name matches: `variant`,
      suggested = the run's `publisher_id`.
    - `test_other_house_is_unmatched` — the record prints another 出版社's
      native name from `names`: `unmatched`.
  - Extend `test_load_runs_latest_by_release_date` with one assertion on
    `publisher_names`. Extend the existing `test_other_publisher_unmatched` to
    pass `names`.
  - `test_harvest.py`:
    - `test_variant_recorded_then_found` — one window: an unknown 出版者 for a
      followed series records the variant (suggesting the series' 出版社), one
      `publisher-variant` line, nothing created, and the ISBN not seen. Then
      `link_publisher_variant`, and the same window again: 巻 8 `pending`, and
      the ISBN seen.
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** Follow design D10.
- [ ] **Step 4: Run them and see them pass.** Run
      `uv run --locked pytest tests/discover -q`. Expected: PASS.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(discovery): followed-series matching through 出版社 variants (#309)"`

### Task 8: The shop app — actions, forms, variant list, outbox kinds

**Files:**

- Modify:
  - `app/shop/adds.js`
  - `app/shop/sync.js`
  - `app/shop/cache.js` (`shop_work`, `shop_publisher_variant`)
  - `app/shop/app.js` (wiring, count)
  - `app/shop/index.html` (`<dialog id="settle-add">`, the variant list)
  - `app/shop/i18n.js`
  - `app/shop/shop.css`
  - `app/shop/sw.js` (the cache version)
- Create: `tests/app/test_shop_adds.py`, which runs `adds.js`'s pure helpers
  under bun with `idb.js`, `sync.js` and `cache.js` stubbed, as
  `test_shop_cache.py` does

**Interfaces:**

- Consumes:
  `shop_add_state.{offers, variant, work_choice, awaiting_ndl, warnings}`,
  `shop_work`, `shop_publisher_variant`, and the five owner functions.
- Produces:
  - **In `adds.js`:**
    - `makeFromBook(addOpId, workId, volume, publisherId, label, send)`;
    - `chooseSeparateWork(addOpId, label, send)`;
    - `fileUnderRun(addOpId, workId, editionType, volume|null, label, send)`;
    - `linkVariant(variantId, publisherId, label, send)`;
    - `createPublisherForVariant(variantId, nativeName, englishName, label, send)`;
    - `searchWorks(works, query) -> works`, with the followed first, then by
      title;
    - `editionOffer(work, editionType) -> "existing" | "new"`;
    - `ownerCount(adds, variants) -> number`;
    - `normalizeVolume(text) -> string` (NFKC, trim).
  - **Outbox kinds:** `add_make`, `add_separate`, `add_run`, `variant_link` and
    `variant_create`.

- [ ] **Step 1: Write the failing bun tests.**
  - `test_search_followed_first`
  - `test_search_by_reading_and_fullwidth`
  - `test_edition_offer_existing_and_new` — `edition_types`
    `["単行本","新装版"]` gives `existing` for 新装版 and `new` for 文庫版.
  - `test_owner_count_variants_not_named` — one kept not_found add, one variant
    no add names, one variant a kept add names: 2.
  - `test_owner_nodes_from_offers` — `offers` `["link"]` draws the link row;
    `["make","separate"]` draws both buttons; `[]` for a 9798 not_found draws
    retry and withdraw only.
  - `test_empty_volume_blocked` — the form's submit helper returns the
    `volumeNeeded` key and enqueues nothing.
  - `test_warning_lines` — an added add with `warnings` of two kinds draws two
    「注意」 lines, one without draws none, and `ownerCount` is unchanged by
    them.
- [ ] **Step 2: Run them and see them fail.** Run
      `uv run --locked pytest tests/app/test_shop_adds.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Follow design D12.
  - Add the new kinds to `REPLAY` and `SETTLED` in `sync.js`.
  - A queued `variant_*` marks the variant waiting in `knownAdds` and the
    variant list.
  - Draw each of the add's `warnings` as a 「注意」 line on an added add's card
    (D17), beside 「NDL未確認」; labels in both languages.
  - Bump `sw.js`'s version.
- [ ] **Step 4: Run them and see them pass.** Run
      `uv run --locked pytest tests/app -q` and `mise run check`. Expected: PASS
      and clean.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(app): kept-add actions and 出版社 variants in the shop app (#309)"`

### Task 9: Stack tests, deploy step, and the scenario map

**Files:**

- Modify: `tests/deploy/test_shop_stack.py`, `deploy/README.md` (the new step
  23, numbered after main's latest) and
  `openspec/changes/kept-add-actions/tasks.md`

**Interfaces:**

- Consumes: everything above.

- [ ] **Step 1: Write the two stack tests.** Each uses the existing `world` and
      `shop_signed_in`. Neither asserts on the cover box (#362).
  1. `test_kept_add_actions_offline` covers:
     - one add kept `not_found` (9784…, bought on a line);
     - one add kept `unknown_publisher` naming 「ＫＡＤＯＫＡＷＡ」;
     - one add kept `ambiguous`/`edition 新装版`;
     - one add kept `ambiguous`/`several works`;
     - one 9798 add kept `not_found`.

     Offline, it:
     - makes the first from the book, from a followed 著作 (the 出版社
       prefilled, the empty 巻次 blocked first, then 2);
     - links the second to 角川書店;
     - files the third under the existing 新装版 run (the offer reads existing);
     - chooses a separate work for the fourth;
     - asserts the 9798 card has no 本から作成.

     Back online, it asserts the server states: added with `awaiting_ndl`,
     queued, queued with the run, queued separate. The app then
     shows 「NDL未確認」 on the first.

  2. `test_publisher_variants_listed` covers:
     - one kept not_found add and an unlinked variant suggesting 角川書店: the
       count is 2;
     - confirming the suggestion links it, and the list empties;
     - a second variant, offline, linked to another 出版社, then online: the
       server links it there;
     - a third variant, given 「新星社」/"Shinseisha" through the create form:
       one 出版社;
     - a `make` queued for an add whose ISBN a fixture 体現形 then takes: an
       attention item with the reason, and the add still kept.
- [ ] **Step 2: Run them and see them pass.** Run
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "kept_add_actions or publisher_variants" -q`,
      then `mise run check:stack` once for the whole stack. Expected: PASS.
- [ ] **Step 3: Write the deploy step.** In `deploy/README.md`, add step 23,
      "Kept-add actions" (design, "The migration, and its order"): one-line
      commands, no `\` continuations, and no `sudo` (the owner runs as root).
- [ ] **Step 4: Check the scenarios and format.** Every scenario in the map
      below must have a test that exists and passes. Run
      `mise exec -- openspec validate kept-add-actions --strict` and
      `mise run format`.
- [ ] **Step 5: Commit.**
      `jj commit -m "test(stack): kept-add actions and 出版社 variants; deploy step (#309)"`

## Sizes (real work, no padding)

About 19 h in all: the Gate 3 plan's 16.5 h, plus 0.5 h for reusing the
ISBN-less 体現形 (Task 3), 1 h for #292 (Task 4) and 1 h for the warnings (D17:
0.3 h in Task 3, 0.3 h in Task 5, 0.4 h in Task 8, which also shows them).

| Task | What                                      | Size                                                          |
| ---- | ----------------------------------------- | ------------------------------------------------------------- |
| 1    | variants, view, link/create, backfill     | ~250 lines SQL, ~16 pgTAP cases; about 2 h                    |
| 2    | work choices, offers, view columns        | ~150 lines SQL, ~10 cases, one pytest; about 1.5 h            |
| 3    | apply_add branches, make, awaiting, views | ~350 lines SQL (most of it apply_add), ~31 cases; about 3.8 h |
| 4    | title match confirmed (#292)              | ~50 lines Python, 1 test (2 cases), 3 worlds; about 1 h       |
| 5    | add processor                             | ~165 lines Python, ~14 tests; about 2.8 h                     |
| 6    | awaiting-NDL lookup                       | ~80 lines, 4 tests; about 1 h                                 |
| 7    | discovery classify and harvest            | ~60 lines, 5 tests; about 1 h                                 |
| 8    | shop app                                  | ~420 lines JS/HTML/CSS, 7 bun tests; about 3.9 h              |
| 9    | two stack tests, README                   | ~250 lines of test; about 2 h, plus stack runs                |

## Scenario → test map

pgTAP cases are in `supabase/tests/370_kept_add_actions.test.sql` (named by
their description). Python tests are in `tests/discover/`; app and stack tests
are named. "existing" marks a test already on main that keeps covering an
unchanged scenario.

### catalog/collection-model

| Scenario                                  | Test                                                                                 |
| ----------------------------------------- | ------------------------------------------------------------------------------------ |
| A linked variant matches its 出版社       | pgTAP `name view: linked variant`; `test_adds_linked_variant_matches`                |
| An unlinked variant matches nothing       | pgTAP `name view: unlinked absent`                                                   |
| Two names of one 出版社                   | `test_adds_linked_variant_matches` (parametrized on 「ＫＡＤＯＫＡＷＡ / 角川書店」) |
| A variant is recorded once                | pgTAP `variant recorded once`                                                        |
| Linking clears the suggestion             | pgTAP `link clears suggestion`                                                       |
| A 出版社 created and linked in one write  | pgTAP `create and link`                                                              |
| Creating a 出版社 that exists links to it | pgTAP `create: existing native name links`                                           |
| A linked variant stays linked             | pgTAP `relink refused`                                                               |
| The worker cannot link or create          | pgTAP `worker cannot link or create`                                                 |

### catalog/volume-drafts

| Scenario                                              | Test                                                                               |
| ----------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Unknown work added                                    | existing `test_adds_new_work`                                                      |
| The add's status is the copy's                        | existing 310 `apply_add known work: the copy takes the add's status (research)`    |
| Another volume of a known work                        | existing `test_adds_known_work` (its world gains a volume, Task 4)                 |
| Already tracked                                       | existing 310 `apply_add: the ISBN is on a 体現形 already`                          |
| A linked variant matches                              | `test_adds_linked_variant_matches`                                                 |
| An unknown 出版者 on a known work                     | `test_adds_unknown_publisher_known_work`                                           |
| Nothing found                                         | existing `test_adds_not_found`                                                     |
| A not-found add is retried after a week               | existing `test_adds_not_found_retried_after_a_week`                                |
| A not-found add waits for its next retry              | existing `test_adds_not_found_retried_after_a_week`                                |
| Other kept adds are not retried                       | existing `test_adds_not_found_retried_after_a_week`                                |
| Ambiguous match                                       | existing `test_adds_ambiguous`                                                     |
| Several matching 出版社 are named                     | existing `test_adds_publishers_named`                                              |
| Duplicate records of one book are merged              | existing `test_adds_duplicate_records_merged`                                      |
| Existing 著作 without a volume number                 | existing `test_adds_known_work_no_volume_kept`                                     |
| Existing 巻 without an ISBN                           | `test_adds_volume_without_isbn_takes_isbn[want]`                                   |
| An unknown 出版者 on a new work                       | `test_adds_unknown_publisher_new_work`                                             |
| Title-only add                                        | existing `test_adds_title_only_no_request`                                         |
| A kept ambiguous add is retried                       | existing 310 `retry_add`                                                           |
| A 出版社 is chosen                                    | existing 310 `choose_add_publisher`; existing `test_adds_publishers_named`         |
| A 出版社 the add does not name is refused             | existing 310 `choose_add_publisher`                                                |
| Linking the printed name queues the waiting adds      | pgTAP `link queues waiting adds`; `test_adds_linked_then_requeued_added`           |
| A 出版社 created for the printed name                 | pgTAP `create and link`                                                            |
| Linking twice                                         | pgTAP `link twice`                                                                 |
| A separate work                                       | `test_adds_separate_work`                                                          |
| A separate work for a spin-off                        | `test_adds_separate_work_spinoff_title`                                            |
| Filed under an existing edition run                   | `test_adds_run_existing`; pgTAP `edition run: existing`                            |
| A new edition run                                     | `test_adds_run_new`; pgTAP `edition run: new`                                      |
| An edition run with a typed 巻次                      | `test_adds_run_typed_volume`                                                       |
| A bought volume made from the book                    | pgTAP `make: bought`                                                               |
| A volume made from the book for the want list         | pgTAP `make: research`                                                             |
| A non-Japanese ISBN is not made from the book         | pgTAP `make: 9798`                                                                 |
| A volume known without its ISBN made from the book    | pgTAP `make: ISBN-less 体現形 takes the ISBN`                                      |
| Making from the book twice                            | pgTAP `make twice`                                                                 |
| A withdrawn add is not looked up                      | existing `test_adds_withdrawn_not_looked_up`                                       |
| An added add cannot be withdrawn                      | existing 310 `withdraw_add`                                                        |
| A bought add cannot be withdrawn                      | existing 310 `withdraw_add`                                                        |
| Withdrawing twice                                     | existing 310 `withdraw_add`                                                        |
| The worker cannot withdraw                            | existing 310 `Who may call them`                                                   |
| The worker cannot make a volume from the book         | pgTAP `make: worker refused`                                                       |
| Confirmed by a later lookup                           | `test_release_confirmed`; pgTAP `confirm fills only empty`                         |
| Still not catalogued                                  | `test_release_still_missing_waits`; pgTAP `unconfirmed waits a week`               |
| The owner's values stand                              | `test_release_differs_reported`                                                    |
| Only the processor confirms                           | pgTAP `owner cannot end the wait`                                                  |
| The light novel of a manga is not filed under it      | `test_adds_title_match_unconfirmed[other_publisher]`                               |
| An unknown 出版者 on a same-titled work               | `test_adds_title_match_unconfirmed[unknown_publisher]`                             |
| A contradicting label outweighs the 出版社            | `test_adds_title_match_unconfirmed[same_publisher_other_label]`                    |
| A match confirmed by the 出版社 alone is warned about | `test_adds_known_work` (warning assertions)                                        |
| A match confirmed by the label is not warned about    | `test_adds_unknown_publisher_known_work` (no-warning assertion)                    |
| A reused volume of another 出版社 is warned about     | pgTAP `make: ISBN-less 体現形 takes the ISBN`                                      |
| The same 出版社 raises no warning                     | pgTAP `make: same 出版社 no warning`                                               |
| A repeat writes no second warning                     | pgTAP `make twice`                                                                 |
| Nobody else writes a warning                          | pgTAP `warning: nobody else writes`; `warning: worker writes its kind once`        |
| The volume is on the want list                        | pgTAP `without ISBN: want`; `test_adds_volume_without_isbn_takes_isbn[want]`       |
| The volume is owned                                   | pgTAP `without ISBN: shelved`; `test_adds_volume_without_isbn_takes_isbn[shelved]` |
| A bought add of an owned volume                       | pgTAP `without ISBN: bought, boxed`                                                |
| A bought add of a wanted volume                       | pgTAP `without ISBN: bought, want`                                                 |

### ingestion/discovery

| Scenario                                 | Test                                                                       |
| ---------------------------------------- | -------------------------------------------------------------------------- |
| A forthcoming volume becomes a candidate | existing `test_create_new_volume`                                          |
| A volume printed under a linked variant  | `test_linked_variant_creates`                                              |
| Another work's record is ignored         | existing `test_other_work_unmatched`                                       |
| Another publisher's record is ignored    | `test_other_house_is_unmatched`; existing `test_other_publisher_unmatched` |
| An unknown 出版者 is recorded            | `test_unknown_publisher_is_variant`; `test_variant_recorded_then_found`    |
| Found again once linked                  | `test_variant_recorded_then_found`                                         |

### client/shopping-pwa

| Scenario                                        | Test                                                                        |
| ----------------------------------------------- | --------------------------------------------------------------------------- |
| Kept adds counted and listed first              | existing `test_kept_adds_ask_for_owner`                                     |
| Next retry shown                                | existing `test_kept_adds_ask_for_owner`                                     |
| Retry from the app                              | existing `test_add_outcome_shown`                                           |
| 出版社 chosen from the app                      | existing `test_kept_adds_ask_for_owner`                                     |
| Withdrawn offline                               | existing `test_kept_adds_ask_for_owner`                                     |
| The record decides the 出版社                   | existing `test_kept_adds_ask_for_owner`                                     |
| Printed name linked offline                     | `test_kept_add_actions_offline`                                             |
| A 出版社 created for the printed name           | `test_publisher_variants_listed`                                            |
| An existing edition run offered                 | `test_kept_add_actions_offline`; bun `test_edition_offer_existing_and_new`  |
| A new edition run offered                       | bun `test_edition_offer_existing_and_new`                                   |
| A separate work from the app                    | `test_kept_add_actions_offline`                                             |
| No making from the book for a non-Japanese ISBN | `test_kept_add_actions_offline`; bun `test_owner_nodes_from_offers`         |
| Awaiting NDL shown                              | `test_kept_add_actions_offline`                                             |
| A warning shown on the settled add              | bun `test_warning_lines`                                                    |
| Made from the book offline                      | `test_kept_add_actions_offline`                                             |
| Followed series first, 出版社 prefilled         | bun `test_search_followed_first`; `test_kept_add_actions_offline`           |
| A 著作 found by title                           | bun `test_search_by_reading_and_fullwidth`                                  |
| No 巻次, no request                             | bun `test_empty_volume_blocked`; `test_kept_add_actions_offline`            |
| Refused when sent                               | `test_publisher_variants_listed`                                            |
| A suggested link confirmed                      | `test_publisher_variants_listed`                                            |
| Counted with the kept adds                      | bun `test_owner_count_variants_not_named`; `test_publisher_variants_listed` |
| Another 出版社 chosen offline                   | `test_publisher_variants_listed`                                            |
