# Spec Delta: catalog/volume-drafts

## Purpose

Takes the volumes the owner adds from a shop, queued on the server, looks each
one up, and adds it to the catalogue and the want list, or keeps it with a
reason the owner can review.

## ADDED Requirements

### Requirement: An add records an untracked volume

An add SHALL record an ISBN, a title, or both, and an optional note, under the
client's operation id. An add with neither ISBN nor title SHALL be rejected. Its
ISBN SHALL be normalized and validated as every ISBN is. Adding again with the
same operation id SHALL write nothing. Each add SHALL have an outcome: `queued`,
then `added` or `kept`, and a kept add SHALL carry its reason.

#### Scenario: ISBN-only add

- **WHEN** an add is recorded with a valid ISBN and nothing else
- **THEN** it is accepted, `queued`, with the ISBN in its 13-digit form

#### Scenario: Empty add rejected

- **WHEN** an add is recorded with neither ISBN nor title
- **THEN** the write is rejected

#### Scenario: Price barcode rejected

- **WHEN** an add is recorded with a code starting 192
- **THEN** the write is rejected

#### Scenario: Replayed add

- **WHEN** the same add, with the same operation id, is recorded twice
- **THEN** one add exists

### Requirement: Processing adds a found volume to the want list

A processor SHALL take each `queued` add with an ISBN, and look the ISBN up at
NDL, taking its turn through the NDL lock like the other NDL clients. When the
lookup gives exactly one record, and its 出版社 matches exactly one 出版社, the
processor SHALL, in one transaction:

- use the 著作 whose title matches the record's, if exactly one does, or else
  create the 著作 and its 表現形;
- create the 巻 and 体現形, with the record's ISBN, 巻次 and 出版社, and the
  シリーズ the record names if exactly one シリーズ of that 出版社 matches it;
- create a 個別資料 with status `want`;
- record the ISBN as seen, and set the add's outcome to `added`.

When a 体現形 already has the ISBN, the processor SHALL create a `want` copy
only if that 体現形 has no copy in a want-list or owned status. Otherwise it
SHALL set the outcome to `kept`, with reason "already tracked", and create
nothing. A bought add is the exception (next requirement): its purchase line is
never dropped.

#### Scenario: Unknown work added

- **WHEN** the NDL stub answers a queued add's ISBN with one record whose 出版社
  is a known 出版社 and whose title matches no 著作
- **THEN** a new 著作, 表現形, 巻 and 体現形 exist with that ISBN, a `want` copy
  is on `purchase_list`, and the add is `added`

#### Scenario: Another volume of a known work

- **WHEN** the stub's record has the title of exactly one 著作
- **THEN** the new 巻 belongs to that 著作's 表現形, and the add is `added`

#### Scenario: Already tracked

- **WHEN** an add's ISBN belongs to a 体現形 with a `shelved` copy
- **THEN** no copy is created, and the add is `kept` with reason "already
  tracked"

### Requirement: Adds that cannot be settled are kept

The processor SHALL set an add's outcome to `kept`, and create nothing, when:

- the lookup finds no record ("not found");
- it finds records that still differ after records agreeing on title, volume
  and 出版社 are merged into one (the NDL and JPRO records of one book), or the
  record's 出版社 or title matches more than one row ("ambiguous");
- the record's title matches one existing 著作 but gives no readable volume
  number ("ambiguous");
- the matching 巻 already exists without an ISBN ("ambiguous");
- the record's 出版社 matches none ("unknown publisher");
- the add has no ISBN ("title only").

A kept add SHALL stay readable, with its reason, until the owner deals with it.
An add kept as "not found" SHALL be looked up again at most once a week.

#### Scenario: Nothing found

- **WHEN** the NDL stub has no record for a queued add's ISBN
- **THEN** the add is `kept` with reason "not found", and nothing else is
  written

#### Scenario: Ambiguous match

- **WHEN** the stub's record has a title that two 著作 share
- **THEN** the add is `kept` with reason "ambiguous", and nothing else is
  written

#### Scenario: Duplicate records of one book are merged

- **WHEN** the stub returns an NDL record and a JPRO record with the same title,
  volume and 出版社 for a queued add's ISBN
- **THEN** the add is processed as one match, not kept as "ambiguous"

#### Scenario: Existing 著作 without a volume number

- **WHEN** the stub's record matches one existing 著作 by title and has no
  readable volume number
- **THEN** the add is `kept` with reason "ambiguous", and nothing else is
  written

#### Scenario: Existing 巻 without an ISBN

- **WHEN** the stub's record matches a 巻 of an existing 著作 that has no ISBN
- **THEN** the add is `kept` with reason "ambiguous", and nothing else is
  written

#### Scenario: Title-only add

- **WHEN** a queued add has a title and no ISBN
- **THEN** no lookup is sent, and the add is `kept` with reason "title only"

### Requirement: A bought add keeps its purchase

An add made by a purchase SHALL be linked to that 購入, with the price from the
receipt or none. When it is processed and added, its copy SHALL be `purchased`
rather than `want`, and the purchase SHALL record a line for that copy at the
add's price. When the ISBN's 体現形 already exists by the time the add is
processed, the line SHALL go to that 体現形's copy in a want-list status, which
becomes `purchased`; if it has none, a new `purchased` copy SHALL be created for
the line. A bought add is never kept as "already tracked".

#### Scenario: Bought add processed

- **WHEN** a purchase records an unknown ISBN at ¥500, and the processor then
  finds it
- **THEN** its copy is `purchased`, and the 購入 has a line for that copy at
  ¥500

#### Scenario: Bought add whose volume arrived first

- **WHEN** a purchase records an unknown ISBN at ¥500, and before the processor
  reaches the add, discovery creates that 体現形 with a `want` copy
- **THEN** that copy becomes `purchased`, the 購入 has a line for it at ¥500,
  and the add is `added`, not kept as "already tracked"
