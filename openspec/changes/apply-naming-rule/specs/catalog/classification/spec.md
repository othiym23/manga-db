# Spec Delta

## MODIFIED Requirements

### Requirement: Serialization status

Each 著作 SHALL have a 連載状況 of 連載中, 完結, 打ち切り, or 休載. The default
SHALL be 連載中. No standard defines these terms; they are in established
publisher usage and are cited to it (ADR-008).

#### Scenario: Invalid status rejected

- **WHEN** a 著作 is stored with any other 連載状況 value
- **THEN** the write is rejected

#### Scenario: New work defaults to ongoing

- **WHEN** a 著作 is stored without a 連載状況
- **THEN** its 連載状況 is 連載中
