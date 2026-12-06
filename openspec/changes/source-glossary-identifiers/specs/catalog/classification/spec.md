# Spec Delta

## MODIFIED Requirements

### Requirement: Serialization status

Each 著作 SHALL have a `serialization_status` of `ongoing`, `completed`,
`cancelled`, or `hiatus`. The default SHALL be `ongoing`. No standard defines
these values, so the identifiers are English (ADR-004); the Japanese words
連載中, 完結, 打ち切り and 休載 are display labels only.

#### Scenario: Invalid status rejected

- **WHEN** a 著作 is stored with any other `serialization_status` value
- **THEN** the write is rejected

#### Scenario: New work defaults to ongoing

- **WHEN** a 著作 is stored without a `serialization_status`
- **THEN** its `serialization_status` is `ongoing`
