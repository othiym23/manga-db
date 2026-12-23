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

### Requirement: Scheduled worker runs on euterpe

The deployed stack SHALL run discovery and the ISBN lookup once a day, at a time
that is not on the hour and is at least an hour away from the nightly backup.
The run SHALL connect as `discovery_worker`, which SHALL NOT be able to create a
個別資料 with any status but `pending`, SHALL NOT be able to create a discovery
source of any kind but `ndl_search`, and SHALL NOT be able to update any
catalogue column except to fill a 体現形's missing ISBN and a discovery source's
last-checked time, and to move a released, discovered `pending` copy on as spec
`ingestion/discovery` requires ("Released pending copies move on"); it MAY
update its own bookkeeping of harvest progress and ISBN lookup attempts. Each
run's report SHALL be kept where the owner can read it.

#### Scenario: The worker cannot want on the owner's behalf

- **WHEN** the worker's database role inserts a 個別資料 with status `want`
- **THEN** the insert is rejected

#### Scenario: The worker cannot add a publisher page source

- **WHEN** the worker's database role inserts a `publisher_series_page`
  discovery source
- **THEN** the insert is rejected

#### Scenario: The worker cannot edit other columns

- **WHEN** the worker's database role updates a 体現形's 版表示
- **THEN** the update is rejected

#### Scenario: The worker can fill an ISBN

- **WHEN** the worker's database role sets the ISBN of a 体現形 that has none
- **THEN** the update succeeds

#### Scenario: The worker cannot change or clear an ISBN

- **WHEN** the worker's database role changes or clears the ISBN of
  a 体現形 that has one
- **THEN** the update is rejected

#### Scenario: The worker cannot set a copy's status directly

- **WHEN** the worker's database role updates a discovered `pending` copy's
  status to `want` with an UPDATE statement
- **THEN** the update is rejected

#### Scenario: The worker cannot move an unreleased copy

- **WHEN** the worker's database role asks to move released copies on, and a
  discovered `pending` copy's release date is next week
- **THEN** that copy is still `pending`

### Requirement: The triage page is served on the tailnet

The triage page SHALL be served over HTTPS on the API's tailnet host, under its
own path, with no new published port. The smoke test SHALL fetch it, and SHALL
fail if the page is missing.

#### Scenario: Page served

- **WHEN** the smoke test fetches the triage page's path on the tailnet host
- **THEN** it gets the page over HTTPS

#### Scenario: Page missing fails the smoke test

- **WHEN** the triage page's path returns an error
- **THEN** the smoke test fails, naming the check

### Requirement: The shopping app is served on the tailnet

The shopping app SHALL be served over HTTPS on the API's tailnet host, under its
own path, with no new published port and nothing new running on euterpe. Its
WebAssembly decoder SHALL be served with the `application/wasm` type. The smoke
test SHALL fetch the app, and SHALL fail, naming the check, if it is missing.

#### Scenario: App served

- **WHEN** the smoke test fetches the shopping app's path on the tailnet host
- **THEN** it gets the app over HTTPS

#### Scenario: Decoder type

- **WHEN** the smoke test fetches the app's `.wasm` file
- **THEN** the response's content type is `application/wasm`

#### Scenario: App missing fails the smoke test

- **WHEN** the shopping app's path returns an error
- **THEN** the smoke test fails, naming the check

### Requirement: The app's files are the pinned ones

Every vendored file in the shopping app SHALL match the sha256 recorded for it,
and the service worker's precache list SHALL name exactly the app's files. A
check SHALL fail, naming the file, when either is not so.

#### Scenario: Unlisted file

- **WHEN** a file is added to the app's folder and not to the precache list
- **THEN** the check fails, naming the file

#### Scenario: Vendored file changed

- **WHEN** a vendored file's contents differ from its recorded sha256
- **THEN** the check fails, naming the file

### Requirement: The desktop pages are served on the tailnet

The desktop pages SHALL be served over HTTPS on the API's tailnet host, under
their own path, with no new published port. The smoke test SHALL fetch the
表紙 page, and SHALL fail, naming the check, if it is missing.

#### Scenario: Desktop page served

- **WHEN** the smoke test fetches the 表紙 page's path on the tailnet host
- **THEN** it gets the page over HTTPS

#### Scenario: Desktop page missing fails the smoke test

- **WHEN** the 表紙 page's path returns an error
- **THEN** the smoke test fails, naming the check

### Requirement: The cover fetcher runs with only its database role

The compose stack SHALL run the cover fetcher as its own service. The service
SHALL publish no port, SHALL hold no Storage key and no key for any other role,
and SHALL connect to the database as a role that can read and fill fetch
requests and do nothing else. It SHALL restart after a failure.

#### Scenario: No published port

- **WHEN** the compose file is checked
- **THEN** the fetcher service publishes no port and is given no key but its own
  database password

#### Scenario: Role limited to the queue

- **WHEN** the fetcher's role selects from a catalogue table such as 体現形
- **THEN** the database refuses it
