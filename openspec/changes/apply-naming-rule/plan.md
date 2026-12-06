# apply-naming-rule Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every schema identifier one language with a sourced glossary row
for each Japanese word (ADR-008), enforce it with a check, and rename the schema
in one migration.

**Architecture:** A Python checker reads the live catalog after the migrations
load (`scripts/db/test.sh`) and the glossary, and fails on mixed or unsourced
names. One rename migration brings the schema into line; pgTAP tests pin the
spec scenarios and the renamed objects; `manga.sql` is regenerated. The glossary
gains a `Kind` column.

**Tech Stack:** PostgreSQL 17 (`supabase/postgres:17.12.0.006`), pgTAP, Python
3.14 (uv, pytest), sqlfluff via `scripts/sqlfluff_ja.py`, mise tasks, jj.

**Spec:** `openspec/changes/apply-naming-rule/proposal.md`, the deltas under
`specs/{tooling/schema-tests,catalog/classification,catalog/discovery-bookkeeping,catalog/collection-model}/spec.md`,
`design.md` (Gates 1–2 approved), and
`docs/adrs/adr-008-naming-authority-and-language.md`. Term citations:
`/private/tmp/claude-501/s/112933945359/scratchpad/anr-term-research.md`.

## Global Constraints

- New migration: `supabase/migrations/20261206001100_apply_naming_rule.sql`.
  Never edit an existing migration.
- **Names:** exactly the design's §Names table and `edition_type` mapping, plus
  the four additions below. Constraint, index, sequence and trigger names that
  contain a renamed table or column name are renamed by substituting the new
  name (e.g. `小売店_section_pkey` → `小売店_売場_pkey`,
  `内容細目_contents_type_統制語_id_contents_type_role_fkey` →
  `内容細目_種別_統制語_id_contents_type_role_fkey`). A trigger named after a
  function takes the function's new name.
