# Spec Delta: catalog/volume-drafts

## MODIFIED Requirements

### Requirement: The owner settles a kept add

The owner SHALL be able, for a kept add, to:

- **retry** it: the add SHALL become `queued`, and the processor SHALL take it
  on its next pass as it takes any queued add, whatever its earlier reason; a
  retried add kept again as "not found" SHALL be retried weekly as any such add
  is;
- **choose a 出版社**, for an add kept because several 出版社 matched: the
  choice SHALL be one of the 出版社 the add names, the add SHALL become
  `queued`, and when its record is next read the processor SHALL use the chosen
  出版社 instead of matching the record's 出版社 name;
- **choose or create a 出版社**, for an add kept as "unknown publisher": the
  choice SHALL be any 出版社, or a new one given by its native name and English
  name, both required, created in the same write; a native name that a 出版社
  already has SHALL choose that 出版社 and create none. The add SHALL become
  `queued`, and the processor SHALL use the chosen 出版社 as above;
- **choose a separate work**, for an add kept as "ambiguous" because several
  著作 matched, because the one 著作 matched gave no volume number, or because
  the record has a spin-off subtitle: the add SHALL become `queued`, and when
  its record is next read the processor SHALL create a new 著作 and 表現形 for
  it, as when no 著作 matches, instead of matching an existing 著作. For a
  spin-off subtitle, the new 著作's title SHALL be the record's title with its
  subtitle;
- **make the volume from the book**, for an add with an ISBN beginning 9784 kept
  as "not found" or "ambiguous", given an existing 著作 with a ja 表現形, a 巻次
  and a 出版社: in one transaction, and with no NDL request, the 巻 (unless the
  表現形 has that 単行本 巻次) and a 体現形 with the add's ISBN,
  that 出版社, 版表示
  通常版 and the シリーズ of the 著作's latest 体現形 of that 出版社, if it has
  one (else unconfirmed), SHALL be created; the add SHALL be settled as the
  processor settles a found volume (a bought add's line gets its copy, any other
  add's copy gets the add's status) and become `added`; and the 体現形 SHALL
  await NDL (requirement "A volume made from the book awaits NDL"). An ISBN not
  beginning 9784, or an ISBN some 体現形 already has, SHALL be refused;
- **withdraw** it: the add SHALL become `withdrawn`, stay readable, and the
  processor SHALL never take it again. A bought add (one recorded at checkout)
  SHALL NOT be withdrawn: its receipt line waits for the copy it becomes.

Only the owner's session SHALL be able to do these, and none SHALL apply to an
add that is `queued`, `added` or `withdrawn`. Each SHALL be safe to repeat: the
same request sent twice SHALL leave the add as one request would.

#### Scenario: A kept ambiguous add is retried

- **WHEN** the owner retries an add kept as "ambiguous"
- **THEN** the add is `queued`, and the processor's next pass looks its ISBN up

#### Scenario: A 出版社 is chosen

- **WHEN** an add is kept naming two 出版社, the owner chooses the first, and
  the stub answers the add's ISBN with the same record as before
- **THEN** the add is `added`, and its new 体現形's 出版社 is the chosen one

#### Scenario: A 出版社 the add does not name is refused

- **WHEN** the owner chooses, for a kept add, a 出版社 it does not name
- **THEN** the write is rejected, and the add is still kept

#### Scenario: A 出版社 is created for an unknown publisher

- **WHEN** an add is kept as "unknown publisher" with a record whose 出版者 is
  「KADOKAWA」, the owner creates the 出版社 「KADOKAWA」 (English name
  "KADOKAWA"), and the stub answers the add's ISBN with the same record
- **THEN** one 出版社 「KADOKAWA」 exists, the add is `added`, and its new
  体現形's 出版社 is that 出版社

#### Scenario: Creating a 出版社 that exists chooses it

- **WHEN** the owner creates, for an add kept as "unknown publisher", a 出版社
  whose native name an existing 出版社 has
- **THEN** no 出版社 is created, the add is `queued` with the existing one
  chosen

#### Scenario: Any 出版社 is chosen for an unknown publisher

- **WHEN** the owner chooses an existing 出版社 for an add kept as "unknown
  publisher"
- **THEN** the add is `queued` with that 出版社 chosen

#### Scenario: A separate work

- **WHEN** an add is kept as "ambiguous" because its record's title matches two
  著作, the owner chooses a separate work, and the stub answers the add's ISBN
  with the same record
- **THEN** a new 著作 and 表現形 exist for the record, the new 体現形 belongs to
  them, and the add is `added`

#### Scenario: A separate work for a spin-off

