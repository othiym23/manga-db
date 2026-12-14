# platform/api-access delta

## ADDED Requirements

### Requirement: Only the owner reads and keeps doujinshi

A session running as `authenticated` at `aal2` SHALL be able to read the
doujinshi list, the wanted list, the event tables, the 成人指定 vocabulary and
the stand-in markings, call the doujinshi lookup, and insert, update and delete
同人誌, their circle and event links, iterations, their copies and the marks on
unchecked designations. It SHALL NOT be able to insert, update or
delete 成人指定 entries or stand-in markings. `discovery_worker` SHALL have no
privilege on any of these, and SHALL NOT be able to call the lookup.

#### Scenario: The owner looks up a doujinshi

- **WHEN** a session running as `authenticated` at `aal2` calls the doujinshi
  lookup with part of an owned 同人誌's title
- **THEN** the result includes that 同人誌, shown as owned

#### Scenario: The owner adds a wanted doujinshi

- **WHEN** a session running as `authenticated` at `aal2` inserts, in one
  transaction, a 同人誌, its circle link and a 個別資料 with status `want`
- **THEN** the transaction commits, and the wanted list returns the copy

#### Scenario: The owner clears an unchecked designation

- **WHEN** a session running as `authenticated` at `aal2` deletes the unchecked
  mark of a 同人誌
- **THEN** the delete succeeds

#### Scenario: The owner cannot change the fixed vocabularies

- **WHEN** a session running as `authenticated` at `aal2` deletes a 成人指定
  entry or a stand-in marking
- **THEN** it is refused with insufficient privilege

#### Scenario: The discovery worker cannot read doujinshi

- **WHEN** a session running as `discovery_worker` selects from 同人誌 or calls
  the doujinshi lookup
- **THEN** it is refused with insufficient privilege

#### Scenario: A password-only session cannot look up doujinshi

- **WHEN** a session running as `authenticated` at `aal1` calls the doujinshi
  lookup through the API
- **THEN** the request is refused
