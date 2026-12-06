# adopt-ncr2018-collection-model Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the hand-written `manga.sql` with tested Supabase migrations
that implement the NCR2018 collection model, classification, contents, credits,
store layout and discovery bookkeeping, behind one task runner.

**Architecture:** Schema lives in `supabase/migrations/`, one file per
capability, applied in timestamp order. pgTAP tests in `supabase/tests/` run
through `psql` against a throwaway `supabase/postgres:17.12.0.006` container.
`manga.sql` is a generated `pg_dump` snapshot. All tasks run from `mise.toml`.

**Tech Stack:** PostgreSQL 17.12 (Supabase image, ICU, pgTAP 1.3.3), mise
2026.12, prettier 3.10.2, markdownlint-cli2 0.24.2, OpenSpec CLI 1.13.2,
Supabase CLI 3.5.0, Python 3.14 + uv (ruff, pytest), Docker (OrbStack).

**Status:** Gate 3 approved by the owner, 2026-12-05, after the Review Focus
cases were resolved (series-less volumes, two-series runs, ISBN normalization,
whole-number chapters, deletes). Execution: subagent-driven.

**Spec:** `proposal.md` and `specs/**/spec.md` in this folder (the authority),
with `design.md` for the how. Read both before any task.

## Global Constraints

- Identifiers: glossary names where a sourced row exists, otherwise English
  snake_case (ADR-004). Chosen names: 著作, 表現形, `edition_run`, 巻, 体現形,
  個別資料, 出版社, シリーズ, 結合商標, 書影, 個人, 関連, 関連指示子,
  `vocabulary`, 統制語, 付与, `シリーズ_統制語`, 内容細目, 小売店,
  `小売店_section`, `section_統制語`, `section_シリーズ`, `discovery_source`,
  `seen_identifier`, 出典.
- Primary keys are `id`; foreign keys are `<table>_id` (for example `著作_id`).
- Every FK is `ON DELETE RESTRICT`; every FK column is indexed.
- Strings are `text` with regex CHECKs; timestamps `timestamptz`; booleans
  `boolean NOT NULL DEFAULT false`; JPY `numeric(10, 0)`, USD `numeric(10, 2)`.
- Every entity table has `created_at`, `modified_at`
  (`timestamptz NOT NULL DEFAULT now()`) and a `BEFORE UPDATE` trigger calling
  `update_modified_at()`.
- Kana readings: katakana CHECK `~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$'`. Write it
  with Python using `chr(92)` and confirm with `grep -c u30A0` after every edit.
- ADR references in the schema are `COMMENT ON … IS '… (ADR-NNN §N)'`.
- `巻次` uses `COLLATE natural_sort`
  (`CREATE COLLATION natural_sort (provider = icu, locale = 'und-u-kn')`).
- Owned statuses: `purchased`, `shelved`, `boxed`, `stored`. Want-list statuses:
  `pending`, `research`, `queued`, `want`, `in cart`, `proxy request`,
  `ordered`.
- Version control is jj. One jj change per task, described as the task's commit
  message. Never `git commit`.
- Every task ends with `mise run check` and `mise run db:test` (from Task 3 on)
  passing.

## Review Focus

1. **A 体現形 with no シリーズ.** Magazine issues, some publishers' books and
   the Airtable rows whose "label" is a publisher name have none. Format views,
   the purchase list, the mark view and store-section matching must return them
   (`LEFT JOIN 体現形_シリーズ`), not drop them. Test in Task 4 and Task 8.
2. **A 著作 whose 体現形 span two シリーズ.** This happens when a run crossed
   Kadokawa's absorption of ASCII Media Works or Media Factory (for example
   volumes 1–3 in 電撃コミックス, 4–8 in 電撃コミックスNEXT). Both labels'
   defaults apply, and an exclusion removes one; 既刊 and 所持 still count one
   run. Test in Task 4 (counts) and Task 5 (terms).
3. **ISBN input in other forms.** The owner's decision: normalize to ISBN-13 on
   entry, and keep nothing of the entered form. Normalization lives in the
   database (`isbn_normalize`, used by a trigger on 体現形 and by
   `isbn_lookup`), so the scanner, typed input, the loader and discovery all get
   the same result. Inputs that bite: an ISBN-10 ending in `X`, an ISBN-10 with
   a bad check digit (must be rejected, not converted into a valid-looking
   ISBN-13), full-width digits and hyphens typed with a Japanese IME, and the
   192 書籍JAN price barcode scanned by mistake. Test in Task 4; the spec
   scenarios cover them.
4. **Decimal chapter numbers.** Owner decision: chapter ranges are whole
   numbers; decimal chapters are extras titled with their number; parts of a
   serialized chapter are recorded as the whole chapter. The trap is a loader
   passing `9.5` as a float, which an `integer` column would round to 10 without
   error; the `numeric` column plus a whole-number CHECK rejects it. Test in
   Task 6.
5. **Deletes.** A single stray `ON DELETE CASCADE` among ~30 tables, or a
   foreign key that omits the clause and gets `NO ACTION`, would pass review
   unnoticed; a catalog-wide test (Task 3) fails on either. Under ADR-006 a
   delete also states a fact: removing a series membership must not strand a
   recorded mark (DELETE trigger, Task 4), and a series change is an UPDATE, not
   delete-then-insert. Storage images have no foreign key; that risk belongs to
   the deployment change (ADR-003 roadmap item 2).

---

## File structure