- **WHEN** an add is kept as "ambiguous" for the spin-off subtitle of a record
  titled 「試験 : 外伝」, and the owner chooses a separate work
- **THEN** once the processor reads the record again, the new 著作's title is
  「試験 : 外伝」

#### Scenario: A bought volume made from the book

- **WHEN** a purchase recorded an unknown ISBN 9784… at ¥700, its add is kept as
  "not found", and the owner makes it from the book as 巻次 2 of a followed 著作
- **THEN** the 著作's ja 表現形 has a 巻 2 with a 体現形 holding that ISBN, its
  copy is `purchased` on that purchase's line at ¥700, the add is `added`, the
  体現形 awaits NDL, and no NDL request was sent

#### Scenario: A volume made from the book for the want list

- **WHEN** an add with status `research` is kept as "ambiguous" with detail
  "several works", and the owner makes it from the book as 巻次 3 of one of them
- **THEN** a 体現形 with the add's ISBN exists under that 著作's 巻 3, with a
  `research` copy, and the add is `added`

#### Scenario: A non-Japanese ISBN is not made from the book

- **WHEN** the owner makes, from the book, an add kept as "not found" whose ISBN
  begins 9798
- **THEN** the write is rejected, and the add is still kept

#### Scenario: Making from the book twice

- **WHEN** the owner's request to make an add from the book is sent twice
- **THEN** one 体現形 and one copy exist for the add, and the second request
  writes nothing

#### Scenario: An added add cannot be withdrawn

- **WHEN** the owner withdraws an add that is `added`
- **THEN** the write is rejected, and the add is still `added`

#### Scenario: A withdrawn add is not looked up

- **WHEN** the owner withdraws an add kept as "not found", and the processor
  runs 8 days later
- **THEN** the add is `withdrawn`, and no request is sent for it

#### Scenario: A bought add cannot be withdrawn

- **WHEN** the owner withdraws a bought add kept as "not found"
- **THEN** the write is rejected, and the add is still kept

#### Scenario: Withdrawing twice

- **WHEN** the owner's withdrawal of a kept add is sent twice
- **THEN** the add is `withdrawn`, and the second request writes nothing

#### Scenario: The worker cannot withdraw

- **WHEN** the worker's database role withdraws a kept add
- **THEN** the write is rejected

#### Scenario: The worker cannot make a volume from the book

- **WHEN** the worker's database role makes a kept add's volume from the book
- **THEN** the write is rejected

## ADDED Requirements

### Requirement: A volume made from the book awaits NDL

A 体現形 made from the book (requirement "The owner settles a kept add") SHALL
await NDL until a lookup confirms it, and the owner's read of its add SHALL say
so. The processor SHALL look its ISBN up on its next pass and then at most once
a week while it awaits NDL, taking its turn through the NDL lock like the add
lookups. When exactly one record holds the ISBN (after merging records of one
book), the processor SHALL, in one transaction, fill the 体現形's release date
and 出版者 when they are empty and its シリーズ when it is unconfirmed and
exactly one シリーズ of its 出版社 matches the record, record the ISBN as seen,
and end the wait. It SHALL NOT change the 体現形's 著作, 巻, 巻次 or 出版社, nor
any field already set. When the record's volume or 出版社 differs from the
体現形's, the processor SHALL still end the wait, and SHALL report the
difference. When no record, or several, hold the ISBN, the 体現形 SHALL go on
awaiting NDL. Only the processor SHALL end the wait.

#### Scenario: Confirmed by a later lookup

- **WHEN** a 体現形 made from the book, with no release date, awaits NDL, and
  the stub's one record for its ISBN gives the release date 2027-01-09 and the
  出版者 「秋田書店」
- **THEN** after the processor's pass the 体現形's release date is 2027-01-09,
  its 出版者 is 「秋田書店」, the ISBN is seen, and it no longer awaits NDL

#### Scenario: Still not catalogued

- **WHEN** a 体現形 made from the book awaits NDL, and the stub has no record
  for its ISBN
- **THEN** nothing is written, it still awaits NDL, and the processor sends no
  request for it until a week has passed

#### Scenario: The owner's values stand

- **WHEN** a 体現形 made from the book as 巻次 2 awaits NDL, and the stub's one
  record for its ISBN reads volume 3 of another 出版社
- **THEN** its 巻次 is still 2 and its 出版社 unchanged, it no longer awaits
  NDL, and the processor's report names the difference

#### Scenario: Only the processor confirms

- **WHEN** the owner's role tries to end a 体現形's wait for NDL directly
- **THEN** the write is refused
