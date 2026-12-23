# Spec Delta: ingestion/airtable-loaders

## ADDED Requirements

### Requirement: Every Airtable record is accounted for

After its load steps, each loader run SHALL place every record that it fetched
from every table in the Airtable base in exactly one category:

- **loaded:** a step of this run created, updated or confirmed a row from it (a
  row the ledger holds from an earlier run does not count);
- **reported:** this run's report names it as not loaded (skipped, or merged
  with none of its group loading);
- **excluded:** its table is on the configured list of excluded tables, each
  with a stated reason;
- **unaccounted for:** anything else.

The base changes between runs, so each run SHALL check the records it fetched,
and SHALL count the records of excluded tables as well as loaded ones. A loader
SHALL NOT leave a record out without naming it in the report. The run SHALL
print a count per category for each table, and SHALL list every unaccounted
record by table, record ID and title in its output and its report. Any
unaccounted record SHALL make the run exit non-zero, even with `--allow-skips`.

When a step fails and its transaction rolls back, the run SHALL record, for each
table that step reads, how many fetched records were discarded, without listing
them.

Each run SHALL write a coverage summary: the time of the fetch, the per-table
totals and category counts, the counts discarded by failed steps, the
unaccounted records, and whether the run was partial. A run limited to some
tables SHALL check only those tables and SHALL mark its summary partial. The
summary of a cutover run SHALL be committed to the repository as the record of
the cutover's completeness, and a partial run SHALL NOT serve as a cutover run.

Every field of every loaded table in the committed Airtable schema SHALL be
either read by a loader or listed as ignored with a reason. A record that holds
a field the committed schema does not list SHALL be reported as informational.

#### Scenario: A clean run accounts for every record

- **WHEN** every record of the loaded tables loads, and the base also has an
  excluded table
- **THEN** each record of the loaded tables counts as loaded, each record of the
  excluded table counts as excluded, nothing is unaccounted, and the run's exit
  status is unaffected

#### Scenario: A merge that loads no record is reported, not lost

- **WHEN** two 紙単行本 records share a 巻次 and differ in title, so neither
  loads
- **THEN** both count as reported, not unaccounted

#### Scenario: A record no loader looked at fails the run

- **WHEN** a loaded table has a record that no step of this run loaded and that
  the report does not name
- **THEN** the run exits non-zero and lists that record's table, record ID and
  title as unaccounted

#### Scenario: --allow-skips does not hide an unaccounted record

- **WHEN** a run is given `--allow-skips` and has an unaccounted record
- **THEN** it exits non-zero

#### Scenario: A table nobody loads fails until it is excluded

- **WHEN** the base has a table that no loader reads and that is not on the
  excluded list
- **THEN** each of its records is unaccounted and the run exits non-zero

#### Scenario: A record loaded only by an earlier run is unaccounted

- **WHEN** the ledger holds a row from an earlier run for a record, and this run
  neither loads nor reports that record
- **THEN** the record is unaccounted and the run exits non-zero

#### Scenario: Excluded tables are counted as they are at the fetch

- **WHEN** the owner adds a record to an excluded table between two runs
- **THEN** the second run's summary counts it as excluded, its total for that
  table is one higher, and the exit status is unaffected

#### Scenario: A failed step records what it discarded

- **WHEN** the 紙単行本 step fails and its transaction rolls back
- **THEN** the run exits non-zero, and its output and summary give how many
  紙単行本 and 書籍 records were discarded, without listing them

#### Scenario: Every run writes a coverage summary

- **WHEN** a run finishes, whether or not it succeeded
- **THEN** a coverage summary holds its fetch time, per-table totals and
  category counts, discarded counts and unaccounted records

#### Scenario: A partial run says so

- **WHEN** a run is limited to the 出版社 table
- **THEN** it checks only 出版社 records, says the coverage check was partial,
  and marks its summary partial

#### Scenario: A new field in the schema fails the field check

- **WHEN** the committed Airtable schema lists a field of a loaded table that no
  loader reads and that is not on the ignored list
- **THEN** the field-coverage test fails and names the table and field

#### Scenario: A field added since the export is noticed

- **WHEN** a fetched record holds a field that the committed schema does not
  list
- **THEN** the report lists the table and field as informational, and the run's
  exit status is unaffected

### Requirement: A link removed in Airtable is reported

When a record loads in a run, but a link row the ledger holds from that record
in an earlier run is no longer wanted by any step of the run (a pen-name link, a
circle membership, a credit or another link removed in Airtable while both
linked records still load), the run SHALL delete that row from Postgres and
report the removal with the record, the target table and the row's key. It SHALL
NOT pass silently. A link row whose columns were edited in Postgres since the
loader last wrote it SHALL be kept, and reported as kept because it was edited,
as other rows edited in Postgres are. These report items are informational: they
SHALL NOT make the run exit non-zero.

#### Scenario: A removed pen-name link is removed and reported

- **WHEN** a run loads a 別名 link between two 著者 records, and the owner then
  removes that link in Airtable while keeping both records
- **THEN** the next run deletes the 個人と個人との関連 row of that pair and
  reports it as removed in Airtable

#### Scenario: A removed circle membership is removed and reported

- **WHEN** a run loads a 著者's membership of a サークル, and the owner then
  removes the 著者 from the circle's `著者` links
- **THEN** the next run deletes the 個人_サークル row of that membership and
  reports it as removed in Airtable

#### Scenario: A removed link edited in Postgres is kept

- **WHEN** a run loads a parent-company link between two 出版社 records, the
  owner changes that publisher_relationships row's relationship in Postgres, and
  then removes the link in Airtable
- **THEN** the next run keeps the row and reports it as kept because it was
  edited in Postgres

#### Scenario: A removed link does not fail the run

- **WHEN** a run deletes a link removed in Airtable, and nothing else in its
  report fails the run
- **THEN** the run's exit status is zero
