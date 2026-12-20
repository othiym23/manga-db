# Spec Delta: catalog/volume-drafts

## MODIFIED Requirements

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
