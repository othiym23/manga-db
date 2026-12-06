# Spec Delta

## MODIFIED Requirements

### Requirement: Identifier naming rule

The checks SHALL fail when a schema identifier (a table, view, view output
column, column, function, function argument, type, domain or enum value) mixes
Japanese and English words, or contains a Japanese word that has no row in
`docs/domain/glossary.md`. They SHALL treat as compliant PostgreSQL's naming
patterns for constraints, indexes, triggers and sequences whose table and column
parts comply, the affixes `_id`, `_fk` and `set_…_modified_at`, and
controlled-vocabulary codes in Latin letters such as ISBN and JAN. The failure
SHALL name each offending identifier and the reason. The checks SHALL also fail
when they find no identifiers to check.

#### Scenario: Mixed name fails

- **WHEN** the schema has a table named `section_シリーズ`
- **THEN** the checks fail, naming `section_シリーズ` as mixing languages

#### Scenario: Unsourced Japanese word fails

- **WHEN** the schema has a column whose Japanese name has no glossary row
- **THEN** the checks fail, naming the column and the missing word

#### Scenario: Conventional names pass

- **WHEN** the schema has `体現形_isbn_key`, `巻_表現形_id_fkey` and
  `set_巻_modified_at` on compliant tables and columns
- **THEN** the checks report none of them

#### Scenario: Controlled-vocabulary code inside a Japanese name passes

- **WHEN** the schema has a column `書籍JANコード` and the glossary has a row
  for it
- **THEN** the checks report nothing for it

#### Scenario: Mixed input-argument name fails

- **WHEN** the schema has a function whose only argument, an input, is named
  `x_シリーズ`
- **THEN** the checks fail, naming that argument as mixing languages

#### Scenario: Nothing to check fails

- **WHEN** the naming check is given no identifiers
- **THEN** it fails, saying that the catalog listed no identifiers
