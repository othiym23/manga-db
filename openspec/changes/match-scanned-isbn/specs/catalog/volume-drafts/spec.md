# Spec Delta: catalog/volume-drafts

## ADDED Requirements

### Requirement: Adds of an ISBN the owner gives a volume are settled on it

When the owner gives a 体現形 an ISBN (spec catalog/collection-model, "The owner
sets a volume's ISBN"), each add of that ISBN that is queued or kept and was not
bought SHALL be `added`, in the same transaction, with the 体現形's
lowest-numbered copy, unchanged, whether or not a copy is owned. When the
体現形 has no copy, the first such add SHALL get a new copy with the add's
status. A bought add's line SHALL take its copy as requirement "A bought add
keeps its purchase" says. Settling these adds SHALL NOT need NDL. Withdrawn adds
SHALL stay withdrawn.

#### Scenario: Waiting for NDL when the volume is matched

- **WHEN** an unbought add is queued for an ISBN, NDL is not answering, and the
  owner gives that ISBN to a 体現形 with a `want` copy
- **THEN** the add is `added` with that copy, and the 体現形 still has one copy,
  `want`

#### Scenario: A kept add

- **WHEN** an unbought add of the ISBN is kept as "not found", and the owner
  gives the ISBN to a 体現形 with a `queued` copy
- **THEN** the add is `added` with that copy and no longer asks for the owner

#### Scenario: An owned volume gains no copy

- **WHEN** an unbought add of the ISBN is queued, and the owner gives the ISBN
  to a 体現形 whose one copy is `shelved`
- **THEN** the add is `added` with that copy, and no `duplicate` is created

#### Scenario: A volume with no copy

- **WHEN** an unbought `research` add of the ISBN is queued, and the owner gives
  the ISBN to a 体現形 with no copy
- **THEN** the 体現形 has one copy, `research`, and the add is `added` with it

#### Scenario: Bought before it was matched

- **WHEN** a purchase recorded the unknown ISBN at ¥770, and the owner then
  gives the ISBN to a 体現形 with a `want` copy
- **THEN** once the add is settled, that copy is `purchased` on the purchase's
  line at ¥770, and the 体現形 has no other copy
