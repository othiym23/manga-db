# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Bonus items as 付録`
- TO: `### Requirement: Bonus items as 付属・付加`

## MODIFIED Requirements

### Requirement: Bonus items as 付属・付加

A 体現形 MAY be recorded as 付属・付加 of another 体現形: issued with it, with
no relationship between their contents, such as a shop-specific 小冊子
accompanying a particular release (NCR2018 付録C.1 #C.1.3.4). Ownership of the
accompanying 体現形 SHALL be tracked by its own 個別資料, independently of the
main 体現形.

#### Scenario: Shop bonus wanted separately

- **WHEN** the owner owns a 体現形 but not the Animate 小冊子 issued with it
- **THEN** the 小冊子 can carry its own 個別資料 with status `want`, and the
  main 体現形's ownership is unaffected

#### Scenario: A 体現形 does not accompany itself

- **WHEN** a 体現形 is recorded as 付属・付加 of itself
- **THEN** the write is rejected
