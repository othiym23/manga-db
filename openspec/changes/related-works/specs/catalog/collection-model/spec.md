# Spec Delta

## ADDED Requirements

### Requirement: A 著作 can be marked as an anthology

A 著作 SHALL record whether it is an anthology: a compilation of works by
different creators, with one or more volumes. A 著作 SHALL NOT be an anthology
unless it is marked so. An anthology's volumes are 巻 of the anthology 著作, not
of the series it is based on.

#### Scenario: A new work is not an anthology

- **WHEN** a 著作 is inserted without saying whether it is an anthology
- **THEN** it is recorded as not an anthology

#### Scenario: An anthology is marked

- **WHEN** a 著作 is inserted marked as an anthology
- **THEN** reading it back shows it as an anthology
