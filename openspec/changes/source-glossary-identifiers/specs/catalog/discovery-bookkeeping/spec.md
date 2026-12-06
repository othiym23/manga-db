# Spec Delta

## MODIFIED Requirements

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
