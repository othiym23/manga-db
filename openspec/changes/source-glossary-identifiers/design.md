# Design: source-glossary-identifiers

## Intent

Rename the identifiers that the owner's 2026-12-05 glossary review found
unsourced or mis-sourced, before any application code or deployed data depends
on them: 付録 → 付属・付加, 個人.名前/名前カナ → 優先名称/優先名称の読み, and
連載状況 → `serialization_status`. A wider sweep that applies the naming rule
(below) to the whole schema is a separate change, `apply-naming-rule`, also
before the deploy.

## Goals, non-goals

- **Goals:** every renamed identifier has a sourced glossary row or is English
  (ADR-004); no name in this change mixes Japanese and English; the merged
  schema's history stays intact; all tests and the snapshot pass.
- **Non-goals:** the proposal's non-goals, plus every mixed or romaji name
  outside this change (`apply-naming-rule` covers them).
- **Anti-goal:** inventing a Japanese term to satisfy the naming rule.

## Owner decisions

From Gate 1 and the design conversation (2026-12-05/06):

1. **A rename migration**, not edits to the merged migrations.
2. **A label table** holds the Japanese display labels for
   `serialization_status`.
3. **Names are all English or all Japanese.** Exempt: PostgreSQL's own naming
   patterns (`_pkey`, `_fkey`, `_idx`, `_key`, `_check`, `_seq`), the project's
   conventional affixes (`_id`, `_fk`, `set_…_modified_at`), and romaji terms of
   a controlled vocabulary such as ISBN. Romanized Japanese words (`doujinshi`)
   and English words in otherwise Japanese names (`_section`, `_review`,
   `_summary`, `_works`) are not exempt. `apply-naming-rule` applies the rule to
   the whole schema; here it decides the 付属・付加 columns.
4. **付属・付加's columns use NCR2018's terms:** `記述対象_体現形_id`, the main
   release, and `関連先_体現形_id`, the bonus issued with it. NCR2018 defines
   付属・付加 (体現形) from the 記述対象's
   side, 「記述対象とともに刊行された体現形」
   (付録C.1 #C.1.3.4), and records the other end as 関連先 (§43.0.4, §43.0.4.1).

## Approaches considered

- **Columns of 付属・付加.** A (chosen): `記述対象_体現形_id` /
  `関連先_体現形_id`, sourced to NCR2018. B: `体現形_id` / `主_体現形_id`,
  shorter, but 主 has no source. C: all English (`accompanied_id` /
  `accompanying_id`), compliant but drops 体現形 from a Japanese table's
  columns.
- **Migration.** A rename migration (chosen) keeps the merged history; editing
  0100–0600 in place would leave no trace of names that were merged but never
  deployed.
- **Labels.** A label table (chosen) over a `COMMENT ON TYPE` (not queryable as
  data) or app-only labels (the database couldn't show them).

## The migration

`supabase/migrations/20261206001000_source_glossary_identifiers.sql`, in one
transaction:

1. **Serialization status.** `ALTER TYPE 連載状況 RENAME VALUE` for 連載中 →
   `ongoing`, 完結 → `completed`, 打ち切り → `cancelled`, 休載 → `hiatus`; then
   rename the type to `serialization_status` and `著作.連載状況` to
   `serialization_status`. Postgres stores the column default and the
   `discovery_sources` view's comparisons by the enum value's OID, so both
   follow the rename; re-issue the comments that name the old words (the
   `discovery_sources` view, the type and the column).
2. **Labels.** `CREATE TABLE serialization_status_label`:
   `serialization_status serialization_status PRIMARY KEY`,
   `label_ja text NOT NULL UNIQUE`, `label_en text NOT NULL UNIQUE`,
   `created_at`, `modified_at`, and the `update_modified_at()` trigger. Seed the
   four rows (連載中/ongoing, 完結/completed, 打ち切り/cancelled, 休載/hiatus).
   A `COMMENT ON TABLE` with its `FD:` line; the key is the enum value with no
   surrogate, so the natural-key check doesn't apply. Grants follow the defaults
   the other lookup tables get.
3. **付属・付加.** `ALTER TABLE 付録 RENAME TO 付属・付加`; rename `体現形_id` →
   `関連先_体現形_id` and `accompanies_体現形_id` → `記述対象_体現形_id`; rename
   the check (`付属・付加_not_self_check`), the index, the trigger
   (`set_付属・付加_modified_at`) and the primary-key and foreign-key
   constraints to the names Postgres would generate today. Re-issue the table
   comment citing #C.1.3.4.
4. **個人.** Rename `名前` → `優先名称` and `名前カナ` → `優先名称の読み`;
   `ALTER VIEW unknown_関連 RENAME COLUMN 名前 TO 優先名称`, because a view's
   output column otherwise keeps its old name. (Corrected during implementation:
   the design first named `個人_works`, which never output 名前.) Re-issue
   comments that name the old columns, including the FD comment on 個人 if it
   names them.

Then `mise run db:dump` regenerates `manga.sql`.

## Tests

pgTAP first (TDD), in a new
`supabase/tests/100_source_glossary_identifiers.test.sql`, plus edits to the
existing files that use the old names (020, 030, 035, 040, 060, 090) and the
pytest fixture in `tests/tooling/test_repo_tasks.py`. One test per spec
scenario:

- classification: an invalid `serialization_status` is rejected; a new 著作
  defaults to `ongoing`;
- contents: the bonus wanted separately; a 体現形 can't accompany itself;
- discovery: `completed` and `cancelled` works are skipped;
- collection-model: a non-katakana 優先名称の読み is rejected; 優先名称 and its
  reading are required.

Plus: the label table has exactly one row per enum value, and the old names are
gone (`hasnt_table('付録')`, `hasnt_column('個人', '名前')`,
`hasnt_type('連載状況')`).

## Documentation

- Glossary: new rows 付属・付加, 優先名称, 優先名称の読み, 記述対象 and 関連先,
  sourced and `unverified`; the owner verifies them before archive. The 付録,
  名前, 名前カナ and 連載状況 rows lose their Schema entry, and
  the 連載状況 rows are marked as UI labels of `serialization_status`.
  The 編者 row notes ヘンジャ
  (精選版日本国語大辞典 gives へんしゃ, with へんじゃ also listed).
- ADR-001 §10: the reading column is now 優先名称の読み.
- ADR-004 and CLAUDE.md get the naming rule in `apply-naming-rule`, not here.

## Left to the builder

The order of statements inside the migration, the exact comment wording, and the
test fixture data.