```text
mise.toml                         tool pins and every task (Task 1)
.markdownlint-cli2.yaml           Markdown lint rules and exclusions (Task 1)
pyproject.toml                    ruff + pytest + genanki in the dev group (Task 1)
scripts/db/test.sh                db:test runner (Task 3)
scripts/db/dump.sh                db:dump (Task 3)
supabase/config.toml              minimal CLI config (Task 3)
supabase/migrations/
  20261206000000_foundation.sql        extensions, collation, helpers (Task 3)
  20261206000100_collection_model.sql  (Task 4)
  20261206000200_classification.sql    (Task 5)
  20261206000300_contents.sql          (Task 6)
  20261206000400_credits.sql           (Task 7)
  20261206000500_store_layout.sql      (Task 8)
  20261206000600_discovery.sql         (Task 9)
  20261206000700_deferred_domains.sql  (Task 10)
supabase/tests/
  000_harness.test.sql … 090_deferred_domains.test.sql
tests/tooling/test_repo_tasks.py  (Task 1)
tests/tooling/test_db_tasks.py    (Task 3, needs Docker)
manga.sql                         generated (Task 3 onward)
```

The design calls for one `<timestamp>_baseline.sql`. This plan splits it into
one file per capability so each task owns one file; nothing is deployed, so the
split has no runtime effect. All are applied before any data exists.

## pgTAP conventions (every test file)

```sql
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(<n>);
-- fixtures: plain INSERTs inside this transaction
-- assertions: one per scenario at least, named after the scenario
SELECT * FROM finish(true);  -- raises if any assertion failed
ROLLBACK;
```

Test descriptions start with the spec scenario's exact title, for example
`'Second original expression rejected'`. Rejections use `throws_ok` with the
SQLSTATE (`23505` unique, `23503` FK, `23514` check, `23502` not null, `22P02`
or `23514` for an invalid enum value, `42501` insufficient privilege or RLS).

---

### Task 1: Repository tasks (mise), Markdown lint and format

**Files:**

- Modify: `mise.toml`, `pyproject.toml`, `CLAUDE.md` (Commands section), every
  Markdown file that fails the new checks
- Create: `.markdownlint-cli2.yaml`, `tests/tooling/test_repo_tasks.py`

**Interfaces:**

- Produces: `mise run format`, `mise run check`, `mise run anki`; sub-tasks
  `check:md-format`, `check:md-lint`, `check:specs`, `check:py`, each accepting
  optional file arguments (default: the whole repo).

- [ ] **Step 1: Write the failing tests** in `tests/tooling/test_repo_tasks.py`
      (pytest, subprocess, `tmp_path`):
  - `test_task_list` — `mise tasks` output contains `format`, `check`,
    `db:test`, `anki`, each with a non-empty description. (Scenario: Task list.)
    `db:test` may be a stub until Task 3.
  - `test_format_rewraps_long_lines` — write a Markdown file in `tmp_path` with
    a 200-character paragraph; run `mise run format -- <file>`; assert no line
    exceeds 80 characters and `mise run check:md-format -- <file>` exits 0.
    (Scenario: Reformatting a document.)
  - `test_lint_failure_names_file_and_rule` — a file with `# A` then `### B`;
    `mise run check:md-lint -- <file>` exits non-zero and its output contains
    the file name and `MD001`. (Scenario: Lint failure fails the check.)
  - `test_invalid_spec_fails` — copy `openspec/config.yaml` into a temp project
    with one change whose spec delta has a requirement with no `#### Scenario:`;
    `mise run check:specs` with `cwd` there exits non-zero. (Scenario: Invalid
    spec fails the check.)
  - `test_clean_repo_passes` — `mise run check` in the repo root exits 0.
    (Scenario: Clean repository passes.)
- [ ] **Step 2: Run** `uv run pytest tests/tooling/test_repo_tasks.py -v`.
      Expected: FAIL (tasks missing).
- [ ] **Step 3: Implement.**
  - `mise.toml` `[tools]`: `"npm:prettier" = "3.10.2"`,
    `"npm:markdownlint-cli2" = "0.24.2"`,
    `"npm:@fission-ai/openspec" = "1.13.2"`, `supabase = "3.5.0"`; keep `bun`.
  - Tasks: `format` (prettier `--write` on Markdown, `ruff format`), `check`
    (depends on the four `check:*` tasks), `check:md-format`
    (`prettier --check`), `check:md-lint` (`markdownlint-cli2`), `check:specs`
    (`openspec validate --all --strict`), `check:py` (`ruff check`,
    `ruff format --check`), `anki` (`uv run python scripts/glossary-anki.py`).
    Use `usage` for optional file arguments.
  - `.markdownlint-cli2.yaml`: extend `markdownlint/style/prettier`; ignore
    `.claude/skills/openspec-*/**`, `.claude/commands/opsx/**`, `node_modules`,
    `.venv`, `data/`. Any further ignore needs a comment saying why.
  - Prettier ignore (`.prettierignore`): the same generated paths.
  - `pyproject.toml`: move `ruff` from `dependencies` to the dev group.
  - Run `mise run format`, then fix remaining lint findings by hand in every
    Markdown file, including `docs/archived/` and `docs/plans/`.
  - `CLAUDE.md` Commands: replace the command block with the mise tasks; keep
    the schema load test until Task 3 replaces it.
- [ ] **Step 4: Run** `uv run pytest tests/tooling/test_repo_tasks.py -v` and
      `mise run check`. Expected: all PASS, exit 0.
- [ ] **Step 5: Commit** —
      `jj describe -m "build: mise task runner with Markdown lint and format"`
      then `jj new`.

### Task 2: Glossary rows for the new identifiers

**Files:**

- Modify: `docs/domain/glossary.md`

**Interfaces:**

- Consumes: the proposal's identifier table and the research sources recorded in
  `design.md` (Naming) and the proposal.
- Produces: a sourced row for every Japanese identifier in Global Constraints
  that lacks one, so later tasks may use the names.

