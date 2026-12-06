# Design: adopt-ncr2018-collection-model

Status: Gate 2 approved by the owner, 2026-12-05, with ADR-004 and ADR-005.

## Intent

Rewrite the schema so that 漫画女神 can be loaded from Airtable and used for
manga shopping in Japan from about 2026-12-25. On the trip the owner will filter
the want list by genre or audience (百合 above all), then by 出版社, then
by シリーズ (shown as レーベル); scan or type an ISBN to see whether a volume is
owned; and triage newly discovered volumes. The schema also has to be a credible
portfolio piece: NCR2018 terminology, real identifiers, provenance on every
classification label.

The proposal and the seven spec deltas say _what_. This document says _how_, and
records the choices made in the design conversation.

## Goals

- Every `#### Scenario:` in the spec deltas is enforced by the schema and
  covered by a pgTAP test.
- The schema loads on `supabase/postgres:17.12.0.006`, the image euterpe will
  run, and is served by PostgREST with Japanese identifiers.
- The Airtable loaders (next change) have a column for every field they must
  carry, and nothing they would have to invent.
- The pre-trip data-entry burden stays small: setting classification defaults on
  a handful of シリーズ makes the 百合 filter useful.

## Non-goals

- Loaders, Supabase deployment on euterpe, discovery workers and the PWA. They
  are later changes (ADR-003 roadmap items 2–5).
- The deferred domains listed in the proposal (stories and 掲載, doujinshi,
  サークル, events, scanlations, 雑誌 and 号, devices, shipping). Their tables
  keep their current names and get their foreign keys re-pointed.
- Magazine relationships. A magazine relates to chapters (NCR2018 C.1.1.3, 上位
  / 下位 著作), not to a シリーズ; it arrives with the 掲載 domain.
