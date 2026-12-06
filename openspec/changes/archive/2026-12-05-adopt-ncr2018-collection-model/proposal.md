# Proposal: adopt-ncr2018-collection-model

Gate 1: approved by the owner, 2026-12-05.

## Why

漫画女神 has to be usable in Japanese bookstores by about 2026-12-25 (ADR-003).
The loaders, discovery workers and PWA that make that possible all read and
write this schema, so its names and structure must settle first. Renaming after
they exist would mean rewriting all three.

The owner wants the schema to use standard terms. For the taxonomy of published
materials, the standard is the NDL-maintained 日本目録規則2018年版
(NCR2018). Publisher-trade terms are used only where NCR2018 has no term.

Two forces shape the structure:

- **English editions.** The Airtable base holds 170 English-language volumes
  (2026-12-04). A translation is a different NCR2018
  表現形 (NCR2018 §0.3.1 b), so the current four-level model needs a fifth
  level.
- **Airtable drift.** The Airtable export of 2026-12-04 renamed 13 of its 14
  tables and about 25 fields, and added fields and choices that the schema
  lacks.

## What Changes

- **BREAKING:** the collection hierarchy follows NCR2018's Group 1 entities
  (§0.3.1): **著作 → 表現形 → 巻 → 体現形 → 個別資料**.
  - `series` becomes 著作, `volumes` becomes 巻, `releases` becomes 体現形, and
    `items` becomes 個別資料.
  - 表現形 is new. It records the language of each 表現形 and whether it is a
    translation.
  - 巻 belongs to a 表現形, not to a 著作. Each 表現形 numbers its own volumes,
    and 文庫版 and 合本 runs are separate sequences within it.
- **BREAKING:** other tables in the purchase-list path take glossary names:
  `publishers` becomes 出版社, `imprints` becomes シリーズ (NCR2018 §2.10; shown
  as 「レーベル」 in the UI), `creators` becomes 個人, `release_covers`
  becomes 書影, `stores` becomes 小売店, and `purchases` becomes 購入. Columns
  are renamed where a glossary row with a source exists or is added by this
  change. Any other column keeps its English name.
- 体現形 gains NCR2018 elements:
  - 出版者 (§2.5.3), the publisher as printed. It replaces Airtable's
    発行元表記.
  - 頒布者 (§2.6.3), the distributor as printed.
  - キャリア種別 (§2.16): 冊子 or オンライン資料.
  - `isbn`: the existing `ean` column, renamed, with a check-digit constraint,
    and unique, so that a scanned barcode resolves to at most one
    体現形.
- Views 紙単行本 and 電子単行本 present 体現形 (with their 巻, 表現形 and
  著作) filtered by キャリア種別. This keeps the owner's working vocabulary.
- 巻次 sorts naturally (`25.2` before `25.10`) using an ICU collation. This
  resolves issue #1 for the test image.
- 表現形 records 既刊, the number of volumes published. 所持, the number of
  volumes owned, is derived from 個別資料 and never stored, so 所持 ≤ 既刊
  holds without a manual check.
- 著作 gains 連載状況 (連載中・完結・打ち切り・休載), replacing the 完結
  checkbox.
- **Classification vocabularies with provenance.** The structure is shaped after
  SKOS, the W3C standard in which NDL publishes its authorities. It has three
  parts:
  - **Vocabularies,** each with its maintainer, source URL, version or retrieval
    date, and authority level (standard, platform, or personal).
  - **Terms,** each belonging to one vocabulary, and optionally carrying an
    external identifier such as an NDL authority URI.
  - **Assignments,** which apply a term to a 著作 or a 巻 and record who applied
    it: the owner or an import. シリーズ defaults are derived when queried and
    reported as inherited, not stored.

  Each vocabulary has a role. This change seeds two of them: 対象利用者 (the
  audience, NCR2018 §4.21) and 著作の形式 (genre and form, §4.3, holding terms
  such as 百合, BL and 4コマ). A シリーズ can supply default terms of any role.
  A 著作's terms are its シリーズ' defaults, plus its own direct terms, minus
  any it explicitly excludes (amended after Gate 1, 2026-12-05).