- [ ] **Step 1:** Add rows (用語, 読み, Gloss, Definition, Source, Schema,
      Status `unverified`) for 個人, シリーズ (UI label レーベル), 結合商標,
      関連, 関連指示子, 著者, 美術制作者, 編纂者, 訳者, 編者, 挿絵者, レタラー,
      装丁者, 統制語, 付与, 内容細目, 出典, 連載状況 and its
      values, キャリア種別
      and its values, 出版者, 頒布者, シリーズ内番号, 付録. Add source keys for
      NCR2018 ch. 44, NCR2018 appendix C.2, NCR2018 appendix D, 商標法 §2,
      DC-NDL 3.0, NDL ジャンル・形式用語作業指針 (2024年3月), NDL 件名作業指針
      (2025年9月). Replace secondary NCR2018 sources on existing rows with the
      JLA text where the row's term appears there.
- [ ] **Step 2: Run** `mise run check` and `mise run anki`. Expected: exit 0;
      the deck note count equals the glossary row count.
- [ ] **Step 3: Owner review.** Stop and ask the owner to mark rows `verified`.
      Later tasks may proceed on `unverified` rows; the change is not archived
      until they are verified.
- [ ] **Step 4: Commit** —
      `docs(domain): glossary rows for collection-model identifiers`.

### Task 3: Schema test harness and snapshot

**Files:**

- Create: `supabase/config.toml`, `scripts/db/test.sh`, `scripts/db/dump.sh`,
  `supabase/migrations/20261206000000_foundation.sql`,
  `supabase/tests/000_harness.test.sql`, `tests/tooling/test_db_tasks.py`
- Modify: `mise.toml` (tasks `db:test`, `db:dump`), `manga.sql` (now generated),
  `CLAUDE.md` (schema load test → `mise run db:test`)

**Interfaces:**

- Produces:
  - `mise run db:test [--reverse] [--migrations DIR] [--tests DIR]` — exit 0
    only if every migration applies and every test file passes.
  - `mise run db:dump` — rewrites `manga.sql`.
  - Foundation SQL: `natural_sort` collation; `update_modified_at()` trigger
    function; `isbn_normalize(raw text) RETURNS text IMMUTABLE STRICT` (NFKC,
    then strip `-`, `ー`, `－` and whitespace; 13 digits pass through; 10
    characters with a valid mod-11 check, `X` allowed last, become `978` + the
    first nine + a new mod-10 check; anything else raises SQLSTATE `22023` with
    a message naming the input);
    `isbn13_is_valid(text) RETURNS boolean IMMUTABLE` (13 digits, mod-10 weights
    1,3); domain `katakana_text` (text with the kana CHECK).

- [ ] **Step 1: Write the failing tests.**
  - `supabase/tests/000_harness.test.sql`: `natural_sort` orders
    `{26,25.10,3,25.2,25}` as `{3,25,25.2,25.10,26}`;
    `isbn13_is_valid('9784088820798')` is true and `'9784088820790'` false; a
    check in `000_harness.test.sql` titled "Foreign key without RESTRICT fails
    the run":
    `SELECT is_empty($$ SELECT conname FROM pg_constraint WHERE contype = 'f' AND connamespace = 'public'::regnamespace AND confdeltype <> 'r' $$, ...)`,
    which also covers every later migration; `isbn_normalize` maps
    `'4-08-882079-7'`, `'978-4-08-882079-8'` and
    `'９７８－４－０８－８８２０７９－８'` to `'9784088820798'`, maps
    `'408882072X'` to `'9784088820729'`, and throws `22023` for `'4088820790'`.
  - `tests/tooling/test_db_tasks.py` (marked `docker`; skipped when Docker is
    unavailable), each using temp migration and test directories:
    - `test_load_error_fails` — a migration `SELECT * FROM missing_table;` makes
      `db:test` exit non-zero and print the failing statement. (Scenario: Schema
      load error fails the run.)
    - `test_failing_assertion_fails` — a test file with `ok(false, 'boom')`
      makes it exit non-zero with `boom` in the output. (Scenario: Failing
      assertion fails the run.)
    - `test_container_removed` — after a passing and a failing run,
      `docker ps -a --filter name=manga-db-test` lists nothing. (Scenario:
      Container is removed.)
    - `test_reversed_order_same_result` — the real suite passes with and without
      `--reverse`. (Scenario: Reversed order.)
    - `test_stale_snapshot_fails` — with a temp copy of `manga.sql` edited by
      one line, `db:test` exits non-zero with `manga.sql is stale`. (Scenario:
      Stale snapshot fails the run.)
- [ ] **Step 2: Run** `uv run pytest tests/tooling/test_db_tasks.py -v`.
      Expected: FAIL.
- [ ] **Step 3: Implement `scripts/db/test.sh`.** Start
      `supabase/postgres:17.12.0.006` as a uniquely named container
      (`manga-db-test-<random>`) with a `trap` that removes it on any exit; wait
      with `pg_isready` plus a successful `SELECT 1`; apply each migration with
      `psql -v ON_ERROR_STOP=1`; run each test file with
      `psql -v ON_ERROR_STOP=1` (sorted, or reverse-sorted with `--reverse`);
      then `pg_dump --schema-only --schema=public --no-owner` inside the
      container, prepend the header, and compare with `manga.sql`. The image has
      `psql` and `pg_dump` but no `pg_prove` or Perl (checked 2026-12-05), so
      pgTAP's `finish(true)` is what turns a failed assertion into a non-zero
      exit. `scripts/db/dump.sh` shares the start, apply and dump steps and
      writes `manga.sql`. Header text:
      `-- GENERATED by mise run db:dump from supabase/migrations. Do not edit. (ADR-005)`.
- [ ] **Step 4: Run** `mise run db:dump`, then the pytest file and
      `mise run db:test`. Expected: PASS.
- [ ] **Step 5: Commit** —
      `build: pgTAP harness, migrations layout, generated manga.sql`.

### Task 4: Collection model

**Files:**

