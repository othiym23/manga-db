# Design: airtable-loaders

**Change:** `airtable-loaders` (ADR-003 roadmap step 3). **Spec:**
`proposal.md`, `specs/ingestion/airtable-loaders/spec.md`,
`specs/catalog/collection-model/spec.md`. The spec deltas are the authority;
this document says how to meet them.

## Intent

Get the owner's Airtable catalog into 漫画女神 before the trip (around
2026-12-25), so the app can show the to-purchase list, answer "do I own this?"
from a scanned ISBN, and give the step-4 discovery worker series to watch.
Airtable stays the source of truth until a later cutover, so the loaders run
repeatedly. Meanwhile the owner starts editing in the app (marking purchases,
triaging), and those edits must survive every re-run.

**Goals:** the five catalog tables plus 書籍 loaded faithfully; covers and label
marks in Storage; as many ISBNs as can be recovered safely; every judgement call
the loader makes listed for the owner.

**Non-goals:** see the proposal (電子単行本, 同人誌, magazines, purchases,
cutover, #14, #25, #29).

**Anti-goals:** a wrong ISBN (it makes the in-store check lie: worse than no
ISBN); overwriting something the owner fixed in the app; a run that "succeeds"
while skipping records silently.

## Findings that shaped the design (Airtable census, 2026-12-06)

- **Source size:** 2,109 紙単行本, 54 書籍, 531 作品, 552 著者. The Airtable
  schema is unchanged since 2026-12-04.
- **Data quality:**
  - Every 紙単行本 has a 巻次; 14 are fractional (8.5, 0.1). One 書籍 has
    no 巻数.
  - Every 著者 has a katakana ヨミ and a romaji name.
- **`duplicate` records** (29):
  - 13 have a twin (same 作品, 巻次 and レーベル): true doubles.
  - 16 don't: editions the owner keeps after a later one replaced them (the old
    VIZ _Maison Ikkoku_, superseded by the Collector's Edition).
- **Edition-in-name 作品:** three, and none has its original 作品 in Airtable:
  花とみつばち（小学館完全版）, ストップ！！ひばりくん！（初学館完全版） (初学館 is
  probably a typo for 小学館), レッド：1969~1972（新装版）.
- **A 作品 with both formats:** one 作品 links both manga and LN volumes:
  とんがり帽子のアトリエ, whose two 書籍 are novelizations (青い鳥文庫).
- **A collection filed as a 作品:** 「Japanese-English Bilingual Books」 is a
  collection whose books are separate works. The owner will make each book its
  own 作品, linked to the existing インプリント of that name.
- **NDL Search OpenSearch, live reply of 2026-12-06** (title ダンダダン,
  publisher
  集英社):
  - 29 hits.
  - The volume is sometimes only in `dc:title` (`ダンダダン 27`, no
    `dcndl:volume`), sometimes in `dcndl:volume` with a bare title.
  - ISBNs appear hyphenated and plain, typed `dcndl:ISBN` and `dcndl:ISBN13`.
  - Spin-offs share the title prefix (ダンダダンダイズカン).
  - Pre-publication records are included (issued 2027-01-04).
  - The first request got HTTP 429 (同時アクセス数の上限), the second timed out,
    and the third succeeded.

## Approaches considered (how load state is kept)

- **A. Ledger in `data/id-maps/` JSON files.** This extends today's pattern and
  needs no schema change. It lives only on the owner's Mac: lose the files, or
  run elsewhere, and every row looks new or edited. Rejected.
- **B. Ledger tables in the database, with a snapshot of what was written
  (chosen by the owner).** It travels with the database (nightly backups,
  restores, any machine). "Edited" means the row's current values differ from
  the snapshot, which ignores no-op saves and the loader's own ISBN writes.
- **C. B without snapshots, comparing `modified_at`.** Rejected: any touch (the
  NDL step setting an ISBN, an app save with no change) would read as an owner
  edit and freeze the row.

## Decisions

### 1. Load ledger (`ingest` schema)

Two tables in a new schema `ingest`. PostgREST exposes only `public`
(`PGRST_DB_SCHEMAS: public`), so the ledger is invisible to the API. There are
no grants to `anon`, `authenticated` or `discovery_worker`; the loaders run as
`postgres`.

- `ingest.load_target`: one row per database row a loader wrote.
  - Key: `(target_table, target_key)`, where `target_key` is the row's primary
    key as `jsonb`, because some targets have composite keys (`edition_run`).
  - `from_source jsonb NOT NULL`: the values Airtable gave for the columns the
    loader manages, as of the last load.
  - `written jsonb NOT NULL`: the values the loaders last wrote to those columns
    (Airtable's, plus anything a loader step added, such as an NDL ISBN or an
    access point).
  - `written_at timestamptz`.
- `ingest.load_source`: which Airtable record produced which target.
  - Natural key: `(source_table, source_record, target_table, part)`.
  - `part` tells apart several rows of one table from one record (for example
    one credit per linked 著者), and is `''` otherwise.
  - Foreign key to `load_target`.
  - Two twin 紙単行本 records point at the same 巻 and 体現形, so sources and
    targets are split into two tables to stay BCNF (ADR-006).

**Rules:**

- **Edit detection:** a target is "edited" when any column in `written` now
  differs from the row's current value (compared as text, NULL-safe), or when
  the row no longer exists. A row deleted in the app counts as edited: it stays
  deleted and is reported, never recreated.
- **Airtable-change detection:** Airtable changed when today's values differ
  from `from_source`. Comparing against `from_source`, not `written`, is what
  stops a later load from erasing an NDL ISBN.
- **What a run does to each row:**
  - Edited rows are kept and reported.
  - Unedited rows whose Airtable values changed are updated column by column,
    except that an empty Airtable value never overwrites a value a loader step
    set (an NDL ISBN, an access point). Both snapshots are replaced.
  - Unchanged rows are not written at all, which is how a no-change run stays a
    no-op (the spec).
- **NDL and access points:** when the NDL step sets an ISBN, it updates
  `written` in the same transaction. Access points are recorded in `written`
  once assigned and never recomputed, which makes them stable across re-runs.
- **Deletions:** an Airtable record that disappears is reported ("gone from
  Airtable"), never deleted from Postgres.
- **Identity:** each target is tied to its Airtable record through the ledger.
  If a record's 作品, 巻次 or レーベル changes so that it would resolve to a
  different 巻 or 体現形, the loader reports it ("moved in Airtable") and leaves
  the rows alone; the owner decides.
- **Existing tables:** the existing 出版社 and store loaders move onto the
  ledger (resolves #15). Their March 2026 loads went into an earlier local
  database; euterpe has no rows yet, so the first run there just inserts.
- **Schema dump:** `scripts/db/lib.sh` dumps only `public`; it must include
  `ingest` so the ledger is in `manga.sql`.
- **Harness:** the ledger tables follow the schema rules. The harness checks for
  natural keys, `FD:` lines, RESTRICT and the naming rule are extended from
  `public` to `ingest`. The names are English (ADR-008); owner to approve them
  at Gate 2.

### 2. Schema changes in this change

There are two migrations, both through `supabase/migrations/` with pgTAP tests:

- `item_status` gains `superseded`, and the owned set behind 所蔵 includes it
  (the collection-model delta);
- the `ingest` ledger above.

### 3. Mapping rules (beyond what the spec states)

- **Copies or merge:** records that resolve to the same 体現形 are copies when
  they share an ISBN or have the same title (the tote-bag bundle of
  気になってる人が男じゃなかった４ is a copy). Otherwise they are a merge, and
  the run fails (the spec). Today that catches three Airtable 巻次 typos for the
  owner to fix: ゆるキャン△アンソロジーコミック１/２ (both
  0), 深夜食堂２４–２７ (all 24), 藤本タツキ短編集 17−21/22−26 (both 1).
- **The owned set** (`purchased`, `shelved`, `boxed`, `stored`, `superseded`) is
  written out today in four places: `edition_run_holdings`, `content_coverage`,
  `contents_unknown` and `duplicate_content()`. The `superseded` migration
  defines it once (a function or a domain constant) and uses it in all four.

- **Load order:** 出版社 → レーベル (シリーズ, 結合商標) → 著者 (個人) → 作品
  (著作, 表現形, edition_run, discovery_source) → 紙単行本 and 書籍 (巻, 体現形,
  個別資料, 体現形_シリーズ, 関連, 書影). Covers and marks upload during their
  record's table. The NDL lookup is a separate, later command.
- **Twins:** when records share a 体現形, the non-`duplicate` record's values
  (URLs, 発行元表記, dates, cover) go on it; if the records disagree on any of
  them, the disagreement goes on the review list.
- **Access points** (NCR2018 §22.1 shape, made mechanical):
  - 個人: `優先名称`.
  - 著作: `<first creator's 個人 access point>. <title>`, or the title alone
    when there is no creator. "First creator" means the first 著者 linked on
    the 作品's lowest-numbered volume (ties broken by Airtable record ID), so
    the 作品 step reads volume data ahead of the volume step.
  - 表現形: `<著作 access point>. <language>`, using `日本語`, `英語` and so on.
  - Collisions add a space and `(2)`, `(3)`, … in load order.
- **英語 表現形:**
  - Created when a 作品 has `licensed?` or any volume on a non-Japanese
    出版社's レーベル.
  - Title from `licensed title`. 既刊 from `英語版既刊`.
  - The American publisher is a 体現形 attribute, taken from each volume's
    レーベル.
- **体現形 fields:**
  - `出版社_id` is the レーベル's (or インプリント's) 出版社.
  - `出版者` (as printed) comes from `発行元表記` when present.
  - `amazon_url` and `publisher_url` are taken as they are.
  - `release_date` comes from `release date` or `publish date`.
  - `キャリア種別` is `冊子`; `成年コミック` is false.
  - `版表示` is `通常版`, unless the volume title has a parenthesized edition
    statement: （特装版） → `特装版` (宝石の国１３ is the one case today).
  - The 体現形 is a member of its レーベル's シリーズ, with no シリーズ内番号.
- **巻 edition type:**
  - 紙単行本: 単行本, unless the 作品's title or the volume's title carries a
    parenthesized edition (（ワイド版）: the ten めぞん一刻 volumes), or the
    volume title names an English edition in the config's edition table. That
    table starts with one entry: "Collector's Edition" on 作品 めぞん一刻 →
    ワイド版. The owner's reasoning: the VIZ Collector's Edition matches the
    Shogakukan ワイド版 in size, page count and color, restores cut content, and
    differs only in publisher and language. It is matched as the exact phrase,
    not "Collector": _Collectors_ (Hakusensha) is a title. An English edition
    name not in the table goes on the review list.
  - 書籍: from a table keyed by インプリント, in a loader config module:
    - 文庫版: Hero Bunko, Sneaker Bunko, 青い鳥文庫, and ASCII Media Works'
      bunko imprints;
    - everything else: 単行本. A trade-format novel is 単行本 (発行形態 code 0);
      its 判型 is not in Airtable and is not loaded.
- **巻次:**
  - The number formatted without a trailing `.0`: `3`, `8.5`.
  - A record with none (a single-volume work) gets `1`, a documented local
    convention.
  - An issue is filed to revisit 巻次 for single-volume works.
- **`duplicate`:**
  - With a twin: copy 2 of the twin's 体現形, keeping `duplicate`.
  - Without: its own 体現形, `superseded`.
  - Both kinds are listed in the report, because the twin test is a heuristic.
- **Novelizations:**
  - A 書籍 whose 作品 also has 紙単行本 becomes its own 著作 (title from the
    書籍 title, 巻 numbers removed), not a 表現形 of the manga.
  - The schema has no work-to-work relation yet; an issue is filed for it.
- **個別資料:**
  - `purchase_date` comes from the `購入日 (from purchase)` lookup when there is
    one.
  - `read_status` follows the spec's mapping; 書籍 load as `unread`.

### 4. ISBN recovery

- **From URLs:**
  - Amazon `/dp/<ASIN>`: accept it if it is a valid ISBN-10 (check digit), then
    convert to ISBN-13.
  - Publisher URL: the first 13-digit run starting 978 or 979 that passes
    `isbn13_is_valid`.
  - Normalize with the same rules as the database's `isbn_normalize`, and test
    against it.
- **NDL lookup** (`load:isbn`, separate from the load):
  - **Query:** OpenSearch, `title=<著作 title>&publisher=<出版社 native_name>`,
    `cnt=50`, paged until exhausted.
  - **Order:** `want` and `queued` volumes first, then the rest.
  - **Candidates:** NFKC-normalize titles and strip spaces. A candidate's volume
    is `dcndl:volume`, or else a trailing number in `dc:title` after the
    著作 title. A candidate matches when its remaining title equals the 著作
    title exactly (this excludes spin-offs like ダイズカン), its volume equals
    the 巻次, and the publisher matches. Candidates with no ISBN are dropped.
  - **Decision:** exactly one matching ISBN (after normalization, deduplicating
    `ISBN` and `ISBN13`) that is on no other 体現形 → set it. Anything else →
    review list.
  - **Pacing:**
    - One request at a time, at least 2 s apart.
    - On a 429 or a timeout: back off (10 s, 30 s, 90 s), then leave the volume
      for the next run.
    - Several unanswered requests in a row end the run early with a message; the
      exit status is unaffected (the spec).
  - **Fixtures:** recorded live replies only, captured read-only, starting with
    the 2026-12-06 ダンダダン reply (`~/.claude/rules/live-api-shapes.md`).
    Before building on the parser, capture at least one reply with
    `dcndl:volume`, one with the volume in the title, one 書籍 (light novel),
    and a 429.

### 5. Storage

- **Path:** covers go to `cover_image`, marks to `composite_mark`, at path
  `<row id>/<sha256 of the file>.<ext>`.
- **Duplicates:** a re-run that downloads the same bytes finds the same path and
  skips the upload; it still creates the 書影 or 結合商標 row if that row is
  missing (a table that failed after uploading leaves files without rows).
- **MIME type:** from the attachment's `type`.
- **Expiring URLs:** attachments are downloaded while their table loads, because
  Airtable URLs expire after about 2 hours.
- **Credentials:** uploads go through the Storage API with the service key.
  - Local stack: the stack's own key.
  - euterpe: `SERVICE_ROLE_KEY` from the 1Password item, passed in the
    environment (`~/.claude/rules/secrets-on-command-lines.md`).
  - The API URL comes from the environment too: the tailnet name from the Mac.

### 6. Discovery seeds

- One `publisher_series_page` source per 作品 with a `JP series page`, on its
  Japanese 表現形.
- `needs_jp_egress` is true when the URL's host is on a list kept in the loader
  config. The list starts as the geoblocked hosts in
  `docs/domain/source-access.md` (s-manga.net, melonbooks.co.jp,
  animate-onlineshop.jp), with a comment pointing there.

### 7. Running, reporting, exit status

- **Commands:** `mise run load` runs all tables in order, and
  `mise run load:isbn` runs the NDL step. Both read `LOAD_DSN`, `STORAGE_URL`
  and `STORAGE_SERVICE_KEY` from the environment; Airtable credentials come from
  `.env` as today.
- **Against euterpe:** loads run from the Mac over `deploy:tunnel`, as
  migrations do.
- **Transactions:** one SERIALIZABLE transaction per table, retried on `40001`.
  A failed table stops the run, and later tables don't start. A re-run resumes,
  because finished tables are no-ops.
- **Report:**
  - A CSV per run in `data/review/` (gitignored), one row per item. Columns:
    kind, source table and record, target, detail, candidates, and title (the
    record's Airtable primary field, so an item can be found without its id).
  - Kinds: skipped, merged, unresolved link, kept-edited, gone-from-Airtable,
    unknown credit, duplicate pairing, superseded, edition-from-title, ISBN
    conflict, ISBN review.
  - A count per kind is printed.
- **Exit status:** non-zero on skipped, merged or unresolved unless
  `--allow-skips` is given (the spec). The other kinds are informational.
- **Resolving the review list:** fix it in Airtable (for example, add an Amazon
  URL) or in the app (an app edit survives re-runs). There is no re-import of
  the CSV: lean on purpose.
- **Credentials:** no credential is printed. A test runs a loader with sentinel
  credentials and scans its output and report.

### 8. Code layout

- **Package:** `scripts/load/`, with one module per source table, plus:
  - `ledger.py`: snapshot, compare, write;
  - `isbn.py`: URL recovery;
  - `ndl.py`: the client and matching;
  - `storage.py`;
  - `report.py`;
  - `config.py`: the imprint table and JP-exit hosts.
- **Existing loaders:** `migrate-publishers.py` and `migrate-stores.py` become
  modules of the package.
- **Transforms:** pure functions from Airtable record dicts to row dicts, so
  most of the spec is unit-tested without a database.
- **Database tests:** ledger, re-run and constraint behavior are tested against
  a throwaway `supabase/postgres` container with the migrations applied, as
  `db:test` does. Storage is tested in the stack test.

## Left to the builder

- Module boundaries inside `scripts/load/`.
- The exact CSV column order.
- The NDL title-normalization details beyond NFKC and whitespace.
- How fixtures are stored.
- Whether `load` takes a `--only <table>` flag (useful while developing).

## Owner actions before the first real load

- Split 「Japanese-English Bilingual Books」 into one 作品 per book, linked to
  the インプリント.
- Fix 初学館 → 小学館 if it is a typo.
- #25 (duplicate store and company names): check before loading.
- Fix the three 巻次 typos above.
