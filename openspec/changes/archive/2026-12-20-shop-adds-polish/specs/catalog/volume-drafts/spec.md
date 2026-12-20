# Spec Delta: catalog/volume-drafts

## ADDED Requirements

### Requirement: A kept add carries what its record said

When the processor keeps an add after reading exactly one record for it (one
record left after merging, as in "Adds that cannot be settled are kept"), it
SHALL store with the kept add the record's title with its volume, its creators
as printed without their dates, and its 出版者 as printed, every publisher name
the record gives included. Keeping the add again SHALL replace them, and keeping
it without such a record (not found, several records, title only) SHALL remove
them. Settling the add, retrying it or choosing its 出版社 SHALL leave them in
place. The owner's read of an add SHALL include them. Only the processor SHALL
write them.

#### Scenario: Two 出版社 matched

- **WHEN** the stub's one record for a queued add has the title 「試験 2」, the
  creator 「試験, 太郎, 1971-」 and the publishers 一迅社 and 講談社, and two
  出版社 match it
- **THEN** the add is `kept` as "ambiguous", and its read shows the title
  「試験 2」, the creator 「試験, 太郎」 and a 出版者 naming both publishers

#### Scenario: Kept again without a record

- **WHEN** an add kept with a record is retried and the stub then has no record
  for it
- **THEN** the add is `kept` as "not found", and its read shows no record

#### Scenario: Kept with the record through a retry

- **WHEN** the owner retries an add kept with a record
- **THEN** the add is `queued`, and its read still shows the record

#### Scenario: Only the processor writes it

- **WHEN** the owner's role tries to insert or change an add's record directly
- **THEN** the write is refused