- Create: `supabase/migrations/20261206000100_collection_model.sql`,
  `supabase/tests/010_collection_model.test.sql`

**Interfaces:**

- Produces tables 出版社, シリーズ, 結合商標, `体現形_シリーズ`,
  `体現形_シリーズ_review`, `体現形_結合商標`, 著作 (with 連載状況 enum
  `連載中・完結・打ち切り・休載`, default 連載中), 表現形, `edition_run`, 巻,
  体現形, 書影, 個人, 個別資料, plus the deferred tables 個別資料 depends on
  (`doujinshi`, `events`, carried over unchanged except FKs to 個人); enums
  `キャリア種別` (`冊子`, `オンライン資料`), `edition_type`, `item_status`,
  `read_status`, `language`; views 紙単行本, 電子単行本, `run_所持`
  (`表現形_id, edition_type, 既刊, 所持`), `体現形_effective_結合商標`
  (`体現形_id, 結合商標_id`); view `シリーズ_review_queue`; function trigger
  `normalize_体現形_isbn()` (BEFORE INSERT OR UPDATE OF isbn on 体現形, sets
  `isbn := isbn_normalize(isbn)`); `isbn_lookup(isbn text) RETURNS TABLE(...)`
  (normalizes its argument first; for a 13-digit code starting `192` it raises
  SQLSTATE `22023` with DETAIL `price_barcode` and
  HINT 「上段のバーコードをスキャンしてください」, which PostgREST passes to the
  app as JSON; columns: 体現形,
  巻次, 表現形 language, 著作 title, シリーズ, 出版社, 個別資料 ids and
  statuses), view `purchase_list` (want-list 個別資料 with
  ISBN, 巻次, シリーズ, 出版社,
  著作 title, 成年コミック).
- Columns: as in `design.md` (Collection hierarchy table). 体現形.`出版社_id` is
  NOT NULL; 体現形 has no シリーズ or mark column.
  結合商標 `CHECK (num_nonnulls(シリーズ_id, 出版社_id) = 1)`. Triggers
  (ADR-006, design "No nulls for missing relationships"):
  `check_体現形_シリーズ()`, `check_体現形_シリーズ_review()`,
  `check_体現形_結合商標()`, `check_体現形_シリーズ_delete()` (BEFORE DELETE),
  and re-check triggers on UPDATE of `体現形.出版社_id` and
  `シリーズ.出版社_id`; each raises SQLSTATE `23514` with a message naming the
  rule. 巻 composite FK (`表現形_id`, `edition_type`) → `edition_run`. 個別資料
  `CHECK (num_nonnulls(体現形_id, doujinshi_id) = 1)`. Partial unique index on
  表現形 (`著作_id`) WHERE `is_original`.

- [ ] **Step 1: Write the failing tests**, one or more per scenario, titled by
      scenario: A volume cannot exist without an expression; Japanese and
      English editions of one work; Second original expression rejected; Bunko
      run renumbers; Duplicate volume rejected; Decimal interstitial volumes
      (exact order `3, 25, 25.2, 25.10, 26`); Invalid check digit rejected
      (`9784088820790`); Barcode resolves to one product; Lookup by scanned ISBN
      (one row, with 個別資料 statuses); Brand company differs from label's
      publisher (`メディアファクトリー` / `KADOKAWA` unchanged); Label that
      outlived its publisher; Volume without a 出版社 rejected; Volume with
      no シリーズ in the publisher filter; シリーズ of another publisher
      rejected; Unknown シリーズ awaits review; One シリーズ, two marks; Mark of
      another シリーズ rejected; Publisher mark on a volume with no シリーズ;
      Unknown carrier type rejected; Marked product (in 体現形 and both format
      views); Paper and digital releases of one volume; Owned count derived from
      copies (2); Duplicate copies count once; Runs counted separately (10 and
      2); Purchase list query. Review Focus 1: a 体現形 with no シリーズ appears
      in 紙単行本 and `purchase_list`. Review Focus 2: one tankōbon run
      with 体現形 1–3 in 電撃コミックス and 4–8 in 電撃コミックスNEXT gives one
      `run_所持` row with 既刊 8. Also: changing a 体現形's `出版社_id` to a
      publisher other than its シリーズ's throws `23514`. Review Focus 3
      (scenarios ISBN-10 stored as ISBN-13; Typed lookup in any form; Bad
      ISBN-10 check digit rejected; Price barcode scanned by mistake): also
      `'408882072X'` stored reads back `9784088820729`, and updating an ISBN to
      a hyphenated form stores 13 digits. Membership removal stranding a mark
      rejected (`23514`). Review Focus 5: deleting a シリーズ that
      has 体現形 throws `23503`; changing a membership's `シリーズ_id` by UPDATE
      to another KADOKAWA シリーズ succeeds and removes nothing.
- [ ] **Step 2: Run** `mise run db:test`. Expected: FAIL (relations missing).
- [ ] **Step 3: Implement the migration.** Add `COMMENT ON` for 表現形 (ADR-004,
      NCR2018 §0.3.1), シリーズ (NCR2018 §2.10; UI label レーベル), 結合商標
      (商標法 §2), 体現形.出版者/頒布者 (NCR2018 §2.5.3/§2.6.3), and the
      exclusive FK on 個別資料 (ADR-001 §4).
- [ ] **Step 4: Run** `mise run db:dump`, `mise run db:test`, `mise run check`.
      Expected: PASS; kana regex `grep -c u30A0` ≥ 1 in the migration.
- [ ] **Step 5: Commit** — `feat(schema): NCR2018 collection model`.

### Task 5: Classification

**Files:**

- Create: `supabase/migrations/20261206000200_classification.sql`,
  `supabase/tests/020_classification.test.sql`

**Interfaces:**

