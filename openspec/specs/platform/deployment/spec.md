# platform/deployment Specification

## Purpose

Defines how 漫画女神's database stack is deployed on euterpe: what runs, how
migrations reach it, and the checks and backups that keep it usable.

## Requirements

### Requirement: Migrations applied once, in order

The migration runner SHALL apply each file in `supabase/migrations/` that it has
not applied before, in name order. Each file SHALL run in its own transaction,
and the runner SHALL record it as applied only when it commits. When a file
fails, the runner SHALL stop and report it, leaving the files after it
unapplied.

#### Scenario: Only new migrations run

- **WHEN** the runner has applied the first N files and a new file is added
- **THEN** a second run applies only the new file

#### Scenario: A failing migration stops the run

- **WHEN** the second of three new files fails
- **THEN** the first is recorded as applied, the second and third are not, and
  the runner exits non-zero naming the second

### Requirement: Storage consistency check

A check SHALL list every `image_path` that names no object in Storage, and every
object in the project's buckets that no `image_path` names. It SHALL exit
non-zero when either list is non-empty.

#### Scenario: Missing object reported

- **WHEN** a 結合商標 row names an `image_path` with no object behind it
- **THEN** the check reports that path as missing and fails

#### Scenario: Orphaned object reported

- **WHEN** a bucket holds an object that no row names
- **THEN** the check reports that object as orphaned and fails

### Requirement: Nightly backup

A nightly job SHALL write a `pg_dump` of the database to euterpe's volume and
SHALL keep the 14 most recent dumps, deleting older ones.

#### Scenario: Retention

- **WHEN** the backup directory holds 15 dumps after a run
- **THEN** the oldest is deleted, leaving 14

### Requirement: Live smoke test

A smoke test SHALL run against the deployed API over the tailnet. Signed in as
the owner, it SHALL check that the purchase list reads, `isbn_lookup` runs,
requests run SERIALIZABLE, and the `natural_sort` collation sorts `25.2` before
`25.10`. Without signing in, it SHALL check that `anon` cannot read 体現形 and
that sign-up is refused; signed in with only a password, that 体現形 cannot be
read; and that Studio is not served on the tailnet hostname.

#### Scenario: Healthy deployment passes

- **WHEN** the smoke test runs against a correctly deployed stack
- **THEN** every check passes and it exits zero

#### Scenario: Anonymous leak fails

- **WHEN** `anon` can read 体現形 through the API
- **THEN** the smoke test fails, naming the check
