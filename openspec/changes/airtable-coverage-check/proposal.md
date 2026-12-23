# Proposal: Airtable coverage check

## Why

The 2026-12-12 dry run reported 5 skipped records. Reading its review CSV showed
that **25 紙単行本 records do not load**. Twenty of them are in 巻次 merges
("none of them loads"), and the run's one-line summary didn't count them as lost
(#54).

Nothing checks the load from the Airtable side. The loaders report what they
look at. A record they never look at is invisible, and so is a whole table no
loader reads. On 2026-12-12 six of the base's fourteen tables were not loaded.
Since then 同人誌, 雑誌, 号 and 購入 have gained loaders. As of 2026-12-23, two
are still not loaded:

- 電子単行本 (#451);
- 掲載 (#19).

Nothing records them as excluded.

The euterpe load is the cutover from Airtable. The owner wants proof that no row
is lost before Airtable stops being the source of truth.

## What Changes

- **Coverage check after every load.** After `mise run load`, every record the
  run fetched, from every table in the base, is put in exactly one of these
  categories:
  - **loaded:** a step of this run created, updated or confirmed a row from it.
    A ledger row left by an earlier run does not count, so a record a loader has
    started dropping is caught;
  - **reported:** this run's report names the record as not loaded (SKIPPED, or
    MERGED with none loading);
  - **excluded:** its table is on a configured list of excluded tables, each
    with a stated reason;
  - **unaccounted for:** anything else.

  There is no "left out on purpose" category: a loader that leaves a record out
  says so in the report. The one such rule, for サークル with no loaded member,
  was removed in `adopt-creator-authority` (merged) on 2026-12-12, so that
  circles load with or without members or 同人誌.

- **A base that keeps changing.** The owner keeps using Airtable until cutover,
  so each run checks the records it fetched at that moment, and counts the
  excluded tables' records too (one extra read-only request per table).
- **Output.** The run prints a count per category for each table. It lists every
  unaccounted record with its table, record ID and title. The report CSV gets
  the same rows under a new kind, `unaccounted`.
- **Exit status.** Any unaccounted record makes the run exit non-zero, even with
  `--allow-skips`. An unaccounted record is a loader gap, not a known data
  problem.
- **Failed steps.** When a step fails and rolls back, the run records how many
  fetched records of each table that step reads were discarded, without listing
  them.
- **Coverage summary.** Every run writes a summary: fetch time, per-table totals
  and category counts, discarded counts, unaccounted records, and whether the
  run was partial. The cutover run's summary is committed to the repository as
  the record of the cutover's completeness.
- **Removed links are reported (#61).** A link removed in Airtable while both
  records remain (a pen-name pair, a circle membership, a credit) today stays in
  Postgres with no report: the ledger notices only a whole record that
  disappears. Each run will delete and report every link row whose records
  loaded but which no step wanted this run, keeping a row edited in Postgres
  (Gate 1 answer 8). The report is informational.
- **Field coverage.** Every field of every loaded table in
  `airtable_schema.json` is either read by a loader or listed as ignored, with a
  reason. A test fails when a schema re-export adds a field that is in neither.
  At run time, a fetched record with a field the schema doesn't list is reported
  (informational), so a field the owner added since the last export is noticed.
- **`--only`.** A run limited with `--only` checks coverage for the tables it
  loaded and marks its summary partial. `--only` is for development and testing;
  a partial run can't serve as the cutover run.
- **Cutover procedure.** deploy/README gets a cutover section:
  1. Freeze Airtable edits.
  2. Re-export `airtable_schema.json` and diff it.
  3. Load into euterpe with a full run: no `--only`, no `--allow-skips`.
  4. Require zero unaccounted records and zero discarded records.
  5. Clear #54's skips and merges by fixing Airtable beforehand.
  6. Commit the run's coverage summary.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ingestion/airtable-loaders`: two new requirements, "Every Airtable record is
  accounted for" (field coverage is part of it) and "A link removed in Airtable
  is reported" (#61).

## Impact

- **Code:**
  - a coverage step in `scripts/load/` that runs after the load steps;
  - an excluded-tables list and an ignored-fields list in `config.py`;
  - a new report kind;
  - the run fetches the excluded tables' record IDs too, read-only, IDs and
    titles only;
  - tests in `tests/load/`.
- **Airtable API:** one extra paged read per excluded table on each run (two
  tables today). No writes.
- **Docs:** deploy/README step 11 and a new cutover section. CLAUDE.md Commands
  only if a command is added.
- **Schema:** none. The check reads `ingest.load_source` as it is.
- **Loaders added since this was proposed** (doujinshi-loads, shop-magazines,
  purchase loading): the check covers their steps like any other. Each must hand
  the check the source records it loaded, including 同人誌 credits and purchase
  lines.

## Relies on / affects

- **ADR-003**, trip-first roadmap: the source of the excluded tables and their
  reasons.
- **ADR-006**: `ingest.load_source` and `load_target`, the ledger the check
  reads.
- **ADR-007**: SERIALIZABLE writes. The check only reads.
- **ADR-009**, creator authority: the サークル and pen-name tables, whose
  records the check counts like any other.
- `docs/domain/`: none. This is tooling, not industry knowledge.

No new Japanese identifiers. Report kinds and config names are English, as the
existing ones are.

## Non-goals

- **Loading the excluded tables.** Each has its own future change (ADR-003
  roadmap). This change only makes their exclusion explicit.
- **Fixing #54's data.** That is the owner's work in Airtable. This change makes
  sure nothing in #54 can go unnoticed.
- **Checking every field's value.** Field coverage only asks whether a loader
  reads a field. It doesn't check that every value lands in a column.
- **Freezing Airtable automatically.** The freeze is a manual step in the
  cutover procedure.
- **Reconciling Postgres back to Airtable.** Rows edited or deleted in Postgres
  keep the existing KEPT_EDITED and KEPT_DELETED rules.