- Produces enums `vocabulary_role` (`対象利用者`, `著作の形式`,
  `contents_type`), `authority_level` (`standard`, `platform`, `personal`),
  `付与_source` (`owner`, `import`); tables `vocabulary`, 統制語 (with
  `counts_as_content boolean` used only for `contents_type`), 付与
  (`excluded boolean`), `シリーズ_統制語`; views `著作_effective_統制語`
  (`著作_id, 統制語_id, role, origin ('direct'|'inherited'), シリーズ_id`) and
  `巻_effective_統制語` (`巻_id, 統制語_id, role, origin, シリーズ_id`); view
  `purchase_list_terms` (`purchase_list` rows × effective terms, for the filter
  chain). Seed: a `contents_type` vocabulary (authority `personal`, maintainer
  `owner`) with term `unclassified` (`counts_as_content = true`).
- Effective-term rule: (defaults of every シリーズ of the 著作's 体現形 ∪ direct
  inclusions) − direct exclusions; for a 巻, the 著作's effective terms ∪ the
  巻's inclusions − the 巻's exclusions; where owner and import disagree on the
  same 統制語 and target, only the owner's row counts.

- [ ] **Step 1: Write the failing tests** titled by scenario: Missing authority
      level rejected; Owner's vocabulary alongside a standard one; Same label in
      two vocabularies; Duplicate label in one vocabulary rejected; Assignment
      to both a work and a volume rejected; Import without retrieval date
      rejected; Owner and import assign the same term; Label defaults in two
      roles (まんがタイムKRコミックス → 4コマ + 青年, both `inherited` with that
      シリーズ_id); Direct terms add to inherited ones; Excluding an inherited
      term; Volume-level exclusion; Owner overrides an import; Overriding a
      label's audience; Yuri, one publisher (only 一迅社 百合 wanted copies);
      Invalid status rejected (連載状況). Review Focus 2:
      a 著作 with 体現形 under 電撃コミックス (default 青年)
      and 電撃コミックスNEXT (default 4コマ) has both; excluding
      4コマ leaves 青年. Review Focus 5: deleting a 統制語 with a 付与 throws
      `23503`.
- [ ] **Step 2: Run** `mise run db:test`. Expected: FAIL.
- [ ] **Step 3: Implement the migration.** `統制語` carries `role` with a
      composite FK (`vocabulary_id`, `role`) → `vocabulary (id, role)`. 付与
      `CHECK (num_nonnulls(著作_id, 巻_id) = 1)` and
      `CHECK (source = 'owner' OR (出典 IS NOT NULL AND retrieved_on IS NOT NULL))`;
      unique (統制語_id, 著作_id, 巻_id, source) with `NULLS NOT DISTINCT`.
- [ ] **Step 4: Run** `mise run db:dump`, `mise run db:test`, `mise run check`.
      Expected: PASS.
- [ ] **Step 5: Commit** —
      `feat(schema): classification vocabularies with provenance`.

### Task 6: Contents

**Files:**

- Create: `supabase/migrations/20261206000300_contents.sql`,
  `supabase/tests/030_contents.test.sql`

**Interfaces:**

- Consumes: 統制語 role `contents_type` (Task 5).
- Produces table 内容細目 (`巻_id`, `position` unique per 巻
  `DEFERRABLE INITIALLY IMMEDIATE`, `著作_id`, `first_chapter numeric`,
  `last_chapter numeric` (each CHECK `= trunc(…)`), `contents_type_統制語_id`,
  generated constant `contents_type_role vocabulary_role` = `'contents_type'`
  with composite FK → 統制語 (`id`, `role`), `title`, `notes`); the function
  `chapter_range(内容細目) RETURNS int4range` =
  `int4range(first_chapter::int, last_chapter::int, '[]')`, NULL unless a
  chapter range (computed, not stored: ADR-006 §1; `e.chapter_range` reads like
  a column); `BEFORE INSERT` trigger `fill_内容細目()` filling `著作_id` for
  chapter ranges and extras from the
  巻's 著作 and rejecting (`23514`) a unique-content extra without a title;
  table 付録
  (`体現形_id`, `accompanies_体現形_id`, unique pair); views `content_coverage`
  (`著作_id, language, owned_chapters int4multirange, owned_whole_works int[], owned_extras text[]`
  (extra titles); a whole work is filed under the contained 著作 itself, so a
  one-shot owned through a 短編集 shows on the one-shot's row), `content_gaps`
  (`著作_id, language, missing_chapters int4multirange, missing_whole_works int[], missing_extras text[], contents_unknown_巻 int[]`;
  a row per (著作, language) with an entry in that language or an owned 巻 of
  unknown contents) and `contents_unknown` (`巻_id` owned with no entries);
  function
  `duplicate_content(体現形_id int) RETURNS TABLE(内容細目_id int, already_owned boolean)`
  (only other owned 個別資料 count, never copies of the scanned 体現形;
  apparatus reports NULL).
- Gap rule: known = `range_agg` of entries in any 巻 of the 著作, any language;
  missing in language L = known − owned in L. Whole works: known when contained
  in any 巻, any language; missing in L when not owned whole in L. Extras are
  compared within one language: known in L = the distinct (`著作_id`, title) of
  unique-content extras in 巻 of language L; missing in L = known in L − owned
  in L. `contents_unknown_巻` lists the owned no-entry 巻 of that (著作,
  language), marking its gaps as unverified.

- [ ] **Step 1: Write the failing tests** titled by scenario: Entry of more than
      one kind rejected (both, and neither); Decimal range endpoint rejected
      (also as a float8 parameter); Decimal chapter as a named extra; Chapter
      published in parts; Inverted range rejected; Anthology contents (twelve
      whole-work entries, each contribution queryable for its anthology 巻);
      One-shot reprinted as a bonus (both entries same
      著作); Apparatus does not count toward completeness; Omnibus covers
      singles (1–27 vs 1–9, 10–18, 19–27: no gap); Edition-only extra is a gap;
      Edition-only decimal chapter is a gap; Extras compared within their
      language (ja `おまけ漫画`, en `Bonus comic`, owner owns en: gap for ja
      only); Languages are separate (ja 1–50, en 51–100: both incomplete);
      One-shot owned through a collection; Scanning a 完全版 (37–45 already
      owned); Volume with no contents (listed in `contents_unknown`, counted in
      `run_所持`); Shop bonus wanted separately (付録 with its own `want`
      個別資料). Also: ranges 1–9 and 10–18 merge to 1–18 with no gap; a
      unique-content extra without a title is rejected; two extras with the
      same 著作 and title in different editions count once.
- [ ] **Step 2: Run** `mise run db:test`. Expected: FAIL.
- [ ] **Step 3: Implement the migration.** The kind CHECK:
      `(first_chapter IS NOT NULL AND last_chapter IS NOT NULL AND contents_type_統制語_id IS NULL AND first_chapter <= last_chapter) OR (first_chapter IS NULL AND last_chapter IS NULL AND contents_type_統制語_id IS NULL AND 著作_id IS NOT NULL) OR (first_chapter IS NULL AND last_chapter IS NULL AND contents_type_統制語_id IS NOT NULL)`.
      Note the trigger runs before the CHECK, so a chapter range without
      `著作_id` is valid. 付録 bonuses use edition type `chapbook` in their own
      run.
- [ ] **Step 4: Run** `mise run db:dump`, `mise run db:test`, `mise run check`.
      Expected: PASS.
- [ ] **Step 5: Commit** — `feat(schema): 内容細目 contents and coverage`.

### Task 6b: Natural keys and the BCNF check

Added 2026-12-05 at the owner's request (ADR-006 revised: BCNF target, 3NF
fallback; a natural key behind every surrogate key). Runs before Task 7, so
Tasks 7–10 are written against the check.