- **シリーズ marks (結合商標).** A シリーズ (レーベル) can have several marks,
  and a 体現形 can record which one it bears, for spotting volumes on a shelf.
  Airtable's `レーベルロゴ` images migrate. `imprint name` is dropped;
  `spine text` becomes the シリーズ name.
- 体現形 records whether it carries the 成年コミック mark, as printed.
- **Contents are composed of chapters (話), whole works, and extras.** Each 巻
  has an ordered contents list, a structured form of NDL's 内容細目 (DC-NDL
  2-29). An entry is one of:
  - a range of a 著作's numbered chapters (first and last, inclusive),
    defaulting to the 巻's own 著作;
  - a whole 著作: a one-shot, a short story, or an anthology contribution.
    Anthologies and 短編集 are themselves 著作 that contain other 著作
    (NCR2018 §0.3.1 a);
  - an extra, typed from a contents-type vocabulary (afterword, 描き下ろし,
    recap, 目次, and so on). Each type is marked as unique content or as
    apparatus. An extra can be attributed to a 著作.

  Derived views give, per 著作 and per language:
  - **content coverage:** the chapters, whole works, and unique extras owned
    through any edition or collection;
  - **gaps:** the content not owned in any edition.

  Looking up a scanned ISBN also reports which of that volume's contents are
  already owned in another edition. Numbered-run 所持 remains the fallback where
  no contents have been entered. Nothing has to be filled in before the trip.

- **Credits at the level they belong to,** using NCR2018's role designators
  (appendix C.2, ch. 44):
  - **著作:** 著者, 美術制作者, 編纂者.
  - **表現形:** 訳者, 編者, 挿絵者, レタラー.
  - **体現形:** 装丁者.

  People are 個人 (NCR2018 §0.3.1 e), and roles live on the credit, so one 個人
  can hold several roles on the same target. Each credit can record the name as
  printed (pen names). Volume credits are derived from the 巻's 著作, its
  contents' 著作, its 表現形, and its
  体現形. `volume_creator` is removed, which settles ADR-001 §6's open question.
  Airtable's role-less 著者 links load as `unknown`-role credits on the 著作,
  for the owner to review.

- **Separately issued bonuses** (特典 such as 小冊子 and leaflets) are their own
  体現形, linked to the 体現形 they accompany as 付録 (NCR2018 appendix
  C.1.1.4). This replaces the Airtable convention of numbering them x.y.
- **Store layout.** A 小売店 has floors or sections. Each section lists the tags
  and シリーズ found in it, so the app can answer "what on my list is on this
  floor".
- **Discovery bookkeeping.** This records the sources checked for each 著作,
  when each was last checked, and the external identifiers already seen. New
  candidates enter as 個別資料 with status `pending` (ADR-003 §8).
- Enums follow Airtable: `read_status` takes Airtable's current values
  (`EN scanlation`, `EN licensed`, `日本語`), and `irregular` is added to the
  magazine schedule vocabulary.
- **pgTAP harness and migrations:** the schema moves to `supabase/migrations/`,
  with pgTAP tests in `supabase/tests/`. One command applies the migrations to a
  throwaway `supabase/postgres` and runs the tests. `manga.sql` becomes a
  generated snapshot of the schema (ADR-005).

## Capabilities

### New Capabilities

- `catalog/collection-model`: the 著作 → 表現形 → 巻 → 体現形 → 個別資料
  hierarchy, ISBN identity, natural 巻次 order, the 紙単行本 and 電子単行本
  views, and the derived 既刊/所持 counts.
- `catalog/contents`: per-巻 contents lists (chapter ranges, whole works, typed
  extras), content coverage and gaps across editions and collections,
  and 付録 bonuses.
- `catalog/credits`: level-specific credits with NCR2018 roles, names as
  credited, derived volume credits, and works-by-creator queries.
- `catalog/classification`: vocabularies, terms and assignments, each with
  provenance; the 対象利用者 and 著作の形式 roles; シリーズ defaults; and
  連載状況.
- `catalog/store-layout`: 小売店 sections and what is found in each.
- `catalog/discovery-bookkeeping`: discovery sources, check timestamps, seen
  identifiers, and `pending` candidates.
