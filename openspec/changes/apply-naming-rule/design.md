# Design: apply-naming-rule

## Intent

Make every schema identifier one language, give every Japanese word in it a
sourced glossary row, and enforce both with a check, before the deploy change
fixes the names in place. ADR-008 (Proposed) is the authority; it supersedes
ADR-004 at archive.

## Goals, non-goals

- **Goals:** every name below follows ADR-008; the check passes on the schema
  and fails on the cases in the `tooling/schema-tests` delta; the restored
  連載状況 and the renamed views keep their spec behaviour; existing rows keep
  their meaning across the rename.
- **Non-goals:** the proposal's, plus: the seeded 関連指示子 value `unknown`
  (data, not an identifier); all-English names that comply, including
  `section_purchase_list` and its output columns, `edition_run`, `付与.source`
  and `関連.level`.
- **Anti-goal:** a name whose Japanese word has no row, or whose row's source
  doesn't support it.

## Owner decisions

From Gate 1, the ADR-008 discussion and the term questions (2026-12-06):

1. **ADR-008 supersedes ADR-004**: standards, then trade standards, then
   attested usage (dictionary or trade usage), English only when nothing is
   attested; one language per name.
2. **Enum values count as identifiers.** Constraint, index and trigger names in
   PostgreSQL's pattern comply when their parts do.
3. **連載状況 returns**, with 連載中, 完結, 打ち切り and 休載;
   `serialization_status_label` is dropped.
4. **edition_type values become Japanese**, keeping two values for omnibus and
   2-in-1: 合本 for omnibus, and `2-in-1` stays English because only Viz uses
   it, for American editions. The type name stays `edition_type`: the
   researcher's 発行形態 is the Cコード's coarser field, the same kind of
   mismatch as 付録.
5. **Japanese Wikipedia counts as a usage source** (for ワイド版, コピー本).
6. **Four format views.** 紙単行本 and 電子単行本 keep their names, a trade term
   of art for a paper 単行本 and its digital equivalent (as against
   分冊版 and 単話 releases), and gain a filter on the 巻's `edition_type` =
   単行本, so they return what their names say. Two new views give the broad
   split by carrier: 体現形_冊子 (every 冊子 release) and
   体現形_オンライン資料 (every オンライン資料 release, downloaded or
   access-only, ready for webcomics bought by the chapter later).
7. **所持 becomes 所蔵**, DC-NDL's holdings term (3-11 所蔵巻次, paired with
   2-43 刊行巻次 as 所蔵 pairs with 既刊 here).

## Names

