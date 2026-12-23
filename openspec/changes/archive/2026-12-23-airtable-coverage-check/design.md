# Design: Airtable coverage check

Gate 2 draft (2026-12-23). The proposal and spec delta were approved at Gate 1.
This design says how they are built. The plan (`plan.md`) comes after Gate 2.
Decisions marked "(my call)" are settled unless the owner objects. Only the
three questions at the end change what gets built.

## Context

See proposal.md, Why.

- **Steps.** `run_load` (`scripts/load/__main__.py`) fetches the tables in
  `config.AIRTABLE_TABLES` (12 of the base's 14 as of 2026-12-23; 雑誌 and 号
  share one step, as 紙単行本 and 書籍 do). It runs one SERIALIZABLE step per
  table, each in its own transaction, retried by `db.retry_serializable` with a
  fresh `Report` for each attempt. Two tables are never fetched: 電子単行本
  (#451) and 掲載 (#19).
- **Ledger.** `ingest.load_source` maps `(source_table, source_record)` to each
  row a record produced (ADR-006). `ledger.apply` returns a key for every row it
  created, updated, adopted or kept. It returns none for a row deleted in
  Postgres (KEPT_DELETED). Twins and copies point at the same target.
- **Report.** `scripts/load/report.py` has about 50 kinds, and
  `FAILING = {SKIPPED, MERGED, UNRESOLVED, EVENT_UNPARSED, CODE_WITHHELD}`.
  MERGED means two things:
  - the record folded into a twin that loaded (出版社, レーベル, 販売店, 購入);
  - none of its group loaded (紙単行本 巻次 clusters, and ISBN-less records in
    an ambiguous ISBN group).
- **Removed links today.** `ledger.withdraw` (doujinshi D16) already deletes
  link rows a record stops giving, keeps edited ones as KEPT_EDITED, and leaves
  shared rows to their other sources. Only doujinshi (4 link tables) and
  magazines (2) call it. The other link tables either say nothing (pen names,
  circle memberships: #61) or report GONE and keep the row (publisher
  relationships, credits, series memberships, 著作 relations).
- **Fields.** `test_cli.py` checks the primary fields against
  `airtable_schema.json`. Nothing checks the other fields: 178 fields across the
  12 loaded tables.

## Refreshed 2026-12-23

The proposal waited at Gate 1 from 2026-12-12 and was rebased onto main on
2026-12-23. The facts above are re-checked against main. What changed:
`adopt-creator-authority` merged; 同人誌, 雑誌, 号 and 購入 gained loaders;
doujinshi-loads added `Desired.adoptable` for owner edits to adoptable columns.
#61 is still open: `ledger.report_gone` still reports only a whole record gone
from Airtable. The Gate 1 answers below still stand.

## Gate 1 answers (owner, 2026-12-12)

1. **`--allow-skips` does not override an unaccounted record.**
2. **Field coverage is in scope.**
3. **Excluded tables' records are counted.** The base keeps changing until
   cutover, because the owner still uses Airtable, so each run checks what it
   fetched.
4. **The cutover's completeness is recorded under revision control.** Where it
   lives in the tree is the builder's call.
5. **"Loaded" means loaded by this run,** not "has a ledger row".
6. **A failed, rolled-back step records per-table discarded counts** for
   checking afterwards, without listing the records.
7. **`--only` is for development and testing only.** The cutover runbook
   requires a full run.
8. **Removed links are removed and reported (owner, 2026-12-23, option a).** A
   link row edited in Postgres is kept, as KEPT_EDITED rows are now. The report
   item is informational and does not fail the run. The spec delta now says so,
   with scenarios for each case.

Gate 1 approved by the owner on 2026-12-23.

## Approaches considered

The real choice is how the check learns which records this run loaded.

1. **Each step returns its loaded records.** `Step` returns a set, and each step
   module collects it from every `ledger.apply` call it makes. This is explicit,
   but it touches all ten steps and about 40 call sites. A forgotten stage shows
   up only as false "unaccounted" records. Not chosen.
2. **Stamp the ledger with a run id.** Every confirmed row's `load_source` entry
   gets this run's id, and the check queries it. That needs a migration (the
   proposal promises none) and a write to every ledger row on every run. It
   would also break `test_end_to_end_rerun_is_noop`, which requires a re-run to
   leave the ledger unchanged. Not chosen.
