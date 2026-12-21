# Design: shop-magazines

**Gate 1 approved 2026-12-18** (comment on #297). This is the Gate 2 design
(docs/workflow.md step 2). It was first drafted on 2026-12-19, before
receipt-details merged, and the owner answered Q11 and Gate 2 items 1–3 that day
("Owner decisions carried in"). Gate 2 itself was never asked.

**Revised 2026-12-20** on `main` at `4b82a1ac`, for a change that must ship
before the trip (leaves about 2026-12-25; milestone due 2026-12-24). The
revision keeps what the trip needs and defers the rest ("Pre-trip scope").

Inputs: `proposal.md`, the spec deltas in this folder, `manga.sql`,
`supabase/migrations/` up to `20261221000200_discount_plan.sql`, PR #355 (the
tax fix, draft) and its migration `20261221000300_tax_rate_calculated.sql`, the
purchase-transaction-number design (#316, workspace
`propose-purchase-transaction-number`), `scripts/load/`, `scripts/discover/`,
`app/shop/`, ADR-001 §12, §14, §16, ADR-006, ADR-007, ADR-008, ADR-012,
`docs/domain/identifiers.md` and `glossary.md`, NCR2018 #2.4 (JLA,
`ncr2018_02_03-04_201812.pdf`), and the 雑誌コード 手引き 2025 (cited in the
proposal as "the 手引き", pages as printed). receipt-details is cited as "RD
Dn", discount-plan as "DP Dn", purchase-transaction-number as "PTN Dn".

## What changed on main since the first draft

- **receipt-details merged** (#306, 2026-12-19) and is deployed; it is still
  active (not archived). Its `record_purchase` (RD D12), origins (RD D22,
  `check_origin`, `20261219000100_origins.sql`), uncatalogued lines with a
  `code` (RD D3) and the 会計 board's ISBN-only lines (RD D13, `cart.js` keys
  `isbn:<ISBN>:<uuid>`) are now real code, not a draft. The first draft's D1
  premise ("lands after receipt-details") is met.
