# Proposal: apply-naming-rule

## Why

The owner set a naming rule during `source-glossary-identifiers` (2026-12-06):
every name is all English or all Japanese. The schema breaks it in about 40
places, and eight Japanese words in it have no glossary row. The same session
showed that ADR-004's "stay English until a sourced row exists" was too strict:
it made 連載状況 the lone English attribute among Japanese ones, although its
words are in everyday publisher use. ADR-008 supersedes ADR-004 to fix both.
Nothing is deployed and no application code reads the schema yet, so renaming
now costs one migration; after the deploy change, every rename touches live data
and clients.

## The rule

A schema identifier is **all English** (snake_case) or **all Japanese**. Exempt
(owner decisions, 2026-12-06):

- PostgreSQL's own naming patterns for constraints, indexes, triggers and
  sequences, `<table>_<descriptor>_<suffix>` with suffixes such as `_pkey`,
  `_fkey`, `_idx`, `_key`, `_check`, `_seq`. These names are compliant when
  their table and column parts are; they are renamed only to follow a renamed
  table or column.
- The project's affixes `_id`, `_fk` and `set_…_modified_at`.
- Codes of a controlled vocabulary written in Latin letters, such as ISBN and
  JAN, which may stand inside a Japanese name (書籍JANコード is the standard
  term).

Not exempt: romanized Japanese (`doujinshi`, `namae_romaji`, `tankoubon`) and
English words in otherwise Japanese names (`section_`, `_review`, `_summary`,
`_works`, `_effective_`, `check_`). Enum values count as identifiers (owner
decision, 2026-12-06).

Every Japanese word needs a glossary row with a source (ADR-008): a standard's
term where a standard covers the concept, otherwise a term attested in
established usage (a dictionary, or publisher and trade usage). Only where
nothing is attested does the name become all English. No term is coined.

## What Changes

- **Record the rule in ADR-008**, which supersedes ADR-004: the same NCR2018 and
  trade-standard precedence, plus attested usage before English, and one
  language per name. ADR-004 becomes "Superseded by ADR-008" at archive.
  CLAUDE.md's SQL conventions point to ADR-008.
- **Restore 連載状況:** rename `serialization_status` back to 連載状況, with the
  values 連載中, 完結, 打ち切り and 休載 cited to usage, and drop
  `serialization_status_label` (added in #30, now redundant).
- **Enforce it:** a check fails on a mixed name or on a Japanese word without a
  glossary row (new requirement in `tooling/schema-tests`).
- **Rename the mixed names** (inventory of `manga.sql` at `4f77a632`):
  - tables: `section_シリーズ`, `section_統制語`, `体現形_シリーズ_review`,
    `小売店_section`;
  - views: `run_所持`, `unknown_関連`, `シリーズ_review_queue`, `付与_applied`,
    `体現形_effective_結合商標`, `体現形_summary`, `個人_works`,
    `巻_effective_統制語`, `著作_effective_統制語`;
  - functions, and the triggers named after them:
    `assert_体現形_シリーズ_rules`, `assign_個別資料_copy_number`,
    `check_シリーズ_出版社`, `check_体現形_シリーズ`,
    `check_体現形_シリーズ_delete`, `check_体現形_シリーズ_review`,
    `check_体現形_出版社`, `check_体現形_結合商標`, `check_結合商標_owner`,
    `check_統制語_counts_as_content`, `fill_内容細目`, `normalize_体現形_isbn`;
  - types: `付与_source`, `関連_level`;
  - columns: `publisher_relationships.related_出版社_id`,
    `内容細目.contents_type_統制語_id`.
- **Rename the romanized Japanese:** tables `doujinshi`, `doujinshi_creator`,
  `doujinshi_covers` and the column `個別資料.doujinshi_id`; `個人.namae_romaji`
  (NCR2018 §6.1.5 calls it ローマ字読み形); the `edition_type` values
  `tankoubon`, `bunkoban`, `kanzenban`, `aizouban`, `wideban`, `shinsoban`,
  `copybon`.
- **Source or rename the unsourced Japanese words:** 所持 (`run_所持`), 既刊
  (`edition_run.既刊`), 書籍jan (`体現形.書籍jan`; the glossary's 書籍JANコード
  row still points at `releases.書籍jan`), 紙単行本 and 電子単行本 (views),
  対象利用者 and 著作の形式 (`vocabulary_role` values), 成年コミック
  (`体現形.成年コミック`).
- **Fix #32** so `scripts/sqlfluff_ja.py` accepts ・ in a `RENAME … TO` target;
  this change renames many constraints.
- One rename migration, the regenerated `manga.sql`, and the tests moved to the
  new names.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tooling/schema-tests`: ADDED "Identifier naming rule", an automated check.
- `catalog/classification`: MODIFIED "Serialization status", back to 連載状況
  and its Japanese values, cited to usage under ADR-008.
- `catalog/discovery-bookkeeping`: MODIFIED "Works excluded from routine
  discovery", which names 完結 and 打ち切り again.
- **Purpose lines** are not requirements, so no delta can change them. At
  archive, the sync updates `catalog/collection-model`'s pointer from ADR-004 to
  ADR-008, and `catalog/classification`'s from `serialization_status`
  to 連載状況.
- **Catalog capabilities, possibly:** `catalog/collection-model` (紙単行本,
  電子単行本, 所持, 既刊, 成年コミック, edition types, doujinshi) and
  `catalog/classification` (対象利用者, 著作の形式) name affected identifiers in
  their requirement text. Their deltas depend on the term research in the
  design: a word that gets a source keeps its name and needs no delta. The
  design adds the deltas it needs, through `/opsx:update`, for review at Gate 2.

## Japanese identifiers introduced

Not known until the design's term research. Each candidate replacement gets a
glossary row with its source and page before any migration uses it (a task), and
is listed here when the proposal is updated at Gate 2. The eight unsourced words
above are researched the same way.

ADRs relied on or affected: ADR-008 (new, Proposed; supersedes ADR-004), ADR-004
(superseded at archive), ADR-001 (§4 doujinshi, §10 readings), ADR-005
(migrations and snapshot), ADR-006 (key and FD checks, whose exemption lists
name some of these tables). Domain docs: `docs/domain/glossary.md`,
`docs/domain/bibliographic-data.md`.

## Non-goals

- The comma-separated reading form (#29).
- UI labels. Where an identifier and the familiar trade word differ, ADR-008
  §7's label mapping covers it; no screens are built here.
- Renaming all-English names that already comply, or generated constraint and
  index names except to follow a renamed table or column.
- Detecting romanized Japanese automatically. The check covers mixed names and
  unsourced Japanese words; romaji is found by review.
- Loaders and data: none exist for the affected tables yet.
- The doujinshi domain itself (post-trip, #18, #21); only names change here.

## Impact

- A new migration renaming tables, views (including output columns), functions,
  triggers, types, enum values and columns; function bodies that name renamed
  objects are recreated, because Postgres stores them as text. `manga.sql` is
  regenerated.
- pgTAP tests across `supabase/tests/`, including `000_harness`'s exemption
  lists (they name `section_統制語`, `doujinshi` and `stories`), and the pytest
  fixtures that name schema objects.
- `scripts/sqlfluff_ja.py` (#32); the new naming check and its tests.
- `docs/domain/glossary.md` (rows record whether a source is a standard or
  usage), `docs/adrs/` (ADR-008 new; ADR-004 and the index at archive),
  CLAUDE.md, ADR-001.
- Migration comments that cite ADR-004 stay as history; the new migration
  re-issues the comments it makes untrue (連載状況, the label table).
- Issues: #26 (remaining naming items), #32 (fixed here).