**Files:**

- Create: `supabase/migrations/20261206000350_natural_keys.sql`,
  `tests/tooling/test_keys.py` (docker)
- Modify: `supabase/tests/000_harness.test.sql`, `docs/domain/glossary.md` (row
  for 典拠形アクセス・ポイント, NCR2018 §44.0.6 / 付録D, status `unverified`),
  `manga.sql` (dump)

**Interfaces:**

- Produces: a harness check that every table in `public` whose single-column
  primary key is an identity or serial `id` has a natural key (non-partial
  UNIQUE on NOT NULL columns other than `id`, or `UNIQUE NULLS NOT DISTINCT`
  over an exactly-one pair), unless listed in an exemption list in the test file
  (`table — reason`, one line each, printed with `diag()`); a harness check that
  parses `FD: a, b -> c` lines in each table's `COMMENT ON TABLE` and fails when
  the determinant contains no UNIQUE or PK column set; `3NF:` lines are allowed
  and printed.
- Natural keys to add (owner-approved 2026-12-05):
  - 著作, 表現形, 個人: column `典拠形アクセス・ポイント text NOT NULL UNIQUE`
    (NCR2018 authorized access point; 表現形's is the 著作's access point plus
    language and a qualifier). Existing tests' fixtures supply values.
  - 個別資料: `copy_number integer NOT NULL`, UNIQUE NULLS NOT DISTINCT
    (`体現形_id`, `doujinshi_id`, `copy_number`); a BEFORE INSERT trigger
    assigns the next number when none is given.
  - 出版社: UNIQUE (`name`).
  - 体現形: UNIQUE NULLS NOT DISTINCT (`巻_id`, `キャリア種別`, `出版社_id`,
    `isbn`) — at most one ISBN-less 体現形 per volume, carrier and publisher.
  - 結合商標: UNIQUE NULLS NOT DISTINCT (`シリーズ_id`, `出版社_id`,
    `display_order`).
  - 書影, 付与, doujinshi, and any other surrogate-keyed table the check finds:
    the implementer proposes a key from existing columns or an exemption with a
    reason; exemptions are listed in the report for owner approval.
- `FD:` declarations for every table from Tasks 4–6 that has a non-key
  functional dependency; `3NF:` lines for the cross-table rules Task 4's
  triggers enforce (for example
  `3NF: 体現形_シリーズ.シリーズ_id -> シリーズ.出版社_id = 体現形.出版社_id`).

