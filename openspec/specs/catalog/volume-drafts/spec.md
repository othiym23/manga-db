# catalog/volume-drafts Specification

## Purpose

Takes the volumes the owner adds from a shop, queued on the server, looks each
one up, and adds it to the catalogue and the want list, or keeps it with a
reason the owner can review.

## Requirements

### Requirement: An add records an untracked volume

An add SHALL record an ISBN, a title, or both, an optional note, and the status
its copy is to get, under the client's operation id. The status SHALL be `want`,
`queued` or `research`, and SHALL be `want` when none is given; any other status
SHALL be rejected. An add with neither ISBN nor title SHALL be rejected. Its
ISBN SHALL be normalized and validated as every ISBN is. Adding again with the
same operation id SHALL write nothing. Each add SHALL have an outcome: `queued`,
then `added`, `kept` or `withdrawn`, and a kept add SHALL carry its reason. An
add SHALL have one outcome at a time. Until an add that was not bought is
`added` or `withdrawn`, the owner SHALL be able to change its status, and only
the owner's session SHALL. A bought add's status SHALL NOT change: its copy is
bought (requirement "A bought add keeps its purchase").

#### Scenario: ISBN-only add

- **WHEN** an add is recorded with a valid ISBN and nothing else
- **THEN** it is accepted, `queued`, with the ISBN in its 13-digit form and
  status `want`

#### Scenario: Add for research

- **WHEN** an add is recorded with a valid ISBN and status `research`
- **THEN** it is accepted, `queued`, with status `research`

#### Scenario: Status outside the add's choices rejected

- **WHEN** an add is recorded with status `in cart`
- **THEN** the write is rejected

#### Scenario: Status of a kept add changed

- **WHEN** an add was recorded with status `want` and kept with reason "not
  found", and the owner sets its status to `research`
- **THEN** the add's status is `research`, and it is still `kept`

#### Scenario: Status of an added add is fixed

- **WHEN** the owner sets the status of an add that is `added`
- **THEN** the write is rejected, and the add and its copy are unchanged

#### Scenario: Status of a bought add is fixed

- **WHEN** the owner sets the status of an add recorded at checkout
- **THEN** the write is rejected, and the add's status is unchanged

#### Scenario: Empty add rejected

- **WHEN** an add is recorded with neither ISBN nor title
- **THEN** the write is rejected

#### Scenario: Price barcode rejected

- **WHEN** an add is recorded with a code starting 192
- **THEN** the write is rejected

#### Scenario: Replayed add

- **WHEN** the same add, with the same operation id, is recorded twice
- **THEN** one add exists

#### Scenario: One outcome at a time

- **WHEN** a withdrawn add is also recorded as kept in the same transaction
- **THEN** the transaction is rejected

### Requirement: Processing adds a found volume to the want list