- `tooling/schema-tests`: the pgTAP harness and how it runs.
- `tooling/repo-tasks`: one task runner (mise) with `format` and `check`
  commands for Markdown, specs and Python, built first.

### Modified Capabilities

None. `openspec/specs/` is empty.

## Japanese identifiers introduced

Status: **R** means the glossary row exists. **S** means the row exists but its
source must be replaced with NCR2018 or DC-NDL. **N** means a new row is needed,
which is a task, not a guess.

| Identifier                                               | Use                                                | Glossary | Source to cite                                                                 |
| -------------------------------------------------------- | -------------------------------------------------- | -------- | ------------------------------------------------------------------------------ |
| 著作                                                     | table                                              | S        | NCR2018 §0.3.1 a                                                               |
| 表現形                                                   | table                                              | S        | NCR2018 §0.3.1 b                                                               |
| 巻                                                       | table                                              | N        | DC-NDL 巻次; NCR2018 ch. 43 (部分)                                             |
| 巻次                                                     | column                                             | R        | JPRO; DC-NDL                                                                   |
| 体現形                                                   | table                                              | S        | NCR2018 §0.3.1 c                                                               |
| 個別資料                                                 | table                                              | S        | NCR2018 §0.3.1 d                                                               |
| 出版者                                                   | column (体現形)                                    | N        | NCR2018 §2.5.3                                                                 |
| 頒布者                                                   | column (体現形)                                    | N        | NCR2018 §2.6.3                                                                 |
| キャリア種別, 冊子, オンライン資料                       | column and values                                  | N        | NCR2018 §2.16, 表2.16.0.2                                                      |
| 言語                                                     | column (表現形)                                    | N        | NCR2018 ch. 5 (表現形の言語)                                                   |
| 出版社                                                   | table                                              | N        | JPO 手引き2025                                                                 |
| シリーズ                                                 | table                                              | N        | NCR2018 §2.10 (シリーズ表示); trade term レーベル is the UI label              |
| 結合商標                                                 | table (シリーズ marks: logo plus name, as printed) | N        | 商標法 §2(1) (標章); JPO 結合商標                                              |
| 関連, 関連指示子                                         | tables (credits, role designators)                 | N        | NCR2018 ch. 44, appendix C.2, appendix D                                       |
| 統制語, 付与                                             | tables (terms, assignments)                        | N        | NDL 分類・件名・ジャンル・形式用語 page; NDL ジャンル・形式用語作業指針 (2024) |
| 内容細目                                                 | table (contents entries)                           | N        | DC-NDL 3.0 item 2-29                                                           |
| 出典                                                     | column (import source)                             | N        | NCR2018 §43.5                                                                  |
| 個人                                                     | table (people)                                     | N        | NCR2018 §0.3.1 e                                                               |
| 著者                                                     | role term                                          | R        | NCR2018 appendix C.2; JPRO                                                     |
| 書影                                                     | table                                              | R        | JPO-ONIX                                                                       |
| 小売店                                                   | table                                              | N        | 手引き2025 pp.25, 46 (小売店 appears in no source)                             |
| 購入                                                     | table                                              | N        | to research                                                                    |
| 紙単行本, 電子単行本                                     | views                                              | N        | trade usage; owner's vocabulary                                                |
| 既刊, 所持                                               | column, derived column                             | N        | trade usage                                                                    |
| 連載状況 and its four values                             | column and enum                                    | N        | trade usage                                                                    |
| 対象利用者                                               | vocabulary role                                    | N        | NCR2018 §4.21                                                                  |
| 著作の形式                                               | vocabulary role                                    | N        | NCR2018 §4.3                                                                   |
| audience values (児童, 女性, …)                          | seeded terms                                       | N        | Cコード 販売対象; trade usage                                                  |
| 成年コミック                                             | column (体現形)                                    | N        | 出版倫理協議会 mark (1991–)                                                    |
| 内容細目                                                 | table                                              | N        | DC-NDL 2-29                                                                    |
| 話                                                       | chapter number columns                             | N        | trade usage (第N話)                                                            |
| 収録話                                                   | label                                              | N        | 小学館 product pages                                                           |
| 付録                                                     | relationship                                       | N        | NCR2018 C.1.1.4                                                                |
| 美術制作者, 編纂者, 訳者, 編者, 挿絵者, レタラー, 装丁者 | role terms                                         | N        | NCR2018 appendix C.2                                                           |
| contents-type terms                                      | vocabulary terms                                   | N        | 描き下ろし, 特典, 小冊子 (trade press); others unverified                      |
| store-section term (e.g. 売場)                           | table                                              | N        | to research                                                                    |

