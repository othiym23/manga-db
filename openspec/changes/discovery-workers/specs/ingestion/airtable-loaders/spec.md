# Spec Delta: ingestion/airtable-loaders

## ADDED Requirements

### Requirement: Discovered volumes are adopted, not duplicated

When a 紙単行本 record's 巻 already exists and that 巻 has a 体現形 created by
discovery (one no source record loaded), the loaders SHALL use that 体現形 for
the record instead of inserting another, provided its 出版社 and 版表示 match
the record and, if the record has an ISBN, the ISBNs are equal. The record's
copy SHALL take over the discovered `pending` 個別資料, with the record's
status, instead of adding a second copy. An ISBN discovery set SHALL NOT be
cleared by a record that has none.

#### Scenario: A volume entered without an ISBN adopts the discovered one

- **WHEN** discovery created 巻 8 with a 体現形 carrying an ISBN and a `pending`
  copy, and a 紙単行本 record for 巻 8 with no ISBN and status `want` is loaded
- **THEN** 巻 8 has one 体現形, still carrying the ISBN, with one copy whose
  status is `want`

#### Scenario: A volume entered with the same ISBN adopts the discovered one

- **WHEN** discovery created a 体現形 with an ISBN and a `pending` copy, and a
  紙単行本 record with that ISBN and status `purchased` is loaded
- **THEN** that 体現形 has one copy, whose status is `purchased`

#### Scenario: A different edition is not adopted

- **WHEN** discovery created a 通常版 体現形 for 巻 8, and a 紙単行本 record for
  巻 8 with 版表示 特装版 is loaded
- **THEN** the record gets its own 体現形 and copy, and the discovered ones are
  unchanged