A processor SHALL take each `queued` add with an ISBN, and look the ISBN up at
NDL, taking its turn through the NDL lock like the other NDL clients. When the
lookup gives exactly one record, and its 出版社 matches exactly one 出版社, or
the owner chose a 出版社 for this add (requirement "The owner settles a kept
add"), the processor SHALL, in one transaction:

- use the 著作 whose title matches the record's, if exactly one does, or else
  create the 著作 and its 表現形;
- create the 巻 and 体現形, with the record's ISBN, 巻次 and the matched or
  chosen 出版社, and the シリーズ the record names if exactly one シリーズ of
  that 出版社 matches it;
- create a 個別資料 with the add's status;
- record the ISBN as seen, and set the add's outcome to `added`.

Processing any add, bought or not, SHALL record the add as the origin of each
体現形 and 個別資料 it creates, in the same transaction, and SHALL leave the
origin of one it only matches as it is (spec catalog/provenance).

When a 体現形 already has the ISBN, the processor SHALL create a copy with the
add's status only if that 体現形 has no copy in a want-list or owned status.
Otherwise it SHALL set the outcome to `kept`, with reason "already tracked", and
create nothing. A bought add is the exception (next requirement): its copy is
`purchased` or `duplicate`, and its purchase line is never dropped.

#### Scenario: Unknown work added

- **WHEN** the NDL stub answers a queued add's ISBN, with status `want`, with
  one record whose 出版社 is a known 出版社 and whose title matches no 著作
- **THEN** a new 著作, 表現形, 巻 and 体現形 exist with that ISBN, a `want` copy
  is on `purchase_list`, the add is `added`, and the 体現形 and the copy record
  the add as their origin

#### Scenario: The add's status is the copy's

- **WHEN** a queued add with status `research` is processed and its volume is
  created
- **THEN** the new copy's status is `research`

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
An add kept because its record's 出版社 matched more than one 出版社 SHALL name
each of those 出版社.

An add kept as "not found" SHALL be looked up again at most once a week, for as
long as it stays kept, and SHALL read with the date of its next lookup. No add
kept for any other reason SHALL be looked up again unless the owner retries it.

#### Scenario: Nothing found

- **WHEN** the NDL stub has no record for a queued add's ISBN
- **THEN** the add is `kept` with reason "not found", and nothing else is
  written

#### Scenario: A not-found add is retried after a week

- **WHEN** an add recorded 60 days ago was last kept as "not found" 8 days ago
- **THEN** the processor looks its ISBN up again

#### Scenario: A not-found add waits for its next retry

- **WHEN** an add was kept as "not found" 2 days ago
- **THEN** the processor sends no request for it, and the add reads with a next
  lookup 5 days from now

#### Scenario: Other kept adds are not retried

- **WHEN** an add was kept as "ambiguous" 8 days ago
- **THEN** the processor sends no request for it

#### Scenario: Ambiguous match

- **WHEN** the stub's record has a title that two 著作 share
- **THEN** the add is `kept` with reason "ambiguous", and nothing else is
  written

#### Scenario: Several matching 出版社 are named

- **WHEN** the stub's record names a 出版社 that two 出版社 rows match
- **THEN** the add is `kept` with reason "ambiguous", and the kept add names
  both 出版社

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
receipt or none, and the line's discounts, in the purchase's currency, yen or
dollars, and with "ISBN not in the database" as what was known before the
purchase (spec catalog/purchases). When it is processed and added, its copy
SHALL be `purchased` rather than `want`, and the add's line on the purchase
SHALL become that copy's line, keeping its price and discounts and still
recording "ISBN not in the database" as what was known before the purchase.
Processing a bought add SHALL also record its line's work, exactly one of: the
add went to a 著作 the processor created for it (`new_work`); to an existing
著作 that discovery follows (a Japanese 表現形 with a 体現形 whose 著作's
連載状況 is neither 完結 nor 打ち切り), as it stands at that moment
(`followed_series`); or to any other existing 著作 (`collected_work`). That
record SHALL NOT change afterwards, and an add not yet processed has none (spec
catalog/purchases). Its origins are recorded as for any add (previous
requirement). A bought add's copy SHALL be `duplicate`, not `purchased`, when an
earlier line of the same purchase is a copy of that 体現形 or an add of the same
ISBN, or when the 体現形 has an owned copy that is not this line's own (owner,
2026-12-18, after Gate 2), so the add processed later is the duplicate. When the
ISBN's 体現形 already exists by the time the add is processed, the line SHALL go
to that 体現形's copy in a want-list status other than `in cart`, which becomes
`purchased` (or `duplicate`, as above); if it has none, a new copy SHALL be
created for the line, `purchased` or `duplicate`. A bought add is never kept as
"already tracked".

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

#### Scenario: Bought add on a dollar receipt processed

- **WHEN** a purchase records an unknown ISBN at $44.99 with a discount of $4.50
  named "PROM DISC. 10%", and the processor then finds it
- **THEN** the 購入 has a line for its `purchased` copy at $44.99 with that
  discount, in dollars, recording "ISBN not in the database" as what was known
  before the purchase

#### Scenario: A processed add records where its work stands

- **WHEN** three bought adds are added: one to an existing 連載中 著作, one to
  an existing 完結 著作, and one to a 著作 the processor creates for it
- **THEN** their lines' work is `followed_series`, `collected_work` and
  `new_work` in that order

#### Scenario: A queued add has no work record

- **WHEN** a bought add is still `queued`
- **THEN** its line has no work fact, is already `not_on_list`, has the
  discovery fact the purchase's time gives it, and appears in the view of lines
  awaiting resolution (spec catalog/purchases)

#### Scenario: An add that is not bought records no work

- **WHEN** an add queued from the shop app without a purchase is processed into
  a new 体現形 and a `want` copy
- **THEN** no work fact is recorded, and the 体現形 and the copy record the add
  as their origin

#### Scenario: A matched copy keeps its origin

- **WHEN** a bought add is processed after discovery created its 体現形 and a
  `pending` copy
- **THEN** that copy becomes `purchased` and keeps discovery as its origin

#### Scenario: Two bought adds of one ISBN

- **WHEN** one purchase has two lines of one unknown ISBN, and the processor
  then finds it
- **THEN** the first line's copy is `purchased` and the second's is `duplicate`

#### Scenario: A bought add of a volume already owned

- **WHEN** a purchase records an unknown ISBN, and before the processor reaches
  the add, another purchase's add of the same ISBN is processed into a
  `purchased` copy
- **THEN** this purchase's add is processed into a new copy that is `duplicate`,
  and its line is that copy's line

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

#### Scenario: A withdrawn add is not looked up

- **WHEN** the owner withdraws an add kept as "not found", and the processor
  runs 8 days later
- **THEN** the add is `withdrawn`, and no request is sent for it

#### Scenario: An added add cannot be withdrawn

- **WHEN** the owner withdraws an add that is `added`
- **THEN** the write is rejected, and the add is still `added`

#### Scenario: A bought add cannot be withdrawn

- **WHEN** the owner withdraws a bought add kept as "not found"
- **THEN** the write is rejected, and the add is still kept

#### Scenario: Withdrawing twice

- **WHEN** the owner's withdrawal of a kept add is sent twice
- **THEN** the add is `withdrawn`, and the second request writes nothing

#### Scenario: The worker cannot withdraw

- **WHEN** the worker's database role withdraws a kept add
- **THEN** the write is rejected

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
