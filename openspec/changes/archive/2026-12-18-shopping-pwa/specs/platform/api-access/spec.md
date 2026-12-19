# Spec Delta: platform/api-access

## ADDED Requirements

### Requirement: The owner records purchases and queues adds

Only a session running as `authenticated` at `aal2` SHALL be able to record a
purchase through the purchase function, and to queue adds. `anon`, an `aal1`
session and `discovery_worker` SHALL be refused both. A store new to the
database SHALL be created only as part of recording a purchase, through the
purchase function; no other function or grant SHALL be added for it.

#### Scenario: Owner records a purchase

- **WHEN** a session at `aal2` records a purchase of one `in cart` copy
- **THEN** the call succeeds

#### Scenario: Other roles cannot record a purchase

- **WHEN** `anon`, `discovery_worker` or an `aal1` session calls the purchase
  function
- **THEN** the call is refused, and nothing is written

#### Scenario: Owner queues an add

- **WHEN** a session at `aal2` queues an add with a valid ISBN
- **THEN** the add exists, `queued`

#### Scenario: Worker cannot queue an add

- **WHEN** `discovery_worker` inserts an add
- **THEN** it is refused with insufficient privilege

### Requirement: The worker processes queued adds

`discovery_worker` SHALL be able to read the add queue, set an add's outcome and
reason, and create the 著作, 表現形, 巻, 体現形, シリーズ membership, 個別資料
and purchase line that processing an add needs. It SHALL NOT be able to delete
an add, or change an add's ISBN, title or note.

#### Scenario: Worker settles an add

- **WHEN** `discovery_worker` sets a queued add's outcome to `kept` with a
  reason
- **THEN** the update succeeds

#### Scenario: Worker cannot rewrite an add

- **WHEN** `discovery_worker` changes a queued add's ISBN
- **THEN** it is refused
