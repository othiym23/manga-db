# Spec Delta: platform/deployment

## ADDED Requirements

### Requirement: Scheduled worker runs on euterpe

The deployed stack SHALL run discovery and the ISBN lookup once a day, at a time
that is not on the hour and does not overlap the nightly backup. The run SHALL
connect as `discovery_worker`, which SHALL NOT be able to create a 個別資料 with
any status but `pending`, and SHALL NOT be able to update any column except a
体現形's ISBN and a discovery source's last-checked time. Each run's report
SHALL be kept where the owner can read it.

#### Scenario: The worker cannot want on the owner's behalf

- **WHEN** the worker's database role inserts a 個別資料 with status `want`
- **THEN** the insert is rejected

#### Scenario: The worker cannot edit other columns

- **WHEN** the worker's database role updates a 体現形's title
- **THEN** the update is rejected

#### Scenario: The worker can fill an ISBN

- **WHEN** the worker's database role sets the ISBN of a 体現形 that has none
- **THEN** the update succeeds
