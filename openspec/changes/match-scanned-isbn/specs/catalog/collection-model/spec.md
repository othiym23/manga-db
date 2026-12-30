# Spec Delta: catalog/collection-model

## ADDED Requirements

### Requirement: The owner sets a volume's ISBN

The signed-in owner SHALL be able to give a 体現形 that has no ISBN one, and to
replace the ISBN of a 体現形 that has one. The request SHALL name the ISBN the
体現形 is expected to have, or none, and SHALL be refused, changing nothing,
when the 体現形 has another. It SHALL be refused, changing nothing, when another
体現形 holds the new ISBN, and the refusal SHALL name that 体現形. The new ISBN
SHALL be normalized and checked as every ISBN is. No other field of the 体現形,
and none of its 個別資料, SHALL change. An undo SHALL be able to take an ISBN
off again, under the same condition. Repeating a request that has succeeded
SHALL change nothing and succeed. `anon` and the discovery worker SHALL NOT be
able to make the request.

#### Scenario: An empty ISBN filled

- **WHEN** the owner gives `4-08-882079-7` to a 体現形 with no ISBN and a `want`
  copy
- **THEN** its ISBN is `9784088820798`, and its copy is still `want`

#### Scenario: A wrong ISBN corrected

- **WHEN** a 体現形 has the ISBN `9784088820798`, and the owner replaces it with
  `9784088825458`, naming `9784088820798` as the one expected
- **THEN** its ISBN is `9784088825458`, and a lookup of `9784088820798` returns
  no 体現形

#### Scenario: Changed elsewhere first

- **WHEN** the owner gives an ISBN to a 体現形 expected to have none, and the
  worker has filled a different one meanwhile
- **THEN** the request is refused, and the worker's ISBN is kept

#### Scenario: Another volume holds the ISBN

- **WHEN** the owner gives 巻 4's 体現形 an ISBN that 巻 5's 体現形 holds
- **THEN** the request is refused, naming 巻 5's 体現形, and neither changes

#### Scenario: Taken off by an undo

- **WHEN** the owner undoes giving `9784088820798` to a 体現形 that had none
- **THEN** the 体現形 has no ISBN, and its copies are unchanged

#### Scenario: Sent twice

- **WHEN** the same request is sent again after it succeeded
- **THEN** it succeeds and changes nothing

#### Scenario: Not the owner

- **WHEN** a session running as `anon` or as the discovery worker makes the
  request
- **THEN** it is refused with insufficient privilege
