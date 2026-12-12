# Design: Airtable coverage check

Status: **pre-design**, for Gate 1. The full design is written with the
superpowers brainstorming skill after the proposal and spec delta are approved.
This file records the current state and the questions for Gate 1.

## Context

See proposal.md, Why.

- **Steps.** `run_load` (`scripts/load/__main__.py`) fetches the tables in
  `config.AIRTABLE_TABLES` (8 of the base's 14) and runs one SERIALIZABLE step
  per table. The rest are never fetched: 電子単行本, 同人誌, 雑誌, 号, 掲載 and
  購入.
- **Ledger.** `ingest.load_source` maps `(source_table, source_record)` to each
  row a record produced (ADR-006). Twins and copies can point at the same
  target.
- **Report.** The report (`scripts/load/report.py`) has 18 kinds, and
  `FAILING = {SKIPPED, MERGED, UNRESOLVED}`. A MERGED item may mean either of
  two things:
  - the record folded into a twin, which loaded (出版社, レーベル, 販売店);
  - none of its group loaded (紙単行本 巻次 clusters).
- **No silent rules.** No loader leaves a record out without a report item. The
  one exception, サークル with no loaded member, was removed from
  `adopt-creator-authority` on 2026-12-12.
- **Fields.** `test_cli.py` already checks the primary fields against
  `airtable_schema.json`. Nothing checks the other fields.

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

## To be designed after Gate 1

- **Accounting categories in code.** Splitting MERGED into "folded into a twin
  that loaded" (counts as loaded through the ledger) and "none of the group
  loaded" (counts as reported). Today both are the same kind.
- **Where the field lists live.** Each loader's fields read and the ignored
  fields, probably next to `PRIMARY_FIELD` in `config.py`.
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
