# Spec Delta

## Purpose

Provides one repeatable command that loads `manga.sql` into a fresh Postgres 17
with ICU and pgTAP, and runs the schema test suite. Schema changes can then be
developed test-first.

## ADDED Requirements

### Requirement: One-command schema test run

The project SHALL provide a single command that:

1. starts a throwaway Postgres 17 with ICU and pgTAP;
2. loads `manga.sql` with errors stopping the load;
3. runs every test file under `tests/`;
4. removes the database container.

It SHALL exit non-zero if the load fails or any test fails.

#### Scenario: Schema load error fails the run

- **WHEN** `manga.sql` contains a statement that errors
- **THEN** the command exits non-zero and reports the failing statement

#### Scenario: Failing assertion fails the run

- **WHEN** a pgTAP assertion fails
- **THEN** the command exits non-zero and names the failing test

#### Scenario: Container is removed

- **WHEN** the command finishes, whether it passed or failed
- **THEN** no test database container remains running

### Requirement: Test isolation

Each test file SHALL run inside a transaction that is rolled back. Test files
SHALL NOT depend on each other's data or on the order in which they run.

#### Scenario: Reversed order

- **WHEN** the test files are run in reverse order
- **THEN** the results are identical
