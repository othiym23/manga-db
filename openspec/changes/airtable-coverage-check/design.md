# Design: Airtable coverage check

Status: **pre-design**, for Gate 1. The full design is written with the
superpowers brainstorming skill after the proposal and spec delta are approved.
This file records the current state and the questions for Gate 1.

## Context

See proposal.md, Why.

- **Steps.** `run_load` (`scripts/load/__main__.py`) fetches the tables in
  `config.AIRTABLE_TABLES` (12 of the base's 14 as of 2026-12-23; 雑誌 and 号
  share one step) and runs one SERIALIZABLE step per table. The rest are never
  fetched: 電子単行本 (#451) and 掲載 (#19).
- **Ledger.** `ingest.load_source` maps `(source_table, source_record)` to each
  row a record produced (ADR-006). Twins and copies can point at the same
  target.
- **Report.** The report (`scripts/load/report.py`) has about 50 kinds, and
  `FAILING = {SKIPPED, MERGED, UNRESOLVED, EVENT_UNPARSED, CODE_WITHHELD}`. A
  MERGED item may mean either of two things:
  - the record folded into a twin, which loaded (出版社, レーベル, 販売店);
  - none of its group loaded (紙単行本 巻次 clusters).
- **No silent rules.** No loader leaves a record out without a report item. The
  one exception, サークル with no loaded member, was removed from
  `adopt-creator-authority` on 2026-12-12, which has since merged.
- **Fields.** `test_cli.py` already checks the primary fields against
  `airtable_schema.json`. Nothing checks the other fields.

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
   item is informational and does not fail the run.

Gate 1 approved by the owner on 2026-12-23.

## Gate 1 question, settled: removed links (#61)

A removed link is found the same way as a record loaded only by an earlier run:
a ledger row whose source record loaded this run, but which no step's desired
rows include. The question is what happens to the Postgres row:

- **Remove it and report the removal (recommended).** Airtable is the source of
  truth until cutover, and you removed the link on purpose. Leaving it makes
  Postgres disagree with Airtable, and the same report would repeat every run. A
  link row edited in Postgres would be kept, as KEPT_EDITED rows are now.
- **Keep it and report it every run.** Matches how a whole record gone from
  Airtable is handled now (GONE, "kept in Postgres"), but a link has no data of
  its own worth keeping, and the report becomes noise you must clear by hand.

Either way the report item is informational and does not fail the run: the
change is yours, not a loss.

## To be designed after Gate 1

- **Accounting categories in code.** Splitting MERGED into "folded into a twin
  that loaded" (counts as loaded through the ledger) and "none of the group
  loaded" (counts as reported). Today both are the same kind.
- **Where the field lists live.** Each loader's fields read and the ignored
  fields, probably next to `PRIMARY_FIELD` in `config.py`. Known ignored
  field: 出版社 `created` (created time), added by the owner on 2026-12-12 to
  sort an Airtable view; Postgres keeps its own `created_at`.
- **Which records a step "loaded".** `ledger.apply` returns the keys it wrote or
  confirmed; each step must hand the coverage check the source records behind
  them, including twins folded into one row.
- **The summary file.** Format (JSON or Markdown) and tracked location, e.g.
  `docs/cutover/`, for the committed cutover summary. Per-run summaries of
  development runs stay in `data/review/` (gitignored). The repository is
  public. The summary holds counts, plus record IDs and titles only for
  unaccounted records, which is the same kind of data #54 already shows.
- **Discarded counts on rollback.** A failed step's tables are known from the
  step list; their fetched counts are the discarded counts.
- Alternatives considered, and any ADR candidate.
