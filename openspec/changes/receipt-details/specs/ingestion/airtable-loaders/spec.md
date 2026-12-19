# Spec Delta: ingestion/airtable-loaders

## ADDED Requirements

### Requirement: A store's name loads as its English and Japanese names

The store loader SHALL load an Airtable store's name as the 小売店's English and
Japanese names, split as the purchases spec splits a combined name (spec
catalog/purchases, "A store has an English and a Japanese name"), and SHALL find
the 小売店 by its English name and location. A store's time zone SHALL be its
country's default. Stores loaded before the names were split SHALL NOT be
reported as edited in Postgres on the next run.

#### Scenario: A combined name loaded

- **WHEN** an Airtable store is named `Comiket (コミケット)`
- **THEN** its 小売店 has the English name `Comiket` and the Japanese name
  `コミケット`

#### Scenario: Re-run after the split

- **WHEN** the store loader runs again after the names were split, with no
  Airtable store changed
- **THEN** it updates no 小売店 and reports none as edited in Postgres