- [ ] **Step 1: Write the failing tests:** in `000_harness.test.sql`, the two
      catalog checks (they fail on today's schema, listing the tables); in
      `tests/tooling/test_keys.py`, the three spec scenarios with temp
      migrations: Surrogate key without a natural key fails the run; Declared
      dependency on a non-key fails the run; Exempt table passes with its
      reason.
- [ ] **Step 2: Run** `mise run db:test` and the pytest file. Expected: FAIL.
- [ ] **Step 3: Implement** the migration (ALTER TABLE … ADD COLUMN / ADD
      CONSTRAINT / COMMENT ON TABLE; earlier migrations are not edited) and
      update earlier tests' fixtures to supply the new NOT NULL columns.
- [ ] **Step 4: Run** `mise run db:dump`, `mise run db:test`, `--reverse`,
      `mise run check`, `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** — `feat(schema): natural keys and the BCNF check`.

### Task 6c: CI workflow

Added 2026-12-05 at the owner's request: the natural-key check (Task 6b) becomes
a CI gate on migrations, required on `main` for administrators too.

**Files:**

- Create: `.github/workflows/ci.yml`
- Modify: `tests/tooling/test_repo_tasks.py` (or a new
  `tests/tooling/test_ci.py`)

**Interfaces:**

- Produces: one workflow, `ci`, with one job, `test` (its check name is what
  `main`'s branch protection will require), triggered on `pull_request` and on
  `push` to `main`, running on `ubuntu-latest`: checkout, mise (pinned
  `jdx/mise-action`, tools from `mise.toml`), uv, then `mise run check`,
  `uv run pytest -q`, and `mise run db:test` (Docker is available on the
  runner). Third-party actions pinned to a full commit SHA with the version in a
  comment. `permissions: contents: read`. A `concurrency` group cancels
  superseded runs on the same ref.
- Branch protection is not set by this task: the controller sets it with
  `gh api` after the first green run, with the owner's approval of the push.

- [ ] **Step 1: Write the failing test:** a pytest that parses
      `.github/workflows/ci.yml` and asserts the triggers, the job name `test`,
      the three commands, SHA-pinned `uses:` lines and read-only permissions.
- [ ] **Step 2: Run** `uv run pytest -q`. Expected: FAIL (no workflow).
- [ ] **Step 3: Write** the workflow. Validate it with `actionlint` if it is
      available through mise (pin it in `mise.toml` if added).
- [ ] **Step 4: Run** `uv run pytest -q` and `mise run check`. Expected: PASS.
      Scenario mapping: "Migration without a natural key fails CI" is covered by
      Task 6b's `test_surrogate_key_without_a_natural_key_fails_the_run` (the
      command CI runs) plus the workflow test; "Clean pull request passes CI" by
      the first green run, recorded in `follow-ups.md` (CI).
- [ ] **Step 5: Commit** — `ci: run check and db:test on GitHub Actions`.

### Task 7: Credits

**Files:**

- Create: `supabase/migrations/20261206000400_credits.sql`,
  `supabase/tests/040_credits.test.sql`

**Interfaces:**

- Consumes: 内容細目 (Task 6).
- Produces enum `関連_level` (`著作`, `表現形`, `体現形`); table 関連指示子
  (PK `name, level`; `source text NOT NULL`; `jpo_onix_code text`), seeded:
  著者, 美術制作者, 編纂者 at 著作; 訳者, 編者, 挿絵者, レタラー at 表現形;
  装丁者 at 体現形; `unknown` at each level, all with source `NCR2018 付録C.2`
  except `unknown` (`owner`); table 関連 (`個人_id`, `関連指示子 text`,
  `著作_id`, `表現形_id`, `体現形_id`, generated `level`, `credited_name`,
  `notes`); views `巻_関連`
  (`巻_id, 個人_id, 関連指示子, credited_name, came_from ('著作'|'内容細目'|'表現形'|'体現形'), 著作_id`),
  `個人_works` (`個人_id, 著作_id, 巻_id, via ('direct'|'内容細目')`),
  `unknown_関連` (review queue).

- [ ] **Step 1: Write the failing tests** titled by scenario: Translator on a
      work rejected; Solo mangaka; Many roles, one person; Duplicate credit
      rejected; No direct volume credit (no 巻 target column exists:
      `hasnt_column('関連', '巻_id')`); Pen name in an anthology; Anthology
      volume credits (編者 plus twelve 美術制作者, each attributed to its
      contribution 著作); Contributor's anthology appearances (one contribution,
      two anthology 巻, no other contributions); Review queue.
- [ ] **Step 2: Run** `mise run db:test`. Expected: FAIL.
- [ ] **Step 3: Implement the migration.** `level` generated as
      `CASE WHEN 著作_id IS NOT NULL THEN '著作' WHEN 表現形_id IS NOT NULL THEN '表現形' ELSE '体現形' END`,
      composite FK (`関連指示子`, `level`) → 関連指示子;
      `CHECK (num_nonnulls(著作_id, 表現形_id, 体現形_id) = 1)`; three partial
      unique indexes (`個人_id`, `関連指示子`, target). Drop nothing yet.
- [ ] **Step 4: Run** `mise run db:dump`, `mise run db:test`, `mise run check`.
      Expected: PASS.
- [ ] **Step 5: Commit** — `feat(schema): 関連 credits with NCR2018 関連指示子`.

### Task 8: Store layout

**Files:**

- Create: `supabase/migrations/20261206000500_store_layout.sql`,
  `supabase/tests/050_store_layout.test.sql`

**Interfaces:**

- Produces table 小売店 (renamed `stores`, columns as today), `小売店_section`
  (`小売店_id`, `floor_label`, `name`, `display_order`; unique (`小売店_id`,
  `floor_label`, `name`) as the spec says), `section_統制語`,
  `section_シリーズ`; view `section_purchase_list` (`section_id` ×
  `purchase_list` rows matched by effective 統制語 or 体現形 シリーズ).

- [ ] **Step 1: Write the failing tests** titled by scenario: Duplicate section
      rejected; Wanted volumes on a floor; Move a genre between floors. Review
      Focus 1: a wanted 体現形 with no シリーズ but an effective 百合 term
      matches the 百合 section.
- [ ] **Step 2–5:** run (FAIL), implement, run `db:dump`/`db:test`/`check`
      (PASS), commit `feat(schema): store layout as data`.

### Task 9: Discovery bookkeeping

**Files:**

- Create: `supabase/migrations/20261206000600_discovery.sql`,
  `supabase/tests/060_discovery.test.sql`

**Interfaces:**

- Produces `discovery_source` (unique `表現形_id, kind, locator`),
  `seen_identifier` (unique `source_kind, identifier`), view
  `due_discovery_source` (enabled sources whose 著作 is not 完結 or 打ち切り);
  role `discovery_worker` (NOLOGIN in the migration; the deployment change gives
  it a login); `ALTER TABLE 個別資料 ENABLE ROW LEVEL SECURITY`; policy
  `discovery_inserts_pending`
  `FOR INSERT TO discovery_worker WITH CHECK (status = 'pending')`; grants to
  `discovery_worker`: SELECT on catalogue tables, INSERT on 巻, 体現形,
  `体現形_シリーズ`, `体現形_シリーズ_review`, 個別資料, `seen_identifier`,
  UPDATE (`last_checked_at`) on `discovery_source`. No other role gains access.
- Also (ADR-007, owner principle 2026-12-05):
  `ALTER ROLE … SET default_transaction_isolation = 'serializable'` for
  `postgres`, `authenticator`, `authenticated`, `discovery_worker`. (Task 4
  review ruling) the cross-table assert and check functions from Task 4 become
  `SECURITY DEFINER` with `SET search_path = public, pg_temp`, and the assert
  raises 23514 (fail closed) when the 体現形 row it locks is not found, so RLS
  can neither block nor silently skip a rule check.

- [ ] **Step 1: Write the failing tests** titled by scenario: Same locator twice
      rejected; Re-seeing an identifier; Discovery cannot want on the owner's
      behalf (`SET LOCAL ROLE discovery_worker`, insert `want` throws `42501`,
      insert `pending` succeeds); Completed work skipped. Also: as
      `discovery_worker`, `UPDATE 個別資料 SET status = 'want'` throws `42501`;
      Writing roles default to serializable (pgTAP over `pg_db_role_setting`);
      the Task 4 assert functions are SECURITY DEFINER and, as
      `discovery_worker`, inserting a 体現形 under a シリーズ of
      another 出版社 still throws 23514. Conflicting concurrent writes: extend
      `tests/tooling/test_concurrency.py` with the same race run at each role's
      default (serializable), asserting one session fails with 40001 or 23514
      and the final state is valid.
- [ ] **Step 2–5:** run (FAIL), implement, run (PASS), commit
      `feat(schema): discovery bookkeeping and discovery_worker role`.

### Task 10: Deferred domains, dropped tables, documentation

**Files:**

- Create: `supabase/migrations/20261206000700_deferred_domains.sql`,
  `supabase/tests/090_deferred_domains.test.sql`
- Modify: `CLAUDE.md` (結合商標 in Storage, not `bytea`; migrations layout; SQL
  conventions section points to ADR-005),
  `docs/adrs/adr-001-manga-database-schema.md` (§1, §2, §3, §6, §7, §9, §12, §14
  as the proposal lists, plus 結合商標 in Storage), `mise.toml` (add sqlfluff to
  `check` for `supabase/migrations/`), `.sqlfluff` if needed for kanji
  identifiers.

**Interfaces:**

- Produces the remaining tables from the old `manga.sql` with names unchanged
  and FKs re-pointed: `series_titles` → 著作, `volume_titles` → 巻,
  `physical_release_details`/`digital_release_details` → 体現形,
  `physical_item_details`/`digital_item_details` → 個別資料, `stories`,
  `story_titles`, `story_creator` (→ 個人), `series_scanlations`,
  `magazine_details`, `doujinshi_covers`, `doujinshi_creator`, `devices`,
  `shipping_methods`, `trim_sizes`, 購入 (renamed `purchases`), `purchase_item`,
  `publisher_relationships` (→ 出版社). Not carried over: `volume_creator`,
  `volume_story`, `series_publisher`, `roles`.

- [ ] **Step 1: Write the failing tests:** `has_table` for each carried-over
      table; `hasnt_table` for each dropped one; `fk_ok` for each re-pointed FK.
      The harness's RESTRICT check (Task 3) covers the carried-over foreign keys
      without new tests.
- [ ] **Step 2–3:** run (FAIL), implement.
- [ ] **Step 4:** `mise run db:dump`, `mise run db:test`, `mise run check` (now
      including sqlfluff). Expected: PASS.
- [ ] **Step 5: Commit** —
      `feat(schema): carry deferred domains onto the new model; docs`.

### Task 11: Existing migration scripts

**Files:**

- Modify: `scripts/migrate-publishers.py`, `scripts/migrate-stores.py`
- Create: `tests/test_migrate_scripts.py`

**Interfaces:**

- Consumes: 出版社 and 小売店 columns from Tasks 4 and 8.

- [ ] **Step 1: Write failing tests** for each script's pure transform function
      (Airtable record dict → row dict), asserting the new table and column
      names and that no `.env` access happens at import time.
- [ ] **Step 2–5:** run (FAIL), update the scripts' SQL and transforms, run
      (PASS) plus `mise run check`, commit
      `fix(scripts): target 出版社 and 小売店`.

---

## Scenario → test mapping

Every `#### Scenario:` maps to a test whose description starts with its title,
or, for Python tests, a `# Scenario: <title>` comment in the test:

| Capability                        | File                                                                                                                                                  | Task    |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------- |
| tooling/repo-tasks (7)            | `tests/tooling/test_repo_tasks.py`, `tests/tooling/test_ci.py` (`# Scenario:` comments), first green run                                              | 1, 6c   |
| tooling/schema-tests (11)         | `tests/tooling/test_db_tasks.py`, `supabase/tests/000_harness.test.sql`, `tests/tooling/test_concurrency.py`, `supabase/tests/060_discovery.test.sql` | 3, 4, 9 |
| catalog/collection-model (30)     | `supabase/tests/010_collection_model.test.sql`, `supabase/tests/095_read_surfaces.test.sql`                                                           | 4       |
| catalog/classification (15)       | `supabase/tests/020_classification.test.sql`                                                                                                          | 5       |
| catalog/contents (17)             | `supabase/tests/030_contents.test.sql`                                                                                                                | 6       |
| catalog/credits (9)               | `supabase/tests/040_credits.test.sql`                                                                                                                 | 7       |
| catalog/store-layout (3)          | `supabase/tests/050_store_layout.test.sql`, `supabase/tests/095_read_surfaces.test.sql`                                                               | 8       |
| catalog/discovery-bookkeeping (4) | `supabase/tests/060_discovery.test.sql`                                                                                                               | 9       |

At verify, a script greps every scenario title from the spec deltas and confirms
each appears in a test description.