- **Additions found while planning** (output columns the inventory missed; for
  owner confirmation at Gate 3):
  - `著作_title` (in `体現形_summary`, the views built on it, and
    `isbn_lookup`'s result) → `著作の優先タイトル` (NCR2018 §4.1, standard).
  - `content_gaps.contents_unknown_巻` → `内容細目_不明_巻`.
  - `isbn_lookup` result `個別資料_ids` → `個別資料_id` (an `integer[]`; the
    `_id` affix is exempt), `個別資料_statuses` → `item_statuses` (all English,
    like its source column `個別資料.status` and type `item_status`).
  - Not renamed: `credited_著作_id`, a column alias inside a CTE in
    `個人_works`; it is not a catalog identifier, so the check does not see it.
- **Stay English** (comply already): `section_purchase_list` and its columns,
  `edition_run`, `edition_type` (type name), `付与.source`, `関連.level`,
  `vocabulary_role`, `contents_type_role`, `counts_as_content`, `queued_at`,
  `origin`, `via` values, the 関連指示子 row `unknown`.
- **連載状況:** type and `著作` column `serialization_status` → `連載状況`;
  values `ongoing`, `completed`, `cancelled`, `hiatus` → `連載中`, `完結`,
  `打ち切り`, `休載` (same order); default `連載中`. Drop
  `serialization_status_label` and its trigger.
- **Views 紙単行本 and 電子単行本:** keep their names; add
  `巻.edition_type = '単行本'` to the existing carrier filter. New views
  `体現形_冊子` and `体現形_オンライン資料`: same columns as 紙単行本, carrier
  filter only.
- Function bodies are text: every function whose body names a renamed object,
  column or enum value is recreated (`CREATE OR REPLACE`; `DROP` + `CREATE` for
  `isbn_lookup`, whose result columns change). Views and constraints follow
  renames by OID and need no recreation, except output column names
  (`ALTER VIEW … RENAME COLUMN`).
- `COMMENT ON` text that names an old identifier is re-issued, including `FD:`
  lines (the harness parses them against columns).
- Every FK stays `ON DELETE RESTRICT`. No new key or FD exemptions; existing
  exemptions move to the new table names.
- Glossary rows added here are `unverified`; the owner verifies them before
  merge. The check accepts `unverified`.
- The katakana CHECK regex in CLAUDE.md and `manga.sql` is untouched:
  `grep -c u30A0` stays 1 in each.
- Markdown: `npx prettier --write` on every Markdown file touched.
- VCS: jj only (`jj describe -m …`, `jj new`). Never push.

## Review Focus

1. **A function body still naming an old identifier** loads fine and fails only
   when it runs. → Task 4: a pgTAP test that no `pg_proc.prosrc` in `public`
   contains any old name or old enum literal.
2. **A view output column keeps its old name** after its source column is
   renamed (`体現形_summary.著作_title`, `edition_run_holdings.所持`). → The
   naming check (Task 3) fails on any left; Task 4 `has_column` tests.
3. **Rows that exist when the migration runs keep their meaning:** a `completed`
   著作 is 完結, a `tankoubon` 巻 is 単行本, a doujinshi copy keeps its
   同人誌_id, a section keeps its series. → Task 4 upgrade pytest.
4. **The check misses a whole kind of identifier** (enum values, view columns,
   function result columns, domains). → Task 3 unit tests per kind, and Task 3
   Step 6, where the RED run must list the design inventory.
5. **Test order:** the suite passes under `mise run db:test -- --reverse`. →
   Task 4 Step 8.

---

### Task 1: Accept ・ in rename targets (#32)

**Files:**

- Modify: `scripts/sqlfluff_ja.py`
- Test: `tests/tooling/test_repo_tasks.py`

**Interfaces:**

- Produces: `mise run check:sql` parses unquoted ・ names after
  `RENAME CONSTRAINT … TO`, `ALTER INDEX … RENAME TO` and
  `ALTER TRIGGER … RENAME TO`.

- [ ] **Step 1: Write the failing test**
      `test_sql_lint_accepts_middle_dot_rename_targets` in the style of the
      existing `check:sql` tests (`test_repo_tasks.py:61–82`): one file with
  ```sql
  ALTER TABLE 付属・付加 RENAME CONSTRAINT 付録_pkey TO 付属・付加_pkey;
  ALTER INDEX 付録_idx RENAME TO 付属・付加_idx;
  ALTER TRIGGER set_付録_modified_at ON 付属・付加 RENAME TO set_付属・付加_modified_at;
  ```
  Assert exit 0 and no `PRS` in the output.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/tooling/test_repo_tasks.py -k middle_dot -v`.
      Expected: FAIL, `PRS` in output.
- [ ] **Step 3:** Widen the segment sqlfluff uses for those targets to `NAME` in
      `sqlfluff_ja.py` and add the case to its docstring list.
- [ ] **Step 4: Run** the same test, then
      `uv run --locked pytest tests/tooling/test_repo_tasks.py` and
      `mise run check:sql`. Expected: all pass.
- [ ] **Step 5: Commit** —
      `jj describe -m "fix(lint): accept ・ in rename targets (fixes #32)"`,
      `jj new`.

### Task 2: Glossary `Kind` column and rows

**Files:**

- Modify: `docs/domain/glossary.md`, `scripts/glossary-anki.py`
- Test: `tests/test_glossary_anki.py`

**Interfaces:**

- Produces:
  `COLUMNS = ("用語", "読み", "Gloss", "Definition", "Source", "Kind", "Schema", "Status")`;
  `Entry` gains `kind: str`; notes are tagged `kind::standard` or `kind::usage`.
  Every row has Kind `standard` or `usage` (or empty only where Source is
  `none`).

- [ ] **Step 1: Write the failing tests** in `test_glossary_anki.py`: `SAMPLE`
      gains the Kind column; `test_parse_reads_kind` asserts
      `entries[0].kind == "standard"`; `test_note_tagged_with_kind` asserts the
      tag `kind::standard` on the built note.
- [ ] **Step 2: Run** `uv run --locked pytest tests/test_glossary_anki.py -v`.
      Expected: the two new tests FAIL.
- [ ] **Step 3:** Add `Kind` to `COLUMNS`, `Entry`, the row unpacking and the
      tags.
- [ ] **Step 4:** In `glossary.md`: describe the Kind column in the Columns list
      (`standard` = NCR2018, DC-NDL, NDLSH, ISBN 手引き, JPRO, JPO-ONIX; `usage`
      = a general dictionary or publisher, bookstore or trade usage, ADR-008
      §3); insert the column in every table and fill it for every row; add
      source keys 精選版 (精選版 日本国語大辞典, kotobank), 大辞泉
      (デジタル大辞泉, kotobank), NDLSH, Wikipedia (ja) and the Comiket
      explainer; change "must have `verified` status" in the preamble to
      ADR-008's wording (a sourced row; owner verification before merge).
- [ ] **Step 5:** Add one row per new word in the design's §Names table, the
      four additions in Global Constraints (著作の優先タイトル; 不明 is already
      in the table) and 紙単行本 and 電子単行本, copying citations and quoted
      passages from the research report; Status `unverified`; Schema = the
      identifier it names. Add sources to 既刊, 対象利用者, 著作の形式,
      成年コミック, 新装版 and the 連載状況 rows; set the 書籍JANコード
      Schema cell to `体現形.書籍JANコード`; set 連載状況 and its values' Schema
      to the type and values.
- [ ] **Step 6: Run** `uv run --locked pytest tests/test_glossary_anki.py`,
      `npx prettier --write docs/domain/glossary.md`, `mise run check`,
      `mise run anki`. Expected: pass; the note count equals the row count.
- [ ] **Step 7: Commit** —
      `jj describe -m "docs(domain): glossary Kind column; rows for apply-naming-rule"`,
      `jj new`.

### Task 3: The naming check

**Files:**

- Create: `scripts/db/naming_check.py`
- Modify: `scripts/db/test.sh`
- Test: `tests/tooling/test_naming_check.py` (unit),
  `tests/tooling/test_db_tasks.py` (wiring)

**Interfaces:**

- Consumes: `parse_glossary` and `Entry.source` from Task 2 (load
  `scripts/glossary-anki.py` with `importlib`, as the tests do).
- Produces:
  - `words(name: str) -> list[str]`: split on `_`, space and `-`; drop `id`,
    `fk`, `ISBN`, `JAN` and empty parts.
  - `problems(identifiers: list[tuple[str, str]], sourced: set[str]) -> list[str]`:
    input `(kind, name)` pairs; output lines
    `naming: <kind> <name>: mixes English and Japanese` or
    `naming: <kind> <name>: no glossary row for <word>`. A word containing any
    kana or kanji is Japanese, and must be in `sourced` whole (so
    `書籍JANコード` and `優先名称の読み` match their rows).
  - `sourced_terms(glossary_text: str) -> set[str]`: 用語 of rows whose Source
    is not empty, `none` or starting with `unsourced`.
  - CLI: `naming_check.py --glossary FILE`, reading `kind<TAB>name` lines on
    stdin; exit 1 and print the lines when any problem exists.
  - `test.sh --glossary FILE`; defaults to `docs/domain/glossary.md` when
    `--migrations` is left at its default (like `--snapshot`). It pipes this
    catalog query, run with `psql_in -tA -F $'\t'`, to the checker: tables,
    views and materialized views (`pg_class` relkind `r`,`v`,`m` in `public`);
    their columns (`pg_attribute`, `attnum > 0`, not dropped); functions
    (`pg_proc`, excluding extension members), and their `OUT`/`TABLE` argument
    names; types and domains (`pg_type` typtype `e`,`d`, plus composite types
    not backing a table); enum values (`pg_enum`). Constraints, indexes,
    triggers and sequences are not listed.

- [ ] **Step 1: Write the failing unit tests**, one per delta scenario, each
      with a `# Scenario: <title>` comment:
  - `test_mixed_name_fails`:
    `problems([("table", "section_シリーズ")], {"シリーズ"})` ==
    `["naming: table section_シリーズ: mixes English and Japanese"]`.
  - `test_unsourced_japanese_word_fails`:
    `problems([("column", "体現形.所持")], {"体現形"})` reports
    `no glossary row for 所持`. (Columns are passed as `table.column`; split
    `words` on the column part only.)
  - `test_conventional_names_pass`: `words("巻_表現形_id")` ==
    `["巻", "表現形"]`; `problems` over `体現形`, `体現形.isbn`, `巻.表現形_id`
    with all words sourced == `[]`. (The constraint and trigger names in the
    scenario are not catalogued, which the wiring test pins.)
  - `test_controlled_vocabulary_code_passes`:
    `problems([("column", "体現形.書籍JANコード")], {"体現形", "書籍JANコード"})`
    == `[]`.
  - Kinds: `test_enum_value_checked` (`("enum value", "edition_type.tankoubon")`
    passes; `("enum value", "連載状況.完結")` with 完結 unsourced fails);
    `test_english_only_passes` (`2-in-1`, `in cart`, `item_statuses`);
    `test_sourced_terms_skips_none_and_unsourced`.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/tooling/test_naming_check.py -v`. Expected:
      FAIL (module missing).
- [ ] **Step 3: Implement** the functions and CLI in `naming_check.py`.
- [ ] **Step 4: Run** the unit tests. Expected: PASS.
- [ ] **Step 5: Wiring test** `test_naming_check_fails_on_mixed_table` in
      `test_db_tasks.py`: a fixture migration creating
      `section_シリーズ (id     integer PRIMARY KEY)` with a constraint
      `section_シリーズ_pkey`, a fixture glossary with a シリーズ row, run with
      `--glossary`; assert non-zero exit, `section_シリーズ` in the output once
      (as a table, not as the constraint). Run it (FAIL), add the `test.sh`
      wiring, run it (PASS).
- [ ] **Step 6: RED on the real schema:** `mise run db:test` and save the
      `naming:` lines to the scratchpad. Expected: FAIL, listing the design
      inventory plus the four additions. Any other line is a finding: if it is a
      word with a standard or dictionary source, add its row (Task 2's format)
      and ledger it; otherwise stop and ask the owner.
- [ ] **Step 7: Commit** —
      `jj describe -m "feat(db): naming check for ADR-008 (fails until the rename)"`,
      `jj new`. (db:test is red until Task 4; ledger it.)

### Task 4: The rename migration

**Files:**

- Create: `supabase/migrations/20261206001100_apply_naming_rule.sql`,
  `supabase/tests/110_apply_naming_rule.test.sql`
- Modify:
  `supabase/tests/{000,010,020,030,035,040,050,060,090,095,100}_*.test.sql`,
  `tests/tooling/test_concurrency.py`, `tests/tooling/test_repo_tasks.py`,
  `scripts/migrate-publishers.py`, `tests/test_migrate_scripts.py`
- Modify (generated): `manga.sql`
- Test: `tests/tooling/test_db_tasks.py`
  (`test_naming_migration_preserves_rows`)

**Interfaces:**

- Consumes: Task 1 (unquoted ・ targets lint), Task 2 rows, Task 3 check.
- Produces: the renamed schema; `migrate-publishers.py` writes
  `関連先_出版社_id`.

- [ ] **Step 1: Write the failing pgTAP file** `110_apply_naming_rule.test.sql`
      (header as `100_…`; `-- Scenario: <title>` before each scenario test):
  - "Invalid status rejected": a 著作 with `連載状況 = 'completed'` raises
    22P02.
  - "New work defaults to ongoing": a new 著作 has `連載中`.
  - "Completed work skipped", "Cancelled work skipped": 完結 and 打ち切り 著作
    are absent from `due_discovery_source` (fixtures as in `060_discovery`).
  - "Paper and digital releases of one volume": a 単行本 巻 with a 冊子 and an
    オンライン資料 体現形; 紙単行本 and 体現形_冊子 return only the first,
    電子単行本 and 体現形_オンライン資料 only the second.
  - "Other edition types only in the carrier views": オンライン資料 体現形 of a
    雑誌 巻 and a 文庫版 巻 are in 体現形_オンライン資料, not in 電子単行本.
  - "Owned count derived from copies", "Duplicate copies count once", "Runs
    counted separately": as in `010_collection_model`, against
    `edition_run_holdings.所蔵`.
  - Old names gone (`hasnt_table`, `hasnt_view`, `hasnt_function`, `hasnt_type`,
    `hasnt_column`) for every row of the design table, and
    `hasnt_table('serialization_status_label')`.
  - New names present, including `enum_has_labels` for `連載状況`,
    `edition_type` (`雑誌, …, 2-in-1` in the existing order), `付与_出所`
    (`所有者, 取込`) and `vocabulary_role`; `has_column` for every renamed view
    output column; `has_trigger` for each renamed trigger.
  - Review Focus 1: no `prosrc` of a `public` function contains any of the old
    names or the old enum literals `'tankoubon'`, `'owner'`, `'import'`,
    `'contents_type'`, `'completed'`, `'cancelled'`.
- [ ] **Step 2: Run** `mise run db:test`. Expected: 110 FAILS (old schema).
- [ ] **Step 3: Write the migration** in the design's section order: 連載状況;
      tables and columns with their constraints, indexes, sequences and
      triggers; types and enum values; views (`RENAME`, `RENAME COLUMN`,
      `CREATE OR REPLACE` for 紙単行本 and 電子単行本, `CREATE` for the two
      carrier views with comments); functions and triggers; comments. Find
      bodies to recreate with
      `SELECT proname FROM pg_proc WHERE pronamespace = 'public'::regnamespace AND prosrc ~ '<old names>'`.
      Leave `RENAME … TO` targets unquoted.
- [ ] **Step 4:** Move the existing tests, the concurrency and repo-task
      fixtures, the harness exemption lists, and `migrate-publishers.py` with
      its test to the new names and values. `100_source_glossary_identifiers`
      keeps only assertions still true (drop its label-table assertions; its
      `serialization_status` assertions become `連載状況`).
- [ ] **Step 5: Upgrade test** `test_naming_migration_preserves_rows`, modelled
      on `test_rename_migration_preserves_rows`: apply every migration before
      `20261206001100`, insert rows with old names (a `completed` 著作, a
      `tankoubon` 巻, a doujinshi with a 個別資料 copy, a `小売店_section` with
      a `section_シリーズ` row, a 付与 with `source = 'import'`), apply the
      migration, and assert 完結, 単行本, the copy's `同人誌_id`, the
      `売場_シリーズ` row and `取込`. Run it: PASS.
- [ ] **Step 6: Run** `mise run db:dump`, then `mise run db:test`. Expected:
      every test file passes, no `naming:` lines, snapshot current.
- [ ] **Step 7: Run** `uv run --locked pytest`, `mise run check`,
      `grep -c u30A0 manga.sql CLAUDE.md`. Expected: pass; 1 and 1.
- [ ] **Step 8: Run** `mise run db:test -- --reverse`. Expected: pass.
- [ ] **Step 9: Commit** —
      `jj describe -m "feat(db): apply the ADR-008 naming rule to the schema"`,
      `jj new`.

### Task 5: Documentation

**Files:**

- Modify: `CLAUDE.md`, `docs/adrs/adr-001-manga-database-schema.md`,
  `docs/domain/bibliographic-data.md` (only where it names a renamed
  identifier), `openspec/changes/apply-naming-rule/proposal.md` (Impact: the
  loader is touched after all)

- [ ] **Step 1:** CLAUDE.md SQL conventions: replace the "Japanese identifiers"
      bullet's ADR-004 rule with ADR-008's in two lines (standard → trade
      standard → attested usage → English; one language per name, enforced by
      `db:test`); update "Last verified". Schema principles: doujinshi → 同人誌.
- [ ] **Step 2:** ADR-001 §4: an amendment line (doujinshi → 同人誌,
      `apply-naming-rule`, 2026-12-06), keeping the original text.
- [ ] **Step 3: Run** `npx prettier --write` on the changed files,
      `mise run check`, `grep -c u30A0 CLAUDE.md`. Expected: pass; 1.
- [ ] **Step 4: Commit** —
      `jj describe -m "docs: CLAUDE.md and ADR-001 follow ADR-008"`, `jj new`.
- [ ] **Step 5:** Write the owner's glossary review list (every `unverified` row
      this change added, with its quote and source) to the scratchpad and give
      its full path in the final report.
