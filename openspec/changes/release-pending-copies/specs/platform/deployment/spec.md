# Spec Delta: platform/deployment

## MODIFIED Requirements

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
