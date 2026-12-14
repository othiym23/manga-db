# Design: doujinshi

Step 2 of the change (2026-12-13). The scope is the approved proposal (Gate 1,
2026-12-13, with the owner's answers in the comments on #66). The requirements
are the three spec deltas in this folder. This document says how to build them.

**Revised after the owner's Gate 2 answers** (2026-12-13, comment on #66, on
design commit 5643f868):

1. An empty Content rating loads as 成人向け（性）, so the cover stays hidden,
   and the 同人誌 is marked as having an unchecked designation (D13). The app's
   bulk update of ratings (#212) starts from that mark.
2. The stand-ins keep their Japanese names in the data and the key, and carry an
   English display name the PWA can choose (D5).
3. Two records with the same title, first circle and event are different books:
   the loader gives the later ones a stable numeric qualifier (D15).
4. The wanted list is `doujinshi_purchase_list`: 同人誌 and 同人 are treated as
   loanwords, an exception to ADR-008 §5 that ADR-010 records (D9, D20). The
   other English names are approved. The Japanese terms stay `unverified` until
   the owner settles how glossary rows are verified.

## Context

- `同人誌` is a placeholder from the first schema: free-text `circle_name`,
  `event_name` (an FK to a text-keyed `events` table) and `content_rating`, a
  nullable `著作_id`, and no natural key (exempted in `000_harness.test.sql`).
  It is empty on euterpe, and so is `events`.
- `サークル` exists (ADR-009 §5) and is loaded by the サークル step from every
  Airtable サークル record. `個別資料` already has the exclusive FK to 体現形 or
  同人誌 (ADR-001 §4), with copy numbers per 同人誌.
- The loaders write through the ledger (`ledger.apply`, `ingest.load_source`),
  which inserts, refreshes unedited rows, keeps edited ones and reports. It
  never deletes a row that a record stops giving.
- The Airtable 同人誌 table (schema unchanged since 2026-12-04) has 同人誌名,
  サークル (links), 作家 (links), Series (links to 作品), Event (text),
  Publication date, Content rating (`All ages`, `R-18`, `R-15`), Cover, Purchase
  link and Notes. It has no status field, so every record loads as owned (Q1).
- Budget: the core must be implemented in about 3 working days, by about
  2026-12-17, so the shopping PWA (#83) gets a week.

## Goals / Non-Goals

**Goals:** the spec deltas, with the core (D1–D17) implementable in about 3.25
days (see Sizing). Cut line A (D18, D19) is designed now so it can be taken
without another design round.

**Non-goals:** those in the proposal (cut line B, fetching from catalogues or
shops, discovery, app editing). Also:

- No RPC for writing doujinshi. The PWA's editing is #83's design. The schema
  only has to allow the writes it needs (a wanted copy, a circle swap).
- No hiragana-to-katakana folding in the lookup. The PWA can fold before it
  calls.
- No Storage deletion for the four moved records' covers (D17).

## Schema at a glance

One core migration, `20261214000100_doujinshi.sql`. Cut line A adds
`20261214000200_circle_placements.sql` (D18). Names in **bold** are new.

| Object                                | Kind     | Key                                      | Notes                                                                        |
| ------------------------------------- | -------- | ---------------------------------------- | ---------------------------------------------------------------------------- |
| `同人誌`                              | table    | `id`; UNIQUE `典拠形アクセス・ポイント`  | reshaped (D2)                                                                |
| **`成人指定`**                        | lookup   | `name`; UNIQUE `informal_name`           | 4 seeded rows (D7)                                                           |
| **`同人誌_サークル`**                 | link     | (`同人誌_id`, `サークル_id`)             | `display_order`; UNIQUE (`同人誌_id`, `display_order`) DEFERRABLE (D4)       |
| **`stand_in_circle`**                 | side     | `サークル_id`; UNIQUE `kind`             | marks the 2 seeded stand-in サークル, with `english_name` (D5)               |
| **`同人誌_成人指定_未確認`**          | side     | `同人誌_id`                              | a designation defaulted at load, not yet checked (D13)                       |
| **`即売会`**                          | table    | `id`; UNIQUE `優先名称`                  | seeded コミックマーケット, コミティア (D6)                                   |
| **`即売会_回次`**                     | table    | `id`; UNIQUE (`即売会_id`, `回次`)       | one numbered iteration (D6)                                                  |
| **`即売会_回次_開催`**                | side     | `即売会_回次_id`                         | `開催地`, `first_day`, `last_day`, all NOT NULL; optional per iteration (D6) |
| **`同人誌_即売会_回次`**              | side     | `同人誌_id`                              | at most one iteration per 同人誌 (D6)                                        |
| **`同人誌_著作`**                     | link     | (`同人誌_id`, `著作_id`)                 | fanwork-of; replaces `同人誌.著作_id` (D8)                                   |
| **`同人誌_典拠形アクセス・ポイント`** | function | (title, サークル_id, 即売会_回次_id)     | the base access point (D3)                                                   |
| **`開催年`**                          | function | over `即売会_回次_開催`                  | year of `first_day` (D6)                                                     |
| **`access_point_drift`**              | view     |                                          | 同人誌 whose stored access point its links no longer give (D3)               |
| **`同人誌_一覧`**                     | view     |                                          | one row per 同人誌, with `所蔵` (D9)                                         |
| **`doujinshi_purchase_list`**         | view     |                                          | wanted 同人誌 copies (D9)                                                    |
| **`circle_or_title_lookup`**          | function |                                          | the shop-floor lookup (D9)                                                   |
| **`check_circle_links`**              | trigger  | deferred constraint trigger              | at least one circle; a stand-in alone (D4, D5)                               |
| **`check_stand_in_circle`**           | trigger  | BEFORE on `個人_サークル` and `サークル` | stand-ins get no members and keep their names (D5)                           |
| **`clear_unchecked_rating`**          | trigger  | AFTER UPDATE OF `成人指定` on `同人誌`   | setting the designation by hand clears the unchecked mark (D13)              |
| `events`                              | table    |                                          | dropped (D6)                                                                 |

Every FK is `ON DELETE RESTRICT`, every entity and link table gets `created_at`,
`modified_at` and a `set_…_modified_at` trigger, and FK columns get an index
where the primary key doesn't cover them. `COMMENT ON` text cites the spec
(`catalog/doujinshi`) and, where it explains a construct, the ADR (ADR-006 §3
for the side tables, ADR-010 for the stand-ins).

## Decisions

### D1. One core migration, with guards

- **Options:** (a) one migration for the core and one for each cut-line-A item;
  (b) one migration per table group; (c) one migration for everything.
- **Pick: (a).** The core is one unit: the reshape, the event tables, the links,
  the stand-ins, the read surface, the grants. Splitting it buys nothing, since
  all of it deploys together. Cut line A gets its own migration so that cutting
  it removes a file, not lines from a deployed migration.
- The migration starts with a guard that raises if `同人誌` or `events` has any
  row: the reshape drops columns, and both tables are empty on euterpe today.
- The same change removes the `同人誌` row from the harness's `key_exemption`
  list. The harness then fails if `同人誌` lacks a key, so the exemption can't
  outlive the change.

### D2. The reshaped 同人誌

Columns after the migration:

| Column                      | Type                                                   | Notes                                     |
| --------------------------- | ------------------------------------------------------ | ----------------------------------------- |
| `id`                        | integer, existing sequence                             | surrogate                                 |
| `title`                     | text NOT NULL, not blank                               | kept as is (Airtable 同人誌名)            |
| `典拠形アクセス・ポイント`  | text NOT NULL UNIQUE, not blank                        | the natural key (D3)                      |
| `成人指定`                  | text NOT NULL REFERENCES `成人指定` (name), no default | D7                                        |
| `publication_date`          | date, nullable                                         | optional attribute (ADR-006 §4), as today |
| `purchase_url`              | text, nullable                                         | as today                                  |
| `notes`                     | text, nullable                                         | as today                                  |
| `created_at`, `modified_at` | timestamptz                                            | as today, with `set_同人誌_modified_at`   |

Dropped: `circle_name`, `event_name` (and its FK), `content_rating`, `著作_id`
(D8).

- **`title` stays English.** The proposal doesn't rename it, and the right
  Japanese name (NCR2018's 本タイトル, or 書名 as JPRO has it) is a glossary
  decision of its own. It can come with the post-trip rework.

- **No default for 成人指定.** A forgotten designation must fail, not read as
  all ages, because the owner filters covers by it. The loader's own default for
  an empty Airtable rating is explicit and marked (D13).

### D3. The access point: stored, built by one SQL function, drift reported

- **Format:** `<first circle's 典拠形アクセス・ポイント>. <title>`, plus a space
  and `(<即売会.優先名称> <回次>)` when the 同人誌 links an iteration. Examples:
  `ぱんだ亭. 夏の本 (コミックマーケット 107)`, `[サークル不明]. 夏の本`. The
  first circle is the link with the lowest `display_order`. This follows the
  著作 access point that the loaders already build (`<creator>. <title>`), with
  the event as a qualifier (NCR2018 names the first creator; proposal, "The key
  and 合同誌").
- **Collisions:** the base, then a space and `(2)`, `(3)`, … as for 著作 and
  個人 (`access_points.assign`). Two Airtable records with the same base are
  different books (owner, Gate 2), so the loader gives the later ones a
  qualifier, kept stable across re-runs (D15). The owner does the same by hand
  for a book added in the app.
- **Options for keeping it right:**
  - (a) the writer stores it, a SQL function builds the base, and a view lists
    drift;
  - (b) triggers rebuild it whenever the title, a circle link, a circle's access
    point, the event link or the 即売会 name changes;
  - (c) the loader builds it in Python, with no database function.
- **Pick: (a).** (b) means triggers on five tables, plus qualifier handling
  inside a trigger, for about 2–3 hours more and a harder-to-test write path.
  (c) means the PWA (#83) would need its own copy of the rule. With (a), the
  loader and the PWA both call
  `同人誌_典拠形アクセス・ポイント(title, サークル_id, 即売会_回次_id)`, which
  returns the base (`即売会_回次_id` NULL means no event). The view
  `access_point_drift` (`同人誌_id`, `典拠形アクセス・ポイント`,
  `expected_access_point`) lists each 同人誌 whose stored value is neither the
  base its links give now nor that base with a `(n)` qualifier. It catches a
  circle renamed or swapped without a rebuild.
- **The column is managed, not sticky.** The 著作 and 個人 access points are
  sticky (written once). This one follows its links: when Airtable adds the
  circle of an unknown-circle book, the re-run rebuilds the key. The ledger's
  rules still hold: an access point the owner edited in Postgres is kept and
  reported (`kept-edited`).

### D4. Circle links: a join table, with the rules checked at commit

- `同人誌_サークル` (`同人誌_id`, `サークル_id`, `display_order` integer > 0,
  audit columns). PK (`同人誌_id`, `サークル_id`): a circle appears once per
  book. UNIQUE (`同人誌_id`, `display_order`) DEFERRABLE, so the order can be
  rewritten in one transaction. Index on `サークル_id`.
- **Options for "at least one circle":**
  - (a) a deferred constraint trigger;
  - (b) an immediate trigger;
  - (c) a single `サークル_id` column on 同人誌, which the owner allowed as a
    fallback (Q3).
- **Pick: (a).** The 同人誌 row has to exist before its links, and a circle swap
  deletes one link before inserting the next, so the rule can only hold at
  commit. (c) loses 合同誌, which the owner accepted in round 2. The schema has
  used deferred constraint triggers since `printed_name_credit_check`.
- `check_circle_links()` is a constraint trigger, DEFERRABLE INITIALLY DEFERRED,
  AFTER INSERT on `同人誌` and AFTER INSERT, UPDATE or DELETE on
  `同人誌_サークル`. At commit, for each 同人誌 touched that still exists, it
  raises SQLSTATE 23514 when the 同人誌 has no link, or has a stand-in link
  together with any other link (D5). One function covers both rules, and the
  order of a swap's statements doesn't matter.

### D5. Stand-in circles: seeded サークル rows, marked in a side table

- **Rows:** the migration seeds two サークル rows and marks them in
  `stand_in_circle` (`サークル_id` PK, `kind` text UNIQUE, CHECK
  `kind IN ('unknown', 'unlisted')`, `english_name` text NOT NULL UNIQUE, not
  blank).

  | kind       | 優先名称 and 典拠形アクセス・ポイント | 優先名称の読み     | english_name | Meaning                            |
  | ---------- | ------------------------------------- | ------------------ | ------------ | ---------------------------------- |
  | `unknown`  | `[サークル不明]`                      | `サークルフメイ`   | `[unknown]`  | the owner has no copy yet to check |
  | `unlisted` | `[サークル名なし]`                    | `サークルメイナシ` | `[unlisted]` | the work prints no circle          |

  The brackets mark supplied information, as NCR2018 records 「[出版者不明]」
  for a publisher the resource doesn't name. The Japanese names are the stored
  names and appear in keys; `english_name` is display text only, which the PWA
  may show instead (owner, Gate 2). It lives on the side table, because only the
  stand-ins have one. The names are data, not identifiers, so ADR-008 doesn't
  govern them.

- **Options:**
  - (a) seeded rows plus a side table;
  - (b) a boolean column on サークル;
  - (c) no link, plus a review table (ADR-006 §3's "not yet known");
  - (d) a nullable circle.
- **Pick: (a).** (c) and (d) leave the key without a circle, and (d) breaks
  ADR-006 §3. (b) puts a column on every circle for two rows, where ADR-006
  prefers a side table. (a) keeps the key total and lets the PWA treat a
  stand-in like any circle. It departs from ADR-006 §3's review-table pattern,
  so ADR-010 records it (D20).
- **Guards:**
  - **Alone:** `check_circle_links` (D4).
  - **No members:** `check_stand_in_circle()`, BEFORE INSERT OR UPDATE on
    `個人_サークル`, raises 23514 for a stand-in.
  - **Fixed names:** the same function, BEFORE UPDATE on `サークル`, raises
    23514 when a stand-in's 優先名称, 優先名称の読み or access point changes.
  - **Not deleted:** the RESTRICT FK from `stand_in_circle` keeps the サークル
    row. `authenticated` gets SELECT only on `stand_in_circle` (D10), so the
    marker can't be removed through the API either.
- **Authority work:** nothing else changes. The サークル loader reads its
  `taken` set from the database, so an Airtable circle with the same name would
  get `(2)`. There is no NDL lookup for circles to exclude them from.
- **Replacing unknown** is ordinary SQL in one SERIALIZABLE transaction: delete
  the stand-in link, insert the real one, update the access point from the
  function. There's no RPC for it (non-goal). #83 can add one.

### D6. Events: 即売会, its numbered iterations, and an optional schedule

- `即売会` (`id` identity, `優先名称` text UNIQUE not blank, `優先名称の読み`
  `name_reading`, `notes`, audit). Seeded: コミックマーケット (reading
  コミックマーケット) and コミティア (reading コミティア). The owner adds more
  by hand. Each is a 団体 under NCR2018 §8.1.3.1E, named without its number
  (§8.1.4.1D).
- `即売会_回次` (`id` identity, `即売会_id`, `回次` integer > 0, `notes`, audit;
  UNIQUE (`即売会_id`, `回次`)). The 回次 is stored as the number alone
  (glossary 回次: NCR2018 records 「第109回」, and the number can be stored).
- `即売会_回次_開催` (`即売会_回次_id` PK, `開催地` text not blank, `first_day`
  date, `last_day` date, CHECK `last_day >= first_day`, all NOT NULL). Airtable
  has none of this, so the owner enters it by hand, for C109 at least.
  `開催年(即売会_回次_開催)` returns the year of `first_day` (ADR-006 §6: a
  derived value is a function). The days stay English: no source names them
  (`doujinshi.md`).
- `同人誌_即売会_回次` (`同人誌_id` PK, `即売会_回次_id`, audit). A book sold
  only online or through shops has no row (ADR-006 §3).
- `events` and `同人誌.event_name` are dropped.
- **Options:**
  - (a) the above;
  - (b) one `events` row per iteration, keyed by text such as `C107`;
  - (c) 開催地 and the days as nullable columns on `即売会_回次`.
- **Pick: (a).** (b) is today's placeholder: free text where NCR2018 has
  elements. (c) adds three tolerated NULLs where a side table is just as easy,
  which ADR-006 §5 says to avoid.
- `即売会_回次_開催` needs a new glossary row, 開催 (dictionary usage). It is
  the first thing to drop if the core runs long, because nothing loads it.

### D7. 成人指定: a four-row lookup with JPRO codes and informal names

- `成人指定` (`name` text PK, `jpro_code` text NOT NULL CHECK `~ '^0[0-6]$'`,
  `informal_name` text NOT NULL UNIQUE, `source` text NOT NULL CHECK
  `IN ('JPRO', 'owner')`, audit). The columns follow `関連指示子` (`name`,
  `jpo_onix_code`, `source`). Seeded:

  | name               | jpro_code | informal_name | source  |
  | ------------------ | --------- | ------------- | ------- |
  | `指定なし`         | `00`      | `All ages`    | `JPRO`  |
  | `指定なし（R-15）` | `00`      | `R-15`        | `owner` |
  | `成人向け（性）`   | `03`      | `R-18`        | `JPRO`  |
  | `成人向け（暴力）` | `04`      | `R-18G`       | `JPRO`  |

  The parentheses are full-width, as in the JPRO manual's code list.

- **Options:** (a) the lookup table; (b) an enum; (c) the JPRO code as the key.
- **Pick: (a).** (b) can't carry the code and informal name. (c) fails because
  00 appears twice (owner, round 2). `authenticated` gets SELECT only (D10): new
  rows come by migration, as JPRO's other codes would.

### D8. Fanwork links replace 同人誌.著作_id, in the core

- `同人誌_著作` (`同人誌_id`, `著作_id`, audit; PK on both; index on `著作_id`).
- **Options:** (a) the link table now; (b) keep the nullable `著作_id` until cut
  line A; (c) a side table keyed by `同人誌_id` (one 著作 at most).
- **Pick: (a).** The table is empty, so the reshape is the cheapest moment
  (about 15 minutes), and the nullable column breaks ADR-006 §3. (c) would force
  a choice for crossovers, which doujinshi often are. With a link table, a
  record with two Series loads both, where the proposal had planned to report
  it. Only cut line A (D19) loads the table.

### D9. The read surface: a list, a lookup and a wanted list

- **`同人誌_一覧`** (view, security_invoker): one row per 同人誌, with `title`,
  `典拠形アクセス・ポイント`, `サークル_id` and `サークル` (arrays of ids and
  優先名称, in link order), `即売会_回次_id`, `即売会` (its 優先名称), `回次`,
  `成人指定`, `informal_name`, `成人指定_未確認` (true while the designation is
  unchecked, D13), `publication_date`, `purchase_url`, `著作_id` (array), `所蔵`
  (true when any copy's status `is_owned`), `個別資料_id` and `item_statuses`
  (arrays, as `isbn_lookup` returns them).
- **`circle_or_title_lookup(query text) RETURNS SETOF 同人誌_一覧`** (SQL,
  STABLE, SECURITY INVOKER). It returns the 同人誌 whose title, or a linked
  non-stand-in circle's 優先名称, 優先名称の読み or 優先名称_ローマ字読み形,
  contains the query, comparing `lower(normalize(x, NFKC))` on both sides, in
  title order. A blank query returns no rows. So `Ｃ１０７` finds `C107`, and
  `PANDA` finds `Panda-tei`. Typing 不明 doesn't return every unknown-circle
  book.
- **`doujinshi_purchase_list`** (view, security_invoker): one row per
  同人誌 copy whose status is on the want list, the same set `purchase_list`
  uses (`pending`, `research`, `queued`, `want`, `in cart`, `proxy request`,
  `ordered`), with the copy's id, status and notes and the 同人誌's columns from
  `同人誌_一覧`. `purchase_list` is unchanged and still shows books only (Q4). A
  pgTAP test compares the two status sets, so they can't drift apart.
- **Options for the lookup:**
  - (a) the RPC;
  - (b) PostgREST filters on the view (`title=ilike.*q*`);
  - (c) `pg_trgm`.
- **Pick: (a).** (b) can't OR the title with circle names held in another table
  in one request, and `ilike` doesn't fold full-width forms, which shop tags and
  the owner's typing mix. (c) is more than about 300 rows need.
- **Naming:** `doujinshi` is romanized Japanese, which ADR-008 §5 forbids in an
  English name. The owner ruled (Gate 2) that 同人誌 and 同人 are effectively
  loanwords in fandom, so `doujinshi` and `doujin` may appear in English names.
  ADR-010 records the exception. No glossary term means "want list" (購入 is a
  purchase record), so the name follows the existing `purchase_list`.

### D10. API exposure

- The new tables and views get `authenticated`'s default grants (SELECT, INSERT,
  UPDATE, DELETE), `同人誌_成人指定_未確認` included, so the app can clear a
  mark without changing the value. The exceptions are `成人指定` and
  `stand_in_circle`, which get SELECT only. `require_second_factor` already
  refuses `aal1` for every object.
- The default privileges give new functions EXECUTE for `authenticated`,
  `discovery_worker` and `service_role`. The migration revokes:
  - `circle_or_title_lookup` and `同人誌_典拠形アクセス・ポイント`: from
    `PUBLIC`, `anon`, `discovery_worker` and `service_role` (granted to
    `authenticated`), following `dismiss_discovered`;
  - `check_circle_links`, `check_stand_in_circle` and `clear_unchecked_rating`:
    from `authenticated`, `discovery_worker` and `service_role`, like every
    trigger function (migration 20261206001400).
- `discovery_worker` gets nothing. Doujinshi have no discovery.
- `anon` gets nothing. The harness check proves it.
- The loader runs as `postgres`, as now.

### D11. The 同人誌 loader step

`scripts/load/doujinshi.py`, registered as `"同人誌"` in `STEPS` after
`"サークル"`, with the table added to `config.AIRTABLE_TABLES`
(`tbl4DSHrNW2op1SfF`) and `PRIMARY_FIELD` (`同人誌名`). The step runs in one
SERIALIZABLE transaction, retried on 40001 like every step. Phases:

1. **Read** circle ids from the サークル ledger (`ledger.target_keys`) and the
   stand-in ids from `stand_in_circle`.
2. **Iterations:** parse every Event (D12). For each (即売会, 回次) not in
   `即売会_回次`, INSERT it. Iterations belong to no single record, so they stay
   outside the ledger: the loader never updates or deletes one.
3. **同人誌:** per record, compute the base access point with
   `同人誌_典拠形アクセス・ポイント` (one query per record; a few hundred),
   assign qualifiers to records that share a base (D15), and apply through the
   ledger: target `同人誌`, natural key {`典拠形アクセス・ポイント`}, managed
   columns `title`, access point, `publication_date`, `purchase_url`, `notes`,
   and `成人指定` as a sticky column (D13). For each 同人誌 the step inserts
   from a record with an empty rating, it also inserts a
   `同人誌_成人指定_未確認` row (D13).
4. **Links:** `同人誌_サークル` (part = the サークル record id; values include
   `display_order` from the Airtable link order) and `同人誌_即売会_回次` (part
   `""`). Then withdraw links the record no longer gives (D16).
5. **Copies:** one `個別資料` per record, copy number 1: status `shelved`, read
   status `unread`. Every record is its own 同人誌 (D15).
6. `ledger.report_gone` for 同人誌.

Not loaded: 作家 (cut line B), Cover (cut line B), and Series unless cut line A
is taken (D19). The deferred `check_circle_links` passes at the step's commit,
because every 同人誌 gets at least one link in the same transaction (D14).

**First implementation step:** fetch the 同人誌 table and tally the distinct
Event and Content rating values, plus the records with no サークル link, before
the parser and mapping are fixed. CLAUDE.md asks for the re-export and diff; the
owner reports the schema unchanged on 2026-12-13.

### D12. The Event parser

A pure function: Event text in, (即売会 優先名称, 回次) or a problem out.

- The text is NFKC-normalized and trimmed first, so `Ｃ１０７` reads as `C107`.
- Accepted (case-insensitive for Latin letters; optional white space before the
  number; 回次 1–999):

  | Pattern                                                 | 即売会             | Examples                                    |
  | ------------------------------------------------------- | ------------------ | ------------------------------------------- |
  | `C`, `Comiket`, `コミケ`, `コミックマーケット` + number | コミックマーケット | `C107`, `c 107`, `コミケ107`, `Comiket 107` |
  | `COMITIA`, `コミティア`, `ティア` + number              | コミティア         | `コミティア150`, `COMITIA 150`, `ティア150` |

- **Empty:** no event and no report.
- **Anything else** (`C107 2日目`, `夏コミ`, `BOOTH`, an unseeded event name):
  the record loads without an event link, and the report gets one
  `event-unparsed` item quoting the text. `event-unparsed` is a failing kind,
  like `skipped`: the run exits non-zero unless `--allow-skips`. The owner fixes
  the text in Airtable, or the alias list grows, and the next run adds the link
  and rebuilds the access point (D3).
- **Options for a failed parse:** (a) load without the event and fail the run;
  (b) skip the record; (c) load and only warn.
- **Pick: (a).** (b) would leave an owned book out of the duplicate-purchase
  lookup, which is the whole point of the trip. (c) would let unparsed events
  pile up unnoticed.
- The aliases live in `config.EVENT_ALIASES` (regex → 即売会 優先名称), like
  `ENGLISH_EDITIONS`, and the 即売会 named must exist. A missing 即売会 row
  fails the step with a clear message (a configuration error, not a data one).

### D13. Content rating → 成人指定, and the unchecked mark

- `All ages` → 指定なし, `R-15` → 指定なし（R-15）, `R-18` → 成人向け（性）.
  Nothing maps to 成人向け（暴力）.
- **Empty:** loads as 成人向け（性）, so the cover stays hidden until someone
  checks it (owner, Gate 2), with a `rating-defaulted` report item that doesn't
  fail the run. The owner expects most of these to be innocuous, and #212 (a
  sub-issue of #66) asks the app for a bulk update. That update needs to tell a
  defaulted designation from a checked one, hence the mark.
- **Any other value** (a new Airtable choice): the record is `skipped`, with the
  value named.
- **The mark:** `同人誌_成人指定_未確認` (`同人誌_id` PK, audit). A row asserts
  "this designation was defaulted at load and nobody has checked it" (ADR-006
  §3's review-table pattern: "not yet known" is its own fact). The loader
  inserts it only together with a 同人誌 it inserts from an empty rating, and
  never touches it again, so it stays outside the ledger.
  `clear_unchecked_rating()`, AFTER UPDATE OF `成人指定` ON `同人誌`, deletes
  the row. An UPDATE that names the column clears the mark even when the value
  stays 成人向け（性）, which is how the app confirms an adult book. Deleting
  the row clears it too.
- **成人指定 is sticky in the ledger.** The loader writes it once, at insert.
  Otherwise each designation set in the app, hundreds of them after a bulk
  update, would make its 同人誌 `kept-edited` and freeze every later Airtable
  fix to its title or notes. When the Airtable rating later maps to a different
  value than the stored one, the report lists it (`rating-differs`, not failing)
  and nothing changes: the app is where ratings are set from now on.
- **Options for the mark:** (a) a side table; (b) a boolean column on 同人誌;
  (c) a fifth vocabulary row such as 未確認.
- **Pick: (a).** (b) puts a nullable-in-spirit flag on every row, where ADR-006
  §3 asks for a review table. (c) would lose the cover-hiding value: the filter
  works on the designation, and an unchecked book must stay R-18 for it.

### D14. A record with no circle, or whose circles didn't load

- **No サークル link:** the record links the **unknown** stand-in, and a
  `stand-in-circle` item (not failing) names it. This is the proposal's default:
  Airtable can't tell "not printed" from "not entered".
- **Links whose circles didn't load** (a サークル skipped for a missing ヨミ):
  each such link is `unresolved` (failing). If none of the record's circles
  loaded, it links **unknown**, so the book still appears in the lookup. When
  the circle loads on a later run, D16 replaces the stand-in, and D3 rebuilds
  the key.

### D15. The same base twice: different books, with stable qualifiers

Two records with the same title, first circle and event give the same base
access point. They are different books (owner, Gate 2), so each loads as its
own 同人誌, with its own copy. Their keys stay unique this way:

- Records are taken in Airtable record-id order. A record whose 同人誌 already
  exists (found through the ledger) keeps its stored access point while that
  value is still its base or its base with a qualifier. A re-run therefore never
  renumbers a book, even when a new record sorts before it.
- Any other record gets its base if no 同人誌 in the database, and no record
  earlier in the run, holds it; otherwise the lowest free `(2)`, `(3)`, …. This
  is `access_points.assign`, with the kept values reserved, as the サークル
  step does.
- Each record given a qualifier is listed in the report when the qualifier is
  assigned (`access-point-qualified`, not failing), saying when the circle is a
  stand-in.
- When a record's base changes (an Airtable fix, a circle added), it is assigned
  afresh, and the access point is updated through the ledger as any managed
  column is.

- **Options:** (a) stable qualifiers; (b) copies of one 同人誌 (the first
  design); (c) `merged`, failing until the owner retitles one.
- **Pick: (a).** (b) is wrong for the owner's data. (c) would leave owned books
  out of the lookup until Airtable is edited.

### D16. Links follow the record

The ledger never deletes a row a record stops giving. That matters here, because
a stand-in link left in place would block the real circle's link (D4). So the
step withdraws:

- for each `同人誌_サークル` or `同人誌_即売会_回次` row whose ledger sources
  are all 同人誌 records that no longer give it (in this run);
- when its managed values still equal what the loader last wrote: the row and
  its ledger entries are deleted, before the new links are inserted;
- when the owner edited it: it stays, with a `kept-edited` item.

A row the owner added in Postgres has no ledger entry and is never touched. So
the owner's swap of unknown for a real circle survives a re-run. The stand-in
link the loader wrote is gone (`kept-deleted`, not failing), and the real link
isn't the loader's. The ledger helper is small: a function in `ledger.py`,
`withdraw(conn, source_table, target_table, still_desired, report)`, unit-tested
with the others. About 2 hours.

### D17. Removing the four moved records

A loader subcommand, `load remove-moved` (mise task `load:remove-moved`), needs
LOAD_DSN and the Airtable credentials. **It is a dry run unless given
`--apply`**: a wrapped command line has already run without its flag once
(CLAUDE.md, 2026-12-13), so the safe form is the default.

1. **Find:** the 紙単行本 ledger sources whose 個別資料 belong to a 著作 whose
   `著作の優先タイトル` is in `config.MOVED_TO_DOUJINSHI` (彼女のくちづけ
   感染するリビドー, あのこがわたしを女にする). There must be exactly four, and
   none may still be in Airtable's 紙単行本 (fetched in the same run). Otherwise
   it exits 1 and changes nothing.
2. **Report:** in both modes, a CSV in `data/review/` lists every row it would
   delete, any row that blocks it, and the Storage paths of the covers to be
   unlinked.
3. **Delete (with `--apply`)**, in one SERIALIZABLE transaction (retried on
   40001), in this order:
   1. each copy;
   2. each 体現形 with no other copy, with its `体現形_シリーズ`,
      `体現形_シリーズ_未確認`, `書影` and `isbn_lookup_attempt` rows;
   3. each 巻 with no other 体現形;
   4. each 表現形 and 著作 with nothing else under it, along with their 関連
      credits and gap-filled `edition_run` rows. This step is skipped, and the
      report says why, when the 作品 record that made the 著作 is still in
      Airtable: deleting it would make the 作品 step report it `kept-deleted` on
      every run, and the 同人誌's Series link (D19) may point at it;
   5. the ledger entries (`load_source`, then orphaned `load_target`) of every
      row deleted.

   Any other row that refers to them (a purchase record, details the owner
   entered) raises `foreign_key_violation`. The whole transaction rolls back,
   and the run exits 1, naming the table.

4. **Storage:** the 書影 objects are listed, not deleted. `deploy:storage-check`
   will report them as orphans, and the owner can remove them in Studio.
   Deleting them would add a second, non-transactional write path for four
   images.

- **Options:** (a) the loader subcommand; (b) a one-off SQL file the owner runs
  in Studio; (c) `dismiss_discovered`-style SQL function.
- **Pick: (a).** It has the Airtable fetch for the "gone from Airtable" check,
  the ledger helpers and the report writer. (b) has no dry run and no Airtable
  check. (c) would put a one-off in the schema for good. The subcommand is
  deleted again in the archive step, once it has run on euterpe.

### D18. Cut line A1: circle placements (take only if the core passes Gate 4 by about 2026-12-17)

`サークル_即売会_回次` (`サークル_id`, `即売会_回次_id`, `参加日` date,
`配置場所` text not blank, `notes`, audit; PK on the first three). It is a
separate migration, entered by hand: no Airtable field holds it. The PWA sorts
by `参加日`, then `配置場所`. There is no trigger tying `参加日` to the
schedule's days, because the schedule is optional. About 2–3 hours with tests.
Glossary: 参加日 and 配置場所 (unverified). Cutting it removes the migration and
the spec requirement "Circle placements at an event".

### D19. Cut line A2: the Series link (after A1)

Airtable `Series` → `同人誌_著作`: each linked 作品 maps to its 著作 through the
作品 ledger (part `""`, the main 著作). A link to a 作品 that didn't load is
`unresolved`. Withdrawal follows D16. No schema change, since D8 made the table.
About 2 hours. Cutting it removes the loader requirement "Series links load as
fanwork links".

### D20. ADR-010 (Proposed)

`docs/adrs/adr-010-doujinshi-authorities-and-stand-ins.md` records three
decisions that outlive this change:

1. the authority order for doujinshi and event terms (NCR2018 第8章 → JPRO
   → コミックマーケット準備会's documents), as ADR-008 §1–§3 applied to a field
   with no standard of its own;
2. stand-in rows for a link the key needs but the source lacks, as an exception
   to ADR-006 §3's review-table pattern;
3. 同人誌 and 同人 as loanwords: `doujinshi` and `doujin` may appear in English
   identifiers, an exception to ADR-008 §5's ban on romanized Japanese (owner,
   Gate 2).

It becomes Accepted at archive.

## Sizing

| Part                                                                          | Estimate      |
| ----------------------------------------------------------------------------- | ------------- |
| Core migration, pgTAP tests (incl. harness change), `manga.sql`               | 1.4 days      |
| 同人誌 loader step: parser, mapping, stand-ins, qualifiers, withdrawal, tests | 1.1 days      |
| `load:remove-moved`, with tests against the throwaway database                | 0.4 day       |
| Read surface (in the migration above), smoke check, deploy notes              | 0.35 day      |
| **Core total**                                                                | **3.25 days** |
| Cut line A1, A2                                                               | 0.3, 0.25 day |

**The Gate 2 answers add about a quarter of a day.** The unchecked mark, its
trigger and their tests add about 1.5 hours to the migration; the sticky
designation and `rating-differs` about half an hour to the loader; stable
qualifiers cost about an hour more than the twin pairing they replace. The
English display name is minutes. The core is now about 3.25 days, which still
fits by 2026-12-17 only if nothing else slips; dropping `即売会_回次_開催` and
`access_point_drift` (below) wins back about a quarter of a day.

**What could push it further:**

- D16's withdrawal is the one new ledger behaviour. If it runs long, narrow it
  to the stand-in link only (the case that would block a load) and file the rest
  as a sub-issue.
- `即売会_回次_開催` (D6) and `access_point_drift` (D3) are the first things to
  drop. Both are small, and nothing before the trip depends on them.
- Deferred-trigger tests need `SET CONSTRAINTS ALL IMMEDIATE` inside each pgTAP
  transaction. The pattern exists (`040_credits.test.sql`).

## Risks / Trade-offs

- [The stored access point drifts when a circle is renamed] → the drift view
  lists it, and the PWA rebuilds with the same function. The access point is
  managed, so a re-run rebuilds unedited rows.
- [Two records that really are one book get separate 同人誌 (D15)] → each
  qualified record is reported, and the owner can delete the extra 同人誌 and
  move its copy.
- [The Event aliases miss a form the owner used] → the run fails with
  `event-unparsed`, and the book still loads. D11's tally finds the forms before
  the parser is fixed.
- [Many innocuous books load as R-18 and are hidden] → intended (owner, Gate 2);
  each is marked unchecked and reported, and #212 adds the bulk update.
- [An Airtable rating fixed after the first load doesn't reach Postgres] →
  `rating-differs` lists it (D13); the app is where ratings are set.
- [The removal deletes too much] → it is a dry run by default, requires exactly
  four records gone from Airtable, runs in one transaction, and RESTRICT FKs
  refuse anything unexpected.

## Migration plan

1. `mise run deploy:sync`, then `deploy:migrate` over `deploy:tunnel` (the guard
   refuses a non-empty `同人誌` or `events`).
2. `mise run load:remove-moved`: a dry run; the owner reads the CSV.
3. `mise run load:remove-moved -- --apply`.
4. `mise run load -- --only サークル --only 同人誌`.
5. The owner enters C109 (`即売会_回次` 109, its schedule, and placements if A1
   is taken) by hand.

Rollback before step 3 is a new migration restoring the old columns, since the
table is empty. After step 3 the deleted rows come back only from the nightly
backup, which is why step 2 comes first.

## Names awaiting the owner

The Japanese terms stay `unverified` until the owner settles how glossary rows
are verified (Gate 2):

- **Proposal's new rows:** 即売会, 回次, 開催地, 開催年, 成人指定. Cut line A
  also uses 参加日 and 配置場所.
- **New rows this design needs:** 開催, for `即売会_回次_開催` (精選版
  日本国語大辞典, usage). Without it, the schedule's columns would move onto
  `即売会_回次` as nullable columns. `同人誌_成人指定_未確認` reuses the
  existing row 未確認.
- **Existing rows used in new names:** 同人誌, サークル,
  典拠形アクセス・ポイント, 優先名称, 優先名称の読み, 個別資料, 著作, 一覧,
  所蔵, 未確認.
- **English names:** approved at Gate 2 (`doujinshi_purchase_list`,
  `stand_in_circle`, `circle_or_title_lookup`, `access_point_drift`,
  `informal_name`, `jpro_code`, `first_day`, `last_day`). Added since, by the
  same pattern: `english_name` and `clear_unchecked_rating`.

## Owner questions

None open. The three Gate 2 questions were answered on 2026-12-13 (see the top
of this document).
