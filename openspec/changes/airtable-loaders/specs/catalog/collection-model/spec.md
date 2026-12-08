# Spec Delta

## ADDED Requirements

### Requirement: A superseded copy has its own status

個別資料 status SHALL include `superseded`, for a copy the owner keeps after a
later edition replaced it. It is distinct from `duplicate`, a second copy of the
same 体現形.

#### Scenario: A copy can be marked superseded

- **WHEN** a 個別資料 is written with status `superseded`
- **THEN** the write succeeds and the status reads back as `superseded`

## MODIFIED Requirements

### Requirement: Published and owned counts

A run is the 巻 of one 表現形 with one edition type, for example the regular
単行本 or the 文庫版 of the Japanese 表現形. Each run SHALL record 既刊, the
number of volumes published, as an optional value maintained by hand or by
discovery. The schema SHALL expose, per run, 所蔵: the number of distinct 巻
with at least one 個別資料 in an owned status (`purchased`, `shelved`, `boxed`,
`stored`, or `superseded`). 所蔵 SHALL be derived from 個別資料, never stored.

#### Scenario: Owned count derived from copies

- **WHEN** a run has 巻 1–3, where 巻 1 and 2 each have a `shelved`
  個別資料 and 巻 3 has only a `want` 個別資料
- **THEN** that run's 所蔵 is 2

#### Scenario: Duplicate copies count once

- **WHEN** 巻 1 has two `shelved` 個別資料
- **THEN** 巻 1 contributes 1 to 所蔵

#### Scenario: Runs counted separately

- **WHEN** the owner owns all 10 regular 巻 of a 表現形 and 2 of its 文庫版 巻
- **THEN** the regular run's 所蔵 is 10, the 文庫版 run's 所蔵 is 2, and neither
  count includes the other

#### Scenario: Superseded copies count as owned

- **WHEN** a run has 巻 1 with a `superseded` 個別資料 and 巻 2 with a `shelved`
  個別資料
- **THEN** that run's 所蔵 is 2