Discovery tables are internal application machinery, so they use English
snake_case. The vocabulary, term and assignment tables take SKOS-derived names
unless the glossary research finds a sourced Japanese term (for example 件名標目
for NDL-style subject headings).

## Non-goals

- Loading data. Loaders are the third change in ADR-003's roadmap; this change
  only updates the two existing loader scripts to the new table names.
- Deploying Supabase, the `anon` grants for the PWA, or the VPN egress (the
  second change). This change creates only the `discovery_worker` role and the
  row-level-security policy that the discovery spec needs.
- The PWA and the discovery workers themselves.
- Chapter-level detail (chapter titles, 初出 per chapter) and the stories table.
  The contents list replaces `volume_story`; `stories` and `story_creator`
  remain, deferred.
- Renaming the domains deferred until after the trip: stories and 掲載,
  doujinshi, サークル, events, scanlations, magazines and 号, devices, and
  shipping methods. They keep their current names and FKs, re-pointed to the
  renamed tables.
- Volume-to-volume containment. Overlap between editions (omnibus, 2-in-1,
  VIZBIG, 完全版) is derived from chapter contents instead.
- **Automated population of contents lists** (a later change). openBD's records
  carry no 目次 (19 manga records sampled, 2026-12-05). Candidate sources:
  - publisher product pages, which mention 収録話;
  - e-book stores' chapter lists;
  - NDL's 内容細目;
  - OCR of the 目次 page, from the owner's digital files or a phone photo.
- Chapter-level 初出 (the magazine and issue where each chapter first ran) and
  the 掲載 domain.
- Translating enum values that have no glossary source, such as `item_status`
  and `edition_type`.
- Labeled publisher-relationship edges (ADR-001 §8 keeps them free text).
- **Not in this change** (after the trip):
  - content advisories (degree and note on an assignment);
  - subject and theme vocabularies;
  - cross-vocabulary term mapping;
  - NDLSH linking;
  - importing tags from AniList, MangaUpdates or MangaDex, each subject to that
    source's data terms;
  - 原作/翻案 links between 著作 (NCR2018 ch. 43).

  The structure built here must accept all of these without redesign.

- Spoiler handling, and any audience-safe view. Advisories are for the owner's
  reference; a public catalog would be a separate application.

## Impact

- **Schema:** rewritten as one baseline migration,
  `supabase/migrations/<timestamp>_baseline.sql`. There is no deployed data, so
  no rename migrations are needed (ADR-001 is pre-release). `manga.sql` is
  regenerated from it.
- **`scripts/migrate-publishers.py`, `scripts/migrate-stores.py`:** update to
  the new table and column names.
- **ADR-001:** amend these sections:
  - §1: the hierarchy gains 表現形.
  - §2: volume contents become 内容細目 entries.
  - §3.
  - §6: credits per level, with NCR2018 roles.
  - §7: pseudonyms become the name as credited.
  - §9: language moves to 表現形.
  - §12.
  - §14: magazine issues become 巻 under a magazine's 表現形, with contents
    entries. Draft ADR-004, "NCR2018 as the naming authority for material
    taxonomy", with status Proposed.
- **`docs/domain/glossary.md`:** fill the rows marked S and N above. Replace the
  secondary NCR2018 sources with the JLA-published text.
- **New:** `supabase/` (migrations, pgTAP tests, minimal config), mise tasks to
  run the tests and regenerate `manga.sql`, and the pinned test image
  `supabase/postgres:17.12.0.006`, which has pgTAP and ICU (verified
  2026-12-05).
- **CLAUDE.md:** the schema load-test command changes to the harness, and the
  logotype convention changes from `bytea` to Storage, as 結合商標.

Relies on: ADR-001, ADR-002, ADR-003; `docs/domain/glossary.md`,
`bibliographic-data.md`, and `identifiers.md`.
