# catalog/discovery-bookkeeping Specification

## Purpose

Records what discovery knows about each followed 表現形: which external sources
to check, when each was last checked, and which external product identifiers
have already been seen. Discovery then adds only genuinely new volumes, and adds
them as candidates for the owner to triage.

## Requirements

### Requirement: Discovery sources per expression

A 表現形 SHALL have zero or more discovery sources. Each source SHALL record a
source kind (for example a publisher series page, NDL Search, or openBD), a
locator (URL or query), whether it is enabled, and when it was last checked.
Each source SHALL also record whether its requests must use the Japanese egress
route.

#### Scenario: Same locator twice rejected

- **WHEN** a second source with the same kind and locator is added to the same
  表現形
- **THEN** the insert is rejected

### Requirement: Seen identifiers prevent duplicates

The schema SHALL record each external identifier (ISBN or publisher product
code) seen from a source. A given source kind and identifier SHALL be recorded
at most once.

#### Scenario: Re-seeing an identifier

- **WHEN** an identifier already recorded for that source kind is recorded again
- **THEN** the write is rejected or ignored, and no second record exists

### Requirement: Discovered volumes enter as pending

A volume created by discovery SHALL be created as a 巻, a 体現形, and a
個別資料 with status `pending`. It SHALL never be created with any other status.

#### Scenario: Discovery cannot want on the owner's behalf

- **WHEN** a discovery-created 個別資料 is inserted with status `want`
- **THEN** the insert is rejected

### Requirement: Works excluded from routine discovery

Routine discovery queries SHALL exclude 表現形 whose 著作 has
`serialization_status` `completed` or `cancelled`, or whose sources are all
disabled.

#### Scenario: Completed work skipped

- **WHEN** the routine-discovery source list is queried and one 著作 is
  `completed`
- **THEN** none of that 著作's sources are returned

#### Scenario: Cancelled work skipped

- **WHEN** the routine-discovery source list is queried and one 著作 is
  `cancelled`
- **THEN** none of that 著作's sources are returned
