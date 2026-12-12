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
- **Rules.** Some records are left out by rule and get no report item, such as a
  サークル that no loaded 著者 links (`adopt-creator-authority`).
- **Fields.** `test_cli.py` already checks the primary fields against
  `airtable_schema.json`. Nothing checks the other fields.

## Questions for Gate 1

These change the spec or the scope, so they are asked now.

1. **Does `--allow-skips` override an unaccounted record?** I recommend no.
   `--allow-skips` exists to load past known data problems (#54). An unaccounted
   record means a loader didn't look at it, which is a gap in the code. The spec
   delta is written this way.
2. **Is field coverage in scope?** I recommend yes. The 2026-12-11 restructuring
   changed 著者's fields, and the loader broke silently on main (`サークル`
   became a link). A field check would have named it. Without it, the change
   covers records only. The spec delta includes it.
3. **Count the excluded tables' records, or only name the tables?** I recommend
   counting them. That costs one paged read per excluded table, IDs and titles
   only. The cutover report then shows every table with a total, and a record
   added to a table that will be loaded later is still visible. The spec delta
   counts them.
4. **How should the cutover runbook treat the final report?** I propose that
   deploy/README tells the owner to keep the final review CSV and coverage
   counts. GitHub issues are the wrong home for data dumps, so they go in
   `data/review/` (gitignored), plus a summary in the cutover issue. This is
   docs only, so I won't change it unless you say otherwise.

## To be designed after Gate 1

- **Accounting categories in code.** Splitting MERGED into "folded into a twin
  that loaded" (counts as loaded through the ledger) and "none of the group
  loaded" (counts as reported). Today both are the same kind.
- **Recording not-loaded rules.** How loaders declare records left out by rule
  without adding failing report items (an informational kind, or a per-run set).
- **Where the field lists live.** Each loader's fields read and the ignored
  fields, probably next to `PRIMARY_FIELD` in `config.py`.
- **Interaction with `--only` and with steps that failed and rolled back.** If a
  step fails, its records are unaccounted. The run already fails, but the output
  should say why.
- Alternatives considered, and any ADR candidate.