3. **The attempt's `Report` carries the loaded set (recommended).**
   `ledger.apply` already receives the step's `Report` and knows which rows
   exist. It adds each one's `(source_table, source_record)` to `report.loaded`.
   The attempt's `Report` already has the right lifetime: a retried attempt's
   report is dropped, and a committed one is merged into the run's. So the
   loaded set follows the transaction with no new plumbing, and no step changes
   except the two exceptions in D3.

For removed links, the choice was between one generic pass after each step over
every ledger row of the step's tables, and explicit `withdraw` calls per link
table. The generic pass looks simpler but can't tell who holds a link list:
circle memberships are ledger rows of the **著者** record, but the list lives on
the **サークル** record. The pass would also delete cover rows on a
`--no-images` run, and entity rows (体現形) that have RESTRICT dependents.
**Per-table `withdraw` calls** (D8) reuse code that is already tested and
already handles edits and shared rows. (my call)

## D1. Accounting categories in code

**`report.py`:**

- `Report.loaded: set[tuple[str, str]]`, and `Report.merge(other)`, which takes
  another report's items and loaded set. `run_load` merges a committed attempt
  with it, in place of `rep.items.extend(...)`.
- New kinds:
  - `FOLDED` ("folded"): the record folded into a twin that loaded. `candidates`
    holds the twin's record ID. publishers, labels, stores and purchases report
    this kind in place of MERGED.
  - `MERGED` keeps one meaning only: none of the group loads (volumes).
  - `UNACCOUNTED` ("unaccounted").
  - `UNKNOWN_FIELD` ("unknown-field").
  - `LINK_REMOVED` ("link-removed").
- `FAILING` gains `FOLDED`, so a twin still fails the run as MERGED does today
  (question 2). `exit_status` returns 1 whenever an `UNACCOUNTED` item is
  present, whatever `allow_skips` says.
- `NOT_LOADED`: the kinds that name a record as not loaded:
  `{SKIPPED, MERGED, UNRESOLVED, KEPT_DELETED, AWAITING_DOUJINSHI, DIGITAL_NOT_LOADED}`
  (UNRESOLVED added in implementation).
  - KEPT_DELETED counts because the owner deleted the row in Postgres: that is
    known, not a gap. (my call)
  - DIGITAL_NOT_LOADED on a 号 that is both print and digital doesn't matter:
    the print half loads, and loaded wins.

**`coverage.py` (new):** `Category` (`loaded`, `reported`, `excluded`,
`unaccounted`). `check(...)` places each fetched record of each checked table in
exactly one category, first match wins:

1. `excluded`: its table is in `config.EXCLUDED_TABLES`;
2. `loaded`: it is in the run's `loaded` set, or a `FOLDED` item names it and
   its twin is loaded;
3. `reported`: an item of a `NOT_LOADED` kind names it;
4. `unaccounted`: anything else. It becomes an `UNACCOUNTED` report item, with
   the title in the CSV's title column.

The check is pure Python over the fetched records and the run's merged report.
It reads no database, so it is unit-tested without one.

## D2. What the run fetches

- **Loaded tables:** as today, all of them on every run, `--only` or not, since
  steps read other tables.
- **Excluded tables:** `config.EXCLUDED_TABLES`, which maps a table name to its
  table ID and reason:
  - 電子単行本: "digital volumes: loader is #451";
  - 掲載: "serializations: #19".

  On a full run each is fetched with `fields=[primary field]` (one paged request
  per table). `PRIMARY_FIELD` gains their primary fields.

