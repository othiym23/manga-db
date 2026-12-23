# Spec Delta: catalog/doujinshi

## ADDED Requirements

### Requirement: A 同人誌 credits the people who made it

A 同人誌 SHALL be linkable to any number of 個人 who made it, each at most once
and each at a distinct position above zero, with an optional name as credited
(background in ADR-001 §7; ADR-009 §1 for why a printed name belongs on the
printing). A 同人誌 with no such link SHALL have no column standing for it. A
credited 個人 SHALL NOT need to be a member of the
同人誌's circles. A 個人 credited on a 同人誌 SHALL NOT be deletable.

#### Scenario: Two credits in order

- **WHEN** a 同人誌 credits 個人 A at position 1 and 個人 B at position 2
- **THEN** both credits exist, and listing them by position gives A then B

#### Scenario: The same person twice is refused

- **WHEN** a 同人誌 credits the same 個人 a second time
- **THEN** the insert fails with a unique violation

#### Scenario: A shared position is refused

- **WHEN** a 同人誌 credits two 個人 at position 1
- **THEN** the second insert fails with a unique violation

#### Scenario: A credited person outside the circle

- **WHEN** a 同人誌 credits a 個人 who is a member of none of its サークル
- **THEN** the credit is accepted

#### Scenario: A credited person cannot be deleted

- **WHEN** a 個人 credited on a 同人誌 is deleted
- **THEN** the delete fails with a foreign key violation
