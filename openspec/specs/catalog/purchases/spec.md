# catalog/purchases Specification

## Purpose

Records what the owner bought, where and when, at what price as printed on the
receipt, with the receipt's total and tax when known, in one step that is safe
to repeat.

## Requirements

### Requirement: A purchase records its receipt amounts when known

A 購入 SHALL have one receipt currency, yen or dollars. Every amount the receipt
prints or charges (its total, its tax, its shipping, the customs duties charged
to import it, each line's price and each discount) SHALL be recorded as one
value in that currency, never as a pair of yen and dollar values; a line SHALL
NOT be in a currency other than its 購入's, and a yen amount SHALL be a whole
number of yen. Apart from the receipt, a 購入 SHALL be able to record the amount
as settled (on a card statement, or as paid) in its own currency, yen or
dollars: the settled amount and the settled currency SHALL be set together or
not at all, and a settled amount in yen SHALL be whole. A
購入 SHALL give its effective rate, settled units per receipt unit, only when
the two currencies differ and both amounts are positive, and none otherwise.
Sums across purchases SHALL be given per currency. The total, the tax, the
shipping, the duties and the settled amount SHALL be optional, and none SHALL be
negative. Each line SHALL be able to record its price as printed on the receipt,
or none, and zero or more discounts printed against it, each an amount; what a
discount was given under SHALL be recorded once per 購入, as its discount
program (see "Discount programs and their fees"), and not per discount (owner,
2026-12-20, #341). A discount's amount SHALL be positive; a line with a discount
SHALL have a price, and its discounts SHALL NOT exceed it. A line's net price
SHALL be derived as its price less its discounts, and SHALL NOT be stored. A
line with no discount, such as a used copy's, SHALL have its price as its net
price.

#### Scenario: Purchase with no amounts

- **WHEN** a 購入 is recorded with no total, no tax and no line prices
- **THEN** it is accepted

#### Scenario: Negative tax rejected

- **WHEN** a 購入 is recorded with a tax of −1 yen
- **THEN** the write is rejected

#### Scenario: Dollar receipt with tax apart

- **WHEN** a 購入 in dollars is recorded with a total of $87.93 and a tax of
  $6.98
- **THEN** its currency is dollars, its total $87.93 and its tax $6.98

#### Scenario: Yen receipt settled in dollars

- **WHEN** a 購入 in yen has a total of ¥7,557 and a settled amount of $48.37
- **THEN** its receipt total is ¥7,557, its settled amount $48.37, and its
  effective rate 0.0064 dollars per yen

#### Scenario: Dollar receipt settled in dollars

- **WHEN** a 購入 in dollars has a total of $87.93 and a settled amount of
  $87.93
- **THEN** both amounts are recorded in dollars, and it has no effective rate

#### Scenario: Yen receipt settled in yen

- **WHEN** a 購入 in yen, paid in cash or with a Japanese card, has a total of
  ¥6,017 and a settled amount of ¥6,017
- **THEN** both amounts are recorded in yen, and it has no effective rate

#### Scenario: Settled currency without an amount rejected

- **WHEN** a 購入 is recorded with a settled currency of dollars and no settled
  amount
- **THEN** the write is rejected

#### Scenario: An online order's shipping in the receipt's currency

- **WHEN** a 購入 in dollars is recorded with shipping (shipping and handling)
  of $15.00
- **THEN** its shipping is recorded in dollars, its currency, and no yen amount
  is recorded

#### Scenario: Duties on an overseas order

- **WHEN** a 購入 in yen is recorded with a total of ¥8,800 and duties of ¥1,200
- **THEN** its duties are recorded as ¥1,200 in yen, its currency

#### Scenario: Negative duties rejected

- **WHEN** a 購入 is recorded with duties of −1 yen
- **THEN** the write is rejected

#### Scenario: Fractional yen rejected

- **WHEN** a line of a 購入 in yen is recorded at ¥660.50
- **THEN** the write is rejected

#### Scenario: A line in another currency rejected

- **WHEN** a line in dollars is written to a 購入 in yen
- **THEN** the write is rejected

#### Scenario: Line with a member discount

- **WHEN** a line of a purchase under the Kinokuniya member program is recorded
  at $13.99 with a discount of $1.40
- **THEN** the line's price is $13.99, its discount is $1.40, and its net price
  is $12.59

#### Scenario: Used copy with a price only

- **WHEN** a BOOK-OFF line is recorded at ¥440 with no discount
- **THEN** it is accepted, and its net price is ¥440

#### Scenario: Discount larger than the price rejected

- **WHEN** a line is recorded at $8.99 with a discount of $9.00
- **THEN** the write is rejected

#### Scenario: Discount on a line with no price rejected

- **WHEN** a line is recorded with no price and a discount of $1.40
- **THEN** the write is rejected

### Requirement: Recording a purchase in one step

A function SHALL record a purchase from a client operation id, a store, a time,
one or more lines, an optional total and an optional tax as the receipt prints
it, the receipt's currency, yen or dollars, given once for the call, and
optionally the discount program the purchase was made under. Each line SHALL
name a 個別資料 or an ISBN, or SHALL be an uncatalogued line, with an optional
price and zero or more discounts, each an amount. A call queued by an earlier
version of the app, whose discounts each carry a name and optionally a program,
SHALL still be accepted: the names SHALL be ignored, and the program SHALL be
the purchase's when the call names no program for the purchase; a call whose
discounts name two different programs, or one other than the purchase's, SHALL
be refused, naming the line. An unknown program SHALL refuse the call. The store
SHALL be either an existing 小売店 or a new store, given as an English name, an
optional Japanese name, an optional branch or location, and a country (Japan
when not given); exactly one of the two SHALL be given, and otherwise the call
SHALL be refused, naming the problem. A new store's names SHALL be trimmed of
white space, full-width spaces included, and its English name SHALL NOT be
blank; a blank Japanese name or location SHALL count as none. In one transaction
it SHALL:

- for a new store, use the 小売店 with that English name and location (a store
  with no location matching only one with none), or create it if there is none,
  with its country's time zone;
- create one 購入 with that 小売店, time, total and tax, and status
  `brought home` when the call says the books are already home, `in luggage`
  when it says they are not, and, when it says nothing (a call queued by an
  earlier version of the app), `in luggage`, or `brought home` for a past
  receipt (owner, 2026-12-20), and record the discount program it was made
  under, if one is given;
- for each 個別資料 line, record the line with its price and discounts, and what
  was known before the purchase, and set the copy's status to `purchased` (or
  `duplicate`, for a further copy of an ISBN already on this purchase, or a copy
  of a volume the owner already has: see "ISBN-only lines") and its purchase
  date to the purchase's time.

A copy the call creates SHALL record its origin as created at checkout, or by
reconciliation for a past receipt (spec catalog/provenance).

A 個別資料 line SHALL be accepted only when the copy is `pending`, `research`,
`queued`, `want`, `in cart` or `out of print`, except on a past receipt (see "A
past receipt attaches to copies already owned"). If any line is refused, nothing
SHALL be written, and the error SHALL name the line.

#### Scenario: Two copies bought

- **WHEN** a purchase is recorded with two `in cart` copies, priced ¥660 and
  none
- **THEN** one 購入 exists, `in luggage`, with two lines, priced ¥660 and none,
  and both copies are `purchased` with the purchase's time as their purchase
  date

#### Scenario: A purchase made at home

- **WHEN** a purchase that is not a past receipt is recorded with the books
  already home, and its ISBN line makes a new copy
- **THEN** the 購入 is `brought home`, and the copy is `purchased` with its
  origin created at checkout

#### Scenario: Dollar receipt recorded

- **WHEN** a purchase in dollars is recorded at 2026-12-11 12:20 with five lines
  priced $13.99, $26.99, $11.99, $13.99 and $22.99, each with a discount of 10%
  ($1.40, $2.70, $1.20, $1.40, $2.30), under the Kinokuniya member program, a
  tax of $6.98 and a total of $87.93
- **THEN** one 購入 in dollars exists with total $87.93 and tax $6.98, made
  under the Kinokuniya member program, and its lines sum to $89.95 in price and
  $9.00 in discounts

#### Scenario: A purchase queued by the earlier app, with named discounts

- **WHEN** a call queued before this change gives two lines each with a discount
  named "PROM DISC. 10%" under the Kinokuniya member program, and no program for
  the purchase
- **THEN** the purchase is recorded under the Kinokuniya member program, with
  both discounts, and no discount name is stored

#### Scenario: Two programs in one purchase refused

- **WHEN** a call queued before this change gives one line's discount under one
  program and another line's under a second program
- **THEN** the call is refused, naming the second line, and nothing is written

#### Scenario: Currency given once

- **WHEN** a call names no currency, or a currency other than yen or dollars
- **THEN** the call is refused, and nothing is written

#### Scenario: New store created with the purchase

- **WHEN** a purchase is recorded at a new store with the English name Manga
  Shinten and the Japanese name まんが新店, at 神保町, which no 小売店 matches
- **THEN** a 小売店 Manga Shinten (まんが新店) at 神保町 exists, in Japan, with
  the time zone Asia/Tokyo, and the 購入 is at it

#### Scenario: Same new store twice reuses the row

- **WHEN** two purchases, with different operation ids, are each recorded at the
  new store Manga Shinten at 神保町
- **THEN** one 小売店 Manga Shinten at 神保町 exists, and both 購入 are at it

#### Scenario: New store name of full-width spaces

- **WHEN** a purchase names a new store whose English name is two full-width
  spaces
- **THEN** the call is refused, saying the name is blank, and nothing is written

#### Scenario: Store given twice or not at all

- **WHEN** a purchase names both an existing 小売店 and a new store, or neither
- **THEN** the call is refused, saying which, and nothing is written

#### Scenario: A copy already bought

- **WHEN** a purchase that is not a past receipt names one `in cart` copy and
  one copy that is already `purchased`
- **THEN** the call is refused, naming the second copy, and nothing is written

### Requirement: Repeating a purchase is harmless

Recording a purchase SHALL be idempotent by its client operation id: a second
call with the same id SHALL write nothing, a new store included, and SHALL
return the 購入 the first call made.

#### Scenario: Replayed after a lost response

- **WHEN** the same purchase, with the same operation id, is recorded twice
- **THEN** one 購入 exists, and both calls return its id

### Requirement: ISBN-only lines

A line that gives an ISBN SHALL be normalized and validated as every ISBN is.
Then:

- on a past receipt, if a 体現形 has that ISBN and a copy in an owned status
  with no purchase line, the line SHALL be recorded for that copy (the lowest
  copy number first), as "A past receipt attaches to copies already owned" says;
- otherwise, if a 体現形 has that ISBN and a copy in an accepted status, the
  line SHALL be recorded for that copy (the lowest copy number first); on a past
  receipt a copy that is `in cart` SHALL NOT be taken this way, because the cart
  belongs to the next purchase on the board (a line that names the copy still
  takes it);
- if a 体現形 has that ISBN but no such copy, a new 個別資料 SHALL be created,
  `purchased` or `duplicate` as below, and the line recorded for it;
- if no 体現形 has that ISBN, an add SHALL be queued for it, linked to this
  購入 at the line's price and discounts, in the purchase's currency (spec
  catalog/volume-drafts).

A purchase MAY hold several lines of one ISBN, each its own 個別資料 with its
own price and discounts (owner, 2026-12-18). Lines that name a copy SHALL take
their copies first; each ISBN line then SHALL take the lowest-numbered copy that
the rules above accept and that no earlier line of the call has taken, or else a
new
個別資料. Of the lines of one 体現形, the first (by line number) that sets a
status SHALL make its copy `purchased`, and every further one SHALL make its
copy `duplicate`; on a past receipt, a copy in an owned status keeps its status.
When the 体現形 already had an owned copy before the call, whether from an
earlier purchase or from the catalogue, every line of it that sets a status
SHALL make its copy `duplicate` (owner, 2026-12-18, after Gate 2), so whichever
purchase is recorded later holds the `duplicate`, whatever the receipts' dates.
A line's why-bought facts SHALL be those of what the call found for that line,
as for any line, and not of the other copy being owned. A client that wants more
than one copy kept changes the status later.

#### Scenario: ISBN of a wanted volume

- **WHEN** a line gives the ISBN of a 体現形 with a `want` copy
- **THEN** that copy is `purchased`, and the line is recorded for it

#### Scenario: ISBN of a known volume with no wanted copy

- **WHEN** a line, not on a past receipt, gives the ISBN of a 体現形 whose only
  copy is `damaged`
- **THEN** a second copy is created, `purchased`, and the line is recorded for
  it

#### Scenario: Unknown ISBN

- **WHEN** a line gives a valid ISBN that no 体現形 has, priced ¥500
- **THEN** a `queued` add with that ISBN exists, linked to this 購入 at ¥500

#### Scenario: Unknown ISBN on a dollar receipt

- **WHEN** a line on a dollar receipt gives a valid ISBN that no 体現形 has,
  priced $44.99 with a discount of $4.50 named "PROM DISC. 10%"
- **THEN** a `queued` add with that ISBN exists, linked to this 購入 at $44.99
  with that discount

#### Scenario: Price barcode in a line

- **WHEN** a line gives a code starting 192
- **THEN** the call is refused, and nothing is written

#### Scenario: Two copies of one ISBN in one purchase

- **WHEN** a purchase has two lines giving the ISBN of a 体現形 whose only copy
  is `damaged`, priced ¥660 and ¥660
- **THEN** two new copies are created, the first `purchased` and the second
  `duplicate`, each with its own line and price

#### Scenario: A volume already owned is recorded as 複本

- **WHEN** a purchase is recorded with an ISBN line for a 体現形 whose only copy
  is `shelved`, bought on an earlier purchase
- **THEN** the line gets a new copy that is `duplicate`, the line is
  `not_on_list` (no copy to attach), and the `shelved` copy is unchanged

#### Scenario: An owned volume's carted copy is a duplicate

- **WHEN** a purchase names an `in cart` copy of a 体現形 that also has a
  `shelved` copy
- **THEN** the carted copy is `duplicate`, its line is `on_list` from the prior
  status `in cart`, and the `shelved` copy is unchanged

#### Scenario: A later-reconciled receipt doesn't take a copy bought on a newer purchase

- **WHEN** a purchase recorded on 2026-12-18 makes its `in cart` copy
  `purchased`, and a past receipt dated 2026-12-11 is then recorded with a line
  for the same ISBN, whose 体現形 has no other copy
- **THEN** the past receipt's line does not take the first copy, which keeps its
  one purchase line and its status; a new copy is created for the past receipt's
  line, as `duplicate`, and nothing is refused

#### Scenario: A past receipt leaves a carted copy for the board

- **WHEN** a past receipt gives the ISBN of a 体現形 whose only copy is
  `in cart`
- **THEN** a new copy is created for the line, `purchased`, and the carted copy
  is still `in cart`

#### Scenario: A carted copy and a second copy of its ISBN

- **WHEN** a purchase names an `in cart` copy and also gives its ISBN in a
  second line
- **THEN** the carted copy is `purchased`, the second line gets a new copy that
  is `duplicate`, and the carted copy is not given to both lines

### Requirement: A purchase records its tax as the receipt prints it

A 購入 SHALL be able to record, for each tax rate the receipt prints, the rate,
the amount the receipt gives as that rate's base, whether that base includes the
tax, and the tax; whether the receipt's line prices include tax; and whether the
tax was charged, or only shown because the sale was tax-free (免税). A rate
SHALL be recorded as printed or, when the receipt prints none, as calculated by
the app from the tax and the lines, marked as calculated, since a rate read back
from a rounded tax is near the real one, not it (owner, 2026-12-20). A rate
given without that mark SHALL count as printed, so a purchase queued by an
earlier version of the app is still recorded. From these and the lines, a
function SHALL derive the receipt's total (the lines' net prices, plus the tax
when the line prices exclude it, plus any shipping and duties) and the amount
paid (the total, less the tax when it was not charged), so each can be compared
with the receipt. The derived total SHALL be none while a line has no price.

#### Scenario: Tax-inclusive prices and base (書泉ブックタワー)

- **WHEN** a 購入 has line prices including tax that sum to ¥56,815, a 10% rate
  with a tax-inclusive base of ¥56,815 and a tax of ¥5,165, and an 8% rate with
  a base of ¥0 and a tax of ¥0
- **THEN** the derived total and amount paid are both ¥56,815

#### Scenario: Tax-inclusive prices, tax-exclusive base (代官山 蔦屋書店)

- **WHEN** a 購入 has line prices including tax that sum to ¥6,017, and a 10%
  rate with a tax-exclusive base of ¥5,470 and a tax of ¥547
- **THEN** the derived total is ¥6,017

#### Scenario: Prices before tax (紀伊國屋書店 新宿本店)

- **WHEN** a 購入 has line prices excluding tax that sum to ¥6,870, and a 10%
  tax of ¥687
- **THEN** the derived total is ¥7,557

#### Scenario: Tax-free sale (SHIBUYA TSUTAYA)

- **WHEN** a 購入 has line prices including tax that sum to ¥14,382, a 10% rate
  with a tax-exclusive base of ¥13,075 and a tax of ¥1,307, and the tax was not
  charged
- **THEN** the derived total is ¥14,382 and the derived amount paid is ¥13,075

#### Scenario: Dollar receipt with tax added

- **WHEN** a 購入 in dollars has line net prices summing to $80.95, prices
  excluding tax, and an 8.625% tax of $6.98
- **THEN** the derived total and amount paid are both $87.93

#### Scenario: Rate calculated and flagged

- **WHEN** a 購入 in dollars has lines of $11.99 less $1.20 and $8.99 less
  $0.90, prices excluding tax, a total of $20.51, and a tax of $1.63 at a rate
  of 8.633 given as calculated
- **THEN** its tax row records 8.633 marked as calculated, and the derived total
  is $20.51

#### Scenario: A tax rate from an old queued purchase

- **WHEN** a purchase queued by the earlier app gives a tax of $6.98 at 8.625
  with no calculated mark
- **THEN** it is recorded, with 8.625 as a printed rate, and its 購入 is
  `in luggage`

#### Scenario: Shipping counts in the total

- **WHEN** a 購入 in yen has line prices including tax that sum to ¥3,300 and
  shipping of ¥500
- **THEN** the derived total is ¥3,800

#### Scenario: Duties count in the total

- **WHEN** a 購入 in yen has line prices including tax that sum to ¥6,000,
  shipping of ¥1,500 and duties of ¥900
- **THEN** the derived total is ¥8,400

#### Scenario: A line with no price

- **WHEN** a 購入 has two lines, one priced ¥660 and one with no price
- **THEN** it has no derived total

### Requirement: Lines that are not catalogued

A purchase line SHALL be able to stand for something the catalogue does not
hold: a magazine (by its 491 code), a 同人誌 or goods by the store's in-store
code, a bag, or a line printed with a category only. Such a line SHALL record
its code as printed (or none), its label as printed, its quantity (at least 1)
and its price, and SHALL count in the derived totals. It SHALL NOT create or
change any 個別資料.

#### Scenario: A bag on the receipt

- **WHEN** a purchase with line prices including tax is recorded with one book
  line at ¥660 and an uncatalogued line 「レジ袋（中）」 at ¥11
- **THEN** the 購入 has both lines, the derived total is ¥671, and no copy is
  created for the bag

#### Scenario: Several of one item

- **WHEN** an uncatalogued line has an in-store code starting 251, quantity 3
  and a price of ¥2,640
- **THEN** the line is recorded with that code, quantity 3 and price ¥2,640

#### Scenario: A magazine by its code

- **WHEN** an uncatalogued line gives the code 4912186330177 at $8.99 with a
  discount of $0.90
- **THEN** the line is recorded with that code, and its net price $8.09 counts
  in the derived total

### Requirement: A past receipt attaches to copies already owned

A purchase SHALL be able to be recorded as a past receipt. On a past receipt, a
個別資料 line SHALL also be accepted when the copy is in an owned status
(`purchased`, `shelved`, `boxed`, `stored`, `superseded`) and has no purchase
line. Such a copy's status SHALL NOT change; its purchase date SHALL be set to
the purchase's time when it has none, and SHALL otherwise be kept. A copy that
already has a purchase line SHALL be refused, naming it; a copy SHALL never have
more than one purchase line. A copy in an accepted status SHALL be handled as on
any receipt, becoming `purchased`, or `duplicate` when the 体現形 has another
owned copy (spec "ISBN-only lines"). A past receipt's 購入 SHALL be
`brought home`.

#### Scenario: Copies already marked purchased (アニメイト梅田店)

- **WHEN** a past receipt dated 2026-01-08 16:29 gives three ISBNs whose copies
  are `purchased` with no purchase line
- **THEN** one 購入, `brought home`, has a line for each, and each copy is still
  `purchased`

#### Scenario: A shelved copy keeps its status (代官山 蔦屋書店)

- **WHEN** a past receipt gives the ISBN of a 体現形 whose only copy is
  `shelved` with no purchase line
- **THEN** the line is recorded for that copy, which stays `shelved`, and no
  copy is created

#### Scenario: A queued copy that was bought

- **WHEN** a past receipt gives the ISBN of a 体現形 whose only copy is `queued`
- **THEN** the copy becomes `purchased`, and its line records `queued` as the
  status before the purchase

#### Scenario: A copy already on another receipt

- **WHEN** a past receipt names a `shelved` copy that already has a purchase
  line
- **THEN** the call is refused, naming the copy, and nothing is written

### Requirement: Each line records what was known before the purchase

For every line that names a copy or an ISBN, recording the purchase SHALL also
record, with no input from the owner, what the database held for the line just
before the call: the copy's status, for a 個別資料 line or an ISBN line that
took an existing copy; "no copy to attach", for an ISBN line whose 体現形
existed but had no copy the line could take, so that a new copy was created; or
"ISBN not in the database", for an ISBN line that queued an add. The fact SHALL
be the one at the time the call is made, also when the purchase's time is
earlier. It SHALL NOT change afterwards, including when a bought add is
processed (spec catalog/volume-drafts). A line recorded before purchases kept
this fact, or loaded from Airtable, SHALL have no such fact, and nothing SHALL
present that as a value.

#### Scenario: A wanted copy

- **WHEN** a line gives the ISBN of a 体現形 whose copy is `want`
- **THEN** the line records `want` as the status before the purchase

#### Scenario: A discovered copy

- **WHEN** a line gives the ISBN of a 体現形 whose copy is `pending`
- **THEN** the line records `pending` as the status before the purchase

#### Scenario: A copy from the cart

- **WHEN** a line names a copy that is `in cart`
- **THEN** the line records `in cart` as the status before the purchase

#### Scenario: A second copy of an owned volume

- **WHEN** a line, not on a past receipt, gives the ISBN of a 体現形 whose only
  copy is `shelved`
- **THEN** the line records "no copy to attach"

#### Scenario: An unknown ISBN

- **WHEN** a line gives a valid ISBN that no 体現形 has
- **THEN** the add's line records "ISBN not in the database"

#### Scenario: Receipt entered after the fact

- **WHEN** on 2026-12-16 a purchase dated 2026-12-04 13:00 gives the ISBN of a
  体現形 whose `pending` copy was created on 2026-12-15
- **THEN** the line records `pending`, the status at entry time

#### Scenario: A line from before the fact was kept

- **WHEN** a purchase line was recorded before the status before a purchase was
  kept
- **THEN** the line has no status or kind before the purchase, rather than a
  value saying it was not recorded

### Requirement: Why each line was bought, as three facts

Three relations SHALL each give one fact about why a purchase line was bought,
with a row for a line only when that fact is established, and no row, not an
"unknown" value, when it is not. They SHALL cover each catalogued line: a line
for a copy, and a bought add's line whether or not the add has been processed;
they SHALL NOT cover uncatalogued lines. Every value SHALL state a fact about
the line, not about what the database knew.

- **Was it on a list?** `on_list` when the status before the purchase was
  `research`, `queued`, `want`, `in cart` or `out of print`; `not_on_list` when
  it was `pending`, or the line's kind before the purchase was "no copy to
  attach" or "ISBN not in the database". No row when the line has no status or
  kind before the purchase, or the status was an owned one (a past receipt on a
  copy already owned).
- **Its work in the collection,** a stored fact (owner, 2026-12-18), recorded
  once and never changed: `followed_series` when the line's 著作 is one
  discovery follows (a Japanese 表現形 with a 体現形, and a 連載状況 that is
  neither 完結 nor 打ち切り); `collected_work` when it is an existing 著作 that
  discovery does not follow (a finished series, an older volume, another
  edition); `new_work` when the add processor created the 著作 for it. For a
  bought add, recorded when the add is processed; for a copy bought with no add,
  when its line is recorded. No row for an add not yet processed, or for a
  同人誌 copy. The fact SHALL be kept on a past receipt, and the date it was
  recorded SHALL be readable with it: for a past receipt, the date the receipt
  was reconciled, not the purchase's (owner, 2026-12-18).
- **Had discovery found it before the purchase?** A row only where provenance
  supports it (owner, 2026-12-18). `found_before_purchase` when discovery
  created the line's 体現形 (spec catalog/provenance) before the purchase's
  time. `not_found_before_purchase` when discovery created it at or after the
  purchase's time (a receipt entered late), or when the line's kind before the
  purchase was "ISBN not in the database" and the purchase was made after
  discovery began running (the start of the earliest discovery run on record).
  No row for any other line: a 体現形 loaded from Airtable, entered by hand,
  created by a shop add or with no origin, whatever the purchase's date; an ISBN
  not in the database before discovery began; or a 同人誌 copy.

A bought add that is `queued` or `kept` SHALL have its listing fact, and its
discovery fact where the rule above gives one, from the moment it is bought
(`not_on_list`, and `not_found_before_purchase` after discovery began) and SHALL
appear in a separate view of lines awaiting resolution, with its 購入,
time, 小売店 and the add's status, until it is processed; only its work fact
SHALL wait for processing (owner, 2026-12-18). A summary view, not stored, SHALL
join the three facts onto each line for reading, with the origin source of the
line's 体現形 and the date its work fact was recorded. A line's facts SHALL come
from what was known before its own line and from its own copy's 体現形, not from
the status it ends in.

#### Scenario: The two dollar receipts

- **WHEN** receipts A (2026-12-11) and B (2026-12-04) are recorded on 2026-12-16
  with 15 book lines, where 2 ISBNs have `want` copies whose 体現形 were loaded
  from Airtable, 2 have `pending` copies whose 体現形 discovery created on
  2026-12-15 (after both receipts' times, in followed series) and 11 are
  unknown, discovery's earliest run on record is after both receipts, and no add
  has been processed yet
- **THEN** the two `want` lines are `on_list`, have a work fact and have no
  discovery fact; the two `pending` lines are `not_on_list`, `followed_series`
  and `not_found_before_purchase`; and the 11 unknown lines are `not_on_list`,
  have no work fact and no discovery fact, and appear in the view of lines
  awaiting resolution

#### Scenario: A discovered copy bought after it was found

- **WHEN** a line is recorded for a `pending` copy whose 体現形 discovery
  created before the purchase's time
- **THEN** the line is `not_on_list` and `found_before_purchase`

#### Scenario: A listed copy discovery found first

- **WHEN** discovery created a 体現形 and its copy on 2026-12-01, the owner
  moved the copy to `want`, and it is bought on 2026-12-10
- **THEN** the line is `on_list` and `found_before_purchase`

#### Scenario: A listed copy the owner entered

- **WHEN** a `want` copy whose 体現形 was loaded from Airtable is bought
- **THEN** the line is `on_list` and has no discovery fact

#### Scenario: An Airtable-origin volume bought in 2019

- **WHEN** a past receipt dated 2019-05-03 is attached to a copy whose 体現形
  was loaded from Airtable
- **THEN** the line has a work fact and no discovery fact

#### Scenario: An Airtable-origin want copy bought after discovery began

- **WHEN** a `want` copy whose 体現形 was loaded from Airtable is bought on
  2026-12-20, after discovery's earliest run on record
- **THEN** the line is `on_list` and has no discovery fact

#### Scenario: An unknown ISBN bought after discovery began

- **WHEN** a line gives a valid ISBN that no 体現形 has, on a purchase made
  after discovery's earliest run on record
- **THEN** the line is `not_on_list` and `not_found_before_purchase`

#### Scenario: An unknown ISBN bought before discovery began

- **WHEN** a line gives a valid ISBN that no 体現形 has, on a purchase made
  before discovery's earliest run on record
- **THEN** the line is `not_on_list` and has no discovery fact

#### Scenario: A volume with no known origin

- **WHEN** a line is recorded for a copy whose 体現形 has no origin
- **THEN** the line has no discovery fact

#### Scenario: A bag is not covered

- **WHEN** a purchase has a book line and an uncatalogued bag line
- **THEN** the facts are given for the book line only

#### Scenario: A processed add of each work kind

- **WHEN** three unknown-ISBN adds from those receipts are then added: one to an
  existing 著作 with 連載状況 連載中, one to an
  existing 著作 with 連載状況 完結, and one to a 著作 the processor created for
  it
- **THEN** each line leaves the view of lines awaiting resolution, keeps the
  listing and discovery facts it had, and its work is `followed_series`,
  `collected_work` and `new_work` in that order

#### Scenario: Collected work later followed

- **WHEN** an add was processed into a 完結 著作, and the 著作's 連載状況 is
  then changed to 連載中
- **THEN** the line's work is still `collected_work`

#### Scenario: A further copy keeps its own facts

- **WHEN** a purchase has two lines of one ISBN whose 体現形 had a `want` copy,
  so the second line creates a new copy and is `duplicate`
- **THEN** the first line is `on_list` and the second is `not_on_list`, each
  from what was known before its own line

#### Scenario: A kept add awaits resolution

- **WHEN** the add for the 979-8 ISBN is kept with reason "not found"
- **THEN** its line appears in the view of lines awaiting resolution with the
  add's status, is `not_on_list`, and has no work fact

#### Scenario: A reconciled line

- **WHEN** a past receipt's line is attached to a copy that was `purchased`,
  whose 体現形 was loaded from Airtable
- **THEN** the line has a work fact, and has no listing fact and no discovery
  fact

#### Scenario: A bought copy records its work

- **WHEN** a purchase line names a copy of a 著作 with 連載状況 連載中
- **THEN** its work is `followed_series`, as at the moment the line was recorded

#### Scenario: A past receipt keeps its work fact, dated

- **WHEN** on 2026-12-20 a past receipt dated 2025-12-25 is recorded for a copy
  of a 著作 with 連載状況 連載中
- **THEN** the line's work is `followed_series`, and its recorded date is
  2026-12-20, not 2025-12-25

#### Scenario: One work fact per line

- **WHEN** a bought add's line is processed into a copy
- **THEN** the line has one work fact, written when the add was processed, and
  recording the purchase wrote none for it

### Requirement: Discount programs and their fees

The owner SHALL be able to record a discount program (such as a store's member
card), optionally its rate as a percentage above 0 and up to 100, the stores it
covers, the fee paid for it with the period the fee covers, in yen or dollars,
and which purchases were made under it. A 購入 SHALL be made under at most one
discount program (owner, 2026-12-20, #341: "I can't think of a world where there
would be two discount plans at play in a single purchase"); every discount on
its lines SHALL count as given under that program, and a 購入 under no program
SHALL have its discounts outside any program. A function SHALL create a program,
or change an existing one, from its name, its rate or none, and the full set of
stores it covers, in one transaction, and return the program; a name already
used by another program SHALL refuse the call, and saving a program again with
the same values SHALL change nothing. A view SHALL give, per program and per
calendar year, the sum of the discounts on lines of purchases made under it that
year and the sum of fees whose period starts that year, in each currency.

Discounts recorded before this change under a program SHALL be carried over:
each 購入 SHALL be made under the program its discounts were given under. The
change SHALL be refused, naming the 購入, if one 購入's discounts were given
under two programs.

#### Scenario: A year's savings against the fee

- **WHEN** a member program has a fee of $20.00 for 2026-01-01 to 2026-12-31,
  and its only discounts in 2026 are receipt A's five, totalling $9.00
- **THEN** the view gives that program for 2026 with discounts of $9.00 and fees
  of $20.00

#### Scenario: Discount outside any program

- **WHEN** a line's discount is recorded on a purchase made under no program
- **THEN** it is accepted, counts in the line's net price, and appears in no
  program's sums

#### Scenario: A program created with its rate and stores

- **WHEN** the owner creates the program "Kinokuniya member" at 10% covering
  Kinokuniya SF and Kinokuniya San Jose
- **THEN** the program exists with rate 10% and covers exactly those two stores

#### Scenario: A program's stores replaced and its rate removed

- **WHEN** the owner saves that program again with no rate, covering only
  Kinokuniya SF
- **THEN** it has no rate and covers only Kinokuniya SF, and its earlier
  purchases are still made under it

#### Scenario: A program name already used

- **WHEN** the owner saves a second program named "Kinokuniya member"
- **THEN** the call is refused, saying the name is taken, and nothing is written

#### Scenario: A rate out of range

- **WHEN** the owner saves a program with a rate of 0% or 120%
- **THEN** the call is refused, and nothing is written

#### Scenario: Earlier discounts carried over

- **WHEN** before this change a purchase's two discounts were given under the
  Kinokuniya member program, and another purchase's discount under none
- **THEN** after it the first purchase is made under that program and the second
  under none, and the view's sums are unchanged

#### Scenario: Two programs in one earlier purchase

- **WHEN** before this change one purchase's discounts were given under two
  programs
- **THEN** the change is refused, naming the purchase, and nothing is changed

### Requirement: A store has an English and a Japanese name

A 小売店 SHALL have an English name, which SHALL NOT be blank, and MAY have a
Japanese name. No two 小売店 SHALL have the same English name and location (a
store with no location counting once). Stores recorded with one combined name
before this change SHALL be split: a name ending in a bracketed part with
Japanese text SHALL give the part before as the English name and the bracketed
part as the Japanese name; a name with no Japanese text SHALL be the English
name alone; any other name SHALL be both, for the owner to correct.

#### Scenario: A combined name split

- **WHEN** a 小売店 was recorded as
  `Kinokuniya Shinjuku Main Store (紀伊國屋書店 新宿本店)`
- **THEN** its English name is `Kinokuniya Shinjuku Main Store` and its Japanese
  name `紀伊國屋書店 新宿本店`

#### Scenario: An English name alone

- **WHEN** a 小売店 was recorded as `Kinokuniya SF`
- **THEN** its English name is `Kinokuniya SF`, and it has no Japanese name

#### Scenario: A Japanese name alone

- **WHEN** a 小売店 was recorded as `まんが新店`
- **THEN** both its names are `まんが新店`, and it is listed for the owner to
  give an English name

#### Scenario: Same English name and location rejected

- **WHEN** a second 小売店 is added with the English name and location of an
  existing one
- **THEN** the insert is rejected

### Requirement: A store has a time zone

A 小売店 SHALL have a time zone, by its IANA name. When none is given, it SHALL
default from the store's country: `Asia/Tokyo` for Japan, and
`America/Los_Angeles`, the owner's home zone, for the United States. It SHALL be
editable, and SHALL NOT change when the country is changed later. A name that is
not a time zone, or a store whose country gives no default and that names no
zone, SHALL be rejected. An online store SHALL have the zone its own order
records use.

#### Scenario: Japanese store

- **WHEN** a 小売店 in Japan is added with no time zone
- **THEN** its time zone is `Asia/Tokyo`

#### Scenario: American store

- **WHEN** a 小売店 in the United States is added with no time zone
- **THEN** its time zone is `America/Los_Angeles`

#### Scenario: Zone set by hand

- **WHEN** a 小売店 in New York is given the time zone `America/New_York`
- **THEN** its time zone is `America/New_York`

#### Scenario: Not a time zone

- **WHEN** a 小売店's time zone is set to `Pacific Time`
- **THEN** the write is rejected

#### Scenario: A country with several zones

- **WHEN** a 小売店 in Canada is added with no time zone
- **THEN** the insert is rejected, naming the missing time zone

### Requirement: A purchase has a label

A 購入 SHALL have a label, `YYYY-MM-DD HH:MM` and the store's English name,
where the date and time are the purchase's time on the store's clock (its time
zone). The label SHALL be derived, not stored, and SHALL follow the store's time
zone when it is edited. A 購入 with no time SHALL have no label. Purchases SHALL
be listable in label order, with their receipt total, derived total, amount
paid, tax, discounts and settled amount.

#### Scenario: A San Francisco receipt

- **WHEN** a purchase at Kinokuniya SF, whose time zone is
  `America/Los_Angeles`, was made at 2026-12-11 20:20 UTC
- **THEN** its label is `2026-12-11 12:20 Kinokuniya SF`

#### Scenario: A Tokyo receipt

- **WHEN** a purchase at Kinokuniya Shinjuku Main Store, whose time zone is
  `Asia/Tokyo`, was made at 2025-12-27 06:20 UTC
- **THEN** its label is `2025-12-27 15:20 Kinokuniya Shinjuku Main Store`

#### Scenario: The zone corrected

- **WHEN** a store's time zone is changed from `America/Los_Angeles` to
  `America/New_York`
- **THEN** the labels of its purchases show times three hours later

#### Scenario: The list in label order

- **WHEN** purchases are listed
- **THEN** they are in the order of their labels, and each shows its total, its
  derived total and whether the two differ

### Requirement: A purchase may carry the receipt's transaction number

The function that records a purchase (see "Recording a purchase in one step")
SHALL take an optional transaction number, as printed on the receipt, and SHALL
store it on the 購入. The number SHALL be trimmed of white space, full-width
spaces included, and normalised to NFKC; a blank number SHALL count as none. Any
other text SHALL be accepted as the number, leading zeros kept. A call that
gives no number SHALL behave as one that gives none.

Two purchases at one store and time SHALL both be recorded when their numbers
differ, or when one has a number and the other none. A purchase at the store and
time of a recorded 購入 with the same number, or with none when that 購入 has
none, SHALL be refused as a clash of store, time and number, and nothing SHALL
be written. A purchase at a store and number already recorded at another time
SHALL be recorded. A replay under the first call's operation id SHALL return
that call's 購入 and write nothing (see "Repeating a purchase is harmless").

#### Scenario: Two receipts in one second, numbered

- **WHEN** two purchases with different operation ids are recorded at one store
  at 2026-12-28 14:05:09, numbered `0123` and `0124`
- **THEN** two 購入 exist at that store and time, numbered `0123` and `0124`

#### Scenario: One numbered, one not

- **WHEN** a purchase with no number is recorded at a store and time, and then
  one numbered `0124` at the same store and time
- **THEN** both are recorded, the first with no number

#### Scenario: The same number twice

- **WHEN** a purchase numbered `0123` is recorded at a store and time, and then
  another, under a different operation id, with the same store, time and number
- **THEN** the second is refused as a clash of store, time and number, and
  nothing of it is written

#### Scenario: No number, same second

- **WHEN** two purchases with no number are recorded at one store and time,
  under different operation ids
- **THEN** the second is refused as a clash of store, time and number, as before
  this requirement

#### Scenario: A blank number is none

- **WHEN** a purchase is recorded with a number of two full-width spaces
- **THEN** its 購入 has no number

#### Scenario: Full-width digits

- **WHEN** a purchase is recorded with the number 「 ０１２３ 」
- **THEN** its 購入's number is `0123`

#### Scenario: The same number on another day

- **WHEN** a purchase numbered `0123` is recorded at a store on 2026-12-27, and
  another numbered `0123` at the same store on 2026-12-28
- **THEN** both are recorded

#### Scenario: Replayed with a number

- **WHEN** the same purchase, numbered `0123`, is recorded twice under the same
  operation id
- **THEN** one 購入 exists, numbered `0123`, and both calls return its id

### Requirement: A discount program may record the owner's member number

A discount program MAY record the owner's member number for it, as printed on
the member card, in a side table keyed by the program (ADR-006 §3: a program
without one has no row). The function that saves a program (see "Discount
programs and their fees") SHALL take the member number with the program's name,
rate and stores, and SHALL save it in the same transaction. The number SHALL be
cleaned as a receipt's number is (trimmed of white space, full-width spaces
included, and normalised to NFKC), however it is written, and SHALL NOT be
blank: saving a program with no member number, or a blank one, SHALL remove the
program's member number. Saving the same member number again SHALL change
nothing. The shop app SHALL be able to read the member numbers, so the
purchase's plan's number can be compared with a receipt's number offline.

#### Scenario: A member number is recorded

- **WHEN** the owner saves the Kinokuniya program with the member number
  「１２３４ ５６７８」
- **THEN** the program's member number reads 「1234 5678」

#### Scenario: A program without a member number

- **WHEN** a program has no member number
- **THEN** it has no member-number row, and nothing about its purchases changes

#### Scenario: A blank member number removes it

- **WHEN** the owner saves a program that has a member number with the member
  number blank
- **THEN** the program has no member-number row

### Requirement: A discount program's paid periods and notes are saved by functions

A discount program's fees (see "Discount programs and their fees") SHALL be
recorded as paid periods: one per period, each with its first and last day, its
currency, its amount, and optional notes. The shop app's role SHALL be able to
add a paid period to a program, change one (its first day included), and delete
one, each in one transaction, through functions only. A period SHALL be refused,
and nothing written, when its last day is before its first, its amount is not
above 0, its amount in yen has a fraction, it overlaps another period of the
same program (sharing at least one day), or the program or the period changed
does not exist. Saving a period again with the same values SHALL change nothing.

The function that saves a program SHALL also take the program's notes, and save
them in the same transaction as its name, rate, member number and stores; notes
that are blank or white space only SHALL remove them. A caller that does not
pass notes SHALL leave them unchanged, so an app installed before this change
does not clear them.

#### Scenario: A year's membership recorded

- **WHEN** the owner adds to the Kinokuniya member program a period from
  2026-12-19 to 2027-12-18, $25.00, with the notes "renewed at SF"
- **THEN** the program has that period, and the savings view gives fees of
  $25.00 for the program in 2026 in dollars

#### Scenario: The next year renewed

- **GIVEN** the program has the period 2026-12-19 to 2027-12-18
- **WHEN** the owner adds the period 2027-12-19 to 2028-12-18, $25.00
- **THEN** the program has both periods

#### Scenario: An overlapping period refused

- **GIVEN** the program has the period 2026-12-19 to 2027-12-18
- **WHEN** the owner adds the period 2027-06-01 to 2028-05-31
- **THEN** the call is refused, saying the periods overlap, and nothing is
  written

#### Scenario: A period that ends before it starts, or costs nothing

- **WHEN** the owner adds a period from 2027-01-01 to 2026-12-31, or one with an
  amount of 0, or ¥1,000.50
- **THEN** the call is refused, and nothing is written

#### Scenario: A mistaken period corrected

- **GIVEN** the program has the period 2026-12-19 to 2027-12-18, $52.00
- **WHEN** the owner changes it to start 2026-12-11, end 2027-12-10, $25.00
- **THEN** the program has only that period, at $25.00

#### Scenario: A mistaken period deleted

- **WHEN** the owner deletes the program's period that starts 2027-12-19
- **THEN** the program no longer has it, its other periods are unchanged, and
  the program's purchases are unchanged

#### Scenario: A period of an unknown program, or an unknown period

- **WHEN** the owner adds a period to a program that does not exist, or changes
  or deletes a period the program does not have
- **THEN** the call is refused, and nothing is written

#### Scenario: A program's notes saved and removed

- **WHEN** the owner saves the Kinokuniya member program with the notes "card in
  wallet", and later saves it with the notes blank
- **THEN** the program's notes read "card in wallet" after the first save, and
  it has none after the second

#### Scenario: An older app leaves the notes alone

- **GIVEN** the program has the notes "card in wallet"
- **WHEN** the program is saved without notes being passed
- **THEN** its notes still read "card in wallet"

### Requirement: A view reads a purchase's lines for the app

A read-only view `shop_purchase_line` SHALL give one row per `purchase_line`:
its 購入 id, line number, currency, price, the sum of its discounts, its kind
(`copy`, `add` or an `uncatalogued_kind` value), its title or label, and, for a
copy, the 個別資料 id, the ISBN, the copy's status and its prior status when one
was captured. It SHALL be `security_invoker`, store nothing, and be readable by
`authenticated` and `service_role` only. `purchase_summary` SHALL remain
readable by the same roles, and the app SHALL read it with the caller's rights.

#### Scenario: Lines of one purchase

- **WHEN** `shop_purchase_line` is read for a purchase with one copy line, one
  discounted line and one uncatalogued line
- **THEN** it returns three rows in line order, the copy's with its ISBN and
  statuses, the discounted one with its discount sum, and the uncatalogued one
  with its label and no ISBN

#### Scenario: Anonymous access refused

- **WHEN** the `anon` role selects from `shop_purchase_line` or
  `purchase_summary`
- **THEN** the read is refused

### Requirement: Lines that give a magazine code

Beside the lines of "Recording a purchase in one step", a purchase line SHALL be
able to give a magazine issue by its 491 code. The code SHALL be checked as
every 書籍JANコード is (spec catalog/magazines). The line SHALL be accepted only
when the code places exactly one issue, which is when the lookup by that code
(spec catalog/magazines, "Lookup by magazine code") gives exactly one result:

- a catalogued 体現形: the line's 体現形. When it has no 書籍JANコード, the code
  SHALL be stored on it;
- an issue not catalogued that can be created: it SHALL be created as in spec
  catalog/magazines, "Acting on an uncatalogued issue creates it", with the code
  as its 書籍JANコード, and that is the line's 体現形.

With its 体現形 found, the line SHALL take a copy and give it a status exactly
as a line with that 体現形's ISBN would. A code that places no issue, or more
than one, SHALL refuse the call, naming the line, and nothing SHALL be written:
such a code is recorded as an uncatalogued line of kind `magazine` instead. No
add SHALL be queued for a magazine code.

#### Scenario: A wanted issue bought by its code

- **WHEN** a line gives `4912137390564`, the code of a 体現形 with a `want`
  copy, priced ¥750
- **THEN** that copy is `purchased`, and the line is recorded for it at ¥750

#### Scenario: An uncatalogued issue bought by its code

- **WHEN** a line gives `4912137390175`, and コミック百合姫 (`13739`), whose
  issues are numbered by 年月次, has no 2027年1月号
- **THEN** 2027年1月号's 巻 and 体現形 exist, the 体現形's 書籍JANコード is
  `4912137390175`, and its one copy is `purchased` with the line recorded for it

#### Scenario: Issues sharing a code refused

- **WHEN** two 体現形 have the line's code
- **THEN** the call is refused, naming the line, and nothing is written

#### Scenario: Unknown magazine code refused

- **WHEN** a line gives a valid 491 code whose 雑誌コード is no magazine's
- **THEN** the call is refused, naming the line, no add is queued, and nothing
  is written

#### Scenario: Bad check digit refused

- **WHEN** a line gives `4919137391253`
- **THEN** the call is refused, and nothing is written