- **Tables nobody loads:** on a full run, one read of the base's table list
  (Airtable's metadata API) finds any table that is neither loaded nor excluded.
  Its records are fetched with their primary field only, and every one is
  unaccounted. The proposal's "one extra request per table" didn't count this
  read: it is one more request per run, read-only (question 1).
- **Partial runs (`--only`)** skip both extra fetches. They check only the named
  tables, print "coverage: partial", and set `partial` in the summary. (my call)

All of this lives in `source.py`, which stays the only module that uses
pyairtable. Per `live-api-shapes`, the metadata reply's shape is a hypothesis
until the dry run (task 2.5) captures a live reply, read-only, as the test
fixture.

## D3. How steps hand the check what they loaded

- **Through `ledger.apply`.** For each desired row whose key it returns, it adds
  `(d.source_table, d.source_record)` to `report.loaded`. That covers created,
  refreshed, adopted, KEPT_EDITED, MOVED and TWIN_DISAGREES rows. It doesn't
  cover KEPT_DELETED: that row no longer exists.
- **Twins folded into one row:**
  - **出版社, レーベル and 販売店.** Each twin passes its own `Desired` and is
    adopted onto the first twin's row, so it is loaded on its own.
  - **購入 twins** (one order id) pass no `Desired`: the first record takes the
    twin's copies. Each such twin is loaded when the `FOLDED` item names it and
    the first record loaded (D1, rule 2).
  - **Copies sharing an edition** are each a source of the shared rows, so each
    is loaded.
- **Records a receipt replaced** (purchases D21): their 購入 is the receipt's
  now, and the step writes nothing for them. The step calls
  `report.mark_loaded(SOURCE, record)`, but only for a record whose ledger row
  it has just read (`replaced`). This is the one hand-marked case.
- **Finding any other path.** A step path that keeps a record without `apply`
  shows up as unaccounted in the end-to-end world, or in the dry run (task 2.5).
  Each one is handled the same way: an informational report item that classifies
  it, or `mark_loaded` with a reason. It is never an exemption list.
- **Existing tests.** The fake steps in `test_cli.py` load nothing, so their
  `rec("1")` records will now be unaccounted. Those steps will mark their
  records loaded, so each test still tests what it did.

## D4. Field coverage

- **Where the lists live:** a new pure-data module, `scripts/load/fields.py`,
  beside `config.py` and kept out of it because it is about 180 lines. (my call)
  - `READ: dict[str, frozenset[str]]`: the fields each loaded table's loader
    reads;
  - `IGNORED: dict[str, dict[str, str]]`: field to reason. It starts with
    出版社 `created`: "the owner's sort key for an Airtable view; Postgres keeps
    its own created_at". The rest are found while writing the list:
    - (購入 `fees` was listed here, but purchases.py reads and reports each
      value, so it is in READ, as 号 `purchases` and `stories` are: an
      implementation ruling.)
    - formula and rollup fields the loaders recompute;
    - links to unloaded tables.
- **`uncovered(schema)`** returns `(table, field)` for every field of a loaded
  table that is in neither list, and every listed name the schema lacks (a stale
  entry). The test asserts it is empty for the committed `airtable_schema.json`.
- **A guard against a stale `READ`:** the test also checks that each `READ` name
  appears as a string constant in some `scripts/load/*.py` module (an AST scan).
  This is weak for common names such as `name`, but it catches a field dropped
  from every loader.
- **At run time:** for each checked loaded table, any field name in a fetched
  record that the committed schema doesn't list for that table becomes one
  `UNKNOWN_FIELD` item per `(table, field)`, with the record count in `detail`.
  It is informational and not in `FAILING`. The check reads
  `airtable_schema.json` from the repository root, the loader's working
  directory.

## D5. Output and exit status

After the report counts, the run prints one line per checked table, then each
unaccounted record:

```text
coverage (full):
  出版社: 120 fetched; 118 loaded, 2 reported
  電子単行本: 912 fetched; 912 excluded (digital volumes: loader is #451)
unaccounted: 紙単行本 recXXXXXXXXXXXXXX 宝石の国１
coverage summary: data/review/coverage-20261224T010203000000Z.json
```

The exit status is the worst of these:

- a failed step: 1;
- any `UNACCOUNTED` item: 1, even with `--allow-skips`;
- `exit_status(allow_skips)` as today.

Table names are the `--only` names (`stores`, not 販売店), as in the CSV. Tables
nobody loads use their Airtable names. (my call)

## D6. Failed steps: discarded counts

When a step fails and its transaction rolls back, its attempt `Report` is
dropped, with its loaded set. The run already stops at that step:

- **The failed step's tables** (`names`, the tables of `steps` that share it)
  get `discarded = len(records[table])`.
- **Tables of steps never reached** get `not_run` with the same count.

Neither is listed record by record, and neither is checked: their records aren't
put in categories. Tables of steps that committed are checked as usual. The
summary sets `failed_step` (for example `"紙単行本+書籍"`). (my call: a failed
run is non-zero anyway, and listing thousands of unreached records as
unaccounted would bury the real error.)

## D7. The coverage summary

- **Format:** JSON (`indent=2`, `ensure_ascii=False`, sorted keys, trailing
  newline), so two runs diff line by line, and a test reads it without parsing
  prose. (my call)
- **Every run** writes `data/review/coverage-<stamp>.json`, beside the CSV and
  with the same stamp (gitignored).
- **The cutover run's** file is copied to `docs/cutover/coverage-<date>.json`
  and committed (deploy/README cutover section, D9).
- **The repository is public.** The summary holds:
  - counts;
  - record IDs and titles for unaccounted records only;
  - field names for unknown fields.

  It holds no base ID, no other record IDs and no DSN.

```json
{
  "allow_skips": false,
  "exit_status": 0,
  "failed_step": null,
  "fetched_at": "2026-12-24T01:02:03Z",
  "images": true,
  "only": [],
  "partial": false,
  "tables": {
    "出版社": {
      "discarded": 0,
      "excluded": 0,
      "loaded": 118,
      "not_run": 0,
      "reason": null,
      "reported": 2,
      "total": 120,
      "unaccounted": 0
    }
  },
  "unaccounted": [{ "record": "rec…", "table": "紙単行本", "title": "…" }],
  "unknown_fields": [{ "field": "…", "records": 3, "table": "出版社" }]
}
```

`fetched_at` is taken just before the first fetch. `images` is false for a
`--no-images` run, which loads no 書影, cover or レーベル mark and so is no
cutover record (final review I3).

## D8. Removed links (#61)

**Which ledger rows are links:** rows in leaf tables that join two loaded
entities. None of the 12 below has an inbound foreign key (checked in
`manga.sql`, 2026-12-23).

| Link table                      | Step            | Ledger source → part             | Today      |
| ------------------------------- | --------------- | -------------------------------- | ---------- |
| 個人と個人との関連 (別名)       | 著者            | lower 著者 record → other 著者   | silent     |
| 個人_サークル                   | サークル        | 著者 record → サークル record    | silent     |
| publisher_relationships         | 出版社          | child record → parent record     | GONE, kept |
| 著作間の関連                    | 作品            | 作品 record → relation part      | GONE, kept |
| 関連 (credits)                  | 紙単行本 + 書籍 | copy record → `creator:role`     | GONE, kept |
| 体現形_シリーズ                 | 紙単行本 + 書籍 | copy record → ""                 | GONE, kept |
| 同人誌_サークル, 同人誌_関連    | 同人誌          | 同人誌 record → circle or author | withdrawn  |
| 同人誌_即売会_回次, 同人誌_著作 | 同人誌          | 同人誌 record → "" or 作品       | withdrawn  |
| 著作_雑誌コード, 付与           | 雑誌 + 号       | 雑誌 record → "" or `role:label` | withdrawn  |

Rows that aren't links aren't deleted: 体現形, 巻 and cover rows. A non-link row
a loaded record no longer produces is still reported GONE and kept, by
`report_no_longer_produced` in volumes and works (fixing #129, below).

**Detection and deletion:**

- **One mechanism.** The first six tables get a `ledger.withdraw` call in their
  step, as the last six already have. withdraw takes a step's still-desired
  `(record, part)` set and compares the ledger with it.
- **When withdraw runs.** As now, after the rows a link joins are applied and
  before the link stage's `apply`, so a withdrawn link can't block its
  replacement. Each step already has the ends' keys by then (`person_ids`,
  `circle_ids`, publisher `ids`, `work_ids`, the copies' keys).
- **"Both records still load."** withdraw's `seen: set[str]` becomes
  `in_scope(record, part) -> bool`. Existing callers pass `seen.__contains__`,
  so their behaviour is unchanged. A link row is in scope only when:
  - the record that holds the link list loaded in this attempt;
  - for parts that name a record (別名, membership, parent company, credit
    creator), that record loaded too;
  - and the step reported no UNRESOLVED item for that record on that table
    (著作間の関連, 体現形_シリーズ).

  So a link whose other end was skipped is reported UNRESOLVED and kept, never
  deleted.

- **"Edited in Postgres".** This is withdraw's existing comparison, the same one
  apply's KEPT_EDITED uses: the row's managed columns against `written` in
  `load_target`. An edited row is kept and reported KEPT_EDITED ("withdrawn by
  Airtable; edited in Postgres: …"). In tables whose managed columns are all key
  columns (個人_サークル), an edit moves the row, so withdraw finds it gone and
  drops only its ledger entries, as now.
- **Shared rows.** A shared row (a credit on a 著作 that several copies give)
  loses only this source's link. The row is deleted only when its last source
  stops giving it.
- **The report.** withdraw reports each deletion as `LINK_REMOVED`, with
  `target` = table and key, and `detail` = "removed in Airtable". This includes
  the doujinshi and magazines calls, which delete silently today. The kind is
  informational, not in `FAILING`.
- **The GONE reporters these replace:** `publishers.report_removed_links`, and
  the link-table cases of `report_no_longer_produced` in volumes and works
  (their rows are gone before those run). `publishers.report_removed_links` is
  deleted.

**Order against RESTRICT foreign keys:** all 12 link tables are leaves, so a
link deletion never meets a RESTRICT. Ledger entries go after the row
(`_unlink`), and `load_source` → `load_target` is already ordered there. One
cheap assertion keeps it true: a pytest query over `pg_constraint` in the
migrated database asserts that no foreign key references a table in
`ledger.LINK_TABLES`. That set lists the 12 tables for the assertion and the
docstring.

**SERIALIZABLE retries (ADR-007):** withdraw runs inside its step's transaction.
A serialization failure rolls back the deletions, their `LINK_REMOVED` items and
the attempt's loaded set together, and `retry_serializable` re-runs the whole
step with a fresh `Report`. No new retry code.

## D9. Cutover procedure

deploy/README step 11 says each run prints coverage and writes a summary. A new
"Cutover from Airtable" section lists the proposal's six steps. Step 6 is the
copy: `cp data/review/coverage-<stamp>.json docs/cutover/coverage-<date>.json`,
committed with the run's date. The section also says that none of these is a
cutover record:

- a summary with `partial: true`;
- a summary with `allow_skips: true`;
- a summary with a `failed_step`, or any `discarded` or `not_run` count;
- a summary with any unaccounted record.

## D10. Tests

Assertions go in existing worlds where one exists. Each scenario below maps to a
planned test. "New" marks the three new test functions; the rest are assertions
added to existing tests.

**Every Airtable record is accounted for:**

| Scenario                                              | Test                                                                                                                                                                                                                                                                   |
| ----------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A clean run accounts for every record                 | `test_load_end_to_end.py::test_end_to_end_rerun_is_noop`: the fake fetch adds one 電子単行本 record and a base table list. Assert on the first run's summary: every loaded table has `loaded == total`, 電子単行本 has `excluded == 1`, nothing is unaccounted, exit 0 |
| A merge that loads no record is reported, not lost    | `test_load_end_to_end.py::test_merge_fails_run`: M1 and M2 count as `reported` in 紙単行本, and `unaccounted` is empty                                                                                                                                                 |
| A record no loader looked at fails the run            | New, `test_cli.py::test_unaccounted_records_fail_even_with_allow_skips`: a full run with no-op steps, `--allow-skips`, and a base table list that adds an unknown table. Exit 1; output and CSV list table, record ID and title                                        |
| --allow-skips does not hide an unaccounted record     | The same test (it runs with `--allow-skips`)                                                                                                                                                                                                                           |
| A table nobody loads fails until it is excluded       | The same test: the unknown table's record is listed as unaccounted                                                                                                                                                                                                     |
| A record loaded only by an earlier run is unaccounted | `test_end_to_end_rerun_is_noop`, a third run with `publishers.step` replaced by a no-op: exit 1, both 出版社 records unaccounted, though the ledger holds them                                                                                                         |
| Excluded tables are counted as they are at the fetch  | `test_end_to_end_rerun_is_noop`, second run: one more 電子単行本 record. `excluded` and `total` are one higher, exit 0                                                                                                                                                 |
| A failed step records what it discarded               | `test_cli.py::test_failed_step_prints_the_database_message`, changed to fail the 紙単行本 + 書籍 step with fetched records. Output and summary give both tables' discarded counts, and no record IDs                                                                   |
| Every run writes a coverage summary                   | Asserted in the clean-run test (success) and in the failed-step test (failure): fetch time, tables, discarded, unaccounted                                                                                                                                             |
| A partial run says so                                 | `test_cli.py::test_step_receives_every_fetched_table` (`--only stores`): output says partial, the summary has `partial: true` and only `stores`                                                                                                                        |
| A new field in the schema fails the field check       | New, `test_cli.py::test_every_schema_field_is_read_or_ignored`: `uncovered()` is empty for the committed schema, and names `(出版社, 新しい欄)` for a copy with that field added                                                                                       |
| A field added since the export is noticed             | `test_step_receives_every_fetched_table`: its record gains a field the schema lacks, the CSV has an `unknown-field` row, exit 0                                                                                                                                        |

**A link removed in Airtable is reported:**

| Scenario                                            | Test                                                                                                                                                                             |
| --------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A removed pen-name link is removed and reported     | `test_people.py::test_one_sided_link_loads_once_and_rerun_adds_nothing`, a third run without the link: the row is gone, `LINK_REMOVED` names it, `exit_status(False) == 0`       |
| A removed circle membership is removed and reported | `test_circles.py::test_two_authors_one_circle_load_and_rerun_adds_nothing`, a third run with one 著者 dropped from the circle: that row is gone, the other stays, `LINK_REMOVED` |
| A removed link edited in Postgres is kept           | `test_publishers.py::test_relationship_rerun_is_stable_and_edit_is_kept`: then remove the edited link in Airtable. The row stays, KEPT_EDITED                                    |
| A removed link does not fail the run                | The pen-name case above (`exit_status(False) == 0`), and `test_ledger.py::test_withdraw_deletes_an_unedited_row`, which gains the `LINK_REMOVED` item and the zero exit status   |

**Other assertions:**

- **Scope.**
  `test_publishers.py::test_skipped_parent_is_unresolved_even_if_loaded_before`
  asserts that the old edge is still in Postgres.
  `test_removed_parent_link_is_reported_and_kept` becomes "…is removed and
  reported".
- **#129 regression.** `test_merge_fails_run` gets a second run that gives V2 a
  conflicting twin. V2 loaded on the first run and is MERGED on the second:
  assert no GONE items for V2.
- **Leaf tables** (D8): new, one `pg_constraint` query in `test_ledger.py`.
- **Classifier.** `coverage.check` is covered by the CLI and end-to-end tests
  above. The `FOLDED` rule (D1, rule 2) gets assertions in the existing
  `test_purchases.py::test_same_order_id_same_day_merged`: the item is `FOLDED`
  with the first record in `candidates`, and `coverage.check` on that report,
  with the first record loaded, counts the twin as loaded (pure, no database).

## Open findings on the files this touches

Searched 2026-12-23 for `ledger.py`, `report.py`, `__main__.py`, `config.py`,
`source.py`, `people.py`, `circles.py`, `publishers.py`, `run_load`,
`report_gone`, `withdraw`, `ledger.apply`, `report_no_longer_produced`.

- **#61 (removed links): fixed here** (D8).
- **#129 (report_no_longer_produced reports GONE for records skipped, merged or
  unresolved on a re-run): fixed here.** volumes and works restrict it to
  records in the attempt's loaded set, which D3 makes available. That function
  is already changing for D8.
- **#54 (Airtable data fixes): left open.** It is the owner's data. The check
  makes sure none of it goes unnoticed, and the runbook requires it cleared
  before cutover.
- **#137 (empty natural key, duplicate desired, `_find` takes the lowest pk) and
  #138 (jsonb columns): left open.** They are in apply's lookup and comparison,
  which this change doesn't alter.
- **#124 (adoption runs before `ledger.apply`): left open.** Volumes' adoption
  order, unrelated.
- **#430 (audience terms): left open.** A `config.py` data question for the
  owner.
- **#155 (stale docstrings in people and labels): left open.** It's a tidy. The
  people comment D8 touches (`step`'s note on report_gone) is rewritten anyway.

## Gate 2 answers (owner, 2026-12-23)

1. Yes: every full run reads the base's table list from the metadata API.
2. Yes: a folded twin still fails the run, as `FOLDED`.
3. Yes: a purchase's removed copy link stays report-only (receipt-details D21).

Gate 2 approved by the owner on 2026-12-23.

## Questions for the owner (asked at Gate 2)

1. **May every full run read the base's table list from Airtable's metadata
   API?** It's one read-only request per run (D2), so a table you add is caught
   at the next run. The loader's token needs the `schema.bases:read` scope,
   which `airtable-schema-export.py` already needs. I can't tell whether
   `.env`'s token has it. **Recommendation: yes.** Without the scope, a full run
   would stop before loading with a message naming it. The alternative is to
   check only the tables in the committed `airtable_schema.json`, so a new table
   is caught only after a re-export (cutover step 2).
2. **Should a folded twin (same 会社名, same order id, …) still fail the run?**
   It does today, as MERGED. **Recommendation: yes, keep it failing** as
   `FOLDED`. The cutover runbook clears these in Airtable first (#54), and
   changing which runs pass is outside this change.
3. **Should a purchase's copy link removed in Airtable stay report-only?**
   Purchase lines aren't ledger rows: receipt-details D21 writes them once, and
   later runs report added or removed links without changing them. They may
   carry prices or a receipt you entered since. **Recommendation: yes, leave
   them as they are.** Answer 8 then covers ledger link rows (D8), and
   purchase-line links keep D21's report.

## Risks

- **The `READ` list can go stale** in a way the AST guard can't see, for example
  a common field name still used for something else. Field coverage only
  promises that a field is either declared read or explained, as the proposal's
  non-goals say.
- **Unknown step paths** (D3) may turn up as unaccounted records in the first
  dry run. That is the check working. Each one is fixed with a report item or
  `mark_loaded`, before cutover.
- **The metadata API's reply shape** is unverified until the dry run (D2).

## Left to the plan

- The exact `in_scope` predicate per link table, after confirming each part's
  form: credits' `creator:role` for unknown creators, and 著作間の関連's part.
- The full `READ`/`IGNORED` lists (written against `airtable_schema.json`).
- Whether `fetched_at` and the CSV stamp share one clock reading or two.
- No ADR: the check is cutover tooling, and withdraw's rules are doujinshi
  D16's. (my call)
