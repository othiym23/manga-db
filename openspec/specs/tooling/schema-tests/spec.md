# tooling/schema-tests Specification

## Purpose

Provides one repeatable command that applies the schema migrations to a fresh
Postgres 17 with ICU and pgTAP, and runs the schema test suite. It also keeps
`manga.sql`, a generated snapshot of the whole schema, in step with the
migrations (ADR-005). Schema changes can then be developed test-first.

## Requirements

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

### Requirement: Serializable writes

Every database role that writes SHALL default to the SERIALIZABLE isolation
level (ADR-007), so that two concurrent transactions cannot together commit a
state that either would have rejected alone.

#### Scenario: Writing roles default to serializable

- **WHEN** the schema is applied
- **THEN** `postgres`, `authenticator`, `authenticated` and `discovery_worker`
  each have `default_transaction_isolation` set to `serializable`

#### Scenario: Conflicting concurrent writes

- **WHEN** one session adds a 体現形 to a KADOKAWA シリーズ while another
  changes that 体現形's 出版社, both at the default isolation level
- **THEN** at most one commits, the other fails with SQLSTATE `40001` or
  `23514`, and no 体現形 belongs to another publisher's シリーズ

### Requirement: Keys and normal form

Every table whose primary key is a generated surrogate SHALL also have a natural
key: a non-partial unique constraint on NOT NULL columns other than the
surrogate, or a `NULLS NOT DISTINCT` unique constraint that includes at least
one NOT NULL column other than the surrogate. Each table SHALL declare its
non-key functional dependencies in its table comment as `FD:` lines, and any 3NF
fallback as a `3NF:` line naming the dependency that spans tables (ADR-006). The
test run SHALL fail when a surrogate-keyed table has no natural key and is not
on the key exemption list, and when a declared determinant is not a superkey. A
declared dependency whose determinant is not a superkey SHALL pass only when it
is on the dependency exemption list. Each exemption, on either list, SHALL carry
a reason, and the test output SHALL print each exemption with its reason.

#### Scenario: Surrogate key without a natural key fails the run

- **WHEN** a migration creates a table with a generated `id` primary key and no
  other unique constraint, and the table is not exempt
- **THEN** the test command exits non-zero and names the table

#### Scenario: Declared dependency on a non-key fails the run

- **WHEN** a table's comment declares `FD: a -> b`, no unique constraint or
  primary key is contained in `a`, and the dependency is not exempt
- **THEN** the test command exits non-zero and names the table and the
  dependency

#### Scenario: Exempt table passes with its reason

- **WHEN** a surrogate-keyed table without a natural key is on the exemption
  list with a reason
- **THEN** the check passes for that table, and the reason is in the test output

#### Scenario: Exempt dependency passes with its reason

- **WHEN** a table's comment declares `FD: a -> b` whose determinant is not a
  superkey, and the dependency is on the dependency exemption list with a reason
- **THEN** the check passes for that dependency, and the reason is in the test
  output

### Requirement: Test isolation

Each test file SHALL run inside a transaction that is rolled back. Test files
SHALL NOT depend on each other's data or on the order in which they run.

#### Scenario: Reversed order

- **WHEN** the test files are run in reverse order
- **THEN** the results are identical

### Requirement: Identifier naming rule

The checks SHALL fail when a schema identifier (a table, view, view output
column, column, function, function argument, type, domain or enum value) mixes
Japanese and English words, or contains a Japanese word that has no row in
`docs/domain/glossary.md`. They SHALL treat as compliant PostgreSQL's naming
patterns for constraints, indexes, triggers and sequences whose table and column
parts comply, the affixes `_id`, `_fk` and `set_…_modified_at`, and
controlled-vocabulary codes in Latin letters such as ISBN and JAN. The failure
SHALL name each offending identifier and the reason. The checks SHALL also fail
when they find no identifiers to check.

#### Scenario: Mixed name fails

- **WHEN** the schema has a table named `section_シリーズ`
- **THEN** the checks fail, naming `section_シリーズ` as mixing languages

#### Scenario: Unsourced Japanese word fails

- **WHEN** the schema has a column whose Japanese name has no glossary row
- **THEN** the checks fail, naming the column and the missing word

#### Scenario: Conventional names pass

- **WHEN** the schema has `体現形_isbn_key`, `巻_表現形_id_fkey` and
  `set_巻_modified_at` on compliant tables and columns
- **THEN** the checks report none of them

#### Scenario: Controlled-vocabulary code inside a Japanese name passes

- **WHEN** the schema has a column `書籍JANコード` and the glossary has a row
  for it
- **THEN** the checks report nothing for it

#### Scenario: Mixed input-argument name fails

- **WHEN** the schema has a function whose only argument, an input, is named
  `x_シリーズ`
- **THEN** the checks fail, naming that argument as mixing languages

#### Scenario: Nothing to check fails

- **WHEN** the naming check is given no identifiers
- **THEN** it fails, saying that the catalog listed no identifiers