- Content advisories, term mappings between vocabularies, and automated contents
  population (issue #3). The design leaves room for them.

## Anti-goals

- Invented Japanese identifiers. A name without a sourced glossary row stays
  English (CLAUDE.md, ADR-004).
- Triggers where a declarative constraint can do the job. Triggers are allowed
  only where noted below.
- Anything that makes the app depend on Supabase Auth. The tailnet is the access
  boundary (ADR-003).

## Constraints

- **Time.** The schema change has to finish early in the three weeks, because
  four more changes depend on it.
- **Runtime.** Postgres 17 in `supabase/postgres`, PostgREST, Storage and
  imgproxy on euterpe (ADR-003 §1). Memory there is limited, but the data is
  small (about 3,000 items).
- **Verified on 2026-12-05** with a throwaway spike against
  `supabase/postgres:17.12.0.006` and `postgrest/postgrest:v16.7`:
  - ICU is present. A collation `und-u-kn` sorts `3, 25, 25.2, 25.10, 26`, and
    `巻次=gte.2` returns `10`. This answers issue #1.
  - pgTAP 1.3.3 is available as an extension.
  - Kanji table and column names work through PostgREST: raw and percent-encoded
    paths, `like` filters, embedded resources (`巻(巻次,isbn)`), ordering.
    Supabase's type generator (`postgres-meta` v0.91.0) emits them, and the
    output passes `tsc --strict`.

## Approaches considered

### Where the schema lives

| Option                                                             | Trade-off                                                                                               | Outcome    |
| ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- | ---------- |
| Keep a hand-written `manga.sql` as the source                      | Simplest today. The first change after real data is loaded would need a migration system mid-trip-prep. | Rejected   |
| **Supabase CLI layout**: `supabase/migrations/`, `supabase/tests/` | `supabase db push --remote=<url>` applies and records migrations on euterpe; pgTAP runs through `psql`. | **Chosen** |
| dbmate or sqitch, with pg_prove in Docker                          | Neutral, but a second tool that duplicates what the Supabase CLI does.                                  | Rejected   |

Only the CLI's `db push` is used, not its local stack (`supabase start`) or
`supabase test db`. Checked 2026-12-05: CLI 3.5.0 targets a database URL with
`--remote=<url>` (there is no `--db-url`); `supabase/postgres:17.12.0.006` has
`psql` and `pg_dump` but no `pg_prove` or Perl. pgTAP 1.3.3's `finish(true)`
raises when any assertion fails, so `psql -v ON_ERROR_STOP=1` exits non-zero
(exit 3 in the check).

`manga.sql` stays at the repository root as a **generated snapshot**:
`pg_dump --schema-only` of a database with every migration applied, with a
"generated, do not edit" header. A test fails when the checked-in snapshot
differs from a fresh dump. Because `pg_dump` drops `--` comments, ADR references
are written as `COMMENT ON … IS '… (ADR-NNN §N)'`. They survive the dump and
appear as descriptions in PostgREST's OpenAPI output and the generated types.
Recorded in ADR-005.

### A row that points at one of several tables

Credits (→ 著作, 表現形 or 体現形), contents entries (three kinds) and
classification assignments (→ 著作 or 巻).

| Option                                                   | Trade-off                                                                              | Outcome    |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------- | ---------- |
| **Nullable FKs with `CHECK (num_nonnulls(...) = 1)`**    | Real FKs, easy to query through PostgREST, same pattern as ADR-001 §4 (`items`).       | **Chosen** |
| One table per target (`著作_credit`, `表現形_credit`, …) | Simple tables, but "works by X" becomes a union and every rule is written three times. | Rejected   |
| A supertype table that all targets share an ID with      | Elegant, but adds a join to everything for a 3,000-item collection.                    | Rejected   |

### Owner decisions from the design conversation

- **書籍 (light novels) join the main model** (option A). A light novel is a
  著作 whose 著作の形式 is a novel term. 書籍's 作家 becomes a 著者 credit on
  the 著作, and its 挿絵画家 becomes a 挿絵者 credit on the 表現形. No new
  tables.
- **シリーズ defaults apply to any role, combined by union and exclusion**
  (option 1). A 著作's effective terms are the defaults of every シリーズ its
  体現形 are issued under, plus its direct inclusions, minus its direct
  exclusions. A 巻 takes its 著作's effective terms, plus and minus its own. The
  alternative, a per-role "replace or add" rule, was rejected because it still
  needs exclusions and makes behaviour depend on the role.
- **The trade's レーベル is NCR2018's シリーズ** (§2.10: 「シリーズは、記述対象
  より上位の書誌レベルに位置する体現形である」). NDL records manga this way:
  「電撃コミックスNEXT ; N295-01」 as `dcndl:seriesTitle`, with its reading. The
  table is シリーズ; the UI label is レーベル.
- **Airtable's `imprint name` is dropped.** `spine text` is the シリーズ name as
  printed. `associated magazine` (set on a few rows) is appended to the
  シリーズ notes.
- **Marks (結合商標, the owner's "logotypes") migrate, several per シリーズ.**
  They are the owner's main aid for finding a volume on a shelf, especially
  where stores intermingle シリーズ
  (KADOKAWA, 電撃大王). One シリーズ can have several (百合姫コミックス has more
  than one), and a 体現形 can record which one it bears.

## Design

### Repository layout and commands

```text
supabase/
  config.toml                         # minimal; only what db push needs
  migrations/<timestamp>_<capability>.sql # one file per capability (plan.md)
  tests/*.test.sql                    # pgTAP, one file per capability
manga.sql                             # generated snapshot (ADR-005)
scripts/seed/terms.toml               # owner's personal vocabulary terms (loaded by the loader)
```

### Repository tasks (spec `tooling/repo-tasks`)

**Built first,** before any schema work, so that every later task ends with a
clean `check`.

The owner asked for a task orchestrator like euterpe-tools' justfile, or mise if
it can do everything that justfile does. A test on 2026-12-05 (mise 2026.12.3)
showed that mise tasks support multi-line bash recipes, positional arguments
with defaults, flags, shared variables and task dependencies, which covers every
pattern in that justfile. **Decision: tasks live in `mise.toml`**, next to the
tool versions they use, so tasks never need a `mise exec` wrapper. Rejected: a
justfile that dispatches to mise tasks, which would be a second file holding the
same list.

| Task      | Does                                                                                                                                              |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `format`  | prettier `--write` on all Markdown; `ruff format` on Python.                                                                                      |
| `check`   | prettier `--check`; markdownlint-cli2 (prettier-compatible rule set); `openspec validate --all --strict`; `ruff check` and `ruff format --check`. |
| `db:test` | Start a throwaway `supabase/postgres:17.12.0.006`, apply the migrations, run the pgTAP suite and the snapshot check, remove the container.        |
| `db:dump` | Regenerate `manga.sql` from the same kind of container.                                                                                           |

- Tools are pinned in `mise.toml`: prettier, markdownlint-cli2, the OpenSpec
  CLI, the Supabase CLI. ruff moves from the runtime dependencies to a uv dev
  group.
- Excluded from formatting and linting, with each exclusion listed in the
  config: the generated `.claude/skills/openspec-*` and `.claude/commands/opsx/`
  files. `docs/archived/` and `docs/plans/` are pre-workflow references; they
  are formatted and linted like everything else unless a rule cannot be met
  without changing their content, in which case the exclusion is listed.
- All existing Markdown is brought to a clean `check` in the same task.
- SQL linting (sqlfluff, per `.sqlfluff`) joins `check` once the first migration
  exists.
- CLAUDE.md's Commands section is rewritten around these tasks.

### Naming

- Tables and columns use glossary names where a sourced row exists, otherwise
  English snake_case. New glossary rows this change needs: 個人, シリーズ, and
  the NCR2018 role terms (sources in the proposal's identifier table).
- Primary keys are `id`. Foreign keys are `<referenced table>_id`, for example
  `著作_id`, `シリーズ_id`. PostgREST embeds by constraint, so these names are
  only for readers.
- Comments that cite ADRs use `COMMENT ON`.

### Collection hierarchy (spec `catalog/collection-model`)

| Table                    | Key columns and constraints                                                                                                                                                                                                                                                                                                         |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 著作                     | title, ヨミ (katakana CHECK), 連載状況 (enum, default 連載中), notes.                                                                                                                                                                                                                                                               |
| 表現形                   | `著作_id`, language, `is_original` (partial unique index: at most one original per 著作), title and ヨミ in that language (the licensed title for an English 表現形).                                                                                                                                                               |
| `edition_run`            | (`表現形_id`, `edition_type`) primary key, 既刊 (nullable integer). One row per run: the regular tankōbon, the 文庫版, and so on.                                                                                                                                                                                                   |
| 巻                       | `表現形_id`, `edition_type` (composite FK → `edition_run`), 巻次 (`text COLLATE natural_sort`), unique (表現形_id, edition_type, 巻次).                                                                                                                                                                                             |
| 体現形                   | `巻_id`, キャリア種別 (enum: 冊子, オンライン資料), `isbn` (unique; regex plus a check-digit function), 出版者, 頒布者 (as printed), `出版社_id` (NOT NULL), 成年コミック (boolean). Covers are rows in 書影 (renamed `release_covers`: variant covers, Storage path); `書影.is_main` flags the main cover, at most one per 体現形. |
| 個別資料                 | `体現形_id` or `doujinshi_id` (exactly one), status (enum), `read_status`, acquisition fields carried from `items`.                                                                                                                                                                                                                 |
| 出版社                   | as today, renamed.                                                                                                                                                                                                                                                                                                                  |
| シリーズ                 | `出版社_id`, name (spine text, as printed), ヨミ, notes. Unique (出版社_id, name).                                                                                                                                                                                                                                                  |
| 結合商標                 | `シリーズ_id` or `出版社_id` (exactly one), Storage path, mime type, description, display order.                                                                                                                                                                                                                                    |
| `体現形_シリーズ`        | `体現形_id` (primary key), `シリーズ_id`, シリーズ内番号 (as printed). A row means a シリーズ is printed; no row means none is.                                                                                                                                                                                                     |
| `体現形_シリーズ_review` | `体現形_id` (primary key): the owner doesn't yet know whether a シリーズ is printed.                                                                                                                                                                                                                                                |
| `体現形_結合商標`        | `体現形_id` (primary key), `結合商標_id`: the mark this 体現形 bears, when recorded.                                                                                                                                                                                                                                                |

- `natural_sort` is
  `CREATE COLLATION natural_sort (provider = icu, locale = 'und-u-kn')`.
- 所持 is derived per run: a view counts 巻 with a 個別資料 in an owned status
  (purchased, shelved, boxed, stored), next to the run's 既刊.
- The loader puts Airtable's 日本版既刊 and 英語版既刊 on the regular run of the
  ja and en 表現形.
- 紙単行本 and 電子単行本 are views over 体現形 joined to 巻, 表現形, 著作 and
  シリーズ, filtered on キャリア種別.
- A view `体現形_effective_結合商標` gives each 体現形 its mark: the recorded
  one; else its シリーズ's first by display order; else, with no シリーズ, its
  出版社's first.
- **What 体現形.出版社_id means.** The house the volume's シリーズ belongs to
  now (or, with no シリーズ, the house that publishes it now), not the one
  printed at the time; 出版者 keeps the printed name. A label that survived a
  merger (MFコミックス) is then one row, with its marks and defaults together.
  Re-filing labels by historical company is left to the deferred publisher work
  (ADR-001 §8's "filing parent").
- **No nulls for missing relationships** (ADR-006). A 体現形's シリーズ and its
  recorded mark live in side tables rather than nullable columns. Cross-table
  rules are enforced by triggers, chosen over composite foreign keys so that no
  table repeats 出版社:
  - `体現形_シリーズ`: the シリーズ's 出版社 equals the 体現形's, and the
    体現形 has no `体現形_シリーズ_review` row.
  - `体現形_シリーズ_review`: the 体現形 has no `体現形_シリーズ` row.
  - `体現形_結合商標`: the mark belongs to the 体現形's シリーズ, or, with no
    シリーズ, to its 出版社.
  - Updates to `体現形.出版社_id` or `シリーズ.出版社_id` re-check the above.
  - Deleting a `体現形_シリーズ` row is rejected while the 体現形 records a mark
    of that シリーズ in `体現形_結合商標`.
- **Deleting a side-table row states a fact** ("no シリーズ is printed"), so
  changing a 体現形's シリーズ is an UPDATE of its `体現形_シリーズ` row, never
  a delete followed by an insert. Clients that must do both do them in one
  transaction.
- ISBN lookup is a view or SQL function exposed through PostgREST that returns,
  for an ISBN, the 体現形 with its 巻次, シリーズ, 出版社, 個別資料 statuses,
  and the duplicate-content result from the contents section.

#### 結合商標 storage

結合商標 images go in a Supabase Storage bucket, referenced by path, like 書影.
This **changes the CLAUDE.md convention** that logotypes (now 結合商標) are
`bytea`. The Airtable census found 129 images totalling 40 MB, mostly JPEG
photos of spines up to 1 MB, not small blobs. In `bytea` they would travel
base64-encoded inside JSON and could not be cached by the PWA's service worker.
From Storage they are plain HTTP resources, and imgproxy can serve shelf-sized
thumbnails. CLAUDE.md and ADR-001 are amended in this change.

### Credits (spec `catalog/credits`)

- `関連指示子` (relationship designator, NCR2018 appendix C.2): primary key
  (name, level), plus source and optional JPO-ONIX
  著者区分 code. Level is an enum (著作, 表現形, 体現形). Seeded in the
  migration: 著者, 美術制作者, 編纂者 at 著作; 訳者, 編者, 挿絵者, レタラー at
  表現形; 装丁者 at 体現形; `unknown` at each level.
- `関連` (NCR2018 ch. 44): `個人_id`, 関連指示子 name, `著作_id` / `表現形_id` /
  `体現形_id` (exactly one), a generated `level` column computed from which
  target is set, a composite FK (関連指示子 name, level) → `関連指示子`,
  `credited_name`, notes. The composite FK rejects a role used at the wrong
  level. One `UNIQUE NULLS NOT DISTINCT` key over (個人, 関連指示子, and the
  three targets) enforces "same 個人, target and role at most once". No column
  for 巻 exists, so a direct volume credit cannot be written.
- Derived volume credits: a view unions credits from the 巻's own 著作, the 著作
  of its contents entries, its 表現形 and its 体現形, with a `came_from` column.
- Works by a 個人: a view of credits joined to the 巻 that contain each 著作,
  directly or through contents entries.
- `volume_creator` and `volume_story` are dropped. `story_creator` and `stories`
  remain in the deferred domain.

### Contents (spec `catalog/contents`)

`内容細目` (one row per entry, DC-NDL 2-29): `巻_id`, `position` (unique per 巻,
`DEFERRABLE` so entries can be reordered in one transaction), `著作_id`,
`first_chapter`, `last_chapter` (numeric), `contents_type_統制語_id`, title,
notes.

- Kind is decided by which columns are set, enforced by one CHECK:
  - chapter range: both chapter numbers, no contents type, first ≤ last;
  - whole work: `著作_id`, no chapter numbers, no contents type;
  - extra: contents type, no chapter numbers, a title (optional only for
    apparatus).
- For a chapter range or an extra, a missing `著作_id` defaults to the 巻's
  own 著作. This needs a `BEFORE INSERT` trigger, because a column default
  cannot read another table. The same trigger rejects a unique-content extra
  with no title, since whether a type is apparatus lives on 統制語.
- Chapter numbers are whole numbers (owner decision, 2026-12-05). Decimal
  chapters (`9.5`, `10.10`) are extras titled with their number as printed;
  serialization parts (`5.1`–`5.3`) are recorded as their whole chapter. The
  columns are `numeric` with
  `CHECK (first_chapter = trunc(first_chapter) AND last_chapter = trunc(last_chapter))`
  rather than `integer`, because assigning `9.5` to an `integer` column rounds
  it silently instead of failing. A function `chapter_range(内容細目)`
  (computed, not stored: ADR-006 §1) returns `[first, last]`, which Postgres
  stores as `[first, last + 1)`, so 1–9 and 10–18 merge in `range_agg`.
- Extras are matched across editions and collections by (`著作_id`, title).
  Extras printed under different titles match only after the owner retitles one.
- Contents types are terms in a vocabulary whose role is contents type, carrying
  a `counts_as_content` flag (unique content versus apparatus). The FK must
  reach only terms of that role: `統制語` carries its vocabulary's role (copied
  under a composite FK to `vocabulary (id, role)`), and `内容細目` has a
  generated constant role column with a composite FK to `term (id, role)`.
  `unclassified` is seeded and counts as content.
- Coverage per (著作, language): `range_agg(chapter_range)` over entries in
  owned 巻, plus whole works and unique-content extras owned. Gaps: the
  `range_agg` of every entry in any known 巻 of that 著作, **in any language**,
  minus the owned multirange in that language (spec: "Languages are separate").
  A 著作's coverage is complete in a language when it has no gaps
  there; 既刊 plays no part.
- Duplicate-content check: given a 体現形, its entries that are already covered
  by owned content in another 巻.
- Fallback: when a 巻 has no entries, coverage falls back to numbered 所持.
- 付録: a link from a bonus 体現形 to the 体現形 it accompanied (NCR2018 C.1.1.4
  / C.1.3.4); the bonus has its own 個別資料. A bonus booklet is its own 巻,
  under the same 表現形, in a separate run with edition type `chapbook` (an
  existing value). So it never counts toward the regular run's 所持, while its
  contents (bonus chapters, 描き下ろし) count toward content coverage, which is
  what the owner collects for.

### Classification (spec `catalog/classification`)

Names: `vocabulary` stays English (no codified general term). A term
is 統制語 and applying one is 付与 (NDL's classification page and genre/form
manual); the import source is 出典 (NCR2018 §43.5).

- `vocabulary`: name, maintainer, authority level (enum: standard, platform,
  personal), source URL, version, retrieval date, role (enum: 対象利用者,
  著作の形式, contents type; extensible).
- `統制語`: `vocabulary_id`, role (copied, see above), label (unique per
  vocabulary), external identifier, definition.
- `付与`: `統制語_id`, `著作_id` or `巻_id` (exactly one), source (enum: owner,
  import), 出典 (the import source's name), retrieval date (CHECK: required for
  imports), `excluded` boolean, note, created_at. Unique (統制語, target,
  source). Room for later: an advisory degree and note.
- `シリーズ_統制語`: (`シリーズ_id`, `統制語_id`), unique: a シリーズ's default
  terms.
- Effective terms: views `著作_effective_統制語` and `巻_effective_統制語` that
  return each term with `origin` (direct or inherited) and, if inherited, the
  `シリーズ_id`. They implement union-and-exclusion as specified. Where an owner
  assignment and an import assignment disagree about a term on the same target,
  only the owner's is applied.
- Filter chain: a view of wanted 個別資料 with their effective terms, 出版社 and
  シリーズ, filterable through PostgREST.
- Seed data: the migration seeds the vocabularies and terms that constraints
  depend on (contents types including `unclassified`). The owner's personal
  terms (audience: 少年, 少女, 青年, 女性, 児童; genre and form: 百合, BL,
  4コマ) live in `scripts/seed/terms.toml` and are loaded with the data, so
  editing them needs no migration.
- 連載状況: enum (連載中, 完結, 打ち切り, 休載), default 連載中.

### Store layout (spec `catalog/store-layout`)

`小売店_section`: `小売店_id`, floor label, name, display order, unique
(小売店_id, floor label, name). `section_統制語` and `section_シリーズ` list the
terms and シリーズ found in it. A view matches wanted 著作 to sections through
their effective terms or their 体現形's シリーズ. A wanted copy matches a
section's シリーズ when any 体現形 of the wanted copy's 巻 with the
same 版表示 is in that シリーズ: the owner wants complete content in a congruent
edition, and printing, ISBN, label and publisher do not matter (owner decision
2026-12-05). 特装版 and 通常版 stay apart by
版表示; 新装版 and 愛蔵版 are other 巻.

### Discovery bookkeeping (spec `catalog/discovery-bookkeeping`)

- `discovery_source`: `表現形_id`, kind, locator, enabled, `last_checked_at`,
  `needs_jp_egress`. Unique (表現形_id, kind, locator).
- `seen_identifier`: source kind, identifier, first seen, source. Unique (source
  kind, identifier), so openBD and NDL can each record the same ISBN.
- Discovered rows are marked by **who inserts them**, not by a column. Workers
  connect as a `discovery_worker` role. A row-level-security policy on
  個別資料 `FOR INSERT TO discovery_worker WITH CHECK (status = 'pending')`
  enforces the rule; the role has no UPDATE on status. The owner's own edits are
  unaffected. Rejected: a `source` column with a CHECK, because a CHECK cannot
  tell an insert from a later update.
- Works with 連載状況 完結 or 打ち切り are excluded by the view that lists due
  sources.

### Security

The anon-role grants are the security boundary (ADR-003), but they belong to the
deployment change, which knows the PWA's write surface. This change creates only
`discovery_worker`, its grants, and the insert policy above, because the
discovery spec needs them. Enabling row-level security on 個別資料 means the
deployment change must add policies for `anon`; until then `anon` has no access.
pgTAP tests assert the `discovery_worker` grants and policy.

### Existing tables

| Today                                                  | After this change                                                                                            |
| ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| `series_titles`                                        | Kept as the 著作's variant titles, re-pointed to 著作. The deferred `series_scanlations` keeps its FK to it. |
| `volume_titles`                                        | Kept, re-pointed to 巻.                                                                                      |
| `series_publisher`                                     | Dropped. Each 体現形 links its 出版社 directly; its series URL becomes a `discovery_source` locator.         |
| `release_covers`                                       | Renamed 書影, re-pointed to 体現形; Storage paths.                                                           |
| `physical_release_details`, `digital_release_details`  | Re-pointed to 体現形.                                                                                        |
| `physical_item_details`, `digital_item_details`        | Re-pointed to 個別資料.                                                                                      |
| `volume_creator`, `volume_story`                       | Dropped (credits and contents replace them).                                                                 |
| `magazine_details`, `stories`, `story_*`, doujinshi, … | Deferred domains: names unchanged, FKs re-pointed.                                                           |

### Airtable column mapping

The loader is the next change; this is what the schema must hold.

| Airtable                                                                                                                 | Destination                                                                                                                                                                                                |
| ------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 作品: 原題, 完結, 日本版既刊, 英語版既刊, licensed title, last checked                                                   | 著作 title; 連載状況 (完結 → 完結); 既刊 on the regular run of the ja and en 表現形; en 表現形 title; `discovery_source.last_checked_at`                                                                   |
| 作品: JP series page, US series page                                                                                     | `discovery_source` locators on the ja and en 表現形                                                                                                                                                        |
| 作品: Baka Updates, Notes                                                                                                | 著作 external link column; notes                                                                                                                                                                           |
| 作品: scanlation fields                                                                                                  | deferred scanlations domain, unchanged                                                                                                                                                                     |
| 紙単行本 / 電子単行本 / 書籍                                                                                             | 巻 + 体現形 (キャリア種別 冊子 or オンライン資料) + 個別資料; ISBN recovered from Amazon and publisher URLs; 発行元表記 → 出版者; status and read? → 個別資料                                              |
| 紙単行本 著者, 電子単行本 漫画家/mangaka, 書籍 作家                                                                      | `unknown`-role credits on the 著作 (書籍 作家 → 著者)                                                                                                                                                      |
| 書籍 挿絵画家                                                                                                            | 挿絵者 credit on the 表現形                                                                                                                                                                                |
| 電子単行本 last chapter                                                                                                  | contents entries; decimals become `unclassified` extras (issue #4)                                                                                                                                         |
| 書影, cover                                                                                                              | Storage, a 書影 row per image                                                                                                                                                                              |
| レーベル: spine text, レーベルロゴ, 出版社, web home, Notes                                                              | シリーズ name, 結合商標 rows, `出版社_id`, link, notes (plus associated magazine)                                                                                                                          |
| レーベル rows whose spine text is only a publisher name (`講談社`, `KADOKAWA`, `角川書店`)                               | no シリーズ: their volumes get no `体現形_シリーズ` row, and their images become 結合商標 of that 出版社                                                                                                   |
| 紙単行本 / 電子単行本 / 書籍 出版社 link; volumes with no レーベル                                                       | `体現形.出版社_id`; volumes with a publisher but no レーベル get `体現形_シリーズ_review` rows; volumes with neither are listed in the loader's report and not loaded until the owner supplies a publisher |
| 出版社 rows for houses Kadokawa absorbed (メディアファクトリー, アスキー・メディアワークス, エンターブレイン, 角川書店…) | their レーベル and volumes link to KADOKAWA; the old name stays in each 体現形's 出版者 as printed; the loader reports every remapped row                                                                  |
| Chapter numbers with a decimal part (`9.5`, `10.10`)                                                                     | an extra titled with the number as printed, in the same 著作; parts of one chapter (`5.1`–`5.3`) collapse to chapter 5; the loader reports every converted row                                             |
| レーベル: imprint name; formula, count and rollup fields                                                                 | dropped                                                                                                                                                                                                    |
| 著者: 名前, ヨミ, romaji name, links                                                                                     | 個人                                                                                                                                                                                                       |
| 出版社, 小売店, 購入                                                                                                     | renamed tables, columns as today                                                                                                                                                                           |
| 雑誌, 号, 掲載, 同人誌, サークル                                                                                         | deferred domains, unchanged                                                                                                                                                                                |

Lookup-only fields (`common name for series`, `series name`) and formula, count
and rollup fields are dropped everywhere. Where 電子単行本 has two fields for
the same fact (漫画家/mangaka, imprint publisher/publishers), the loader keeps
the fuller one and reports disagreements.

### Testing

- pgTAP, one file per capability, each test in its own transaction, rolled back.
- Every `#### Scenario:` maps to at least one named test; the mapping goes in
  `tasks.md` and is checked at verify.
- The suite is run once in reverse file order to show it does not depend on
  order (spec `tooling/schema-tests`).
- Kana CHECK regexes are re-checked after every edit (`grep -c u30A0`).

### ADRs

- **[ADR-004](../../../docs/adrs/adr-004-ncr2018-naming-authority.md)** (draft,
  Proposed): NCR2018 as the naming authority for the taxonomy of published
  materials; trade terms only where NCR2018 has none; identifiers stay English
  until a sourced row exists; UI labels may use trade terms (シリーズ shown
  as レーベル).
- **[ADR-005](../../../docs/adrs/adr-005-migrations-and-schema-snapshot.md)**
  (draft, Proposed): migrations are the source of truth; `manga.sql` is a
  generated snapshot checked by a test; ADR references in the schema are
  `COMMENT ON`, not `--` comments.
- **[ADR-006](../../../docs/adrs/adr-006-normalization-and-nulls.md)** (draft,
  Proposed, added after Gate 2): target 3NF/BCNF; a missing entity or
  relationship is decomposed into its own table, never a null; optional
  attributes and exactly-one links stay nullable until a post-trip rework.
- **ADR-001** amendments as listed in the proposal, plus 結合商標 images in
  Storage.

## Left to the builder

- Exact column lists for the renamed deferred-domain tables, beyond re-pointing
  FKs.
- View and function names, and whether ISBN lookup is a view or an RPC function,
  provided PostgREST can call it.
- How `db:test` waits for Postgres to be ready.
- Which language codes the `language` enum keeps (at least `ja` and `en`).
