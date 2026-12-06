# source-glossary-identifiers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rename 付録, 個人.名前/名前カナ and 連載状況 to sourced or English
identifiers in one rename migration, with a label table for the serialization
status.

**Architecture:** A new migration renames objects in place (enum values, type,
columns, table, constraints, index, trigger, a view's output column) and adds
`serialization_status_label`. pgTAP tests are written first; the existing tests
move to the new names; `manga.sql` is regenerated.

**Tech Stack:** PostgreSQL 17 (`supabase/postgres:17.12.0.006`), pgTAP, pytest,
mise tasks, jj.

**Spec:** `openspec/changes/source-glossary-identifiers/proposal.md`, the spec
deltas under
`specs/catalog/{classification,contents,discovery-bookkeeping,collection-model}/spec.md`,
and `design.md` (all approved, Gates 1–2).

## Global Constraints

- New migration file:
  `supabase/migrations/20261206001000_source_glossary_identifiers.sql`. Do not
  edit migrations 0000–0900.
- Enum `serialization_status` values, in this order: `ongoing`, `completed`,
  `cancelled`, `hiatus`; default `ongoing`.
- Value mapping: 連載中 → `ongoing`, 完結 → `completed`, 打ち切り →
  `cancelled`, 休載 → `hiatus`.
- Table 付録 → `付属・付加`; column `体現形_id` → `関連先_体現形_id` (the
  bonus); column `accompanies_体現形_id` → `記述対象_体現形_id` (the main
  release).
- 個人 columns: `名前` → `優先名称`, `名前カナ` → `優先名称の読み` (type
  `katakana_text` unchanged).
- Label table
  `serialization_status_label (serialization_status serialization_status PRIMARY KEY, label_ja text NOT NULL UNIQUE, label_en text NOT NULL UNIQUE, created_at timestamptz NOT NULL DEFAULT now(), modified_at timestamptz NOT NULL DEFAULT now())`
  with a `BEFORE UPDATE` trigger `set_serialization_status_label_modified_at`
  calling `update_modified_at()`.
- Label rows: (`ongoing`, 連載中, ongoing), (`completed`, 完結, completed),
  (`cancelled`, 打ち切り, cancelled), (`hiatus`, 休載, on hiatus).
- Naming rule (design decision 3): every new or renamed name is all English or
  all Japanese, except PostgreSQL suffixes (`_pkey`, `_fkey`, `_idx`, `_key`,
  `_check`, `_seq`) and the affixes `_id`, `_fk`, `set_…_modified_at`.
- Renamed constraint, index and trigger names are exactly what PostgreSQL
  generates for the new names: `付属・付加_pkey`,
  `付属・付加_関連先_体現形_id_fkey`, `付属・付加_記述対象_体現形_id_fkey`,
  `付属・付加_記述対象_体現形_id_idx`, `付属・付加_not_self_check`,
  `set_付属・付加_modified_at`.
- Every FK stays `ON DELETE RESTRICT`. No new `key_exemption` or `fd_exemption`
  rows.
- Japanese identifiers come only from sourced glossary rows (ADR-004,
  CLAUDE.md).
- The katakana CHECK regex in CLAUDE.md and `manga.sql` is untouched:
  `grep -c u30A0` stays 1 in each.
- Markdown: `npx prettier --write` on every Markdown file touched.
- VCS: jj only (`jj describe -m …`, `jj new`); never `git commit`. Never push.

## Review Focus

1. **Rows that exist when the migration runs** keep their meaning: a 著作 stored
   as 完結 is `completed` afterwards, and a 個人's 名前 is its 優先名称. → Task
   2, `test_rename_migration_preserves_rows`.
2. **The default and the discovery view follow the enum rename** without being
   recreated: a new 著作 is `ongoing`, and `discovery_sources` still excludes
   completed and cancelled works. → Task 2 scenario tests.
3. **A view's output column keeps its old name** unless renamed: `unknown_関連`
   must expose `優先名称`, not `名前`. → Task 2,
   `has_column('unknown_関連', '優先名称')`.
4. **A future enum value without a label** would show blank in the UI. → Task 2:
   every `serialization_status` value has exactly one label row.
5. **Test order:** the suite must pass under `mise run db:test -- --reverse`
   too. → Task 2 Step 6.

---

### Task 1: Glossary rows and ADR-001

**Files:**

- Modify: `docs/domain/glossary.md`
- Modify: `docs/adrs/adr-001-manga-database-schema.md` (§10, the `名前カナ`
  decision)

**Interfaces:**

- Produces: sourced, `unverified` glossary rows
  for 付属・付加, 優先名称, 優先名称の読み, 記述対象 and 関連先, so Task 2 may
  use the names.

- [ ] **Step 1:** Add rows (用語, 読み, Gloss, Definition, Source, Schema,
      Status `unverified`):
  - 付属・付加 · フゾク・フカ · accompanied by (manifestation)
    · 「記述対象とともに刊行された体現形。その内容に関する関連を伴わない。」 ·
    NCR2018 付録C.1 #C.1.3.4 · `付属・付加`
  - 優先名称 · ユウセンメイショウ · preferred name
    · 「個人の優先名称とは、個人を識別するために選択する名称である。」 · NCR2018
    #6.1, #6.1.1 · `個人.優先名称`
  - 優先名称の読み · ユウセンメイショウノヨミ · reading of the preferred name ·
    katakana reading recorded with the name · NCR2018 #6.1.5;
    NDL 個人に対する典拠形アクセス・ポイントの選択・形式基準 §3-2-2 ·
    `個人.優先名称の読み`
  - 記述対象 · キジュツタイショウ · resource being described · cite the NCR2018
    section that defines it (check ch. 1 and ch. 0 §0.5.6 in the JLA PDFs; quote
    the defining sentence) · `付属・付加.記述対象_体現形_id`
  - 関連先 · カンレンサキ · related resource
    · 「関連先となる著作・表現形・体現形・個別資料を識別できる情報を…記録する。」 ·
    NCR2018 #43.0.4, #43.0.4.1 · `付属・付加.関連先_体現形_id`

  Add page numbers from the JLA PDFs, and a source key for the NDL standard if
  missing. Readings follow NDL practice; if a source gives no reading, use the
  standard dictionary reading and say so in the Definition.

- [ ] **Step 2:** Existing rows: clear the Schema cell of 付録 (keep the row:
      NCR uses it at the 著作/表現形 level), and of 名前 and 名前カナ;
      for 連載状況, 連載中, 完結, 打ち切り and 休載, set Schema to
      `serialization_status_label.label_ja` (UI label of `serialization_status`)
      and keep their unsourced status. In the 編者 row's 読み cell or
      Definition, note
      that 精選版日本国語大辞典 gives へんしゃ with へんじゃ also listed
      (kotobank 編者).
- [ ] **Step 3:** ADR-001 §10: add an amendment line under the decision saying
      the reading column is now `個人.優先名称の読み`
      (`source-glossary-identifiers`, 2026-12-06), leaving the original text.
- [ ] **Step 4: Run**
      `npx prettier --write docs/domain/glossary.md docs/adrs/adr-001-manga-database-schema.md`,
      then `mise run check` and `mise run anki`. Expected: exit 0; the Anki note
      count equals the glossary row count.
- [ ] **Step 5: Commit** —
      `jj describe -m "docs(domain): glossary rows for source-glossary-identifiers"`
      then `jj new`.

### Task 2: Rename migration, label table and tests

**Files:**

- Create: `supabase/tests/100_source_glossary_identifiers.test.sql`
- Create: `supabase/migrations/20261206001000_source_glossary_identifiers.sql`
- Modify: `supabase/tests/{020,030,035,040,060,090}_*.test.sql` (old names →
  new), `tests/tooling/test_repo_tasks.py:58` (fixture `個人.名前` →
  `個人.優先名称`)
- Modify (generated): `manga.sql`
- Test: `tests/tooling/test_db_tasks.py` (new
  `test_rename_migration_preserves_rows`)

**Interfaces:**

- Consumes: Task 1's glossary rows.
- Produces: type `serialization_status`, column `著作.serialization_status`,
  table `serialization_status_label`, table
  `付属・付加 (関連先_体現形_id, 記述対象_体現形_id)`, columns `個人.優先名称`,
  `個人.優先名称の読み`, view column `unknown_関連.優先名称`.

- [ ] **Step 1: Write the failing pgTAP file**
      `100_source_glossary_identifiers.test.sql` (same header as
      `095_read_surfaces.test.sql`: `BEGIN`, pgtap,
      `SET search_path = public, extensions`, `plan(N)`, `finish(true)`,
      `ROLLBACK`). Each scenario test carries a `-- Scenario: <title>` comment.
  - Old names gone: `hasnt_table('付録')`, `hasnt_column('個人', '名前')`,
    `hasnt_column('個人', '名前カナ')`, `hasnt_type('連載状況')`,
    `hasnt_column('著作', '連載状況')`.
  - New names: `has_table('付属・付加')`, `has_column` for
    both 付属・付加 columns, `has_column('個人', '優先名称')`,
    `has_column('個人', '優先名称の読み')`,
    `has_column('unknown_関連', '優先名称')`,
    `has_type('serialization_status')`,
    `enum_has_labels('serialization_status', ARRAY['ongoing','completed','cancelled','hiatus'])`,
    `has_index('付属・付加', '付属・付加_記述対象_体現形_id_idx')`,
    `has_trigger('付属・付加', 'set_付属・付加_modified_at')`, `col_is_fk` on
    both 付属・付加 columns referencing `体現形`.
  - Scenario "Invalid status rejected": inserting a 著作 with
    `serialization_status = '完結'` raises 22P02.
  - Scenario "New work defaults to ongoing": a 著作 inserted without the column
    has `ongoing`.
  - Scenario "Shop bonus wanted separately": a 付属・付加 row (記述対象 =
    owned 体現形, 関連先 = 小冊子 体現形); the 小冊子 gets a `want` 個別資料;
    the main 体現形's owned 個別資料 is unchanged.
  - Scenario "A 体現形 does not accompany itself": equal ids raise 23514 naming
    `付属・付加_not_self_check`.
  - Scenarios "Completed work skipped" and "Cancelled work skipped": with one
    enabled source each on an `ongoing`, a `completed` and a `cancelled` 著作,
    `discovery_sources` returns only the `ongoing` one.
  - Scenario "Reading must be katakana": a 個人 with 優先名称の読み `ふじた`
    (hiragana) and another with `Fujita` raise 23514.
  - Scenario "Name and reading are required": a 個人 without 優先名称, and one
    without 優先名称の読み, raise 23502.
  - Labels: `results_eq` that `serialization_status_label` has exactly the four
    rows from Global Constraints, and that
    `SELECT unnest(enum_range(NULL::serialization_status))` equals
    `SELECT serialization_status FROM serialization_status_label ORDER BY serialization_status`.
- [ ] **Step 2: Run** `mise run db:test`. Expected: FAIL; 100 fails on the new
      names (the old suites still pass).
- [ ] **Step 3: Write the migration**
      `20261206001000_source_glossary_identifiers.sql`, one `BEGIN … COMMIT`, in
      the order of design.md "The migration" (§1 serialization status, §2
      labels, §3 付属・付加, §4 個人). Use `ALTER TYPE … RENAME VALUE`,
      `ALTER TYPE … RENAME TO`, `ALTER TABLE … RENAME [COLUMN|CONSTRAINT]`,
      `ALTER INDEX … RENAME`, `ALTER TRIGGER … RENAME`,
      `ALTER VIEW unknown_関連 RENAME COLUMN 名前 TO 優先名称`. Re-issue:
      `COMMENT ON TABLE 付属・付加` (citing NCR2018 付録C.1 #C.1.3.4 and naming
      both columns' roles), `COMMENT ON VIEW discovery_sources`
      (completed/cancelled), `COMMENT ON TYPE serialization_status` (English
      because unsourced, ADR-004; labels in `serialization_status_label`), and
      `COMMENT ON TABLE serialization_status_label` with the line
      `FD: serialization_status -> label_ja, label_en` and
      `FD: label_ja -> serialization_status, label_en` and
      `FD: label_en -> serialization_status, label_ja`. Re-issue any comment
      on 個人, 著作 or their columns whose text
      names 名前, 名前カナ or 連載状況 (grep the dumped `manga.sql`).
- [ ] **Step 4: Move the existing tests** to the new names: 020, 030, 035, 040,
      060, 090 and `tests/tooling/test_repo_tasks.py:58`. Replace old names
      only; keep each test's intent and count.
- [ ] **Step 5: Write** `test_rename_migration_preserves_rows` in
      `tests/tooling/test_db_tasks.py`, using `scripts/db/lib.sh` as the
      existing db tests do: start a container, apply migrations up to and
      including `20261206000900`, insert a 著作 with 連載状況 `完結` and
      a 個人 with 名前 `藤田`, apply `20261206001000`, then assert the 著作's
      `serialization_status` is `completed` and the 個人's 優先名称 is `藤田`.
      Clean up the container.
- [ ] **Step 6: Run** `mise run db:dump`, then `mise run db:test`,
      `mise run db:test -- --reverse`, `mise run check`,
      `uv run --locked pytest -q`. Expected: all exit 0;
      `grep -c u30A0 CLAUDE.md manga.sql` prints 1 for each.
- [ ] **Step 7: Commit** —
      `jj describe -m "feat(schema): rename unsourced identifiers; serialization_status_label"`
      then `jj new`.

### Task 3: Owner verification of the new glossary rows

- [ ] **Step 1:** Ask the owner to verify the five new rows
      (付属・付加, 優先名称, 優先名称の読み, 記述対象, 関連先), with a review
      table quoting each source as for `adopt-ncr2018-collection-model`. The
      change is not archived until they are `verified`.
- [ ] **Step 2: Commit** the owner's status edits —
      `jj describe -m "docs(domain): owner verifies source-glossary-identifiers rows"`.

## Scenario → test mapping

| Spec delta                    | Scenario                           | Test                                               |
| ----------------------------- | ---------------------------------- | -------------------------------------------------- |
| catalog/classification        | Invalid status rejected            | 100: insert with `完結` raises 22P02               |
| catalog/classification        | New work defaults to ongoing       | 100: default `ongoing`                             |
| catalog/contents              | Shop bonus wanted separately       | 100: 小冊子 `want` copy, main ownership unchanged  |
| catalog/contents              | A 体現形 does not accompany itself | 100: 23514 `付属・付加_not_self_check`             |
| catalog/discovery-bookkeeping | Completed work skipped             | 100: `discovery_sources` omits `completed`         |
| catalog/discovery-bookkeeping | Cancelled work skipped             | 100: `discovery_sources` omits `cancelled`         |
| catalog/collection-model      | Reading must be katakana           | 100: hiragana and rōmaji readings raise 23514      |
| catalog/collection-model      | Name and reading are required      | 100: missing 優先名称 / 優先名称の読み raise 23502 |

## Out of scope (for `apply-naming-rule`)

`個人.namae_romaji` is romanized Japanese and now sits beside 優先名称; NCR2018
#6.1.5 calls the romaji reading ローマ字読み形. Rename it there, with every
other mixed or romaji name.
