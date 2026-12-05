# Spec Delta

## Purpose

Provides one repeatable command that applies the schema migrations to a fresh
Postgres 17 with ICU and pgTAP, and runs the schema test suite. It also keeps
`manga.sql`, a generated snapshot of the whole schema, in step with the
migrations (ADR-005). Schema changes can then be developed test-first.

## ADDED Requirements

### Requirement: One-command schema test run

The project SHALL provide a single command that:

1. starts a throwaway Postgres 17 with ICU and pgTAP;
2. applies every migration under `supabase/migrations/` in order, with errors
   stopping the run;
3. runs every test file under `supabase/tests/`;
4. removes the database container.

It SHALL exit non-zero if the load fails or any test fails.

#### Scenario: Schema load error fails the run

- **WHEN** a migration contains a statement that errors
- **THEN** the command exits non-zero and reports the failing statement

#### Scenario: Failing assertion fails the run

- **WHEN** a pgTAP assertion fails
- **THEN** the command exits non-zero and names the failing test

#### Scenario: Container is removed

- **WHEN** the command finishes, whether it passed or failed
- **THEN** no test database container remains running

### Requirement: Generated schema snapshot

`manga.sql` SHALL be generated from a database with every migration applied, and
SHALL NOT be edited by hand. The project SHALL provide a command that
regenerates it. The test run SHALL fail when the checked-in `manga.sql` differs
from a fresh dump.

#### Scenario: Stale snapshot fails the run

- **WHEN** a migration changes the schema and `manga.sql` is not regenerated
- **THEN** the test command exits non-zero and reports that the snapshot is
  stale

### Requirement: Deletes never cascade

The schema SHALL NOT contain any `ON DELETE CASCADE`, `SET NULL` or
`SET DEFAULT`. Every foreign key SHALL be declared explicitly
`ON DELETE RESTRICT`; a foreign key with no `ON DELETE` clause (Postgres's
default, `NO ACTION`) does not satisfy this. The test run SHALL check every
foreign key in the schema.

#### Scenario: Foreign key without RESTRICT fails the run

- **WHEN** a migration declares a foreign key with `ON DELETE CASCADE`, or with
  no `ON DELETE` clause
- **THEN** the test command exits non-zero and names the constraint

### Requirement: Test isolation

Each test file SHALL run inside a transaction that is rolled back. Test files
SHALL NOT depend on each other's data or on the order in which they run.

#### Scenario: Reversed order

- **WHEN** the test files are run in reverse order
- **THEN** the results are identical
