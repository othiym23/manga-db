# Spec Delta: ingestion/airtable-loaders

## ADDED Requirements

### Requirement: Every Airtable record is accounted for

After its load steps, each loader run SHALL place every record of every table in
the Airtable base in exactly one category:

- **loaded:** the ledger records a row created from it;
- **reported:** this run's report names it as not loaded (skipped, or merged
  with none of its group loading);
- **not loaded by rule:** a loader leaves it out on purpose under a stated rule;
- **excluded:** its table is on the configured list of excluded tables, each
  with a stated reason;
- **unaccounted for:** anything else.

The run SHALL print a count per category for each table, and SHALL list every
unaccounted record by table, record ID and title in its output and its report.
Any unaccounted record SHALL make the run exit non-zero, even with
`--allow-skips`. A run limited to some tables SHALL check only those tables and
SHALL say the check was partial.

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

- **WHEN** a loaded table has a record that is neither in the ledger nor in the
  report, and no rule covers it
- **THEN** the run exits non-zero and lists that record's table, record ID and
  title as unaccounted

#### Scenario: --allow-skips does not hide an unaccounted record

- **WHEN** a run is given `--allow-skips` and has an unaccounted record
- **THEN** it exits non-zero

#### Scenario: A table nobody loads fails until it is excluded

- **WHEN** the base has a table that no loader reads and that is not on the
  excluded list
- **THEN** each of its records is unaccounted and the run exits non-zero

#### Scenario: A circle left out by rule is accounted for

- **WHEN** a サークル record is not loaded because no loaded 著者 links to it
- **THEN** it counts as not loaded by rule, and the run's exit status is
  unaffected

#### Scenario: A partial run says so

- **WHEN** a run is limited to the 出版社 table
- **THEN** it checks only 出版社 records and says the coverage check was partial

#### Scenario: A new field in the schema fails the field check

- **WHEN** the committed Airtable schema lists a field of a loaded table that no
  loader reads and that is not on the ignored list
- **THEN** the field-coverage test fails and names the table and field

#### Scenario: A field added since the export is noticed

- **WHEN** a fetched record holds a field that the committed schema does not
  list
- **THEN** the report lists the table and field as informational, and the run's
  exit status is unaffected
