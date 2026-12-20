# Spec Delta: catalog/collection-model

## ADDED Requirements

### Requirement: A printed 出版社 name is a variant of a 出版社

The schema SHALL record 出版社 name variants: a 出版者 name as printed, unique
after the normalization used for matching (NFKC, with white space removed). A
variant SHALL be either unlinked or linked to exactly one 出版社, and an
unlinked variant MAY carry one suggested 出版社.

One view SHALL be the name source for matching a printed 出版者 to a 出版社: one
row for each 出版社's native name, and one for each linked variant's name, each
with its 出版社's id. A printed 出版者 SHALL match a 出版社 when one of that
出版社's names in the view is contained in it after normalization; several of
one 出版社's names matching SHALL count as that one 出版社. An unlinked
variant's name SHALL match nothing.

Only the owner's session SHALL link a variant, and linking SHALL clear its
suggestion. The owner SHALL be able to create a 出版社, by native name and
English name, and link a variant to it in one write; a native name that a
出版社 already has SHALL link to that 出版社 and create none. A linked variant
SHALL NOT be relinked or unlinked by the owner's session. The worker's role
SHALL be able to record an unlinked variant and its suggestion, and SHALL NOT be
able to create a 出版社 or link a variant.

#### Scenario: A linked variant matches its 出版社

- **WHEN** 出版社 「角川書店」 has the linked variant 「ＫＡＤＯＫＡＷＡ」, and
  a printed 出版者 reads 「KADOKAWA」
- **THEN** the view's names match exactly one 出版社, 「角川書店」

#### Scenario: An unlinked variant matches nothing

- **WHEN** 「ＫＡＤＯＫＡＷＡ」 is an unlinked variant suggesting 「角川書店」,
  and a printed 出版者 reads 「ＫＡＤＯＫＡＷＡ」
- **THEN** the view's names match no 出版社

#### Scenario: Two names of one 出版社

- **WHEN** a printed 出版者 reads 「ＫＡＤＯＫＡＷＡ / 角川書店」, and both are
  names of 出版社 「角川書店」
- **THEN** it matches one 出版社

#### Scenario: A variant is recorded once

- **WHEN** the worker records the unlinked variant 「ＫＡＤＯＫＡＷＡ」 twice,
  once as 「KADOKAWA」
- **THEN** one variant exists

#### Scenario: Linking clears the suggestion

- **WHEN** the owner links an unlinked variant that suggests 出版社 105 to 105
- **THEN** the variant is linked to 105 and suggests nothing

#### Scenario: A 出版社 created and linked in one write

- **WHEN** the owner creates the 出版社 「新星社」 (English name "Shinseisha")
  for the unlinked variant 「新星社」
- **THEN** one 出版社 「新星社」 exists and the variant is linked to it

#### Scenario: Creating a 出版社 that exists links to it

- **WHEN** the owner creates, for an unlinked variant, a 出版社 whose native
  name 出版社 105 has
- **THEN** no 出版社 is created, and the variant is linked to 105

#### Scenario: A linked variant stays linked

- **WHEN** the owner links a variant already linked to 105 to another 出版社
- **THEN** the write is refused, and the variant is still linked to 105

#### Scenario: The worker cannot link or create

- **WHEN** the worker's role links a variant, or inserts a 出版社
- **THEN** the write is refused
