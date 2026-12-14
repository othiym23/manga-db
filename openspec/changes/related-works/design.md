# Design: related-works

Change issue #200 (takes in #56). **Gate 1 approved 2026-12-13** (proposal
commits 0a41fb01, e8d1f699), with the owner's answers in #200 and the last Gate
1 answer on 外伝 and スピンオフ (#200, 2026-12-13). Gate 2 approved it. Revised
at Gate 3 (2026-12-13) for owner decision 4, "a link needs a type" (D2, D3, D8,
D12), and for the plan's pre-flight review (D9.2, D10). The decisions that
outlive the change are in
[ADR-011](../../../docs/adrs/adr-011-related-works-anthologies-volume-credits.md)
(Proposed). It amends ADR-001 §1, §2 and §6.

## Context

What the design rests on. Each point was read on 2026-12-13.

- **euterpe today**, read-only over the tunnel. There are 783 `関連` rows: 752
  `unknown` and 17 著者 at 著作 level, 14 挿絵者 at 表現形 level, none at
  体現形 level. Five of the 挿絵者 rows have several ledger sources (17, 12, 9,
  8 and 2 records), so they must split, one row per 体現形. No 巻 has
  `edition_type` アンソロジー. 11 巻 have 巻次 `0`. **Step 0 has not run yet:**
  all 8 anthology records are still under their parent series.
- **The ledger** (`scripts/load/ledger.py`) has two rules that block the
  re-pointing the proposal relies on:
  1. `_refresh` never writes a None over a written value. That rule keeps
     discovery's ISBN (spec "Discovered volumes are adopted"). But it also means
     a credit moving from `著作_id` to `体現形_id` keeps its `著作_id`, and
     `関連_target_check` then rejects the UPDATE, which aborts the run.
  2. A source whose natural key changes is relinked only when another source
     still wants the row's old key. A 表現形 挿絵者 row whose sources each now
     want a different 体現形 matches neither rule. Each source then reports
     TWIN_DISAGREES, and nothing moves.

  The proposal's claim that a credit "is re-pointed in place" holds only after
  D9.

- **Credits** (`volumes.resolve`, `plan_credits`, `_credit_rows`). A 紙単行本
  著者 becomes `unknown` on the 著作. A 書籍 作家 becomes 著者 on the 著作, and
  a 挿絵画家 becomes 挿絵者 on the Japanese 表現形. The ledger part is
  `<著者 id>:<role>`, with every giving record a source. `関連.level` is a
  generated column, and the composite FK to `関連指示子 (name, level)` checks
  the role against the level.
- **Access points** (`works.plan`). The first creator is the first linked
  著者/作家 of the volume with the lowest 巻次 (none counts as 1). The access
  point is sticky: `existing` keeps it by (作品, part), so the loader never
  rewrites it.
- **NCR2018 read from the PDFs.**
  - 付録C.1 (updated 2025-05-01) defines each designator as what the 関連先 is
    to the 記述対象 (関連元). For example, 小説化 (著作) is
    「記述対象から翻案された小説」.
  - 付属 (著作) is the inverse of 本体 (著作), and ガイド and 図版 are its
    narrower terms (#C.1.1.4). 増補, 小説化 and 漫画化 fall under 派生
    (#C.1.1.1). 続編/前編 and 過去編/正編 are in #C.1.1.5.
  - #C.1.0 and #43.0.5 let a cataloguing agency set a brief term where none
    fits.
  - #22.1.8.3: a compilation of works by different creators takes the
    collection's title alone. #22.1.3: a new work made by adapting another is
    credited to the person who adapted it.
- **Discovery** (`ndl.match_title`). An anthology title doesn't match its
  parent. 「ゆるキャン△アンソロジーコミック 3」 against 「ゆるキャン△」 leaves
  「アンソロジーコミック 3」, which isn't a volume token, so the result is
  `other`. A subtitle form 「X : 公式コミックアンソロジー」 hits
  `SPINOFF_MARKERS` and goes to `review`. Neither creates a volume.

## Decisions

### D1. The relation table `著作間の関連`

```text
著作間の関連
  id                serial PRIMARY KEY
  記述対象_著作_id  integer NOT NULL REFERENCES 著作 ON DELETE RESTRICT
  関連先_著作_id    integer NOT NULL REFERENCES 著作 ON DELETE RESTRICT
  関連指示子        text    NOT NULL REFERENCES 著作間の関連_関連指示子 (name)
                            ON DELETE RESTRICT
  notes             text
  created_at, modified_at   timestamptz NOT NULL DEFAULT now()  (+ set_…_modified_at)
  UNIQUE (記述対象_著作_id, 関連先_著作_id)            -- natural key (ADR-006 §2)
  CHECK  著作間の関連_distinct_check: 記述対象_著作_id <> 関連先_著作_id
  UNIQUE INDEX 著作間の関連_pair_key ON (LEAST(…), GREATEST(…))
  INDEX on 関連先_著作_id and on 関連指示子 (FK columns)
```

- **Direction (NCR2018 付録C.1).** The 関連指示子 names what the 関連先 is to
  the 記述対象. The parent is the 記述対象 and the derived work is the 関連先,
  as in the existing `付属・付加`. So 「小説 とんがり帽子」 is stored as
  (とんがり帽子のアトリエ, 小説 とんがり帽子, 小説化). Read from the novel, the
  same row is 小説化の原作.
- **One row per pair, whichever the direction** (`_pair_key`, the
  `個人と個人との関連` pattern, ADR-009 §4). A pair has one relation. The
  owner-wins rule (D10) depends on it.
- **A surrogate key,** unlike `個人と個人との関連`. The natural key can change:
  the owner may re-point `関連作品` to another parent. The ledger never rewrites
  primary keys (it reports MOVED), so a composite PK would leave a re-pointed
  link stuck. With `id`, the row is refreshed in place.
- **Name.** 著作間の関連 is the element name (NCR2018 #43.1, 付録C.1 #C.1.1).
  _Rejected:_ 著作と著作との関連, the phrase in #43.1.0's text. The
  `個人と個人との関連` name matches 付録C.4's element. For 著作, the element is
  著作間の関連.
- **Grants and RLS** as for `個人と個人との関連`: `authenticated` at `aal2`
  reads and writes, `anon` gets nothing. The harness checks both.

### D2. The vocabulary `著作間の関連_関連指示子`

A lookup table with a stable natural key, so it has no surrogate.

| Column                  | Type, constraint                     | Holds                                                         |
| ----------------------- | ------------------------------------ | ------------------------------------------------------------- |
| `name`                  | text PK, `btrim <> ''`               | the designator, as stored in rows                             |
| `inverse`               | text NOT NULL, `btrim <> ''`         | the term read from the 関連先's side                          |
| `english_label`         | text NOT NULL, `btrim <> ''`         | UI label for `name`                                           |
| `english_inverse_label` | text NOT NULL, `btrim <> ''`         | UI label for `inverse`                                        |
| `source`                | text NOT NULL, `btrim <> ''`         | where the term comes from; for a local term, its broader term |
| audit columns           | `created_at`, `modified_at`, trigger |                                                               |

Seed. The Airtable `関連の種類` choice is the `name`. The English labels are
drafts for the owner, and the inverse labels read from the derived work's page:
"Novelized from: X".

| name         | inverse      | english_label    | english_inverse_label | source                                        |
| ------------ | ------------ | ---------------- | --------------------- | --------------------------------------------- |
| アンソロジー | 原作         | anthology        | anthology of          | local (NCR2018 #C.1.0), under 派生 (#C.1.1.1) |
| スピンオフ   | 原作         | spin-off         | spun off from         | local (NCR2018 #C.1.0), under 派生 (#C.1.1.1) |
| 外伝         | 本編         | side story       | main story            | local (NCR2018 #C.1.0), under 派生 (#C.1.1.1) |
| 小説化       | 小説化の原作 | novelization     | novelized from        | NCR2018 付録C.1 #C.1.1.1                      |
| 漫画化       | 漫画化の原作 | manga adaptation | adapted from          | NCR2018 付録C.1 #C.1.1.1                      |
| 増補         | 増補の対象   | expanded version | expanded from         | NCR2018 付録C.1 #C.1.1.1                      |
| ガイド       | ガイドの対象 | guide            | guide to              | NCR2018 付録C.1 #C.1.1.4                      |
| 図版         | 図版の対象   | art book         | art from              | NCR2018 付録C.1 #C.1.1.4                      |
| 付属         | 本体         | companion        | companion to          | NCR2018 付録C.1 #C.1.1.4                      |
| 続編         | 前編         | sequel           | sequel to             | NCR2018 付録C.1 #C.1.1.5                      |
| 過去編       | 正編         | prequel          | prequel to            | NCR2018 付録C.1 #C.1.1.5                      |

- **外伝 vs スピンオフ** (the owner's last Gate 1 answer). 外伝 is used when the
  original writer is involved, even with another artist. スピンオフ is used when
  neither the original writer nor the original artist is. The COMMENT on the
  vocabulary table states the line, so the app can show it.
- **The broader term goes in `source`, not a column.** A nullable `broader`
  column is the kind of null ADR-006 §5 asks new tables to avoid. A side table
  would have no consumer yet. Only three local terms need it.
  - _Rejected:_ a self-FK `broader`. The NCR2018 parents (派生, 本体/付属's
    group) would need rows nobody uses.
- **Its own table, not `関連指示子`.** `関連` has a composite FK to
  `関連指示子 (name, level)`. Seeding 小説化 there would let a credit carry it.
  Credits and work relations are different NCR2018 relationships (ch. 44 vs ch.
  43), as `個人と個人との関連` already shows.
- _Rejected:_ an `unknown` designator for a link without a type, the credits
  precedent (proposal decision 11), with a review view. Superseded at Gate 3
  (owner decision 4, 2026-12-13): every link needs a type, so a link without one
  fails the run (D8), and nothing else writes a relation without a type. A later
  migration can add `unknown` if one is ever needed.
- **Not seeded:** NCR2018's other terms (映画化, パロディ and so on). The app
  adds rows as needed. The owner's Airtable select is the seed list.

### D3. The view `著作_関連先`

- **`著作_関連先`** (security_invoker). Every 著作 with each related 著作, in
  both directions, as `個人_別名` does (ADR-009 §4). Its columns:
  - `著作_id`, `関連先_著作_id`, `著作間の関連_id`;
  - `関連指示子`: the `name` when `著作_id` is the 記述対象, else the `inverse`;
  - `english_label`: the matching label;
  - `title` and `典拠形アクセス・ポイント` of the 関連先.

  A series page asks `WHERE 著作_id = $1` and gets 「アンソロジー: …」 or, from
  the anthology, 「原作: …」.

- _Rejected:_ a review view `著作間の関連_不明` for `unknown` relations. With no
  `unknown` designator (D2, owner decision 4), it would have nothing to list.

### D4. The anthology flag `著作.アンソロジー`

`アンソロジー boolean NOT NULL DEFAULT false`, with a COMMENT citing ADR-011 §2.

- **The loader writes it** from 作品.アンソロジー as a managed column, so an
  Airtable change reaches an unedited row. It is not sticky.
- **The volume step reads it** through the resolved work key, so the volumes of
  an edition-in-name 作品 that joins its original follow the original's flag. A
  novel 著作 split from a 作品 is never an anthology.
- _Rejected:_ `edition_type` アンソロジー on 巻 (analysis §2.6). An anthology
  isn't an edition. The ledger's run part `ja:<edition>` would move every
  anthology 巻 to a new run and leave empty ones behind.
- _Rejected:_ deriving the flag from an アンソロジー relation. Standalone
  anthologies (the 百合姫 ones) have no parent.
- _Rejected:_ a side table `著作_アンソロジー`. A boolean NOT NULL is the
  project's convention for a yes/no attribute.
- **`edition_type` アンソロジー stays, unused** (0 巻 on euterpe). Dropping an
  enum value means rebuilding the type under every view that uses it. The
  migration updates `COMMENT ON TYPE edition_type` to say the value is unused
  and an anthology is a 著作 (ADR-011 §2). No CHECK is added: no loader produces
  the value.

### D5. 体現形-level credits

In `volumes`: `Credit` gains a 体現形 target (the edition's records), and
`_credit_rows` takes the 体現形 ids from `load()`'s `key(v, MANIFESTATION)`.

| Record                              | Credit                            |
| ----------------------------------- | --------------------------------- |
| 紙単行本 著者, 著作 is an anthology | `unknown` on the record's 体現形  |
| 書籍 作家, 著作 is an anthology     | 著者 on the record's 体現形       |
| 書籍 挿絵画家 (always)              | 挿絵者 on the record's 体現形     |
| 紙単行本 著者, otherwise            | `unknown` on the 著作 (unchanged) |
| 書籍 作家, otherwise                | 著者 on the 著作 (unchanged)      |

- **One credit per (体現形, 個人, role).** Every record of the edition (its
  copies) is a source, as for 体現形 rows. The ledger part stays
  `<著者 id>:<role>`. A record has one 体現形, so the part is unique per record,
  and an existing 著作 or 表現形 credit is re-pointed rather than duplicated
  (D9).
- **A 体現形 that wasn't written** (blocked above) gets no credit. `CREDIT`
  joins `_BELOW_PLACE`, so those credits aren't reported GONE.
- **UNKNOWN_CREDIT** is reported once per 体現形 and 個人 for anthology volumes,
  with the detail "on 体現形 … of anthology 著作 …".
- **Seed `('挿絵者', '体現形', …)` in `関連指示子`.** The key is (name, level),
  so this is a new row. Its source is
  `owner (ADR-011 §3); NCR2018 places 挿絵者 at 表現形 (#C.2.2A)`, and its
  `jpo_onix_code` is copied from the 表現形 row.
  - The 表現形-level 挿絵者 row stays for hand entry.
  - _Rejected:_ keeping 挿絵者 on the 表現形. It shows 安達としまむら's three
    illustrators on all 17 volumes.
- **Seed `('著者', '体現形', …)` too** (owner decision, 2026-12-13, after the
  Task 14 rehearsal). A 書籍's 作家 is its writer, so in an anthology it is 著者
  on the 体現形, not `unknown`. Its source is
  `owner (ADR-011 §3); NCR2018 places 著者 at 著作 (付録C.2)`. The ledger part
  stays `<著者 id>:著者`, so an existing 著作-level 著者 row re-points to the
  体現形 in place (D9) rather than being left GONE,
  as はじめての百合スタディーズ's three were in the rehearsal.
  A 紙単行本 著者 in an anthology stays `unknown`: Airtable doesn't say whether
  they wrote or drew.
- **`関連_不明` shows the 体現形's 巻 and 著作.**
  - `CREATE OR REPLACE VIEW` keeps the column list. `著作_id` and `title` now
    come from whichever target the credit has: direct, through 表現形, or
    through 体現形 → 巻 → 表現形.
  - `巻次` is appended last, null unless the credit is on a 体現形.
  - The COMMENT drops "load on the 著作".
- **Discovered 巻 still inherit 著作 credits** (non-goal B-general). An
  anthology's discovered volume gets no guest credits, which is correct.

### D6. The first-creator rule and 巻次 0

_Fix round 2 (owner decision, 2026-12-13, after the rehearsal): no decimal
巻次. Everything below that applies to 巻次 0 applies to any 巻次 that is not a
whole number from 1; the helper is `works.not_whole_from_one`._

**First creator** (`works.plan`). Candidates are the volumes with any creator,
other than those whose 巻次 is not a whole number from 1. They are ranked by:

1. the number (none counts as 1);
2. then the record id.

So the lowest volume wins. The same rule picks the imprint edition's first
書籍.

- **Only 0 or decimal volumes carry a creator:** a new 作品 is UNRESOLVED ("only
  volumes whose 巻次 is not a whole number from 1 credit a creator"), so a guest
  never becomes a sticky access point. An existing 作品 keeps its access point,
  as today. The rule has no anthology exemption (spec as approved), so an
  anthology whose only volume is
  巻次 0 is UNRESOLVED too, until the record is fixed.
- **巻次 0 and decimals are rejected.** `volumes.resolve` SKIPs a 紙単行本 or
  書籍 whose 巻次/巻数 does not format to a whole number from 1, with a detail
  such as "巻次 8.5 is not a whole number from 1: give the book its own 作品
  (#200)" (巻数 for a 書籍). SKIPPED fails the run unless `--allow-skips` is
  given. A missing value still loads as 1.
  - First designed to load decimals (NANA 7.8 and 深夜食堂 8.5 are printed); the
    owner ruled them out after the rehearsal.
  - A genuine printed 0 is cut line B.
- _Rejected:_ skipping every 巻次 below 1 (analysis T6). It would drop real
  decimals such as 0.5 bonus volumes left under a parent. The whole-number
  preference covers ふたりエスケープ 4.1 without that.

### D7. Access points for anthologies

- **An anthology 著作's access point is its title alone** (NCR2018 #22.1.8.3). A
  collision adds the existing `(2)`, `(3)` qualifiers. Its 表現形 follow as
  `<著作 access point>. 日本語` / `. 英語`.
- **An anthology needs no first creator,** so an unloaded guest doesn't make it
  UNRESOLVED.
- **A companion keeps the combined form** with its own first creator (#22.1.3,
  #22.1.4).
- **The rule applies when the loader first writes the row.** Existing values
  stay sticky, and the one-off script (D11) fixes the ones already written.

### D8. The relation load step

The step runs inside `works.load`, after the 著作 and 表現形 are written, since
it needs 著作 ids for both ends, including novel 著作. It runs before the volume
step. Rows go through `ledger.apply` with source table 作品.

| Row                    | Ledger source record       | part            | 記述対象 → 関連先                     | 関連指示子   |
| ---------------------- | -------------------------- | --------------- | ------------------------------------- | ------------ |
| owner link             | the derived 作品           | `""`            | linked 作品's 著作 → this 作品's 著作 | `関連の種類` |
| automatic novelization | the manga 作品 that splits | `novel:<title>` | manga 著作 → novel 著作               | 小説化       |

The natural key is `(記述対象_著作_id, 関連先_著作_id)`. The values add
`関連指示子`, which is managed, so a changed category is refreshed in place.

**Resolving a link.** The linked 作品 resolves through `WorkPlan.work_key`. A
link to an edition-in-name 作品 therefore lands on its original.

| Case                                              | Result | Report kind |
| ------------------------------------------------- | ------ | ----------- |
| `関連の種類` empty, a `関連作品` linked           | no row | SKIPPED     |
| `関連の種類` not in the vocabulary                | no row | SKIPPED     |
| more than one `関連作品`                          | no row | SKIPPED     |
| `関連の種類` set, no `関連作品`                   | no row | SKIPPED     |
| linked 作品 not planned, or this 作品 not written | no row | UNRESOLVED  |
| both ends resolve to one 著作 (a self-link)       | no row | SKIPPED     |

The vocabulary is read from Postgres at plan time, so a designator added in the
app is accepted without a code change.

### D9. Ledger: moving credits and splitting rows

Two changes in `ledger.py`, each with its own test:

1. **`Desired.clearable`** (frozenset, default empty). These are columns where a
   None from the plan is written over a value. Credits pass
   `{著作_id, 表現形_id, 体現形_id}`: moving between targets is a change of
   target, not a blank Airtable field. Every other column keeps the never-blank
   rule, so discovery's ISBN stays.
2. **A split.** `_disagreeing_twins` counts as disagreeing only the in-run twins
   that want the **same** new natural key as this source but different values. A
   twin wanting another key no longer blocks the move.
   - The **first** in-run source (in record order) that wants a new natural key
     moves the row in place.
   - Each later source wanting another key is then relinked by the existing
     `_leaves_shared_row` rule (another source now wants the row's key), and
     adopts or inserts its own row. `_leaves_shared_row` is unchanged.
   - Sources that agree with each other are untouched. TWIN_DISAGREES keeps its
     meaning: same natural key, different values.
   - _Rejected:_ the last source moving the row in place. With copies of one
     体現形 (r1 and r3 → M1, r2 → M2), r1 and r2 relink first, so r3's in-place
     move finds r1's new row and reports MOVED.

**Worked cases** (each is a pytest case):

- 挿絵者 145 on 表現形 E, with sources r1…r17, each now wanting its own
  体現形: r1 moves 145 in place; r2…r17 relink to new rows.
- The same row where r1 and r3 are copies of one 体現形 and r2 is another: r1
  moves the row in place, r3 relinks to it, and r2 gets a new row. Two rows, no
  MOVED.
- An anthology guest on 著作 W, given by vol 1 and vol 2: vol 1's moves the row
  in place, and vol 2's is inserted.
- A record changing 作品, which hasn't been tested before (analysis §1.1):
  - its 巻 is the only source, so it refreshes in place onto the new 表現形 and
    keeps its 体現形 and 個別資料;
  - the parent author's credit is still wanted by the series volumes, so the
    anthology record is unlinked and a new row is made (today's rule).
- Sole-source 著作 credit → 体現形 credit, in place, with `関連.level`
  following.

_Rejected:_ new ledger parts for 体現形 credits (`<id>:<role>:体現形`). The old
rows would only be reported GONE and kept, since the loader never deletes. The
845 wrong rows would stay until the owner deleted them by hand.

### D10. Precedence: a row the owner entered wins

**Rule.** A pair of 著作 has one relation. When the step plans a row for a pair
that Postgres already relates, it keeps the existing row, writes nothing for
that pair, and reports RELATION_KEPT (new, non-failing). The existing row counts
when the planned row's own ledger source (作品, record, `著作間の関連`, part) is
not linked to it, whichever its direction or designator. That covers a row the
owner entered in the app or in Studio, and also a row another 作品's link loaded
(作品 X once linked A → B; X now links C, and 作品 Y links B → A). The check
runs before `ledger.apply`, because a reversed pair would otherwise hit
`_pair_key`.

The guard is wider than the spec's "a row the loaders did not write", which it
contains. A pair freed in the same run (X's old row reported GONE while Y's link
is kept) converges on the next run once the owner deletes the old row. Only the
rows `relations.load` applies (after the guard) count as wanted, so a source
whose new pair is kept has its stale old row reported GONE.

Within the plan, an owner link beats the automatic 小説化 for the same pair, and
the automatic row is reported RELATION_KEPT. This can't arise from today's
Airtable: a split novel 著作 has no 作品 of its own to link. The rule is a
guard, tested on the pure planner. Two owner links naming one pair (A → B and B
→ A) keep the one from the lower record id and report the other.

When the owner gives a split novel its own 作品 (proposal §4), the split stops.
The novel's 巻 then move to the new 著作, and the automatic row is reported GONE
and kept (works' `report_no_longer_produced` gains the relation refs that
`relations.load` returns). The owner deletes it if the new link replaces it.

### D11. The one-off access-point rewrite

A loader subcommand,
`uv run --locked python scripts/load access-points [--apply]` (LOAD_DSN, plus
the Airtable credentials from `.env`).

- **No mise task,** because it is run once.
- **Its own module, `scripts/load/repair_access_points.py`,** deleted at archive
  once the repair is verified. It stays out of the specs for the same reason
  (one-off).

What it does:

1. Fetches 作品, 紙単行本, 書籍 and 著者, and plans with `works.plan` given
   `existing={}`: the access point each 著作 would get today, before collisions.
2. **Rewrites** (group A) every 著作 with `アンソロジー` whose access point
   isn't its title-only form.
3. **Rewrites** (group B) every parent 著作 whose access point differs from the
   rule's. A parent is the 記述対象 of an owner link loaded in D8, so the
   parents that lost a 0 or 0.x volume.
4. **Lists, never writes** (group C) every other 著作 whose access point
   differs. Most are 個人 renamed since (adopt-creator-authority). That is
   another question, not this change's.
5. The rewritten 著作's 表現形 get `<著作 AP>. 日本語` / `. 英語`. Qualifiers
   come from `access_points.assign` against every access point not being
   rewritten.
6. **The default is a dry run.** It prints a table of id, group, old and new,
   and writes nothing. `--apply` makes every update in one transaction at
   SERIALIZABLE, retried on `40001` through `db.retry_serializable`. It aborts
   if any planned value collides at write time.
7. Access points are sticky, so the ledger isn't touched, and later runs keep
   the new values.

_Rejected:_ a SQL-only script. The first creator depends on Airtable's link
order, which Postgres doesn't hold. Anthologies alone could be done in SQL, but
group B could not.

### D12. Data repair order on euterpe

Run from the Mac over `deploy:tunnel`, outside 03:30 JST (10:30 PST) and not
during a #75 `load:authority` chunk. No root steps, and the worker needs no
rebuild.

0. **Step 0 (proposal),** if the owner wants the 707 rows gone before the code
   lands: the owner moves the records in Airtable, and the current main loader
   runs. The current ledger handles it, since nothing goes to None and no row
   splits. Otherwise step 0 merges into step 2.
1. **`mise run deploy:migrate`** (MIGRATE_DSN from `op`) applies the new
   migrations.
2. **`mise run load -- --no-images`.** The report should hold:
   - UNKNOWN_CREDIT for each 体現形 guest;
   - SKIPPED only for remaining 巻次 0 records or links without a category, if
     any.

   It should hold no MOVED and no TWIN_DISAGREES on `関連`.

3. **Access points:**
   - `scripts/load access-points` (dry run); the owner reads groups A–C;
   - then `--apply`.
4. **Verify** with the analysis query (q6, kept in the plan):
   - 0 wrong `体現形_関連` rows;
   - 未幡 at 16 ISBNs;
   - no 表現形-level 挿絵者 left from the loader;
   - `著作間の関連` holds one row per Airtable link, less the links reported
     SKIPPED, UNRESOLVED or RELATION_KEPT, plus 1 automatic 小説化.
5. **`load:authority` re-check (cut line A).** Plain chunks need nothing:
   recorded attempts hold supersets of the new ISBN lists, so `_skippable`
   counts those people as covered. Re-checking the 20 `review` outcomes needs
   `load:authority --person <個人 id>` (repeatable; it bypasses `_skippable` for
   those ids). It runs only with the owner's OK for NDL traffic.

### D13. Local rehearsal

On the local stack, before step 1 on euterpe:

1. **Restore** the latest nightly euterpe dump into a fresh local db
   (`restore.sh`'s order: roles, then the database). The dump keeps the ledger,
   the hand-fixed 私の百合 access point and the discovery rows. **Owner
   question 1.**
2. **Run `deploy:migrate`** against it.
3. **Run the main loader** from a fresh Airtable fetch. This is step 0, records
   changing 作品.
4. **Run this change's loader.** This is step 2.
5. **Run `access-points`,** dry run, then `--apply`.
6. **Run the D12 step 4 queries.**
7. **Run the loader again.** It must insert and update nothing, and report only
   UNKNOWN_CREDIT and other non-failing lines.

The ledger cases in D9 are pytest tests first. The rehearsal is the end-to-end
check that real data has no case they miss.

### D14. Effects on other components

- **Triage page:** none. It reads `discovery_candidates` and 個別資料, not
  credits or relations.
- **Discovery:**
  - The parent series lose their 0 and 0.x 巻, which never belonged in the
    numbered runs.
  - Anthology titles don't match parents (Context).
  - A new anthology 著作 that isn't 完結 is a followed series. Its own next
    volume can be found once it has a discovery source. That is wanted.
- **PWA (#83, not built):**
  - per-volume credits from `体現形_関連` as before;
  - related works on a series page from `著作_関連先`, with English labels;
  - the anthology badge from `著作.アンソロジー`.
- **load:authority:** loses the 845 spread person–ISBN pairs. No code change in
  the core.
- **`isbn_lookup`, `紙単行本`, `purchase_list`:** none of them reads `関連` or
  the new tables.

## Migrations

Three files, timestamps set at implementation after main's latest:

1. **`work_relations`:**
   - `著作間の関連_関連指示子` and its seed (11 rows), `著作間の関連`;
   - the view `著作_関連先`;
   - COMMENTs citing ADR-011 §1;
   - grants and RLS.
2. **`anthology_flag`:**
   - `著作.アンソロジー`;
   - the `edition_type` comment.
3. **`manifestation_credits`:**
   - the 体現形 挿絵者 seed;
   - `関連_不明` replaced;
   - the `関連指示子` table comment and its `source` column comment.

pgTAP: `220_work_relations.test.sql`, `230_manifestation_credits.test.sql`
(doujinshi holds 210 and 211). Then `db:dump`.

## Size (Claude work, by task)

| Task                                                    | Hours   |
| ------------------------------------------------------- | ------- |
| Migrations, pgTAP, `manga.sql`                          | 2       |
| Ledger: `clearable`, split (D9), tests                  | 1       |
| Volumes: 体現形 credits, 挿絵者, 巻次 0 (D5, D6), tests | 1.5     |
| Works: flag, title-only AP, first creator (D4, D6, D7)  | 1       |
| Relation step and precedence (D8, D10), tests           | 1.5     |
| `access-points` subcommand (D11), tests                 | 1       |
| Rehearsal (D13) and euterpe run with the owner (D12)    | 1.5     |
| **Core**                                                | **9.5** |
| Cut line A: `load:authority --person`, re-check         | 0.5     |

Plus about an hour for plan.md and tasks.md. That is less than the proposal's 13
hours: the schema needs one fewer migration than feared, and the relation step
reuses the ledger as is. D9 adds an hour the proposal didn't see.

## Scenario → test mapping (planned)

| Delta                      | Scenarios                                             | Test                                               |
| -------------------------- | ----------------------------------------------------- | -------------------------------------------------- |
| catalog/work-relations     | all                                                   | pgTAP `220_work_relations.test.sql`                |
| catalog/credits            | 体現形 挿絵者, unknown on a 体現形, review shows 著作 | pgTAP `230_manifestation_credits.test.sql`         |
| catalog/collection-model   | anthology flag                                        | pgTAP `220_work_relations.test.sql`                |
| ingestion/airtable-loaders | credits, first creator, 巻次 0, access points         | pytest `test_volume_plan.py`, `test_works.py`      |
| ingestion/airtable-loaders | relation load, precedence                             | pytest `test_works.py`, `test_load_end_to_end.py`  |
| ingestion/airtable-loaders | rows follow a record (move, split)                    | pytest `test_ledger.py`, `test_load_end_to_end.py` |

## Owner questions (each changes what gets built)

1. **May the rehearsal use a copy of last night's euterpe dump on the Mac?** The
   dump holds password hashes and the TOTP secret. It would sit in `data/`
   (gitignored) and be deleted after the rehearsal. With a yes, the rehearsal
   needs no code. With a no, Claude builds an in-memory reversal of the #200
   move list over a fresh Airtable fetch to fake the "before" state, about 1
   hour more and less faithful.
2. **English labels (D2).** Are the drafts right?
   - "anthology of", "spun off from", "main story", "art book", "companion to"?
   - Is 図版 right for art and illustration books (画集), or should those be
     付属 and 図版 dropped from the seed?

   The seed is data in a migration: a later change is a new migration.

3. **Should `関連の種類` set with no `関連作品` fail the run (SKIPPED, D8)?**
   Recommended yes: a category without a parent is a half-done edit. With no, it
   is a non-failing report line.
