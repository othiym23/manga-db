# Spec Delta

## MODIFIED Requirements

### Requirement: Works excluded from routine discovery

Routine discovery queries SHALL exclude 表現形 whose 著作 has 連載状況 完結 or
打ち切り, or whose sources are all disabled.

#### Scenario: Completed work skipped

- **WHEN** the routine-discovery source list is queried and one 著作 is 完結
- **THEN** none of that 著作's sources are returned

#### Scenario: Cancelled work skipped

- **WHEN** the routine-discovery source list is queried and one 著作 is
  打ち切り
- **THEN** none of that 著作's sources are returned
