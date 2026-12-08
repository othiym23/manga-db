# Proposal: Airtable loaders (ADR-003 roadmap step 3)

## Why

漫画女神 is deployed (step 2), but its database on euterpe is empty. The trip
use cases (ADR-003 Context) need the owner's collection in it: the to-purchase
list by genre, 出版社 and レーベル, an ISBN check that says owned / wanted /
untracked, and followed series for discovery to watch. The owner leaves around
2026-12-25, so this change stays lean to leave time for the workers (step 4) and
the PWA (step 5).

## What Changes

- **Re-runnable loaders** for
  Airtable's 出版社, レーベル, 作品, 著者, 紙単行本 and 書籍 tables (light
  novels and other books), into the NCR2018 model
  (著作 → 表現形 → 巻 → 体現形 → 個別資料), plus covers and label marks into
  Storage. Airtable stays the source of truth until cutover. Each loader reads
  one DSN, so it runs against a local stack or, over `deploy:tunnel`, against
  euterpe.
- **Re-runs never overwrite the owner's edits.** A row changed in Postgres since
  the last load is left alone and listed in the run's report; untouched rows
  take Airtable's current values, and new Airtable records are inserted. The
  existing 出版社 and store loaders adopt the same rule (resolves #15).
- **Every problem fails the run.** A skipped record, an unresolved link or a
  merge on a natural key makes the run exit non-zero unless `--allow-skips` is
  given (resolves #16 for the parent-company pass).
- **書籍 are in scope** (owner, 2026-12-06): few light novels are licensed in
  the US, and the owner is hunting several in Japan. Unlike 紙単行本, a 書籍
  record names its creators' roles (作家 → 著者, 挿絵画家 → 挿絵者) and carries
  no URLs, so its ISBN comes only from the NDL lookup. ADR-003's roadmap is
  amended to move 書籍 from the post-trip list into step 3.
- **ISBN recovery.** ISBNs are taken from Amazon `/dp/` ISBN-10 ASINs and from
  ISBN-13s in publisher URLs (about 1,319 of 2,109 紙単行本). For the rest, and
  for every 書籍, an NDL Search lookup by title, 巻次 and 出版社, `want` and
  `queued` first, accepts only a single unambiguous match; everything else goes
  to a review list the owner resolves by hand. A volume loads with or without an
  ISBN.
- **Mechanical authority data.**
  典拠形アクセス・ポイント for 著作, 表現形 and 個人
  are built mechanically, with a numeric qualifier on collision (#12).
  体現形.版表示 defaults to 通常版 (#13). Airtable's role-less 著者 links load
  as credits with the 関連指示子 `unknown`, and are listed for review (#4).
- **Edition-in-name 作品** (a parenthesized 完全版 or 新装版 at the end of the
  title) load as an edition run: the edition comes off the title and becomes the
  巻's edition type, under the original 著作 if Airtable has one (#4). None of
  the three such records has its original in Airtable today.
- **A `superseded` status** (owner, 2026-12-06). Airtable's `duplicate` covers
  both a true double and an edition the owner keeps after a later one replaced
  it. A `duplicate` with a same-作品, 巻次 and レーベル twin loads as a second
  copy; one without loads as `superseded`, a new 個別資料 status that counts as
  owned.
- **Discovery seeds.** Each 作品's JP series page becomes a `discovery_source`
  (`publisher_series_page`) on its original 表現形, flagged `needs_jp_egress`
  when `docs/domain/source-access.md` records its host as geoblocked, so the
  step-4 worker has sources to watch.

## Capabilities

### New Capabilities

- `ingestion/airtable-loaders`: loading Airtable's catalog tables into the
  schema: what each source record becomes, re-run behavior, ISBN recovery and
  lookup, review reports, covers, discovery seeds, and exit status.

### Modified Capabilities

- `catalog/collection-model`: adds the `superseded` 個別資料 status and counts
  it as owned in 所蔵.

## Non-goals

- 電子単行本, 同人誌, サークル, 雑誌, 号, 掲載, and 購入/小売店 history:
  deferred past the trip (ADR-003). The decimal `last chapter` review queue in
  #4 goes with 電子単行本. Same-day purchase offsets (#14) go with 購入.
- Cutover: switching the source of truth from Airtable to Postgres.
- Splitting creator readings into 姓 and 名, or NCR2018's comma form (#29):
  Airtable's readings carry no separator, so they load as they are. This change
  leaves #29 open.
- The discovery and ISBN-lookup workers themselves (step 4), and any scheduled
  re-check of the review list.
- Deduplicating Airtable's own data: #25 stays an owner check before loading;
  the loaders report merges and fail.

## Impact

- **Code:** new loader scripts under `scripts/`, shared helpers with the
  existing `migrate-publishers.py` and `migrate-stores.py` (whose re-run and
  exit behavior change), tests under `tests/`, and `mise` tasks to run them.
- **Data:** what each load wrote is kept in the database (an `ingest` ledger,
  invisible to the API), so loads work from any machine and survive restores;
  review lists go to `data/review/` (gitignored).
- **External services:** Airtable API (read-only, attachments downloaded within
  the run because their URLs expire after about 2 hours); NDL Search API
  (reachable from the US, `docs/domain/source-access.md`); euterpe's Storage
  through the API.
- **Docs:** ADR-003's roadmap: 書籍 moves from the post-trip list into step 3.
- **Schema:** two migrations: `superseded` added to `item_status` and to the
  owned set, and the `ingest` ledger schema (owner's choice at the design step,
  2026-12-06). Any further schema change comes back to Gate 1.
- **ADRs relied on:** ADR-001 (§1 hierarchy, §4 doujinshi exclusion), ADR-003
  (roadmap step 3, §5, §8), ADR-006 (natural keys, no NULL relationships),
  ADR-007 (SERIALIZABLE, retry on `40001`), ADR-008 (names).
- **Domain docs relied on:** `docs/domain/identifiers.md` (ISBN, ASIN),
  `docs/domain/bibliographic-data.md` (NDL, readings),
  `docs/domain/source-access.md` (geoblocking), `docs/domain/glossary.md`.
- **Japanese identifiers:** none new. The loaders use existing schema names
  (典拠形アクセス・ポイント, 版表示, 関連指示子, all with glossary rows).
- **Issues:** resolves #4 (the 作品 mapping and credit review parts), #12, #13,
  #15 and #16; leaves #14, #25 and #29 open.