- **discount-plan** (#348, #352; active) re-created `record_purchase` with
  `discount_program_id` (`20261221000200_discount_plan.sql`).
- **The tax fix** (PR #355, draft, unmerged) drops and re-creates
  `record_purchase` with `brought_home` (`20261221000300`), and adds README
  step 20.
- **purchase-transaction-number** (#316, Gates 1–3 approved 2026-12-20, light
  path) drops and re-creates it again with `store_transaction_id`, expected as
  `20261221000400`, README step 21 (PTN D1).
- **shop-adds-polish and settle-kept-adds** are archived. The scan flow's
  current text in `client/shopping-pwa` "Scan a barcode" now has the camera
  released on leaving the scan view (#332), 「カゴに入れる」 on an owned volume
  behind a confirmation, and "One ISBN on a scan result". This change's delta
  carried an older text; it is rebased on main's (D18).
- **release-pending-copies** (#322) added `release_pending_copies()`, which
  moves discovered `pending` copies. Nothing here makes an issue `pending`, so
  it never sees one.
- **#253's checklist** says the Airtable purchases load left "issue links
  awaiting shop-magazines": RD's purchases step counts each 購入's `issues`
  links and does not load them (`scripts/load/purchases.py`,
  `NOT_LOADED_LINKS`). Those links wait for the Q8 follow-up, not for this
  change (D16).
- **pgTAP numbers 340 to 370 are taken** (`340_provenance`,
  `350_purchase_facts`, `360_release_pending`, `370_kept_add_actions`): this
  change's file is `380`.

## Pre-trip scope

**In this change (needed at the shops from about 2026-12-25):**

1. Load 雑誌 and 号, so a scanned issue can say "owned" (D12).
2. Scan or type a 491 code and get a result: owned, listed, a known magazine's
   uncatalogued issue, or not in the database; online and offline (D4, D5, D9,
   D10).
3. 「欲しい」 on an uncatalogued issue (Q1) (D6).
4. Record magazines at the till: a code that places one issue is a copy line;
   any other is RD's uncatalogued `magazine` line with the code (D8, D11).
5. Keep the discovery worker away from magazines (D15). Without it, the first
   worker run after the load would search NDL for every issue.

**Deferred** (each follows the trip; none blocks a purchase there):

| Deferred                                                                  | Why it can wait                                                                                                               | Where it goes                                      |
| ------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------- |
| The board's 「どの号ですか？」 chooser for codes shared by two issues     | Only a pre-2026 code with a catalogued issue ten years older; the line is still recorded, as uncatalogued with its code (D11) | The Q8 follow-up, which matches such lines (D16)   |
| A carted uncatalogued issue as a copy `in cart` on every device           | One phone at the till; the board line records the same purchase (D10)                                                         | A follow-up only if the owner asks                 |
| Adds of uncatalogued 増刊                                                 | The 巻次 form of a 増刊 is unknown (Design call 18)                                                                           | The owner's answer, then a follow-up               |
| Loading the 号–購入 links; matching uncatalogued magazine lines to issues | Needs both loads done and reviewed (Q8)                                                                                       | Q8 follow-up issue (D16)                           |
| ガレット as 同人誌; digital issues; magazine contents (掲載)              | Owner decisions Q11, Q5, ADR-006 §7                                                                                           | #305, #298, the post-trip magazine-contents change |
| A missing-issues list                                                     | Dropped at Gate 1; ad-hoc queries over `magazine_issue(体現形)` serve                                                         | none                                               |

**If implementation runs late** (past 2026-12-23), the cut line is: ship 1, 2, 4
and 5, and move 3 (「欲しい」, `want_magazine_issue`, the `shop_issue` origin
for wants) to a follow-up. A till line can still create an issue, so the
`shop_issue` origin stays.

## Approval (Gate 2)

Approved by the owner on 2026-12-20, every design call as recommended (all 21).
The Q8 follow-up is #357 (design call 19). Gate 3 is on the light path (design
call 21): `tasks.md` is the plan, with no `plan.md`.

## Owner decisions carried in

### Gate 1 (owner, 2026-12-18)

- **Magazines use the existing model** (ADR-001 §14, §16): a 著作 with
  `magazine_details`, issues as 巻 of `edition_type` `雑誌`, the 491 code in
  `体現形.書籍JANコード`. There is no new issue table.
- **The 491 layout is the 手引き's** (pp. 1, 2, 4–5, 10). Issues dated from 2026
  carry the year's tens digit after `491`; earlier issues carry `0`. The year is
  the 月号's, not the sale year.
- **Airtable is re-exported and diffed before the loader runs** (CLAUDE.md goal
  2): a plan task.
- **No NDL request** anywhere in this change. Adds stay ISBN-only.
- **The scanner still drops the 192 bar,** and still prefers an ISBN when a
  frame holds one.
- **Q1 (c).** No row is made until the owner acts. Candidate amendment to
  ADR-001 §14 (D17). This revision narrows how 「カゴに入れる」 acts (D10,
  Design call 1).
- **Missing-issues list: out of scope.** Kept: reading a 491 code as 雑誌コード,
  月号 and year, which Q2 needs.
- **Q2 (b).** An uncatalogued issue of a known magazine shows as that
  magazine's 月号, with 「欲しい」 and the cart button.
- **Q3 (a).** "Followed" is derived; nothing consumes it now.
- **Q4 (a).** An ISBN in a 号 becomes the 体現形's ISBN, an ASIN its Amazon URL,
  and a 458 JAN is reported and not stored (#305 takes it). A ムック scans as an
  ISBN (手引き pp. 1, 2, 3, 15).
- **Q5 (a).** `digital` is skipped; the physical half of `both` loads (#298).
- **Q6.** The 巻次 defers to NCR2018 and NDL practice (item 1 below).
- **Q7 (a).** A code that fails a check is left off, listed, and fails the run
  unless `--allow-skips`. The two キャラット sale dates a year early are
  reported only.
- **Q8 (a).** Neither change loads the 号–購入 links now; a follow-up does
  (D16). Owner's note for it: Amazon is one of few reliable sources of back
  issues, because CDJapan needs proxy shopping for anything older than about two
  months. It also matches a recorded receipt's uncatalogued magazine lines (RD
  D3; each keeps its 491 code) to the issues by code. First case: the 2025-12-25
  Shosen Book Tower receipt's three コミック百合姫 lines (`4912137390267`
  2026年2月号, `4910137391154` 2025年11月号, `4910137391055` 2025年10月号;
  owner, 2026-12-19).
- **Q9.** No 17-digit reading. The `9784` default stays; the owner clears the
  field with × (#279) and types the 13-digit code.
- **Q10 (a).** The 雑誌コード is a side table keyed by the 著作 (ADR-006 §3).

### Q11 and Gate 2 items (owner, 2026-12-19)

- **Q11: ガレット is 同人誌.** The 雑誌 and 号 step does not load ガレット,
  ガレットmeets or プチガレット; their records are listed in the run's report as
  waiting for #305, never dropped silently. The loader moves them into 同人誌
  in #305, after the trip.
- **Item 1: `巻.巻次` holds the issue's identifying 順序表示 as printed,** with
  no side table: its 巻次 when it prints one (`613号`), else its 年月次
  (`2025年12月号`). Grounds: NCR2018 #2.4.0.1
  (「逐次刊行物の個々の部分（巻号）を識別する表示を、逐次刊行物の順序表示として記録する。順序表示には、巻次と年月次とがある。」),
  #2.4.0.4 (as printed, Arabic numerals, 「第」 and 「号」 kept), NCR's core
  elements being the first and last issue's numbering only (#2.4.0.2, #0.5.1.2),
  and NACSIS-CAT VLYR F2.5 (年月次 in place of a missing 巻次). `巻次` stays NOT
  NULL, in the natural key `UNIQUE (表現形_id, edition_type, 巻次)`. A created
  issue gets the fixed form `2027年1月号`, only for magazines numbered by
  年月次. The owner checks the covers of 百合姫, キャラット and Kiss before the
  load.
- **Item 2: a pre-2026 code reads as the latest year before 2026 with its ones
  digit,** and the result states the year.
- **Item 3: the CHECK** is
  `isbn13_is_valid(書籍JANコード) AND 書籍JANコード ~ '^(192|491)[0-9]{10}$'`,
  added after a guard that stops the migration with the failing 体現形 ids
  (55000).

## Schema at a glance

Two migrations, after PTN's (D1): `20261222000200_shop_issue_origin.sql` (the
enum value alone, D7) and `20261222000300_shop_magazines.sql` (the rest). Names
in **bold** are new.

| Object                                   | Kind     | Key / notes                                                                                     |
| ---------------------------------------- | -------- | ----------------------------------------------------------------------------------------------- |
| `origin_source`                          | enum     | gains **`shop_issue`**, in a migration of its own (D7)                                          |
| **`著作_雑誌コード`**                    | table    | PK `著作_id` → `magazine_details`; `雑誌コード` UNIQUE, `^[0-9]{5}$` (D2)                       |
| `体現形_書籍JANコード_check`             | CHECK    | replaced: check digit and prefix, after a guard (D3)                                            |
| index on `体現形 (書籍JANコード)`        | index    | the lookup every magazine scan runs (D3)                                                        |
| **`magazine_code_reading`**              | type     | `雑誌コード`, `増刊`, `月号`, `year`, `year_inferred` (D4)                                      |
| **`read_magazine_code(text, date)`**     | function | a 491 code as its fields; NULL when not a valid 491 code; IMMUTABLE (D4)                        |
| **`magazine_issue(体現形)`**             | function | the stored code's reading, its decade from the issue's own date (D4)                            |
| **`numbered_by_date(magazine_details)`** | function | the magazine's issues use the 年月次 form (D6)                                                  |
| **`magazine_code_lookup(text)`**         | function | lookup by 491 code, with the uncatalogued reading (D5)                                          |
| **`ensure_magazine_issue(text)`**        | function | finds or creates an issue's 巻 and 体現形 from its code (D6)                                    |
| **`want_magazine_issue(text)`**          | function | 「欲しい」: the issue `want` (D6)                                                               |
| `record_purchase`                        | function | PTN's 17-argument signature unchanged, `CREATE OR REPLACE`; adds `jan` lines (D8)               |
| `check_origin`                           | trigger  | `shop_issue` rules (D7)                                                                         |
| `isbn_holding`                           | view     | gains `書籍JANコード`, `issue_year`, `著作_id`; keeps a 体現形 with a 491 code and no copy (D9) |
| `shop_copy`                              | view     | gains `書籍JANコード` (D9)                                                                      |
| **`shop_magazine`**                      | view     | one row per magazine with a 雑誌コード, for the offline lookup (D9)                             |

Every new function is SECURITY INVOKER, except `ensure_magazine_issue`, which is
SECURITY DEFINER (owner `postgres`, as `make_add_from_book` and `set_add_status`
are): it writes the new 体現形's `release_origin`, which `authenticated` may not
insert, so an origin is only written by a function that checks its source. Each
is STABLE or IMMUTABLE where it writes nothing, and gets explicit
`GRANT EXECUTE` to `authenticated` and
`REVOKE … FROM PUBLIC, anon, service_role, discovery_worker`, as RD and DP do
(#114 stays open). Writers run SERIALIZABLE and the app retries 40001 (ADR-007).
`COMMENT ON` text cites the spec and, where it explains a construct, ADR-001 §14
or ADR-006 §3 and §6 (CLAUDE.md, "ADR references in code").

## Decisions

### D1. Order of the migrations, and which must land first

`record_purchase` is re-created by three migrations before this one, and the
others in flight change its signature. This change does not.

| Function or object | Last defined on main                              | Must land before this change's migration                                                 |
| ------------------ | ------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `record_purchase`  | `20261221000200_discount_plan.sql` (15 arguments) | the tax fix `20261221000300` (PR #355: `brought_home`), then PTN `20261221000400` (#316) |
| `check_origin`     | `20261219000100_origins.sql`                      | nothing in flight touches it                                                             |
| `origin_source`    | `20261219000100_origins.sql`                      | nothing in flight                                                                        |
| `isbn_holding`     | `20261215000300_shop_views.sql`                   | nothing in flight                                                                        |
| `shop_copy`        | `20261218000100_shop_pending_copy.sql`            | nothing in flight                                                                        |
| `体現形` CHECK     | `20261206001100_apply_naming_rule.sql`            | nothing in flight                                                                        |

- **Choice:** both files sort after PTN's and after every migration already
  deployed (`20261222000200`, `…0300`, after kept-add-new-work's deployed
  `20261222000100`, #406; first named `20261221000900` and `…1000`). The
  `record_purchase` body is copied from PTN's migration as merged, with the
  `jan` branch added (D8), by `CREATE OR REPLACE` with the same 17 arguments, so
  its grants and comment's signature stay; the comment's text gains the `jan`
  line.
- **If PTN slips past this change:** this change copies the tax fix's body, and
  PTN, landing second, copies this one's (PTN D1 already says it reads whichever
  migration is latest when its first task runs). If the tax fix slips too, the
  same rule applies to it. The plan's first task checks `main` for these files
  and copies the latest body.
- **Why not a separate function for `jan` lines:** a receipt holds books and
  magazines together, and RD D12's copy, `duplicate` and prior-fact rules must
  apply to both in one transaction.

### D2. The 雑誌コード side table (Q10)

```sql
CREATE TABLE 著作_雑誌コード (
    著作_id integer PRIMARY KEY REFERENCES magazine_details (著作_id) ON DELETE RESTRICT,
    雑誌コード text NOT NULL UNIQUE CHECK (雑誌コード ~ '^[0-9]{5}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);
```

Plus its `update_modified_at()` trigger.

- **The FK goes to `magazine_details`, not `著作`:** only a magazine can have a
  雑誌コード, and the key says so without a trigger.
- **The code is the 本誌's,** as printed on its issues. The 手引き p. 2 gives a
  monthly's 本誌 an odd last digit and its 増刊 the next even one; no CHECK
  enforces odd (Design call 9).
- **No `FD:` line:** `著作_id` and `雑誌コード` are both keys.
- **Name:** `<owner table>_<fact>`, as `体現形_結合商標` (ADR-006 §3).
- **Rejected:** a column on `magazine_details` (Q10: a magazine with no code
  would hold a NULL; ADR-006 §3); a code per 表現形 (the code belongs to the
  title).

### D3. The check on 書籍JANコード (Gate 2 item 3)

- **The guard** runs first: it collects the ids of 体現形 whose `書籍JANコード`
  fails `isbn13_is_valid` and raises 55000 with `DETAIL '体現形_id: …'` when
  there are any. The prefix half needs no guard: the old CHECK already enforces
  it.
- **Then** `DROP CONSTRAINT 体現形_書籍JANコード_check` and add it again as
  `isbn13_is_valid(書籍JANコード) AND 書籍JANコード ~ '^(192|491)[0-9]{10}$'`.
  `isbn13_is_valid` is the EAN-13 check (モジュラス10 ウエイト3), the algorithm
  the 手引き gives for 491 codes (p. 10).
- **No uniqueness:** a pre-2026 code repeats every ten years. A plain index
  serves the lookup (the scale rule allows an index a real query needs).
- **Expected on euterpe:** nothing writes the column today, so the guard finds
  nothing; the dry run shows it before the real run (D19).
- **Rejected:** a `jan13_is_valid` (the same algorithm under a second name); a
  trigger (a CHECK suffices).

### D4. Reading a 491 code: SQL, JavaScript and Python over one case file

The rule (手引き pp. 1, 2, 4–5, 10), for `491 Y1 Z1–Z5 V1V2 Y2 C`:

1. **Valid** when it matches `^491[0-9]{10}$` and its check digit is right;
   otherwise there is no reading (NULL).
2. **雑誌コード** is Z1–Z5. **増刊** is true when its last digit is even (手引き
   p. 2).
3. **月号** is V1V2 when the 雑誌コード's first digit is 0 or 1 (the 月刊誌
   range, 手引き pp. 2–3) and V1V2 is 01–12; otherwise NULL (Design call 10).
4. **year:** Y1 of 2–9 gives `2000 + 10 × Y1 + Y2`, which must be 2026 or later
   (else year and 月号 are NULL; Y1 = 1 likewise). Y1 of 0 (pre-2026) gives the
   year ending in Y2, at most 2025, nearest the given date's year (ties: the
   later); with no date, the latest such year (item 2); `year_inferred` is true.

`read_magazine_code(code text, near date DEFAULT NULL)` returns
`magazine_code_reading`. **`magazine_issue(体現形)`** is
`read_magazine_code(t.書籍JANコード, coalesce(t.publication_date, t.release_date))`:
a stored code is read in the decade of the issue's own date (Design call 11),
the "function over the row" of item 1, a computed field in PostgREST, and what
ad-hoc queries for missing 百合姫 issues use.

**The fixed 年月次 form** is `format('%s年%s月号', year, 月号)`, unpadded
(`2027年1月号`): NCR2018 #2.4.0.4 records numbers as printed, and covers print
the month unpadded. `natural_sort` orders `2026年9月号` before `2026年10月号`.

**Three implementations, one case file** (Design call 12): SQL;
`app/shop/isbn.js` (`readMagazineCode(code, near)`,
`issueDesignation(year, month)`); `scripts/load/magazine_codes.py` (`read`,
`compose` for the loader's expected code, `designation`, `parse_volume_number`).
The shared `tests/magazine_code_cases.json` holds read cases (`code`, `near`,
`reading` or `null`), compose cases and form cases: the 手引き's example (09971,
2026年1月号 →
`4912099710165`), キャラット 2027年1月号 (`4912186330177`), 百合姫 2025年6月号
(`4910137390652`) and 2025年12月号 (`4910137391253`), the bad check digit
`4919137391253`, a 増刊 (`4912137400560`), a weekly-range code, 月号 `13`, Y1 =
2 with Y2 = 5, a pre-2026 code near each of two decades, a 978 ISBN and a 192
code. Read by pytest (Python, and SQL in one query) and by bun, as RD's
`tests/store_name_cases.json` is.

- **Rejected:** the loader calling the SQL function (its plan step is pure and
  tested without a database, as every step's is); a stored reading or generated
  column (ADR-006 §6).

### D5. Lookup by 491 code: a sibling of `isbn_lookup`

`magazine_code_lookup(code text)`, STABLE, returns the columns of `isbn_lookup`
(with `normalized_isbn` replaced by `書籍JANコード`) plus `catalogued boolean`,
`雑誌コード`, `月号`, `year`, `year_inferred` and `creatable boolean`. A 192
code raises 22023 with DETAIL `price_barcode`; any other input that is not a
valid 491 code raises 22023; NULL returns no rows. Rows, in order:

1. **Each 体現形 whose `書籍JANコード` is the code,** `catalogued` true, with
   its copies as arrays and `magazine_issue(t)`'s 月号 and year. Two issues ten
   years apart both appear.
2. **The issue catalogued without its code** (Design call 13): when the reading
   has a 月号 and a year and its 雑誌コード is a magazine's 本誌 code, that
   magazine's Japanese 表現形's 巻 of `edition_type` `雑誌` whose 巻次 is the
   fixed form, its 冊子 体現形, `catalogued` true, `書籍JANコード` NULL. This
   finds the issues whose codes the loader withheld (百合姫 2025年12月号 and
   2026年11月号 in the census).
3. **Otherwise, the uncatalogued reading:** when no row above has the reading's
   year, the magazine is known and the reading has a 月号 and a year, one row
   with every 体現形 column NULL, `catalogued` false, the magazine's `著作_id`
   and title, the reading, and `creatable`, true exactly when
   `ensure_magazine_issue` would create the issue: the magazine is
   `numbered_by_date(…)`, no 冊子 体現形 of that issue's 巻 holds another code
   (D6 step 4's `code_mismatch`), and some issue of the magazine has a 体現形
   to copy a 出版社 from (D6 step 5's `no_publisher`). So a catalogued
   2015年6月号 does not hide an uncatalogued 2025年6月号 that shares its code
   (Design call 14), and a line the lookup calls creatable is never refused by
   `ensure_magazine_issue` (groups 1–4 review, I1).
4. Otherwise nothing: an unknown 雑誌コード, a 増刊 code, or a code with no
   月号.

- **Why a sibling:** `isbn_lookup`'s normalization and 978/979 meaning don't
  apply, and its return type can't gain columns without a DROP that would break
  a shop version still cached on the phone.
- **Rejected:** extending `isbn_lookup`; returning JSON; leaving the codeless
  issue out (the owner would see 「未登録の号」 for an issue the database
  holds).

### D6. `numbered_by_date`, and creating an issue when the owner acts (Q1)

**`numbered_by_date(magazine_details)`** is true when the magazine's Japanese
表現形 has at least one 巻 of `edition_type` `雑誌` whose 巻次 matches
`^[0-9]{4}年([1-9]|1[0-2])月号$`, and none whose 巻次 matches `^第?[0-9]+号$`
(Design call 15). 百合姫 and キャラット are true; Kiss (`613号`) is false; a
magazine with no catalogued issue is false (no 出版社 to copy, and nothing says
how it numbers). Derived from the recorded 巻次, so it can't disagree with them
(ADR-006 §6).

**`ensure_magazine_issue(code text) RETURNS integer`** (the 体現形 id), called
by `want_magazine_issue` and by `record_purchase` (D8):

1. The code must read with a 本誌 雑誌コード that is a magazine's, a 月号 and a
   year; else 22023, DETAIL `unknown_magazine`, `not_an_issue` or `増刊`.
2. The magazine must be `numbered_by_date`; else 22023, DETAIL
   `not_numbered_by_date`.
3. The 巻次 is the fixed form; the 表現形 is the magazine's `ja` one
   (`is_original` first, then lowest id, as `apply_add` picks).
4. **Found:** the 巻 exists. Its lowest-id 冊子 体現形 is returned; with no
   `書籍JANコード`, the code is stored; with a different one, 22023, DETAIL
   `code_mismatch`. A 巻 with no 冊子 体現形 gets one, as in step 5, which needs
   a 出版社 to copy (else 22023, DETAIL `no_publisher`).
5. **Created:** `edition_run (表現形, '雑誌')` and the 巻 by
   `INSERT … ON CONFLICT DO NOTHING` then a read, so two calls racing for one
   issue meet on the key without a 23505 (SERIALIZABLE turns the collision into
   40001, which the app retries); the 冊子 体現形 with `版表示` `通常版`, the
   code, and the `出版社_id` and `出版者` of the magazine's latest issue
   (greatest `coalesce(publication_date, release_date)`, then highest id); its
   `release_origin` `shop_issue` (D7). When no issue of the magazine has a
   体現形 to copy them from (its 巻 entered without one), 22023, DETAIL
   `no_publisher`: the issue would have no 出版社.

**`want_magazine_issue(code text) RETURNS integer`** (the copy id): calls
`ensure_magazine_issue`; returns an existing copy unchanged (a replay, or an
issue already listed) when one is in `apply_add`'s tracked set (`pending`,
`research`, `queued`, `want`, `in cart`, `proxy request`, `ordered`,
`out of print`; lowest `copy_number`); else creates a `want` 個別資料 with its
`item_origin` `shop_issue`. The set is `apply_add`'s, not `NOT is_owned(status)`
(controller ruling, group 9 review): a `duplicate`, `damaged` or `digital-only`
copy doesn't absorb a want, as it doesn't stop a book add. Idempotent on the
issue, not on an op id (Design call 16): the outbox sends one write at a time,
so a want is never replayed after the copy was bought.

- **Rejected:** creating rows at scan time (Q1 (c)); a stored "numbered by date"
  flag (a second source of truth); `schedule = 'monthly'` (free text, and a
  monthly can be numbered by 通巻); the first draft's
  `list_magazine_issue(code, status)` with `in cart` (D10).

### D7. Origins for created issues (RD D22)

- **`origin_source` gains `shop_issue`:** "created by the shop from a magazine
  issue's 491 code, when the owner wanted or bought it".
  `ALTER TYPE … ADD VALUE` cannot be used in the transaction that adds it, and
  `deploy:migrate` runs each file in one transaction
  (`scripts/deploy/migrate.py`), so the value gets a file of its own, sorted
  first.
- **Who writes what:**

  | Path                                        | 体現形 origin                                | 個別資料 origin                                   |
  | ------------------------------------------- | -------------------------------------------- | ------------------------------------------------- |
  | `want_magazine_issue`                       | `shop_issue`                                 | `shop_issue`                                      |
  | `record_purchase` `jan` line creating issue | `shop_issue`                                 | `checkout` (`reconciliation` with `past_receipt`) |
  | `record_purchase` `jan` line, issue known   | unchanged                                    | `checkout` for a new copy, as an ISBN line        |
  | the 雑誌 and 号 loader step                 | `airtable_load`, side row `号` and record id | `airtable_load`, side row `号`                    |

- **No side table for `shop_issue`:** the source record is the 体現形's own
  stored 491 code. `check_origin` gains: a `shop_issue` 体現形 has a 491
  `書籍JANコード`; a `shop_issue` copy's 体現形 has one too; 23514 naming the
  row. The check fires where `check_origin` fires today (INSERT on 体現形 and
  個別資料, INSERT or UPDATE on the origin tables), so it holds when the row is
  made; clearing a code later is not checked (the provenance delta says "when it
  is recorded").
- `check_origin` is re-created whole from `20261219000100_origins.sql`, keeping
  #302's fix (side-table triggers also fire on DELETE).
- **Rejected:** `checkout` for the 体現形 (RD: a purchase never creates a
  体現形); `shop_add` (requires an add); `manual` (it would mark the shop's own
  writes as hand edits).

### D8. `record_purchase`: `jan` lines

- **A fourth line shape** beside RD D12's three:
  `{"jan": s, "price": …, "discounts": …}`. The key is `jan`, English like
  `isbn` (ADR-008 exempts the code name). There is no chosen-体現形 or new-issue
  key (the first draft's `体現形_id` and `new_issue`): the chooser is deferred
  (D11).
- **Resolving the line,** in the first pass over the lines, before any lock:
  1. The code must be a valid 491 code; a 192 code is 22023 DETAIL
     `price_barcode`, a bad check digit 22023, each naming the line.
  2. `magazine_code_lookup(code)` must give exactly one row: catalogued → its
     体現形 (storing the code when it has none, D5 step 2); not catalogued and
     `creatable` → `ensure_magazine_issue(code)`. Anything else is 22023 naming
     the line, DETAIL `not_placeable line=N` (no row, several rows, or one row
     not creatable). This is the spec's "places exactly one issue", and the
     board applies the same test offline (D11).
  3. The 体現形 joins `v_releases` and `v_isbn_releases`, so the second pass
     treats it exactly as an ISBN line whose ISBN was found: RD D12's copy
     choice, `purchased`/`duplicate`, prior status or `no_copy_to_attach`, work
     fact and origin. A created issue's line records `no_copy_to_attach` (Design
     call 17): its 体現形 existed when the copy was chosen, and the `shop_issue`
     origin made in the same transaction says it is new.
- **The change to the body is small:** one `ELSIF v_line ? 'jan'` in each pass,
  and the `isbn` branch of the second pass also taken by `jan` lines. No add is
  ever queued for a `jan` line.
- **Rejected:** a `{"magazine", "月号", "year"}` shape (the board always has the
  code, and the code is what gets stored); resolving shared codes by a guess (a
  2015 back issue and a 2025 issue print the same code; recording the wrong one
  is worse than an uncatalogued line).

### D9. The snapshot: views and `shop_magazine`

- **`isbn_holding`** gains `書籍JANコード`, `issue_year`
  (`(magazine_issue(t)).year`) and `著作_id`, appended by
  `CREATE OR REPLACE VIEW`, and its WHERE also keeps a 体現形 whose code starts
  491, so a catalogued issue with no copy answers a scan offline. Its rows with
  a NULL `isbn` are new to the app; ISBN lookups compare by equality and never
  match them.
- **`shop_copy`** gains `書籍JANコード`, so an issue's cards are found by code.
- **`shop_magazine`** (new, `security_invoker`): `著作_id`,
  `著作の優先タイトル`, `雑誌コード`, `numbered_by_date`. About ten rows.
- `app/shop/cache.js` adds `shop_magazine` to `SNAPSHOT_SOURCES` (order
  `著作_id`). The IndexedDB version doesn't change.
- `shop_pending_copy` gains `書籍JANコード` too, because `320_shop_views`
  requires its columns to equal `shop_copy`'s; it is always NULL or a 192 code
  there, since nothing makes an issue `pending`. `体現形_一覧` is unchanged: no
  reader needs the code.

### D10. The shop app: scanning, lookup and the result

- **`isbn.js`:** `acceptCode` accepts a 491 code with a valid check digit, read
  twice in a row as an ISBN is, returning `{code, kind, hint, last}` (`kind`
  `isbn` or `magazine`); 192 still hints `upper`. `handleCodes`'s pick moves
  here as `pickCode(codes)`: an ISBN, else a 491 code, else the first. So a
  frame of a 491 code and its 192 bar looks up the 491 code with no hint.
- **`scan.js`:** `submitTyped` accepts a 13-digit 491 code (after ×). `accept`
  routes 978/979 to `lookupIsbn` and 491 to `lookupMagazine`: online by
  `rpc('magazine_code_lookup')`, offline from `isbn_holding` and `shop_magazine`
  by D5's steps mirrored in JS.
- **Results:** a catalogued row renders as a volume's does today (owned with
  「カゴに入れる」 behind the confirmation; listed, as its cards; known only).
  The uncatalogued reading renders as `{magazine} {年月次}`, 「未登録の号」,
  with 「欲しい」 and 「カゴに入れる」 when `creatable`, and, when
  `year_inferred`, 「{year}年と推定（2025年以前のコード）」. Not creatable: the
  same lines, no buttons. No row: 「データベースにありません」, no add.
- **「欲しい」** queues an outbox entry of a new kind, `issue_want`,
  `{op_id, kind: "issue_want", payload: {code}}`, replayed as
  `rpc('want_magazine_issue', payload)` through `withRetry`. A 22023 refusal
  goes to 要確認 by the existing `classifyError` rule, labelled
  `{magazine} {年月次}`. The result shows 「欲しい ✓」 and the pending count;
  the copy appears from the next snapshot.
- **「カゴに入れる」 on an uncatalogued issue** puts a board line, as RD D13's
  「カゴに入れる」 on an owned volume puts an ISBN line: kept in the `cart`
  store under `jan:<code>:<uuid>` as `{key, jan, label, added_at}`, sent as
  `{"jan": code}`. Nothing is written until the purchase is recorded, and
  「カゴから外す」 just drops the line (Design call 1).
- **Rejected:** the first draft's `issue` op with status `in cart` and board
  lines read from the outbox (two paths to one purchase, and a copy left
  `in cart` when the owner changes their mind); making the copy online only (the
  owner shops offline).

### D11. The 会計 board

A 491 code scanned or typed on the board (RD D13's 「＋ スキャンして追加」) is
classified from the snapshot with D5's rows:

- **Exactly one row, catalogued, or not catalogued and creatable:** a `jan`
  line, as an ISBN line is in RD D13, with the same further-copy confirmation
  and 「複本」 mark. A catalogued issue's copy `in cart` is taken by the
  purchase, as for ISBN lines.
- **Anything else** (no row, several rows, one row not creatable): an
  uncatalogued line of kind `magazine` (RD D3) with the code filled in and the
  label prefilled with the magazine's title and 年月次 when the reading names
  them, else empty for the owner to type (Design call 2).
- **Offline, "creatable" is `shop_magazine.numbered_by_date` alone** (controller
  ruling, 2026-12-21): the snapshot can't see D5 step 3's other two conditions
  (another code on that issue's 冊子, no 出版社 to copy). In the rare case they
  disagree, the server refuses the purchase with DETAIL `not_placeable line=N`,
  and 「ボードに戻す」 puts line N back as an uncatalogued `magazine` line with
  its code and label, so nothing is lost and the owner records it again
  (`invalid_code line=N` comes back the same way).
- **No chooser** (Design call 3): the deferred 「どの号ですか？」 dialog. The
  line still records the purchase, and its code lets the Q8 follow-up attach it
  to the right issue later.
- **Refusals** (a stale snapshot placed a code the server can't): the purchase
  is refused whole, goes to 要確認, and 「ボードに戻す」 restores the board, as
  for any refusal (RD D13). A refusal naming a `jan` line (`not_placeable` or
  `invalid_code line=N`) comes back with that line already uncatalogued, as
  above; the refused entry keeps the refusal's DETAIL for this.

### D12. The loader step for 雑誌 and 号

**Wiring.** `scripts/load/magazines.py`, `step(conn, records, report)`. In
`config.AIRTABLE_TABLES`, `"雑誌": "tblLmf6jJQaXMOw8i"` and
`"号": "tbln0j9HE34uKopkl"`; `PRIMARY_FIELD` `"雑誌": "雑誌名"`,
`"号": "title"`; both map to `magazines.step` in `STEPS`, placed after `書籍`
and before `購入`, which runs once per run, as `volumes.step` does for two
tables. `--only 雑誌 号` runs it alone. The field ids are from the 2026-12-04
export; the owner's re-export is diffed before the step runs (a plan task).

**ガレット (Q11).**
`config.DOUJINSHI_MAGAZINES = {"ガレット", "ガレットmeets", "プチガレット"}`,
matched against 雑誌名 after NFKC and trimming, case ignored; such a 雑誌 and
every 号 linking it load nothing and get one report line each, kind
`awaiting-doujinshi` (not failing), detail "moves to 同人誌 in #305". Names, not
record ids, because this design may not read Airtable (Design call 4).

**A 雑誌 record** becomes a 著作 (title 雑誌名, 典拠形アクセス・ポイント by
`access_points.assign`, 読み NULL; `Romanized name` counted, not loaded, Design
call 5), one 表現形 (`ja`, `is_original`, or `en` by `LANGUAGE_FOR_COUNTRY`),
`magazine_details` (`schedule` as is, `notes`), its `demographic` as a
classification 付与 (source `所有者`: `shounen` 少年, `seinen` 青年, `shoujo`
少女, `josei` 女性 as 対象利用者; `yuri` 百合 and `BL` BL as 著作の形式, Design
call 6; `none / all` nothing; a missing term `unresolved`), and
`著作_雑誌コード` when the codes agree. Its 著作 keeps the default `連載状況`
`連載中`; D15 keeps the worker away regardless.

**A 号 record** is skipped (`skipped`, failing) when it links no loaded 雑誌,
has no status, or carries a 491 code and has a `volume number` the parser can't
read. `digital` gets `digital-not-loaded` (not failing). Otherwise: a 巻 of
`edition_type` `雑誌` (and its `edition_run`), 巻次 from `parse_volume_number`,
title the 号's; one
冊子 体現形 of the magazine's first 出版社 link, `版表示` `通常版`, its dates,
Notes and codes; one 個別資料 in the 号's status; for `both`, a
`digital-not-loaded` line for the digital half; `purchases` and `stories` links
counted in the summary (Q8); origins `airtable_load` with side row `号` (RD
D22's loader rule).

**`parse_volume_number`** (NFKC, trimmed): a year and month (`2026-04`,
`2026.4`, `2026/04`, `2026年4月`, `2026年4月号`, and `25.10` as 20YY when that
month is within twelve months of the 号's own date, never without one) → 巻次
`2026年4月号`; a number (`613`, `613号`, `第613号`, `No.613`, `#613`) → `613号`;
anything else → skipped, detail "volume number not read: enter the year and
month (2026-04) or the number (613)" (Design call 7). **Gate 4 fix (owner,
2026-12-21):** a 号 with no 491 code whose `volume number` reads in neither
shape keeps it as typed, trimmed and otherwise unchanged, as its 巻次, as #394
sends a shop add's typed 巻次; the report lists it as `issue-number-as-typed`
(not failing), naming the typed value. A near-date two-digit-year reading still
wins (`25.10` near 2025-10 is `2025年10月号`); only a failed or refused reading
falls back, so リスアニ！'s `50.5` is 巻次 `50.5` and YOUNG MAGAZINE USA's
`2025.08.08` is `2025.08.08`. A 号 with a 491 code must still read, because the
code's month and year are checked against it; it stays `skipped`. Such a 巻次
matches neither of `numbered_by_date`'s patterns, and copies of one number share
its 巻 as before. An empty `volume number` is still skipped.

**Codes** (from the barcode field's text, NFKC, digits and `X` only): a 13-digit
`491…` code, checked below; an ISBN through `isbn.py` (a clash is
`isbn-conflict`); an ASIN (`B0` and 8 characters) → `amazon_url`
`https://www.amazon.co.jp/dp/<ASIN>`; anything else (a 458 JAN, a typo) not
stored, `jan-not-stored` (not failing).

**The magazine's 雑誌コード:** from its loaded 号's 491 codes that pass the
check digit and have an odd 雑誌コード. One value → recorded; several → none,
`magazine-code-disagrees` (not failing); none → none.

**Each 491 code is kept only when** its check digit is right; when
the 雑誌コード
is known and the 号 dated, it equals `compose(雑誌コード, month, year)` or the
same with 雑誌コード + 1, a 増刊 (Design call 8); and when another 号 of the run
has the same code, this 号's expected code is known and equals it. So 百合姫
2026年9月号 keeps `4912137390960` and 11月号 loses it; Kiss 613号 and 626号 both
lose `4910029930447`. A failing code is `code-withheld` (failing), detail the
code and the rule, `candidates` the expected code; the issue's other fields
load.

**Sale dates** outside six months before to one month after the 月号's month get
`issue-date-suspect` (not failing; Q7).

**Report kinds added:** `awaiting-doujinshi`, `digital-not-loaded`,
`jan-not-stored`, `magazine-code-disagrees`, `code-withheld`,
`issue-date-suspect`, and (Gate 4) `issue-number-as-typed`.

**The census's fixes are the owner's, in Airtable** (#54 gets a section once the
plan is approved): 百合姫 2025年12月号's check digit (`4919137391253` →
`4910137391253`); the codes on 百合姫 2026年11月号, キャラット 2026.04 and Kiss
626号; キャラット 2025.12 and 2025.6's sale dates. Until then the run lists them
and fails without `--allow-skips`.

### D13. i18n (`app/shop/i18n.js`, Japanese first)

| Key                  | ja                                     | en                                      |
| -------------------- | -------------------------------------- | --------------------------------------- |
| `wantIssue`          | 欲しい                                 | Want                                    |
| `issueNotCatalogued` | 未登録の号                             | Issue not in the database               |
| `notInDatabase`      | データベースにありません               | Not in the database                     |
| `yearInferred`       | {year}年と推定（2025年以前のコード）   | Year assumed: {year} (code before 2026) |
| `invalidCode`        | ISBNまたは雑誌コードが正しくありません | Not a valid ISBN or magazine code       |

The issue title is `{magazine} {年月次}` in both languages. `invalidIsbn` stays
for the add form. 「欲しい」 is the owner's word from Gate 1; the `want` status
itself reads 「買いたい」 since #299. The first draft's `whichIssue` and
`newIssue` keys go with the chooser.

### D14. Glossary and domain docs (ADR-008)

The rows 順序表示, 年月次, 月号, 増刊, 本誌 and 通巻 are on this branch
(`docs/domain/glossary.md`, sourced, unverified). The implementation fills their
Schema column, and 雑誌コード's, with the identifiers once they exist
(`著作_雑誌コード`, the reading's `雑誌コード`, `月号`, `増刊`), which the
db:test check needs. The 定期刊行物JANコード row already covers both layouts.
`identifiers.md` gains the pre-2026 layout and year rule, the 増刊 odd/even rule
and the ムック note, each with its 手引き page (an implementation task).

**Japanese identifiers in this design:** `著作_雑誌コード`, `雑誌コード`,
`増刊`, `月号`, and the existing `書籍JANコード`, `体現形`,
`著作の優先タイトル`. Everything else is English.

### D15. The discovery worker skips magazines (new in this revision)

- **The problem:** `scripts/discover/series.py`'s `_LATEST` takes every `ja`
  表現形 with a 体現形 whose 著作 is not 完結 or 打ち切り, per `edition_type`,
  and `_VOLUMES` marks each 巻 with a 体現形 lacking an ISBN as awaiting one.
  Loaded magazines match both: the first 03:30 run after the load would treat
  each magazine as a followed series and look up every ISBN-less issue at NDL,
  dozens of requests that can't match.
- **Two more queries do the same** (found in review, g5–6):
  `scripts/load/ndl.py` `_SELECT`, the worker's daily ISBN lookup (and
  `mise run load:isbn`), takes every ISBN-less `ja` 冊子 体現形, so it would
  search NDL for each issue every 30 days; and `scripts/discover/search.py`
  `_FOLLOWED` gives every followed `ja` 表現形 a monthly `ndl_search` source,
  magazines included (they keep the default `連載中`, D12).
- **Choice:** every query that picks what the worker sends to NDL skips
  magazines:
  - `series.py` `_LATEST` (the followed runs) and `_VOLUMES` (the volumes
    awaiting an ISBN) exclude `edition_type = '雑誌'`;
  - `ndl.py` `_SELECT` (the ISBN lookup) excludes `edition_type = '雑誌'`;
  - `search.py` `_FOLLOWED` (the title-search sources) excludes a 著作 with a
    `magazine_details` row. That row marks a magazine even before any issue is
    catalogued (a magazine whose 号 were all skipped, or one entered by hand),
    which a test on its 巻' `edition_type` would miss. `discovery_worker` gains
    `SELECT` on `magazine_details` for it.

  One pytest in the existing discovery tests pins all four: beside an ordinary
  series, a magazine with an ISBN-less 雑誌 issue yields no Run, no awaiting
  volume, no `_SELECT` row and no `ndl_search` source. No NDL request is made by
  the test (the NDL client is faked, as in every discover test).

- **Not changed, and why:** `adds.py`'s `_DUE_MARKS` reads
  `release_awaiting_ndl`, whose rows come only from shop adds by ISBN, and only
  with an ISBN; `adds.py`'s title match over every 著作 sends no request (it
  reads an add's own NDL record); `authority.py`'s `_ISBNS` takes only 体現形
  with an ISBN, and is owner-run; the OAI harvest is not driven per series.
- **Deploy order follows:** the worker is rebuilt before the magazine load runs
  (D19).
- **Rejected:** setting 連載状況 on loaded magazines (that marks them as not
  followed, which is false, and it would leave `_VOLUMES` matching); a column or
  flag (the `edition_type` already says it).

### D16. The Q8 follow-up and #253's "issue links awaiting shop-magazines"

- RD's purchases loader counted each 購入's `issues` links and loaded none. They
  wait for the Q8 follow-up, which needs this change's issues loaded first. That
  follow-up also attaches uncatalogued `magazine` lines (from receipts and from
  the board's fallback, D11) to issues by code, and adds the deferred chooser if
  the owner still wants it.
- **Filed as #357** (a sub-issue of #297; Design call 19). A search for "号
  links", "magazine purchases", "magazine", "491" and "雑誌" had found no issue
  for it (2026-12-20). #253's checklist line points at it.

### D17. Candidate amendment to ADR-001 §14 (written at archive)

> **Amended (shop-magazines):** an issue's `巻次` holds its identifying 順序表示
> as printed (NCR2018 #2.4.0.1): its 巻次 when it prints one, else its 年月次.
> Each magazine's 雑誌コード is a row of `著作_雑誌コード`. An issue nobody has
> catalogued gets rows only when the owner wants or buys it by its scanned code,
> and only for a magazine whose issues are numbered by 年月次.

No new ADR.

### D18. Spec deltas edited by this revision

Validated with `mise exec -- openspec validate shop-magazines --strict`.

- **client/shopping-pwa:** "Scan a barcode" rebased on main's current text
  (camera released on leaving the view, #332; an owned volume's 「カゴに入れる」
  behind a confirmation; "One ISBN on a scan result"), with the magazine parts
  added. The first draft dropped those three, which would have undone
  shop-adds-polish at archive. An owned issue now has 「カゴに入れる」 as an
  owned volume does. New scenario: "An uncatalogued issue put in the cart". The
  board requirement drops the chooser: a code that places more than one issue
  becomes an uncatalogued line.
- **catalog/purchases:** a `jan` line is accepted only when the code places
  exactly one issue; the chosen-体現形 and new-issue options are removed. It
  stays an ADDED requirement beside "Recording a purchase in one step", which
  RD, DP, the tax fix and PTN all modify; this change doesn't touch its text.
- **catalog/magazines:** "Acting on an uncatalogued issue creates it": wanting
  or buying creates; putting in the cart writes nothing.
- **catalog/provenance:** the cart no longer creates; the code rule holds when
  the origin is recorded.

## Ordering with the other in-flight changes

1. **The tax fix (PR #355)** merges and deploys (README step 20).
2. **PTN (#316)** merges and deploys (README step 21).
3. **This change** merges with its `record_purchase` copied from PTN's (D1), and
   deploys (README step 28).
4. **Archive order: receipt-details before shop-magazines.** RD's delta still
   carries a MODIFIED "Scan a barcode" whose text equals main's today; archived
   after this change, it would overwrite the magazine parts. RD also creates
   `catalog/provenance`, which this change adds to. DP's and PTN's archives
   touch requirements this change doesn't modify, so their order doesn't matter.

Steps 1 and 2 are not this change's to do. If either is still open when this
change's implementation starts, D1's rule applies: copy the latest body on
`main`, and the later change copies this one's.

## Deploy

README step 28 (`main`'s steps run to 27, kept-add-new-work's). Each command one
line.

1. Mac: `deploy:tunnel`, then `deploy:migrate -- --dry-run` (expected: the two
   files listed, nothing applied), then the real run. The guard (D3) is expected
   to find nothing; if it stops, it names the 体現形 ids to fix in Studio.
2. Mac: `deploy:sync` (the shop files). The shop updates through its version
   check. The migration goes first: the new app calls `magazine_code_lookup`,
   which the old database lacks.
3. **Owner on euterpe: rebuild and restart the worker** (step 28.4, as step
   25.6), so the discovery run skips magazines (D15). Check: the worker's log
   shows the next run scheduled.
4. **Owner, Airtable:** the census fixes (D12, #54); then the re-export of
   `airtable_schema.json`, which Claude diffs against the committed one.
5. **Owner, Mac:** the whole load (`--no-images`) into a throwaway database
   (the 雑誌 step needs the 出版社 loaded), then
   `mise run load -- --no-images --only 雑誌 号` against euterpe (step 11). The
   step makes no NDL request. The report lists ガレット's records as
   `awaiting-doujinshi`. **Only after step 3.**
6. **Check:** a real 百合姫 issue's code scanned in the shop shows owned; a
   read-only query of `著作_雑誌コード` over the tunnel; the next worker run's
   report has no magazine titles. The change issue gets a "Deployed to euterpe"
   comment.

Rolling back is a new migration that restores `record_purchase`, `check_origin`
and the views, and drops the new functions and table (the enum value stays: a
value can't be dropped), and the shop files from the previous commit.

## Tests (each carries its weight)

- **pgTAP, one new file `supabase/tests/380_magazines.test.sql`,** one world:
  百合姫 (`13739`; 2026年4月号 owned with its code, 2026年5月号 `want` with its
  code, 2025年12月号 with no code), Kiss (`02993`, `613号`), and two issues ten
  years apart sharing a pre-2026 code. Assertions: the side table's keys and
  CHECK; the new CHECK (bad check digit refused, repeated valid code allowed);
  the guard's 55000 (a row inserted with the CHECK dropped, in the test's
  transaction); `magazine_code_lookup`'s four row kinds and its errors;
  `numbered_by_date` for both magazines; `ensure_magazine_issue` and
  `want_magazine_issue` create, replay, reuse a codeless 巻 and store its code,
  refuse Kiss and an unknown code; `record_purchase` `jan` lines (a wanted
  issue, an uncatalogued issue created, a shared code refused, a bad check
  digit, a 192 code); origins and `check_origin`'s `shop_issue` rule. The
  reading itself is the case file's.
- **pytest:** `tests/load/test_magazine_codes.py` (the case file through Python
  and, in one query, SQL); `tests/load/test_magazines.py` (the step's plan as
  pure functions over the census cases, and one database test that loads and
  re-loads, extending the `test_load_end_to_end.py` world); one discover test
  for D15.
- **bun** (`tests/app/test_shop_isbn.py`): the case file through `isbn.js`, and
  `acceptCode`/`pickCode` cases (a 491 code read twice; 491 with its 192; a
  ムック's 978 with its 192), in the one bun process the file already runs.
- **WebKit stack** (`tests/deploy/test_shop_stack.py`), two tests on the
  existing `world` fixture, which gains 百合姫 and its issues:
  1. **Scan and want:** online, type an owned issue's code (owned); offline, the
     wanted issue's code (its card); an unknown magazine's code
     (「データベースにありません」); キャラット-style
     2027年1月号 (「未登録の号」, tap 「欲しい」); go online and read the
     new 巻 and `want` copy.
  2. **At the till:** on the board, scan the listed issue's code, an
     uncatalogued creatable issue's code, the shared pre-2026 code and an
     unknown one; record; read each line's copy or uncatalogued row.
- **Not added:** a WebKit test per result kind, or for the cart button on an
  uncatalogued result (the board line is RD D13's code path, which its tests
  cover; bun and pgTAP cover the rules).

## Risks

- **Three changes re-create `record_purchase` in two days** (tax fix, PTN,
  this). A body copied from a stale migration silently drops another change's
  argument or rule. Mitigation: D1's rule, and the plan's first task diffs the
  copied body against the latest migration on `main`; PTN's and the tax fix's
  pgTAP keep running.
- **The discovery worker** (D15): loading magazines before the worker is rebuilt
  sends NDL requests for every issue at the next 03:30 run. The deploy order
  puts the rebuild first, and step 5 says so.
- **The Airtable census is two days old.** The owner may have added 号 or fixed
  codes since; the re-export diff and the dry run show it. Unread values may not
  parse (Design call 7; "Airtable checks wanted").
- **Archive order** (Ordering 4): archiving this before RD loses the magazine
  parts of "Scan a barcode".
- **A stale snapshot at the till** can place a code the server refuses; the
  purchase goes to 要確認 and back to the board (D11), costing a minute at the
  register.
- **Time:** Gate 2, Gate 3, about a day and a half of implementation, the
  owner's Airtable fixes and the deploy before about 2026-12-24. The cut line in
  "Pre-trip scope" keeps the till working if 「欲しい」 slips.

## Open findings on files this change touches

Searched 2026-12-20 with
`gh issue list -R othiym23/manga-db --state open --search "<name> in:title,body"`
for `isbn.js`, `scan.js`, `cache.js`, `cart.js`, `sync.js`, `app.js`, `i18n.js`,
`receipt.js`, `sw.js`, `index.html`, `shop.css`, `record_purchase`,
`isbn_lookup`, `isbn_holding`, `shop_copy`, `check_origin`, `origin_source`,
`magazine_details`, `config.py`, `__main__.py`, `report.py`, `ledger.py`,
`volumes.py`, `test_shop_stack`, `test_shop_isbn`, `300_purchases`,
`320_shop_views`, `340_provenance`, `identifiers.md`, `glossary.md`,
`deploy/README`, `書籍JANコード`, `purchase_line_uncatalogued`, `uncatalogued`
and `release_pending_copies`.

- **#314** (`app.js`, a sync pass skipped for another tab's lock is not
  retried): **left open.** The `issue_want` entry rides the same outbox and
  inherits the gap only with two tabs open; the fix is the sync loop's, not this
  change's.
- **#295** (flaky `test_cart_undo_restores_status`, `cart.js`): **left open.** A
  test this change doesn't touch; cause unknown (#314 is a candidate).
- **#316** (`record_purchase`): ordered before this change (D1), not fixed here.
- **#291** (a /receipts/ page; names `record_purchase`): unrelated.
- **#114** (default EXECUTE on new functions): **left open.** Every new function
  here grants explicitly.
- **#111** (`deploy/README.md`, secrets in `env` argv): **left open.** Step 28
  uses the same `MIGRATE_DSN` form as steps 20 and 21; the README-wide fix is
  separate.
- **#282, #350, #253** (`deploy/README`): other steps; not touched.
- **#137, #138** (`ledger.py`): used, not edited; this step's natural keys are
  never empty and it writes no jsonb.
- **#149, #168, #324** (`volumes.py`): not edited; the magazine step is its own
  module.
- **#54** (Airtable data fixes): gains this change's census section (D12).
- **#305** (ガレット), **#298** (digital issues), **#312** (enter a 同人誌 in
  the app, which mentions uncatalogued lines): related, not touched.
- Closed since the first draft: #302, #244, #245, #246 (by RD), #307 (by #308),
  #272 (by private-app-icons).

No open finding names `isbn.js`, `scan.js`, `cache.js`, `sync.js`, `i18n.js`,
`isbn_lookup`, `isbn_holding`, `shop_copy`, `check_origin`, `magazine_details`,
`config.py`, `report.py`, `identifiers.md` or the test files.

## Size

By the real work:

| Part                                                                                                                      | Estimate                 |
| ------------------------------------------------------------------------------------------------------------------------- | ------------------------ |
| Migrations: enum value; side table, CHECK and guard, reading, lookup, ensure and want, `jan` lines, origins, views        | 3 h                      |
| pgTAP `380`, the case file and its runners, `manga.sql`                                                                   | 2 h                      |
| Loader step, `magazine_codes.py`, report kinds, config, pytest; the discover filter and its test                          | 3.5 h                    |
| App: `isbn.js`, lookup and results, the `issue_want` op, the board's `jan` line and fallback, i18n, bun, two WebKit tests | 4 h                      |
| Docs: glossary Schema column, `identifiers.md`, README step 28                                                            | 0.5 h                    |
| **Total**                                                                                                                 | **13 h, about 1.5 days** |

Down from the first draft's 2.1 days by dropping the chooser and the outbox cart
path. The owner's Airtable fixes, re-export, worker rebuild and load run are
extra.

## Scenario → test plan

| Delta, scenarios                                                                          | Test                                  |
| ----------------------------------------------------------------------------------------- | ------------------------------------- |
| magazines: code recorded, malformed refused, one code one magazine                        | pgTAP 380                             |
| magazines: bad check digit refused, valid stored, repeated pre-2026 allowed               | pgTAP 380                             |
| magazines: lookup (catalogued, codeless, uncatalogued, 通巻, unknown, bad, shared, older) | pgTAP 380                             |
| magazines: reading (2026, pre-2026, the 月号's year, out of range, 増刊)                  | case file: pytest (Python, SQL), bun  |
| magazines: acting (want, replay, unknown refused, 通巻 refused)                           | pgTAP 380; WebKit 1                   |
| magazines: into the cart (nothing written)                                                | WebKit 2 (no row before recording)    |
| purchases: wanted, uncatalogued created, shared refused, unknown refused, bad digit       | pgTAP 380; WebKit 2                   |
| provenance: want, buy, no code refused                                                    | pgTAP 380                             |
| shopping-pwa: the existing scan scenarios                                                 | existing WebKit and bun tests         |
| shopping-pwa: owned issue, wanted offline, uncatalogued, unknown, typed after ×           | WebKit 1                              |
| shopping-pwa: owned issue's cart confirmation; uncatalogued put in the cart               | WebKit 2                              |
| shopping-pwa: 通巻 magazine's issue                                                       | pgTAP 380 (`creatable`); bun (render) |
| shopping-pwa: price bar under a magazine code; a ムック                                   | bun (`pickCode`, `acceptCode`)        |
| shopping-pwa board: listed issue, owned bought again, shared code, unknown                | WebKit 2; pgTAP 380 (duplicate)       |
| airtable-loaders: every scenario                                                          | pytest `test_magazines.py`            |
| (D15, no scenario) worker skips magazines                                                 | pytest, discover                      |

The plan gives each row its test names.

## Airtable checks wanted (not read for this design)

Airtable reads are pre-approved, but this revision made none. Before the plan is
final, read (or ask the owner to confirm):

1. **The re-export diff** of `airtable_schema.json` against the 2026-12-04 one:
   the 雑誌 and 号 field ids and names D12 uses, and any new field.
2. **Every 号's `volume number`** by magazine, to confirm the parser's forms
   cover them. In particular the Comic Market catalogue, which #54 moved to
   雑誌/号 on 2026-12-12: its numbers may read like `C107`, which the parser
   rejects (Design call 7).
3. **Whether the census's code errors are fixed** (D12's list), and whether 号
   were added since 2026-12-18 (the owner is backfilling 百合姫).
4. **The ガレット names** as typed in 雑誌名, and their record ids, so the plan
   can match by id.
5. **The `demographic` and `status` values** in use, against D12's maps.

## Design calls for Gate 2

Each is Claude's call, not yet seen by the owner, with a recommendation.

1. **「カゴに入れる」 on an uncatalogued issue puts a board line; nothing is
   written until the purchase is recorded** (D10). Narrows Q1 (c), which had the
   cart create the issue through the queue. Recommend: accept. One path to one
   purchase, and an issue the owner carts and then puts back leaves no rows.
2. **A code the board can't place becomes an uncatalogued `magazine` line,
   prefilled** (D11). Recommend: accept; it is RD's existing line kind, and its
   code keeps it matchable.
3. **No chooser before the trip** for codes shared by two issues (D11). Only a
   pre-2026 code with a catalogued issue ten years older triggers it. Recommend:
   defer to the Q8 follow-up.
4. **ガレット matched by name** until the re-export gives record ids (D12).
   Recommend: accept, and switch to ids in the plan if the read is allowed.
5. **`Romanized name` not loaded** (D12): no column holds it; counted.
   Recommend: accept.
6. **`yuri` and `BL` load as 著作の形式 terms** (D12): they are genres, not
   audiences, and dropping them loses 百合姫's defining tag. Recommend: accept.
7. **An unreadable `volume number` fails the run** until fixed in Airtable
   (D12), as codes do (Q7). Recommend: accept, but first read the values
   (Airtable check 2); if the Comic Market catalogue uses `C107`, add that form
   rather than make the owner retype it.
8. **A 増刊 code passes the loader's pattern check with 雑誌コード + 1** (D12).
   Recommend: accept; otherwise every loaded 増刊 issue is withheld.
9. **No CHECK that a 雑誌コード is odd** (D2): the rule is stated for monthlies.
   Recommend: accept.
10. **"Monthly" is the 雑誌コード's 月刊誌 range** (first digit 0 or 1), not
    `schedule` (D4). Recommend: accept; the code says how to read its digits.
11. **A stored code's decade comes from the issue's own date** (D4). Recommend:
    accept.
12. **Three implementations of the reading, one case file** (D4). Recommend:
    accept; each runs where the others can't (the phone offline, the loader's
    pure plan).
13. **The lookup finds an issue catalogued without its code by its 年月次**
    (D5). Recommend: accept; the loader withholds codes, and those issues must
    not show as unregistered.
14. **The uncatalogued reading is also returned beside a catalogued issue of
    another year** (D5). Recommend: accept.
15. **`numbered_by_date`: at least one fixed-form 巻次 and no bare 巻次** (D6).
    Recommend: accept.
16. **「欲しい」 is idempotent on the issue, with no op-id table** (D6).
    Recommend: accept.
17. **A created issue's purchase line records `no_copy_to_attach`** (D8), with
    the `shop_issue` origin saying the issue is new. Recommend: accept; a new
    `prior_kind` value would add a migration and a spec line for a fact the
    origin already records.
18. **Uncatalogued 増刊 get no add** (D6): their 巻次 form is unknown. Do you
    buy 増刊 of 百合姫 or キャラット, and what does the cover print (for
    example 「2026年5月号増刊」)? Recommend: defer; answer when convenient.
19. **File the Q8 follow-up at Gate 2 approval** (D16), as a sub-issue of #297,
    and point #253's "issue links awaiting shop-magazines" line at it.
    Recommend: accept.
20. **The discovery worker skips `edition_type` 雑誌** (D15), with a worker
    rebuild before the load. Recommend: accept; without it the first run after
    the load sends NDL requests for every issue.
21. **Gate 3 on the light path** (docs/workflow.md): `tasks.md` as the plan, no
    `plan.md`, to fit the trip. The design is long, but most of it is settled,
    and the remaining work is mechanical. Recommend: the owner's choice; Claude
    suggests it.