Research:
`/private/tmp/claude-501/s/112933945359/scratchpad/anr-term-research.md` (each
word's citation and quoted passage). Every Japanese word below gets a glossary
row before a migration uses it.

| Now                                         | New                                    | New words: source kind                                                   |
| ------------------------------------------- | -------------------------------------- | ------------------------------------------------------------------------ |
| table `小売店_section`                      | `小売店_売場`                          | 売場: usage (精選版; 紀伊國屋書店 新宿本店)                              |
| table `section_シリーズ`                    | `売場_シリーズ`                        |                                                                          |
| table `section_統制語`                      | `売場_統制語`                          |                                                                          |
| their columns `section_id`                  | `売場_id`                              |                                                                          |
| table `体現形_シリーズ_review`              | `体現形_シリーズ_未確認`               | 未確認: usage (精選版, 大辞泉)                                           |
| view `シリーズ_review_queue`                | `体現形_シリーズ_未確認_一覧`          | 一覧: usage (精選版, 大辞泉)                                             |
| view `体現形_summary`                       | `体現形_一覧`                          |                                                                          |
| view `unknown_関連`                         | `関連_不明`                            | 不明: usage (精選版)                                                     |
| view `付与_applied`                         | `付与_実効`                            | 実効: usage (精選版, 大辞泉)                                             |
| view `体現形_effective_結合商標`            | `体現形_実効_結合商標`                 |                                                                          |
| view `著作_effective_統制語`                | `著作_実効_統制語`                     |                                                                          |
| view `巻_effective_統制語`                  | `巻_実効_統制語`                       |                                                                          |
| view `個人_works`                           | `個人_巻`                              |                                                                          |
| view `run_所持`                             | `edition_run_holdings`                 | English: no attested noun for a run                                      |
| its column `所持`                           | `所蔵`                                 | 所蔵: standard (DC-NDL 3-11)                                             |
| view `紙単行本`, `電子単行本`               | unchanged; filtered to 単行本          | trade usage (BookWalker, BookLive 【電子単行本】; KADOKAWA 分冊版 pages) |
| (new views)                                 | `体現形_冊子`, `体現形_オンライン資料` | NCR2018 carrier terms (existing rows)                                    |
| `assert_体現形_シリーズ_rules`              | `体現形_シリーズ_規則_検査`            | 規則, 検査: usage (精選版)                                               |
| `check_体現形_シリーズ`                     | `体現形_シリーズ_検査`                 |                                                                          |
| `check_体現形_シリーズ_delete`              | `体現形_シリーズ_削除_検査`            | 削除: usage (精選版)                                                     |
| `check_体現形_シリーズ_review`              | `体現形_シリーズ_未確認_検査`          |                                                                          |
| `check_シリーズ_出版社`                     | `シリーズ_出版社_検査`                 |                                                                          |
| `check_体現形_出版社`                       | `体現形_出版社_検査`                   |                                                                          |
| `check_体現形_結合商標`                     | `体現形_結合商標_検査`                 |                                                                          |
| `check_結合商標_owner`                      | `結合商標_帰属_検査`                   | 帰属: usage (精選版)                                                     |
| `check_統制語_counts_as_content`            | `統制語_検査`                          |                                                                          |
| `assign_個別資料_copy_number`               | `個別資料_番号_付与`                   | 番号: usage (精選版); 付与: existing row                                 |
| `fill_内容細目`                             | `内容細目_補完`                        | 補完: usage (精選版, 大辞泉)                                             |
| `normalize_体現形_isbn`                     | `体現形_isbn_正規化`                   | 正規化: usage (大辞泉); ISBN exempt                                      |
| type `付与_source`                          | `付与_出所`                            | 出所: usage (精選版, 大辞泉)                                             |
| its values `owner`, `import`                | `所有者`, `取込`                       | usage (大辞泉; 精選版)                                                   |
| type `関連_level`                           | `関連_実体`                            | 実体: standard (NCR2018 §0.3.1)                                          |
| `publisher_relationships.related_出版社_id` | `関連先_出版社_id`                     | 関連先: existing row (NCR §43.0.4; §46.0.4.1 for bodies)                 |
| `内容細目.contents_type_統制語_id`          | `種別_統制語_id`                       | 種別: usage (精選版)                                                     |
| `vocabulary_role` value `contents_type`     | `内容細目_種別`                        |                                                                          |
| table `doujinshi`                           | `同人誌`                               | 同人誌: standard (NDLSH altLabel) and usage (大辞泉; Comiket)            |
| table `doujinshi_creator`                   | `同人誌_関連`                          |                                                                          |
| table `doujinshi_covers`                    | `同人誌_書影`                          |                                                                          |
| column `個別資料.doujinshi_id`              | `同人誌_id`                            |                                                                          |
| column `個人.namae_romaji`                  | `優先名称_ローマ字読み形`              | ローマ字読み形: standard (NCR2018 §1.12.2, §6.1.5)                       |
| `edition_type` values                       | see below                              |                                                                          |
| column `体現形.書籍jan`                     | `書籍JANコード`                        | existing row (手引き2025); fix its Schema cell                           |
| type and column `serialization_status`      | `連載状況`                             | usage (精選版 連載, 状況)                                                |
| its values                                  | 連載中, 完結, 打ち切り, 休載           | usage (dictionaries; 講談社, BookLive, ブックオフ)                       |

`edition_type` values: `magazine` → 雑誌, `tankoubon` → 単行本, `bunkoban` →
文庫版, `aizouban` → 愛蔵版, `kanzenban` → 完全版, `shinsoban` → 新装版,
`anthology` → アンソロジー, `omnibus` → 合本, `chapbook` → 小冊子, `wideban` →
ワイド版 (Wikipedia, マーガレットコミックス), `copybon` → コピー本 (Wikipedia,
コピー本), `2-in-1` unchanged.

Words that keep their names and gain a sourced row: 紙単行本, 電子単行本 (trade
usage), 既刊 (精選版; JPRO manual p. 86), 対象利用者 (NCR2018
§4.21), 著作の形式 (§4.3), 成年コミック (日本書籍出版協会
年史, the 出版倫理協議会 mark).

My calls, for review here:

- **`_` joins words** in a Japanese name unless a sourced term contains の, so
  the reading column is `優先名称_ローマ字読み形`, not an unattested
  「優先名称のローマ字読み形」. `優先名称の読み` keeps its の: NDL's heading is
  the sourced term.
- **連載状況 is one word**, with a row citing 連載 and 状況. The phrase is
  common but no dictionary lists it; ADR-008 names it. The alternative is
  `連載_状況`.
- **Triggers take their function's new name.**
- **正規化 rests on デジタル大辞泉**, which ADR-008's "general dictionary"
  covers.
- **取込** is low confidence (a generic sense). The fallback is English for the
  whole type, `assignment_origin` with `owner`, `import`.

## Approaches considered

- **Where the check runs.**
  - A (chosen): a Python checker, `scripts/db/naming_check.py`, which
    `scripts/db/test.sh` runs after the migrations load. It reads the catalog
    through psql (tables, views, view and table columns, functions, types,
    domains, enum values in `public`) and the glossary, and fails the run with
    one line per offending name. Its word logic is unit-tested without Docker.
  - B: parse `manga.sql` statically; view output columns and enum values are
    hard to extract reliably.
  - C: a pgTAP file over a glossary table loaded by `test.sh`; it puts parsing
    in shell and SQL, which is harder to test.
- **Glossary source kind.** A (chosen): a new `Kind` column (`standard` or
  `usage`), filled for every row; `scripts/glossary-anki.py` reads eight columns
  and tags notes by kind. B: a prefix in the Source cell; easy to miss and to
  mistype.
- **Migration.** One migration (chosen), in sections, like
  `source_glossary_identifiers`. Splitting by kind of object would leave the
  check failing between migrations.

## The check

- **Words.** Split a name on `_`, spaces and hyphens. Drop the exempt affixes
  (`_id`, `_fk`, `set_…_modified_at`) and the Latin codes ISBN and JAN. A word
  with Japanese characters is Japanese; a word of Latin letters and digits is
  English.
- **Fails** when a name has both kinds of word, or when a Japanese word is not a
  glossary 用語 whose Source cell is a citation (not empty, `none` or
  `unsourced…`). Status `unverified` passes: owner verification is a gate on the
  change, not on the schema.
- **Scope.** Constraint, index, trigger and sequence names are not checked; rule
  5 exempts them when their parts comply.
- **Output.** `naming: <kind> <name>: mixes English and Japanese` or
  `naming: <kind> <name>: no glossary row for <word>`.

## The migration

`supabase/migrations/20261206001100_apply_naming_rule.sql`, in one transaction:

1. **連載状況:** rename the type, its values and the 著作 column back; drop
   `serialization_status_label`; re-issue the comments on the type and on
   `due_discovery_source`.
2. **Tables and columns**, with the constraint, index and trigger names that
   PostgreSQL would generate for the new names.
3. **Types and enum values** (`ALTER TYPE … RENAME VALUE`).
4. **Views:** `ALTER VIEW … RENAME`, then `ALTER VIEW … RENAME COLUMN` for every
   output column that still carries an old name. A view stores its source
   columns by reference but keeps output names as they were.
5. **Functions and triggers:** `ALTER FUNCTION … RENAME`, then
   `CREATE OR REPLACE` every function whose body names a renamed object or enum
   literal, because Postgres stores bodies as text; rename triggers to match.
6. **Comments** that name old identifiers are re-issued.

Then `mise run db:dump`. Fixing #32 first lets the migration leave `RENAME … TO`
targets unquoted.

## Tests

- **Check, RED first:** unit tests for the word logic, one per delta scenario;
  then the check run against the current schema, which must fail and list the
  inventory.
- **pgTAP** `110_apply_naming_rule.test.sql`: one test per scenario in the
  classification, discovery-bookkeeping and collection-model deltas, plus
  `hasnt_*` for old names.
- **Upgrade pytest** like `test_rename_migration_preserves_rows`: rows written
  with old names and values (a 完結→`completed` 著作, a `tankoubon` 巻, a
  `doujinshi` copy, a section) keep their meaning.
- Existing tests and `000_harness`'s exemption lists move to the new names.

## Documentation

- Glossary: the `Kind` column; rows for every new word; sources for 既刊,
  対象利用者, 著作の形式, 成年コミック, 新装版 and the 連載状況 rows; the
  書籍JANコード Schema cell.
- CLAUDE.md SQL conventions: ADR-008's rule in two lines.
- ADR-001 §4 (doujinshi → 同人誌) amendment line.
- At archive: ADR-008 Accepted, ADR-004 "Superseded by ADR-008", and the two
  Purpose lines (proposal).

## Left to the builder

Statement order within each migration section, comment wording, and the
fixtures.
